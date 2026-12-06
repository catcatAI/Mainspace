"""Independent bounded semantic navigation cursor; never owns keyboard focus."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from threading import RLock

from runtime.accessibility_semantic_tree import (
    SemanticNodeRef,
    SemanticNodeSnapshot,
    SemanticNodeState,
    SemanticRole,
    SemanticTreeError,
    SemanticTreeRef,
    SemanticTreeSnapshot,
    validate_snapshot,
)


class AccessibilityNavigationError(ValueError):
    pass


class NavigationCommand(str, Enum):
    NEXT = "next"
    PREVIOUS = "previous"
    PARENT = "parent"
    FIRST_CHILD = "first_child"
    NEXT_LANDMARK = "next_landmark"
    PREVIOUS_LANDMARK = "previous_landmark"
    FIRST = "first"
    LAST = "last"
    HOME = "home"
    END = "end"
    MOVE_TO_NODE = "move_to_node"


class NavigationStatus(str, Enum):
    TREE_UPDATED = "tree_updated"
    MOVED = "moved"
    DUPLICATE = "duplicate"
    AT_BOUNDARY = "at_boundary"
    REJECTED = "rejected"
    STALE = "stale"
    UNAVAILABLE = "unavailable"
    BACKPRESSURE = "backpressure"


@dataclass(frozen=True, slots=True)
class AccessibilityCursorRef:
    owner_id: str
    cursor_id: str
    generation: int

    def __post_init__(self) -> None:
        _nonempty("cursor owner", self.owner_id)
        _nonempty("cursor id", self.cursor_id)
        _positive("cursor generation", self.generation)


@dataclass(frozen=True, slots=True)
class AccessibilityCursorSnapshot:
    cursor: AccessibilityCursorRef
    cursor_revision: int
    tree: SemanticTreeRef
    tree_revision: int
    current_node: SemanticNodeRef
    safe_anchor: SemanticNodeRef

    def __post_init__(self) -> None:
        if not isinstance(self.cursor, AccessibilityCursorRef):
            raise AccessibilityNavigationError("cursor ref is required")
        if not isinstance(self.tree, SemanticTreeRef):
            raise AccessibilityNavigationError("tree ref is required")
        _nonnegative("cursor revision", self.cursor_revision)
        _nonnegative("tree revision", self.tree_revision)
        if not isinstance(self.current_node, SemanticNodeRef) or not isinstance(self.safe_anchor, SemanticNodeRef):
            raise AccessibilityNavigationError("current node and safe anchor refs are required")


@dataclass(frozen=True, slots=True)
class NavigationRequest:
    request_id: str
    sequence: int
    cursor: AccessibilityCursorRef
    expected_cursor_revision: int
    tree: SemanticTreeRef
    expected_tree_revision: int
    command: NavigationCommand
    target_node: SemanticNodeRef | None = None

    def __post_init__(self) -> None:
        _nonempty("navigation request id", self.request_id)
        if len(self.request_id) > 256:
            raise AccessibilityNavigationError("navigation request id exceeds limit")
        _positive("navigation request sequence", self.sequence)
        if not isinstance(self.cursor, AccessibilityCursorRef) or not isinstance(self.tree, SemanticTreeRef):
            raise AccessibilityNavigationError("request requires exact cursor and tree refs")
        _nonnegative("expected cursor revision", self.expected_cursor_revision)
        _nonnegative("expected tree revision", self.expected_tree_revision)
        if not isinstance(self.command, NavigationCommand):
            raise AccessibilityNavigationError("unsupported navigation command")
        if self.command is NavigationCommand.MOVE_TO_NODE:
            if not isinstance(self.target_node, SemanticNodeRef):
                raise AccessibilityNavigationError("MOVE_TO_NODE requires exact target node ref")
        elif self.target_node is not None:
            raise AccessibilityNavigationError("target_node is valid only for MOVE_TO_NODE")


@dataclass(frozen=True, slots=True)
class NavigationReceipt:
    request_id: str
    sequence: int
    fingerprint: str
    status: NavigationStatus
    snapshot: AccessibilityCursorSnapshot


@dataclass(frozen=True, slots=True)
class NavigationResult:
    status: NavigationStatus
    snapshot: AccessibilityCursorSnapshot | None
    reason: str


class AccessibilityNavigationOwner:
    """Single in-process cursor owner over explicit immutable full-tree snapshots."""

    def __init__(self, cursor: AccessibilityCursorRef, safe_anchor: SemanticNodeRef,
                 required_landmarks: tuple[SemanticNodeRef, ...],
                 trusted_os_owner_ids: tuple[str, ...] = ("os-shell", "accessibility-os"),
                 receipt_limit: int = 256) -> None:
        if not isinstance(cursor, AccessibilityCursorRef) or not isinstance(safe_anchor, SemanticNodeRef):
            raise AccessibilityNavigationError("typed cursor and safe anchor are required")
        if not isinstance(required_landmarks, tuple) or not 1 <= len(required_landmarks) <= 32:
            raise AccessibilityNavigationError("required OS landmarks must contain 1..32 refs")
        if any(not isinstance(x, SemanticNodeRef) for x in required_landmarks):
            raise AccessibilityNavigationError("invalid required landmark ref")
        if len(set(required_landmarks)) != len(required_landmarks) or safe_anchor not in required_landmarks:
            raise AccessibilityNavigationError("safe anchor must be one unique required OS landmark")
        if (not isinstance(trusted_os_owner_ids, tuple)
                or not 1 <= len(trusted_os_owner_ids) <= 16):
            raise AccessibilityNavigationError("trusted OS owner IDs must contain 1..16 entries")
        if any(not isinstance(x, str) or not x.strip() or len(x.encode("utf-8")) > 128
               for x in trusted_os_owner_ids):
            raise AccessibilityNavigationError("trusted OS owner IDs must be non-empty and <=128 UTF-8 bytes")
        if len(set(trusted_os_owner_ids)) != len(trusted_os_owner_ids):
            raise AccessibilityNavigationError("trusted OS owner IDs must be unique")
        if safe_anchor.source_owner not in trusted_os_owner_ids:
            raise AccessibilityNavigationError("safe anchor must belong to a trusted OS owner")
        if isinstance(receipt_limit, bool) or not isinstance(receipt_limit, int) or not 1 <= receipt_limit <= 512:
            raise AccessibilityNavigationError("receipt_limit must be in 1..512")
        self.cursor_ref = cursor
        self.safe_anchor = safe_anchor
        self.required_landmarks = required_landmarks
        self.trusted_os_owner_ids = trusted_os_owner_ids
        self.receipt_limit = receipt_limit
        self._tree: SemanticTreeSnapshot | None = None
        self._cursor: AccessibilityCursorSnapshot | None = None
        self._receipts: tuple[NavigationReceipt, ...] = ()
        self._request_highwater = 0
        self._lock = RLock()

    def snapshot(self) -> AccessibilityCursorSnapshot | None:
        with self._lock:
            return self._cursor

    def tree_snapshot(self) -> SemanticTreeSnapshot | None:
        with self._lock:
            return self._tree

    def update_tree(self, candidate: SemanticTreeSnapshot) -> NavigationResult:
        try:
            validate_snapshot(candidate)
            nodes = {node.ref: node for node in candidate.nodes}
            navigation_order = _navigation_order(candidate, nodes)
            self._validate_required_landmarks(nodes, navigation_order)
            parent_map = _parent_map(candidate)
        except (SemanticTreeError, AccessibilityNavigationError) as exc:
            with self._lock:
                status = NavigationStatus.UNAVAILABLE if self._tree is None else NavigationStatus.REJECTED
                return NavigationResult(status, self._cursor, f"tree snapshot rejected: {exc}")
        with self._lock:
            previous_tree = self._tree
            previous_cursor = self._cursor
            if previous_tree is not None:
                if (candidate.tree.owner_id != previous_tree.tree.owner_id
                        or candidate.tree.tree_id != previous_tree.tree.tree_id):
                    return NavigationResult(NavigationStatus.REJECTED, previous_cursor,
                                            "foreign semantic tree identity")
                if candidate.tree.generation < previous_tree.tree.generation:
                    return NavigationResult(NavigationStatus.STALE, previous_cursor,
                                            "tree generation regressed")
                if candidate.tree.generation == previous_tree.tree.generation:
                    if candidate.revision < previous_tree.revision:
                        return NavigationResult(NavigationStatus.STALE, previous_cursor,
                                                "tree revision regressed")
                    if candidate.revision == previous_tree.revision:
                        if candidate == previous_tree:
                            return NavigationResult(NavigationStatus.DUPLICATE, previous_cursor,
                                                    "exact tree snapshot replay")
                        return NavigationResult(NavigationStatus.REJECTED, previous_cursor,
                                                "conflicting tree snapshot at same revision")
            if previous_cursor is None or previous_tree is None:
                current = self.safe_anchor
                cursor_revision = 0
            elif candidate.tree.generation != previous_tree.tree.generation:
                current = self.safe_anchor
                cursor_revision = previous_cursor.cursor_revision + 1
            else:
                old_nodes = {node.ref: node for node in previous_tree.nodes}
                old_order = _navigation_order(previous_tree, old_nodes)
                if previous_cursor.current_node in nodes and _is_navigable(nodes[previous_cursor.current_node]):
                    current = previous_cursor.current_node
                else:
                    current = _fallback_node(previous_cursor.current_node, old_order,
                                             _parent_map(previous_tree), navigation_order,
                                             nodes, self.safe_anchor)
                cursor_revision = previous_cursor.cursor_revision + 1
            new_cursor = AccessibilityCursorSnapshot(
                self.cursor_ref, cursor_revision, candidate.tree, candidate.revision,
                current, self.safe_anchor,
            )
            self._tree = candidate
            self._cursor = new_cursor
            return NavigationResult(NavigationStatus.TREE_UPDATED, new_cursor,
                                    "complete immutable tree snapshot accepted and cursor rebased")

    def navigate(self, request: NavigationRequest) -> NavigationResult:
        if not isinstance(request, NavigationRequest):
            raise AccessibilityNavigationError("typed NavigationRequest is required")
        fingerprint = _request_fingerprint(request)
        with self._lock:
            if self._cursor is None or self._tree is None:
                return NavigationResult(NavigationStatus.UNAVAILABLE, None, "no semantic tree snapshot")
            for receipt in self._receipts:
                if receipt.request_id == request.request_id:
                    if receipt.fingerprint == fingerprint:
                        return NavigationResult(NavigationStatus.DUPLICATE, receipt.snapshot,
                                                "exact navigation request replay")
                    return NavigationResult(NavigationStatus.REJECTED, self._cursor,
                                            "request ID reused with conflicting payload")
            if request.sequence <= self._request_highwater:
                return NavigationResult(NavigationStatus.STALE, self._cursor,
                                        "request sequence is below retained high-water")
            if request.cursor != self.cursor_ref:
                return NavigationResult(NavigationStatus.STALE, self._cursor, "foreign cursor identity")
            if request.tree != self._tree.tree or request.expected_tree_revision != self._tree.revision:
                return self._record(request, fingerprint, NavigationStatus.STALE,
                                    "tree ref/revision is stale")
            if request.expected_cursor_revision != self._cursor.cursor_revision:
                return self._record(request, fingerprint, NavigationStatus.STALE,
                                    "cursor revision is stale")
            nodes = {node.ref: node for node in self._tree.nodes}
            order = _navigation_order(self._tree, nodes)
            parent_map = _parent_map(self._tree)
            target = _resolve_command(request, self._cursor.current_node, order, nodes, parent_map)
            if target is None:
                return self._record(request, fingerprint, NavigationStatus.AT_BOUNDARY,
                                    "no navigable node in requested direction")
            if target not in nodes or target not in order:
                return self._record(request, fingerprint, NavigationStatus.REJECTED,
                                    "target node is not navigable in the current tree")
            if target == self._cursor.current_node:
                return self._record(request, fingerprint, NavigationStatus.AT_BOUNDARY,
                                    "navigation did not change cursor position")
            moved = AccessibilityCursorSnapshot(
                self.cursor_ref, self._cursor.cursor_revision + 1, self._tree.tree,
                self._tree.revision, target, self.safe_anchor,
            )
            self._cursor = moved
            return self._record(request, fingerprint, NavigationStatus.MOVED,
                                "accessibility cursor moved without changing keyboard focus", moved)

    def _validate_required_landmarks(
        self, nodes: dict[SemanticNodeRef, SemanticNodeSnapshot],
        navigation_order: tuple[SemanticNodeRef, ...],
    ) -> None:
        for ref in self.required_landmarks:
            node = nodes.get(ref)
            if node is None:
                raise AccessibilityNavigationError("required OS landmark is missing")
            if ref.source_owner not in self.trusted_os_owner_ids:
                raise AccessibilityNavigationError("required landmark is not from a trusted OS owner")
            if node.role is not SemanticRole.LANDMARK and node.landmark_id is None:
                raise AccessibilityNavigationError("required OS anchor must be a landmark")
            if not _is_navigable(node) or ref not in navigation_order:
                raise AccessibilityNavigationError(
                    "required OS landmark must be reachable in the navigation tree"
                )

    def _record(self, request: NavigationRequest, fingerprint: str,
                status: NavigationStatus, reason: str,
                snapshot: AccessibilityCursorSnapshot | None = None) -> NavigationResult:
        if snapshot is None:
            snapshot = self._cursor
        self._request_highwater = request.sequence
        receipt = NavigationReceipt(request.request_id, request.sequence, fingerprint, status, snapshot)
        self._receipts = (self._receipts + (receipt,))[-self.receipt_limit:]
        return NavigationResult(status, snapshot, reason)


def _navigation_order(snapshot: SemanticTreeSnapshot,
                      nodes: dict[SemanticNodeRef, SemanticNodeSnapshot]) -> tuple[SemanticNodeRef, ...]:
    result: list[SemanticNodeRef] = []
    def visit(ref: SemanticNodeRef) -> None:
        node = nodes[ref]
        if SemanticNodeState.HIDDEN_FROM_NAVIGATION in node.state:
            return
        if _is_navigable(node):
            result.append(ref)
        for child in node.children:
            visit(child)
    for root in snapshot.roots:
        visit(root)
    return tuple(result)


def _is_navigable(node: SemanticNodeSnapshot) -> bool:
    if SemanticNodeState.HIDDEN_FROM_NAVIGATION in node.state:
        return False
    if node.role is SemanticRole.SEPARATOR:
        return False
    if node.role in {SemanticRole.ROOT, SemanticRole.GROUP, SemanticRole.ROW,
                     SemanticRole.CELL, SemanticRole.GENERIC}:
        return bool(node.landmark_id or node.actions or node.children)
    return True


def _parent_map(snapshot: SemanticTreeSnapshot) -> dict[SemanticNodeRef, SemanticNodeRef]:
    parents: dict[SemanticNodeRef, SemanticNodeRef] = {}
    for node in snapshot.nodes:
        for child in node.children:
            if child in parents and parents[child] != node.ref:
                raise AccessibilityNavigationError("semantic navigation requires a unique structural parent")
            parents[child] = node.ref
    return parents


def _fallback_node(current: SemanticNodeRef,
                   old_order: tuple[SemanticNodeRef, ...],
                   old_parents: dict[SemanticNodeRef, SemanticNodeRef],
                   new_order: tuple[SemanticNodeRef, ...],
                   new_nodes: dict[SemanticNodeRef, SemanticNodeSnapshot],
                   safe_anchor: SemanticNodeRef) -> SemanticNodeRef:
    new_set = set(new_order)
    ancestor = old_parents.get(current)
    while ancestor is not None:
        if ancestor in new_set:
            return ancestor
        ancestor = old_parents.get(ancestor)
    try:
        index = old_order.index(current)
    except ValueError:
        index = -1
    for ref in old_order[index + 1:]:
        if ref in new_set:
            return ref
    for ref in reversed(old_order[:max(index, 0)]):
        if ref in new_set:
            return ref
    if safe_anchor in new_nodes and _is_navigable(new_nodes[safe_anchor]):
        return safe_anchor
    return new_order[0] if new_order else safe_anchor


def _resolve_command(request: NavigationRequest, current: SemanticNodeRef,
                     order: tuple[SemanticNodeRef, ...],
                     nodes: dict[SemanticNodeRef, SemanticNodeSnapshot],
                     parents: dict[SemanticNodeRef, SemanticNodeRef]) -> SemanticNodeRef | None:
    if not order:
        return None
    try:
        index = order.index(current)
    except ValueError:
        return None
    command = request.command
    if command in {NavigationCommand.NEXT, NavigationCommand.NEXT_LANDMARK}:
        for ref in order[index + 1:]:
            if command is NavigationCommand.NEXT or _is_landmark(nodes[ref]):
                return ref
        return None
    if command in {NavigationCommand.PREVIOUS, NavigationCommand.PREVIOUS_LANDMARK}:
        for ref in reversed(order[:index]):
            if command is NavigationCommand.PREVIOUS or _is_landmark(nodes[ref]):
                return ref
        return None
    if command in {NavigationCommand.FIRST, NavigationCommand.HOME}:
        return order[0]
    if command in {NavigationCommand.LAST, NavigationCommand.END}:
        return order[-1]
    if command is NavigationCommand.PARENT:
        parent = parents.get(current)
        while parent is not None:
            if parent in order:
                return parent
            parent = parents.get(parent)
        return None
    if command is NavigationCommand.FIRST_CHILD:
        return next((child for child in nodes[current].children if child in order), None)
    if command is NavigationCommand.MOVE_TO_NODE:
        return request.target_node
    return None


def _is_landmark(node: SemanticNodeSnapshot) -> bool:
    return node.role is SemanticRole.LANDMARK or node.landmark_id is not None


def _request_fingerprint(request: NavigationRequest) -> str:
    return repr((request.sequence, request.cursor, request.expected_cursor_revision,
                 request.tree, request.expected_tree_revision, request.command,
                 request.target_node))


def _nonempty(name: str, value: str) -> None:
    if (not isinstance(value, str) or not value.strip()
            or len(value.encode("utf-8")) > 128):
        raise AccessibilityNavigationError(f"{name} is required and must be <=128 UTF-8 bytes")


def _positive(name: str, value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise AccessibilityNavigationError(f"{name} must be a positive integer")


def _nonnegative(name: str, value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise AccessibilityNavigationError(f"{name} must be a non-negative integer")


__all__ = [
    "AccessibilityCursorRef", "AccessibilityCursorSnapshot", "AccessibilityNavigationError",
    "AccessibilityNavigationOwner", "NavigationCommand", "NavigationReceipt",
    "NavigationRequest", "NavigationResult", "NavigationStatus",
]
