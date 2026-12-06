"""Real-owner, deterministic integration tests for W4.11-D3H1."""
from dataclasses import replace

import pytest

from runtime.app_lifecycle_adapter import AppLifecycleAdapter, AdapterApplyStatus
from runtime.display_mapping import (
    DisplayMappingDescriptor, DisplayMappingProvider, DisplaySafeInsets,
)
from runtime.focus_policy import FocusPolicy
from runtime.graph.application_supervisor import GraphApplicationSupervisor
from runtime.policy import CapabilityGrant, PolicyModule
from runtime.presentation import Rect
from runtime.presentation_supervisor import PresentationSupervisor, SubmitStatus
from runtime.scene import DrawCommand, SceneFrame
from runtime.shell_composition import (
    ShellCompositionCoordinator, ShellCompositionPolicySnapshot,
)
from runtime.spatial_contracts import (
    AppInstanceRef, AppRuntimeState, DisplayMappingRef, FocusScopeKind, FocusScopeSnapshot,
    FocusTargetKind, FocusTargetRef, FocusTransitionIntent,
    FocusTransitionRequest, LogicalRect, ShellCompositionOutcome,
    WindowLifecycle, WindowRef, WindowVisibility, WorkspaceRef,
)
from runtime.window_manager import WindowManagerService
from runtime.window_manager_model import (
    CapabilityId, RequestRef, create_state,
)
from runtime.workspace_service import (
    WorkspaceCapabilityId, WorkspaceRequestRef, WorkspaceService,
    WorkspaceServiceLimits, WorkspaceMutationStatus,
)
from runtime.spatial_integration_harness import (
    IntegrationStepStatus, SpatialIntegrationError, SpatialIntegrationHarness,
)

WS = "workspace-service"
DISPLAY = "display-mapping"
DISPLAY_SOURCE = "display-source"
POLICY = "capability-policy"
WM = "window-manager"
APP = "app-runtime"
FOCUS = "focus-policy"
SHELL = "os-shell"
PRESENTATION = "presentation"


def _scope(*, revision=1, kind=FocusScopeKind.ROOT, panel_allowed=False):
    anchor = FocusTargetRef(SHELL, "safe-anchor", 1, FocusTargetKind.SHELL_SURFACE)
    panel = FocusTargetRef(SHELL, "system-modal", 1, FocusTargetKind.SHELL_SURFACE)
    targets = (anchor, panel)
    if kind == FocusScopeKind.ROOT:
        return FocusScopeSnapshot(SHELL, 1, revision, "root", 1, kind, False,
                                  targets, targets if panel_allowed else (anchor,),
                                  None, anchor)
    return FocusScopeSnapshot(SHELL, 1, revision, "os-modal", 2, kind, True,
                              targets, (panel,), panel, anchor)


def _descriptor(display_id="display-1", width=1920):
    return DisplayMappingDescriptor(display_id, f"space-{display_id}", width, 1080,
                                    1, 1, 0, DisplaySafeInsets())


def _request_workspace(action, seq, target):
    return WorkspaceRequestRef(
        f"ws-{action}-{seq}", "os-shell", WS, f"ws-idem-{seq}",
        f"ws-fingerprint-{seq}", 1, "workspace-model/1", 1, seq,
    )


def _grant(policy, requester, capability, subject_owner, subject_id):
    return policy.set_capability_grant(CapabilityGrant(
        requester, 1, capability, subject_owner, subject_id, 1,
    ))


def _app_factory():
    class Plan:
        plan_hash = "integration-plan"
    class App:
        runtime = object()
        plan = Plan()
        def close(self):
            return None
    return App()


@pytest.fixture
def system():
    policy = PolicyModule(None, owner_id=POLICY)
    _grant(policy, "os-shell", WorkspaceCapabilityId.CREATE.value, WS, "workspace-2")
    _grant(policy, "os-shell", WorkspaceCapabilityId.SELECT.value, WS, "workspace-2")
    _grant(policy, APP, CapabilityId.WINDOW_CREATE.value, WM, "window-1")
    workspace = WorkspaceService(
        owner_id=WS, policy_owner=POLICY, policy_generation=policy.policy_generation,
        initial_workspace_id="workspace-1", initial_display_name="Desktop",
    )
    provider = DisplayMappingProvider(owner_id=DISPLAY, trusted_source_owner=DISPLAY_SOURCE)
    ws_snapshot = workspace.snapshot()
    state = create_state(
        window_owner=WM, app_runtime_owner=APP, workspace_owner=WS,
        display_owner=DISPLAY, policy_owner=POLICY, focus_owner=FOCUS,
        shell_owner=SHELL, presentation_owner=PRESENTATION,
        workspaces=ws_snapshot.workspaces, mappings=(),
        active_workspace=ws_snapshot.active_workspace,
        capability_policy_generation=policy.policy_generation,
    )
    wm = WindowManagerService(state)
    scope = _scope()
    shell_policy = ShellCompositionPolicySnapshot(SHELL, 1, 1, 1, scope)
    focus = FocusPolicy(owner_id=FOCUS, generation=1, wm_state=state,
                        scope=scope, trusted_requesters=((WM, 1),))
    shell = ShellCompositionCoordinator(policy=shell_policy)
    supervisor = GraphApplicationSupervisor(owner_id=APP, owner_generation=1)
    adapter = AppLifecycleAdapter()
    presentation = PresentationSupervisor()
    harness = SpatialIntegrationHarness(
        workspace=workspace, display_mapping=provider, policy=policy,
        window_manager=wm, focus=focus, shell=shell, supervisor=supervisor,
        lifecycle_adapter=adapter, presentation=presentation,
    )
    harness.publish_mapping(_descriptor())
    yield {
        "policy": policy, "workspace": workspace, "provider": provider,
        "wm": wm, "focus": focus, "shell": shell, "supervisor": supervisor,
        "adapter": adapter, "presentation": presentation, "harness": harness,
    }
    supervisor.close_all()


def _create_app_window(system):
    h = system["harness"]
    supervisor = system["supervisor"]
    instance_id = supervisor.start("calculator", _app_factory, lambda *args: None,
                                   application_version="1")
    lifecycle = h.apply_lifecycle_snapshot()
    app_ref = next(x.app_instance for x in lifecycle.adapter_snapshot.records
                   if x.app_instance.instance_id == instance_id)
    ws = system["workspace"].snapshot().active_workspace
    mapping = system["provider"].get_mapping("display-1")
    ref = WindowRef(WM, "window-1", 1)
    req = RequestRef("create-window-1", APP, WM, "create-idem-1", "create-fp-1",
                     1, "wm-model/2", 1, 1)
    decision = h.policy_adapter.decide_window(req, CapabilityId.WINDOW_CREATE, ref)
    result = system["wm"].create_window(
        req, decision, ref, app_ref, ws,
        LogicalRect(mapping.descriptor.space_id, 0, 0, 640, 480, mapping.ref),
        AppRuntimeState.RUNNING,
    )
    assert result.status.value == "accepted"
    return ref, app_ref


def test_workspace_create_and_select_propagate_exact_catalog_without_focus_side_effect(system):
    h = system["harness"]
    target = WorkspaceRef(WS, "workspace-2", 1)
    created = h.create_workspace(_request_workspace("create", 1, target), target, "Studio")
    assert created.status == WorkspaceMutationStatus.ACCEPTED
    assert system["wm"].snapshot().workspaces == system["workspace"].snapshot().workspaces
    selected = h.select_workspace(_request_workspace("select", 2, target), target)
    assert selected.status == WorkspaceMutationStatus.ACCEPTED
    assert system["wm"].snapshot().active_workspace == target
    assert system["focus"].snapshot().current_target.kind == FocusTargetKind.SHELL_SURFACE


def test_policy_revocation_generation_is_propagated_to_both_consumers(system):
    policy, workspace, wm, h = (system[k] for k in ("policy", "workspace", "wm", "harness"))
    grant = CapabilityGrant(APP, 1, CapabilityId.WINDOW_CREATE.value, WM, "window-1", 1)
    generation = policy.revoke_capability_grant(grant)
    receipt = h.propagate_policy_generation()
    assert receipt.source_revision == generation
    assert workspace.snapshot().revision > 0
    assert wm.snapshot().capability_policy_generation == generation


def test_display_mapping_invalidation_propagates_new_ref_but_old_geometry_is_not_rewritten(system):
    h = system["harness"]
    old = system["provider"].get_mapping("display-1")
    h.invalidate_mapping("display-1")
    new = system["provider"].get_mapping("display-1")
    assert new.ref.generation == old.ref.generation + 1
    assert new.available is False
    assert new.ref in system["wm"].snapshot().mappings
    ack = h.compose("display-1", transaction_id="compose-unavailable", transaction_sequence=1,
                    idempotency_key="compose-unavailable")
    assert ack.outcome == ShellCompositionOutcome.UNAVAILABLE
    assert system["shell"].snapshot() is None


def test_full_window_state_is_used_for_shell_composition_and_exact_replay(system):
    ref, _ = _create_app_window(system)
    h = system["harness"]
    ack = h.compose("display-1", transaction_id="tx-1", transaction_sequence=1,
                    idempotency_key="idem-1")
    assert ack.outcome == ShellCompositionOutcome.COMMITTED
    composition = system["shell"].snapshot()
    assert len(composition.displays[0].projections) == 1
    assert composition.displays[0].projections[0].target == ref
    duplicate = h.compose("display-1", transaction_id="tx-1", transaction_sequence=1,
                          idempotency_key="idem-1")
    assert duplicate.outcome == ShellCompositionOutcome.DUPLICATE
    assert duplicate.composition_revision == ack.composition_revision


def test_focus_policy_consumes_exact_shell_scope_and_modal_preempts_window(system):
    ref, _ = _create_app_window(system)
    h = system["harness"]
    h.compose("display-1", transaction_id="focus-base", transaction_sequence=1,
              idempotency_key="focus-base")
    h.refresh_focus_inputs()
    state = system["wm"].snapshot()
    target = FocusTargetRef.from_window_ref(ref)
    request = FocusTransitionRequest(
        "focus-window", WM, 1, state.revision, target, FocusTransitionIntent.EXPLICIT,
        "user selected window", "focus-idem", "focus-fp", SHELL, 1, 1,
    )
    outcome = h.transition_focus(request)
    assert outcome.outcome.value == "granted"
    modal_scope = _scope(revision=2, kind=FocusScopeKind.OS_MODAL)
    system["shell"].update_policy(ShellCompositionPolicySnapshot(SHELL, 1, 1, 2, modal_scope))
    h.compose("display-1", transaction_id="focus-modal", transaction_sequence=2,
              idempotency_key="focus-modal")
    refreshed = h.refresh_focus_inputs()
    assert refreshed.current_target == modal_scope.preempt_target


def test_lifecycle_gap_requires_full_snapshot_reset_and_then_recovers(system):
    supervisor, h, adapter = (system[k] for k in ("supervisor", "harness", "adapter"))
    supervisor.start("calculator", _app_factory, lambda *args: None, application_version="1")
    initial = h.apply_lifecycle_snapshot()
    assert initial.status == AdapterApplyStatus.APPLIED
    stale = h.apply_lifecycle_events(9999)
    assert stale.status == AdapterApplyStatus.RESET_REQUIRED
    recovered = h.apply_lifecycle_snapshot()
    assert recovered.status == AdapterApplyStatus.DUPLICATE
    assert adapter.snapshot().source_revision == supervisor.lifecycle_snapshot().source_revision


def test_presentation_handoff_requires_matching_committed_shell_mapping_and_is_separate(system):
    _create_app_window(system)
    h = system["harness"]
    ack = h.compose("display-1", transaction_id="present-1", transaction_sequence=1,
                    idempotency_key="present-1")
    mapping = system["provider"].get_mapping("display-1")
    frame = SceneFrame("calculator", 1, (
        DrawCommand("root", Rect(0, 0, 640, 480), 0, 1.0, None),
    ))
    handoff = h.handoff_presentation(ack, mapping=mapping.ref,
                                     application_id="calculator", frame=frame, now=1)
    assert handoff.submit_result.status == SubmitStatus.ACCEPTED
    assert handoff.presentation_snapshot.pending_count == 1
    assert handoff.presentation_snapshot.applications == {}
    assert handoff.composition_ack.outcome == ShellCompositionOutcome.COMMITTED


def test_presentation_handoff_rejects_mapping_not_bound_by_shell_ack(system):
    _create_app_window(system)
    h = system["harness"]
    ack = h.compose("display-1", transaction_id="present-mismatch", transaction_sequence=1,
                    idempotency_key="present-mismatch")
    foreign = DisplayMappingRef("other-provider", "display-1", 1)
    frame = SceneFrame("calculator", 1, (DrawCommand("root", Rect(0, 0, 1, 1), 0, 1.0, None),))
    with pytest.raises(SpatialIntegrationError, match="mapping"):
        h.handoff_presentation(ack, mapping=foreign, application_id="calculator", frame=frame, now=1)
    assert system["presentation"].snapshot().pending_count == 0


def test_downstream_workspace_propagation_failure_does_not_claim_global_rollback(system, monkeypatch):
    h = system["harness"]
    target = WorkspaceRef(WS, "workspace-2", 1)
    created = h.create_workspace(_request_workspace("create", 1, target), target, "Studio")
    assert created.status == WorkspaceMutationStatus.ACCEPTED
    before_workspace = system["workspace"].snapshot()
    original = system["wm"].update_workspace_snapshot
    def fail_once(**kwargs):
        raise RuntimeError("injected downstream fault")
    monkeypatch.setattr(system["wm"], "update_workspace_snapshot", fail_once)
    request = _request_workspace("select", 2, target)
    decision = h.policy_adapter.decide_workspace(request, WorkspaceCapabilityId.SELECT, target)
    result = system["workspace"].select_workspace(request, decision, target)
    assert result.status == WorkspaceMutationStatus.ACCEPTED
    with pytest.raises(SpatialIntegrationError, match="WM propagation failed"):
        h.propagate_workspace_snapshot()
    assert system["workspace"].snapshot().revision > before_workspace.revision
    assert system["wm"].snapshot().active_workspace != target
    monkeypatch.setattr(system["wm"], "update_workspace_snapshot", original)
    h.propagate_workspace_snapshot()
    assert system["wm"].snapshot().active_workspace == target


def test_old_mapping_geometry_cannot_be_used_after_mapping_generation_replacement(system):
    _create_app_window(system)
    h = system["harness"]
    h.compose("display-1", transaction_id="before-replace", transaction_sequence=1,
              idempotency_key="before-replace")
    h.publish_mapping(_descriptor(width=1600))
    with pytest.raises(Exception):
        h.compose("display-1", transaction_id="after-replace", transaction_sequence=2,
                  idempotency_key="after-replace")
    # The WM keeps the old geometry identity until an explicit geometry update is made.
    assert system["wm"].snapshot().windows[0].geometry.mapping.generation == 1
    assert system["wm"].snapshot().mappings[0].generation == 2


def test_stopped_lifecycle_event_is_explicitly_propagated_to_window_manager(system):
    ref, app_ref = _create_app_window(system)
    supervisor, h, wm = system["supervisor"], system["harness"], system["wm"]
    cursor = h.lifecycle_adapter.snapshot().source_revision
    supervisor.stop(app_ref.instance_id)
    result = h.apply_lifecycle_events(cursor)
    assert result.status == AdapterApplyStatus.APPLIED
    record = wm.snapshot().window(ref)
    assert record.app_runtime_state == AppRuntimeState.STOPPED
    assert result.updated_instances == (app_ref.instance_id,)


def test_workspace_rejects_pre_revocation_decision_after_policy_generation_sync(system):
    h, policy, workspace = system["harness"], system["policy"], system["workspace"]
    target = WorkspaceRef(WS, "workspace-2", 1)
    created = h.create_workspace(_request_workspace("create", 1, target), target, "Studio")
    assert created.status == WorkspaceMutationStatus.ACCEPTED
    request = _request_workspace("select", 2, target)
    stale_decision = h.policy_adapter.decide_workspace(request, WorkspaceCapabilityId.SELECT, target)
    revoked = CapabilityGrant(APP, 1, CapabilityId.WINDOW_CREATE.value, WM, "window-1", 1)
    policy.revoke_capability_grant(revoked)
    h.propagate_policy_generation()
    before = workspace.snapshot()
    rejected = workspace.select_workspace(request, stale_decision, target)
    assert rejected.status == WorkspaceMutationStatus.REJECTED
    assert workspace.snapshot() == before


def test_policy_generation_partial_propagation_can_resume_without_reapplying_upstream(system, monkeypatch):
    h, policy, wm, workspace = (system[k] for k in ("harness", "policy", "wm", "workspace"))
    revoked = CapabilityGrant(APP, 1, CapabilityId.WINDOW_CREATE.value, WM, "window-1", 1)
    generation = policy.revoke_capability_grant(revoked)
    original = wm.update_capability_policy_generation
    def fail_once(**kwargs):
        raise RuntimeError("injected WM policy propagation failure")
    monkeypatch.setattr(wm, "update_capability_policy_generation", fail_once)
    with pytest.raises(SpatialIntegrationError, match="policy generation propagation incomplete"):
        h.propagate_policy_generation()
    # Workspace has committed its generation; retry must skip that irreversible step.
    monkeypatch.setattr(wm, "update_capability_policy_generation", original)
    receipt = h.propagate_policy_generation()
    assert receipt.source_revision == generation
    assert wm.snapshot().capability_policy_generation == generation
    assert workspace.snapshot().revision > 0


def test_presentation_handoff_rejects_application_not_in_eligible_composition(system):
    _create_app_window(system)
    h = system["harness"]
    ack = h.compose("display-1", transaction_id="present-app-mismatch", transaction_sequence=1,
                    idempotency_key="present-app-mismatch")
    mapping = system["provider"].get_mapping("display-1")
    frame = SceneFrame("unrelated", 1, (DrawCommand("root", Rect(0, 0, 1, 1), 0, 1.0, None),))
    with pytest.raises(SpatialIntegrationError, match="no eligible projection"):
        h.handoff_presentation(ack, mapping=mapping.ref, application_id="unrelated", frame=frame, now=1)
    assert system["presentation"].snapshot().pending_count == 0


def test_exact_lifecycle_event_replay_does_not_repeat_window_manager_mutation(system):
    ref, app_ref = _create_app_window(system)
    supervisor, h, wm = system["supervisor"], system["harness"], system["wm"]
    cursor = h.lifecycle_adapter.snapshot().source_revision
    supervisor.stop(app_ref.instance_id)
    first = h.apply_lifecycle_events(cursor)
    revision = wm.snapshot().revision
    replay = h.apply_lifecycle_events(cursor)
    assert first.status == AdapterApplyStatus.APPLIED
    assert replay.status == AdapterApplyStatus.DUPLICATE
    assert replay.updated_instances == ()
    assert wm.snapshot().revision == revision


def test_window_manager_rejects_pre_revocation_capability_decision(system):
    policy, h, wm, workspace, provider = (system[k] for k in ("policy", "harness", "wm", "workspace", "provider"))
    request = RequestRef("old-window-decision", APP, WM, "old-window-idem", "old-window-fp",
                         1, "wm-model/2", 1, 77)
    window = WindowRef(WM, "window-1", 1)
    stale_decision = h.policy_adapter.decide_window(request, CapabilityId.WINDOW_CREATE, window)
    grant = CapabilityGrant(APP, 1, CapabilityId.WINDOW_CREATE.value, WM, "window-1", 1)
    policy.revoke_capability_grant(grant)
    h.propagate_policy_generation()
    mapping = provider.get_mapping("display-1")
    app = AppInstanceRef(APP, "unstarted-instance", 1, "calculator", "1")
    result = wm.create_window(
        request, stale_decision, window, app, workspace.snapshot().active_workspace,
        LogicalRect(mapping.descriptor.space_id, 0, 0, 200, 120, mapping.ref),
        AppRuntimeState.RUNNING,
    )
    assert result.status.value == "rejected"
    assert wm.snapshot().window(window) is None
