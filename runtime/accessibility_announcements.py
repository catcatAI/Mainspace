"""Bounded in-process AnnouncementIntent publication; no audio output authority."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import json
import re
from threading import RLock

from runtime.accessibility_semantic_tree import (
    SemanticDisclosureKind, SemanticLivePolicy, SemanticNodeRef,
    SemanticNodeSnapshot, SemanticTreeRef, SemanticTreeSnapshot,
)
from runtime.accessibility_tree_owner import SemanticTreeOwner


ANNOUNCEMENT_CONTRACT_VERSION = "announcement-intent/1"
MAX_TEXT_CHARS = 256
MAX_LOCALE_CHARS = 35
MAX_PENDING = 256
MAX_RECEIPTS = 512
MAX_TRACKED_KEYS = 8192
_LOCALE_RE = re.compile(r"^[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*$")


class AnnouncementError(ValueError):
    pass


class AnnouncementSeverity(str, Enum):
    INFO = "info"
    PROGRESS = "progress"
    ACTION_REQUIRED = "action_required"
    CRITICAL = "critical"


class AnnouncementStatus(str, Enum):
    ACCEPTED = "accepted"
    DUPLICATE = "duplicate"
    REJECTED = "rejected"
    STALE = "stale"
    UNAVAILABLE = "unavailable"
    BACKPRESSURE = "backpressure"
    ACKNOWLEDGED = "acknowledged"
    COALESCED = "coalesced"


@dataclass(frozen=True, slots=True)
class AnnouncementIntent:
    contract_version: str
    event_id: str
    deduplication_key: str
    tree: SemanticTreeRef
    tree_revision: int
    node: SemanticNodeRef
    source_owner: str
    source_generation: int
    source_revision: int
    disclosure_kind: SemanticDisclosureKind
    live_policy: SemanticLivePolicy
    severity: AnnouncementSeverity
    text: str
    locale: str
    text_source: str
    sequence: int

    def __post_init__(self) -> None:
        for name, value in (
            ("contract_version", self.contract_version), ("event_id", self.event_id),
            ("deduplication_key", self.deduplication_key), ("source_owner", self.source_owner),
            ("text", self.text), ("locale", self.locale), ("text_source", self.text_source),
        ):
            _bounded(name, value, 128 if name != "text" else MAX_TEXT_CHARS)
        if self.contract_version != ANNOUNCEMENT_CONTRACT_VERSION:
            raise AnnouncementError("unsupported announcement contract")
        if not isinstance(self.tree, SemanticTreeRef) or not isinstance(self.node, SemanticNodeRef):
            raise AnnouncementError("exact semantic tree and node refs are required")
        if isinstance(self.tree_revision, bool) or not isinstance(self.tree_revision, int) or self.tree_revision < 0:
            raise AnnouncementError("tree revision must be non-negative")
        if isinstance(self.source_generation, bool) or not isinstance(self.source_generation, int) or self.source_generation < 1:
            raise AnnouncementError("source generation must be positive")
        if self.node.source_owner != self.source_owner or self.node.generation != self.source_generation:
            raise AnnouncementError("announcement source identity differs from exact node identity")
        if isinstance(self.source_revision, bool) or not isinstance(self.source_revision, int) or self.source_revision < 0:
            raise AnnouncementError("source revision must be non-negative")
        if self.disclosure_kind is not SemanticDisclosureKind.STATIC_PUBLIC:
            raise AnnouncementError("AnnouncementIntent provenance must be STATIC_PUBLIC")
        if not isinstance(self.live_policy, SemanticLivePolicy) or self.live_policy is SemanticLivePolicy.NONE:
            raise AnnouncementError("announcement requires an active SemanticLivePolicy")
        if not isinstance(self.severity, AnnouncementSeverity):
            raise AnnouncementError("typed announcement severity is required")
        if self.severity is not _severity_for(self.live_policy):
            raise AnnouncementError("severity must be derived from SemanticLivePolicy")
        if self.text_source != "semantic-node-name":
            raise AnnouncementError("announcement text must originate from the exact semantic node name")
        if not _LOCALE_RE.fullmatch(self.locale) or len(self.locale) > MAX_LOCALE_CHARS:
            raise AnnouncementError("locale is not a bounded BCP-47-like tag")
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int) or self.sequence < 1:
            raise AnnouncementError("announcement sequence must be positive")
        if self.live_policy is SemanticLivePolicy.OS_CRITICAL and self.source_owner not in {"os-shell", "accessibility-os"}:
            raise AnnouncementError("OS_CRITICAL announcement requires a trusted OS semantic source")


@dataclass(frozen=True, slots=True)
class AnnouncementResult:
    status: AnnouncementStatus
    intent: AnnouncementIntent | None
    reason: str


@dataclass(frozen=True, slots=True)
class AnnouncementQueueSnapshot:
    pending: tuple[AnnouncementIntent, ...]
    pending_limit: int
    receipt_count: int
    receipt_limit: int
    tracked_key_count: int


@dataclass(frozen=True, slots=True)
class _Receipt:
    fingerprint: str
    intent: AnnouncementIntent
    status: AnnouncementStatus


class AccessibilityAnnouncementQueue:
    """One trusted semantic-tree consumer with bounded pending and replay state."""

    def __init__(self, tree_owner: SemanticTreeOwner, *, pending_limit: int = 128,
                 receipt_limit: int = 256, tracked_key_limit: int = 4096) -> None:
        if not isinstance(tree_owner, SemanticTreeOwner):
            raise AnnouncementError("canonical SemanticTreeOwner is required")
        if isinstance(pending_limit, bool) or not isinstance(pending_limit, int) or not 1 <= pending_limit <= MAX_PENDING:
            raise AnnouncementError("pending_limit must be in 1..256")
        if isinstance(receipt_limit, bool) or not isinstance(receipt_limit, int) or not 1 <= receipt_limit <= MAX_RECEIPTS:
            raise AnnouncementError("receipt_limit must be in 1..512")
        if isinstance(tracked_key_limit, bool) or not isinstance(tracked_key_limit, int) or not 1 <= tracked_key_limit <= MAX_TRACKED_KEYS:
            raise AnnouncementError("tracked_key_limit must be in 1..8192")
        self._tree_owner = tree_owner
        self._pending_limit = pending_limit
        self._receipt_limit = receipt_limit
        self._tracked_key_limit = tracked_key_limit
        self._pending: dict[str, AnnouncementIntent] = {}
        self._order: list[str] = []
        self._receipts: dict[str, _Receipt] = {}
        self._highwater: dict[str, int] = {}
        self._latest_content: dict[str, tuple[str, AnnouncementIntent]] = {}
        self._coalescing: dict[str, str] = {}
        self._sequence = 0
        self._lock = RLock()

    def publish(self, node_ref: SemanticNodeRef, *, locale: str) -> AnnouncementResult:
        if not isinstance(node_ref, SemanticNodeRef):
            return _result(AnnouncementStatus.REJECTED, None, "typed SemanticNodeRef required")
        try:
            _bounded("locale", locale, MAX_LOCALE_CHARS)
            if not _LOCALE_RE.fullmatch(locale):
                raise AnnouncementError("locale is not a bounded BCP-47-like tag")
        except AnnouncementError as exc:
            return _result(AnnouncementStatus.REJECTED, None, str(exc))

        snapshot = self._tree_owner.snapshot()
        if not isinstance(snapshot, SemanticTreeSnapshot):
            return _result(AnnouncementStatus.UNAVAILABLE, None, "canonical semantic tree snapshot unavailable")
        node = next((item for item in snapshot.nodes if item.ref == node_ref), None)
        if node is None:
            return _result(AnnouncementStatus.STALE, None, "node is absent from current semantic tree")
        try:
            self._validate_node(node)
        except AnnouncementError as exc:
            return _result(AnnouncementStatus.REJECTED, None, str(exc))

        # Name-only publication: no value, description or caller text is read.
        text = node.name
        if len(text) > MAX_TEXT_CHARS:
            return _result(AnnouncementStatus.REJECTED, None, "semantic node name exceeds announcement text limit")
        severity = _severity_for(node.live_policy)
        key = _deduplication_key(snapshot.tree, node.ref, node.live_policy, locale)
        content_fingerprint = _content_fingerprint(
            snapshot.tree, node.ref, node.source.revision, node.live_policy, text, locale,
        )
        event_fingerprint = _event_fingerprint(snapshot.tree, snapshot.revision, node, severity, text, locale)
        event_id = "announcement:" + event_fingerprint[:32]

        latest = self._tree_owner.snapshot()
        latest_node = (next((item for item in latest.nodes if item.ref == node_ref), None)
                       if isinstance(latest, SemanticTreeSnapshot)
                       and latest.tree == snapshot.tree and latest.revision == snapshot.revision else None)
        if latest_node != node:
            return _result(AnnouncementStatus.STALE, None, "tree/node changed before announcement admission")

        with self._lock:
            receipt = self._receipts.get(event_id)
            if receipt is not None:
                if receipt.fingerprint == event_fingerprint:
                    return _result(AnnouncementStatus.DUPLICATE, receipt.intent, "exact announcement replay")
                return _result(AnnouncementStatus.REJECTED, None, "announcement event identity conflict")
            pending = self._pending.get(event_id)
            if pending is not None:
                return _result(AnnouncementStatus.DUPLICATE, pending, "announcement is already pending")

            previous_content = self._latest_content.get(key)
            if previous_content is not None and previous_content[0] == content_fingerprint:
                return _result(AnnouncementStatus.DUPLICATE, previous_content[1],
                               "same node announcement content already published")
            highwater = self._highwater.get(key)
            if highwater is not None and snapshot.revision <= highwater:
                return _result(AnnouncementStatus.STALE, None, "announcement tree revision is not above node high-water")
            if key not in self._highwater and len(self._highwater) >= self._tracked_key_limit:
                return _result(AnnouncementStatus.BACKPRESSURE, None, "tracked announcement identity capacity reached")

            coalesce = node.live_policy in {SemanticLivePolicy.POLITE_STATUS, SemanticLivePolicy.PROGRESS}
            previous_event_id = self._coalescing.get(key) if coalesce else None
            previous_intent = self._pending.get(previous_event_id) if previous_event_id else None
            if previous_intent is not None and len(self._receipts) >= self._receipt_limit:
                return _result(AnnouncementStatus.BACKPRESSURE, None, "receipt capacity prevents safe coalescing")
            if previous_intent is None and len(self._pending) >= self._pending_limit:
                return _result(AnnouncementStatus.BACKPRESSURE, None, "pending announcement capacity reached")

            if previous_intent is not None and previous_event_id is not None:
                self._pending.pop(previous_event_id, None)
                self._order.remove(previous_event_id)
                old_fingerprint = _event_fingerprint_from_intent(previous_intent)
                self._receipts[previous_event_id] = _Receipt(
                    old_fingerprint, previous_intent, AnnouncementStatus.COALESCED,
                )

            self._sequence += 1
            intent = AnnouncementIntent(
                ANNOUNCEMENT_CONTRACT_VERSION, event_id, key, snapshot.tree,
                snapshot.revision, node.ref, node.source.owner_id, node.source.generation,
                node.source.revision, node.disclosure_kind, node.live_policy, severity,
                text, locale.lower(), "semantic-node-name",
                self._sequence,
            )
            self._pending[event_id] = intent
            self._order.append(event_id)
            if coalesce:
                self._coalescing[key] = event_id
            self._highwater[key] = snapshot.revision
            self._latest_content[key] = (content_fingerprint, intent)
            return _result(AnnouncementStatus.ACCEPTED, intent, "bounded announcement intent accepted")

    def read_batch(self, *, limit: int = 16) -> tuple[AnnouncementIntent, ...]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 64:
            raise AnnouncementError("read batch limit must be in 1..64")
        snapshot = self._tree_owner.snapshot()
        if not isinstance(snapshot, SemanticTreeSnapshot):
            return ()
        with self._lock:
            result: list[AnnouncementIntent] = []
            for event_id in tuple(self._order):
                intent = self._pending.get(event_id)
                if intent is None:
                    continue
                if not _intent_matches_snapshot(intent, snapshot, self._tree_owner):
                    # Retire stale text when possible; if receipt capacity is full,
                    # keep it pending but never return it to a consumer.
                    if len(self._receipts) < self._receipt_limit:
                        self._pending.pop(event_id, None)
                        self._order.remove(event_id)
                        if self._coalescing.get(intent.deduplication_key) == event_id:
                            self._coalescing.pop(intent.deduplication_key, None)
                        self._receipts[event_id] = _Receipt(
                            _event_fingerprint_from_intent(intent), intent, AnnouncementStatus.STALE,
                        )
                    continue
                result.append(intent)
                if len(result) >= limit:
                    break
            return tuple(result)

    def is_current(self, intent: AnnouncementIntent) -> bool:
        """Revalidate source eligibility before any downstream fan-out.

        POLITE_STATUS/PROGRESS require the exact current text/revision. ACTION_REQUIRED
        and OS_CRITICAL retain historical event text while the exact source remains
        current, public and under the same live policy.
        """
        if not isinstance(intent, AnnouncementIntent):
            return False
        snapshot = self._tree_owner.snapshot()
        return (isinstance(snapshot, SemanticTreeSnapshot)
                and _intent_matches_snapshot(intent, snapshot, self._tree_owner))

    def acknowledge(self, event_id: str) -> AnnouncementResult:
        try:
            _bounded("event_id", event_id, 128)
        except AnnouncementError as exc:
            return _result(AnnouncementStatus.REJECTED, None, str(exc))
        with self._lock:
            receipt = self._receipts.get(event_id)
            if receipt is not None:
                return _result(AnnouncementStatus.DUPLICATE, receipt.intent, "announcement already retired")
            intent = self._pending.get(event_id)
            if intent is None:
                return _result(AnnouncementStatus.STALE, None, "unknown or stale announcement event")
            if len(self._receipts) >= self._receipt_limit:
                return _result(AnnouncementStatus.BACKPRESSURE, intent, "announcement receipt capacity reached")
            self._pending.pop(event_id, None)
            self._order.remove(event_id)
            if self._coalescing.get(intent.deduplication_key) == event_id:
                self._coalescing.pop(intent.deduplication_key, None)
            fingerprint = _event_fingerprint_from_intent(intent)
            self._receipts[event_id] = _Receipt(fingerprint, intent, AnnouncementStatus.ACKNOWLEDGED)
            return _result(AnnouncementStatus.ACKNOWLEDGED, intent, "announcement intent acknowledged")

    def snapshot(self) -> AnnouncementQueueSnapshot:
        with self._lock:
            pending = tuple(self._pending[event_id] for event_id in self._order
                            if event_id in self._pending)
            return AnnouncementQueueSnapshot(
                pending, self._pending_limit, len(self._receipts),
                self._receipt_limit, len(self._highwater),
            )

    def _validate_node(self, node: SemanticNodeSnapshot) -> None:
        if node.disclosure_kind is not SemanticDisclosureKind.STATIC_PUBLIC:
            raise AnnouncementError("only STATIC_PUBLIC semantic nodes may be announced")
        if node.live_policy is SemanticLivePolicy.NONE:
            raise AnnouncementError("semantic node has no live announcement policy")
        if node.live_policy is SemanticLivePolicy.OS_CRITICAL:
            binding = next((item for item in self._tree_owner.registry.bindings
                            if item.source_owner == node.source.owner_id
                            and item.source_generation == node.source.generation), None)
            if binding is None or not binding.trusted_os_source:
                raise AnnouncementError("OS_CRITICAL requires exact trusted OS source registration")


def _intent_matches_snapshot(intent: AnnouncementIntent, snapshot: SemanticTreeSnapshot,
                             owner: SemanticTreeOwner) -> bool:
    if snapshot.tree != intent.tree:
        return False
    node = next((item for item in snapshot.nodes if item.ref == intent.node), None)
    if node is None:
        return False
    if (node.disclosure_kind is not SemanticDisclosureKind.STATIC_PUBLIC
            or node.live_policy is not intent.live_policy
            or node.source.owner_id != intent.source_owner
            or node.source.generation != intent.source_generation):
        return False
    if intent.live_policy in {SemanticLivePolicy.POLITE_STATUS, SemanticLivePolicy.PROGRESS}:
        if node.name != intent.text or node.source.revision != intent.source_revision:
            return False
    if node.live_policy is SemanticLivePolicy.OS_CRITICAL:
        binding = next((item for item in owner.registry.bindings
                        if item.source_owner == node.source.owner_id
                        and item.source_generation == node.source.generation), None)
        if binding is None or not binding.trusted_os_source:
            return False
    return True


def _severity_for(policy: SemanticLivePolicy) -> AnnouncementSeverity:
    mapping = {
        SemanticLivePolicy.POLITE_STATUS: AnnouncementSeverity.INFO,
        SemanticLivePolicy.PROGRESS: AnnouncementSeverity.PROGRESS,
        SemanticLivePolicy.ACTION_REQUIRED: AnnouncementSeverity.ACTION_REQUIRED,
        SemanticLivePolicy.OS_CRITICAL: AnnouncementSeverity.CRITICAL,
    }
    try:
        return mapping[policy]
    except KeyError as exc:
        raise AnnouncementError("SemanticLivePolicy.NONE cannot produce an announcement") from exc


def _deduplication_key(tree: SemanticTreeRef, node: SemanticNodeRef,
                       policy: SemanticLivePolicy, locale: str) -> str:
    payload = [tree.owner_id, tree.tree_id, tree.generation,
               node.source_owner, node.node_id, node.generation, policy.value, locale.lower()]
    return "announce-key:" + sha256(_json(payload)).hexdigest()[:32]


def _content_fingerprint(tree: SemanticTreeRef, node: SemanticNodeRef,
                          source_revision: int, policy: SemanticLivePolicy,
                          text: str, locale: str) -> str:
    payload = [tree.owner_id, tree.tree_id, tree.generation,
               node.source_owner, node.node_id, node.generation, source_revision,
               policy.value, text, locale.lower()]
    return sha256(_json(payload)).hexdigest()


def _event_fingerprint(tree: SemanticTreeRef, revision: int, node: SemanticNodeSnapshot,
                       severity: AnnouncementSeverity, text: str, locale: str) -> str:
    payload = [tree.owner_id, tree.tree_id, tree.generation, revision,
               node.ref.source_owner, node.ref.node_id, node.ref.generation,
               node.source.revision, node.live_policy.value, severity.value, text, locale.lower()]
    return sha256(_json(payload)).hexdigest()


def _event_fingerprint_from_intent(intent: AnnouncementIntent) -> str:
    payload = [intent.tree.owner_id, intent.tree.tree_id, intent.tree.generation,
               intent.tree_revision, intent.node.source_owner, intent.node.node_id,
               intent.node.generation, intent.source_revision, intent.live_policy.value, intent.severity.value,
               intent.text, intent.locale]
    return sha256(_json(payload)).hexdigest()


def _json(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _bounded(name: str, value: str, maximum: int) -> None:
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise AnnouncementError(f"{name} must be a non-empty string of at most {maximum} characters")


def _result(status: AnnouncementStatus, intent: AnnouncementIntent | None,
            reason: str) -> AnnouncementResult:
    return AnnouncementResult(status, intent, reason)


__all__ = [
    "ANNOUNCEMENT_CONTRACT_VERSION", "AnnouncementError", "AnnouncementIntent",
    "AnnouncementQueueSnapshot", "AnnouncementResult", "AnnouncementSeverity",
    "AnnouncementStatus", "AccessibilityAnnouncementQueue",
]
