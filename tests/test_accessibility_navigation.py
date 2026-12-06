"""Deterministic tests for W4.12-A4.1 independent accessibility navigation."""
from dataclasses import replace

import pytest

from runtime.accessibility_semantic_tree import (
    SEMANTIC_TREE_CONTRACT_VERSION, SemanticDisclosureKind, SemanticLivePolicy, SemanticNodeRef,
    SemanticNodeSnapshot, SemanticNodeState, SemanticRole, SemanticSourceRef,
    SemanticTreeRef, SemanticTreeSnapshot,
)
from runtime.accessibility_navigation import (
    AccessibilityCursorRef, AccessibilityNavigationError, AccessibilityNavigationOwner,
    NavigationCommand, NavigationRequest, NavigationStatus,
)

TREE = SemanticTreeRef("accessibility-tree", "desktop-tree", 1)
OS_SOURCE = SemanticSourceRef("os-shell", "system-shell", 1, 1, "os-fragment")
APP_SOURCE = SemanticSourceRef("workspace-service", "workspace-1", 1, 1, "workspace-fragment")
ROOT = SemanticNodeRef("os-shell", "desktop-root", 1)
RAIL = SemanticNodeRef("os-shell", "system-rail", 1)
TRAY = SemanticNodeRef("os-shell", "system-tray", 1)
RECOVERY = SemanticNodeRef("os-shell", "system-recovery", 1)
HEADING = SemanticNodeRef("workspace-service", "heading", 1)
BUTTON = SemanticNodeRef("workspace-service", "button", 1)
DISABLED = SemanticNodeRef("workspace-service", "disabled-button", 1)
HIDDEN = SemanticNodeRef("workspace-service", "hidden-group", 1)
HIDDEN_CHILD = SemanticNodeRef("workspace-service", "hidden-child", 1)
SEPARATOR = SemanticNodeRef("workspace-service", "separator", 1)
TAIL = SemanticNodeRef("workspace-service", "tail-text", 1)


def make_node(ref, role, name, source, order, *, children=(), state=(), landmark=None):
    return SemanticNodeSnapshot(
        ref, role, name, source, SemanticDisclosureKind.STATIC_PUBLIC,
        tuple(state), tuple(order), (), (), tuple(children), None, None, None,
        landmark, SemanticLivePolicy.NONE, None,
    )


def make_tree(revision=0, tree=TREE, *, omit=(), hide_rail=False, hide_root=False, rename_button="Open"):
    omitted = set(omit)
    root_children = tuple(ref for ref in (RAIL, TRAY, RECOVERY, HEADING, BUTTON,
                                          DISABLED, HIDDEN, SEPARATOR, TAIL)
                          if ref not in omitted)
    nodes = [make_node(ROOT, SemanticRole.ROOT, "Desktop", OS_SOURCE, (0,),
                       children=root_children,
                       state=((SemanticNodeState.HIDDEN_FROM_NAVIGATION,) if hide_root else ()))]
    nodes.extend([
        make_node(RAIL, SemanticRole.LANDMARK, "System rail", OS_SOURCE, (0, 1),
                  state=((SemanticNodeState.HIDDEN_FROM_NAVIGATION,) if hide_rail else ()),
                  landmark="system-rail"),
        make_node(TRAY, SemanticRole.LANDMARK, "System tray", OS_SOURCE, (0, 2), landmark="system-tray"),
        make_node(RECOVERY, SemanticRole.LANDMARK, "System recovery", OS_SOURCE, (0, 3), landmark="system-recovery"),
        make_node(HEADING, SemanticRole.HEADING, "Workspace", APP_SOURCE, (0, 4)),
        make_node(BUTTON, SemanticRole.BUTTON, rename_button, APP_SOURCE, (0, 5)),
        make_node(DISABLED, SemanticRole.BUTTON, "Disabled action", APP_SOURCE, (0, 6),
                  state=(SemanticNodeState.DISABLED,)),
        make_node(HIDDEN, SemanticRole.GROUP, "Hidden group", APP_SOURCE, (0, 7),
                  children=(HIDDEN_CHILD,), state=(SemanticNodeState.HIDDEN_FROM_NAVIGATION,)),
        make_node(HIDDEN_CHILD, SemanticRole.BUTTON, "Hidden child", APP_SOURCE, (0, 7, 1)),
        make_node(SEPARATOR, SemanticRole.SEPARATOR, "Separator", APP_SOURCE, (0, 8)),
        make_node(TAIL, SemanticRole.TEXT, "End marker", APP_SOURCE, (0, 9)),
    ])
    nodes = [node for node in nodes if node.ref not in omitted]
    nodes = tuple(sorted(nodes, key=lambda n: (n.order_key, n.ref.source_owner, n.ref.node_id)))
    roots = (ROOT,) if ROOT not in omitted else ()
    sources = tuple(sorted({node.source for node in nodes}, key=lambda x: (x.owner_id, x.object_id,
                                                                           x.generation, x.revision,
                                                                           x.fragment_id)))
    return SemanticTreeSnapshot(SEMANTIC_TREE_CONTRACT_VERSION, tree, revision,
                                sources, roots, nodes, "accessibility-tree")


def make_owner(tree=None, *, receipt_limit=256):
    return AccessibilityNavigationOwner(
        AccessibilityCursorRef("accessibility-navigation", "main-cursor", 1),
        RAIL, (RAIL, TRAY, RECOVERY), receipt_limit=receipt_limit,
    )


def move(owner, sequence, command, *, target=None, request_id=None,
         cursor_revision=None, tree_revision=None, tree=None):
    cursor = owner.snapshot()
    return owner.navigate(NavigationRequest(
        request_id or f"request-{sequence}", sequence, cursor.cursor,
        cursor.cursor_revision if cursor_revision is None else cursor_revision,
        cursor.tree if tree is None else tree,
        cursor.tree_revision if tree_revision is None else tree_revision,
        command, target,
    ))


def initialized_owner(*, receipt_limit=256):
    owner = make_owner(receipt_limit=receipt_limit)
    result = owner.update_tree(make_tree())
    assert result.status == NavigationStatus.TREE_UPDATED
    return owner


def test_initial_tree_requires_exact_os_landmarks_and_starts_at_safe_anchor():
    owner = make_owner()
    result = owner.update_tree(make_tree())
    assert result.status == NavigationStatus.TREE_UPDATED
    assert result.snapshot.current_node == RAIL
    assert result.snapshot.cursor_revision == 0
    assert result.snapshot.tree_revision == 0


def test_missing_required_os_landmark_makes_initial_navigation_unavailable():
    owner = make_owner()
    result = owner.update_tree(make_tree(omit=(TRAY,)))
    assert result.status == NavigationStatus.UNAVAILABLE
    assert owner.snapshot() is None


def test_missing_required_landmark_on_replacement_preserves_previous_tree():
    owner = initialized_owner()
    first = owner.snapshot()
    result = owner.update_tree(make_tree(revision=1, omit=(RECOVERY,)))
    assert result.status == NavigationStatus.REJECTED
    assert result.snapshot == first
    assert owner.tree_snapshot().revision == 0


def test_required_landmarks_must_be_reachable_through_visible_ancestors():
    owner = make_owner()
    result = owner.update_tree(make_tree(hide_root=True))
    assert result.status == NavigationStatus.UNAVAILABLE
    assert owner.snapshot() is None


def test_empty_tree_fails_closed_without_fabricating_a_cursor_target():
    owner = make_owner()
    empty = SemanticTreeSnapshot(SEMANTIC_TREE_CONTRACT_VERSION, TREE, 0, (), (), (),
                                 "accessibility-tree")
    result = owner.update_tree(empty)
    assert result.status == NavigationStatus.UNAVAILABLE
    assert owner.snapshot() is None


def test_required_landmark_cannot_be_hidden_from_navigation():
    owner = initialized_owner()
    result = owner.update_tree(make_tree(revision=1, hide_rail=True))
    assert result.status == NavigationStatus.REJECTED
    assert owner.snapshot().current_node == RAIL


def test_exact_tree_snapshot_replay_is_duplicate_and_conflicting_revision_rejects():
    owner = initialized_owner()
    tree = owner.tree_snapshot()
    assert owner.update_tree(tree).status == NavigationStatus.DUPLICATE
    conflict = make_tree(revision=0, rename_button="Different")
    assert owner.update_tree(conflict).status == NavigationStatus.REJECTED


def test_tree_revision_regression_and_foreign_tree_are_fenced():
    owner = initialized_owner()
    assert owner.update_tree(make_tree(revision=2)).status == NavigationStatus.TREE_UPDATED
    assert owner.update_tree(make_tree(revision=1)).status == NavigationStatus.STALE
    foreign = replace(make_tree(revision=3),
                      tree=SemanticTreeRef("other-owner", "other-tree", 1),
                      created_by_owner="other-owner")
    assert owner.update_tree(foreign).status == NavigationStatus.REJECTED


def test_tree_generation_replacement_resets_to_exact_safe_anchor_not_same_label():
    owner = initialized_owner()
    move(owner, 1, NavigationCommand.MOVE_TO_NODE, target=BUTTON)
    next_tree = make_tree(revision=0, tree=SemanticTreeRef("accessibility-tree", "desktop-tree", 2),
                          rename_button="Open")
    result = owner.update_tree(next_tree)
    assert result.status == NavigationStatus.TREE_UPDATED
    assert result.snapshot.current_node == RAIL
    assert result.snapshot.cursor_revision == 2


def test_required_anchor_refs_are_exact_and_not_rebound_by_label_or_index():
    owner = initialized_owner()
    changed_rail = SemanticNodeRef("os-shell", "system-rail-v2", 2)
    # Same visible label cannot satisfy the old exact required ref.
    source2 = SemanticSourceRef("os-shell", "system-shell", 2, 1, "os-fragment-v2")
    new_rail = make_node(changed_rail, SemanticRole.LANDMARK, "System rail", source2,
                         (0, 1), landmark="system-rail")
    assert new_rail.name == owner.tree_snapshot().nodes[1].name
    changed_tree = make_tree(revision=1)
    nodes = []
    for node in changed_tree.nodes:
        if node.ref == RAIL:
            nodes.append(new_rail)
        elif node.ref == ROOT:
            nodes.append(replace(node, children=tuple(changed_rail if x == RAIL else x for x in node.children)))
        else:
            nodes.append(node)
    nodes = tuple(nodes)
    changed_tree = replace(changed_tree, nodes=nodes,
                           source_refs=tuple(sorted({n.source for n in nodes},
                                                    key=lambda x: (x.owner_id, x.object_id, x.generation,
                                                                   x.revision, x.fragment_id))))
    result = owner.update_tree(changed_tree)
    assert result.status == NavigationStatus.REJECTED
    assert owner.snapshot().current_node == RAIL


def test_next_previous_are_deterministic_non_wrapping_and_disabled_is_discoverable():
    owner = initialized_owner()
    assert move(owner, 1, NavigationCommand.NEXT).snapshot.current_node == TRAY
    assert move(owner, 2, NavigationCommand.NEXT).snapshot.current_node == RECOVERY
    assert move(owner, 3, NavigationCommand.NEXT).snapshot.current_node == HEADING
    # Explicitly position on the disabled control and verify it remains navigable.
    result = move(owner, 4, NavigationCommand.MOVE_TO_NODE, target=DISABLED)
    assert result.status == NavigationStatus.MOVED
    assert result.snapshot.current_node == DISABLED
    assert move(owner, 5, NavigationCommand.NEXT).snapshot.current_node == TAIL
    boundary = move(owner, 6, NavigationCommand.NEXT)
    assert boundary.status == NavigationStatus.AT_BOUNDARY
    assert boundary.snapshot.current_node == TAIL


def test_hidden_subtree_and_separator_are_skipped():
    owner = initialized_owner()
    move(owner, 1, NavigationCommand.MOVE_TO_NODE, target=DISABLED)
    result = move(owner, 2, NavigationCommand.NEXT)
    assert result.status == NavigationStatus.MOVED
    assert result.snapshot.current_node == TAIL
    assert move(owner, 3, NavigationCommand.MOVE_TO_NODE, target=HIDDEN_CHILD).status == NavigationStatus.REJECTED
    assert move(owner, 4, NavigationCommand.MOVE_TO_NODE, target=SEPARATOR).status == NavigationStatus.REJECTED


def test_landmark_navigation_skips_non_landmarks_and_does_not_wrap():
    owner = initialized_owner()
    assert move(owner, 1, NavigationCommand.NEXT_LANDMARK).snapshot.current_node == TRAY
    assert move(owner, 2, NavigationCommand.NEXT_LANDMARK).snapshot.current_node == RECOVERY
    result = move(owner, 3, NavigationCommand.NEXT_LANDMARK)
    assert result.status == NavigationStatus.AT_BOUNDARY
    assert result.snapshot.current_node == RECOVERY
    assert move(owner, 4, NavigationCommand.PREVIOUS_LANDMARK).snapshot.current_node == TRAY


def test_parent_first_child_home_end_and_first_last_commands():
    owner = initialized_owner()
    assert move(owner, 1, NavigationCommand.PARENT).snapshot.current_node == ROOT
    assert move(owner, 2, NavigationCommand.FIRST_CHILD).snapshot.current_node == RAIL
    assert move(owner, 3, NavigationCommand.END).snapshot.current_node == TAIL
    assert move(owner, 4, NavigationCommand.HOME).snapshot.current_node == ROOT
    assert move(owner, 5, NavigationCommand.LAST).snapshot.current_node == TAIL
    assert move(owner, 6, NavigationCommand.FIRST).snapshot.current_node == ROOT


def test_move_to_node_requires_exact_navigable_node_ref():
    owner = initialized_owner()
    missing = SemanticNodeRef("workspace-service", "not-in-tree", 1)
    assert move(owner, 1, NavigationCommand.MOVE_TO_NODE, target=missing).status == NavigationStatus.REJECTED
    assert move(owner, 2, NavigationCommand.MOVE_TO_NODE, target=BUTTON).snapshot.current_node == BUTTON


def test_cursor_and_tree_revisions_are_independent_and_stale_requests_fence():
    owner = initialized_owner()
    first = move(owner, 1, NavigationCommand.NEXT)
    assert first.snapshot.cursor_revision == 1
    updated = owner.update_tree(make_tree(revision=1, rename_button="Open app"))
    assert updated.status == NavigationStatus.TREE_UPDATED
    assert updated.snapshot.cursor_revision == 2
    stale = move(owner, 2, NavigationCommand.NEXT, tree_revision=0)
    assert stale.status == NavigationStatus.STALE
    assert stale.snapshot.tree_revision == 1


def test_exact_navigation_request_replay_is_duplicate_and_conflict_rejects():
    owner = initialized_owner()
    cursor = owner.snapshot()
    request = NavigationRequest("same-id", 1, cursor.cursor, cursor.cursor_revision,
                                cursor.tree, cursor.tree_revision, NavigationCommand.NEXT)
    first = owner.navigate(request)
    assert first.status == NavigationStatus.MOVED
    assert owner.navigate(request).status == NavigationStatus.DUPLICATE
    conflict = replace(request, command=NavigationCommand.PREVIOUS)
    assert owner.navigate(conflict).status == NavigationStatus.REJECTED


def test_request_sequence_highwater_survives_receipt_eviction():
    owner = initialized_owner(receipt_limit=1)
    move(owner, 1, NavigationCommand.NEXT)
    move(owner, 2, NavigationCommand.NEXT)
    old_cursor = owner.snapshot()
    old = NavigationRequest("request-1", 1, old_cursor.cursor, 0,
                            old_cursor.tree, old_cursor.tree_revision, NavigationCommand.NEXT)
    assert owner.navigate(old).status == NavigationStatus.STALE


def test_request_sequence_gaps_are_allowed_but_replays_below_highwater_are_stale():
    owner = initialized_owner()
    result = move(owner, 10, NavigationCommand.NEXT)
    assert result.status == NavigationStatus.MOVED
    assert move(owner, 9, NavigationCommand.NEXT).status == NavigationStatus.STALE


def test_boundary_request_does_not_advance_cursor_revision_but_is_idempotent():
    owner = initialized_owner()
    move(owner, 1, NavigationCommand.MOVE_TO_NODE, target=TAIL)
    cursor = owner.snapshot()
    boundary = move(owner, 2, NavigationCommand.NEXT)
    assert boundary.status == NavigationStatus.AT_BOUNDARY
    assert boundary.snapshot.cursor_revision == cursor.cursor_revision
    assert move(owner, 2, NavigationCommand.NEXT).status == NavigationStatus.DUPLICATE


def test_removed_current_node_falls_back_to_nearest_surviving_ancestor():
    owner = initialized_owner()
    move(owner, 1, NavigationCommand.MOVE_TO_NODE, target=BUTTON)
    tree = make_tree(revision=1, omit=(BUTTON,))
    result = owner.update_tree(tree)
    assert result.status == NavigationStatus.TREE_UPDATED
    assert result.snapshot.current_node == ROOT


def test_removed_current_node_prefers_surviving_ancestor_over_next_sibling():
    owner = initialized_owner()
    move(owner, 1, NavigationCommand.MOVE_TO_NODE, target=BUTTON)
    result = owner.update_tree(make_tree(revision=1, omit=(BUTTON,)))
    assert result.status == NavigationStatus.TREE_UPDATED
    # The nearest surviving ancestor (ROOT) takes precedence over next sibling.
    assert result.snapshot.current_node == ROOT


def test_cursor_owners_are_isolated_between_accessibility_sessions():
    first = initialized_owner()
    second = initialized_owner()
    move(first, 1, NavigationCommand.NEXT)
    assert first.snapshot().current_node == TRAY
    assert second.snapshot().current_node == RAIL


def test_removed_node_uses_next_surviving_logical_node_when_ancestor_is_gone():
    owner = initialized_owner()
    move(owner, 1, NavigationCommand.MOVE_TO_NODE, target=BUTTON)
    old = owner.tree_snapshot()
    keep = {RAIL, TRAY, RECOVERY, TAIL}
    nodes = tuple(node for node in old.nodes if node.ref in keep)
    roots = (RAIL, TRAY, RECOVERY, TAIL)
    sources = tuple(sorted({node.source for node in nodes},
                           key=lambda x: (x.owner_id, x.object_id, x.generation,
                                          x.revision, x.fragment_id)))
    candidate = replace(old, revision=1, source_refs=sources, roots=roots, nodes=nodes)
    result = owner.update_tree(candidate)
    assert result.status == NavigationStatus.TREE_UPDATED
    assert result.snapshot.current_node == TAIL


def test_hidden_current_node_falls_back_without_focus_side_effect():
    owner = initialized_owner()
    move(owner, 1, NavigationCommand.MOVE_TO_NODE, target=BUTTON)
    # Rebuild with the same exact node identity but hidden from navigation.
    tree = make_tree(revision=1)
    nodes = tuple(replace(n, state=(SemanticNodeState.HIDDEN_FROM_NAVIGATION,))
                  if n.ref == BUTTON else n for n in tree.nodes)
    tree = replace(tree, nodes=nodes)
    result = owner.update_tree(tree)
    assert result.status == NavigationStatus.TREE_UPDATED
    assert result.snapshot.current_node == ROOT
    # The cursor snapshot has no keyboard-focus or selected-window field to mutate.
    assert not hasattr(result.snapshot, "focused_window")


def test_tree_update_preserves_exact_current_node_when_still_navigable():
    owner = initialized_owner()
    move(owner, 1, NavigationCommand.MOVE_TO_NODE, target=BUTTON)
    result = owner.update_tree(make_tree(revision=1, rename_button="Open updated"))
    assert result.status == NavigationStatus.TREE_UPDATED
    assert result.snapshot.current_node == BUTTON


def test_parent_map_rejects_ambiguous_multiple_structural_parents():
    owner = initialized_owner()
    tree = make_tree(revision=1)
    # Add a second parent edge to an existing child while retaining valid refs.
    heading = next(n for n in tree.nodes if n.ref == HEADING)
    heading = replace(heading, children=(BUTTON,))
    nodes = tuple(heading if n.ref == HEADING else n for n in tree.nodes)
    ambiguous = replace(tree, nodes=nodes)
    result = owner.update_tree(ambiguous)
    assert result.status == NavigationStatus.REJECTED
    assert owner.tree_snapshot().revision == 0


def test_constructor_rejects_untrusted_or_non_required_safe_anchor():
    with pytest.raises(AccessibilityNavigationError, match="trusted OS"):
        AccessibilityNavigationOwner(AccessibilityCursorRef("nav", "c", 1), BUTTON,
                                     (BUTTON,), trusted_os_owner_ids=("os-shell",))
    with pytest.raises(AccessibilityNavigationError, match="safe anchor"):
        AccessibilityNavigationOwner(AccessibilityCursorRef("nav", "c", 1), RAIL,
                                     (TRAY, RECOVERY))


def test_cursor_and_request_identity_strings_are_bounded():
    with pytest.raises(AccessibilityNavigationError, match="128 UTF-8 bytes"):
        AccessibilityCursorRef("x" * 129, "cursor", 1)
    owner = initialized_owner()
    cursor = owner.snapshot()
    with pytest.raises(AccessibilityNavigationError, match="128 UTF-8 bytes"):
        NavigationRequest("r" * 129, 1, cursor.cursor, cursor.cursor_revision,
                          cursor.tree, cursor.tree_revision, NavigationCommand.NEXT)


def test_required_landmark_and_trusted_owner_configuration_are_bounded():
    with pytest.raises(AccessibilityNavigationError, match="1..32"):
        AccessibilityNavigationOwner(AccessibilityCursorRef("nav", "cursor", 1),
                                     RAIL, tuple([RAIL] * 33))
    with pytest.raises(AccessibilityNavigationError, match="unique"):
        AccessibilityNavigationOwner(AccessibilityCursorRef("nav", "cursor", 1),
                                     RAIL, (RAIL,), trusted_os_owner_ids=("os-shell", "os-shell"))


def test_navigation_without_tree_is_unavailable():
    owner = make_owner()
    request = NavigationRequest("r1", 1, owner.cursor_ref, 0, TREE, 0, NavigationCommand.NEXT)
    assert owner.navigate(request).status == NavigationStatus.UNAVAILABLE


def test_stale_cursor_revision_is_rejected_and_consumes_request_sequence():
    owner = initialized_owner()
    cursor = owner.snapshot()
    request = NavigationRequest("stale-cursor", 1, cursor.cursor, 99,
                                cursor.tree, cursor.tree_revision, NavigationCommand.NEXT)
    result = owner.navigate(request)
    assert result.status == NavigationStatus.STALE
    next_result = move(owner, 2, NavigationCommand.NEXT)
    assert next_result.status == NavigationStatus.MOVED
    replay = owner.navigate(request)
    assert replay.status == NavigationStatus.DUPLICATE
