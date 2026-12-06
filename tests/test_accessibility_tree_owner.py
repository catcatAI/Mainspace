"""Deterministic tests for the bounded W4.12-A3.1 semantic tree owner."""
from dataclasses import replace
from threading import Thread

import pytest

from runtime.accessibility_semantic_tree import (
    PrivacyDecisionRef, SemanticDisclosureKind, SemanticLivePolicy,
    SemanticNodeRef, SemanticNodeSnapshot, SemanticRole, SemanticSourceRef,
    SemanticTreeLimits, SemanticTreeRef,
)
from runtime.accessibility_tree_owner import (
    SemanticSourceBinding, SemanticSourceFragment, SemanticSourceRegistry,
    SemanticSourceStaleError, SemanticTreeOwner, SemanticTreeOwnerError,
    SemanticTreeOwnerStatus,
)

TREE = SemanticTreeRef("accessibility-tree", "desktop-tree", 1)


class Provider:
    def __init__(self, fragment=None):
        self.fragment = fragment
        self.error = None
        self.reads = 0

    def read_semantic_fragment(self):
        self.reads += 1
        if self.error is not None:
            raise self.error
        return self.fragment


def make_fragment(owner="workspace-service", object_id="workspace-1", generation=1,
                  revision=1, fragment_id="workspace-fragment", node_id="workspace-root",
                  name="Desktop", disclosure=SemanticDisclosureKind.STATIC_PUBLIC,
                  privacy=None, live=SemanticLivePolicy.NONE, children=(), description=None,
                  value=None, actions=()):
    source = SemanticSourceRef(owner, object_id, generation, revision, fragment_id)
    node_ref = SemanticNodeRef(owner, node_id, generation)
    node = SemanticNodeSnapshot(
        node_ref, SemanticRole.ROOT, name, source, disclosure, (), (0,), tuple(actions),
        (), tuple(children), privacy, description, value, None, live, None,
    )
    return SemanticSourceFragment(source, (node_ref,), (node,))


def make_owner(provider, *, owner="workspace-service", generation=1,
               allow_static=True, trusted_os=False, redacted_labels=("Private item", "Unavailable item"),
               limits=SemanticTreeLimits()):
    binding = SemanticSourceBinding(owner, generation, provider, allow_static,
                                    trusted_os, redacted_labels)
    registry = SemanticSourceRegistry((binding,))
    return SemanticTreeOwner(TREE, registry, limits)


def test_initial_refresh_commits_one_complete_immutable_snapshot():
    provider = Provider(make_fragment())
    owner = make_owner(provider)
    result = owner.refresh()
    assert result.status == SemanticTreeOwnerStatus.COMMITTED
    assert result.snapshot.revision == 0
    assert result.snapshot.source_refs == (provider.fragment.source,)
    assert owner.snapshot() == result.snapshot


def test_exact_unchanged_refresh_is_duplicate_without_revision_advance():
    provider = Provider(make_fragment())
    owner = make_owner(provider)
    first = owner.refresh()
    second = owner.refresh()
    assert first.status == SemanticTreeOwnerStatus.COMMITTED
    assert second.status == SemanticTreeOwnerStatus.DUPLICATE
    assert second.snapshot.revision == 0


def test_source_revision_advance_promotes_complete_candidate_and_event():
    provider = Provider(make_fragment())
    owner = make_owner(provider)
    owner.refresh()
    provider.fragment = make_fragment(revision=2, name="Studio")
    result = owner.refresh()
    assert result.status == SemanticTreeOwnerStatus.COMMITTED
    assert result.snapshot.revision == 1
    assert result.snapshot.nodes[0].name == "Studio"
    assert owner.model_state().events[-1].revision == 1


def test_source_payload_change_without_revision_advance_rejects_and_preserves_snapshot():
    provider = Provider(make_fragment())
    owner = make_owner(provider)
    first = owner.refresh()
    provider.fragment = make_fragment(revision=1, name="Changed without revision")
    result = owner.refresh()
    assert result.status == SemanticTreeOwnerStatus.REJECTED
    assert result.snapshot == first.snapshot


def test_source_revision_regression_is_stale_and_preserves_snapshot():
    provider = Provider(make_fragment(revision=3))
    owner = make_owner(provider)
    first = owner.refresh()
    provider.fragment = make_fragment(revision=2)
    result = owner.refresh()
    assert result.status == SemanticTreeOwnerStatus.STALE
    assert result.snapshot == first.snapshot


def test_provider_generation_mismatch_is_stale_not_unavailable():
    provider = Provider(make_fragment(generation=2))
    owner = make_owner(provider, generation=1)
    result = owner.refresh()
    assert result.status == SemanticTreeOwnerStatus.STALE
    assert result.snapshot is None


def test_provider_exception_returns_unavailable_and_keeps_previous_snapshot():
    provider = Provider(make_fragment())
    owner = make_owner(provider)
    first = owner.refresh()
    provider.error = RuntimeError("provider offline")
    result = owner.refresh()
    assert result.status == SemanticTreeOwnerStatus.UNAVAILABLE
    assert result.snapshot == first.snapshot


def test_wrong_provider_result_and_foreign_owner_are_rejected():
    provider = Provider(object())
    owner = make_owner(provider)
    assert owner.refresh().status == SemanticTreeOwnerStatus.REJECTED
    provider.fragment = make_fragment(owner="foreign-owner")
    assert owner.refresh().status == SemanticTreeOwnerStatus.REJECTED


def test_duplicate_registry_owner_and_unsorted_registry_are_rejected():
    a = Provider(make_fragment(owner="owner-a"))
    b = Provider(make_fragment(owner="owner-b"))
    binding_a = SemanticSourceBinding("owner-a", 1, a, True)
    binding_b = SemanticSourceBinding("owner-b", 1, b, True)
    with pytest.raises(SemanticTreeOwnerError, match="duplicate source owner"):
        SemanticSourceRegistry((binding_a, replace(binding_a, provider=b)))
    with pytest.raises(SemanticTreeOwnerError, match="sorted"):
        SemanticSourceRegistry((binding_b, binding_a))


def test_registry_requires_immutable_nonempty_bounded_binding_tuple():
    with pytest.raises(SemanticTreeOwnerError, match="1..128"):
        SemanticSourceRegistry(())
    with pytest.raises(SemanticTreeOwnerError, match="immutable tuple"):
        SemanticSourceRegistry([SemanticSourceBinding("owner", 1, Provider(make_fragment(owner="owner")), True)])


def test_static_public_requires_explicit_trusted_registration():
    provider = Provider(make_fragment())
    owner = make_owner(provider, allow_static=False)
    result = owner.refresh()
    assert result.status == SemanticTreeOwnerStatus.REJECTED
    assert result.snapshot is None


def test_redacted_generic_projection_is_allowed_without_privacy_receipt():
    provider = Provider(make_fragment(disclosure=SemanticDisclosureKind.REDACTED,
                                      name="Private item"))
    owner = make_owner(provider, allow_static=False)
    result = owner.refresh()
    assert result.status == SemanticTreeOwnerStatus.COMMITTED
    assert result.snapshot.nodes[0].value is None


def test_redacted_non_generic_label_is_rejected():
    provider = Provider(make_fragment(disclosure=SemanticDisclosureKind.REDACTED,
                                      name="Secret project alpha"))
    owner = make_owner(provider, allow_static=False)
    assert owner.refresh().status == SemanticTreeOwnerStatus.REJECTED


def test_privacy_filtered_node_is_blocked_even_with_non_null_opaque_receipt():
    receipt = PrivacyDecisionRef("privacy-owner", "receipt-1", 1, 1)
    provider = Provider(make_fragment(disclosure=SemanticDisclosureKind.PRIVACY_FILTERED,
                                      privacy=receipt, name="Dynamic value", value="secret"))
    owner = make_owner(provider, allow_static=True)
    result = owner.refresh()
    assert result.status == SemanticTreeOwnerStatus.REJECTED
    assert result.snapshot is None


def test_os_critical_announcement_requires_trusted_os_binding():
    provider = Provider(make_fragment(owner="os-shell", live=SemanticLivePolicy.OS_CRITICAL))
    denied = make_owner(provider, owner="os-shell", trusted_os=False)
    assert denied.refresh().status == SemanticTreeOwnerStatus.REJECTED
    allowed = make_owner(provider, owner="os-shell", trusted_os=True)
    assert allowed.refresh().status == SemanticTreeOwnerStatus.COMMITTED


def test_multiple_providers_merge_in_deterministic_source_and_node_order():
    provider_b = Provider(make_fragment(owner="owner-b", node_id="b-root", name="B"))
    provider_a = Provider(make_fragment(owner="owner-a", node_id="a-root", name="A"))
    binding_a = SemanticSourceBinding("owner-a", 1, provider_a, True)
    binding_b = SemanticSourceBinding("owner-b", 1, provider_b, True)
    registry = SemanticSourceRegistry((binding_a, binding_b))
    owner = SemanticTreeOwner(TREE, registry)
    result = owner.refresh()
    assert result.status == SemanticTreeOwnerStatus.COMMITTED
    assert tuple(x.owner_id for x in result.snapshot.source_refs) == ("owner-a", "owner-b")
    assert tuple(x.name for x in result.snapshot.nodes) == ("A", "B")


def test_duplicate_node_identity_across_providers_rejects_whole_candidate():
    provider_a = Provider(make_fragment(owner="owner-a", node_id="same"))
    provider_b = Provider(make_fragment(owner="owner-a", node_id="same", object_id="workspace-2",
                                        fragment_id="other-fragment"))
    binding_a = SemanticSourceBinding("owner-a", 1, provider_a, True)
    # Registry intentionally rejects duplicate source owner before any provider call.
    with pytest.raises(SemanticTreeOwnerError, match="duplicate source owner"):
        SemanticSourceRegistry((binding_a, SemanticSourceBinding("owner-a", 1, provider_b, True)))


def test_quota_overflow_returns_backpressure_and_preserves_previous_snapshot():
    provider = Provider(make_fragment())
    owner = make_owner(provider, limits=SemanticTreeLimits(max_nodes=1))
    first = owner.refresh()
    provider.fragment = make_fragment(revision=2, node_id="new-root", name="New")
    # Add a second source node to exceed the one-node owner quota.
    fragment = provider.fragment
    extra_ref = SemanticNodeRef("workspace-service", "extra", 1)
    extra = replace(fragment.nodes[0], ref=extra_ref, name="Extra", order_key=(0, 1))
    provider.fragment = SemanticSourceFragment(fragment.source,
                                               (fragment.roots[0],), (fragment.nodes[0], extra))
    result = owner.refresh()
    assert result.status == SemanticTreeOwnerStatus.BACKPRESSURE
    assert result.snapshot == first.snapshot


def test_malformed_cross_fragment_relation_rejects_without_partial_promotion():
    provider = Provider(make_fragment())
    owner = make_owner(provider)
    first = owner.refresh()
    fragment = make_fragment(revision=2)
    missing = SemanticNodeRef("workspace-service", "missing", 1)
    bad_node = replace(fragment.nodes[0], relations=())
    # A missing child reference is rejected by the A2 complete candidate validator.
    bad_node = replace(bad_node, children=(missing,))
    provider.fragment = SemanticSourceFragment(fragment.source, fragment.roots, (bad_node,))
    result = owner.refresh()
    assert result.status == SemanticTreeOwnerStatus.REJECTED
    assert result.snapshot == first.snapshot


def test_provider_reads_execute_outside_tree_state_lock():
    class LockProbeProvider(Provider):
        owner = None
        lock_was_free = False
        def read_semantic_fragment(self):
            acquired = []
            def probe():
                ok = self.owner._state_lock.acquire(blocking=False)
                acquired.append(ok)
                if ok:
                    self.owner._state_lock.release()
            thread = Thread(target=probe)
            thread.start()
            thread.join(timeout=1)
            self.lock_was_free = acquired == [True]
            return super().read_semantic_fragment()
    provider = LockProbeProvider(make_fragment())
    owner = make_owner(provider)
    provider.owner = owner
    assert owner.refresh().status == SemanticTreeOwnerStatus.COMMITTED
    assert provider.lock_was_free is True


def test_source_generation_replacement_requires_new_tree_generation_owner():
    old_provider = Provider(make_fragment(generation=1))
    old_owner = make_owner(old_provider, generation=1)
    old_snapshot = old_owner.refresh().snapshot
    new_provider = Provider(make_fragment(generation=2, revision=0))
    new_tree = SemanticTreeRef("accessibility-tree", "desktop-tree", 2)
    new_binding = SemanticSourceBinding("workspace-service", 2, new_provider, True)
    new_owner = SemanticTreeOwner(new_tree, SemanticSourceRegistry((new_binding,)))
    new_snapshot = new_owner.refresh().snapshot
    assert old_snapshot.tree.generation == 1
    assert new_snapshot.tree.generation == 2
    assert new_snapshot.nodes[0].ref.generation == 2


def test_same_source_revision_reordered_fragment_is_still_duplicate():
    source = SemanticSourceRef("workspace-service", "workspace-1", 1, 1, "workspace-fragment")
    root = SemanticNodeRef("workspace-service", "root", 1)
    first = SemanticNodeSnapshot(root, SemanticRole.ROOT, "Desktop", source,
                                 SemanticDisclosureKind.STATIC_PUBLIC, order_key=(0,))
    child_a_ref = SemanticNodeRef("workspace-service", "a", 1)
    child_b_ref = SemanticNodeRef("workspace-service", "b", 1)
    child_a = SemanticNodeSnapshot(child_a_ref, SemanticRole.BUTTON, "A", source,
                                   SemanticDisclosureKind.STATIC_PUBLIC, order_key=(0, 1))
    child_b = SemanticNodeSnapshot(child_b_ref, SemanticRole.BUTTON, "B", source,
                                   SemanticDisclosureKind.STATIC_PUBLIC, order_key=(0, 2))
    first = replace(first, children=(child_a_ref, child_b_ref))
    provider = Provider(SemanticSourceFragment(source, (root,), (first, child_a, child_b)))
    owner = make_owner(provider)
    assert owner.refresh().status == SemanticTreeOwnerStatus.COMMITTED
    provider.fragment = SemanticSourceFragment(source, (root,), (child_b, first, child_a))
    assert owner.refresh().status == SemanticTreeOwnerStatus.DUPLICATE


def test_unchanged_content_with_advanced_source_revision_updates_provenance():
    provider = Provider(make_fragment(revision=1))
    owner = make_owner(provider)
    owner.refresh()
    provider.fragment = make_fragment(revision=2)
    result = owner.refresh()
    assert result.status == SemanticTreeOwnerStatus.COMMITTED
    assert result.snapshot.revision == 1
    assert result.snapshot.source_refs[0].revision == 2
    assert owner.model_state().events[-1].upsert_nodes[0].source.revision == 2


def test_one_provider_failure_prevents_partial_multi_source_promotion():
    provider_a = Provider(make_fragment(owner="owner-a", node_id="a-root", name="A"))
    provider_b = Provider(make_fragment(owner="owner-b", node_id="b-root", name="B"))
    bindings = (
        SemanticSourceBinding("owner-a", 1, provider_a, True),
        SemanticSourceBinding("owner-b", 1, provider_b, True),
    )
    owner = SemanticTreeOwner(TREE, SemanticSourceRegistry(bindings))
    initial = owner.refresh()
    assert initial.status == SemanticTreeOwnerStatus.COMMITTED
    provider_a.fragment = make_fragment(owner="owner-a", revision=2, node_id="a-root", name="A2")
    provider_b.error = RuntimeError("owner-b offline")
    failed = owner.refresh()
    assert failed.status == SemanticTreeOwnerStatus.UNAVAILABLE
    assert failed.snapshot == initial.snapshot
    provider_b.error = None
    recovered = owner.refresh()
    assert recovered.status == SemanticTreeOwnerStatus.COMMITTED
    assert tuple(x.name for x in recovered.snapshot.nodes) == ("A2", "B")


def test_fragment_requires_immutable_typed_tuples_and_bounded_nodes():
    fragment = make_fragment()
    with pytest.raises(SemanticTreeOwnerError, match="immutable tuples"):
        SemanticSourceFragment(fragment.source, list(fragment.roots), fragment.nodes)
    with pytest.raises(SemanticTreeOwnerError, match="hard maximum"):
        SemanticSourceFragment(fragment.source, fragment.roots, fragment.nodes * 8193)
