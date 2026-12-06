"""Deterministic fake-owner replay harness for W4.11-C/G2.

The harness composes only in-memory owner doubles around the W4.11-B pure
WindowManager reducer. It performs no I/O, process launch, scheduling,
wall-clock access, display probing, input capture or hardware operations.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from runtime.spatial_contracts import WindowProjectionAck, WindowProjectionOutcome
from runtime.window_manager_model import (
    AppInstanceRef, AppRuntimeState, CapabilityDecision, CapabilityDecisionKind,
    CapabilityId, DisplayMappingRef,
    FocusOutcome, FocusOutcomeKind, LogicalRect, PresentationOutcome,
    PresentationOutcomeKind, RequestRef, TransitionResult, TransitionStatus,
    WindowManagerState, WindowRef, WorkspaceRef, activate_window, apply_focus_outcome,
    begin_close, complete_close, create_window, move_window, update_app_runtime,
    update_display_snapshot, update_workspace_snapshot, validate_presentation_outcome,
)

class ReplayError(ValueError):
    """Invalid fake-owner topology or replay command."""

# Compatibility aliases: the fake Shell ack is the shared spatial value shape.
ShellProjection = WindowProjectionAck
ShellCompositionOutcomeKind = WindowProjectionOutcome

@dataclass(frozen=True, slots=True)

@dataclass(frozen=True, slots=True)
class ReplayTraceEntry:
    sequence: int
    owner_id: str
    action: str
    status: str
    state_revision: int
    correlation_id: str

@dataclass(frozen=True, slots=True)
class ReplayReport:
    result: TransitionResult
    focus_outcome: FocusOutcome | None
    shell_projection: ShellProjection | None
    presentation_outcome: PresentationOutcome | None
    trace: tuple[ReplayTraceEntry, ...]

@dataclass(frozen=True, slots=True)
class FakeAppRuntimeOwner:
    owner_id: str
    instances: tuple[tuple[AppInstanceRef, AppRuntimeState], ...]

    def state_of(self, ref: AppInstanceRef) -> AppRuntimeState | None:
        return next((state for candidate, state in self.instances if candidate == ref), None)

    def with_state(self, ref: AppInstanceRef, runtime_state: AppRuntimeState) -> "FakeAppRuntimeOwner":
        if self.state_of(ref) is None:
            raise ReplayError("App runtime owner rejected stale AppInstanceRef")
        return replace(self, instances=tuple(
            (candidate, runtime_state if candidate == ref else state)
            for candidate, state in self.instances
        ))

@dataclass(frozen=True, slots=True)
class FakeWorkspaceService:
    owner_id: str
    workspaces: tuple[WorkspaceRef, ...]
    active_workspace: WorkspaceRef | None

    def contains(self, ref: WorkspaceRef) -> bool:
        return ref in self.workspaces

    def select(self, ref: WorkspaceRef) -> "FakeWorkspaceService":
        if ref not in self.workspaces:
            raise ReplayError("Workspace service rejected stale/foreign WorkspaceRef")
        return replace(self, active_workspace=ref)

@dataclass(frozen=True, slots=True)
class FakeDisplayMappingService:
    owner_id: str
    mappings: tuple[DisplayMappingRef, ...]

    def contains(self, ref: DisplayMappingRef) -> bool:
        return ref in self.mappings

@dataclass(frozen=True, slots=True)
class FakeCapabilityAuthority:
    owner_id: str
    generation: int = 1
    denied_operations: tuple[str, ...] = ()

    def issue(self, request: RequestRef, capability_id: CapabilityId,
              subject_id: str, subject_generation: int) -> CapabilityDecision:
        denied = capability_id.value in self.denied_operations
        return CapabilityDecision(
            policy_owner=self.owner_id,
            capability_generation=self.generation,
            decision_id=f"decision:{request.request_id}",
            request_id=request.request_id,
            request_fingerprint=request.fingerprint,
            requester_owner=request.source_owner,
            requester_generation=request.source_generation,
            capability_id=capability_id,
            subject_owner=request.target_owner,
            subject_id=subject_id,
            subject_generation=subject_generation,
            outcome=CapabilityDecisionKind.DENY if denied else CapabilityDecisionKind.ALLOW,
            reason_code="explicit-deny" if denied else "fake-allow",
        )

@dataclass(frozen=True, slots=True)
class FakeFocusPolicy:
    owner_id: str
    generation: int = 1
    next_outcome: FocusOutcomeKind = FocusOutcomeKind.GRANTED
    reason: str = "deterministic fake FocusPolicy decision"

    def decide(self, target: WindowRef, source_revision: int) -> FocusOutcome:
        return FocusOutcome(self.owner_id, self.generation, target, source_revision,
                            self.next_outcome, self.reason)

@dataclass(frozen=True, slots=True)
class FakeShellCompositionCoordinator:
    owner_id: str
    next_outcome: ShellCompositionOutcomeKind = ShellCompositionOutcomeKind.ACCEPTED
    reason: str = "deterministic fake Shell composition outcome"

    def compose(self, state: WindowManagerState, target: WindowRef) -> ShellProjection:
        return WindowProjectionAck(self.owner_id, target, state.revision,
                                   self.next_outcome, self.reason)

@dataclass(frozen=True, slots=True)
class FakePresentationSupervisor:
    owner_id: str
    next_outcome: PresentationOutcomeKind = PresentationOutcomeKind.COMPOSED
    reason: str = "deterministic fake Presentation outcome"

    def submit(self, projection: ShellProjection) -> PresentationOutcome:
        return PresentationOutcome(self.owner_id, projection.target,
                                   projection.source_revision,
                                   self.next_outcome, self.reason)

@dataclass(frozen=True, slots=True)
class ReplayOwners:
    app_runtime: FakeAppRuntimeOwner
    workspace: FakeWorkspaceService
    display: FakeDisplayMappingService
    capability: FakeCapabilityAuthority
    focus: FakeFocusPolicy
    shell: FakeShellCompositionCoordinator
    presentation: FakePresentationSupervisor

    def validate_for(self, state: WindowManagerState) -> None:
        expected = (
            (self.app_runtime.owner_id, state.app_runtime_owner, "App runtime"),
            (self.workspace.owner_id, state.workspace_owner, "Workspace"),
            (self.display.owner_id, state.display_owner, "DisplayMapping"),
            (self.capability.owner_id, state.policy_owner, "Capability policy"),
            (self.focus.owner_id, state.focus_owner, "FocusPolicy"),
            (self.shell.owner_id, state.shell_owner, "Shell Composition Coordinator"),
            (self.presentation.owner_id, state.presentation_owner, "Presentation"),
        )
        for actual, canonical, label in expected:
            if actual != canonical:
                raise ReplayError(f"{label} fake owner does not match canonical owner identity")
        service_owners = [self.app_runtime.owner_id, self.workspace.owner_id,
                          self.display.owner_id, self.capability.owner_id,
                          self.focus.owner_id, self.shell.owner_id, self.presentation.owner_id]
        if len(service_owners) != len(set(service_owners)):
            raise ReplayError("duplicate canonical service owner identity in fake-owner topology")
        if self.focus.generation != state.focus_policy_generation:
            raise ReplayError("FocusPolicy generation does not match current owner snapshot")
        if self.capability.generation != state.capability_policy_generation:
            raise ReplayError("Capability policy generation does not match current owner snapshot")
        if self.workspace.workspaces != state.workspaces or self.workspace.active_workspace != state.active_workspace:
            raise ReplayError("Workspace fake snapshot does not match WindowManager input snapshot")
        if self.display.mappings != state.mappings:
            raise ReplayError("Display fake snapshot does not match WindowManager input snapshot")

class WindowManagerReplay:
    """Deterministic coordinator used only for G2 fake-owner replay."""

    def __init__(self, state: WindowManagerState, owners: ReplayOwners, *, max_trace: int = 256):
        if isinstance(max_trace, bool) or not isinstance(max_trace, int) or max_trace < 1:
            raise ReplayError("max_trace must be a positive integer")
        owners.validate_for(state)
        self.state = state
        self.owners = owners
        self.max_trace = max_trace
        self._trace: tuple[ReplayTraceEntry, ...] = ()
        self._sequence = 0

    @property
    def trace(self) -> tuple[ReplayTraceEntry, ...]:
        return self._trace

    def create(self, request: RequestRef, window_ref: WindowRef, app: AppInstanceRef,
               workspace: WorkspaceRef, geometry: LogicalRect) -> ReplayReport:
        app_state = self.owners.app_runtime.state_of(app)
        self._record(self.owners.app_runtime.owner_id, "validate-instance",
                     "found" if app_state is not None else "missing", request.request_id)
        if app_state not in {AppRuntimeState.STARTING, AppRuntimeState.RUNNING}:
            return self._report(self._reject("App runtime owner rejected stale/unavailable AppInstanceRef"))
        if not self.owners.workspace.contains(workspace):
            self._record(self.owners.workspace.owner_id, "validate-workspace", "rejected", request.request_id)
            return self._report(self._reject("Workspace service rejected stale WorkspaceRef"))
        self._record(self.owners.workspace.owner_id, "validate-workspace", "accepted", request.request_id)
        if not self.owners.display.contains(geometry.mapping):
            self._record(self.owners.display.owner_id, "validate-display-mapping", "rejected", request.request_id)
            return self._report(self._reject("DisplayMapping service rejected stale mapping"))
        self._record(self.owners.display.owner_id, "validate-display-mapping", "accepted", request.request_id)
        capability_id = CapabilityId.WINDOW_CREATE
        capability = self.owners.capability.issue(request, capability_id,
                                                  window_ref.window_id, window_ref.generation)
        self._record(self.owners.capability.owner_id, "issue-capability", "issued", request.request_id)
        result = create_window(self.state, request, capability, window_ref, app,
                               workspace, geometry, app_state)
        self._record(self.state.window_owner, "create-window", result.status.value, request.request_id,
                     revision=result.state.revision)
        if result.status in {TransitionStatus.ACCEPTED, TransitionStatus.DUPLICATE}:
            self.state = result.state
        shell_projection, presentation = self._present_if_eligible(result.window_ref, request.request_id) if result.status == TransitionStatus.ACCEPTED else (None, None)
        return self._report(result, shell=shell_projection, presentation=presentation)

    def activate(self, request: RequestRef, window_ref: WindowRef) -> ReplayReport:
        capability = self.owners.capability.issue(request, CapabilityId.WINDOW_ACTIVATE,
                                                  window_ref.window_id, window_ref.generation)
        self._record(self.owners.capability.owner_id, "issue-capability", "issued", request.request_id)
        result = activate_window(self.state, request, capability, window_ref)
        self._record(self.state.window_owner, "activate-window", result.status.value, request.request_id,
                     revision=result.state.revision)
        if result.status == TransitionStatus.DEFERRED and result.workspace_request is not None:
            target_workspace = result.workspace_request.target
            try:
                workspace = self.owners.workspace.select(target_workspace)
            except ReplayError as exc:
                return self._report(self._reject(str(exc)))
            self.owners = replace(self.owners, workspace=workspace)
            self.state = update_workspace_snapshot(
                self.state, source_owner=workspace.owner_id,
                workspaces=workspace.workspaces, active_workspace=workspace.active_workspace,
            )
            self._record(workspace.owner_id, "select-workspace", "acknowledged", request.request_id,
                         revision=self.state.revision)
            result = activate_window(self.state, request, capability, window_ref)
            self._record(self.state.window_owner, "activate-window-after-workspace", result.status.value,
                         request.request_id, revision=result.state.revision)
        if result.status == TransitionStatus.ACCEPTED:
            self.state = result.state
        focus_outcome = None
        if result.focus_request is not None and result.status == TransitionStatus.ACCEPTED:
            focus_outcome = self.owners.focus.decide(window_ref, result.focus_request.source_revision)
            apply_focus_outcome(self.state, focus_outcome)
            self._record(self.owners.focus.owner_id, "focus-decision", focus_outcome.outcome.value,
                         request.request_id, revision=self.state.revision)
        shell_projection, presentation = self._present_if_eligible(window_ref, request.request_id) if result.status == TransitionStatus.ACCEPTED else (None, None)
        return self._report(result, focus=focus_outcome, shell=shell_projection, presentation=presentation)

    def move(self, request: RequestRef, window_ref: WindowRef,
             workspace: WorkspaceRef, geometry: LogicalRect) -> ReplayReport:
        if not self.owners.workspace.contains(workspace):
            self._record(self.owners.workspace.owner_id, "validate-workspace", "rejected", request.request_id)
            return self._report(self._reject("Workspace service rejected stale target WorkspaceRef"))
        self._record(self.owners.workspace.owner_id, "validate-workspace", "accepted", request.request_id)
        if not self.owners.display.contains(geometry.mapping):
            self._record(self.owners.display.owner_id, "validate-display-mapping", "rejected", request.request_id)
            return self._report(self._reject("DisplayMapping service rejected stale target mapping"))
        self._record(self.owners.display.owner_id, "validate-display-mapping", "accepted", request.request_id)
        capability = self.owners.capability.issue(request, CapabilityId.WINDOW_MOVE,
                                                  window_ref.window_id, window_ref.generation)
        self._record(self.owners.capability.owner_id, "issue-capability", "issued", request.request_id)
        result = move_window(self.state, request, capability, window_ref, workspace, geometry)
        self._record(self.state.window_owner, "move-window", result.status.value,
                     request.request_id, revision=result.state.revision)
        if result.status in {TransitionStatus.ACCEPTED, TransitionStatus.DUPLICATE}:
            self.state = result.state
        shell_projection, presentation = self._present_if_eligible(window_ref, request.request_id) if result.status == TransitionStatus.ACCEPTED else (None, None)
        return self._report(result, shell=shell_projection, presentation=presentation)

    def app_runtime_event(self, app: AppInstanceRef, runtime_state: AppRuntimeState) -> None:
        next_state = update_app_runtime(self.state, source_owner=self.owners.app_runtime.owner_id,
                                        app_instance=app, runtime_state=runtime_state)
        next_owner = self.owners.app_runtime.with_state(app, runtime_state)
        self.state = next_state
        self.owners = replace(self.owners, app_runtime=next_owner)
        self._record(self.owners.app_runtime.owner_id, "publish-app-runtime-event", runtime_state.value,
                     app.instance_id, revision=self.state.revision)

    def close(self, request: RequestRef, window_ref: WindowRef) -> ReplayReport:
        capability = self.owners.capability.issue(request, CapabilityId.WINDOW_CLOSE,
                                                  window_ref.window_id, window_ref.generation)
        self._record(self.owners.capability.owner_id, "issue-capability", "issued", request.request_id)
        result = begin_close(self.state, request, capability, window_ref)
        self._record(self.state.window_owner, "begin-close", result.status.value, request.request_id,
                     revision=result.state.revision)
        if result.status == TransitionStatus.ACCEPTED:
            self.state = complete_close(result.state, source_owner=self.state.window_owner,
                                         window_ref=window_ref)
            self._record(self.state.window_owner, "close-acknowledgement", "closed", request.request_id,
                         revision=self.state.revision)
            result = replace(result, state=self.state, reason="window close acknowledged")
        return self._report(result)

    def refresh_display(self, mappings: tuple[DisplayMappingRef, ...]) -> None:
        next_state = update_display_snapshot(self.state, source_owner=self.owners.display.owner_id,
                                             mappings=mappings)
        next_owner = replace(self.owners.display, mappings=mappings)
        self.state = next_state
        self.owners = replace(self.owners, display=next_owner)
        self._record(self.owners.display.owner_id, "publish-display-snapshot", "accepted",
                     "display-refresh", revision=self.state.revision)

    def refresh_workspace(self, workspaces: tuple[WorkspaceRef, ...],
                          active_workspace: WorkspaceRef | None) -> None:
        next_state = update_workspace_snapshot(self.state, source_owner=self.owners.workspace.owner_id,
                                                workspaces=workspaces, active_workspace=active_workspace)
        next_owner = replace(self.owners.workspace, workspaces=workspaces,
                             active_workspace=active_workspace)
        self.state = next_state
        self.owners = replace(self.owners, workspace=next_owner)
        self._record(self.owners.workspace.owner_id, "publish-workspace-snapshot", "accepted",
                     "workspace-refresh", revision=self.state.revision)

    def _present_if_eligible(self, window_ref: WindowRef | None,
                             correlation_id: str) -> tuple[ShellProjection | None, PresentationOutcome | None]:
        if window_ref is None or not self.state.is_composition_eligible(window_ref):
            return None, None
        projection = self.owners.shell.compose(self.state, window_ref)
        if projection.shell_owner != self.state.shell_owner or projection.target != window_ref:
            raise ReplayError("Shell composition projection has foreign owner or target")
        if projection.source_revision != self.state.revision:
            raise ReplayError("Shell composition projection is stale")
        self._record(self.owners.shell.owner_id, "shell-compose",
                     projection.outcome.value, correlation_id, revision=self.state.revision)
        if projection.outcome != ShellCompositionOutcomeKind.ACCEPTED:
            return projection, None
        outcome = self.owners.presentation.submit(projection)
        validate_presentation_outcome(self.state, outcome)
        self._record(self.owners.presentation.owner_id, "presentation-outcome",
                     outcome.outcome.value, correlation_id, revision=self.state.revision)
        return projection, outcome

    def _record(self, owner_id: str, action: str, status: str, correlation_id: str,
                *, revision: int | None = None) -> None:
        self._sequence += 1
        entry = ReplayTraceEntry(self._sequence, owner_id, action, status,
                                 self.state.revision if revision is None else revision,
                                 correlation_id)
        self._trace = (self._trace + (entry,))[-self.max_trace:]

    def _reject(self, reason: str) -> TransitionResult:
        return TransitionResult(self.state, TransitionStatus.REJECTED, reason)

    def _report(self, result: TransitionResult, *, focus: FocusOutcome | None = None,
                shell: ShellProjection | None = None,
                presentation: PresentationOutcome | None = None) -> ReplayReport:
        return ReplayReport(result, focus, shell, presentation, self.trace)

__all__ = [
    "FakeAppRuntimeOwner", "FakeCapabilityAuthority", "FakeDisplayMappingService",
    "FakeFocusPolicy", "FakePresentationSupervisor", "FakeShellCompositionCoordinator",
    "FakeWorkspaceService", "ReplayError", "ReplayOwners", "ReplayReport", "ReplayTraceEntry",
    "ShellCompositionOutcomeKind", "ShellProjection",
    "WindowManagerReplay",
]
