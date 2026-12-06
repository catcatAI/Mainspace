"""Explicit pure in-memory G1 tests for W4.11-B WindowManager model."""
from dataclasses import replace

import pytest

from runtime.window_manager_model import (
    AppDefinitionRef, AppInstanceRef, AppRuntimeState, CapabilityDecision,
    CapabilityDecisionKind, CapabilityId,
    DisplayMappingRef, FocusOutcome, FocusOutcomeKind, LogicalRect, ModelError, ModelLimits,
    PresentationOutcome, PresentationOutcomeKind, RequestRef,
    RestoreHint, TransitionStatus, WindowLifecycle, WindowRef, WindowVisibility, cancel_prepare,
    WorkspaceRef, activate_window, begin_close, complete_close, complete_prepare,
    apply_focus_outcome, create_state, create_window, mark_window_failed, move_window,
    set_visibility, update_app_runtime, update_capability_policy_generation,
    update_display_snapshot, update_focus_policy_generation, update_window_owner_generation,
    update_workspace_snapshot,
    validate_presentation_outcome,
)


WINDOW_OWNER = "window-manager"
APP_OWNER = "app-runtime"
WORKSPACE_OWNER = "workspace-service"
DISPLAY_OWNER = "display-service"
POLICY_OWNER = "capability-policy"
FOCUS_OWNER = "focus-policy"
SHELL_OWNER = "shell-composition"
PRESENTATION_OWNER = "presentation-supervisor"


def setup_state(*, max_windows=8, max_receipts=32):
    ws1 = WorkspaceRef(WORKSPACE_OWNER, "workspace-1", 1)
    ws2 = WorkspaceRef(WORKSPACE_OWNER, "workspace-2", 1)
    display = DisplayMappingRef(DISPLAY_OWNER, "display-1", 1)
    state = create_state(
        window_owner=WINDOW_OWNER, app_runtime_owner=APP_OWNER,
        workspace_owner=WORKSPACE_OWNER, display_owner=DISPLAY_OWNER,
        policy_owner=POLICY_OWNER, focus_owner=FOCUS_OWNER,
        shell_owner=SHELL_OWNER, presentation_owner=PRESENTATION_OWNER,
        workspaces=(ws1, ws2), mappings=(display,),
        active_workspace=ws1, limits=ModelLimits(max_windows, max_receipts),
    )
    return state, ws1, ws2, display


def refs(n="1", *, workspace=None, display=None, app_state=AppRuntimeState.RUNNING):
    app = AppInstanceRef(APP_OWNER, f"instance-{n}", 1, f"app-{n}", "1.0")
    win = WindowRef(WINDOW_OWNER, f"window-{n}", 1)
    geometry = LogicalRect("workspace-logical", 10, 20, 400, 300, display)
    return app, win, workspace, geometry, app_state


_REQUEST_SEQUENCE_BY_KEY = {}
_LAST_REQUEST = None


def request(operation, n="1", *, fingerprint=None, target=WINDOW_OWNER,
            source_generation=1, target_generation=1):
    global _LAST_REQUEST
    key = (operation, n, source_generation)
    if key not in _REQUEST_SEQUENCE_BY_KEY:
        _REQUEST_SEQUENCE_BY_KEY[key] = len(_REQUEST_SEQUENCE_BY_KEY) + 1
    result = RequestRef(
        f"req-{operation}-{n}", "user-session", target,
        f"idem-{operation}-{n}", fingerprint or f"fp-{operation}-{n}",
        target_generation, "wm-model/2", source_generation,
        _REQUEST_SEQUENCE_BY_KEY[key],
    )
    _LAST_REQUEST = result
    return result


_CAPABILITY_IDS = {
    "window.create": CapabilityId.WINDOW_CREATE,
    "window.activate": CapabilityId.WINDOW_ACTIVATE,
    "window.move": CapabilityId.WINDOW_MOVE,
    "window.visibility.set": CapabilityId.WINDOW_VISIBILITY_SET,
    "window.close": CapabilityId.WINDOW_CLOSE,
    "window.restore": CapabilityId.WINDOW_RESTORE,
}


def grant(operation, subject_id, *, generation=1, allowed=True, subject_generation=1):
    if _LAST_REQUEST is None:
        raise AssertionError("grant() must follow request()")
    return CapabilityDecision(
        POLICY_OWNER, generation, f"decision:{_LAST_REQUEST.request_id}",
        _LAST_REQUEST.request_id, _LAST_REQUEST.fingerprint,
        _LAST_REQUEST.source_owner, _LAST_REQUEST.source_generation,
        _CAPABILITY_IDS[operation], WINDOW_OWNER, subject_id, subject_generation,
        CapabilityDecisionKind.ALLOW if allowed else CapabilityDecisionKind.DENY,
        "test-allow" if allowed else "test-deny",
    )


def create_ready(state, workspace, display, n="1"):
    app, win, _, geometry, runtime = refs(n, workspace=workspace, display=display)
    result = create_window(state, request("create", n), grant("window.create", win.window_id),
                           win, app, workspace, geometry, runtime)
    assert result.status == TransitionStatus.ACCEPTED
    return result.state, app, win, geometry


def test_create_valid_window_has_stable_owner_identity():
    state, ws, _, display = setup_state()
    state, app, win, geometry = create_ready(state, ws, display)
    item = state.window(win)
    assert item is not None and item.lifecycle == WindowLifecycle.READY
    assert item.app_instance == app and item.geometry == geometry
    assert state.is_composition_eligible(win)


def test_starting_app_creates_preparing_window_then_ready():
    state, ws, _, display = setup_state()
    app, win, _, geometry, _ = refs("2", workspace=ws, display=display)
    result = create_window(state, request("create", "2"), grant("window.create", win.window_id),
                           win, app, ws, geometry, AppRuntimeState.STARTING)
    assert result.status == TransitionStatus.ACCEPTED
    assert result.state.window(win).lifecycle == WindowLifecycle.PREPARING
    running = update_app_runtime(result.state, source_owner=APP_OWNER,
                                 app_instance=app, runtime_state=AppRuntimeState.RUNNING)
    completed = complete_prepare(running, source_owner=APP_OWNER,
                                 app_instance=app, window_ref=win)
    assert completed.window(win).lifecycle == WindowLifecycle.READY


def test_reject_stale_workspace_ref():
    state, ws, _, display = setup_state()
    stale = WorkspaceRef(WORKSPACE_OWNER, ws.workspace_id, 2)
    app, win, _, geometry, runtime = refs("3", workspace=stale, display=display)
    result = create_window(state, request("create", "3"), grant("window.create", win.window_id),
                           win, app, stale, geometry, runtime)
    assert result.status == TransitionStatus.REJECTED
    assert result.state is state


def test_reject_stale_display_mapping_ref():
    state, ws, _, display = setup_state()
    stale = DisplayMappingRef(DISPLAY_OWNER, display.display_id, 2)
    app, win, _, geometry, runtime = refs("4", workspace=ws, display=stale)
    result = create_window(state, request("create", "4"), grant("window.create", win.window_id),
                           win, app, ws, geometry, runtime)
    assert result.status == TransitionStatus.REJECTED


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_reject_non_finite_geometry(value):
    display = DisplayMappingRef(DISPLAY_OWNER, "display", 1)
    with pytest.raises(ModelError):
        LogicalRect("space", value, 0, 100, 100, display)


def test_reject_non_positive_geometry():
    display = DisplayMappingRef(DISPLAY_OWNER, "display", 1)
    with pytest.raises(ModelError):
        LogicalRect("space", 0, 0, 0, 100, display)


def test_window_id_is_never_reused_even_after_close():
    state, ws, _, display = setup_state()
    state, _, win, _ = create_ready(state, ws, display)
    closing = begin_close(state, request("close", "1"), grant("window.close", win.window_id), win)
    closed = complete_close(closing.state, source_owner=WINDOW_OWNER, window_ref=win)
    app, _, _, geometry, runtime = refs("again", workspace=ws, display=display)
    reused = WindowRef(WINDOW_OWNER, win.window_id, 1)
    result = create_window(closed, request("create", "again"), grant("window.create", reused.window_id),
                           reused, app, ws, geometry, runtime)
    assert result.status == TransitionStatus.REJECTED


def test_window_capacity_backpressure_precedes_publication():
    state, ws, _, display = setup_state(max_windows=1)
    state, _, _, _ = create_ready(state, ws, display)
    app, win, _, geometry, runtime = refs("capacity", workspace=ws, display=display)
    result = create_window(state, request("create", "capacity"), grant("window.create", win.window_id),
                           win, app, ws, geometry, runtime)
    assert result.status == TransitionStatus.REJECTED
    assert len(result.state.windows) == 1


def test_capability_denial_does_not_mutate_state():
    state, ws, _, display = setup_state()
    app, win, _, geometry, runtime = refs("deny", workspace=ws, display=display)
    result = create_window(state, request("create", "deny"), grant("window.create", win.window_id, allowed=False),
                           win, app, ws, geometry, runtime)
    assert result.status == TransitionStatus.REJECTED
    assert result.state is state


def test_activation_returns_focus_request_without_committing_keyboard_focus():
    state, ws, _, display = setup_state()
    state, _, win, _ = create_ready(state, ws, display)
    result = activate_window(state, request("activate", "1"), grant("window.activate", win.window_id), win)
    assert result.status == TransitionStatus.ACCEPTED
    assert result.focus_request.target == win
    assert result.state.active_window == win
    assert not hasattr(result.state, "keyboard_focus")


def test_activation_in_other_workspace_is_deferred_to_workspace_owner():
    state, ws1, ws2, display = setup_state()
    app, win, _, geometry, runtime = refs("other-ws", workspace=ws2, display=display)
    created = create_window(state, request("create", "other-ws"), grant("window.create", win.window_id),
                            win, app, ws2, geometry, runtime)
    result = activate_window(created.state, request("activate", "other-ws"),
                             grant("window.activate", win.window_id), win)
    assert result.status == TransitionStatus.DEFERRED
    assert result.workspace_request.target == ws2
    assert result.state.active_workspace == ws1
    assert result.state.active_window is None


def test_minimize_and_hide_do_not_change_app_runtime_state():
    state, ws, _, display = setup_state()
    state, app, win, _ = create_ready(state, ws, display)
    result = set_visibility(state, request("minimize", "1"),
                            grant("window.visibility.set", win.window_id),
                            win, WindowVisibility.MINIMIZED)
    item = result.state.window(win)
    assert item.visibility == WindowVisibility.MINIMIZED
    assert item.app_runtime_state == AppRuntimeState.RUNNING
    assert item.lifecycle == WindowLifecycle.READY


def test_move_changes_window_membership_and_geometry_atomically():
    state, ws1, ws2, display = setup_state()
    state, app, win, _ = create_ready(state, ws1, display)
    new_geometry = LogicalRect("workspace-logical", 50, 60, 500, 350, display)
    result = move_window(state, request("move", "1"), grant("window.move", win.window_id),
                         win, ws2, new_geometry)
    item = result.state.window(win)
    assert item.workspace == ws2 and item.geometry == new_geometry
    assert item.app_runtime_state == AppRuntimeState.RUNNING
    assert result.state.active_window is None


def test_closing_one_window_does_not_stop_shared_app_or_sibling_window():
    state, ws, _, display = setup_state()
    app, win1, _, geometry, runtime = refs("shared", workspace=ws, display=display)
    result = create_window(state, request("create", "shared-1"), grant("window.create", win1.window_id),
                           win1, app, ws, geometry, runtime)
    state = result.state
    win2 = WindowRef(WINDOW_OWNER, "window-shared-2", 1)
    result = create_window(state, request("create", "shared-2"), grant("window.create", win2.window_id),
                           win2, app, ws, geometry, runtime)
    state = result.state
    closed = begin_close(state, request("close", "shared-1"), grant("window.close", win1.window_id), win1)
    assert closed.state.window(win1).lifecycle == WindowLifecycle.CLOSING
    assert closed.state.window(win2).lifecycle == WindowLifecycle.READY
    assert closed.state.window(win2).app_runtime_state == AppRuntimeState.RUNNING


def test_close_is_idempotent_for_same_request():
    state, ws, _, display = setup_state()
    state, _, win, _ = create_ready(state, ws, display)
    req = request("close", "idem")
    cap = grant("window.close", win.window_id)
    first = begin_close(state, req, cap, win)
    second = begin_close(first.state, req, cap, win)
    assert second.status == TransitionStatus.DUPLICATE
    assert second.duplicate is True
    assert second.state is first.state


def test_close_requires_owner_ack_before_closed_terminal_state():
    state, ws, _, display = setup_state()
    state, _, win, _ = create_ready(state, ws, display)
    closing = begin_close(state, request("close", "ack"), grant("window.close", win.window_id), win)
    assert closing.state.window(win).lifecycle == WindowLifecycle.CLOSING
    closed = complete_close(closing.state, source_owner=WINDOW_OWNER, window_ref=win)
    assert closed.window(win).lifecycle == WindowLifecycle.CLOSED
    with pytest.raises(ModelError):
        complete_close(closed, source_owner=WINDOW_OWNER, window_ref=win)


def test_app_failure_makes_window_unavailable_without_destroying_window_record():
    state, ws, _, display = setup_state()
    state, app, win, _ = create_ready(state, ws, display)
    activated = activate_window(state, request("activate", "fail"), grant("window.activate", win.window_id), win)
    failed = update_app_runtime(activated.state, source_owner=APP_OWNER,
                                app_instance=app, runtime_state=AppRuntimeState.FAILED)
    item = failed.window(win)
    assert item.lifecycle == WindowLifecycle.READY
    assert item.app_runtime_state == AppRuntimeState.FAILED
    assert failed.active_window is None
    assert not failed.is_composition_eligible(win)


def test_display_generation_replacement_invalidates_old_geometry_until_remapped():
    state, ws, _, display = setup_state()
    state, _, win, _ = create_ready(state, ws, display)
    replacement = DisplayMappingRef(DISPLAY_OWNER, display.display_id, 2)
    updated = update_display_snapshot(state, source_owner=DISPLAY_OWNER, mappings=(replacement,))
    assert not updated.is_composition_eligible(win)
    new_geometry = LogicalRect("workspace-logical", 10, 20, 400, 300, replacement)
    moved = move_window(updated, request("move", "remap"), grant("window.move", win.window_id),
                        win, ws, new_geometry)
    assert moved.status == TransitionStatus.ACCEPTED
    assert moved.state.is_composition_eligible(win)


def test_workspace_snapshot_switch_does_not_change_window_membership():
    state, ws1, ws2, display = setup_state()
    state, _, win, _ = create_ready(state, ws1, display)
    switched = update_workspace_snapshot(state, source_owner=WORKSPACE_OWNER,
                                         workspaces=(ws1, ws2), active_workspace=ws2)
    assert switched.window(win).workspace == ws1
    assert switched.active_workspace == ws2
    assert switched.active_window is None
    assert not switched.is_composition_eligible(win)


def test_stale_window_generation_is_rejected():
    state, ws, _, display = setup_state()
    state, _, win, _ = create_ready(state, ws, display)
    stale = WindowRef(WINDOW_OWNER, win.window_id, 2)
    result = activate_window(state, request("activate", "stale"), grant("window.activate", stale.window_id), stale)
    assert result.status == TransitionStatus.REJECTED


def test_idempotency_key_cannot_be_reused_with_different_fingerprint():
    state, ws, _, display = setup_state()
    app, win, _, geometry, runtime = refs("fp", workspace=ws, display=display)
    first = create_window(state, request("create", "fp", fingerprint="first"),
                          grant("window.create", win.window_id), win, app, ws, geometry, runtime)
    replay = create_window(first.state, request("create", "fp", fingerprint="different"),
                           grant("window.create", win.window_id), win, app, ws, geometry, runtime)
    assert replay.status == TransitionStatus.REJECTED
    assert "fingerprint" in replay.reason


def test_stale_policy_generation_is_rejected_after_revocation_fence():
    state, ws, _, display = setup_state()
    updated = update_capability_policy_generation(state, source_owner=POLICY_OWNER, generation=2)
    app, win, _, geometry, runtime = refs("policy", workspace=ws, display=display)
    result = create_window(updated, request("create", "policy"),
                           grant("window.create", win.window_id, generation=1),
                           win, app, ws, geometry, runtime)
    assert result.status == TransitionStatus.REJECTED
    assert "stale" in result.reason


def test_restore_hint_creates_new_window_identity_without_live_handles():
    state, ws, _, display = setup_state()
    app, win, _, geometry, runtime = refs("restore", workspace=ws, display=display)
    definition = AppDefinitionRef("app-registry", app.application_id, app.application_version, "hash-v1")
    hint = RestoreHint("restore-key-1", "restore-v1", definition, ws, geometry, WindowVisibility.MINIMIZED)
    result = create_window(state, request("restore", "1"), grant("window.restore", win.window_id),
                           win, app, ws, geometry, runtime, restore_hint=hint)
    item = result.state.window(win)
    assert item.restore_key == "restore-key-1"
    assert item.visibility == WindowVisibility.MINIMIZED
    assert not hasattr(hint, "handle") and not hasattr(hint, "capability_token")



def test_new_window_id_must_start_at_generation_one():
    state, ws, _, display = setup_state()
    app, _, _, geometry, runtime = refs("generation", workspace=ws, display=display)
    invalid_ref = WindowRef(WINDOW_OWNER, "window-generation", 2)
    result = create_window(state, request("create", "generation"),
                           grant("window.create", invalid_ref.window_id), invalid_ref,
                           app, ws, geometry, runtime)
    assert result.status == TransitionStatus.REJECTED


def test_window_failure_is_terminal_and_does_not_mutate_app_runtime():
    state, ws, _, display = setup_state()
    state, app, win, _ = create_ready(state, ws, display)
    activated = activate_window(state, request("activate", "wm-fail"),
                                grant("window.activate", win.window_id), win)
    failed = mark_window_failed(activated.state, source_owner=WINDOW_OWNER, window_ref=win)
    item = failed.window(win)
    assert item.lifecycle == WindowLifecycle.FAILED
    assert item.visibility == WindowVisibility.HIDDEN
    assert item.app_runtime_state == AppRuntimeState.RUNNING
    assert failed.active_window is None
    with pytest.raises(ModelError):
        mark_window_failed(failed, source_owner=WINDOW_OWNER, window_ref=win)


def test_receipt_ledger_is_bounded():
    state, ws, _, display = setup_state(max_receipts=1)
    state, _, win1, _ = create_ready(state, ws, display, "receipt-1")
    app2, win2, _, geometry, runtime = refs("receipt-2", workspace=ws, display=display)
    result = create_window(state, request("create", "receipt-2"),
                           grant("window.create", win2.window_id), win2, app2, ws, geometry, runtime)
    assert result.status == TransitionStatus.ACCEPTED
    assert len(result.state.receipts) == 1
    assert result.state.receipts[0].window_ref == win2


def test_foreign_workspace_snapshot_is_rejected_without_mutation():
    state, ws, ws2, _ = setup_state()
    foreign = WorkspaceRef("foreign-workspace-service", "foreign", 1)
    with pytest.raises(ModelError):
        update_workspace_snapshot(state, source_owner=WORKSPACE_OWNER,
                                  workspaces=(ws, foreign), active_workspace=ws)


def test_foreign_display_snapshot_is_rejected_without_mutation():
    state, _, _, _ = setup_state()
    foreign = DisplayMappingRef("foreign-display-service", "display-x", 1)
    with pytest.raises(ModelError):
        update_display_snapshot(state, source_owner=DISPLAY_OWNER, mappings=(foreign,))



def test_prepare_cancellation_wins_race_and_fences_late_completion():
    state, ws, _, display = setup_state()
    app, win, _, geometry, _ = refs("cancel", workspace=ws, display=display)
    created = create_window(state, request("create", "cancel"), grant("window.create", win.window_id),
                            win, app, ws, geometry, AppRuntimeState.STARTING)
    running = update_app_runtime(created.state, source_owner=APP_OWNER,
                                 app_instance=app, runtime_state=AppRuntimeState.RUNNING)
    cancelled = cancel_prepare(running, source_owner=APP_OWNER, window_ref=win)
    assert cancelled.window(win).lifecycle == WindowLifecycle.CLOSING
    with pytest.raises(ModelError):
        complete_prepare(cancelled, source_owner=APP_OWNER, app_instance=app, window_ref=win)


def test_prepare_completion_wins_race_and_late_cancel_is_rejected():
    state, ws, _, display = setup_state()
    app, win, _, geometry, _ = refs("complete", workspace=ws, display=display)
    created = create_window(state, request("create", "complete"), grant("window.create", win.window_id),
                            win, app, ws, geometry, AppRuntimeState.STARTING)
    running = update_app_runtime(created.state, source_owner=APP_OWNER,
                                 app_instance=app, runtime_state=AppRuntimeState.RUNNING)
    completed = complete_prepare(running, source_owner=APP_OWNER,
                                 app_instance=app, window_ref=win)
    assert completed.window(win).lifecycle == WindowLifecycle.READY
    with pytest.raises(ModelError):
        cancel_prepare(completed, source_owner=APP_OWNER, window_ref=win)


def test_unsupported_request_contract_version_is_rejected():
    state, ws, _, display = setup_state()
    app, win, _, geometry, runtime = refs("version", workspace=ws, display=display)
    req = RequestRef("req-version", "user-session", WINDOW_OWNER, "idem-version",
                     "fp-version", 1, "wm-model/999")
    result = create_window(state, req, grant("window.create", win.window_id),
                           win, app, ws, geometry, runtime)
    assert result.status == TransitionStatus.REJECTED


def test_restore_hint_app_definition_mismatch_is_rejected():
    state, ws, _, display = setup_state()
    app, win, _, geometry, runtime = refs("restore-mismatch", workspace=ws, display=display)
    wrong = AppDefinitionRef("app-registry", "different-app", "1.0", "hash-v1")
    hint = RestoreHint("restore-key", "restore-v1", wrong, ws, geometry)
    result = create_window(state, request("restore", "mismatch"),
                           grant("window.restore", win.window_id), win, app, ws, geometry, runtime, hint)
    assert result.status == TransitionStatus.REJECTED
    assert result.state is state



def test_terminal_window_records_remain_inside_total_record_bound():
    state, ws, _, display = setup_state(max_windows=1)
    state, _, win, _ = create_ready(state, ws, display)
    closing = begin_close(state, request("close", "bounded"), grant("window.close", win.window_id), win)
    closed = complete_close(closing.state, source_owner=WINDOW_OWNER, window_ref=win)
    app2, win2, _, geometry, runtime = refs("after-terminal", workspace=ws, display=display)
    result = create_window(closed, request("create", "after-terminal"),
                           grant("window.create", win2.window_id), win2, app2, ws, geometry, runtime)
    assert result.status == TransitionStatus.REJECTED
    assert "capacity" in result.reason


def test_workspace_snapshot_limit_is_enforced():
    ws1 = WorkspaceRef(WORKSPACE_OWNER, "ws-extra-1", 1)
    ws2 = WorkspaceRef(WORKSPACE_OWNER, "ws-extra-2", 1)
    with pytest.raises(ModelError):
        create_state(window_owner=WINDOW_OWNER, app_runtime_owner=APP_OWNER,
                     workspace_owner=WORKSPACE_OWNER, display_owner=DISPLAY_OWNER,
                     policy_owner=POLICY_OWNER, focus_owner=FOCUS_OWNER,
        shell_owner=SHELL_OWNER, presentation_owner=PRESENTATION_OWNER,
                     workspaces=(ws1, ws2), mappings=(), active_workspace=ws1,
                     limits=ModelLimits(max_workspaces=1))


def test_display_snapshot_limit_is_enforced_on_update():
    state, _, _, _ = setup_state()
    state = replace_limits_for_test(state, ModelLimits(max_displays=1))
    extra = DisplayMappingRef(DISPLAY_OWNER, "display-2", 1)
    with pytest.raises(ModelError):
        update_display_snapshot(state, source_owner=DISPLAY_OWNER,
                                mappings=(state.mappings[0], extra))


def replace_limits_for_test(state, limits):
    from dataclasses import replace
    return replace(state, limits=limits)


def test_oversized_identity_string_is_rejected():
    with pytest.raises(ModelError):
        WindowRef(WINDOW_OWNER, "x" * 257, 1)



def test_capability_decision_must_bind_request_source_owner():
    state, ws, _, display = setup_state()
    app, win, _, geometry, runtime = refs("source-binding", workspace=ws, display=display)
    req = request("create", "source-binding")
    capability = replace(grant("window.create", win.window_id), requester_owner="different-client")
    result = create_window(state, req, capability,
                           win, app, ws, geometry, runtime)
    assert result.status == TransitionStatus.REJECTED
    assert "source identity" in result.reason


def test_focus_policy_preemption_is_separate_from_window_activation():
    state, ws, _, display = setup_state()
    state, _, win, _ = create_ready(state, ws, display)
    activated = activate_window(state, request("activate", "preempted"),
                                grant("window.activate", win.window_id), win)
    outcome = FocusOutcome(FOCUS_OWNER, 1, win, activated.state.revision, FocusOutcomeKind.PREEMPTED,
                           "OS critical modal surface preempted App focus")
    accepted = apply_focus_outcome(activated.state, outcome)
    assert accepted.outcome == FocusOutcomeKind.PREEMPTED
    assert activated.state.active_window == win
    assert not hasattr(activated.state, "keyboard_focus")


def test_stale_focus_policy_outcome_is_rejected_after_policy_generation_advance():
    state, ws, _, display = setup_state()
    state, _, win, _ = create_ready(state, ws, display)
    stale = FocusOutcome(FOCUS_OWNER, 1, win, state.revision, FocusOutcomeKind.GRANTED, "old decision")
    advanced = update_focus_policy_generation(state, source_owner=FOCUS_OWNER, generation=2)
    with pytest.raises(ModelError):
        apply_focus_outcome(advanced, stale)


def test_presentation_pending_is_not_reported_as_composed_or_physical_visibility():
    state, ws, _, display = setup_state()
    state, _, win, _ = create_ready(state, ws, display)
    pending = PresentationOutcome(PRESENTATION_OWNER, win, state.revision,
                                  PresentationOutcomeKind.PENDING, "awaiting composition")
    assert validate_presentation_outcome(state, pending).outcome == PresentationOutcomeKind.PENDING
    assert state.is_composition_eligible(win)
    assert not hasattr(state, "physical_visibility")


def test_future_presentation_revision_is_rejected():
    state, ws, _, display = setup_state()
    state, _, win, _ = create_ready(state, ws, display)
    future = PresentationOutcome(PRESENTATION_OWNER, win, state.revision + 1,
                                 PresentationOutcomeKind.COMPOSED, "invalid future revision")
    with pytest.raises(ModelError):
        validate_presentation_outcome(state, future)


def test_stale_window_manager_owner_generation_is_rejected():
    state, ws, _, display = setup_state()
    app, win, _, geometry, runtime = refs("stale-owner", workspace=ws, display=display)
    stale_request = RequestRef("req-stale-owner", "user-session", WINDOW_OWNER,
                               "idem-stale-owner", "fp-stale-owner", 2)
    result = create_window(state, stale_request, grant("window.create", win.window_id),
                           win, app, ws, geometry, runtime)
    assert result.status == TransitionStatus.REJECTED
    assert "owner generation" in result.reason



def test_foreign_presentation_owner_cannot_publish_projection():
    state, ws, _, display = setup_state()
    state, _, win, _ = create_ready(state, ws, display)
    foreign = PresentationOutcome("foreign-shell", win, state.revision,
                                  PresentationOutcomeKind.COMPOSED, "forged owner")
    with pytest.raises(ModelError):
        validate_presentation_outcome(state, foreign)


def test_geometry_coordinate_range_is_bounded():
    display = DisplayMappingRef(DISPLAY_OWNER, "display", 1)
    with pytest.raises(ModelError):
        LogicalRect("space", 1_000_000_001, 0, 100, 100, display)


def test_removed_workspace_does_not_rebind_window_by_same_identifier_generation():
    state, ws, _, display = setup_state()
    state, _, win, _ = create_ready(state, ws, display)
    replacement = WorkspaceRef(WORKSPACE_OWNER, ws.workspace_id, 2)
    updated = update_workspace_snapshot(state, source_owner=WORKSPACE_OWNER,
                                        workspaces=(replacement,), active_workspace=replacement)
    assert updated.window(win).workspace == ws
    assert updated.window(win).workspace != replacement
    assert not updated.is_composition_eligible(win)


def test_display_removal_makes_windows_unavailable_without_inventing_output():
    state, ws, _, display = setup_state()
    state, _, win, _ = create_ready(state, ws, display)
    removed = update_display_snapshot(state, source_owner=DISPLAY_OWNER, mappings=())
    assert not removed.is_composition_eligible(win)
    assert removed.window(win).geometry.mapping == display


def test_focus_denial_does_not_rollback_valid_window_activation():
    state, ws, _, display = setup_state()
    state, _, win, _ = create_ready(state, ws, display)
    activated = activate_window(state, request("activate", "denied"),
                                grant("window.activate", win.window_id), win)
    denied = FocusOutcome(FOCUS_OWNER, 1, win, activated.state.revision, FocusOutcomeKind.DENIED,
                          "FocusPolicy denied keyboard focus")
    apply_focus_outcome(activated.state, denied)
    assert activated.state.active_window == win
    assert activated.state.window(win).visibility == WindowVisibility.VISIBLE


def test_close_fences_later_move_candidate():
    state, ws1, ws2, display = setup_state()
    state, _, win, _ = create_ready(state, ws1, display)
    closing = begin_close(state, request("close", "race-move"),
                          grant("window.close", win.window_id), win)
    candidate = LogicalRect("workspace-logical", 90, 90, 300, 200, display)
    moved = move_window(closing.state, request("move", "race-move"),
                        grant("window.move", win.window_id), win, ws2, candidate)
    assert moved.status == TransitionStatus.REJECTED
    assert moved.state.window(win).workspace == ws1


def test_restore_rejects_stale_workspace_generation():
    state, ws, _, display = setup_state()
    app, win, _, geometry, runtime = refs("restore-stale-ws", workspace=ws, display=display)
    stale_ws = WorkspaceRef(WORKSPACE_OWNER, ws.workspace_id, 2)
    definition = AppDefinitionRef("app-registry", app.application_id, app.application_version, "hash-v1")
    hint = RestoreHint("restore-stale-ws", "restore-v1", definition, stale_ws, geometry)
    result = create_window(state, request("restore", "stale-ws"),
                           grant("window.restore", win.window_id), win, app,
                           stale_ws, geometry, runtime, hint)
    assert result.status == TransitionStatus.REJECTED
    assert result.state is state


def test_policy_revocation_fences_old_restore_authorization():
    state, ws, _, display = setup_state()
    app, win, _, geometry, runtime = refs("restore-revoked", workspace=ws, display=display)
    definition = AppDefinitionRef("app-registry", app.application_id, app.application_version, "hash-v1")
    hint = RestoreHint("restore-revoked", "restore-v1", definition, ws, geometry)
    revoked = update_capability_policy_generation(state, source_owner=POLICY_OWNER, generation=2)
    result = create_window(revoked, request("restore", "revoked"),
                           grant("window.restore", win.window_id, generation=1),
                           win, app, ws, geometry, runtime, hint)
    assert result.status == TransitionStatus.REJECTED
    assert result.state is revoked


def test_model_exposes_no_os_z_order_or_keyboard_focus_authority():
    state, ws, _, display = setup_state()
    state, _, win, _ = create_ready(state, ws, display)
    assert not hasattr(state, "keyboard_focus")
    assert not hasattr(state, "global_z_order")
    assert not hasattr(state.window(win), "always_on_top_authority")


def test_restore_schema_has_no_consent_or_live_handle_fields():
    fields = set(RestoreHint.__dataclass_fields__)
    assert not fields.intersection({"consent", "capability_token", "file_handle", "process_id", "payload"})



def test_focus_outcome_from_old_window_revision_is_rejected():
    state, ws, _, display = setup_state()
    state, _, win, _ = create_ready(state, ws, display)
    activated = activate_window(state, request("activate", "focus-revision"),
                                grant("window.activate", win.window_id), win)
    stale = FocusOutcome(FOCUS_OWNER, 1, win, state.revision,
                         FocusOutcomeKind.GRANTED, "delayed focus result")
    with pytest.raises(ModelError):
        apply_focus_outcome(activated.state, stale)


def test_stale_presentation_revision_is_rejected():
    state, ws, _, display = setup_state()
    state, _, win, _ = create_ready(state, ws, display)
    updated = update_capability_policy_generation(state, source_owner=POLICY_OWNER, generation=2)
    stale = PresentationOutcome(PRESENTATION_OWNER, win, state.revision,
                                PresentationOutcomeKind.COMPOSED, "delayed composition")
    with pytest.raises(ModelError):
        validate_presentation_outcome(updated, stale)



def test_capability_and_focus_policy_generations_advance_independently():
    state, ws, _, display = setup_state()
    state, _, win, _ = create_ready(state, ws, display)
    capability_advanced = update_capability_policy_generation(
        state, source_owner=POLICY_OWNER, generation=2)
    focus_outcome = FocusOutcome(FOCUS_OWNER, 1, win, capability_advanced.revision,
                                 FocusOutcomeKind.GRANTED, "FocusPolicy generation unchanged")
    assert apply_focus_outcome(capability_advanced, focus_outcome) == focus_outcome

    focus_advanced = update_focus_policy_generation(
        state, source_owner=FOCUS_OWNER, generation=2)
    req = request("visibility", "independent-generations")
    capability = grant("window.visibility.set", win.window_id, generation=1)
    result = set_visibility(focus_advanced, req, capability, win, WindowVisibility.HIDDEN)
    assert result.status == TransitionStatus.ACCEPTED


def test_capability_decision_is_bound_to_exact_request_id_and_fingerprint():
    state, ws, _, display = setup_state()
    app, win, _, geometry, runtime = refs("request-binding", workspace=ws, display=display)
    req = request("create", "request-binding")
    decision = grant("window.create", win.window_id)
    mismatched = replace(req, request_id="different-request", fingerprint="different-fingerprint")
    result = create_window(state, mismatched, decision, win, app, ws, geometry, runtime)
    assert result.status == TransitionStatus.REJECTED
    assert "exact request" in result.reason


def test_capability_decision_binds_exact_subject_generation():
    state, ws, _, display = setup_state()
    app, win, _, geometry, runtime = refs("subject-generation", workspace=ws, display=display)
    req = request("create", "subject-generation")
    decision = grant("window.create", win.window_id, subject_generation=2)
    result = create_window(state, req, decision, win, app, ws, geometry, runtime)
    assert result.status == TransitionStatus.REJECTED
    assert "subject identity/generation" in result.reason


def test_stable_capability_id_mismatch_fails_closed():
    state, ws, _, display = setup_state()
    app, win, _, geometry, runtime = refs("capability-id", workspace=ws, display=display)
    req = request("create", "capability-id")
    decision = grant("window.activate", win.window_id)
    result = create_window(state, req, decision, win, app, ws, geometry, runtime)
    assert result.status == TransitionStatus.REJECTED
    assert "stable capability ID" in result.reason


def test_deferred_capability_decision_fails_closed():
    state, ws, _, display = setup_state()
    app, win, _, geometry, runtime = refs("deferred", workspace=ws, display=display)
    req = request("create", "deferred")
    decision = replace(grant("window.create", win.window_id),
                       outcome=CapabilityDecisionKind.DEFER, reason_code="policy-unimplemented")
    result = create_window(state, req, decision, win, app, ws, geometry, runtime)
    assert result.status == TransitionStatus.REJECTED
    assert "defer" in result.reason


def test_window_manager_owner_restart_fences_old_target_generation():
    state, ws, _, display = setup_state()
    state = update_window_owner_generation(state, source_owner=WINDOW_OWNER, generation=2)
    app, win, _, geometry, runtime = refs("wm-owner-restart", workspace=ws, display=display)
    old_request = request("create", "wm-owner-old", target_generation=1)
    old_capability = grant("window.create", win.window_id)
    rejected = create_window(state, old_request, old_capability, win, app, ws, geometry, runtime)
    assert rejected.status == TransitionStatus.REJECTED
    new_request = request("create", "wm-owner-new", target_generation=2)
    new_capability = grant("window.create", win.window_id)
    accepted = create_window(state, new_request, new_capability, win, app, ws, geometry, runtime)
    assert accepted.status == TransitionStatus.ACCEPTED


def test_request_sequence_high_water_rejects_replay_after_receipt_eviction():
    state, ws, _, display = setup_state(max_receipts=1)
    state, _, win, _ = create_ready(state, ws, display, "sequence")
    first_request = request("hide", "sequence-first")
    first_capability = grant("window.visibility.set", win.window_id)
    first = set_visibility(state, first_request, first_capability, win, WindowVisibility.HIDDEN)
    second_request = request("show", "sequence-second")
    second_capability = grant("window.visibility.set", win.window_id)
    second = set_visibility(first.state, second_request, second_capability, win, WindowVisibility.VISIBLE)
    assert second.status == TransitionStatus.ACCEPTED
    assert len(second.state.receipts) == 1
    replay = set_visibility(second.state, first_request, first_capability, win, WindowVisibility.HIDDEN)
    assert replay.status == TransitionStatus.REJECTED
    assert "sequence is stale" in replay.reason


def test_source_owner_generation_replacement_fences_old_requests():
    state, ws, _, display = setup_state()
    app, win, _, geometry, runtime = refs("source-restart", workspace=ws, display=display)
    old_request = request("create", "source-old", source_generation=1)
    old_capability = grant("window.create", win.window_id)
    first = create_window(state, old_request, old_capability, win, app, ws, geometry, runtime)
    assert first.status == TransitionStatus.ACCEPTED
    # A new source generation may restart its sequence, but the previous epoch is fenced.
    new_request = request("visibility", "source-new", source_generation=2)
    new_capability = grant("window.visibility.set", win.window_id)
    second = set_visibility(first.state, new_request, new_capability, win, WindowVisibility.HIDDEN)
    assert second.status == TransitionStatus.ACCEPTED
    stale_request = request("visibility", "source-stale", source_generation=1)
    stale_capability = grant("window.visibility.set", win.window_id)
    stale = set_visibility(second.state, stale_request, stale_capability, win, WindowVisibility.VISIBLE)
    assert stale.status == TransitionStatus.REJECTED
    assert "source owner generation is stale" in stale.reason


def test_requester_cursor_capacity_backpressures_new_source_owner():
    state, ws, _, display = setup_state()
    state = replace(state, limits=ModelLimits(max_requesters=1))
    app, win, _, geometry, runtime = refs("requester-capacity", workspace=ws, display=display)
    first_request = request("create", "requester-first")
    first = create_window(state, first_request, grant("window.create", win.window_id),
                          win, app, ws, geometry, runtime)
    assert first.status == TransitionStatus.ACCEPTED
    second_request = RequestRef("other-client-request", "other-client", WINDOW_OWNER,
                                "other-client-idem", "other-client-fingerprint",
                                1, "wm-model/2", 1, 1)
    other_app, other_win, _, other_geometry, other_runtime = refs("other-client", workspace=ws, display=display)
    second_capability = CapabilityDecision(
        POLICY_OWNER, 1, "decision-other", second_request.request_id,
        second_request.fingerprint, "other-client", 1, CapabilityId.WINDOW_CREATE,
        WINDOW_OWNER, other_win.window_id, other_win.generation,
        CapabilityDecisionKind.ALLOW, "test-allow",
    )
    rejected = create_window(first.state, second_request, second_capability,
                             other_win, other_app, ws, other_geometry, other_runtime)
    assert rejected.status == TransitionStatus.REJECTED
    assert "requester cursor capacity" in rejected.reason


def test_prepare_completion_requires_exact_app_instance_owner_event():
    state, ws, _, display = setup_state()
    app, win, _, geometry, _ = refs("prepare-owner", workspace=ws, display=display)
    created = create_window(state, request("create", "prepare-owner"),
                            grant("window.create", win.window_id), win, app, ws,
                            geometry, AppRuntimeState.STARTING)
    running = update_app_runtime(created.state, source_owner=APP_OWNER,
                                 app_instance=app, runtime_state=AppRuntimeState.RUNNING)
    wrong_generation = AppInstanceRef(APP_OWNER, app.instance_id, 2,
                                      app.application_id, app.application_version)
    with pytest.raises(ModelError):
        complete_prepare(running, source_owner=APP_OWNER,
                         app_instance=wrong_generation, window_ref=win)
    with pytest.raises(ModelError):
        complete_prepare(running, source_owner="foreign-owner",
                         app_instance=app, window_ref=win)


def test_request_source_target_generations_and_sequence_must_be_positive():
    with pytest.raises(ModelError):
        RequestRef("bad-source", "client", WINDOW_OWNER, "idem-source", "fp-source",
                   1, "wm-model/2", 0, 1)
    with pytest.raises(ModelError):
        RequestRef("bad-sequence", "client", WINDOW_OWNER, "idem-seq", "fp-seq",
                   1, "wm-model/2", 1, 0)


def test_capability_decision_rejects_unregistered_operation_string():
    req = request("create", "bad-capability-enum")
    with pytest.raises(ModelError):
        CapabilityDecision(
            POLICY_OWNER, 1, "decision-bad", req.request_id, req.fingerprint,
            req.source_owner, req.source_generation, "PO_WINDOW_UNKNOWN",
            WINDOW_OWNER, "window-bad", 1, CapabilityDecisionKind.ALLOW, "test",
        )


def test_window_owner_generation_update_requires_exact_owner_and_monotonic_advance():
    state, _, _, _ = setup_state()
    with pytest.raises(ModelError):
        update_window_owner_generation(state, source_owner="foreign-owner", generation=2)
    with pytest.raises(ModelError):
        update_window_owner_generation(state, source_owner=WINDOW_OWNER, generation=1)


def test_prepare_cancellation_rejects_foreign_owner_event():
    state, ws, _, display = setup_state()
    app, win, _, geometry, _ = refs("cancel-owner", workspace=ws, display=display)
    created = create_window(state, request("create", "cancel-owner"),
                            grant("window.create", win.window_id), win, app, ws,
                            geometry, AppRuntimeState.STARTING)
    with pytest.raises(ModelError):
        cancel_prepare(created.state, source_owner="foreign-owner", window_ref=win)



def test_presentation_outcome_requires_registered_typed_kind():
    state, ws, _, display = setup_state()
    state, _, win, _ = create_ready(state, ws, display)
    with pytest.raises(ModelError):
        PresentationOutcome(PRESENTATION_OWNER, win, state.revision,
                            "physically-visible", "untrusted outcome label")
