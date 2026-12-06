"""Bounded in-process semantic tree owner over trusted typed source providers."""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from threading import Lock, RLock
from typing import Protocol, runtime_checkable

from runtime.accessibility_semantic_tree import (
    DEFAULT_LIMITS,
    PrivacyDecisionRef,
    SemanticApplyStatus,
    SemanticDisclosureKind,
    SemanticLivePolicy,
    SemanticNodeRef,
    SemanticNodeSnapshot,
    SemanticSourceRef,
    SemanticTreeApplyResult,
    SemanticTreeError,
    SemanticTreeEvent,
    SemanticTreeLimits,
    SemanticTreeModelState,
    SemanticTreeRef,
    SemanticTreeSnapshot,
    apply_event,
    apply_snapshot,
    validate_snapshot,
)


class SemanticTreeOwnerError(ValueError):
    pass


class SemanticSourceStaleError(SemanticTreeOwnerError):
    pass


class SemanticTreeOwnerStatus(str, Enum):
    COMMITTED = "committed"
    DUPLICATE = "duplicate"
    REJECTED = "rejected"
    STALE = "stale"
    UNAVAILABLE = "unavailable"
    BACKPRESSURE = "backpressure"


@dataclass(frozen=True, slots=True)
class SemanticSourceFragment:
    source: SemanticSourceRef
    roots: tuple[SemanticNodeRef, ...]
    nodes: tuple[SemanticNodeSnapshot, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.source, SemanticSourceRef):
            raise SemanticTreeOwnerError("fragment requires a typed SemanticSourceRef")
        if not isinstance(self.roots, tuple) or not isinstance(self.nodes, tuple):
            raise SemanticTreeOwnerError("fragment roots/nodes must be immutable tuples")
        if any(not isinstance(x, SemanticNodeRef) for x in self.roots):
            raise SemanticTreeOwnerError("fragment contains an invalid root ref")
        if any(not isinstance(x, SemanticNodeSnapshot) for x in self.nodes):
            raise SemanticTreeOwnerError("fragment contains an invalid node snapshot")
        if len(self.nodes) > 8192 or len(self.roots) > 8192:
            raise SemanticTreeOwnerError("fragment exceeds semantic node/root hard maximum")
        node_refs = {node.ref for node in self.nodes}
        if len(node_refs) != len(self.nodes):
            raise SemanticTreeOwnerError("fragment contains duplicate node identities")
        if len(set(self.roots)) != len(self.roots) or any(x not in node_refs for x in self.roots):
            raise SemanticTreeOwnerError("fragment roots must resolve within the same fragment")
        if any(node.source != self.source for node in self.nodes):
            raise SemanticTreeOwnerError("every fragment node must bind its exact source ref")


@runtime_checkable
class SemanticSourceProvider(Protocol):
    def read_semantic_fragment(self) -> SemanticSourceFragment:
        """Return one immutable, bounded semantic fragment for this source."""


@dataclass(frozen=True, slots=True)
class SemanticSourceBinding:
    source_owner: str
    source_generation: int
    provider: SemanticSourceProvider
    allow_static_public: bool = False
    trusted_os_source: bool = False
    redacted_labels: tuple[str, ...] = ("Private item", "Unavailable item")

    def __post_init__(self) -> None:
        if not isinstance(self.source_owner, str) or not self.source_owner.strip():
            raise SemanticTreeOwnerError("source_owner is required")
        if isinstance(self.source_generation, bool) or not isinstance(self.source_generation, int) or self.source_generation < 1:
            raise SemanticTreeOwnerError("source_generation must be positive")
        if not isinstance(self.provider, SemanticSourceProvider):
            raise SemanticTreeOwnerError("provider must implement read_semantic_fragment")
        if not isinstance(self.allow_static_public, bool) or not isinstance(self.trusted_os_source, bool):
            raise SemanticTreeOwnerError("source trust flags must be explicit booleans")
        if not isinstance(self.redacted_labels, tuple) or not self.redacted_labels:
            raise SemanticTreeOwnerError("redacted_labels must be a non-empty immutable tuple")
        if any(not isinstance(x, str) or not x.strip() or len(x) > 128 for x in self.redacted_labels):
            raise SemanticTreeOwnerError("redacted labels must be non-empty bounded strings")
        if len(self.redacted_labels) > 32:
            raise SemanticTreeOwnerError("redacted label set exceeds hard maximum")
        if len(set(self.redacted_labels)) != len(self.redacted_labels):
            raise SemanticTreeOwnerError("duplicate redacted label")


@dataclass(frozen=True, slots=True)
class SemanticSourceRegistry:
    bindings: tuple[SemanticSourceBinding, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.bindings, tuple):
            raise SemanticTreeOwnerError("source registry bindings must be an immutable tuple")
        if not self.bindings or len(self.bindings) > 128:
            raise SemanticTreeOwnerError("source registry requires 1..128 bindings")
        if any(not isinstance(x, SemanticSourceBinding) for x in self.bindings):
            raise SemanticTreeOwnerError("source registry contains an invalid binding")
        owners = tuple(x.source_owner for x in self.bindings)
        if len(set(owners)) != len(owners):
            raise SemanticTreeOwnerError("duplicate source owner registration")
        if tuple(sorted(self.bindings, key=lambda x: x.source_owner)) != self.bindings:
            raise SemanticTreeOwnerError("source registry must be sorted by owner identity")


@dataclass(frozen=True, slots=True)
class SemanticTreeOwnerResult:
    status: SemanticTreeOwnerStatus
    snapshot: SemanticTreeSnapshot | None
    source_refs: tuple[SemanticSourceRef, ...]
    reason: str


class SemanticProjectionAdapter:
    """Reads only explicitly registered typed providers; never scrapes owner objects."""

    def __init__(self, registry: SemanticSourceRegistry) -> None:
        if not isinstance(registry, SemanticSourceRegistry):
            raise SemanticTreeOwnerError("typed SemanticSourceRegistry is required")
        self.registry = registry

    def collect_fragments(self) -> tuple[SemanticSourceFragment, ...]:
        fragments: list[SemanticSourceFragment] = []
        for binding in self.registry.bindings:
            fragment = binding.provider.read_semantic_fragment()
            if not isinstance(fragment, SemanticSourceFragment):
                raise SemanticTreeOwnerError("provider returned a non-semantic fragment")
            if (fragment.source.owner_id != binding.source_owner
                    or fragment.source.generation != binding.source_generation):
                if fragment.source.owner_id != binding.source_owner:
                    raise SemanticTreeOwnerError("provider fragment owner differs from trusted registration")
                raise SemanticSourceStaleError("provider fragment generation differs from trusted registration")
            for node in fragment.nodes:
                if node.disclosure_kind is SemanticDisclosureKind.PRIVACY_FILTERED:
                    raise SemanticTreeOwnerError(
                        "dynamic/privacy-filtered publication is blocked until a canonical Privacy owner exists"
                    )
                if node.disclosure_kind is SemanticDisclosureKind.STATIC_PUBLIC and not binding.allow_static_public:
                    raise SemanticTreeOwnerError("source registration does not allow static-public publication")
                if node.disclosure_kind is SemanticDisclosureKind.REDACTED and node.name not in binding.redacted_labels:
                    raise SemanticTreeOwnerError("redacted node name is not an approved safe generic label")
                if node.live_policy is SemanticLivePolicy.OS_CRITICAL and not binding.trusted_os_source:
                    raise SemanticTreeOwnerError("source registration is not trusted for OS-critical announcements")
            fragments.append(fragment)
        return tuple(fragments)


class SemanticTreeOwner:
    """One synchronous in-process owner; provider reads occur outside its state lock."""

    def __init__(self, tree: SemanticTreeRef, registry: SemanticSourceRegistry,
                 limits: SemanticTreeLimits = DEFAULT_LIMITS) -> None:
        if not isinstance(tree, SemanticTreeRef):
            raise SemanticTreeOwnerError("SemanticTreeRef is required")
        if not isinstance(registry, SemanticSourceRegistry):
            raise SemanticTreeOwnerError("SemanticSourceRegistry is required")
        if not isinstance(limits, SemanticTreeLimits):
            raise SemanticTreeOwnerError("SemanticTreeLimits is required")
        self.tree = tree
        self.registry = registry
        self.limits = limits
        self.projection = SemanticProjectionAdapter(registry)
        self._state: SemanticTreeModelState | None = None
        self._state_lock = RLock()
        self._refresh_lock = Lock()

    def snapshot(self) -> SemanticTreeSnapshot | None:
        with self._state_lock:
            return None if self._state is None else self._state.snapshot

    def model_state(self) -> SemanticTreeModelState | None:
        with self._state_lock:
            return self._state

    def refresh(self) -> SemanticTreeOwnerResult:
        with self._refresh_lock:
            with self._state_lock:
                previous = self._state
            try:
                fragments = self.projection.collect_fragments()
            except SemanticSourceStaleError as exc:
                return self._result(SemanticTreeOwnerStatus.STALE, previous, str(exc))
            except SemanticTreeOwnerError as exc:
                return self._result(SemanticTreeOwnerStatus.REJECTED, previous, str(exc))
            except Exception as exc:
                return self._result(SemanticTreeOwnerStatus.UNAVAILABLE, previous,
                                    f"source provider unavailable: {type(exc).__name__}: {exc}")
            freshness = self._validate_source_progress(previous, fragments)
            if freshness is not None:
                status, reason = freshness
                return self._result(status, previous, reason)
            source_refs = tuple(sorted((x.source for x in fragments), key=_source_sort_key))
            nodes = tuple(sorted((node for fragment in fragments for node in fragment.nodes),
                                 key=_node_sort_key))
            node_map = {node.ref: node for node in nodes}
            roots = tuple(sorted((root for fragment in fragments for root in fragment.roots),
                                 key=lambda ref: _node_sort_key(node_map[ref])))
            revision = 0 if previous is None else previous.snapshot.revision + 1
            try:
                candidate = SemanticTreeSnapshot(
                    "semantic-tree/1", self.tree, revision, source_refs, roots, nodes,
                    self.tree.owner_id,
                )
                validate_snapshot(candidate, self.limits)
            except (SemanticTreeError, KeyError) as exc:
                status = (SemanticTreeOwnerStatus.BACKPRESSURE
                          if any(token in str(exc).lower() for token in ("quota", "capacity", "exceed", "limit"))
                          else SemanticTreeOwnerStatus.REJECTED)
                return self._result(status, previous, f"candidate validation failed: {exc}")
            if previous is None:
                applied = apply_snapshot(None, candidate, self.limits)
            else:
                same_revision_candidate = replace(candidate, revision=previous.snapshot.revision)
                if same_revision_candidate == previous.snapshot:
                    return self._result(SemanticTreeOwnerStatus.DUPLICATE, previous,
                                        "source fragments are unchanged")
                old_nodes = {x.ref: x for x in previous.snapshot.nodes}
                new_nodes = {x.ref: x for x in candidate.nodes}
                upserts = tuple(x for x in candidate.nodes if old_nodes.get(x.ref) != x)
                removals = tuple(x for x in previous.snapshot.nodes if x.ref not in new_nodes)
                event = SemanticTreeEvent(
                    f"{self.tree.tree_id}:{self.tree.generation}:{revision}", self.tree,
                    previous.snapshot.revision, revision, upserts,
                    tuple(x.ref for x in removals), candidate.roots, candidate.source_refs,
                )
                applied = apply_event(previous, event, self.limits)
            result_status = _map_apply_status(applied.status)
            if result_status is not SemanticTreeOwnerStatus.COMMITTED:
                return self._result(result_status, previous, applied.reason)
            with self._state_lock:
                if self._state is not previous:
                    return self._result(SemanticTreeOwnerStatus.STALE, self._state,
                                        "owner state changed during candidate preparation")
                self._state = applied.state
                committed = self._state
            return self._result(SemanticTreeOwnerStatus.COMMITTED, committed,
                                "complete semantic tree candidate atomically promoted")

    def _validate_source_progress(self, previous: SemanticTreeModelState | None,
                                  fragments: tuple[SemanticSourceFragment, ...]):
        if previous is None:
            return None
        old_snapshot = previous.snapshot
        old_by_key = {_source_key(x): x for x in old_snapshot.source_refs}
        old_nodes_by_source: dict[SemanticSourceRef, tuple[SemanticNodeSnapshot, ...]] = {}
        for source in old_snapshot.source_refs:
            old_nodes_by_source[source] = tuple(x for x in old_snapshot.nodes if x.source == source)
        old_roots_by_source: dict[SemanticSourceRef, tuple[SemanticNodeRef, ...]] = {}
        for source in old_snapshot.source_refs:
            old_roots_by_source[source] = tuple(x for x in old_snapshot.roots
                                                if next(n for n in old_snapshot.nodes if n.ref == x).source == source)
        for fragment in fragments:
            old = old_by_key.get(_source_key(fragment.source))
            if old is None:
                continue
            if fragment.source.generation < old.generation:
                return SemanticTreeOwnerStatus.STALE, "source owner generation regressed"
            if fragment.source.generation == old.generation:
                if fragment.source.revision < old.revision:
                    return SemanticTreeOwnerStatus.STALE, "source revision regressed"
                if fragment.source.revision == old.revision:
                    old_nodes = old_nodes_by_source[old]
                    old_roots = old_roots_by_source[old]
                    new_nodes = tuple(sorted(fragment.nodes, key=_node_sort_key))
                    new_roots = tuple(sorted(fragment.roots, key=lambda ref: _node_sort_key(
                        next(node for node in fragment.nodes if node.ref == ref))))
                    if new_nodes != old_nodes or new_roots != old_roots:
                        return SemanticTreeOwnerStatus.REJECTED, "source payload changed without source revision advance"
        return None

    @staticmethod
    def _result(status: SemanticTreeOwnerStatus, state: SemanticTreeModelState | None,
                reason: str) -> SemanticTreeOwnerResult:
        snapshot = None if state is None else state.snapshot
        refs = () if snapshot is None else snapshot.source_refs
        return SemanticTreeOwnerResult(status, snapshot, refs, reason)


def _source_key(source: SemanticSourceRef) -> tuple[str, str, str]:
    return source.owner_id, source.object_id, source.fragment_id


def _source_sort_key(source: SemanticSourceRef):
    return source.owner_id, source.object_id, source.generation, source.revision, source.fragment_id


def _node_sort_key(node: SemanticNodeSnapshot):
    return node.order_key, node.ref.source_owner, node.ref.node_id, node.ref.generation


def _map_apply_status(status: SemanticApplyStatus) -> SemanticTreeOwnerStatus:
    return {
        SemanticApplyStatus.APPLIED: SemanticTreeOwnerStatus.COMMITTED,
        SemanticApplyStatus.DUPLICATE: SemanticTreeOwnerStatus.DUPLICATE,
        SemanticApplyStatus.REJECTED: SemanticTreeOwnerStatus.REJECTED,
        SemanticApplyStatus.STALE: SemanticTreeOwnerStatus.STALE,
        SemanticApplyStatus.GAP: SemanticTreeOwnerStatus.STALE,
        SemanticApplyStatus.BACKPRESSURE: SemanticTreeOwnerStatus.BACKPRESSURE,
    }[status]


__all__ = [
    "SemanticProjectionAdapter", "SemanticSourceBinding", "SemanticSourceFragment",
    "SemanticSourceProvider", "SemanticSourceRegistry", "SemanticSourceStaleError", "SemanticTreeOwner",
    "SemanticSourceStaleError", "SemanticTreeOwnerError", "SemanticTreeOwnerResult",
    "SemanticTreeOwnerStatus",
]
