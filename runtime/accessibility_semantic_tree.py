"""Pure immutable semantic-tree schema, validation and bounded event reducer.

No content reads, privacy decisions, UI, input, focus, target actions or output.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from typing import TypeAlias


SEMANTIC_TREE_CONTRACT_VERSION = "semantic-tree/1"


class SemanticTreeError(ValueError):
    pass


class SemanticRole(str, Enum):
    ROOT = "root"
    LANDMARK = "landmark"
    GROUP = "group"
    HEADING = "heading"
    TEXT = "text"
    BUTTON = "button"
    CHECKBOX = "checkbox"
    RADIO = "radio"
    TEXTBOX = "textbox"
    SLIDER = "slider"
    LIST = "list"
    LIST_ITEM = "list_item"
    MENU = "menu"
    MENU_ITEM = "menu_item"
    DIALOG = "dialog"
    STATUS = "status"
    PROGRESS = "progress"
    IMAGE = "image"
    TABLE = "table"
    ROW = "row"
    CELL = "cell"
    SEPARATOR = "separator"
    GENERIC = "generic"


class SemanticNodeState(str, Enum):
    ENABLED = "enabled"
    DISABLED = "disabled"
    SELECTED = "selected"
    EXPANDED = "expanded"
    COLLAPSED = "collapsed"
    CHECKED = "checked"
    UNCHECKED = "unchecked"
    BUSY = "busy"
    INVALID = "invalid"
    REQUIRED = "required"
    READ_ONLY = "read_only"
    CURRENT = "current"
    HIDDEN_FROM_NAVIGATION = "hidden_from_navigation"


class SemanticRelationKind(str, Enum):
    LABELLED_BY = "labelled_by"
    DESCRIBED_BY = "described_by"
    CONTROLS = "controls"
    OWNS = "owns"
    CONTAINS = "contains"
    MEMBER_OF = "member_of"
    FLOW_TO = "flow_to"


class SemanticLivePolicy(str, Enum):
    NONE = "none"
    POLITE_STATUS = "polite_status"
    PROGRESS = "progress"
    ACTION_REQUIRED = "action_required"
    OS_CRITICAL = "os_critical"


class SemanticDisclosureKind(str, Enum):
    STATIC_PUBLIC = "static_public"
    PRIVACY_FILTERED = "privacy_filtered"
    REDACTED = "redacted"


class SemanticActionKind(str, Enum):
    ACTIVATE = "activate"
    SET_VALUE = "set_value"
    EXPAND = "expand"
    COLLAPSE = "collapse"
    SCROLL_FORWARD = "scroll_forward"
    SCROLL_BACKWARD = "scroll_backward"
    DISMISS = "dismiss"


class SemanticApplyStatus(str, Enum):
    APPLIED = "applied"
    DUPLICATE = "duplicate"
    REJECTED = "rejected"
    STALE = "stale"
    GAP = "gap"
    BACKPRESSURE = "backpressure"


@dataclass(frozen=True, slots=True)
class SemanticTreeRef:
    owner_id: str
    tree_id: str
    generation: int

    def __post_init__(self) -> None:
        _nonempty("owner_id", self.owner_id)
        _nonempty("tree_id", self.tree_id)
        _positive("tree generation", self.generation)


@dataclass(frozen=True, slots=True)
class SemanticNodeRef:
    source_owner: str
    node_id: str
    generation: int

    def __post_init__(self) -> None:
        _nonempty("source_owner", self.source_owner)
        _nonempty("node_id", self.node_id)
        _positive("node generation", self.generation)


@dataclass(frozen=True, slots=True)
class SemanticSourceRef:
    owner_id: str
    object_id: str
    generation: int
    revision: int
    fragment_id: str

    def __post_init__(self) -> None:
        _nonempty("source owner", self.owner_id)
        _nonempty("source object", self.object_id)
        _positive("source generation", self.generation)
        _nonnegative("source revision", self.revision)
        _nonempty("fragment_id", self.fragment_id)


@dataclass(frozen=True, slots=True)
class PrivacyDecisionRef:
    owner_id: str
    decision_id: str
    generation: int
    source_revision: int

    def __post_init__(self) -> None:
        _nonempty("privacy owner", self.owner_id)
        _nonempty("privacy decision_id", self.decision_id)
        _positive("privacy generation", self.generation)
        _nonnegative("privacy source revision", self.source_revision)


@dataclass(frozen=True, slots=True)
class SemanticBoundsRef:
    owner_id: str
    bounds_id: str
    generation: int
    mapping_revision: int

    def __post_init__(self) -> None:
        _nonempty("bounds owner", self.owner_id)
        _nonempty("bounds_id", self.bounds_id)
        _positive("bounds generation", self.generation)
        _nonnegative("mapping_revision", self.mapping_revision)


SemanticParameterValue: TypeAlias = str | int | bool


@dataclass(frozen=True, slots=True)
class SemanticActionParameter:
    name: str
    value: SemanticParameterValue

    def __post_init__(self) -> None:
        _nonempty("action parameter name", self.name)
        if not isinstance(self.value, (str, int, bool)):
            raise SemanticTreeError("action parameter value must be a scalar")
        if isinstance(self.value, str) and len(self.value) > 256:
            raise SemanticTreeError("action parameter string exceeds limit")


@dataclass(frozen=True, slots=True)
class SemanticActionRef:
    action_id: str
    target_owner: str
    target_object_id: str
    target_generation: int
    action_kind: SemanticActionKind
    parameters: tuple[SemanticActionParameter, ...] = ()

    def __post_init__(self) -> None:
        _nonempty("action_id", self.action_id)
        _nonempty("action target owner", self.target_owner)
        _nonempty("action target object", self.target_object_id)
        _positive("action target generation", self.target_generation)
        if not isinstance(self.action_kind, SemanticActionKind):
            raise SemanticTreeError("unsupported semantic action kind")
        if not isinstance(self.parameters, tuple) or len(self.parameters) > 16:
            raise SemanticTreeError("action parameters must be a bounded tuple")
        if any(not isinstance(x, SemanticActionParameter) for x in self.parameters):
            raise SemanticTreeError("invalid action parameter")
        if len({x.name for x in self.parameters}) != len(self.parameters):
            raise SemanticTreeError("duplicate action parameter")


@dataclass(frozen=True, slots=True)
class SemanticRelation:
    kind: SemanticRelationKind
    source: SemanticNodeRef
    target: SemanticNodeRef

    def __post_init__(self) -> None:
        if not isinstance(self.kind, SemanticRelationKind):
            raise SemanticTreeError("unsupported semantic relation kind")
        if not isinstance(self.source, SemanticNodeRef) or not isinstance(self.target, SemanticNodeRef):
            raise SemanticTreeError("relation endpoints must be SemanticNodeRef")
        if self.source == self.target:
            raise SemanticTreeError("self relation is not allowed")


@dataclass(frozen=True, slots=True)
class SemanticNodeSnapshot:
    ref: SemanticNodeRef
    role: SemanticRole
    name: str
    source: SemanticSourceRef
    disclosure_kind: SemanticDisclosureKind
    state: tuple[SemanticNodeState, ...] = ()
    order_key: tuple[int, ...] = (0,)
    actions: tuple[SemanticActionRef, ...] = ()
    relations: tuple[SemanticRelation, ...] = ()
    children: tuple[SemanticNodeRef, ...] = ()
    privacy_decision: PrivacyDecisionRef | None = None
    description: str | None = None
    value: str | None = None
    landmark_id: str | None = None
    live_policy: SemanticLivePolicy = SemanticLivePolicy.NONE
    bounds_ref: SemanticBoundsRef | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.ref, SemanticNodeRef) or not isinstance(self.source, SemanticSourceRef):
            raise SemanticTreeError("node requires exact ref and source")
        if self.ref.source_owner != self.source.owner_id or self.ref.generation != self.source.generation:
            raise SemanticTreeError("node identity must match its source owner generation")
        if not isinstance(self.role, SemanticRole):
            raise SemanticTreeError("unsupported semantic role")
        if not isinstance(self.disclosure_kind, SemanticDisclosureKind):
            raise SemanticTreeError("disclosure_kind is required")
        _nonempty("semantic name", self.name)
        _bounded_text("name", self.name, 1, 512)
        if self.description is not None:
            _bounded_text("description", self.description, 0, 2048)
        if self.value is not None:
            _bounded_text("value", self.value, 0, 512)
        if self.landmark_id is not None:
            _bounded_text("landmark_id", self.landmark_id, 1, 128)
        if not isinstance(self.state, tuple) or any(not isinstance(x, SemanticNodeState) for x in self.state):
            raise SemanticTreeError("state must be a tuple of SemanticNodeState")
        if len(set(self.state)) != len(self.state):
            raise SemanticTreeError("duplicate semantic node state")
        _validate_state_pairs(self.state)
        if not isinstance(self.order_key, tuple) or not self.order_key or len(self.order_key) > 16:
            raise SemanticTreeError("order_key must be a non-empty bounded tuple")
        if any(isinstance(x, bool) or not isinstance(x, int) or x < 0 for x in self.order_key):
            raise SemanticTreeError("order_key segments must be non-negative integers")
        for name, values, maximum, expected in (
            ("actions", self.actions, 32, SemanticActionRef),
            ("relations", self.relations, 32, SemanticRelation),
            ("children", self.children, 512, SemanticNodeRef),
        ):
            if not isinstance(values, tuple) or len(values) > maximum:
                raise SemanticTreeError(f"{name} must be a bounded tuple")
            if any(not isinstance(x, expected) for x in values):
                raise SemanticTreeError(f"invalid {name} entry")
            if len(set(values)) != len(values):
                raise SemanticTreeError(f"duplicate {name} entry")
        if not isinstance(self.live_policy, SemanticLivePolicy):
            raise SemanticTreeError("invalid live policy")
        if self.bounds_ref is not None and not isinstance(self.bounds_ref, SemanticBoundsRef):
            raise SemanticTreeError("invalid bounds_ref")
        if self.privacy_decision is not None and not isinstance(self.privacy_decision, PrivacyDecisionRef):
            raise SemanticTreeError("invalid privacy_decision")
        if self.disclosure_kind is SemanticDisclosureKind.PRIVACY_FILTERED:
            if self.privacy_decision is None:
                raise SemanticTreeError("privacy-filtered node requires PrivacyDecisionRef")
        elif self.privacy_decision is not None:
            raise SemanticTreeError("only privacy-filtered nodes may carry PrivacyDecisionRef")
        if self.disclosure_kind is SemanticDisclosureKind.REDACTED:
            if self.value is not None or self.description is not None or self.actions:
                raise SemanticTreeError("redacted node cannot carry value, description or actions")
            if self.live_policy is not SemanticLivePolicy.NONE:
                raise SemanticTreeError("redacted node cannot emit announcements")
        if self.live_policy is SemanticLivePolicy.OS_CRITICAL and self.ref.source_owner not in {"os-shell", "accessibility-os"}:
            raise SemanticTreeError("only trusted OS semantic sources may mark OS_CRITICAL")


@dataclass(frozen=True, slots=True)
class SemanticTreeSnapshot:
    contract_version: str
    tree: SemanticTreeRef
    revision: int
    source_refs: tuple[SemanticSourceRef, ...]
    roots: tuple[SemanticNodeRef, ...]
    nodes: tuple[SemanticNodeSnapshot, ...]
    created_by_owner: str

    def __post_init__(self) -> None:
        if self.contract_version != SEMANTIC_TREE_CONTRACT_VERSION:
            raise SemanticTreeError("unsupported semantic tree contract version")
        if not isinstance(self.tree, SemanticTreeRef):
            raise SemanticTreeError("tree ref is required")
        _nonnegative("tree revision", self.revision)
        _nonempty("created_by_owner", self.created_by_owner)
        if self.created_by_owner != self.tree.owner_id:
            raise SemanticTreeError("tree creator must match canonical tree owner")
        if not isinstance(self.source_refs, tuple) or len(self.source_refs) > 256:
            raise SemanticTreeError("source_refs must be a bounded tuple")
        if any(not isinstance(x, SemanticSourceRef) for x in self.source_refs):
            raise SemanticTreeError("invalid source ref")
        if len(set(self.source_refs)) != len(self.source_refs):
            raise SemanticTreeError("duplicate source ref")
        if not isinstance(self.roots, tuple) or len(self.roots) > 8192:
            raise SemanticTreeError("roots must be a bounded tuple")
        if any(not isinstance(x, SemanticNodeRef) for x in self.roots) or len(set(self.roots)) != len(self.roots):
            raise SemanticTreeError("invalid or duplicate root ref")
        if not isinstance(self.nodes, tuple) or len(self.nodes) > 8192:
            raise SemanticTreeError("nodes exceed tree capacity")
        if any(not isinstance(x, SemanticNodeSnapshot) for x in self.nodes):
            raise SemanticTreeError("invalid semantic node")


@dataclass(frozen=True, slots=True)
class SemanticTreeLimits:
    max_nodes: int = 4096
    max_depth: int = 32
    max_source_fragments: int = 128
    max_relations_per_node: int = 16
    max_actions_per_node: int = 16
    max_children_per_node: int = 256
    max_events: int = 256
    max_receipts: int = 256
    max_name_chars: int = 256
    max_description_chars: int = 1024
    max_value_chars: int = 256

    def __post_init__(self) -> None:
        hard_maxima = {
            "max_nodes": 8192, "max_depth": 48, "max_source_fragments": 256,
            "max_relations_per_node": 32, "max_actions_per_node": 32,
            "max_children_per_node": 512, "max_events": 512, "max_receipts": 512,
            "max_name_chars": 512, "max_description_chars": 2048, "max_value_chars": 512,
        }
        for name, maximum in hard_maxima.items():
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise SemanticTreeError(f"{name} must be a positive integer")
            if value > maximum:
                raise SemanticTreeError(f"{name} exceeds hard maximum {maximum}")


DEFAULT_LIMITS = SemanticTreeLimits()


@dataclass(frozen=True, slots=True)
class SemanticTreeEvent:
    event_id: str
    tree: SemanticTreeRef
    base_revision: int
    revision: int
    upsert_nodes: tuple[SemanticNodeSnapshot, ...]
    remove_nodes: tuple[SemanticNodeRef, ...]
    roots: tuple[SemanticNodeRef, ...]
    source_refs: tuple[SemanticSourceRef, ...]

    def __post_init__(self) -> None:
        _nonempty("event_id", self.event_id)
        if not isinstance(self.tree, SemanticTreeRef):
            raise SemanticTreeError("event tree ref is required")
        _nonnegative("event base_revision", self.base_revision)
        _positive("event revision", self.revision)
        if self.revision != self.base_revision + 1:
            raise SemanticTreeError("event revision must be contiguous with base_revision")
        for name, values, expected, maximum in (
            ("upsert_nodes", self.upsert_nodes, SemanticNodeSnapshot, 8192),
            ("remove_nodes", self.remove_nodes, SemanticNodeRef, 8192),
            ("roots", self.roots, SemanticNodeRef, 8192),
            ("source_refs", self.source_refs, SemanticSourceRef, 256),
        ):
            if not isinstance(values, tuple) or len(values) > maximum:
                raise SemanticTreeError(f"{name} must be a bounded tuple")
            if any(not isinstance(x, expected) for x in values) or len(set(values)) != len(values):
                raise SemanticTreeError(f"invalid or duplicate {name}")


@dataclass(frozen=True, slots=True)
class SemanticEventReceipt:
    event_id: str
    revision: int
    fingerprint: str

    def __post_init__(self) -> None:
        _nonempty("event receipt id", self.event_id)
        _positive("event receipt revision", self.revision)
        _nonempty("event receipt fingerprint", self.fingerprint)


@dataclass(frozen=True, slots=True)
class SemanticTreeModelState:
    snapshot: SemanticTreeSnapshot
    receipts: tuple[SemanticEventReceipt, ...] = ()
    event_highwater: int = 0
    events: tuple[SemanticTreeEvent, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.snapshot, SemanticTreeSnapshot):
            raise SemanticTreeError("model state requires a snapshot")
        if not isinstance(self.receipts, tuple) or len(self.receipts) > 512:
            raise SemanticTreeError("receipts exceed retention bound")
        if any(not isinstance(x, SemanticEventReceipt) for x in self.receipts):
            raise SemanticTreeError("invalid event receipt")
        _nonnegative("event_highwater", self.event_highwater)
        if self.event_highwater != self.snapshot.revision:
            raise SemanticTreeError("event high-water must match current snapshot revision")
        if len({x.event_id for x in self.receipts}) != len(self.receipts):
            raise SemanticTreeError("duplicate event receipt identity")
        if tuple(sorted(self.receipts, key=lambda x: x.revision)) != self.receipts:
            raise SemanticTreeError("event receipts must use revision order")
        if not isinstance(self.events, tuple) or len(self.events) > 512:
            raise SemanticTreeError("event journal exceeds hard maximum")
        if any(not isinstance(x, SemanticTreeEvent) for x in self.events):
            raise SemanticTreeError("invalid semantic tree event journal entry")
        if len({x.event_id for x in self.events}) != len(self.events):
            raise SemanticTreeError("duplicate event journal identity")
        if any(x.tree != self.snapshot.tree for x in self.events):
            raise SemanticTreeError("event journal contains foreign tree generation")
        if self.events and self.events[-1].revision != self.event_highwater:
            raise SemanticTreeError("event journal tail must match event high-water")
        for previous, following in zip(self.events, self.events[1:]):
            if following.tree != previous.tree or following.base_revision != previous.revision:
                raise SemanticTreeError("event journal must be contiguous")
        if any(x.revision > self.event_highwater for x in self.receipts):
            raise SemanticTreeError("event receipt exceeds event high-water")


@dataclass(frozen=True, slots=True)
class SemanticTreeApplyResult:
    state: SemanticTreeModelState
    status: SemanticApplyStatus
    reason: str


def validate_snapshot(snapshot: SemanticTreeSnapshot,
                      limits: SemanticTreeLimits = DEFAULT_LIMITS) -> None:
    if not isinstance(snapshot, SemanticTreeSnapshot) or not isinstance(limits, SemanticTreeLimits):
        raise SemanticTreeError("snapshot and limits must be typed values")
    if len(snapshot.nodes) > limits.max_nodes:
        raise SemanticTreeError("tree node capacity exceeded")
    if len(snapshot.source_refs) > limits.max_source_fragments:
        raise SemanticTreeError("source fragment capacity exceeded")
    node_map = {node.ref: node for node in snapshot.nodes}
    if len(node_map) != len(snapshot.nodes):
        raise SemanticTreeError("duplicate semantic node identity")
    if any(root not in node_map for root in snapshot.roots):
        raise SemanticTreeError("tree root references a missing node")
    source_order = tuple(sorted(snapshot.source_refs, key=lambda x: (x.owner_id, x.object_id, x.generation, x.revision, x.fragment_id)))
    if source_order != snapshot.source_refs:
        raise SemanticTreeError("source_refs must use deterministic order")
    if tuple(sorted(snapshot.roots, key=lambda ref: _node_sort_key(node_map[ref]))) != snapshot.roots:
        raise SemanticTreeError("roots must use deterministic logical order")
    source_set = set(snapshot.source_refs)
    for node in snapshot.nodes:
        if len(node.name) > limits.max_name_chars:
            raise SemanticTreeError("semantic name length quota exceeded")
        if node.description is not None and len(node.description) > limits.max_description_chars:
            raise SemanticTreeError("semantic description length quota exceeded")
        if node.value is not None and len(node.value) > limits.max_value_chars:
            raise SemanticTreeError("semantic value length quota exceeded")
        if node.source not in source_set:
            raise SemanticTreeError("node source is absent from source_refs")
        if len(node.relations) > limits.max_relations_per_node:
            raise SemanticTreeError("node relation quota exceeded")
        if len(node.actions) > limits.max_actions_per_node:
            raise SemanticTreeError("node action quota exceeded")
        if len(node.children) > limits.max_children_per_node:
            raise SemanticTreeError("node child quota exceeded")
        for child in node.children:
            if child not in node_map:
                raise SemanticTreeError("child ref points to a missing node")
        if tuple(sorted(node.children, key=lambda ref: _node_sort_key(node_map[ref]))) != node.children:
            raise SemanticTreeError("children must use deterministic logical order")
        for relation in node.relations:
            if relation.source not in node_map or relation.target not in node_map:
                raise SemanticTreeError("relation endpoint is missing from tree")
    ordered = tuple(sorted(snapshot.nodes, key=_node_sort_key))
    if ordered != snapshot.nodes:
        raise SemanticTreeError("nodes must use deterministic logical order")
    _validate_tree_depth(snapshot, node_map, limits.max_depth)
    _validate_containment_cycles(node_map)


def apply_snapshot(current: SemanticTreeModelState | None,
                   candidate: SemanticTreeSnapshot,
                   limits: SemanticTreeLimits = DEFAULT_LIMITS) -> SemanticTreeApplyResult:
    if current is not None and not isinstance(current, SemanticTreeModelState):
        raise SemanticTreeError("current model state must be typed")
    validate_snapshot(candidate, limits)
    if current is None:
        return SemanticTreeApplyResult(SemanticTreeModelState(candidate, (), candidate.revision),
                                       SemanticApplyStatus.APPLIED, "initial snapshot accepted")
    previous = current.snapshot
    if candidate.tree.owner_id != previous.tree.owner_id or candidate.tree.tree_id != previous.tree.tree_id:
        return SemanticTreeApplyResult(current, SemanticApplyStatus.REJECTED, "foreign semantic tree identity")
    if candidate.tree.generation < previous.tree.generation:
        return SemanticTreeApplyResult(current, SemanticApplyStatus.STALE, "tree generation regressed")
    if candidate.tree.generation == previous.tree.generation:
        if candidate.revision < previous.revision:
            return SemanticTreeApplyResult(current, SemanticApplyStatus.STALE, "tree revision regressed")
        if candidate.revision == previous.revision:
            if candidate == previous:
                return SemanticTreeApplyResult(current, SemanticApplyStatus.DUPLICATE, "exact snapshot replay")
            return SemanticTreeApplyResult(current, SemanticApplyStatus.REJECTED, "conflicting snapshot at same revision")
    return SemanticTreeApplyResult(SemanticTreeModelState(candidate, (), candidate.revision),
                                   SemanticApplyStatus.APPLIED, "authoritative snapshot promoted")


def apply_event(current: SemanticTreeModelState, event: SemanticTreeEvent,
                limits: SemanticTreeLimits = DEFAULT_LIMITS) -> SemanticTreeApplyResult:
    if not isinstance(current, SemanticTreeModelState) or not isinstance(event, SemanticTreeEvent):
        raise SemanticTreeError("current state and event must be typed")
    fingerprint = _event_fingerprint(event)
    for retained_event in current.events:
        if retained_event.event_id == event.event_id:
            if retained_event == event:
                return SemanticTreeApplyResult(current, SemanticApplyStatus.DUPLICATE, "exact retained event replay")
            return SemanticTreeApplyResult(current, SemanticApplyStatus.REJECTED, "retained event ID reused with conflicting payload")
    for receipt in current.receipts:
        if receipt.event_id == event.event_id:
            if receipt.fingerprint == fingerprint:
                return SemanticTreeApplyResult(current, SemanticApplyStatus.DUPLICATE, "exact event replay")
            return SemanticTreeApplyResult(current, SemanticApplyStatus.REJECTED, "event ID reused with conflicting payload")
    snapshot = current.snapshot
    if event.tree != snapshot.tree:
        return SemanticTreeApplyResult(current, SemanticApplyStatus.STALE, "foreign tree generation")
    if event.revision <= current.event_highwater:
        return SemanticTreeApplyResult(current, SemanticApplyStatus.STALE, "event is below retained high-water")
    if event.base_revision != snapshot.revision or event.revision != snapshot.revision + 1:
        return SemanticTreeApplyResult(current, SemanticApplyStatus.GAP, "event is not contiguous with current snapshot")
    existing = {node.ref: node for node in snapshot.nodes}
    if {node.ref for node in event.upsert_nodes} & set(event.remove_nodes):
        return SemanticTreeApplyResult(current, SemanticApplyStatus.REJECTED,
                                       "node cannot be removed and upserted together")
    for ref in event.remove_nodes:
        if ref not in existing:
            return SemanticTreeApplyResult(current, SemanticApplyStatus.REJECTED, "remove references unknown node")
        del existing[ref]
    for node in event.upsert_nodes:
        existing[node.ref] = node
    nodes = tuple(sorted(existing.values(), key=_node_sort_key))
    try:
        candidate = SemanticTreeSnapshot(
            snapshot.contract_version, snapshot.tree, event.revision,
            event.source_refs, event.roots, nodes, snapshot.created_by_owner,
        )
        validate_snapshot(candidate, limits)
    except SemanticTreeError as exc:
        return SemanticTreeApplyResult(current, SemanticApplyStatus.REJECTED, str(exc))
    receipt = SemanticEventReceipt(event.event_id, event.revision, fingerprint)
    receipts = (current.receipts + (receipt,))[-limits.max_receipts:]
    events = (current.events + (event,))[-limits.max_events:]
    return SemanticTreeApplyResult(
        SemanticTreeModelState(candidate, receipts, event.revision, events),
        SemanticApplyStatus.APPLIED, "contiguous semantic tree event applied",
    )


def _node_sort_key(node: SemanticNodeSnapshot):
    return (node.order_key, node.ref.source_owner, node.ref.node_id, node.ref.generation)


def _validate_tree_depth(snapshot: SemanticTreeSnapshot,
                         node_map: dict[SemanticNodeRef, SemanticNodeSnapshot],
                         maximum: int) -> None:
    visiting: set[SemanticNodeRef] = set()
    visited: set[SemanticNodeRef] = set()
    def visit(ref: SemanticNodeRef, depth: int) -> None:
        if depth > maximum:
            raise SemanticTreeError("semantic tree depth quota exceeded")
        if ref in visiting:
            raise SemanticTreeError("semantic child cycle detected")
        if ref in visited:
            return
        visiting.add(ref)
        for child in node_map[ref].children:
            visit(child, depth + 1)
        visiting.remove(ref)
        visited.add(ref)
    for root in snapshot.roots:
        visit(root, 1)
    if len(visited) != len(node_map):
        raise SemanticTreeError("tree contains unreachable nodes")


def _validate_containment_cycles(node_map: dict[SemanticNodeRef, SemanticNodeSnapshot]) -> None:
    edges: dict[SemanticNodeRef, set[SemanticNodeRef]] = {ref: set() for ref in node_map}
    for node in node_map.values():
        for relation in node.relations:
            if relation.kind in {SemanticRelationKind.OWNS, SemanticRelationKind.CONTAINS}:
                edges[relation.source].add(relation.target)
    visiting: set[SemanticNodeRef] = set()
    visited: set[SemanticNodeRef] = set()
    def visit(ref: SemanticNodeRef) -> None:
        if ref in visiting:
            raise SemanticTreeError("ownership/containment relation cycle detected")
        if ref in visited:
            return
        visiting.add(ref)
        for target in edges[ref]:
            visit(target)
        visiting.remove(ref)
        visited.add(ref)
    for ref in edges:
        visit(ref)


def _event_fingerprint(event: SemanticTreeEvent) -> str:
    # Stable local fingerprint without serialization, I/O or a cryptographic authority claim.
    return repr((event.tree, event.base_revision, event.revision, event.upsert_nodes,
                 event.remove_nodes, event.roots, event.source_refs))


def _validate_state_pairs(states: tuple[SemanticNodeState, ...]) -> None:
    pairs = (
        {SemanticNodeState.ENABLED, SemanticNodeState.DISABLED},
        {SemanticNodeState.EXPANDED, SemanticNodeState.COLLAPSED},
        {SemanticNodeState.CHECKED, SemanticNodeState.UNCHECKED},
    )
    if any(pair.issubset(set(states)) for pair in pairs):
        raise SemanticTreeError("contradictory semantic node states")


def _nonempty(name: str, value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise SemanticTreeError(f"{name} is required")


def _positive(name: str, value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise SemanticTreeError(f"{name} must be a positive integer")


def _nonnegative(name: str, value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise SemanticTreeError(f"{name} must be a non-negative integer")


def _bounded_text(name: str, value: str, minimum: int, maximum: int) -> None:
    if not isinstance(value, str) or len(value) < minimum or len(value) > maximum:
        raise SemanticTreeError(f"{name} length is outside bounds")


__all__ = [
    "DEFAULT_LIMITS", "SEMANTIC_TREE_CONTRACT_VERSION", "PrivacyDecisionRef",
    "SemanticActionKind", "SemanticActionParameter", "SemanticActionRef",
    "SemanticApplyStatus", "SemanticBoundsRef", "SemanticDisclosureKind",
    "SemanticEventReceipt", "SemanticLivePolicy", "SemanticNodeRef",
    "SemanticNodeSnapshot", "SemanticNodeState", "SemanticRelation",
    "SemanticRelationKind", "SemanticRole", "SemanticSourceRef",
    "SemanticTreeApplyResult", "SemanticTreeError", "SemanticTreeEvent",
    "SemanticTreeLimits", "SemanticTreeModelState", "SemanticTreeRef",
    "SemanticTreeSnapshot", "apply_event", "apply_snapshot", "validate_snapshot",
]
