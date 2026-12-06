"""Explicit pure in-memory tests for the W4.11-D2B runtime façade."""
from dataclasses import FrozenInstanceError

import pytest

from runtime.window_manager import (
    WindowManagerService, WindowProjectionAck, WindowProjectionOutcome,
)
from runtime.window_manager_model import (
    AppDefinitionRef, AppInstanceRef, AppRuntimeState, CapabilityDecision,
    CapabilityDecisionKind, CapabilityId, DisplayMappingRef, FocusOutcome,
    FocusOutcomeKind, LogicalRect, ModelError, ModelLimits, PresentationOutcome,
    PresentationOutcomeKind, RequestRef, RestoreHint, TransitionStatus,
    WindowLifecycle, WindowRef, WindowVisibility, WorkspaceRef, create_state,
)


WINDOW_OWNER = "window-manager"
APP_OWNER = "app-runtime"
WORKSPACE_OWNER = "workspace-service"
DISPLAY_OWNER = "display-service"
POLICY_OWNER = "capability-policy"
FOCUS_OWNER = "focus-policy"
SHELL_OWNER = "shell-composition"
PRESENTATION_OWNER = "presentation-supervisor"
_SEQUENCE = 0


def make_service(*, max_windows=8, max_receipts=32, max_requesters=8):
    ws1 = WorkspaceRef(WORKSPACE_OWNER, "workspace-1", 1)
    ws2 = WorkspaceRef(WORKSPACE_OWNER, "workspace-2", 1)
    display = DisplayMappingRef(DISPLAY_OWNER, "display-1", 1)
    state = create_state(
        window_owner=WINDOW_OWNER, app_runtime_owner=APP_OWNER,
        workspace_owner=WORKSPACE_OWNER, display_owner=DISPLAY_OWNER,
        policy_owner=POLICY_OWNER, focus_owner=FOCUS_OWNER,
        shell_owner=SHELL_OWNER, presentation_owner=PRESENTATION_OWNER,
        workspaces=(ws1, ws2), mappings=(display,), active_workspace=ws1,
        limits=ModelLimits(max_windows=max_windows, max_receipts=max_receipts,
                           max_requesters=max_requesters),
    )
    return WindowManagerService(state), ws1, ws2, display


def app_and_window(name="1", *, workspace=None, display=None):
    app = AppInstanceRef(APP_OWNER, f"instance-{name}", 1, f"app-{name}", "1.0")
    window = WindowRef(WINDOW_OWNER, f"window-{name}", 1)
    geometry = LogicalRect("workspace-logical", 10, 20, 400, 300, display)
    return app, window, geometry


def request(action, name="1", *, source_owner="user-session",
            source_generation=1, target_generation=1):
    global _SEQUENCE
    _SEQUENCE += 1
    return RequestRef(
        f"request-{action}-{name}", source_owner, WINDOW_OWNER,
        f"idem-{action}-{name}", f"fingerprint-{action}-{name}",
        target_generation, "wm-model/2", source_generation, _SEQUENCE,
    )


_CAPABILITIES = {
    "create": CapabilityId.WINDOW_CREATE,
    "restore": CapabilityId.WINDOW_RESTORE,
    "activate": CapabilityId.WINDOW_ACTIVATE,
    "move": CapabilityId.WINDOW_MOVE,
    "visibility": CapabilityId.WINDOW_VISIBILITY_SET,
    "close": CapabilityId.WINDOW_CLOSE,
}


def grant(req, operation, window, *, generation=1, outcome=CapabilityDecisionKind.ALLOW):
    return CapabilityDecision(
        policy_owner=POLICY_OWNER,
        capability_generation=generation,
        decision_id=f"decision:{req.request_id}",
        request_id=req.request_id,
        request_fingerprint=req.fingerprint,
        requester_owner=req.source_owner,
        requester_generation=req.source_generation,
        capability_id=_CAPABILITIES[operation],
        subject_owner=WINDOW_OWNER,
        subject_id=window.window_id,
        subject_generation=window.generation,
        outcome=outcome,
        reason_code="test-decision",
    )


def create_ready(service, workspace, display, name="1"):
    app, window, geometry = app_and_window(name, workspace=workspace, display=display)
    req = request("create", name)
    result = service.create_window(req, grant(req, "create", window), window,
                                   app, workspace, geometry, AppRuntimeState.RUNNING)
    assert result.status == TransitionStatus.ACCEPTED
    return app, window, geometry, result


def test_snapshot_returns_immutable_canonical_state():
    service, _, _, _ = make_service()
    state = service.snapshot()
    assert state is service.snapshot()
    with pytest.raises(FrozenInstanceError):
        state.revision = 99


def test_create_commits_and_returns_revision_bound_shell_projection():
    service, ws, _, display = make_service()
    app, window, geometry = app_and_window("create", workspace=ws, display=display)
    req = request("create", "create")
    result = service.create_window(req, grant(req, "create", window), window,
                                   app, ws, geometry, AppRuntimeState.RUNNING)
    assert result.status == TransitionStatus.ACCEPTED
    projection = result.projection
    assert projection.shell_owner == SHELL_OWNER
    assert projection.target == window
    assert projection.source_revision == service.snapshot().revision
    assert projection.geometry == geometry
    assert projection.composition_eligible is True


def test_denied_capability_does_not_mutate_state_or_emit_projection():
    service, ws, _, display = make_service()
    app, window, geometry = app_and_window("denied", workspace=ws, display=display)
    req = request("create", "denied")
    before = service.snapshot()
    denied = grant(req, "create", window, outcome=CapabilityDecisionKind.DENY)
    result = service.create_window(req, denied, window, app, ws, geometry, AppRuntimeState.RUNNING)
    assert result.status == TransitionStatus.REJECTED
    assert result.projection is None
    assert service.snapshot() is before


def test_duplicate_request_returns_duplicate_without_second_projection():
    service, ws, _, display = make_service()
    app, window, geometry = app_and_window("duplicate", workspace=ws, display=display)
    req = request("create", "duplicate")
    decision = grant(req, "create", window)
    first = service.create_window(req, decision, window, app, ws, geometry, AppRuntimeState.RUNNING)
    revision = service.snapshot().revision
    second = service.create_window(req, decision, window, app, ws, geometry, AppRuntimeState.RUNNING)
    assert first.status == TransitionStatus.ACCEPTED
    assert second.status == TransitionStatus.DUPLICATE
    assert second.projection is None
    assert service.snapshot().revision == revision
    assert len(service.snapshot().windows) == 1


def test_activation_returns_focus_request_but_does_not_commit_keyboard_focus():
    service, ws, _, display = make_service()
    _, window, _, _ = create_ready(service, ws, display)
    req = request("activate", "1")
    result = service.activate_window(req, grant(req, "activate", window), window)
    assert result.status == TransitionStatus.ACCEPTED
    assert result.focus_request.target == window
    assert result.projection is not None
    assert not hasattr(service.snapshot(), "keyboard_focus")
    focus = FocusOutcome(FOCUS_OWNER, 1, window, service.snapshot().revision,
                         FocusOutcomeKind.GRANTED, "fake focus grant")
    assert service.validate_focus_outcome(focus) == focus


def test_other_workspace_activation_is_deferred_until_owner_snapshot_ack():
    service, ws1, ws2, display = make_service()
    app, window, geometry = app_and_window("other-workspace", workspace=ws2, display=display)
    create_req = request("create", "other-workspace")
    service.create_window(create_req, grant(create_req, "create", window), window,
                          app, ws2, geometry, AppRuntimeState.RUNNING)
    activate_req = request("activate", "other-workspace")
    capability = grant(activate_req, "activate", window)
    before = service.snapshot()
    deferred = service.activate_window(activate_req, capability, window)
    assert deferred.status == TransitionStatus.DEFERRED
    assert deferred.workspace_request.target == ws2
    assert deferred.projection is None
    assert service.snapshot() is before
    updated = service.update_workspace_snapshot(
        source_owner=WORKSPACE_OWNER, workspaces=(ws1, ws2), active_workspace=ws2)
    assert updated.state.active_workspace == ws2
    retried = service.activate_window(activate_req, capability, window)
    assert retried.status == TransitionStatus.ACCEPTED
    assert retried.focus_request.target == window


def test_move_commits_workspace_and_geometry_together():
    service, ws1, ws2, display = make_service()
    _, window, _, _ = create_ready(service, ws1, display)
    geometry = LogicalRect("workspace-logical", 50, 60, 500, 350, display)
    req = request("move", "1")
    result = service.move_window(req, grant(req, "move", window), window, ws2, geometry)
    assert result.status == TransitionStatus.ACCEPTED
    assert result.projection.workspace == ws2
    assert result.projection.geometry == geometry
    assert service.snapshot().window(window).workspace == ws2


def test_minimize_emits_projection_without_claiming_composition_eligibility():
    service, ws, _, display = make_service()
    _, window, _, _ = create_ready(service, ws, display)
    req = request("visibility", "minimize")
    result = service.set_visibility(req, grant(req, "visibility", window),
                                   window, WindowVisibility.MINIMIZED)
    assert result.status == TransitionStatus.ACCEPTED
    assert result.projection.visibility == WindowVisibility.MINIMIZED
    assert result.projection.composition_eligible is False
    assert service.snapshot().window(window).app_runtime_state == AppRuntimeState.RUNNING


def test_begin_close_and_close_ack_are_separate_owner_transitions():
    service, ws, _, display = make_service()
    _, window, _, _ = create_ready(service, ws, display)
    req = request("close", "1")
    closing = service.begin_close(req, grant(req, "close", window), window)
    assert closing.status == TransitionStatus.ACCEPTED
    assert closing.projection.lifecycle == WindowLifecycle.CLOSING
    closed = service.complete_close(source_owner=WINDOW_OWNER, window_ref=window)
    assert closed.state.window(window).lifecycle == WindowLifecycle.CLOSED
    assert closed.projections[0].lifecycle == WindowLifecycle.CLOSED


def test_app_runtime_failure_projects_unavailable_without_destroying_window():
    service, ws, _, display = make_service()
    app, window, _, _ = create_ready(service, ws, display)
    result = service.update_app_runtime(source_owner=APP_OWNER, app_instance=app,
                                        runtime_state=AppRuntimeState.FAILED)
    item = service.snapshot().window(window)
    assert item.lifecycle == WindowLifecycle.READY
    assert item.app_runtime_state == AppRuntimeState.FAILED
    assert result.projections[0].composition_eligible is False


def test_prepare_completion_is_an_app_runtime_owner_event():
    service, ws, _, display = make_service()
    app, window, geometry = app_and_window("prepare", workspace=ws, display=display)
    req = request("create", "prepare")
    service.create_window(req, grant(req, "create", window), window, app, ws,
                          geometry, AppRuntimeState.STARTING)
    service.update_app_runtime(source_owner=APP_OWNER, app_instance=app,
                               runtime_state=AppRuntimeState.RUNNING)
    result = service.complete_prepare(source_owner=APP_OWNER,
                                      app_instance=app, window_ref=window)
    assert result.state.window(window).lifecycle == WindowLifecycle.READY
    assert result.projections[0].composition_eligible is True


def test_prepare_cancel_is_owner_controlled_and_fences_late_completion():
    service, ws, _, display = make_service()
    app, window, geometry = app_and_window("cancel-prepare", workspace=ws, display=display)
    req = request("create", "cancel-prepare")
    service.create_window(req, grant(req, "create", window), window, app, ws,
                          geometry, AppRuntimeState.STARTING)
    cancelled = service.cancel_prepare(source_owner=APP_OWNER, window_ref=window)
    assert cancelled.state.window(window).lifecycle == WindowLifecycle.CLOSING
    with pytest.raises(ModelError):
        service.complete_prepare(source_owner=APP_OWNER, app_instance=app, window_ref=window)


def test_invalid_workspace_snapshot_rolls_back_runtime_state_reference():
    service, ws, _, _ = make_service()
    before = service.snapshot()
    with pytest.raises(ModelError):
        service.update_workspace_snapshot(source_owner=WORKSPACE_OWNER,
                                          workspaces=(WorkspaceRef("foreign", "x", 1),),
                                          active_workspace=None)
    assert service.snapshot() is before


def test_invalid_display_snapshot_rolls_back_runtime_state_reference():
    service, _, _, _ = make_service()
    before = service.snapshot()
    with pytest.raises(ModelError):
        service.update_display_snapshot(source_owner=DISPLAY_OWNER,
                                        mappings=(DisplayMappingRef("foreign", "x", 1),))
    assert service.snapshot() is before


def test_display_mapping_replacement_emits_noneligible_projection_for_old_geometry():
    service, ws, _, display = make_service()
    _, window, _, _ = create_ready(service, ws, display)
    replacement = DisplayMappingRef(DISPLAY_OWNER, display.display_id, 2)
    update = service.update_display_snapshot(source_owner=DISPLAY_OWNER, mappings=(replacement,))
    assert update.projections[0].composition_eligible is False
    assert update.projections[0].geometry.mapping == display


def test_focus_policy_generation_and_capability_policy_generation_are_independent():
    service, _, _, _ = make_service()
    cap_state = service.update_capability_policy_generation(source_owner=POLICY_OWNER, generation=2)
    assert cap_state.capability_policy_generation == 2
    assert cap_state.focus_policy_generation == 1
    focus_state = service.update_focus_policy_generation(source_owner=FOCUS_OWNER, generation=3)
    assert focus_state.capability_policy_generation == 2
    assert focus_state.focus_policy_generation == 3


def test_stale_focus_outcome_is_rejected_after_state_revision_changes():
    service, ws, _, display = make_service()
    _, window, _, _ = create_ready(service, ws, display)
    stale = FocusOutcome(FOCUS_OWNER, 1, window, service.snapshot().revision,
                         FocusOutcomeKind.GRANTED, "old decision")
    service.update_focus_policy_generation(source_owner=FOCUS_OWNER, generation=2)
    with pytest.raises(ModelError):
        service.validate_focus_outcome(stale)


def test_shell_projection_ack_requires_exact_owner_and_revision():
    service, ws, _, display = make_service()
    _, window, _, result = create_ready(service, ws, display)
    ack = WindowProjectionAck(SHELL_OWNER, window, result.projection.source_revision,
                              WindowProjectionOutcome.ACCEPTED, "shell accepted")
    assert service.validate_window_projection(ack) == ack
    foreign = WindowProjectionAck("foreign-shell", window, ack.source_revision,
                                  WindowProjectionOutcome.ACCEPTED, "forged")
    with pytest.raises(ModelError):
        service.validate_window_projection(foreign)


def test_stale_shell_projection_ack_is_rejected():
    service, ws, _, display = make_service()
    _, window, _, result = create_ready(service, ws, display)
    ack = WindowProjectionAck(SHELL_OWNER, window, result.projection.source_revision,
                              WindowProjectionOutcome.ACCEPTED, "delayed shell ack")
    service.update_focus_policy_generation(source_owner=FOCUS_OWNER, generation=2)
    with pytest.raises(ModelError):
        service.validate_window_projection(ack)


def test_presentation_outcome_is_validated_separately_from_shell_ack():
    service, ws, _, display = make_service()
    _, window, _, result = create_ready(service, ws, display)
    outcome = PresentationOutcome(PRESENTATION_OWNER, window, result.projection.source_revision,
                                 PresentationOutcomeKind.PENDING, "awaiting composition")
    assert service.validate_presentation_outcome(outcome) == outcome
    assert not hasattr(service.snapshot(), "physical_visibility")


def test_stale_presentation_outcome_is_rejected():
    service, ws, _, display = make_service()
    _, window, _, result = create_ready(service, ws, display)
    stale = PresentationOutcome(PRESENTATION_OWNER, window, result.projection.source_revision,
                                PresentationOutcomeKind.COMPOSED, "late frame")
    service.update_window_owner_generation(source_owner=WINDOW_OWNER, generation=2)
    with pytest.raises(ModelError):
        service.validate_presentation_outcome(stale)


def test_owner_generation_update_fences_old_target_requests():
    service, ws, _, display = make_service()
    app, window, geometry = app_and_window("owner-gen", workspace=ws, display=display)
    service.update_window_owner_generation(source_owner=WINDOW_OWNER, generation=2)
    old = request("create", "owner-old", target_generation=1)
    rejected = service.create_window(old, grant(old, "create", window), window,
                                     app, ws, geometry, AppRuntimeState.RUNNING)
    assert rejected.status == TransitionStatus.REJECTED
    new = request("create", "owner-new", target_generation=2)
    accepted = service.create_window(new, grant(new, "create", window), window,
                                     app, ws, geometry, AppRuntimeState.RUNNING)
    assert accepted.status == TransitionStatus.ACCEPTED
    assert accepted.projection.window_owner_generation == 2


def test_capability_policy_revocation_fences_old_grant_without_state_mutation():
    service, ws, _, display = make_service()
    app, window, geometry = app_and_window("cap-revoke", workspace=ws, display=display)
    req = request("create", "cap-revoke")
    old_grant = grant(req, "create", window)
    service.update_capability_policy_generation(source_owner=POLICY_OWNER, generation=2)
    before = service.snapshot()
    result = service.create_window(req, old_grant, window, app, ws, geometry, AppRuntimeState.RUNNING)
    assert result.status == TransitionStatus.REJECTED
    assert service.snapshot() is before


def test_request_replay_after_receipt_eviction_remains_fenced():
    service, ws, _, display = make_service(max_receipts=1)
    _, window, _, _ = create_ready(service, ws, display, "receipt-ring")
    first = request("visibility", "first")
    first_grant = grant(first, "visibility", window)
    service.set_visibility(first, first_grant, window, WindowVisibility.HIDDEN)
    second = request("visibility", "second")
    service.set_visibility(second, grant(second, "visibility", window),
                           window, WindowVisibility.VISIBLE)
    before = service.snapshot()
    replay = service.set_visibility(first, first_grant, window, WindowVisibility.HIDDEN)
    assert replay.status == TransitionStatus.REJECTED
    assert service.snapshot() is before


def test_service_lock_is_reentrant_for_nested_snapshot_reads():
    service, _, _, _ = make_service()
    with service._lock:
        assert service.snapshot() is service._state


def test_runtime_has_no_external_owner_clients_or_background_worker():
    service, _, _, _ = make_service()
    assert not hasattr(service, "_policy_client")
    assert not hasattr(service, "_graph_client")
    assert not hasattr(service, "_display_client")
    assert not hasattr(service, "_focus_worker")
    assert not hasattr(service, "_presentation_worker")


def test_restore_uses_declarative_hint_and_restore_capability_id():
    service, ws, _, display = make_service()
    app, window, geometry = app_and_window("restore", workspace=ws, display=display)
    definition = AppDefinitionRef("app-registry", app.application_id,
                                   app.application_version, "catalog-hash-v1")
    hint = RestoreHint("restore-key", "restore-v1", definition, ws,
                       geometry, WindowVisibility.MINIMIZED)
    req = request("restore", "restore")
    result = service.create_window(req, grant(req, "restore", window), window,
                                   app, ws, geometry, AppRuntimeState.RUNNING, hint)
    assert result.status == TransitionStatus.ACCEPTED
    assert result.projection.visibility == WindowVisibility.MINIMIZED
    assert result.projection.composition_eligible is False
    assert service.snapshot().window(window).restore_key == "restore-key"


def test_window_failure_is_owner_published_and_preserves_app_runtime_state():
    service, ws, _, display = make_service()
    _, window, _, _ = create_ready(service, ws, display, "window-failure")
    result = service.mark_window_failed(source_owner=WINDOW_OWNER, window_ref=window)
    item = service.snapshot().window(window)
    assert item.lifecycle == WindowLifecycle.FAILED
    assert item.app_runtime_state == AppRuntimeState.RUNNING
    assert result.projections[0].composition_eligible is False


def test_window_projection_is_frozen_and_rejects_untyped_state_fields():
    service, ws, _, display = make_service()
    _, window, _, result = create_ready(service, ws, display, "projection-immutable")
    projection = result.projection
    with pytest.raises(FrozenInstanceError):
        projection.visibility = WindowVisibility.HIDDEN
