"""Explicit deterministic G2 fake-owner replay tests; no external resources."""
from dataclasses import replace

import pytest

from runtime.window_manager_model import (
    AppInstanceRef, AppRuntimeState, CapabilityId, DisplayMappingRef, LogicalRect,
    ModelError, ModelLimits,
    RequestRef, TransitionStatus, WindowRef, WindowVisibility, WorkspaceRef,
    create_state,
)
from runtime.window_manager_replay import (
    FakeAppRuntimeOwner, FakeCapabilityAuthority, FakeDisplayMappingService,
    FakeFocusPolicy, FakePresentationSupervisor, FakeShellCompositionCoordinator,
    FakeWorkspaceService, ReplayError, ReplayOwners, ShellCompositionOutcomeKind,
    WindowManagerReplay,
)
from runtime.window_manager_model import FocusOutcomeKind, PresentationOutcomeKind


WINDOW_OWNER = "window-manager"
APP_OWNER = "app-runtime"
WORKSPACE_OWNER = "workspace-service"
DISPLAY_OWNER = "display-service"
POLICY_OWNER = "capability-policy"
FOCUS_OWNER = "focus-policy"
SHELL_OWNER = "shell-composition"
PRESENTATION_OWNER = "presentation-supervisor"


def make_harness(*, focus=FocusOutcomeKind.GRANTED,
                 presentation=PresentationOutcomeKind.COMPOSED, max_trace=128,
                 capability_generation=1, focus_generation=1):
    ws1 = WorkspaceRef(WORKSPACE_OWNER, "workspace-1", 1)
    ws2 = WorkspaceRef(WORKSPACE_OWNER, "workspace-2", 1)
    display = DisplayMappingRef(DISPLAY_OWNER, "display-1", 1)
    app = AppInstanceRef(APP_OWNER, "instance-1", 1, "app-1", "1.0")
    state = create_state(
        window_owner=WINDOW_OWNER, app_runtime_owner=APP_OWNER,
        workspace_owner=WORKSPACE_OWNER, display_owner=DISPLAY_OWNER,
        policy_owner=POLICY_OWNER, focus_owner=FOCUS_OWNER,
        shell_owner=SHELL_OWNER, presentation_owner=PRESENTATION_OWNER,
        workspaces=(ws1, ws2), mappings=(display,), active_workspace=ws1,
        limits=ModelLimits(max_windows=8, max_receipts=32),
        capability_policy_generation=capability_generation,
        focus_policy_generation=focus_generation,
    )
    owners = ReplayOwners(
        FakeAppRuntimeOwner(APP_OWNER, ((app, AppRuntimeState.RUNNING),)),
        FakeWorkspaceService(WORKSPACE_OWNER, (ws1, ws2), ws1),
        FakeDisplayMappingService(DISPLAY_OWNER, (display,)),
        FakeCapabilityAuthority(POLICY_OWNER, generation=capability_generation),
        FakeFocusPolicy(FOCUS_OWNER, generation=focus_generation, next_outcome=focus),
        FakeShellCompositionCoordinator(SHELL_OWNER),
        FakePresentationSupervisor(PRESENTATION_OWNER, next_outcome=presentation),
    )
    return WindowManagerReplay(state, owners, max_trace=max_trace), app, ws1, ws2, display


def refs(app, workspace, display, name="1"):
    return (WindowRef(WINDOW_OWNER, f"window-{name}", 1),
            LogicalRect("workspace-logical", 10, 20, 400, 300, display))


_REQUEST_SEQUENCE_BY_KEY = {}


def req(action, name="1", *, source_generation=1, target_generation=1):
    key = (action, name, source_generation)
    if key not in _REQUEST_SEQUENCE_BY_KEY:
        _REQUEST_SEQUENCE_BY_KEY[key] = len(_REQUEST_SEQUENCE_BY_KEY) + 1
    return RequestRef(
        f"request-{action}-{name}", "user-session", WINDOW_OWNER,
        f"idem-{action}-{name}", f"fingerprint-{action}-{name}",
        target_generation, "wm-model/2", source_generation,
        _REQUEST_SEQUENCE_BY_KEY[key],
    )


def create_one(harness, app, workspace, display, name="1"):
    window, geometry = refs(app, workspace, display, name)
    report = harness.create(req("create", name), window, app, workspace, geometry)
    return report, window, geometry


def test_owner_call_order_is_app_workspace_display_policy_window_then_presentation():
    harness, app, ws, _, display = make_harness()
    report, _, _ = create_one(harness, app, ws, display)
    assert report.result.status == TransitionStatus.ACCEPTED
    assert [entry.action for entry in report.trace] == [
        "validate-instance", "validate-workspace", "validate-display-mapping",
        "issue-capability", "create-window", "shell-compose", "presentation-outcome",
    ]
    assert report.trace[-2].owner_id == SHELL_OWNER
    assert report.trace[-1].owner_id == PRESENTATION_OWNER


def test_duplicate_create_replay_does_not_duplicate_window_or_presentation():
    harness, app, ws, _, display = make_harness()
    first, window, geometry = create_one(harness, app, ws, display)
    trace_len = len(harness.trace)
    second = harness.create(req("create"), window, app, ws, geometry)
    assert first.result.status == TransitionStatus.ACCEPTED
    assert second.result.status == TransitionStatus.DUPLICATE
    assert len(harness.state.windows) == 1
    assert len(harness.trace) == trace_len + 5
    assert sum(entry.action == "presentation-outcome" for entry in harness.trace) == 1


def test_stale_app_instance_is_rejected_before_workspace_or_window_manager():
    harness, app, ws, _, display = make_harness()
    stale = AppInstanceRef(APP_OWNER, app.instance_id, 2, app.application_id, app.application_version)
    window, geometry = refs(stale, ws, display, "stale-app")
    report = harness.create(req("create", "stale-app"), window, stale, ws, geometry)
    assert report.result.status == TransitionStatus.REJECTED
    assert len(harness.state.windows) == 0
    assert [entry.action for entry in report.trace] == ["validate-instance"]


def test_workspace_or_display_owner_rejection_prevents_window_publication():
    harness, app, ws, _, display = make_harness()
    stale_workspace = WorkspaceRef(WORKSPACE_OWNER, ws.workspace_id, 9)
    window, geometry = refs(app, stale_workspace, display, "stale-ws")
    report = harness.create(req("create", "stale-ws"), window, app, stale_workspace, geometry)
    assert report.result.status == TransitionStatus.REJECTED
    assert len(harness.state.windows) == 0
    assert report.trace[-1].action == "validate-workspace"


def test_activation_selects_workspace_before_focus_and_presentation():
    harness, app, _, ws2, display = make_harness()
    created, window, _ = create_one(harness, app, ws2, display, "other-ws")
    assert created.result.status == TransitionStatus.ACCEPTED
    report = harness.activate(req("activate", "other-ws"), window)
    actions = [entry.action for entry in report.trace]
    select_index = actions.index("select-workspace")
    focus_index = actions.index("focus-decision")
    presentation_index = actions.index("presentation-outcome")
    assert select_index < focus_index < presentation_index
    assert harness.state.active_workspace == ws2
    assert report.result.status == TransitionStatus.ACCEPTED
    assert report.focus_outcome.outcome == FocusOutcomeKind.GRANTED


def test_focus_preemption_does_not_rollback_window_state_or_claim_focus():
    harness, app, ws, _, display = make_harness(focus=FocusOutcomeKind.PREEMPTED)
    _, window, _ = create_one(harness, app, ws, display)
    report = harness.activate(req("activate", "1"), window)
    assert report.result.status == TransitionStatus.ACCEPTED
    assert report.focus_outcome.outcome == FocusOutcomeKind.PREEMPTED
    assert harness.state.active_window == window
    assert not hasattr(harness.state, "keyboard_focus")


def test_presentation_unavailable_is_reported_after_canonical_commit_not_as_visible():
    harness, app, ws, _, display = make_harness(presentation=PresentationOutcomeKind.UNAVAILABLE)
    report, window, _ = create_one(harness, app, ws, display)
    assert report.result.status == TransitionStatus.ACCEPTED
    assert report.shell_projection.outcome == ShellCompositionOutcomeKind.ACCEPTED
    assert report.presentation_outcome.outcome == PresentationOutcomeKind.UNAVAILABLE
    assert harness.state.window(window).visibility == WindowVisibility.VISIBLE
    assert not hasattr(harness.state, "physical_visibility")


def test_display_mapping_generation_refresh_fences_old_geometry():
    harness, app, ws, _, display = make_harness()
    _, window, old_geometry = create_one(harness, app, ws, display)
    replacement = DisplayMappingRef(DISPLAY_OWNER, display.display_id, 2)
    harness.refresh_display((replacement,))
    stale = harness.activate(req("activate", "1"), window)
    assert stale.result.status == TransitionStatus.REJECTED
    assert harness.state.window(window).geometry == old_geometry


def test_close_acknowledgement_is_after_begin_close_and_idempotent():
    harness, app, ws, _, display = make_harness()
    _, window, _ = create_one(harness, app, ws, display)
    report = harness.close(req("close", "1"), window)
    assert report.result.status == TransitionStatus.ACCEPTED
    assert harness.state.window(window).lifecycle.value == "closed"
    actions = [entry.action for entry in report.trace]
    assert actions.index("begin-close") < actions.index("close-acknowledgement")
    duplicate = harness.close(req("close", "1"), window)
    assert duplicate.result.status == TransitionStatus.DUPLICATE


def test_fake_owner_topology_rejects_duplicate_canonical_owner():
    harness, _, _, _, _ = make_harness()
    owners = replace(harness.owners, display=replace(harness.owners.display, owner_id=WORKSPACE_OWNER))
    with pytest.raises(ReplayError):
        WindowManagerReplay(harness.state, owners)


def test_fake_owner_topology_must_match_authoritative_snapshots():
    harness, _, _, _, _ = make_harness()
    owners = replace(harness.owners, workspace=replace(harness.owners.workspace, active_workspace=None))
    with pytest.raises(ReplayError):
        WindowManagerReplay(harness.state, owners)


def test_trace_is_bounded_without_changing_canonical_state():
    harness, app, ws, _, display = make_harness(max_trace=3)
    report, window, _ = create_one(harness, app, ws, display)
    assert len(report.trace) == 3
    assert [entry.sequence for entry in report.trace] == [5, 6, 7]
    assert harness.state.window(window) is not None


def test_identical_replay_produces_identical_state_and_trace():
    first, app1, ws1, _, display1 = make_harness()
    second, app2, ws2, _, display2 = make_harness()
    first_report, first_window, _ = create_one(first, app1, ws1, display1)
    second_report, second_window, _ = create_one(second, app2, ws2, display2)
    assert first.state.windows == second.state.windows
    assert first.state.revision == second.state.revision
    assert first.trace == second.trace
    assert first_window == second_window
    assert first_report.result.status == second_report.result.status


def test_rejected_capability_has_no_partial_window_or_presentation():
    harness, app, ws, _, display = make_harness()
    denied_owners = replace(harness.owners, capability=FakeCapabilityAuthority(
        POLICY_OWNER, denied_operations=(CapabilityId.WINDOW_CREATE.value,)))
    # Explicit fake policy denial fails closed before any WindowRecord publication.
    harness.owners = denied_owners
    window, geometry = refs(app, ws, display, "policy-stale")
    report = harness.create(req("create", "policy-stale"), window, app, ws, geometry)
    assert report.result.status == TransitionStatus.REJECTED
    assert len(harness.state.windows) == 0
    assert all(entry.action != "presentation-outcome" for entry in report.trace)



def test_move_replay_validates_workspace_and_display_before_window_commit():
    harness, app, ws1, ws2, display = make_harness()
    _, window, _ = create_one(harness, app, ws1, display)
    geometry = LogicalRect("workspace-logical", 80, 90, 420, 320, display)
    report = harness.move(req("move", "1"), window, ws2, geometry)
    assert report.result.status == TransitionStatus.ACCEPTED
    assert harness.state.window(window).workspace == ws2
    assert harness.state.window(window).geometry == geometry
    actions = [entry.action for entry in report.trace]
    assert actions.index("validate-workspace") < actions.index("validate-display-mapping")
    assert actions.index("validate-display-mapping") < actions.index("move-window")


def test_app_runtime_failure_event_is_owner_published_and_isolated():
    harness, app, ws, _, display = make_harness()
    _, window, _ = create_one(harness, app, ws, display)
    harness.app_runtime_event(app, AppRuntimeState.FAILED)
    assert harness.state.window(window).app_runtime_state == AppRuntimeState.FAILED
    assert harness.state.window(window).lifecycle.value == "ready"
    assert harness.state.active_window is None
    assert harness.trace[-1].owner_id == APP_OWNER


def test_explicit_capability_denial_rolls_back_without_presentation():
    harness, app, ws, _, display = make_harness()
    harness.owners = replace(harness.owners, capability=FakeCapabilityAuthority(
        POLICY_OWNER, denied_operations=(CapabilityId.WINDOW_CREATE.value,)))
    window, geometry = refs(app, ws, display, "denied")
    report = harness.create(req("create", "denied"), window, app, ws, geometry)
    assert report.result.status == TransitionStatus.REJECTED
    assert report.result.state is harness.state
    assert len(harness.state.windows) == 0
    assert all(entry.action != "presentation-outcome" for entry in report.trace)


def test_stale_display_mapping_is_rejected_before_create_commit():
    harness, app, ws, _, display = make_harness()
    window, geometry = refs(app, ws, display, "stale-display")
    stale = DisplayMappingRef(DISPLAY_OWNER, display.display_id, 7)
    geometry = LogicalRect(geometry.space_id, geometry.x, geometry.y,
                           geometry.width, geometry.height, stale)
    report = harness.create(req("create", "stale-display"), window, app, ws, geometry)
    assert report.result.status == TransitionStatus.REJECTED
    assert len(harness.state.windows) == 0
    assert report.trace[-1].owner_id == DISPLAY_OWNER


def test_close_then_late_move_is_rejected_by_window_owner():
    harness, app, ws1, ws2, display = make_harness()
    _, window, _ = create_one(harness, app, ws1, display)
    harness.close(req("close", "late-move"), window)
    geometry = LogicalRect("workspace-logical", 80, 80, 300, 200, display)
    moved = harness.move(req("move", "late-move"), window, ws2, geometry)
    assert moved.result.status == TransitionStatus.REJECTED
    assert harness.state.window(window).workspace == ws1
    assert harness.state.window(window).lifecycle.value == "closed"


def test_focus_policy_generation_mismatch_fails_before_replay_starts():
    harness, _, _, _, _ = make_harness()
    owners = replace(harness.owners, focus=replace(harness.owners.focus, generation=2))
    with pytest.raises(ReplayError):
        WindowManagerReplay(harness.state, owners)


def test_presentation_pending_is_not_promoted_to_composed_by_harness():
    harness, app, ws, _, display = make_harness(presentation=PresentationOutcomeKind.PENDING)
    report, window, _ = create_one(harness, app, ws, display)
    assert report.presentation_outcome.outcome == PresentationOutcomeKind.PENDING
    assert harness.state.window(window).visibility == WindowVisibility.VISIBLE
    assert report.presentation_outcome.source_revision == harness.state.revision


def test_workspace_owner_snapshot_replacement_is_fenced_and_not_rebound_by_name():
    harness, app, ws, _, display = make_harness()
    _, window, _ = create_one(harness, app, ws, display)
    replacement = WorkspaceRef(WORKSPACE_OWNER, ws.workspace_id, 2)
    harness.refresh_workspace((replacement,), replacement)
    assert harness.state.window(window).workspace == ws
    assert harness.state.window(window).workspace != replacement
    assert harness.state.active_window is None


def test_invalid_display_snapshot_rolls_back_both_owner_and_window_manager():
    harness, _, _, _, _ = make_harness()
    old_owner = harness.owners.display
    old_state = harness.state
    foreign = DisplayMappingRef("foreign-display", "display-x", 1)
    with pytest.raises(ModelError):
        harness.refresh_display((foreign,))
    assert harness.owners.display == old_owner
    assert harness.state is old_state


def test_invalid_workspace_snapshot_rolls_back_both_owner_and_window_manager():
    harness, _, ws, _, _ = make_harness()
    old_owner = harness.owners.workspace
    old_state = harness.state
    foreign = WorkspaceRef("foreign-workspace", "workspace-x", 1)
    with pytest.raises(ModelError):
        harness.refresh_workspace((foreign,), foreign)
    assert harness.owners.workspace == old_owner
    assert harness.state is old_state


def test_invalid_app_runtime_event_rolls_back_owner_and_window_manager():
    harness, app, ws, _, display = make_harness()
    _, window, _ = create_one(harness, app, ws, display)
    old_owner = harness.owners.app_runtime
    old_state = harness.state
    with pytest.raises(ModelError):
        harness.app_runtime_event(app, "not-a-runtime-state")
    assert harness.owners.app_runtime == old_owner
    assert harness.state is old_state
    assert harness.state.window(window).app_runtime_state == AppRuntimeState.RUNNING



def test_fake_owners_support_independent_capability_and_focus_generations():
    harness, app, ws, _, display = make_harness(capability_generation=4, focus_generation=9)
    report, window, _ = create_one(harness, app, ws, display, "independent-policy-epochs")
    assert report.result.status == TransitionStatus.ACCEPTED
    focused = harness.activate(req("activate", "independent-policy-epochs"), window)
    assert focused.focus_outcome.focus_generation == 9



def test_shell_composition_unavailable_prevents_presentation_submission():
    harness, app, ws, _, display = make_harness()
    harness.owners = replace(harness.owners, shell=FakeShellCompositionCoordinator(
        SHELL_OWNER, next_outcome=ShellCompositionOutcomeKind.UNAVAILABLE))
    report, window, _ = create_one(harness, app, ws, display, "shell-unavailable")
    assert report.result.status == TransitionStatus.ACCEPTED
    assert report.shell_projection.outcome == ShellCompositionOutcomeKind.UNAVAILABLE
    assert report.presentation_outcome is None
    assert harness.state.window(window).visibility == WindowVisibility.VISIBLE
    assert harness.trace[-1].owner_id == SHELL_OWNER
