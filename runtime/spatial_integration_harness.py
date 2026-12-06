"""Bounded single-thread orchestration across accepted spatial software owners.

This harness is not a canonical owner or a global transaction coordinator. It
captures immutable owner snapshots, invokes one owner at a time, and records
explicit propagation results. It performs no I/O, scheduling or hardware work.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from runtime.app_lifecycle_adapter import (
    AdapterApplyStatus, AppLifecycleAdapter, AppLifecycleAdapterSnapshot,
)
from runtime.display_mapping import (
    DisplayMappingDescriptor, DisplayMappingOperation, DisplayMappingProvider,
    DisplayMappingRequestRef, DisplayMappingStatus, display_mapping_fingerprint,
)
from runtime.focus_policy import FocusPolicy
from runtime.graph.application_supervisor import (
    GraphApplicationSupervisor, LifecycleReadStatus,
)
from runtime.policy import PolicyModule
from runtime.policy_capability import PolicyCapabilityAdapter
from runtime.presentation_supervisor import PresentationSupervisor
from runtime.shell_composition import ShellCompositionCoordinator
from runtime.spatial_contracts import (
    AppRuntimeState, DisplayMappingRef, FocusOutcomeKind, FocusTargetKind,
    FocusTransitionOutcome, FocusTransitionRequest, PresentationOutcome,
    PresentationOutcomeKind, ShellCompositionAck, ShellCompositionOutcome,
    WorkspaceRef,
)
from runtime.window_manager import WindowManagerService
from runtime.window_manager_model import WindowManagerState
from runtime.workspace_service import (
    WorkspaceCapabilityId, WorkspaceMutationStatus, WorkspaceRequestRef,
    WorkspaceService,
)


class SpatialIntegrationError(RuntimeError):
    """A cross-owner step failed; completed upstream commits are not rolled back."""


class IntegrationStepStatus(str, Enum):
    APPLIED = "applied"
    DUPLICATE = "duplicate"
    RESET_REQUIRED = "reset_required"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class PropagationReceipt:
    domain: str
    source_owner: str
    source_generation: int | None
    source_revision: int
    target_revision: int
    status: IntegrationStepStatus


@dataclass(frozen=True, slots=True)
class LifecyclePropagation:
    status: AdapterApplyStatus
    adapter_snapshot: AppLifecycleAdapterSnapshot
    window_manager_revision: int
    updated_instances: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PresentationHandoff:
    composition_ack: ShellCompositionAck
    submit_result: Any
    presentation_snapshot: Any
    mapping: DisplayMappingRef
    source_revision: int


class SpatialIntegrationHarness:
    """Coordinates actual owners in one caller thread; never owns their state."""

    MAX_LIFECYCLE_UPDATES = 256

    def __init__(
        self, *, workspace: WorkspaceService, display_mapping: DisplayMappingProvider,
        policy: PolicyModule, window_manager: WindowManagerService,
        focus: FocusPolicy, shell: ShellCompositionCoordinator,
        supervisor: GraphApplicationSupervisor, lifecycle_adapter: AppLifecycleAdapter,
        presentation: PresentationSupervisor,
    ) -> None:
        dependencies = (
            ("workspace", workspace, WorkspaceService),
            ("display_mapping", display_mapping, DisplayMappingProvider),
            ("policy", policy, PolicyModule),
            ("window_manager", window_manager, WindowManagerService),
            ("focus", focus, FocusPolicy),
            ("shell", shell, ShellCompositionCoordinator),
            ("supervisor", supervisor, GraphApplicationSupervisor),
            ("lifecycle_adapter", lifecycle_adapter, AppLifecycleAdapter),
            ("presentation", presentation, PresentationSupervisor),
        )
        for name, value, expected in dependencies:
            if not isinstance(value, expected):
                raise TypeError(f"{name} must be the canonical {expected.__name__}")
        self.workspace = workspace
        self.display_mapping = display_mapping
        self.policy = policy
        self.window_manager = window_manager
        self.focus = focus
        self.shell = shell
        self.supervisor = supervisor
        self.lifecycle_adapter = lifecycle_adapter
        self.presentation = presentation
        self._mapping_sequence = 0
        wm_state = window_manager.snapshot()
        workspace_snapshot = workspace.snapshot()
        mapping_state = display_mapping.snapshot()
        focus_snapshot = focus.snapshot()
        lifecycle_snapshot = supervisor.lifecycle_snapshot()
        identity_pairs = (
            (workspace_snapshot.owner_id, wm_state.workspace_owner, "Workspace"),
            (mapping_state.owner_id, wm_state.display_owner, "DisplayMapping"),
            (policy.owner_id, wm_state.policy_owner, "Capability Policy"),
            (focus_snapshot.owner_id, wm_state.focus_owner, "FocusPolicy"),
            (lifecycle_snapshot.owner_id, wm_state.app_runtime_owner, "App lifecycle"),
        )
        for actual, expected, label in identity_pairs:
            if actual != expected:
                raise SpatialIntegrationError(f"{label} owner identity does not match WindowManager")
        if (focus_snapshot.generation != wm_state.focus_policy_generation
                or wm_state.capability_policy_generation != policy.policy_generation):
            raise SpatialIntegrationError("initial policy/focus generation bindings do not match WindowManager")
        if (workspace_snapshot.workspaces != wm_state.workspaces
                or workspace_snapshot.active_workspace != wm_state.active_workspace):
            raise SpatialIntegrationError("initial Workspace snapshot is not synchronized to WindowManager")
        if tuple(item.ref for item in mapping_state.snapshots) != wm_state.mappings:
            raise SpatialIntegrationError("initial DisplayMapping catalog is not synchronized to WindowManager")
        # WorkspaceService does not expose policy_generation in its public snapshot;
        # construction requires it to be initialized at the current PolicyModule generation.
        self._workspace_policy_generation = policy.policy_generation
        self._wm_policy_generation = wm_state.capability_policy_generation
        self._last_workspace_revision = workspace_snapshot.revision
        self._last_mapping_revision = mapping_state.revision

    def propagate_policy_generation(self) -> PropagationReceipt:
        """Propagate an effective PolicyModule generation to both consumers."""
        generation = self.policy.policy_generation
        if generation < self._workspace_policy_generation or generation < self._wm_policy_generation:
            raise SpatialIntegrationError("policy generation regressed behind a consumer")
        completed: list[str] = []
        changed = False
        try:
            if generation > self._workspace_policy_generation:
                self.workspace.update_policy_generation(
                    source_owner=self.policy.owner_id, generation=generation,
                )
                self._workspace_policy_generation = generation
                changed = True
            completed.append("workspace")
            if generation > self._wm_policy_generation:
                wm_state = self.window_manager.update_capability_policy_generation(
                    source_owner=self.policy.owner_id, generation=generation,
                )
                self._wm_policy_generation = generation
                changed = True
            else:
                wm_state = self.window_manager.snapshot()
            completed.append("window_manager")
        except Exception as exc:
            raise SpatialIntegrationError(
                f"policy generation propagation incomplete after {completed}: {exc}"
            ) from exc
        return PropagationReceipt(
            "policy", self.policy.owner_id, None, generation,
            wm_state.revision, IntegrationStepStatus.APPLIED if changed else IntegrationStepStatus.DUPLICATE,
        )

    def propagate_workspace_snapshot(self) -> PropagationReceipt:
        snapshot = self.workspace.snapshot()
        if snapshot.revision < self._last_workspace_revision:
            raise SpatialIntegrationError("Workspace snapshot revision regressed")
        if snapshot.revision == self._last_workspace_revision:
            state = self.window_manager.snapshot()
            if state.workspaces == snapshot.workspaces and state.active_workspace == snapshot.active_workspace:
                return PropagationReceipt("workspace", snapshot.owner_id, snapshot.owner_generation,
                                          snapshot.revision, state.revision, IntegrationStepStatus.DUPLICATE)
        try:
            result = self.window_manager.update_workspace_snapshot(
                source_owner=snapshot.owner_id, workspaces=snapshot.workspaces,
                active_workspace=snapshot.active_workspace,
            )
        except Exception as exc:
            raise SpatialIntegrationError(f"Workspace committed but WM propagation failed: {exc}") from exc
        state = self.window_manager.snapshot()
        if state.workspaces != snapshot.workspaces or state.active_workspace != snapshot.active_workspace:
            raise SpatialIntegrationError("WindowManager did not adopt the exact Workspace snapshot")
        status = IntegrationStepStatus.DUPLICATE if snapshot.revision == self._last_workspace_revision else IntegrationStepStatus.APPLIED
        self._last_workspace_revision = snapshot.revision
        return PropagationReceipt("workspace", snapshot.owner_id, snapshot.owner_generation,
                                  snapshot.revision, state.revision, status)

    def propagate_display_mappings(self) -> PropagationReceipt:
        snapshot = self.display_mapping.snapshot()
        if snapshot.revision < self._last_mapping_revision:
            raise SpatialIntegrationError("DisplayMapping provider revision regressed")
        refs = tuple(item.ref for item in snapshot.snapshots)
        if snapshot.revision == self._last_mapping_revision:
            state = self.window_manager.snapshot()
            if state.mappings == refs:
                return PropagationReceipt("display_mapping", snapshot.owner_id, snapshot.owner_generation,
                                          snapshot.revision, state.revision, IntegrationStepStatus.DUPLICATE)
        try:
            self.window_manager.update_display_snapshot(source_owner=snapshot.owner_id, mappings=refs)
        except Exception as exc:
            raise SpatialIntegrationError(f"DisplayMapping committed but WM propagation failed: {exc}") from exc
        state = self.window_manager.snapshot()
        if state.mappings != refs:
            raise SpatialIntegrationError("WindowManager did not adopt the exact mapping-ref catalog")
        status = IntegrationStepStatus.DUPLICATE if snapshot.revision == self._last_mapping_revision else IntegrationStepStatus.APPLIED
        self._last_mapping_revision = snapshot.revision
        return PropagationReceipt("display_mapping", snapshot.owner_id, snapshot.owner_generation,
                                  snapshot.revision, state.revision, status)

    def publish_mapping(self, descriptor: DisplayMappingDescriptor) -> PropagationReceipt:
        provider_state = self.display_mapping.snapshot()
        self._mapping_sequence += 1
        source_revision = provider_state.revision + 1
        request = DisplayMappingRequestRef(
            request_id=f"integration-display-publish-{self._mapping_sequence}",
            source_owner=provider_state.trusted_source_owner,
            source_generation=provider_state.trusted_source_generation,
            source_revision=source_revision,
            target_owner=provider_state.owner_id,
            target_generation=provider_state.owner_generation,
            request_sequence=self._mapping_sequence,
            idempotency_key=f"integration-display-idem-{self._mapping_sequence}",
            fingerprint=display_mapping_fingerprint(DisplayMappingOperation.PUBLISH,
                                                    descriptor.display_id, descriptor),
            operation=DisplayMappingOperation.PUBLISH,
            display_id=descriptor.display_id,
        )
        result = self.display_mapping.publish(request, descriptor)
        if result.status not in {DisplayMappingStatus.ACCEPTED, DisplayMappingStatus.DUPLICATE}:
            raise SpatialIntegrationError(f"DisplayMapping publish rejected: {result.reason}")
        return self.propagate_display_mappings()

    def invalidate_mapping(self, display_id: str) -> PropagationReceipt:
        provider_state = self.display_mapping.snapshot()
        self._mapping_sequence += 1
        source_revision = provider_state.revision + 1
        request = DisplayMappingRequestRef(
            request_id=f"integration-display-invalidate-{self._mapping_sequence}",
            source_owner=provider_state.trusted_source_owner,
            source_generation=provider_state.trusted_source_generation,
            source_revision=source_revision,
            target_owner=provider_state.owner_id,
            target_generation=provider_state.owner_generation,
            request_sequence=self._mapping_sequence,
            idempotency_key=f"integration-display-idem-{self._mapping_sequence}",
            fingerprint=display_mapping_fingerprint(DisplayMappingOperation.INVALIDATE,
                                                    display_id, None),
            operation=DisplayMappingOperation.INVALIDATE,
            display_id=display_id,
        )
        result = self.display_mapping.invalidate(request)
        if result.status not in {DisplayMappingStatus.ACCEPTED, DisplayMappingStatus.DUPLICATE}:
            raise SpatialIntegrationError(f"DisplayMapping invalidation rejected: {result.reason}")
        return self.propagate_display_mappings()

    def create_workspace(self, request: WorkspaceRequestRef, target: WorkspaceRef,
                        display_name: str):
        decision = self.policy_adapter.decide_workspace(
            request, WorkspaceCapabilityId.CREATE, target,
        )
        result = self.workspace.create_workspace(
            request, decision, target.workspace_id, display_name,
        )
        if result.status in {WorkspaceMutationStatus.ACCEPTED, WorkspaceMutationStatus.DUPLICATE}:
            self.propagate_workspace_snapshot()
        return result

    def reorder_workspace(self, request: WorkspaceRequestRef, target: WorkspaceRef,
                          before: WorkspaceRef | None):
        decision = self.policy_adapter.decide_workspace(
            request, WorkspaceCapabilityId.REORDER, target,
        )
        result = self.workspace.reorder_workspace(request, decision, target, before)
        if result.status in {WorkspaceMutationStatus.ACCEPTED, WorkspaceMutationStatus.DUPLICATE}:
            self.propagate_workspace_snapshot()
        return result

    def select_workspace(self, request: WorkspaceRequestRef, target: WorkspaceRef):
        decision = self.policy_adapter.decide_workspace(
            request, WorkspaceCapabilityId.SELECT, target,
        )
        result = self.workspace.select_workspace(request, decision, target)
        if result.status in {WorkspaceMutationStatus.ACCEPTED, WorkspaceMutationStatus.DUPLICATE}:
            self.propagate_workspace_snapshot()
        return result

    @property
    def policy_adapter(self) -> PolicyCapabilityAdapter:
        return PolicyCapabilityAdapter(self.policy)

    def apply_lifecycle_snapshot(self) -> LifecyclePropagation:
        snapshot = self.supervisor.lifecycle_snapshot()
        status = self.lifecycle_adapter.apply_snapshot(snapshot)
        if status == AdapterApplyStatus.DUPLICATE:
            return LifecyclePropagation(status, self.lifecycle_adapter.snapshot(),
                                        self.window_manager.snapshot().revision, ())
        return self._propagate_lifecycle_records(status)

    def apply_lifecycle_events(self, cursor: int):
        previous_adapter_revision = self.lifecycle_adapter.source_revision
        batch = self.supervisor.lifecycle_events_since(cursor)
        if batch.status in {LifecycleReadStatus.GAP, LifecycleReadStatus.STALE}:
            return LifecyclePropagation(
                AdapterApplyStatus.RESET_REQUIRED, self.lifecycle_adapter.snapshot(),
                self.window_manager.snapshot().revision, (),
            )
        status = self.lifecycle_adapter.apply_events(batch)
        if status == AdapterApplyStatus.RESET_REQUIRED:
            return LifecyclePropagation(status, self.lifecycle_adapter.snapshot(),
                                        self.window_manager.snapshot().revision, ())
        if status == AdapterApplyStatus.DUPLICATE:
            return LifecyclePropagation(status, self.lifecycle_adapter.snapshot(),
                                        self.window_manager.snapshot().revision, ())
        return self._propagate_lifecycle_records(status, after_revision=previous_adapter_revision)

    def _propagate_lifecycle_records(self, status: AdapterApplyStatus,
                                     after_revision: int = -1) -> LifecyclePropagation:
        adapter_snapshot = self.lifecycle_adapter.snapshot()
        if len(adapter_snapshot.records) > self.MAX_LIFECYCLE_UPDATES:
            raise SpatialIntegrationError("lifecycle propagation exceeds harness update bound")
        updated: list[str] = []
        for record in adapter_snapshot.records:
            if record.source_revision <= after_revision:
                continue
            try:
                self.window_manager.update_app_runtime(
                    source_owner=adapter_snapshot.owner_id,
                    app_instance=record.app_instance, runtime_state=record.runtime_state,
                )
            except Exception as exc:
                raise SpatialIntegrationError(
                    f"lifecycle adapter committed through revision {adapter_snapshot.source_revision}; "
                    f"WindowManager propagation failed for {record.app_instance.instance_id}: {exc}"
                ) from exc
            updated.append(record.app_instance.instance_id)
        return LifecyclePropagation(status, adapter_snapshot,
                                    self.window_manager.snapshot().revision, tuple(updated))

    def compose(self, display_id: str, *, transaction_id: str,
                transaction_sequence: int, idempotency_key: str) -> ShellCompositionAck:
        wm_state = self.window_manager.snapshot()
        mapping = self.display_mapping.get_mapping(display_id)
        if mapping is None:
            raise SpatialIntegrationError(f"no authoritative mapping snapshot for {display_id}")
        if mapping.ref not in wm_state.mappings:
            raise SpatialIntegrationError("WindowManager has not adopted the exact DisplayMappingRef")
        transaction = self.shell.make_transaction_ref(
            transaction_id=transaction_id, transaction_sequence=transaction_sequence,
            idempotency_key=idempotency_key, wm_state=wm_state, mapping_snapshot=mapping,
        )
        ack = self.shell.submit(transaction, wm_state=wm_state, mapping_snapshot=mapping)
        if ack.transaction != transaction:
            raise SpatialIntegrationError("Shell acknowledgement does not bind the submitted transaction")
        return ack

    def refresh_focus_inputs(self):
        shell_snapshot = self.shell.snapshot()
        if shell_snapshot is None:
            raise SpatialIntegrationError("Shell must publish a composition before focus scope is consumed")
        wm_state = self.window_manager.snapshot()
        return self.focus.update_inputs(wm_state=wm_state, scope=shell_snapshot.focus_scope)

    def transition_focus(self, request: FocusTransitionRequest) -> FocusTransitionOutcome:
        outcome = self.focus.transition(request)
        if outcome.outcome in {FocusOutcomeKind.GRANTED, FocusOutcomeKind.PREEMPTED}:
            if outcome.target.kind == FocusTargetKind.WINDOW:
                compatibility = self.focus.compatibility_outcome(outcome)
                self.window_manager.validate_focus_outcome(compatibility)
        return outcome

    def handoff_presentation(self, acknowledgement: ShellCompositionAck, *,
                             mapping: DisplayMappingRef, application_id: str,
                             frame: Any, now: float) -> PresentationHandoff:
        if acknowledgement.outcome not in {ShellCompositionOutcome.COMMITTED,
                                             ShellCompositionOutcome.DUPLICATE}:
            raise SpatialIntegrationError("Presentation requires an accepted Shell composition acknowledgement")
        shell_snapshot = self.shell.snapshot()
        if shell_snapshot is None or acknowledgement.composition_revision > shell_snapshot.composition_revision:
            raise SpatialIntegrationError("Shell acknowledgement is not present in current composition state")
        transaction = acknowledgement.transaction
        if transaction.display_mapping != mapping:
            raise SpatialIntegrationError("Presentation mapping differs from Shell transaction mapping")
        matching_display = next((item for item in shell_snapshot.displays
                                 if item.mapping == mapping
                                 and item.source_revision == transaction.source_revision), None)
        if matching_display is None:
            raise SpatialIntegrationError("Shell snapshot does not retain this mapping/source revision pair")
        if not any(projection.app_instance.application_id == application_id
                   and projection.composition_eligible
                   for projection in matching_display.projections):
            raise SpatialIntegrationError("application has no eligible projection in the acknowledged Shell composition")
        result = self.presentation.submit_frame(application_id, frame, now=now)
        snapshot = self.presentation.snapshot()
        return PresentationHandoff(acknowledgement, result, snapshot, mapping,
                                   transaction.source_revision)

    def validate_presentation_outcome(self, outcome: PresentationOutcome) -> PresentationOutcome:
        """Validate an explicitly supplied WM outcome; no outcome is inferred from a frame."""
        if outcome.outcome not in {PresentationOutcomeKind.PENDING,
                                   PresentationOutcomeKind.COMPOSED,
                                   PresentationOutcomeKind.UNAVAILABLE,
                                   PresentationOutcomeKind.REJECTED}:
            raise SpatialIntegrationError("unknown Presentation outcome")
        return self.window_manager.validate_presentation_outcome(outcome)


__all__ = [
    "IntegrationStepStatus", "LifecyclePropagation", "PresentationHandoff",
    "PropagationReceipt", "SpatialIntegrationError", "SpatialIntegrationHarness",
]
