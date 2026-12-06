"""Pure in-memory tests for W4.11-D3E1 FocusPolicy owner."""
from dataclasses import replace, FrozenInstanceError

import pytest

from runtime.focus_policy import FocusPolicy, FocusPolicyError, FocusPolicyLimits
from runtime.spatial_contracts import (
    AppDefinitionRef, AppInstanceRef, AppRuntimeState, DisplayMappingRef,
    FocusOutcomeKind, FocusRestorationToken, FocusScopeKind, FocusScopeSnapshot,
    FocusTargetKind, FocusTargetRef, FocusTransitionIntent, FocusTransitionRequest,
    LogicalRect, WindowLifecycle, WindowRef, WindowVisibility, WorkspaceRef,
)
from runtime.window_manager_model import WindowManagerState, WindowRecord, create_state


FOCUS = "focus-policy"
WM = "window-manager"
SHELL = "os-shell"
APP = "app-runtime"
WS_OWNER = "workspace-service"
DISPLAY = "display-mapping"
REQUESTER = ("window-manager", 1)


def fixtures(*, lifecycle=WindowLifecycle.READY, visibility=WindowVisibility.VISIBLE,
             app_state=AppRuntimeState.RUNNING, active_workspace=True):
    ws = WorkspaceRef(WS_OWNER, "desktop", 1)
    mapping = DisplayMappingRef(DISPLAY, "display-1", 1)
    state = create_state(
        window_owner=WM, app_runtime_owner=APP, workspace_owner=WS_OWNER,
        display_owner=DISPLAY, policy_owner="cap-policy", focus_owner=FOCUS,
        shell_owner=SHELL, presentation_owner="presentation",
        workspaces=(ws,), mappings=(mapping,), active_workspace=ws,
    )
    app = AppInstanceRef(APP, "app-1", 1, "calculator", "1")
    ref = WindowRef(WM, "window-1", 1)
    record = WindowRecord(
        ref, app, ws, LogicalRect("space-1", 0, 0, 400, 300, mapping),
        lifecycle, visibility, app_state, 1,
    )
    if not active_workspace:
        state = replace(state, active_workspace=None)
    state = replace(state, windows=(record,))
    anchor = FocusTargetRef(SHELL, "safe-anchor", 1, FocusTargetKind.SHELL_SURFACE)
    panel = FocusTargetRef(SHELL, "system-tray", 1, FocusTargetKind.SHELL_SURFACE)
    window = FocusTargetRef.from_window_ref(ref)
    scope = FocusScopeSnapshot(
        SHELL, 1, 1, "root", 1, FocusScopeKind.ROOT, False,
        (anchor, panel), (anchor, panel, window), None, anchor,
    )
    policy = FocusPolicy(
        owner_id=FOCUS, generation=1, wm_state=state, scope=scope,
        trusted_requesters=(REQUESTER,),
    )
    return state, scope, policy, window, anchor, panel


def req(target, *, number=1, intent=FocusTransitionIntent.EXPLICIT,
        requester=REQUESTER, scope=None, source_revision=None, idem=None, fingerprint=None):
    if scope is None:
        anchor = FocusTargetRef(SHELL, "safe-anchor", 1, FocusTargetKind.SHELL_SURFACE)
        panel = FocusTargetRef(SHELL, "system-tray", 1, FocusTargetKind.SHELL_SURFACE)
        allowed = (anchor, panel) if target in (anchor, panel) else (anchor, panel, target)
        scope = FocusScopeSnapshot(
            SHELL, 1, 1, "root", 1, FocusScopeKind.ROOT, False,
            (anchor, panel), allowed, None, anchor,
        )
    return FocusTransitionRequest(
        f"req-{number}", requester[0], requester[1],
        number if source_revision is None else source_revision, target, intent,
        "test focus request", idem or f"idem-{number}", fingerprint or f"fp-{number}",
        SHELL, scope.scope_generation, scope.revision,
    )


def test_initial_focus_is_os_safe_anchor_and_snapshot_is_immutable():
    state, scope, policy, window, anchor, panel = fixtures()
    snapshot = policy.snapshot()
    assert snapshot.current_target == anchor
    assert snapshot.revision == 0
    with pytest.raises((FrozenInstanceError, AttributeError)):
        snapshot.revision = 3


def test_explicit_visible_ready_running_active_window_focus_granted():
    state, scope, policy, window, anchor, panel = fixtures()
    outcome = policy.transition(req(window))
    assert outcome.outcome == FocusOutcomeKind.GRANTED
    assert policy.snapshot().current_target == window
    assert policy.compatibility_outcome(outcome).target == window.to_window_ref()


@pytest.mark.parametrize("kwargs", [
    {"lifecycle": WindowLifecycle.PREPARING},
    {"lifecycle": WindowLifecycle.CLOSING},
    {"visibility": WindowVisibility.HIDDEN},
    {"visibility": WindowVisibility.MINIMIZED},
    {"app_state": AppRuntimeState.STOPPED},
    {"active_workspace": False},
])
def test_ineligible_window_target_is_denied(kwargs):
    state, scope, policy, window, anchor, panel = fixtures(**kwargs)
    assert policy.transition(req(window)).outcome == FocusOutcomeKind.DENIED
    assert policy.snapshot().current_target == anchor


def test_shell_surface_can_receive_focus_but_never_projects_to_window():
    state, scope, policy, window, anchor, panel = fixtures()
    outcome = policy.transition(req(panel))
    assert outcome.outcome == FocusOutcomeKind.GRANTED
    assert policy.snapshot().current_target == panel
    with pytest.raises(Exception):
        policy.compatibility_outcome(outcome)


def test_untrusted_requester_is_denied():
    state, scope, policy, window, anchor, panel = fixtures()
    outcome = policy.transition(req(window, requester=("untrusted-app", 1)))
    assert outcome.outcome == FocusOutcomeKind.DENIED


def test_automatic_focus_cannot_steal_valid_target():
    state, scope, policy, window, anchor, panel = fixtures()
    policy.transition(req(window))
    automatic = req(panel, number=2, intent=FocusTransitionIntent.AUTOMATIC)
    assert policy.transition(automatic).outcome == FocusOutcomeKind.DEFERRED
    assert policy.snapshot().current_target == window


def test_blocking_app_modal_scope_restricts_focus_to_declared_shell_targets():
    state, scope, policy, window, anchor, panel = fixtures()
    modal = FocusScopeSnapshot(
        SHELL, 1, 2, "app-modal", 2, FocusScopeKind.APP_MODAL, True,
        scope.shell_targets, (panel,), panel, anchor,
    )
    policy.transition(req(window))
    snapshot = policy.update_inputs(wm_state=state, scope=modal)
    assert snapshot.current_target == panel
    outside = FocusTransitionRequest(
        "modal-outside", WM, 1, 2, window, FocusTransitionIntent.EXPLICIT,
        "outside modal", "modal-idem", "modal-fp", SHELL, 2, 2,
    )
    assert policy.transition(outside).outcome == FocusOutcomeKind.DENIED


def test_only_os_modal_or_critical_scope_can_issue_os_preemption():
    state, scope, policy, window, anchor, panel = fixtures()
    request = req(panel, intent=FocusTransitionIntent.OS_PREEMPT)
    assert policy.transition(request).outcome == FocusOutcomeKind.DENIED
    os_modal = FocusScopeSnapshot(
        SHELL, 1, 2, "os-modal", 2, FocusScopeKind.OS_MODAL, True,
        scope.shell_targets, (panel,), panel, anchor,
    )
    policy.update_inputs(wm_state=state, scope=os_modal)
    os_request = FocusTransitionRequest(
        "os-preempt", WM, 1, 2, panel, FocusTransitionIntent.OS_PREEMPT,
        "OS modal", "os-idem", "os-fp", SHELL, 2, 2,
    )
    assert policy.transition(os_request).outcome == FocusOutcomeKind.PREEMPTED
    assert policy.snapshot().current_target == panel


def test_stale_scope_revision_is_rejected():
    state, scope, policy, window, anchor, panel = fixtures()
    stale = req(window, scope=replace(scope, revision=0))
    assert policy.transition(stale).outcome == FocusOutcomeKind.STALE


def test_request_replay_is_idempotent_and_conflicting_fingerprint_fails_closed():
    state, scope, policy, window, anchor, panel = fixtures()
    first = req(window, number=1)
    result = policy.transition(first)
    assert policy.transition(first) == result
    conflict = req(window, number=1, fingerprint="different")
    assert policy.transition(conflict).outcome == FocusOutcomeKind.DENIED
    assert policy.snapshot().revision == 1


def test_stale_source_revision_is_rejected():
    state, scope, policy, window, anchor, panel = fixtures()
    policy.transition(req(window, number=1, source_revision=5))
    stale = req(panel, number=2, source_revision=4)
    assert policy.transition(stale).outcome == FocusOutcomeKind.STALE


def test_receipt_capacity_backpressure_does_not_mutate_focus_or_receipts():
    state, scope, policy, window, anchor, panel = fixtures()
    policy = FocusPolicy(
        owner_id=FOCUS, generation=1, wm_state=state, scope=scope,
        trusted_requesters=(REQUESTER,), limits=FocusPolicyLimits(max_receipts=1),
    )
    assert policy.transition(req(window)).outcome == FocusOutcomeKind.GRANTED
    before = policy.snapshot()
    deferred = policy.transition(req(panel, number=2))
    assert deferred.outcome == FocusOutcomeKind.DEFERRED
    assert policy.snapshot() == before


def test_invalid_window_manager_owner_generation_binding_rejected():
    state, scope, policy, window, anchor, panel = fixtures()
    bad_state = replace(state, focus_policy_generation=2)
    with pytest.raises(FocusPolicyError):
        FocusPolicy(
            owner_id=FOCUS, generation=1, wm_state=bad_state, scope=scope,
            trusted_requesters=(REQUESTER,),
        )


def test_scope_owner_and_stale_scope_generation_updates_fail_closed():
    state, scope, policy, window, anchor, panel = fixtures()
    foreign_anchor = FocusTargetRef("foreign-shell", "safe-anchor", 1, FocusTargetKind.SHELL_SURFACE)
    foreign = FocusScopeSnapshot(
        "foreign-shell", 1, 1, "root", 1, FocusScopeKind.ROOT, False,
        (foreign_anchor,), (foreign_anchor,), None, foreign_anchor,
    )
    with pytest.raises(FocusPolicyError):
        policy.update_inputs(wm_state=state, scope=foreign)
    policy.update_inputs(wm_state=state, scope=replace(scope, revision=3))
    with pytest.raises(FocusPolicyError):
        policy.update_inputs(wm_state=state, scope=replace(scope, revision=2))


def test_focus_generation_and_internal_revision_are_distinct():
    state, scope, policy, window, anchor, panel = fixtures()
    policy.transition(req(window))
    snapshot = policy.snapshot()
    assert snapshot.generation == 1
    assert snapshot.revision == 1


def test_restoration_token_is_identifier_only_and_invalid_scope_token_is_denied():
    state, scope, policy, window, anchor, panel = fixtures()
    token = FocusRestorationToken(
        "token-1", FOCUS, 1, window, state.active_workspace,
        SHELL, "root", 1, state.revision,
    )
    restore = req(window, number=1, intent=FocusTransitionIntent.RESTORE)
    assert policy.transition(restore, restoration_token=token).outcome == FocusOutcomeKind.DENIED


def test_window_manager_state_is_never_mutated_by_focus_decisions():
    state, scope, policy, window, anchor, panel = fixtures()
    before = state
    policy.transition(req(window))
    policy.update_inputs(wm_state=state, scope=scope)
    assert state is before


def test_scope_preemption_saves_window_and_restores_after_modal_scope_dismissal():
    state, root_scope, policy, window, anchor, panel = fixtures()
    assert policy.transition(req(window)).outcome == FocusOutcomeKind.GRANTED
    modal = FocusScopeSnapshot(
        SHELL, 1, 2, "os-modal", 2, FocusScopeKind.OS_MODAL, True,
        root_scope.shell_targets, (panel,), panel, anchor,
    )
    entered = policy.update_inputs(wm_state=state, scope=modal)
    assert entered.current_target == panel
    assert len(entered.restoration_tokens) == 1
    token = entered.restoration_tokens[0]
    dismissed = replace(root_scope, revision=3)
    policy.update_inputs(wm_state=state, scope=dismissed)
    restore_request = FocusTransitionRequest(
        "restore-window", WM, 1, 2, window, FocusTransitionIntent.RESTORE,
        "restore after modal dismissal", "restore-idem", "restore-fp",
        SHELL, dismissed.scope_generation, dismissed.revision,
    )
    restored = policy.transition(restore_request, restoration_token=token)
    assert restored.outcome == FocusOutcomeKind.GRANTED
    assert policy.snapshot().current_target == window
    assert policy.snapshot().restoration_tokens == ()


def test_invalidated_window_falls_back_to_current_safe_anchor_without_crash():
    state, scope, policy, window, anchor, panel = fixtures()
    policy.transition(req(window))
    invalid_state = replace(state, windows=())
    snapshot = policy.update_inputs(wm_state=invalid_state, scope=scope)
    assert snapshot.current_target == anchor
    assert len(snapshot.restoration_tokens) == 1


def test_update_inputs_rejects_stale_window_manager_snapshot():
    state, scope, policy, window, anchor, panel = fixtures()
    newer = replace(state, revision=5)
    policy.update_inputs(wm_state=newer, scope=replace(scope, revision=2))
    with pytest.raises(FocusPolicyError):
        policy.update_inputs(wm_state=state, scope=replace(scope, revision=3))


def test_request_id_collision_across_requesters_never_replays_another_requester():
    state, scope, policy, window, anchor, panel = fixtures()
    original = req(window, number=1)
    accepted = policy.transition(original)
    attacker = FocusTransitionRequest(
        original.request_id, "untrusted-owner", 1, original.source_revision,
        original.target, original.intent, original.reason, original.idempotency_key,
        original.fingerprint, original.scope_owner, original.scope_generation,
        original.scope_revision,
    )
    denied = policy.transition(attacker)
    assert accepted.outcome == FocusOutcomeKind.GRANTED
    assert denied.outcome == FocusOutcomeKind.DENIED
    assert denied.requester_owner == "untrusted-owner"


def test_idempotency_retry_with_new_request_id_requires_identical_semantic_payload():
    state, scope, policy, window, anchor, panel = fixtures()
    original = req(window, number=1)
    accepted = policy.transition(original)
    retry = FocusTransitionRequest(
        "retry-new-id", original.requester_owner, original.requester_generation,
        original.source_revision, original.target, original.intent, original.reason,
        original.idempotency_key, original.fingerprint, original.scope_owner,
        original.scope_generation, original.scope_revision,
    )
    assert policy.transition(retry) == accepted
    conflicting = replace(retry, reason="different semantic request")
    assert policy.transition(conflicting).outcome == FocusOutcomeKind.DENIED


def test_owner_generation_change_requires_new_focus_policy_instance():
    state, scope, policy, window, anchor, panel = fixtures()
    changed_wm = replace(state, window_owner_generation=2)
    with pytest.raises(FocusPolicyError, match="recreate FocusPolicy"):
        policy.update_inputs(wm_state=changed_wm, scope=scope)
    changed_scope = replace(scope, owner_generation=2)
    with pytest.raises(FocusPolicyError, match="recreate FocusPolicy"):
        policy.update_inputs(wm_state=state, scope=changed_scope)


def test_restore_falls_back_to_safe_anchor_when_previous_window_disappears():
    state, root_scope, policy, window, anchor, panel = fixtures()
    policy.transition(req(window))
    modal = FocusScopeSnapshot(
        SHELL, 1, 2, "os-modal", 2, FocusScopeKind.OS_MODAL, True,
        root_scope.shell_targets, (panel,), panel, anchor,
    )
    policy.update_inputs(wm_state=state, scope=modal)
    token = policy.snapshot().restoration_tokens[0]
    dismissed = replace(root_scope, revision=3)
    policy.update_inputs(wm_state=replace(state, windows=()), scope=dismissed)
    restore_request = FocusTransitionRequest(
        "restore-invalid-window", WM, 1, 2, window, FocusTransitionIntent.RESTORE,
        "restore invalidated window", "restore-invalid-idem", "restore-invalid-fp",
        SHELL, dismissed.scope_generation, dismissed.revision,
    )
    result = policy.transition(restore_request, restoration_token=token)
    assert result.outcome == FocusOutcomeKind.PREEMPTED
    assert policy.snapshot().current_target == anchor
    assert policy.snapshot().restoration_tokens == ()


def test_snapshot_exports_exact_window_manager_source_provenance():
    state, scope, policy, window, anchor, panel = fixtures()
    snapshot = policy.snapshot()
    assert snapshot.window_manager_owner == state.window_owner
    assert snapshot.window_manager_generation == state.window_owner_generation
    assert snapshot.window_manager_source_revision == state.revision
    updated = replace(state, revision=state.revision + 1)
    policy.update_inputs(wm_state=updated, scope=scope)
    assert policy.snapshot().window_manager_source_revision == updated.revision
