"""Deterministic pure in-memory W4.12-A2 semantic tree model tests."""
from dataclasses import FrozenInstanceError, replace

import pytest

from runtime.accessibility_semantic_tree import (
    DEFAULT_LIMITS, SEMANTIC_TREE_CONTRACT_VERSION, PrivacyDecisionRef,
    SemanticActionKind, SemanticActionParameter, SemanticActionRef,
    SemanticApplyStatus, SemanticDisclosureKind, SemanticLivePolicy,
    SemanticNodeRef, SemanticNodeSnapshot, SemanticNodeState,
    SemanticRelation, SemanticRelationKind, SemanticRole, SemanticSourceRef,
    SemanticTreeError, SemanticTreeEvent, SemanticTreeLimits,
    SemanticTreeModelState, SemanticTreeRef, SemanticTreeSnapshot,
    apply_event, apply_snapshot, validate_snapshot,
)

OWNER = "accessibility-tree"
SOURCE = "workspace-service"
TREE = SemanticTreeRef(OWNER, "desktop-semantic-tree", 1)
SOURCE_REF = SemanticSourceRef(SOURCE, "workspace-1", 1, 1, "fragment-1")


def node(node_id="root", *, role=SemanticRole.ROOT, order=(0,), children=(),
         source=SOURCE_REF, disclosure=SemanticDisclosureKind.STATIC_PUBLIC,
         privacy=None, name="Desktop", value=None, description=None, state=(), actions=(),
         relations=(), live=SemanticLivePolicy.NONE):
    return SemanticNodeSnapshot(
        SemanticNodeRef(source.owner_id, node_id, source.generation), role, name,
        source, disclosure, tuple(state), tuple(order), tuple(actions),
        tuple(relations), tuple(children), privacy, description, value, None, live, None,
    )


def snapshot(nodes=None, *, roots=None, revision=0, tree=TREE, sources=(SOURCE_REF,)):
    nodes = tuple(nodes if nodes is not None else (node(),))
    roots = tuple(roots if roots is not None else (nodes[0].ref,))
    return SemanticTreeSnapshot(SEMANTIC_TREE_CONTRACT_VERSION, tree, revision,
                                tuple(sources), roots, nodes, OWNER)


def test_valid_minimal_tree_snapshot_is_accepted():
    value = snapshot()
    validate_snapshot(value)
    result = apply_snapshot(None, value)
    assert result.status == SemanticApplyStatus.APPLIED
    assert result.state.snapshot == value


def test_exact_snapshot_replay_is_idempotent_and_conflict_rejects():
    initial = apply_snapshot(None, snapshot()).state
    assert apply_snapshot(initial, initial.snapshot).status == SemanticApplyStatus.DUPLICATE
    conflict = replace(initial.snapshot, nodes=(replace(initial.snapshot.nodes[0], name="Changed"),))
    result = apply_snapshot(initial, conflict)
    assert result.status == SemanticApplyStatus.REJECTED
    assert result.state == initial


def test_stale_snapshot_and_foreign_tree_identity_are_rejected_without_mutation():
    initial = apply_snapshot(None, snapshot(revision=3)).state
    stale = apply_snapshot(initial, snapshot(revision=2))
    foreign = apply_snapshot(initial, snapshot(tree=SemanticTreeRef(OWNER, "other-tree", 1)))
    assert stale.status == SemanticApplyStatus.STALE
    assert foreign.status == SemanticApplyStatus.REJECTED
    assert stale.state == initial and foreign.state == initial


def test_new_tree_generation_replaces_old_snapshot_and_clears_event_receipts():
    initial = apply_snapshot(None, snapshot(revision=8)).state
    tree2 = SemanticTreeRef(OWNER, "desktop-semantic-tree", 2)
    newer = snapshot(revision=0, tree=tree2)
    result = apply_snapshot(initial, newer)
    assert result.status == SemanticApplyStatus.APPLIED
    assert result.state.snapshot.tree.generation == 2
    assert result.state.event_highwater == 0
    assert result.state.receipts == ()


def test_privacy_filtered_node_requires_opaque_decision_reference():
    with pytest.raises(SemanticTreeError, match="requires PrivacyDecisionRef"):
        node(disclosure=SemanticDisclosureKind.PRIVACY_FILTERED)
    receipt = PrivacyDecisionRef("privacy-owner", "decision-1", 1, 4)
    filtered = node(disclosure=SemanticDisclosureKind.PRIVACY_FILTERED, privacy=receipt,
                    name="Project Alpha", value="Private value")
    validate_snapshot(snapshot((filtered,)))


def test_redacted_node_cannot_publish_value_or_privacy_receipt():
    with pytest.raises(SemanticTreeError, match="value, description or actions"):
        node(disclosure=SemanticDisclosureKind.REDACTED, value="secret")
    with pytest.raises(SemanticTreeError, match="value, description or actions"):
        node(disclosure=SemanticDisclosureKind.REDACTED, description="leaked")
    receipt = PrivacyDecisionRef("privacy-owner", "decision-1", 1, 4)
    with pytest.raises(SemanticTreeError, match="only privacy-filtered"):
        node(disclosure=SemanticDisclosureKind.REDACTED, privacy=receipt)


def test_only_os_semantic_source_can_mark_critical_announcement():
    with pytest.raises(SemanticTreeError, match="trusted OS"):
        node(live=SemanticLivePolicy.OS_CRITICAL)
    os_source = SemanticSourceRef("os-shell", "system-rail", 1, 1, "rail")
    trusted = node("rail", source=os_source, live=SemanticLivePolicy.OS_CRITICAL)
    validate_snapshot(snapshot((trusted,), sources=(os_source,)))


def test_contradictory_states_and_duplicate_states_reject():
    with pytest.raises(SemanticTreeError, match="contradictory"):
        node(state=(SemanticNodeState.ENABLED, SemanticNodeState.DISABLED))
    with pytest.raises(SemanticTreeError, match="duplicate"):
        node(state=(SemanticNodeState.SELECTED, SemanticNodeState.SELECTED))


def test_node_identity_must_match_source_owner_and_generation():
    with pytest.raises(SemanticTreeError, match="must match"):
        SemanticNodeSnapshot(
            SemanticNodeRef("other-owner", "root", 1), SemanticRole.ROOT,
            "Desktop", SOURCE_REF, SemanticDisclosureKind.STATIC_PUBLIC,
        )


def test_action_schema_is_typed_bounded_and_parameter_names_unique():
    action = SemanticActionRef(
        "activate", "window-manager", "window-1", 2, SemanticActionKind.ACTIVATE,
        (SemanticActionParameter("source", "assistive"),),
    )
    assert action.target_generation == 2
    with pytest.raises(SemanticTreeError, match="duplicate action parameter"):
        SemanticActionRef("a", "wm", "w", 1, SemanticActionKind.SET_VALUE,
                          (SemanticActionParameter("value", "a"),
                           SemanticActionParameter("value", "b")))
    with pytest.raises(SemanticTreeError, match="scalar"):
        SemanticActionParameter("payload", {"secret": "x"})


def test_relations_must_reference_nodes_in_same_tree():
    root_ref = SemanticNodeRef(SOURCE, "root", 1)
    missing_ref = SemanticNodeRef(SOURCE, "missing", 1)
    root_node = node(relations=(SemanticRelation(SemanticRelationKind.CONTROLS,
                                                root_ref, missing_ref),))
    with pytest.raises(SemanticTreeError, match="endpoint is missing"):
        validate_snapshot(snapshot((root_node,)))


def test_child_tree_must_be_reachable_and_have_valid_roots():
    root_ref = SemanticNodeRef(SOURCE, "root", 1)
    child_ref = SemanticNodeRef(SOURCE, "child", 1)
    root_node = node(children=(child_ref,))
    child = node("child", role=SemanticRole.GROUP, order=(0, 1))
    validate_snapshot(snapshot((root_node, child), roots=(root_ref,)))
    with pytest.raises(SemanticTreeError, match="unreachable"):
        validate_snapshot(snapshot((root_node, child), roots=(child_ref,)))


def test_child_cycles_and_ownership_cycles_are_rejected():
    root_ref = SemanticNodeRef(SOURCE, "root", 1)
    child_ref = SemanticNodeRef(SOURCE, "child", 1)
    root_node = node(children=(child_ref,))
    child = node("child", role=SemanticRole.GROUP, order=(0, 1), children=(root_ref,))
    with pytest.raises(SemanticTreeError, match="cycle"):
        validate_snapshot(snapshot((root_node, child)))
    rel = SemanticRelation(SemanticRelationKind.CONTAINS, root_ref, child_ref)
    reverse = SemanticRelation(SemanticRelationKind.OWNS, child_ref, root_ref)
    cyclic_root = node(children=(child_ref,), relations=(rel,))
    cyclic_child = node("child", role=SemanticRole.GROUP, order=(0, 1), relations=(reverse,))
    with pytest.raises(SemanticTreeError, match="relation cycle"):
        validate_snapshot(snapshot((cyclic_root, cyclic_child)))


def test_logical_order_must_be_deterministic_and_independent_of_geometry():
    a = node("a", order=(0, 2))
    b = node("b", role=SemanticRole.GROUP, order=(0, 1))
    with pytest.raises(SemanticTreeError, match="deterministic logical order"):
        validate_snapshot(snapshot((a, b), roots=(a.ref, b.ref)))
    validate_snapshot(snapshot((b, a), roots=(b.ref, a.ref)))


def test_source_provenance_and_source_fragment_bound_are_enforced():
    other = SemanticSourceRef("workspace-service", "workspace-2", 1, 1, "fragment-2")
    value = node(source=other)
    with pytest.raises(SemanticTreeError, match="absent from source_refs"):
        validate_snapshot(snapshot((value,)))
    many = tuple(SemanticSourceRef("owner", f"o-{i}", 1, 0, f"f-{i}") for i in range(3))
    nodes = tuple(node(f"n-{i}", source=ref, order=(i,)) for i, ref in enumerate(many))
    with pytest.raises(SemanticTreeError, match="source fragment capacity"):
        validate_snapshot(snapshot(nodes, roots=tuple(n.ref for n in nodes), sources=many),
                          SemanticTreeLimits(max_source_fragments=2))


def test_node_count_and_depth_limits_fail_closed():
    root_ref = SemanticNodeRef(SOURCE, "root", 1)
    child_ref = SemanticNodeRef(SOURCE, "child", 1)
    nodes = (node(children=(child_ref,)), node("child", role=SemanticRole.GROUP,
                                                order=(0, 1)))
    with pytest.raises(SemanticTreeError, match="tree node capacity"):
        validate_snapshot(snapshot(nodes), SemanticTreeLimits(max_nodes=1))
    with pytest.raises(SemanticTreeError, match="depth quota"):
        validate_snapshot(snapshot(nodes), SemanticTreeLimits(max_depth=1))


def test_tree_snapshot_requires_unique_node_refs_and_root_refs():
    duplicate = node("root", name="first")
    duplicate2 = node("root", name="second")
    with pytest.raises(SemanticTreeError, match="duplicate semantic node"):
        validate_snapshot(snapshot((duplicate, duplicate2)))
    with pytest.raises(SemanticTreeError, match="missing node"):
        validate_snapshot(snapshot((duplicate,), roots=(SemanticNodeRef(SOURCE, "absent", 1),)))


def test_event_applies_contiguous_upsert_and_exact_replay_is_duplicate():
    initial = apply_snapshot(None, snapshot()).state
    root0 = initial.snapshot.nodes[0]
    child = node("child", role=SemanticRole.BUTTON, order=(0, 1))
    root1 = replace(root0, children=(child.ref,))
    event = SemanticTreeEvent("event-1", TREE, 0, 1, (root1, child), (),
                              (root1.ref,), (SOURCE_REF,))
    applied = apply_event(initial, event)
    assert applied.status == SemanticApplyStatus.APPLIED
    assert len(applied.state.snapshot.nodes) == 2
    assert apply_event(applied.state, event).status == SemanticApplyStatus.DUPLICATE


def test_event_id_conflict_gap_and_foreign_tree_are_rejected_without_mutation():
    initial = apply_snapshot(None, snapshot()).state
    first = SemanticTreeEvent("event-1", TREE, 0, 1, (), (), initial.snapshot.roots,
                              initial.snapshot.source_refs)
    applied = apply_event(initial, first)
    conflict = replace(first, source_refs=())
    assert apply_event(applied.state, conflict).status == SemanticApplyStatus.REJECTED
    gap = SemanticTreeEvent("event-3", TREE, 2, 3, (), (), applied.state.snapshot.roots,
                            applied.state.snapshot.source_refs)
    result = apply_event(applied.state, gap)
    assert result.status == SemanticApplyStatus.GAP
    foreign = replace(first, event_id="foreign", tree=SemanticTreeRef(OWNER, TREE.tree_id, 2))
    assert apply_event(applied.state, foreign).status == SemanticApplyStatus.STALE
    assert result.state == applied.state


def test_event_removal_requires_parent_update_and_failed_candidate_preserves_state():
    root_ref = SemanticNodeRef(SOURCE, "root", 1)
    child = node("child", role=SemanticRole.BUTTON, order=(0, 1))
    root_node = node(children=(child.ref,))
    initial = apply_snapshot(None, snapshot((root_node, child), roots=(root_ref,))).state
    bad = SemanticTreeEvent("remove-child", TREE, 0, 1, (), (child.ref,),
                            (root_ref,), (SOURCE_REF,))
    result = apply_event(initial, bad)
    assert result.status == SemanticApplyStatus.REJECTED
    assert result.state == initial


def test_event_receipt_retention_is_bounded_and_highwater_survives_eviction():
    initial = apply_snapshot(None, snapshot()).state
    limits = SemanticTreeLimits(max_events=3, max_receipts=2)
    state = initial
    first_event = None
    for revision in range(1, 4):
        old = state.snapshot.nodes[0]
        updated = replace(old, name=f"Desktop {revision}")
        event = SemanticTreeEvent(f"event-{revision}", TREE, revision - 1, revision,
                                  (updated,), (), state.snapshot.roots, state.snapshot.source_refs)
        if revision == 1:
            first_event = event
        state = apply_event(state, event, limits).state
    assert len(state.receipts) == 2
    assert len(state.events) == 3
    replay = apply_event(state, first_event, limits)
    assert replay.status == SemanticApplyStatus.DUPLICATE
    conflict = replace(first_event, upsert_nodes=(replace(first_event.upsert_nodes[0], name="Conflicting"),))
    assert apply_event(state, conflict, limits).status == SemanticApplyStatus.REJECTED
    assert replay.state.event_highwater == 3


def test_event_cannot_remove_and_upsert_same_identity():
    initial = apply_snapshot(None, snapshot()).state
    root_node = initial.snapshot.nodes[0]
    event = SemanticTreeEvent("contradiction", TREE, 0, 1, (replace(root_node, name="New"),),
                              (root_node.ref,), (root_node.ref,), (SOURCE_REF,))
    result = apply_event(initial, event)
    assert result.status == SemanticApplyStatus.REJECTED
    assert result.state == initial


def test_immutable_snapshots_and_state_are_frozen():
    value = snapshot()
    with pytest.raises(FrozenInstanceError):
        value.revision = 4
    state = apply_snapshot(None, value).state
    with pytest.raises(FrozenInstanceError):
        state.event_highwater = 4


def test_unsupported_contract_version_and_unbounded_limits_are_rejected():
    with pytest.raises(SemanticTreeError, match="unsupported"):
        replace(snapshot(), contract_version="semantic-tree/99")
    with pytest.raises(SemanticTreeError, match="hard maximum"):
        SemanticTreeLimits(max_nodes=9000)


def test_event_journal_and_receipts_are_both_bounded():
    state = apply_snapshot(None, snapshot()).state
    limits = SemanticTreeLimits(max_events=2, max_receipts=3)
    for revision in range(1, 4):
        updated = replace(state.snapshot.nodes[0], name=f"v{revision}")
        event = SemanticTreeEvent(f"bounded-{revision}", TREE, revision - 1, revision,
                                  (updated,), (), state.snapshot.roots, state.snapshot.source_refs)
        state = apply_event(state, event, limits).state
    assert tuple(x.revision for x in state.events) == (2, 3)
    assert tuple(x.revision for x in state.receipts) == (1, 2, 3)
    assert state.event_highwater == state.snapshot.revision == 3


def test_event_replay_becomes_stale_only_after_receipt_and_event_eviction():
    state = apply_snapshot(None, snapshot()).state
    limits = SemanticTreeLimits(max_events=1, max_receipts=1)
    first = None
    for revision in range(1, 3):
        updated = replace(state.snapshot.nodes[0], name=f"state-{revision}")
        event = SemanticTreeEvent(f"evict-{revision}", TREE, revision - 1, revision,
                                  (updated,), (), state.snapshot.roots, state.snapshot.source_refs)
        if revision == 1:
            first = event
        state = apply_event(state, event, limits).state
    assert apply_event(state, first, limits).status == SemanticApplyStatus.STALE


def test_authoritative_same_generation_snapshot_reset_advances_highwater_and_clears_replay_state():
    initial = apply_snapshot(None, snapshot()).state
    root0 = initial.snapshot.nodes[0]
    event = SemanticTreeEvent("before-reset", TREE, 0, 1,
                              (replace(root0, name="Updated"),), (),
                              initial.snapshot.roots, initial.snapshot.source_refs)
    state = apply_event(initial, event).state
    reset_snapshot = snapshot(revision=5)
    reset = apply_snapshot(state, reset_snapshot)
    assert reset.status == SemanticApplyStatus.APPLIED
    assert reset.state.event_highwater == 5
    assert reset.state.events == () and reset.state.receipts == ()
    old_event = replace(event, event_id="old-after-reset")
    assert apply_event(reset.state, old_event).status == SemanticApplyStatus.STALE


def test_default_text_quotas_and_configured_hard_maxima_are_enforced():
    too_long_name = node(name="n" * 257)
    with pytest.raises(SemanticTreeError, match="name length quota"):
        validate_snapshot(snapshot((too_long_name,)))
    validate_snapshot(snapshot((too_long_name,)), SemanticTreeLimits(max_name_chars=300))
    with pytest.raises(SemanticTreeError, match="hard maximum"):
        SemanticTreeLimits(max_name_chars=513)


def test_semantic_name_cannot_be_empty_or_whitespace():
    with pytest.raises(SemanticTreeError, match="semantic name is required"):
        node(name="   ")


def test_child_order_is_deterministic_and_logical():
    root_ref = SemanticNodeRef(SOURCE, "root", 1)
    first = node("first", role=SemanticRole.BUTTON, order=(0, 1))
    second = node("second", role=SemanticRole.BUTTON, order=(0, 2))
    unordered_root = node(children=(second.ref, first.ref))
    with pytest.raises(SemanticTreeError, match="children must use deterministic"):
        validate_snapshot(snapshot((unordered_root, first, second), roots=(root_ref,)))
    ordered_root = replace(unordered_root, children=(first.ref, second.ref))
    validate_snapshot(snapshot((ordered_root, first, second), roots=(root_ref,)))
