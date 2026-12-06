"""W4.12-A5.3 real in-process WindowManager/Policy activation adapter tests."""
from dataclasses import replace

from runtime.accessibility_action_bridge import (
    ActionBridgeStatus, SemanticActionBridge,
)
from runtime.accessibility_semantic_tree import (
    SemanticActionKind, SemanticActionParameter, SemanticActionRef,
    SemanticDisclosureKind, SemanticNodeRef, SemanticNodeSnapshot, SemanticRole,
    SemanticSourceRef, SemanticTreeRef,
)
from runtime.accessibility_tree_owner import (
    SemanticSourceBinding, SemanticSourceFragment, SemanticSourceRegistry, SemanticTreeOwner,
)
from runtime.accessibility_window_activation import WindowManagerActivationAdapter
from runtime.policy import CapabilityGrant, PolicyGrantOutcome, PolicyModule
from runtime.policy_capability import PolicyCapabilityAdapter
from runtime.spatial_contracts import (
    AppInstanceRef, AppRuntimeState, DisplayMappingRef, LogicalRect, WindowRef, WorkspaceRef,
)
from runtime.window_manager import WindowManagerService
from runtime.window_manager_model import (
    CapabilityDecision, CapabilityDecisionKind, CapabilityId, RequestRef,
    TransitionStatus, create_state,
)

WINDOW_OWNER = "window-manager"
APP_OWNER = "app-runtime"
WORKSPACE_OWNER = "workspace-service"
DISPLAY_OWNER = "display-service"
POLICY_OWNER = "policy.module"
FOCUS_OWNER = "focus-policy"
TREE = SemanticTreeRef("accessibility-tree", "desktop", 1)
SOURCE = SemanticSourceRef(WINDOW_OWNER, "window-object", 2, 1, "fragment")
NODE = SemanticNodeRef(WINDOW_OWNER, "window-node", 2)
REQUESTER = "assistive-session"
REQUESTER_GENERATION = 3


class Provider:
    def __init__(self, action):
        self.action = action

    def read_semantic_fragment(self):
        node = SemanticNodeSnapshot(
            NODE, SemanticRole.ROOT, "Window", SOURCE,
            SemanticDisclosureKind.STATIC_PUBLIC, actions=(self.action,),
        )
        return SemanticSourceFragment(SOURCE, (NODE,), (node,))


def make_tree(action):
    provider = Provider(action)
    registry = SemanticSourceRegistry((
        SemanticSourceBinding(WINDOW_OWNER, 2, provider, allow_static_public=True),
    ))
    owner = SemanticTreeOwner(TREE, registry)
    assert owner.refresh().snapshot is not None
    return owner


def make_service(*, workspace_index=0):
    ws1 = WorkspaceRef(WORKSPACE_OWNER, "workspace-1", 1)
    ws2 = WorkspaceRef(WORKSPACE_OWNER, "workspace-2", 1)
    display = DisplayMappingRef(DISPLAY_OWNER, "display-1", 1)
    state = create_state(
        window_owner=WINDOW_OWNER, app_runtime_owner=APP_OWNER,
        workspace_owner=WORKSPACE_OWNER, display_owner=DISPLAY_OWNER,
        policy_owner=POLICY_OWNER, focus_owner=FOCUS_OWNER,
        shell_owner="shell-composition", presentation_owner="presentation",
        workspaces=(ws1, ws2), mappings=(display,),
        active_workspace=ws1,
    )
    service = WindowManagerService(state)
    workspace = (ws1, ws2)[workspace_index]
    app = AppInstanceRef(APP_OWNER, "instance-1", 1, "app-1", "1.0")
    window = WindowRef(WINDOW_OWNER, "window-1", 1)
    geometry = LogicalRect("workspace-logical", 10, 20, 400, 300, display)
    create_request = RequestRef(
        "create-window-1", "bootstrap", WINDOW_OWNER, "create-idem-1", "create-fp-1",
        target_generation=1, source_generation=1, request_sequence=1,
    )
    create_capability = CapabilityDecision(
        POLICY_OWNER, 1, "create-decision", create_request.request_id,
        create_request.fingerprint, create_request.source_owner, 1,
        CapabilityId.WINDOW_CREATE, WINDOW_OWNER, window.window_id, window.generation,
        CapabilityDecisionKind.ALLOW, "fixture-create",
    )
    created = service.create_window(
        create_request, create_capability, window, app, workspace, geometry,
        AppRuntimeState.RUNNING,
    )
    assert created.status is TransitionStatus.ACCEPTED
    policy = PolicyModule(owner_id=POLICY_OWNER)
    policy.set_capability_grant(CapabilityGrant(
        REQUESTER, REQUESTER_GENERATION, CapabilityId.WINDOW_ACTIVATE.value,
        WINDOW_OWNER, window.window_id, window.generation,
    ))
    service.update_capability_policy_generation(
        source_owner=POLICY_OWNER, generation=policy.policy_generation,
    )
    return service, policy, window, ws1, ws2


def make_action(window, *, parameters=()):
    return SemanticActionRef(
        "activate-window", window.owner_id, window.window_id, window.generation,
        SemanticActionKind.ACTIVATE, parameters,
    )


def make_bridge(service, policy, action):
    tree = make_tree(action)
    adapter = WindowManagerActivationAdapter(service, PolicyCapabilityAdapter(policy))
    bridge = SemanticActionBridge(
        REQUESTER, REQUESTER_GENERATION, tree_owner=tree, resolver=adapter,
        policy=adapter, targets=((WINDOW_OWNER, adapter),),
    )
    return bridge, adapter


def dispatch(bridge, action, key="activate-idem-1", sequence=1):
    return bridge.dispatch(NODE, action, sequence=sequence, idempotency_key=key)


def test_exact_snapshot_window_ref_is_resolved_and_real_activation_commits():
    service, policy, window, _, _ = make_service()
    action = make_action(window)
    bridge, adapter = make_bridge(service, policy, action)
    resolved = adapter.resolve_exact(action)
    assert resolved is not None and resolved.typed_ref is window

    result = dispatch(bridge, action)
    assert result.status is ActionBridgeStatus.ACCEPTED
    assert result.target_ack is not None
    assert result.target_ack.focus_request is not None
    assert result.target_ack.workspace_request is None
    assert result.target_ack.target_revision == service.snapshot().revision
    assert service.snapshot().active_window == window


def test_workspace_prerequisite_is_preserved_as_a_typed_deferred_result():
    service, policy, window, _, ws2 = make_service(workspace_index=1)
    action = make_action(window)
    bridge, _ = make_bridge(service, policy, action)
    before = service.snapshot()

    result = dispatch(bridge, action)

    assert result.status is ActionBridgeStatus.DEFERRED
    assert result.target_ack is not None
    assert result.target_ack.workspace_request is not None
    assert result.target_ack.workspace_request.target == ws2
    assert result.target_ack.focus_request is None
    assert service.snapshot() is before


def test_missing_exact_window_ref_never_resolves_or_reaches_policy():
    service, policy, window, _, _ = make_service()
    action = make_action(replace(window, generation=2))
    adapter = WindowManagerActivationAdapter(service, PolicyCapabilityAdapter(policy))
    assert adapter.resolve_exact(action) is None
    assert adapter.resolve_exact(replace(action, target_owner="foreign-owner")) is None


def test_activation_parameters_are_not_silently_ignored():
    service, policy, window, _, _ = make_service()
    action = make_action(window, parameters=(SemanticActionParameter("mode", "force"),))
    adapter = WindowManagerActivationAdapter(service, PolicyCapabilityAdapter(policy))
    assert adapter.resolve_exact(action) is None


def test_missing_policy_grant_fails_closed_without_window_mutation():
    service, policy, window, _, _ = make_service()
    policy.revoke_capability_grant(CapabilityGrant(
        REQUESTER, REQUESTER_GENERATION, CapabilityId.WINDOW_ACTIVATE.value,
        WINDOW_OWNER, window.window_id, window.generation,
    ))
    service.update_capability_policy_generation(
        source_owner=POLICY_OWNER, generation=policy.policy_generation,
    )
    action = make_action(window)
    bridge, _ = make_bridge(service, policy, action)
    before = service.snapshot()

    result = dispatch(bridge, action)

    assert result.status is ActionBridgeStatus.UNAVAILABLE
    assert result.target_ack is None
    assert service.snapshot() is before


def test_window_manager_owner_generation_is_not_confused_with_window_generation():
    service, policy, window, _, _ = make_service()
    service.update_window_owner_generation(source_owner=WINDOW_OWNER, generation=2)
    action = make_action(window)  # WindowRef.generation remains 1.
    bridge, adapter = make_bridge(service, policy, action)
    resolved = adapter.resolve_exact(action)
    assert resolved.generation == 1
    result = dispatch(bridge, action)
    assert result.status is ActionBridgeStatus.ACCEPTED
    assert result.target_ack.target_generation == 1
    assert service.snapshot().window_owner_generation == 2


def test_policy_generation_change_after_query_is_rejected_by_window_manager():
    service, policy, window, _, _ = make_service()
    action = make_action(window)
    tree = make_tree(action)
    adapter = WindowManagerActivationAdapter(service, PolicyCapabilityAdapter(policy))

    class AdvancingPolicyPort:
        def resolve_exact(self, action):
            return adapter.resolve_exact(action)

        def decide(self, request, target):
            decision = adapter.decide(request, target)
            service.update_capability_policy_generation(
                source_owner=POLICY_OWNER,
                generation=service.snapshot().capability_policy_generation + 1,
            )
            return decision

        def execute(self, request, target, decision):
            return adapter.execute(request, target, decision)

    port = AdvancingPolicyPort()
    bridge = SemanticActionBridge(
        REQUESTER, REQUESTER_GENERATION, tree_owner=tree, resolver=port,
        policy=port, targets=((WINDOW_OWNER, port),),
    )
    before = service.snapshot()
    result = dispatch(bridge, action)
    assert result.status is ActionBridgeStatus.REJECTED
    assert service.snapshot().active_window is None
    assert service.snapshot().revision == before.revision + 1


def test_bridge_exact_replay_does_not_mutate_window_twice():
    service, policy, window, _, _ = make_service()
    action = make_action(window)
    bridge, _ = make_bridge(service, policy, action)
    first = dispatch(bridge, action)
    revision = service.snapshot().revision
    duplicate = dispatch(bridge, action)
    assert first.status is ActionBridgeStatus.ACCEPTED
    assert duplicate.status is ActionBridgeStatus.DUPLICATE
    assert service.snapshot().revision == revision


def test_closed_or_non_ready_window_is_rejected_by_final_owner():
    service, policy, window, _, _ = make_service()
    close_request = RequestRef(
        "close-window-1", "lifecycle-owner", WINDOW_OWNER, "close-idem-1", "close-fp-1",
        target_generation=1, source_generation=1, request_sequence=1,
    )
    close_capability = CapabilityDecision(
        POLICY_OWNER, service.snapshot().capability_policy_generation, "close-decision",
        close_request.request_id, close_request.fingerprint, close_request.source_owner, 1,
        CapabilityId.WINDOW_CLOSE, WINDOW_OWNER, window.window_id, window.generation,
        CapabilityDecisionKind.ALLOW, "fixture-close",
    )
    service.begin_close(close_request, close_capability, window)
    action = make_action(window)
    bridge, _ = make_bridge(service, policy, action)
    result = dispatch(bridge, action)
    assert result.status is ActionBridgeStatus.REJECTED
    assert service.snapshot().window(window).lifecycle.value == "closing"


def test_explicit_policy_deny_never_reaches_window_manager_mutation():
    service, policy, window, _, _ = make_service()
    policy.set_capability_grant(CapabilityGrant(
        REQUESTER, REQUESTER_GENERATION, CapabilityId.WINDOW_ACTIVATE.value,
        WINDOW_OWNER, window.window_id, window.generation,
        outcome=PolicyGrantOutcome.DENY,
    ))
    service.update_capability_policy_generation(
        source_owner=POLICY_OWNER, generation=policy.policy_generation,
    )
    action = make_action(window)
    bridge, _ = make_bridge(service, policy, action)
    before = service.snapshot()
    result = dispatch(bridge, action)
    assert result.status is ActionBridgeStatus.REJECTED
    assert result.target_ack is None
    assert service.snapshot() is before
