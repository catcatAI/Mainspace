"""W4.12-A6.1 bounded STATIC_PUBLIC announcement-intent queue tests."""
from dataclasses import replace

from runtime.accessibility_announcements import (
    AccessibilityAnnouncementQueue, AnnouncementSeverity, AnnouncementStatus,
)
from runtime.accessibility_semantic_tree import (
    PrivacyDecisionRef, SemanticDisclosureKind, SemanticLivePolicy, SemanticNodeRef, SemanticNodeSnapshot,
    SemanticRole, SemanticSourceRef, SemanticTreeRef,
)
from runtime.accessibility_tree_owner import (
    SemanticSourceBinding, SemanticSourceFragment, SemanticSourceRegistry, SemanticTreeOwner,
)

TREE = SemanticTreeRef("accessibility-tree", "desktop", 1)
SOURCE = SemanticSourceRef("public-source", "status-node", 1, 1, "fragment")
NODE = SemanticNodeRef("public-source", "status-node", 1)


class Provider:
    def __init__(self, *, name="Ready", live=SemanticLivePolicy.POLITE_STATUS,
                 disclosure=SemanticDisclosureKind.STATIC_PUBLIC, owner="public-source",
                 generation=1, trusted_os=False, privacy_decision=None,
                 node_id="status-node"):
        self.name, self.live, self.disclosure = name, live, disclosure
        self.owner, self.generation, self.trusted_os = owner, generation, trusted_os
        self.node_id = node_id
        self.privacy_decision = privacy_decision
        self.revision = 1

    def read_semantic_fragment(self):
        source = SemanticSourceRef(self.owner, "status-node", self.generation,
                                   self.revision, "fragment")
        node_ref = SemanticNodeRef(self.owner, self.node_id, self.generation)
        node = SemanticNodeSnapshot(
            node_ref, SemanticRole.STATUS, self.name, source, self.disclosure,
            description=None if self.disclosure is SemanticDisclosureKind.REDACTED else "private description must not be announced",
            value=None if self.disclosure is SemanticDisclosureKind.REDACTED else "private value must not be announced",
            live_policy=self.live, privacy_decision=self.privacy_decision,
        )
        return SemanticSourceFragment(source, (node_ref,), (node,))


def make_owner(provider=None, *, expect_available=True):
    provider = provider or Provider()
    registry = SemanticSourceRegistry((
        SemanticSourceBinding(
            provider.owner, provider.generation, provider,
            allow_static_public=True, trusted_os_source=provider.trusted_os,
        ),
    ))
    owner = SemanticTreeOwner(TREE, registry)
    result = owner.refresh()
    if expect_available:
        assert result.snapshot is not None
    return owner, provider


def test_static_public_node_name_publishes_with_fixed_severity_and_provenance():
    owner, _ = make_owner(Provider(name="Network ready", live=SemanticLivePolicy.ACTION_REQUIRED))
    queue = AccessibilityAnnouncementQueue(owner)
    result = queue.publish(NODE, locale="en-US")
    assert result.status is AnnouncementStatus.ACCEPTED
    assert result.intent.text == "Network ready"
    assert result.intent.text_source == "semantic-node-name"
    assert result.intent.severity is AnnouncementSeverity.ACTION_REQUIRED
    assert result.intent.tree_revision == 0
    assert result.intent.source_generation == 1


def test_redacted_node_is_not_announcement_source():
    provider = Provider(disclosure=SemanticDisclosureKind.REDACTED, live=SemanticLivePolicy.NONE)
    # Tree owner permits only a registered generic redacted label; use a safe label.
    provider.name = "Private item"
    owner, _ = make_owner(provider)
    queue = AccessibilityAnnouncementQueue(owner)
    assert queue.publish(NODE, locale="en").status is AnnouncementStatus.REJECTED


def test_privacy_filtered_node_cannot_be_published():
    provider = Provider(
        disclosure=SemanticDisclosureKind.PRIVACY_FILTERED,
        privacy_decision=PrivacyDecisionRef("privacy-owner", "receipt-1", 1, 1),
    )
    owner, _ = make_owner(provider, expect_available=False)
    assert owner.snapshot() is None
    assert AccessibilityAnnouncementQueue(owner).publish(NODE, locale="en").status is AnnouncementStatus.UNAVAILABLE


def test_none_live_policy_does_not_publish():
    owner, _ = make_owner(Provider(live=SemanticLivePolicy.NONE))
    queue = AccessibilityAnnouncementQueue(owner)
    assert queue.publish(NODE, locale="en").status is AnnouncementStatus.REJECTED


def test_os_critical_requires_trusted_os_source_and_maps_to_critical():
    trusted = Provider(name="System recovery required", live=SemanticLivePolicy.OS_CRITICAL,
                       owner="os-shell", trusted_os=True)
    owner, _ = make_owner(trusted)
    node_ref = SemanticNodeRef("os-shell", "status-node", 1)
    queue = AccessibilityAnnouncementQueue(owner)
    result = queue.publish(node_ref, locale="en")
    assert result.status is AnnouncementStatus.ACCEPTED
    assert result.intent.severity is AnnouncementSeverity.CRITICAL


def test_os_critical_untrusted_source_is_rejected_by_semantic_contract():
    provider = Provider(live=SemanticLivePolicy.OS_CRITICAL, owner="public-source", trusted_os=False)
    owner, _ = make_owner(provider, expect_available=False)
    assert owner.snapshot() is None
    assert AccessibilityAnnouncementQueue(owner).publish(
        SemanticNodeRef("public-source", "status-node", 1), locale="en",
    ).status is AnnouncementStatus.UNAVAILABLE


def test_exact_replay_is_duplicate_and_does_not_enqueue_twice():
    owner, _ = make_owner()
    queue = AccessibilityAnnouncementQueue(owner)
    first = queue.publish(NODE, locale="en")
    duplicate = queue.publish(NODE, locale="en")
    assert first.status is AnnouncementStatus.ACCEPTED
    assert duplicate.status is AnnouncementStatus.DUPLICATE
    assert len(queue.read_batch()) == 1


def test_progress_coalesces_only_same_node_and_newer_tree_revision():
    provider = Provider(name="20 percent", live=SemanticLivePolicy.PROGRESS)
    owner, _ = make_owner(provider)
    queue = AccessibilityAnnouncementQueue(owner)
    first = queue.publish(NODE, locale="en")
    provider.name = "40 percent"
    provider.revision = 2
    assert owner.refresh().snapshot.revision == 1
    second = queue.publish(NODE, locale="en")
    assert first.status is AnnouncementStatus.ACCEPTED
    assert second.status is AnnouncementStatus.ACCEPTED
    batch = queue.read_batch()
    assert len(batch) == 1 and batch[0].text == "40 percent"
    assert queue.acknowledge(first.intent.event_id).status is AnnouncementStatus.DUPLICATE


def test_action_required_events_are_not_coalesced():
    provider = Provider(name="Approve request", live=SemanticLivePolicy.ACTION_REQUIRED)
    owner, _ = make_owner(provider)
    queue = AccessibilityAnnouncementQueue(owner)
    first = queue.publish(NODE, locale="en")
    provider.name = "Approve updated request"
    provider.revision = 2
    owner.refresh()
    second = queue.publish(NODE, locale="en")
    assert first.status is AnnouncementStatus.ACCEPTED
    assert second.status is AnnouncementStatus.ACCEPTED
    assert [item.text for item in queue.read_batch()] == ["Approve request", "Approve updated request"]


def test_pending_capacity_backpressures_without_silent_eviction():
    provider = Provider(name="First", live=SemanticLivePolicy.ACTION_REQUIRED)
    owner, _ = make_owner(provider)
    queue = AccessibilityAnnouncementQueue(owner, pending_limit=1)
    first = queue.publish(NODE, locale="en")
    provider.name = "Second"
    provider.revision = 2
    owner.refresh()
    second = queue.publish(NODE, locale="en")
    assert first.status is AnnouncementStatus.ACCEPTED
    assert second.status is AnnouncementStatus.BACKPRESSURE
    assert [item.text for item in queue.read_batch()] == ["First"]


def test_read_batch_is_bounded_and_acknowledgement_is_exact():
    owner, _ = make_owner()
    queue = AccessibilityAnnouncementQueue(owner)
    accepted = queue.publish(NODE, locale="en")
    assert len(queue.read_batch(limit=1)) == 1
    assert queue.acknowledge("unknown-event").status is AnnouncementStatus.STALE
    ack = queue.acknowledge(accepted.intent.event_id)
    assert ack.status is AnnouncementStatus.ACKNOWLEDGED
    assert queue.acknowledge(accepted.intent.event_id).status is AnnouncementStatus.DUPLICATE
    assert queue.read_batch() == ()


def test_receipt_capacity_backpressures_ack_without_losing_pending_intent():
    provider = Provider(name="Critical one", live=SemanticLivePolicy.ACTION_REQUIRED)
    owner, _ = make_owner(provider)
    queue = AccessibilityAnnouncementQueue(owner, receipt_limit=1)
    first = queue.publish(NODE, locale="en")
    assert queue.acknowledge(first.intent.event_id).status is AnnouncementStatus.ACKNOWLEDGED
    provider.name = "Critical two"
    provider.revision = 2
    owner.refresh()
    second = queue.publish(NODE, locale="en")
    assert second.status is AnnouncementStatus.ACCEPTED
    assert queue.acknowledge(second.intent.event_id).status is AnnouncementStatus.BACKPRESSURE
    assert queue.read_batch() == (second.intent,)


def test_locale_and_name_limits_fail_closed():
    owner, _ = make_owner()
    queue = AccessibilityAnnouncementQueue(owner)
    assert queue.publish(NODE, locale="").status is AnnouncementStatus.REJECTED
    provider = Provider(name="x" * 257)
    owner, _ = make_owner(provider, expect_available=False)
    assert owner.snapshot() is None


def test_exact_replay_after_ack_is_still_duplicate_not_republished():
    owner, _ = make_owner()
    queue = AccessibilityAnnouncementQueue(owner)
    accepted = queue.publish(NODE, locale="en")
    assert queue.acknowledge(accepted.intent.event_id).status is AnnouncementStatus.ACKNOWLEDGED
    replay = queue.publish(NODE, locale="en")
    assert replay.status is AnnouncementStatus.DUPLICATE
    assert queue.read_batch() == ()


def test_polite_status_coalesces_only_same_exact_node_and_newer_revision():
    provider = Provider(name="Connected", live=SemanticLivePolicy.POLITE_STATUS)
    owner, _ = make_owner(provider)
    queue = AccessibilityAnnouncementQueue(owner)
    first = queue.publish(NODE, locale="en")
    provider.name = "Connection restored"
    provider.revision = 2
    owner.refresh()
    second = queue.publish(NODE, locale="en")
    assert first.status is AnnouncementStatus.ACCEPTED
    assert second.status is AnnouncementStatus.ACCEPTED
    assert [item.text for item in queue.read_batch()] == ["Connection restored"]


def test_progress_coalescing_is_scoped_to_exact_node_identity():
    source = SemanticSourceRef("public-source", "multi-status", 1, 1, "fragment")
    first_ref = SemanticNodeRef("public-source", "status-a", 1)
    second_ref = SemanticNodeRef("public-source", "status-b", 1)
    first = SemanticNodeSnapshot(
        first_ref, SemanticRole.STATUS, "Task A", source,
        SemanticDisclosureKind.STATIC_PUBLIC, live_policy=SemanticLivePolicy.PROGRESS,
    )
    second = SemanticNodeSnapshot(
        second_ref, SemanticRole.STATUS, "Task B", source,
        SemanticDisclosureKind.STATIC_PUBLIC, live_policy=SemanticLivePolicy.PROGRESS,
    )

    class MultiProvider:
        def read_semantic_fragment(self):
            return SemanticSourceFragment(source, (first_ref, second_ref), (first, second))

    registry = SemanticSourceRegistry((
        SemanticSourceBinding("public-source", 1, MultiProvider(), allow_static_public=True),
    ))
    owner = SemanticTreeOwner(TREE, registry)
    assert owner.refresh().snapshot is not None
    queue = AccessibilityAnnouncementQueue(owner)
    assert queue.publish(first_ref, locale="en").status is AnnouncementStatus.ACCEPTED
    assert queue.publish(second_ref, locale="en").status is AnnouncementStatus.ACCEPTED
    assert [item.text for item in queue.read_batch()] == ["Task A", "Task B"]


def test_os_critical_intents_are_not_coalesced():
    provider = Provider(name="Recovery needed", live=SemanticLivePolicy.OS_CRITICAL,
                        owner="os-shell", trusted_os=True)
    owner, _ = make_owner(provider)
    node_ref = SemanticNodeRef("os-shell", "status-node", 1)
    queue = AccessibilityAnnouncementQueue(owner)
    first = queue.publish(node_ref, locale="en")
    provider.name = "Recovery still needed"
    provider.revision = 2
    owner.refresh()
    second = queue.publish(node_ref, locale="en")
    assert first.status is AnnouncementStatus.ACCEPTED
    assert second.status is AnnouncementStatus.ACCEPTED
    assert [item.text for item in queue.read_batch()] == ["Recovery needed", "Recovery still needed"]


def test_stale_node_ref_is_not_rebound_after_tree_snapshot_replacement():
    provider = Provider()
    owner, _ = make_owner(provider)
    queue = AccessibilityAnnouncementQueue(owner)
    provider.node_id = "replacement-node"
    provider.revision = 2
    owner.refresh()
    assert queue.publish(NODE, locale="en").status is AnnouncementStatus.STALE


def test_read_batch_limit_has_a_hard_bound():
    from runtime.accessibility_announcements import AnnouncementError
    owner, _ = make_owner()
    queue = AccessibilityAnnouncementQueue(owner)
    try:
        queue.read_batch(limit=65)
    except AnnouncementError:
        pass
    else:
        raise AssertionError("read batch above hard maximum must fail")


def test_read_batch_retires_stale_text_after_current_node_changes():
    provider = Provider(name="Account status", live=SemanticLivePolicy.POLITE_STATUS)
    owner, _ = make_owner(provider)
    queue = AccessibilityAnnouncementQueue(owner)
    accepted = queue.publish(NODE, locale="en")
    assert queue.is_current(accepted.intent)
    provider.name = "Private item"
    provider.disclosure = SemanticDisclosureKind.REDACTED
    provider.live = SemanticLivePolicy.NONE
    provider.revision = 2
    owner.refresh()
    assert not queue.is_current(accepted.intent)
    assert queue.read_batch() == ()
    assert queue.acknowledge(accepted.intent.event_id).status is AnnouncementStatus.DUPLICATE
