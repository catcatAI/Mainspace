"""Pure in-memory WindowManager reference model (W4.11-B/G1 + W4.11-D1 schema hardening).

This module contains immutable value types and deterministic reducers only.
It performs no I/O, process management, display probing, input capture,
filesystem access, wall-clock reads, scheduling or hardware operations.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from typing import Iterable

from runtime.spatial_contracts import (
    AppDefinitionRef, AppInstanceRef, AppRuntimeState, DisplayMappingRef,
    FocusOutcome, FocusOutcomeKind, FocusRequest, LogicalRect,
    PresentationOutcome, PresentationOutcomeKind, SPATIAL_CONTRACT_VERSION,
    SpatialContractError, WindowLifecycle, WindowRef, WindowVisibility,
    WorkspaceRef, WorkspaceSelectionRequest,
)

# Backward-compatible exception name for existing WindowManager callers.
ModelError = SpatialContractError

class TransitionStatus(str, Enum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    DEFERRED = "deferred"
    DUPLICATE = "duplicate"

class CapabilityId(str, Enum):
    WINDOW_CREATE = "PO_WINDOW_CREATE"
    WINDOW_ACTIVATE = "PO_WINDOW_ACTIVATE"
    WINDOW_MOVE = "PO_WINDOW_MOVE"
    WINDOW_VISIBILITY_SET = "PO_WINDOW_VISIBILITY_SET"
    WINDOW_CLOSE = "PO_WINDOW_CLOSE"
    WINDOW_RESTORE = "PO_WINDOW_RESTORE"
    WINDOW_QUERY = "PO_WINDOW_QUERY"

class CapabilityDecisionKind(str, Enum):
    ALLOW = "allow"
    DENY = "deny"
    DEFER = "defer"

@dataclass(frozen=True, slots=True)
class ModelLimits:
    max_windows: int = 64
    max_receipts: int = 256
    max_workspaces: int = 32
    max_displays: int = 16
    max_requesters: int = 64

    def __post_init__(self) -> None:
        for name, value in (("max_windows", self.max_windows), ("max_receipts", self.max_receipts),
                            ("max_workspaces", self.max_workspaces), ("max_displays", self.max_displays),
                            ("max_requesters", self.max_requesters)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ModelError(f"{name} must be a positive integer")

@dataclass(frozen=True, slots=True)

@dataclass(frozen=True, slots=True)

@dataclass(frozen=True, slots=True)

@dataclass(frozen=True, slots=True)

@dataclass(frozen=True, slots=True)

@dataclass(frozen=True, slots=True)

@dataclass(frozen=True, slots=True)
class RequestRef:
    request_id: str
    source_owner: str
    target_owner: str
    idempotency_key: str
    fingerprint: str
    target_generation: int = 1
    contract_version: str = "wm-model/2"
    source_generation: int = 1
    request_sequence: int = 1

    def __post_init__(self) -> None:
        for name, value in (("request id", self.request_id), ("request source owner", self.source_owner),
                            ("request target owner", self.target_owner), ("idempotency key", self.idempotency_key),
                            ("request fingerprint", self.fingerprint), ("contract version", self.contract_version)):
            _required(value, name)
        _positive_generation(self.target_generation, "request target generation")
        _positive_generation(self.source_generation, "request source generation")
        _positive_generation(self.request_sequence, "request sequence")

@dataclass(frozen=True, slots=True)
class CapabilityDecision:
    policy_owner: str
    capability_generation: int
    decision_id: str
    request_id: str
    request_fingerprint: str
    requester_owner: str
    requester_generation: int
    capability_id: CapabilityId
    subject_owner: str
    subject_id: str
    subject_generation: int
    outcome: CapabilityDecisionKind
    reason_code: str

    def __post_init__(self) -> None:
        for name, value in (("policy owner", self.policy_owner), ("decision id", self.decision_id),
                            ("request id", self.request_id), ("request fingerprint", self.request_fingerprint),
                            ("requester owner", self.requester_owner), ("subject owner", self.subject_owner),
                            ("subject id", self.subject_id), ("reason code", self.reason_code)):
            _required(value, name)
        _positive_generation(self.capability_generation, "capability generation")
        _positive_generation(self.requester_generation, "capability requester generation")
        _positive_generation(self.subject_generation, "capability subject generation")
        if not isinstance(self.capability_id, CapabilityId):
            raise ModelError("capability_id must be a stable CapabilityId")
        if not isinstance(self.outcome, CapabilityDecisionKind):
            raise ModelError("capability outcome must be ALLOW, DENY or DEFER")

@dataclass(frozen=True, slots=True)
class RestoreHint:
    """Safe declarative restore data; deliberately has no payload/handle/token field."""
    restore_key: str
    schema_version: str
    app_definition: AppDefinitionRef
    workspace: WorkspaceRef
    geometry: LogicalRect
    visibility: WindowVisibility = WindowVisibility.VISIBLE

    def __post_init__(self) -> None:
        _required(self.restore_key, "restore key")
        _required(self.schema_version, "restore schema version")
        if not isinstance(self.visibility, WindowVisibility):
            raise ModelError("restore visibility must be a WindowVisibility")

@dataclass(frozen=True, slots=True)
class WindowRecord:
    ref: WindowRef
    app_instance: AppInstanceRef
    workspace: WorkspaceRef
    geometry: LogicalRect
    lifecycle: WindowLifecycle
    visibility: WindowVisibility
    app_runtime_state: AppRuntimeState
    state_revision: int
    restore_key: str | None = None

@dataclass(frozen=True, slots=True)
class RequestReceipt:
    idempotency_key: str
    request_id: str
    source_owner: str
    source_generation: int
    request_sequence: int
    fingerprint: str
    status: TransitionStatus
    reason: str
    window_ref: WindowRef | None
    focus_request: "FocusRequest | None" = None

@dataclass(frozen=True, slots=True)
class RequestCursor:
    source_owner: str
    source_generation: int
    highest_sequence: int

    def __post_init__(self) -> None:
        _required(self.source_owner, "request cursor source owner")
        _positive_generation(self.source_generation, "request cursor source generation")
        _positive_generation(self.highest_sequence, "request cursor sequence")

@dataclass(frozen=True, slots=True)

@dataclass(frozen=True, slots=True)

@dataclass(frozen=True, slots=True)

@dataclass(frozen=True, slots=True)

@dataclass(frozen=True, slots=True)
class TransitionResult:
    state: "WindowManagerState"
    status: TransitionStatus
    reason: str
    window_ref: WindowRef | None = None
    focus_request: FocusRequest | None = None
    workspace_request: WorkspaceSelectionRequest | None = None
    duplicate: bool = False

@dataclass(frozen=True, slots=True)
class WindowManagerState:
    window_owner: str
    window_owner_generation: int
    app_runtime_owner: str
    workspace_owner: str
    display_owner: str
    policy_owner: str
    focus_owner: str
    shell_owner: str
    presentation_owner: str
    capability_policy_generation: int
    focus_policy_generation: int
    windows: tuple[WindowRecord, ...]
    workspaces: tuple[WorkspaceRef, ...]
    mappings: tuple[DisplayMappingRef, ...]
    active_workspace: WorkspaceRef | None
    active_window: WindowRef | None
    revision: int
    receipts: tuple[RequestReceipt, ...]
    request_cursors: tuple[RequestCursor, ...]
    limits: ModelLimits

    def window(self, ref: WindowRef) -> WindowRecord | None:
        return next((item for item in self.windows if item.ref == ref), None)

    def is_composition_eligible(self, ref: WindowRef) -> bool:
        """Check local prerequisites only; this is not a composed/physical visibility claim."""
        item = self.window(ref)
        return bool(
            item is not None
            and item.lifecycle == WindowLifecycle.READY
            and item.visibility == WindowVisibility.VISIBLE
            and item.app_runtime_state == AppRuntimeState.RUNNING
            and item.workspace in self.workspaces
            and item.workspace == self.active_workspace
            and item.geometry.mapping in self.mappings
        )

def create_state(
    *, window_owner: str, app_runtime_owner: str, workspace_owner: str,
    display_owner: str, policy_owner: str, focus_owner: str,
    shell_owner: str, presentation_owner: str,
    workspaces: Iterable[WorkspaceRef],
    mappings: Iterable[DisplayMappingRef], active_workspace: WorkspaceRef | None,
    limits: ModelLimits = ModelLimits(), window_owner_generation: int = 1,
    capability_policy_generation: int = 1, focus_policy_generation: int = 1,
) -> WindowManagerState:
    owners = (("window owner", window_owner), ("App runtime owner", app_runtime_owner),
              ("workspace owner", workspace_owner), ("display owner", display_owner),
              ("policy owner", policy_owner), ("focus policy owner", focus_owner),
              ("Shell composition owner", shell_owner),
              ("presentation owner", presentation_owner))
    for name, value in owners:
        _required(value, name)
    _positive_generation(window_owner_generation, "WindowManager owner generation")
    _positive_generation(capability_policy_generation, "capability policy generation")
    _positive_generation(focus_policy_generation, "focus policy generation")
    workspace_items = tuple(workspaces)
    mapping_items = tuple(mappings)
    if len(workspace_items) > limits.max_workspaces:
        raise ModelError("Workspace snapshot exceeds bounded model capacity")
    if len(mapping_items) > limits.max_displays:
        raise ModelError("DisplayMapping snapshot exceeds bounded model capacity")
    if any(item.owner_id != workspace_owner for item in workspace_items):
        raise ModelError("workspace snapshot contains a foreign owner")
    if any(item.owner_id != display_owner for item in mapping_items):
        raise ModelError("display mapping snapshot contains a foreign owner")
    _unique(workspace_items, lambda item: (item.owner_id, item.workspace_id), "workspace")
    _unique(mapping_items, lambda item: (item.owner_id, item.display_id), "display mapping")
    if active_workspace is not None and active_workspace not in workspace_items:
        raise ModelError("active workspace is not in the current Workspace service snapshot")
    return WindowManagerState(
        window_owner=window_owner,
        window_owner_generation=window_owner_generation,
        app_runtime_owner=app_runtime_owner,
        workspace_owner=workspace_owner,
        display_owner=display_owner,
        policy_owner=policy_owner,
        focus_owner=focus_owner,
        shell_owner=shell_owner,
        presentation_owner=presentation_owner,
        capability_policy_generation=capability_policy_generation,
        focus_policy_generation=focus_policy_generation,
        windows=(), workspaces=workspace_items, mappings=mapping_items,
        active_workspace=active_workspace, active_window=None, revision=0,
        receipts=(), request_cursors=(), limits=limits,
    )

def create_window(
    state: WindowManagerState, request: RequestRef, capability: CapabilityDecision,
    window_ref: WindowRef, app_instance: AppInstanceRef, workspace: WorkspaceRef,
    geometry: LogicalRect, app_runtime_state: AppRuntimeState,
    restore_hint: RestoreHint | None = None,
) -> TransitionResult:
    capability_id = CapabilityId.WINDOW_RESTORE if restore_hint is not None else CapabilityId.WINDOW_CREATE
    guard = _guard(state, request, capability, capability_id, window_ref.window_id, window_ref.generation)
    if guard is not None:
        return guard
    if window_ref.owner_id != state.window_owner:
        return _reject(state, "WindowRef has a foreign owner")
    if window_ref.generation != 1:
        return _reject(state, "a new WindowId must begin at generation 1")
    if app_instance.owner_id != state.app_runtime_owner:
        return _reject(state, "AppInstanceRef has a foreign runtime owner")
    if app_runtime_state not in {AppRuntimeState.STARTING, AppRuntimeState.RUNNING}:
        return _reject(state, "App instance is not eligible for window creation")
    if workspace.owner_id != state.workspace_owner or workspace not in state.workspaces:
        return _reject(state, "WorkspaceRef is stale or foreign")
    if geometry.mapping.owner_id != state.display_owner or geometry.mapping not in state.mappings:
        return _reject(state, "DisplayMappingRef is stale or foreign")
    if any(item.ref.window_id == window_ref.window_id for item in state.windows):
        return _reject(state, "WindowId cannot be reused")
    if len(state.windows) >= state.limits.max_windows:
        return _reject(state, "retained window-record capacity backpressure")
    visibility = WindowVisibility.VISIBLE
    restore_key = None
    if restore_hint is not None:
        if (restore_hint.app_definition.application_id != app_instance.application_id
                or restore_hint.app_definition.application_version != app_instance.application_version):
            return _reject(state, "RestoreHint App definition does not match the current AppInstanceRef")
        if restore_hint.workspace != workspace or restore_hint.geometry != geometry:
            return _reject(state, "RestoreHint workspace/geometry does not match the validated candidate")
        visibility = restore_hint.visibility
        restore_key = restore_hint.restore_key
    lifecycle = WindowLifecycle.PREPARING if app_runtime_state == AppRuntimeState.STARTING else WindowLifecycle.READY
    revision = state.revision + 1
    record = WindowRecord(window_ref, app_instance, workspace, geometry, lifecycle, visibility,
                          app_runtime_state, revision, restore_key)
    next_state = replace(state, windows=state.windows + (record,), revision=revision)
    return _commit(next_state, request, TransitionStatus.ACCEPTED, "window candidate created", window_ref)

def complete_prepare(
    state: WindowManagerState, *, source_owner: str, app_instance: AppInstanceRef,
    window_ref: WindowRef,
) -> WindowManagerState:
    if source_owner != state.app_runtime_owner or app_instance.owner_id != state.app_runtime_owner:
        raise ModelError("prepare completion must originate from the App runtime owner")
    item = state.window(window_ref)
    if item is None or item.lifecycle != WindowLifecycle.PREPARING or item.app_instance != app_instance:
        raise ModelError("window is not preparing for this exact AppInstanceRef")
    if item.app_runtime_state != AppRuntimeState.RUNNING:
        raise ModelError("App runtime has not reached RUNNING")
    updated = replace(item, lifecycle=WindowLifecycle.READY, state_revision=state.revision + 1)
    return _replace_window(state, updated)

def cancel_prepare(
    state: WindowManagerState, *, source_owner: str, window_ref: WindowRef,
) -> WindowManagerState:
    if source_owner not in {state.app_runtime_owner, state.window_owner}:
        raise ModelError("preparation cancellation must originate from an authorized owner")
    item = state.window(window_ref)
    if item is None or item.lifecycle != WindowLifecycle.PREPARING:
        raise ModelError("window is stale or preparation is no longer cancellable")
    revision = state.revision + 1
    updated = replace(item, lifecycle=WindowLifecycle.CLOSING, state_revision=revision)
    return _replace_window(state, updated)

def activate_window(
    state: WindowManagerState, request: RequestRef, capability: CapabilityDecision,
    window_ref: WindowRef,
) -> TransitionResult:
    guard = _guard(state, request, capability, CapabilityId.WINDOW_ACTIVATE,
                   window_ref.window_id, window_ref.generation)
    if guard is not None:
        return guard
    item = state.window(window_ref)
    if item is None or item.lifecycle != WindowLifecycle.READY:
        return _reject(state, "window is stale or not ready")
    if item.app_runtime_state != AppRuntimeState.RUNNING:
        return _reject(state, "App runtime is not running")
    if item.geometry.mapping not in state.mappings:
        return _reject(state, "window geometry is stale for the current DisplayMapping")
    if item.workspace not in state.workspaces:
        return _reject(state, "window WorkspaceRef is stale")
    if item.workspace != state.active_workspace:
        return TransitionResult(
            state, TransitionStatus.DEFERRED, "Workspace service must select the target workspace first",
            window_ref, workspace_request=WorkspaceSelectionRequest(item.workspace, "window activation"),
        )
    updated = replace(item, visibility=WindowVisibility.VISIBLE, state_revision=state.revision + 1)
    next_state = _replace_window(state, updated)
    next_state = replace(next_state, active_window=window_ref, revision=state.revision + 1)
    focus_request = FocusRequest(window_ref, "explicit window activation", next_state.revision)
    return _commit(next_state, request, TransitionStatus.ACCEPTED,
                   "window raised; keyboard focus remains a separate FocusPolicy decision",
                   window_ref, focus_request)

def set_visibility(
    state: WindowManagerState, request: RequestRef, capability: CapabilityDecision,
    window_ref: WindowRef, visibility: WindowVisibility,
) -> TransitionResult:
    guard = _guard(state, request, capability, CapabilityId.WINDOW_VISIBILITY_SET,
                   window_ref.window_id, window_ref.generation)
    if guard is not None:
        return guard
    item = state.window(window_ref)
    if item is None or item.lifecycle != WindowLifecycle.READY:
        return _reject(state, "window is stale or not ready")
    if not isinstance(visibility, WindowVisibility):
        return _reject(state, "invalid presentation visibility")
    revision = state.revision + 1
    updated = replace(item, visibility=visibility, state_revision=revision)
    next_state = _replace_window(state, updated)
    if visibility != WindowVisibility.VISIBLE and state.active_window == window_ref:
        next_state = replace(next_state, active_window=None)
    return _commit(next_state, request, TransitionStatus.ACCEPTED,
                   "window presentation state updated; App runtime state unchanged", window_ref)

def move_window(
    state: WindowManagerState, request: RequestRef, capability: CapabilityDecision,
    window_ref: WindowRef, workspace: WorkspaceRef, geometry: LogicalRect,
) -> TransitionResult:
    guard = _guard(state, request, capability, CapabilityId.WINDOW_MOVE,
                   window_ref.window_id, window_ref.generation)
    if guard is not None:
        return guard
    item = state.window(window_ref)
    if item is None or item.lifecycle != WindowLifecycle.READY:
        return _reject(state, "window is stale or not ready")
    if workspace.owner_id != state.workspace_owner or workspace not in state.workspaces:
        return _reject(state, "target WorkspaceRef is stale or foreign")
    if geometry.mapping.owner_id != state.display_owner or geometry.mapping not in state.mappings:
        return _reject(state, "target DisplayMappingRef is stale or foreign")
    revision = state.revision + 1
    updated = replace(item, workspace=workspace, geometry=geometry, state_revision=revision)
    next_state = _replace_window(state, updated)
    if state.active_window == window_ref and workspace != state.active_workspace:
        next_state = replace(next_state, active_window=None)
    return _commit(next_state, request, TransitionStatus.ACCEPTED,
                   "window membership and geometry updated atomically", window_ref)

def begin_close(
    state: WindowManagerState, request: RequestRef, capability: CapabilityDecision,
    window_ref: WindowRef,
) -> TransitionResult:
    guard = _guard(state, request, capability, CapabilityId.WINDOW_CLOSE,
                   window_ref.window_id, window_ref.generation)
    if guard is not None:
        return guard
    item = state.window(window_ref)
    if item is None or item.lifecycle in {WindowLifecycle.CLOSING, WindowLifecycle.CLOSED}:
        return _reject(state, "window is stale or already closing/closed")
    revision = state.revision + 1
    updated = replace(item, lifecycle=WindowLifecycle.CLOSING, state_revision=revision)
    next_state = _replace_window(state, updated)
    if state.active_window == window_ref:
        next_state = replace(next_state, active_window=None)
    return _commit(next_state, request, TransitionStatus.ACCEPTED,
                   "window close accepted; App runtime is not implicitly stopped", window_ref)

def mark_window_failed(
    state: WindowManagerState, *, source_owner: str, window_ref: WindowRef,
) -> WindowManagerState:
    if source_owner != state.window_owner:
        raise ModelError("only WindowManager owner may mark a window failed")
    item = state.window(window_ref)
    if item is None or item.lifecycle in {WindowLifecycle.CLOSED, WindowLifecycle.FAILED}:
        raise ModelError("window is stale or already terminal")
    revision = state.revision + 1
    updated = replace(item, lifecycle=WindowLifecycle.FAILED,
                      visibility=WindowVisibility.HIDDEN, state_revision=revision)
    next_state = _replace_window(state, updated)
    return replace(next_state, revision=revision,
                   active_window=None if state.active_window == window_ref else state.active_window)

def complete_close(
    state: WindowManagerState, *, source_owner: str, window_ref: WindowRef,
) -> WindowManagerState:
    if source_owner != state.window_owner:
        raise ModelError("only WindowManager owner may complete window close")
    item = state.window(window_ref)
    if item is None or item.lifecycle != WindowLifecycle.CLOSING:
        raise ModelError("window is stale or not closing")
    revision = state.revision + 1
    updated = replace(item, lifecycle=WindowLifecycle.CLOSED, state_revision=revision)
    next_state = _replace_window(state, updated)
    return replace(next_state, revision=revision,
                   active_window=None if state.active_window == window_ref else state.active_window)

def update_app_runtime(
    state: WindowManagerState, *, source_owner: str, app_instance: AppInstanceRef,
    runtime_state: AppRuntimeState,
) -> WindowManagerState:
    if source_owner != state.app_runtime_owner or app_instance.owner_id != state.app_runtime_owner:
        raise ModelError("App runtime event has a foreign owner")
    if not isinstance(runtime_state, AppRuntimeState):
        raise ModelError("invalid App runtime state")
    matching = [item for item in state.windows if item.app_instance == app_instance
                and item.lifecycle not in {WindowLifecycle.CLOSED, WindowLifecycle.FAILED}]
    if not matching:
        return state
    revision = state.revision + 1
    windows = tuple(
        replace(item, app_runtime_state=runtime_state, state_revision=revision)
        if item.app_instance == app_instance and item.lifecycle not in {WindowLifecycle.CLOSED, WindowLifecycle.FAILED}
        else item
        for item in state.windows
    )
    active = state.active_window
    if runtime_state != AppRuntimeState.RUNNING and active is not None:
        active_item = next((item for item in windows if item.ref == active), None)
        if active_item is not None and active_item.app_instance == app_instance:
            active = None
    return replace(state, windows=windows, active_window=active, revision=revision)

def update_workspace_snapshot(
    state: WindowManagerState, *, source_owner: str, workspaces: Iterable[WorkspaceRef],
    active_workspace: WorkspaceRef | None,
) -> WindowManagerState:
    if source_owner != state.workspace_owner:
        raise ModelError("Workspace snapshot has a foreign owner")
    items = tuple(workspaces)
    if any(item.owner_id != state.workspace_owner for item in items):
        raise ModelError("Workspace snapshot contains a foreign WorkspaceRef")
    _unique(items, lambda item: (item.owner_id, item.workspace_id), "workspace")
    if len(items) > state.limits.max_workspaces:
        raise ModelError("Workspace snapshot exceeds bounded model capacity")
    if active_workspace is not None and active_workspace not in items:
        raise ModelError("active workspace is not in the new Workspace snapshot")
    active = state.active_window
    active_item = state.window(active) if active is not None else None
    if active_item is not None and (active_item.workspace not in items or active_item.workspace != active_workspace):
        active = None
    return replace(state, workspaces=items, active_workspace=active_workspace,
                   active_window=active, revision=state.revision + 1)

def update_display_snapshot(
    state: WindowManagerState, *, source_owner: str, mappings: Iterable[DisplayMappingRef],
) -> WindowManagerState:
    if source_owner != state.display_owner:
        raise ModelError("DisplayMapping snapshot has a foreign owner")
    items = tuple(mappings)
    if any(item.owner_id != state.display_owner for item in items):
        raise ModelError("DisplayMapping snapshot contains a foreign owner")
    _unique(items, lambda item: (item.owner_id, item.display_id), "display mapping")
    if len(items) > state.limits.max_displays:
        raise ModelError("DisplayMapping snapshot exceeds bounded model capacity")
    active = state.active_window
    active_item = state.window(active) if active is not None else None
    if active_item is not None and active_item.geometry.mapping not in items:
        active = None
    return replace(state, mappings=items, active_window=active, revision=state.revision + 1)

def update_window_owner_generation(
    state: WindowManagerState, *, source_owner: str, generation: int,
) -> WindowManagerState:
    if source_owner != state.window_owner:
        raise ModelError("WindowManager owner generation update has a foreign owner")
    _positive_generation(generation, "WindowManager owner generation")
    if generation <= state.window_owner_generation:
        raise ModelError("WindowManager owner generation must advance monotonically")
    return replace(state, window_owner_generation=generation, revision=state.revision + 1)

def update_capability_policy_generation(
    state: WindowManagerState, *, source_owner: str, generation: int,
) -> WindowManagerState:
    if source_owner != state.policy_owner:
        raise ModelError("capability policy generation update has a foreign owner")
    _positive_generation(generation, "capability policy generation")
    if generation <= state.capability_policy_generation:
        raise ModelError("capability policy generation must advance monotonically")
    return replace(state, capability_policy_generation=generation, revision=state.revision + 1)

def update_focus_policy_generation(
    state: WindowManagerState, *, source_owner: str, generation: int,
) -> WindowManagerState:
    if source_owner != state.focus_owner:
        raise ModelError("FocusPolicy generation update has a foreign owner")
    _positive_generation(generation, "focus policy generation")
    if generation <= state.focus_policy_generation:
        raise ModelError("FocusPolicy generation must advance monotonically")
    return replace(state, focus_policy_generation=generation, revision=state.revision + 1)

def apply_focus_outcome(state: WindowManagerState, outcome: FocusOutcome) -> FocusOutcome:
    """Validate a FocusPolicy projection without mutating WindowManager state."""
    if outcome.policy_owner != state.focus_owner:
        raise ModelError("focus outcome has a foreign FocusPolicy owner")
    if outcome.focus_generation != state.focus_policy_generation:
        raise ModelError("focus outcome is stale")
    if state.window(outcome.target) is None:
        raise ModelError("focus outcome targets a stale WindowRef")
    if outcome.source_revision != state.revision:
        raise ModelError("focus outcome refers to a stale WindowManager revision")
    return outcome

def validate_presentation_outcome(state: WindowManagerState, outcome: PresentationOutcome) -> PresentationOutcome:
    """Validate a Shell/Presentation projection; never infer physical visibility."""
    if outcome.presentation_owner != state.presentation_owner:
        raise ModelError("presentation outcome has a foreign owner")
    if outcome.source_revision != state.revision:
        raise ModelError("presentation outcome refers to a stale/future WindowManager revision")
    if state.window(outcome.target) is None:
        raise ModelError("presentation outcome targets a stale WindowRef")
    return outcome

def _guard(state: WindowManagerState, request: RequestRef, capability: CapabilityDecision,
           capability_id: CapabilityId, subject_id: str,
           subject_generation: int) -> TransitionResult | None:
    if request.target_owner != state.window_owner:
        return _reject(state, "request target is not WindowManager")
    if request.target_generation != state.window_owner_generation:
        return _reject(state, "request targets a stale WindowManager owner generation")
    if request.contract_version != "wm-model/2":
        return _reject(state, "unsupported WindowManager request contract version")
    if capability.policy_owner != state.policy_owner:
        return _reject(state, "capability decision has a foreign issuer owner")
    if capability.requester_owner != request.source_owner or capability.requester_generation != request.source_generation:
        return _reject(state, "capability decision is not bound to the request source identity")
    if capability.request_id != request.request_id or capability.request_fingerprint != request.fingerprint:
        return _reject(state, "capability decision is not bound to the exact request identity/fingerprint")
    if capability.capability_generation != state.capability_policy_generation:
        return _reject(state, "capability decision is stale")
    if capability.capability_id != capability_id:
        return _reject(state, "capability decision does not match the stable capability ID")
    if (capability.subject_owner != state.window_owner or capability.subject_id != subject_id
            or capability.subject_generation != subject_generation):
        return _reject(state, "capability decision does not match the exact subject identity/generation")
    if capability.outcome != CapabilityDecisionKind.ALLOW:
        return _reject(state, f"capability decision is {capability.outcome.value}: {capability.reason_code}")
    for receipt in state.receipts:
        if receipt.idempotency_key == request.idempotency_key:
            if (receipt.request_id != request.request_id or receipt.fingerprint != request.fingerprint
                    or receipt.source_owner != request.source_owner
                    or receipt.source_generation != request.source_generation):
                return _reject(state, "idempotency key reused with a different request identity/fingerprint")
            return TransitionResult(state, TransitionStatus.DUPLICATE, receipt.reason,
                                    receipt.window_ref, receipt.focus_request, duplicate=True)
    matching_cursors = [cursor for cursor in state.request_cursors
                        if cursor.source_owner == request.source_owner]
    if matching_cursors:
        latest = max(matching_cursors, key=lambda cursor: cursor.source_generation)
        if request.source_generation < latest.source_generation:
            return _reject(state, "request source owner generation is stale")
        if request.source_generation == latest.source_generation and request.request_sequence <= latest.highest_sequence:
            return _reject(state, "request sequence is stale or already consumed")
    elif len(state.request_cursors) >= state.limits.max_requesters:
        return _reject(state, "requester cursor capacity backpressure")
    return None

def _commit(state: WindowManagerState, request: RequestRef, status: TransitionStatus,
            reason: str, window_ref: WindowRef | None,
            focus_request: FocusRequest | None = None) -> TransitionResult:
    receipt = RequestReceipt(request.idempotency_key, request.request_id,
                             request.source_owner, request.source_generation,
                             request.request_sequence, request.fingerprint,
                             status, reason, window_ref, focus_request)
    receipts = (state.receipts + (receipt,))[-state.limits.max_receipts:]
    cursors = tuple(cursor for cursor in state.request_cursors
                    if cursor.source_owner != request.source_owner)
    cursors = cursors + (RequestCursor(request.source_owner, request.source_generation,
                                       request.request_sequence),)
    next_state = replace(state, receipts=receipts, request_cursors=cursors)
    return TransitionResult(next_state, status, reason, window_ref, focus_request)

def _replace_window(state: WindowManagerState, updated: WindowRecord) -> WindowManagerState:
    windows = tuple(updated if item.ref == updated.ref else item for item in state.windows)
    return replace(state, windows=windows, revision=state.revision + 1)

def _reject(state: WindowManagerState, reason: str) -> TransitionResult:
    return TransitionResult(state, TransitionStatus.REJECTED, reason)

def _required(value: object, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ModelError(f"{name} must be a non-empty string")
    if len(value.encode("utf-8")) > 256:
        raise ModelError(f"{name} exceeds the 256-byte model limit")

def _positive_generation(value: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ModelError(f"{name} must be a positive integer")

def _unique(items: tuple, key, name: str) -> None:
    values = [key(item) for item in items]
    if len(values) != len(set(values)):
        raise ModelError(f"duplicate {name} identity in owner snapshot")

__all__ = [
    "AppDefinitionRef", "AppInstanceRef", "AppRuntimeState", "CapabilityDecision",
    "CapabilityDecisionKind", "CapabilityId",
    "DisplayMappingRef", "FocusOutcome", "FocusOutcomeKind", "FocusRequest", "LogicalRect",
    "ModelError", "ModelLimits", "PresentationOutcome", "PresentationOutcomeKind",
    "RequestCursor",
    "RequestRef", "RestoreHint", "TransitionResult", "TransitionStatus", "WindowLifecycle",
    "WindowManagerState", "WindowRecord", "WindowRef", "WindowVisibility", "WorkspaceRef",
    "SPATIAL_CONTRACT_VERSION", "SpatialContractError",
    "WorkspaceSelectionRequest", "activate_window", "begin_close", "complete_close",
    "cancel_prepare", "complete_prepare", "create_state", "create_window", "mark_window_failed", "move_window", "set_visibility",
    "update_app_runtime", "update_capability_policy_generation", "update_display_snapshot",
    "update_focus_policy_generation", "update_window_owner_generation",
    "update_workspace_snapshot", "validate_presentation_outcome",
]
