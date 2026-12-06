"""W4.12-A7.1 deterministic multi-owner in-process acceptance.

The module composes existing test fixtures; it is not a production coordinator.
"""
from dataclasses import replace

from runtime.accessibility_action_bridge import ActionBridgeStatus
from runtime.accessibility_announcements import (
    AccessibilityAnnouncementQueue, AnnouncementStatus,
)
from runtime.accessibility_navigation import (
    AccessibilityCursorRef, AccessibilityNavigationOwner, NavigationCommand,
    NavigationRequest, NavigationStatus,
)
from runtime.accessibility_semantic_tree import (
    PrivacyDecisionRef, SemanticDisclosureKind, SemanticLivePolicy, SemanticNodeRef,
)
from runtime.accessibility_tree_owner import SemanticTreeOwnerStatus

from test_accessibility_tree_owner import (
    Provider as TreeProvider, make_fragment, make_owner as make_tree_owner,
)
from test_accessibility_navigation import (
    TREE as NAV_TREE, RAIL, TRAY, RECOVERY, make_tree as make_navigation_tree,
)
from test_accessibility_window_activation import (
    NODE as ACTION_NODE, make_service, make_action, make_bridge, dispatch,
)
from test_accessibility_announcements import Provider as AnnouncementProvider


def test_tree_model_navigation_and_source_revision_are_composed_without_focus_or_wm_mutation():
    provider = TreeProvider(make_fragment(owner="workspace-service"))
    tree_owner = make_tree_owner(provider)
    assert tree_owner.refresh().status is SemanticTreeOwnerStatus.COMMITTED
    first = tree_owner.snapshot()
    model = tree_owner.model_state()
    assert model.snapshot is first
    assert first.nodes[0].source == first.source_refs[0]

    # Navigation consumes an immutable full snapshot; its cursor is an independent owner.
    nav = AccessibilityNavigationOwner(
        AccessibilityCursorRef("accessibility-navigation", "integration-cursor", 1),
        RAIL, (RAIL, TRAY, RECOVERY),
    )
    nav_snapshot = make_navigation_tree()
    assert nav.update_tree(nav_snapshot).status is NavigationStatus.TREE_UPDATED
    before_cursor = nav.snapshot()
    request = NavigationRequest(
        "integration-next", 1, before_cursor.cursor, before_cursor.cursor_revision,
        before_cursor.tree, before_cursor.tree_revision, NavigationCommand.NEXT,
    )
    moved = nav.navigate(request)
    assert moved.status in (NavigationStatus.MOVED, NavigationStatus.AT_BOUNDARY)
    assert nav.snapshot().cursor_revision >= before_cursor.cursor_revision

    provider.fragment = make_fragment(owner="workspace-service", revision=2, name="Studio")
    refreshed = tree_owner.refresh()
    assert refreshed.status is SemanticTreeOwnerStatus.COMMITTED
    assert refreshed.snapshot.revision == first.revision + 1
    assert refreshed.snapshot.nodes[0].name == "Studio"
    # A foreign/stale navigation tree cannot silently replace the cursor's current tree.
    stale = nav.update_tree(nav_snapshot)
    assert stale.status is NavigationStatus.DUPLICATE


def test_exact_window_activation_and_replay_use_real_target_owner():
    service, policy, window, _, _ = make_service()
    action = make_action(window)
    bridge, _adapter = make_bridge(service, policy, action)
    before = service.snapshot()
    accepted = dispatch(bridge, action)
    assert accepted.status is ActionBridgeStatus.ACCEPTED
    assert accepted.target_ack.focus_request is not None
    assert service.snapshot().active_window == window
    revision = service.snapshot().revision
    replay = dispatch(bridge, action)
    assert replay.status is ActionBridgeStatus.DUPLICATE
    assert service.snapshot().revision == revision
    assert service.snapshot() is not before


def test_inactive_workspace_is_deferred_and_followup_is_not_implicitly_executed():
    service, policy, window, _ws1, ws2 = make_service(workspace_index=1)
    action = make_action(window)
    bridge, _adapter = make_bridge(service, policy, action)
    before = service.snapshot()
    result = dispatch(bridge, action)
    assert result.status is ActionBridgeStatus.DEFERRED
    assert result.target_ack.workspace_request.target == ws2
    assert result.target_ack.focus_request is None
    assert service.snapshot() is before


def test_announcement_intents_are_current_name_only_and_fail_closed_after_redaction():
    provider = AnnouncementProvider(name="Connected", live=SemanticLivePolicy.POLITE_STATUS)
    # Use the announcement fixture's trusted static-public semantic owner.
    from test_accessibility_announcements import make_owner
    owner, _ = make_owner(provider)
    queue = AccessibilityAnnouncementQueue(owner, pending_limit=2, receipt_limit=2)
    node = SemanticNodeRef("public-source", "status-node", 1)
    first = queue.publish(node, locale="en-US")
    assert first.status is AnnouncementStatus.ACCEPTED
    assert first.intent.text == "Connected"
    assert first.intent.text_source == "semantic-node-name"
    assert queue.publish(node, locale="en-US").status is AnnouncementStatus.DUPLICATE
    assert queue.is_current(first.intent)

    provider.name = "Private item"
    provider.disclosure = SemanticDisclosureKind.REDACTED
    provider.live = SemanticLivePolicy.NONE
    provider.revision = 2
    refreshed = owner.refresh()
    assert refreshed.status is SemanticTreeOwnerStatus.COMMITTED
    assert queue.is_current(first.intent) is False
    # Redacted current node cannot create a new announcement.
    assert queue.publish(node, locale="en-US").status is AnnouncementStatus.REJECTED


def test_dynamic_privacy_filtered_publication_and_stale_refs_fail_closed():
    provider = TreeProvider(make_fragment(owner="workspace-service"))
    owner = make_tree_owner(provider)
    assert owner.refresh().snapshot is not None
    current = owner.snapshot()
    stale_ref = replace(current.nodes[0].ref, generation=2)
    queue = AccessibilityAnnouncementQueue(owner)
    assert queue.publish(stale_ref, locale="en").status is AnnouncementStatus.STALE

    # Even a structurally valid opaque receipt is not a Privacy authority.
    blocked_provider = TreeProvider(make_fragment(
        owner="workspace-service", revision=1,
        disclosure=SemanticDisclosureKind.PRIVACY_FILTERED,
        privacy=PrivacyDecisionRef("untrusted-placeholder", "opaque", 1, 1),
        name="not publishable",
    ))
    blocked_owner = make_tree_owner(blocked_provider)
    assert blocked_owner.refresh().status is SemanticTreeOwnerStatus.REJECTED
    assert blocked_owner.snapshot() is None
    assert AccessibilityAnnouncementQueue(blocked_owner).publish(
        SemanticNodeRef("workspace-service", "workspace-root", 1), locale="en",
    ).status is AnnouncementStatus.UNAVAILABLE
