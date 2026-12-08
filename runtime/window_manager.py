"""Bounded in-process WindowManager façade (W4.11-D2B).

This module owns one immutable WindowManagerState reference and serializes
pure reducer commits with a process-local RLock. It does not call external
owners, perform I/O, launch processes, create workers or touch hardware.
"""
from __future__ import annotations

from dataclasses import dataclass
from threading import RLock
from runtime.composition_freshness import freshness_serialized

from runtime.spatial_contracts import (
    AppInstanceRef, AppRuntimeState, DisplayMappingRef, FocusOutcome,
    FocusRequest, LogicalRect, PresentationOutcome, WindowLifecycle,
    WindowProjection, WindowProjectionAck, WindowProjectionOutcome,
    WindowRef, WindowVisibility, WorkspaceRef, WorkspaceSelectionRequest,
)
from runtime.window_manager_model import (
    CapabilityDecision, ModelError, RequestRef, RestoreHint, TransitionResult,
    TransitionStatus, WindowManagerState, activate_window as reduce_activate_window,
    apply_focus_outcome as reduce_apply_focus_outcome,
    begin_close as reduce_begin_close,
    cancel_prepare as reduce_cancel_prepare,
    complete_close as reduce_complete_close,
    complete_prepare as reduce_complete_prepare,
    create_window as reduce_create_window,
    mark_window_failed as reduce_mark_window_failed,
    move_window as reduce_move_window,
    set_visibility as reduce_set_visibility,
    update_app_runtime as reduce_update_app_runtime,
    update_capability_policy_generation as reduce_capability_generation,
    update_display_snapshot as reduce_display_snapshot,
    update_focus_policy_generation as reduce_focus_generation,
    update_window_owner_generation as reduce_window_owner_generation,
    update_workspace_snapshot as reduce_workspace_snapshot,
    validate_presentation_outcome as reduce_validate_presentation_outcome,
)

@dataclass(frozen=True, slots=True)
class RuntimeOperationResult:
    transition: TransitionResult
    projection: WindowProjection | None

    @property
    def status(self) -> TransitionStatus:
        return self.transition.status

    @property
    def focus_request(self) -> FocusRequest | None:
        return self.transition.focus_request

    @property
    def workspace_request(self) -> WorkspaceSelectionRequest | None:
        return self.transition.workspace_request

@dataclass(frozen=True, slots=True)
class RuntimeUpdateResult:
    state: WindowManagerState
    projections: tuple[WindowProjection, ...]

class WindowManagerService:
    """Synchronous, in-process façade over accepted immutable reducers."""

    def __init__(self, initial_state: WindowManagerState, *, freshness_gate=None):
        if not isinstance(initial_state, WindowManagerState):
            raise ModelError("initial_state must be a WindowManagerState")
        self._freshness_gate = freshness_gate
        self._state = initial_state
        self._lock = RLock()

    def snapshot(self) -> WindowManagerState:
        with self._lock:
            return self._state

    @freshness_serialized
    def create_window(
        self, request: RequestRef, capability: CapabilityDecision,
        window_ref: WindowRef, app_instance: AppInstanceRef,
        workspace: WorkspaceRef, geometry: LogicalRect,
        app_runtime_state: AppRuntimeState, restore_hint: RestoreHint | None = None,
    ) -> RuntimeOperationResult:
        with self._lock:
            result = reduce_create_window(
                self._state, request, capability, window_ref, app_instance,
                workspace, geometry, app_runtime_state, restore_hint,
            )
            self._adopt_transition(result)
            projection = self._projection(window_ref) if result.status == TransitionStatus.ACCEPTED else None
            return RuntimeOperationResult(result, projection)

    @freshness_serialized
    def complete_prepare(self, *, source_owner: str, app_instance: AppInstanceRef,
                         window_ref: WindowRef) -> RuntimeUpdateResult:
        with self._lock:
            self._state = reduce_complete_prepare(
                self._state, source_owner=source_owner,
                app_instance=app_instance, window_ref=window_ref,
            )
            return self._update_result((window_ref,))

    @freshness_serialized
    def cancel_prepare(self, *, source_owner: str, window_ref: WindowRef) -> RuntimeUpdateResult:
        with self._lock:
            self._state = reduce_cancel_prepare(
                self._state, source_owner=source_owner, window_ref=window_ref,
            )
            return self._update_result((window_ref,))

    @freshness_serialized
    def activate_window(self, request: RequestRef, capability: CapabilityDecision,
                        window_ref: WindowRef) -> RuntimeOperationResult:
        with self._lock:
            result = reduce_activate_window(self._state, request, capability, window_ref)
            self._adopt_transition(result)
            projection = self._projection(window_ref) if result.status == TransitionStatus.ACCEPTED else None
            return RuntimeOperationResult(result, projection)

    @freshness_serialized
    def set_visibility(self, request: RequestRef, capability: CapabilityDecision,
                       window_ref: WindowRef, visibility: WindowVisibility) -> RuntimeOperationResult:
        with self._lock:
            result = reduce_set_visibility(self._state, request, capability, window_ref, visibility)
            self._adopt_transition(result)
            projection = self._projection(window_ref) if result.status == TransitionStatus.ACCEPTED else None
            return RuntimeOperationResult(result, projection)

    @freshness_serialized
    def move_window(self, request: RequestRef, capability: CapabilityDecision,
                    window_ref: WindowRef, workspace: WorkspaceRef,
                    geometry: LogicalRect) -> RuntimeOperationResult:
        with self._lock:
            result = reduce_move_window(self._state, request, capability,
                                        window_ref, workspace, geometry)
            self._adopt_transition(result)
            projection = self._projection(window_ref) if result.status == TransitionStatus.ACCEPTED else None
            return RuntimeOperationResult(result, projection)

    @freshness_serialized
    def begin_close(self, request: RequestRef, capability: CapabilityDecision,
                    window_ref: WindowRef) -> RuntimeOperationResult:
        with self._lock:
            result = reduce_begin_close(self._state, request, capability, window_ref)
            self._adopt_transition(result)
            projection = self._projection(window_ref) if result.status == TransitionStatus.ACCEPTED else None
            return RuntimeOperationResult(result, projection)

    @freshness_serialized
    def complete_close(self, *, source_owner: str, window_ref: WindowRef) -> RuntimeUpdateResult:
        with self._lock:
            self._state = reduce_complete_close(
                self._state, source_owner=source_owner, window_ref=window_ref,
            )
            return self._update_result((window_ref,))

    @freshness_serialized
    def mark_window_failed(self, *, source_owner: str, window_ref: WindowRef) -> RuntimeUpdateResult:
        with self._lock:
            self._state = reduce_mark_window_failed(
                self._state, source_owner=source_owner, window_ref=window_ref,
            )
            return self._update_result((window_ref,))

    @freshness_serialized
    def update_app_runtime(self, *, source_owner: str, app_instance: AppInstanceRef,
                           runtime_state: AppRuntimeState) -> RuntimeUpdateResult:
        with self._lock:
            next_state = reduce_update_app_runtime(
                self._state, source_owner=source_owner,
                app_instance=app_instance, runtime_state=runtime_state,
            )
            changed = tuple(
                item.ref for item in next_state.windows
                if item.app_instance == app_instance and item.state_revision == next_state.revision
            )
            self._state = next_state
            return self._update_result(changed)

    @freshness_serialized
    def update_workspace_snapshot(self, *, source_owner: str,
                                  workspaces: tuple[WorkspaceRef, ...],
                                  active_workspace: WorkspaceRef | None) -> RuntimeUpdateResult:
        with self._lock:
            next_state = reduce_workspace_snapshot(
                self._state, source_owner=source_owner,
                workspaces=workspaces, active_workspace=active_workspace,
            )
            self._state = next_state
            return self._update_result(tuple(item.ref for item in next_state.windows))

    @freshness_serialized
    def update_display_snapshot(self, *, source_owner: str,
                                mappings: tuple[DisplayMappingRef, ...]) -> RuntimeUpdateResult:
        with self._lock:
            next_state = reduce_display_snapshot(
                self._state, source_owner=source_owner, mappings=mappings,
            )
            self._state = next_state
            return self._update_result(tuple(item.ref for item in next_state.windows))

    @freshness_serialized
    def update_window_owner_generation(self, *, source_owner: str,
                                       generation: int) -> WindowManagerState:
        with self._lock:
            self._state = reduce_window_owner_generation(
                self._state, source_owner=source_owner, generation=generation,
            )
            return self._state

    @freshness_serialized
    def update_capability_policy_generation(self, *, source_owner: str,
                                            generation: int) -> WindowManagerState:
        with self._lock:
            self._state = reduce_capability_generation(
                self._state, source_owner=source_owner, generation=generation,
            )
            return self._state

    @freshness_serialized
    def update_focus_policy_generation(self, *, source_owner: str,
                                       generation: int) -> WindowManagerState:
        with self._lock:
            self._state = reduce_focus_generation(
                self._state, source_owner=source_owner, generation=generation,
            )
            return self._state

    def validate_focus_outcome(self, outcome: FocusOutcome) -> FocusOutcome:
        with self._lock:
            return reduce_apply_focus_outcome(self._state, outcome)

    def validate_window_projection(self, acknowledgement: WindowProjectionAck) -> WindowProjectionAck:
        with self._lock:
            if acknowledgement.shell_owner != self._state.shell_owner:
                raise ModelError("WindowProjection acknowledgement has a foreign Shell owner")
            if acknowledgement.source_revision != self._state.revision:
                raise ModelError("WindowProjection acknowledgement is stale")
            if self._state.window(acknowledgement.target) is None:
                raise ModelError("WindowProjection acknowledgement targets a stale WindowRef")
            return acknowledgement

    def validate_presentation_outcome(self, outcome: PresentationOutcome) -> PresentationOutcome:
        with self._lock:
            return reduce_validate_presentation_outcome(self._state, outcome)

    def _adopt_transition(self, result: TransitionResult) -> None:
        if result.status == TransitionStatus.ACCEPTED:
            self._state = result.state

    def _projection(self, ref: WindowRef) -> WindowProjection | None:
        item = self._state.window(ref)
        if item is None:
            return None
        return WindowProjection(
            shell_owner=self._state.shell_owner,
            window_owner=self._state.window_owner,
            window_owner_generation=self._state.window_owner_generation,
            target=item.ref,
            source_revision=self._state.revision,
            app_instance=item.app_instance,
            workspace=item.workspace,
            geometry=item.geometry,
            lifecycle=item.lifecycle,
            visibility=item.visibility,
            app_runtime_state=item.app_runtime_state,
            composition_eligible=self._state.is_composition_eligible(ref),
        )

    def _update_result(self, refs: tuple[WindowRef, ...]) -> RuntimeUpdateResult:
        projections = tuple(
            projection for ref in refs
            if (projection := self._projection(ref)) is not None
        )
        return RuntimeUpdateResult(self._state, projections)

__all__ = [
    "RuntimeOperationResult", "RuntimeUpdateResult", "WindowManagerService",
    "WindowProjection", "WindowProjectionAck", "WindowProjectionOutcome",
]
