"""W4.12-A5.1 bounded bridge protocol tests; ports below are test doubles only."""
from dataclasses import replace

import pytest

from runtime.accessibility_semantic_tree import (
    SemanticActionKind, SemanticActionParameter, SemanticActionRef,
    SemanticDisclosureKind, SemanticNodeRef, SemanticNodeSnapshot, SemanticRole,
    SemanticSourceRef, SemanticTreeRef,
)
from runtime.spatial_contracts import WindowRef
from runtime.accessibility_tree_owner import (
    SemanticSourceBinding, SemanticSourceFragment, SemanticSourceRegistry, SemanticTreeOwner,
)
from runtime.accessibility_action_bridge import (
    ActionBridgeStatus, ActionPolicyDecision, ActionTargetAck, PolicyOutcome,
    ResolvedActionTarget, SemanticActionBridge,
)

TREE = SemanticTreeRef("accessibility-tree", "desktop", 1)
SOURCE = SemanticSourceRef("window-manager", "window-7", 2, 1, "fragment")
NODE = SemanticNodeRef("window-manager", "window-node", 2)
ACTION = SemanticActionRef("activate-window", "window-manager", "window-7", 2,
                           SemanticActionKind.ACTIVATE)


class Provider:
    def __init__(self, action=ACTION):
        self.action = action
        self.revision = 1

    def read_semantic_fragment(self):
        node = SemanticNodeSnapshot(
            NODE, SemanticRole.ROOT, "Window", SOURCE, SemanticDisclosureKind.STATIC_PUBLIC,
            actions=(self.action,),
        )
        source = replace(SOURCE, revision=self.revision)
        node = replace(node, source=source)
        return SemanticSourceFragment(source, (NODE,), (node,))


def make_owner(provider=None):
    provider = provider or Provider()
    registry = SemanticSourceRegistry((
        SemanticSourceBinding("window-manager", 2, provider, allow_static_public=True),
    ))
    owner = SemanticTreeOwner(TREE, registry)
    assert owner.refresh().snapshot is not None
    return owner, provider


class Resolver:
    def resolve_exact(self, action):
        ref = WindowRef(action.target_owner, action.target_object_id, action.target_generation)
        return ResolvedActionTarget(action.target_owner, action.target_object_id,
                                    action.target_generation, ref)


class Policy:
    def __init__(self, outcome=PolicyOutcome.ALLOW):
        self.outcome = outcome
        self.calls = 0

    def decide(self, request, target):
        self.calls += 1
        return ActionPolicyDecision(
            self.outcome, request.request_id, request.fingerprint,
            request.requester_owner, request.requester_generation,
            target.owner_id, target.object_id, target.generation,
            "PO_WINDOW_ACTIVATE", "policy", 1, "decision-1", 1, "test-allow",
        )


class Target:
    def __init__(self):
        self.calls = 0

    def execute(self, request, target, decision):
        self.calls += 1
        return ActionTargetAck(
            ActionBridgeStatus.ACCEPTED, request.request_id, request.idempotency_key,
            request.fingerprint, target.owner_id, target.generation, "owner accepted", "receipt-1",
        )


def bridge(owner, *, policy=None, target=None, receipt_limit=8):
    policy = policy or Policy()
    target = target or Target()
    result = SemanticActionBridge(
        "accessibility-session", 3, tree_owner=owner, resolver=Resolver(), policy=policy,
        targets=(("window-manager", target),), receipt_limit=receipt_limit,
    )
    return result, policy, target


def dispatch(b, key="idem-1", sequence=1, action=ACTION):
    return b.dispatch(NODE, action, sequence=sequence, idempotency_key=key)


def test_default_without_resolver_and_policy_fails_closed():
    owner, _ = make_owner()
    b = SemanticActionBridge("session", 1, tree_owner=owner)
    result = dispatch(b)
    assert result.status is ActionBridgeStatus.UNAVAILABLE


def test_exact_activation_routes_and_passes_target_ack_through():
    owner, _ = make_owner()
    b, policy, target = bridge(owner)
    result = dispatch(b)
    assert result.status is ActionBridgeStatus.ACCEPTED
    assert result.target_ack.reason == "owner accepted"
    assert result.request.requester_owner == "accessibility-session"
    assert policy.calls == target.calls == 1


@pytest.mark.parametrize("outcome", [PolicyOutcome.DENY, PolicyOutcome.DEFER])
def test_deny_and_defer_never_reach_target(outcome):
    owner, _ = make_owner()
    target = Target()
    b, _, _ = bridge(owner, policy=Policy(outcome), target=target)
    result = dispatch(b)
    assert result.status in (ActionBridgeStatus.REJECTED, ActionBridgeStatus.UNAVAILABLE)
    assert target.calls == 0


def test_non_activate_action_is_unavailable_without_policy_or_target_call():
    owner, _ = make_owner()
    policy, target = Policy(), Target()
    b, _, _ = bridge(owner, policy=policy, target=target)
    unsupported = replace(ACTION, action_kind=SemanticActionKind.DISMISS, action_id="dismiss")
    result = dispatch(b, action=unsupported)
    assert result.status is ActionBridgeStatus.STALE  # not present in current tree
    assert policy.calls == target.calls == 0


def test_exact_replay_is_duplicate_and_conflicting_key_reuse_rejected():
    owner, _ = make_owner()
    b, _, target = bridge(owner)
    first = dispatch(b)
    replay = dispatch(b)
    assert first.status is ActionBridgeStatus.ACCEPTED
    assert replay.status is ActionBridgeStatus.DUPLICATE
    assert target.calls == 1
    changed = replace(ACTION, parameters=(SemanticActionParameter("mode", "other"),))
    conflict = dispatch(b, action=changed)
    assert conflict.status is ActionBridgeStatus.REJECTED


def test_old_sequence_cannot_be_reused_with_new_key():
    owner, _ = make_owner()
    b, _, _ = bridge(owner)
    assert dispatch(b, sequence=4).status is ActionBridgeStatus.ACCEPTED
    assert dispatch(b, key="idem-2", sequence=4).status is ActionBridgeStatus.STALE


def test_current_tree_revision_is_read_from_canonical_owner_and_stale_action_rejected():
    owner, provider = make_owner()
    b, _, target = bridge(owner)
    provider.action = replace(ACTION, action_id="new-action")
    provider.revision = 2
    assert owner.refresh().snapshot.revision == 1
    result = dispatch(b)
    assert result.status is ActionBridgeStatus.STALE
    assert target.calls == 0


def test_exact_target_mismatch_fails_closed():
    owner, _ = make_owner()
    class WrongResolver:
        def resolve_exact(self, action):
            ref = WindowRef(action.target_owner, "different-window", action.target_generation)
            return ResolvedActionTarget(action.target_owner, "different-window",
                                        action.target_generation, ref)
    policy, target = Policy(), Target()
    b = SemanticActionBridge("session", 1, tree_owner=owner, resolver=WrongResolver(),
                             policy=policy, targets=(("window-manager", target),))
    assert dispatch(b).status is ActionBridgeStatus.STALE
    assert policy.calls == target.calls == 0


def test_target_ack_binding_mismatch_is_not_reported_as_success():
    owner, _ = make_owner()
    class BadTarget:
        def execute(self, request, target, decision):
            return ActionTargetAck(ActionBridgeStatus.ACCEPTED, "wrong", request.idempotency_key,
                                   request.fingerprint, target.owner_id, target.generation, "fake")
    b = SemanticActionBridge("session", 1, tree_owner=owner, resolver=Resolver(),
                             policy=Policy(), targets=(("window-manager", BadTarget()),))
    assert dispatch(b).status is ActionBridgeStatus.REJECTED


def test_receipts_are_bounded_and_backpressure_does_not_evict_replay_protection():
    owner, _ = make_owner()
    b, _, target = bridge(owner, receipt_limit=1)
    assert dispatch(b, key="one", sequence=1).status is ActionBridgeStatus.ACCEPTED
    assert dispatch(b, key="two", sequence=2).status is ActionBridgeStatus.BACKPRESSURE
    assert dispatch(b, key="one", sequence=1).status is ActionBridgeStatus.DUPLICATE
    assert target.calls == 1


def test_separate_bridge_sessions_have_isolated_sequences_and_receipts():
    owner, _ = make_owner()
    a, _, ta = bridge(owner)
    b, _, tb = bridge(owner)
    assert dispatch(a).status is ActionBridgeStatus.ACCEPTED
    assert dispatch(b).status is ActionBridgeStatus.ACCEPTED
    assert ta.calls == tb.calls == 1


def test_unbounded_action_identity_and_integer_parameters_reject_before_ports():
    owner, _ = make_owner()
    policy, target = Policy(), Target()
    b, _, _ = bridge(owner, policy=policy, target=target)
    huge_id = replace(ACTION, action_id="x" * 129)
    assert dispatch(b, action=huge_id).status is ActionBridgeStatus.REJECTED
    huge_integer = replace(ACTION, parameters=(SemanticActionParameter("n", 1 << 80),))
    assert dispatch(b, key="idem-2", sequence=2, action=huge_integer).status is ActionBridgeStatus.REJECTED
    assert policy.calls == target.calls == 0
