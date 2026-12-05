"""Graph-native application model (software-only MVP).

The graph is the authoritative dependency model. Namespaces and filesystem
paths are deliberately absent from resolution; callers resolve once and use
pinned node IDs/handles from an immutable execution plan.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from threading import RLock
from types import MappingProxyType
from typing import Any, Callable, Mapping


class NodeKind(str, Enum):
    APPLICATION = "application"
    EXECUTABLE = "executable"
    LIBRARY = "library"
    RUNTIME = "runtime"
    DATA = "data"
    CONFIG = "config"
    RESOURCE = "resource"
    CAPABILITY = "capability"
    SERVICE = "service"


class Relation(str, Enum):
    REQUIRES = "requires"
    USES = "uses"
    CALLS = "calls"
    LOADS = "loads"
    PROVIDES = "provides"
    OWNS = "owns"
    GRANTS = "grants"
    VERSION_OF = "version_of"


RESOLUTION_RELATIONS = frozenset({
    Relation.REQUIRES, Relation.USES, Relation.CALLS, Relation.LOADS,
})


class GraphError(ValueError):
    """Invalid or unresolvable application graph."""


class MissingNodeError(GraphError):
    pass


class DependencyCycleError(GraphError):
    pass


class VersionConflictError(GraphError):
    pass


class CapabilityError(PermissionError):
    pass


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


@dataclass(frozen=True, slots=True)
class GraphNode:
    node_id: str
    kind: NodeKind
    name: str
    version: str
    content_hash: str
    abi: str = "mainspace/1"
    trust: str = "untrusted"
    metadata: tuple[tuple[str, str], ...] = ()

    @classmethod
    def create(
        cls, kind: NodeKind | str, name: str, version: str, *,
        content_hash: str | None = None, abi: str = "mainspace/1",
        trust: str = "untrusted", metadata: Mapping[str, Any] | None = None,
    ) -> "GraphNode":
        kind = NodeKind(kind)
        if not name or not version:
            raise GraphError("node name and version must be non-empty")
        meta = tuple(sorted((str(k), str(v)) for k, v in (metadata or {}).items()))
        # Without an artifact payload, this is a deterministic descriptor digest,
        # not proof of the implementation bytes. Production callers must supply
        # the CAS/blob digest and verify it before binding executable code.
        digest = content_hash or hashlib.sha256(
            _canonical({"kind": kind.value, "name": name, "version": version,
                        "abi": abi, "metadata": meta}).encode()
        ).hexdigest()
        if not isinstance(digest, str) or len(digest) != 64 or any(
            c not in "0123456789abcdef" for c in digest
        ):
            raise GraphError("content_hash must be a lowercase SHA-256 hex digest")
        identity = hashlib.sha256(
            _canonical([kind.value, name, version, digest, abi, trust]).encode()
        ).hexdigest()
        return cls(f"node:{identity}", kind, name, version, digest, abi, trust, meta)

    def meta(self, key: str, default: str | None = None) -> str | None:
        return dict(self.metadata).get(key, default)


@dataclass(frozen=True, slots=True)
class GraphEdge:
    source: str
    target: str
    relation: Relation
    constraint: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "relation", Relation(self.relation))
        if self.source == self.target and self.relation in RESOLUTION_RELATIONS:
            raise DependencyCycleError("self-dependency is not allowed")


class ApplicationGraph:
    """In-memory graph registry. Mutation is explicit; plans are immutable."""

    def __init__(self) -> None:
        self._nodes: dict[str, GraphNode] = {}
        self._edges: set[GraphEdge] = set()

    @property
    def nodes(self) -> Mapping[str, GraphNode]:
        return MappingProxyType(self._nodes)

    @property
    def edges(self) -> tuple[GraphEdge, ...]:
        return tuple(sorted(self._edges, key=lambda e: (e.source, e.target, e.relation.value)))

    def add_node(self, node: GraphNode) -> GraphNode:
        existing = self._nodes.get(node.node_id)
        if existing is not None and existing != node:
            raise GraphError(f"node identity collision: {node.node_id}")
        self._nodes[node.node_id] = node
        return node

    def add_edge(self, edge: GraphEdge) -> GraphEdge:
        if edge.source not in self._nodes:
            raise MissingNodeError(f"edge source missing: {edge.source}")
        if edge.target not in self._nodes:
            raise MissingNodeError(f"edge target missing: {edge.target}")
        target = self._nodes[edge.target]
        if edge.constraint and target.version != edge.constraint:
            raise VersionConflictError(
                f"{target.name}: edge requires {edge.constraint}, graph points to {target.version}"
            )
        self._edges.add(edge)
        return edge

    def connect(
        self, source: GraphNode, target: GraphNode,
        relation: Relation | str = Relation.REQUIRES, *,
        constraint: str | None = None,
    ) -> GraphEdge:
        return self.add_edge(GraphEdge(source.node_id, target.node_id, Relation(relation), constraint))

    def resolve(self, root_id: str) -> "ExecutionPlan":
        return self._resolve_snapshot(root_id, self._nodes, self.edges)

    @staticmethod
    def _resolve_snapshot(
        root_id: str, all_nodes: Mapping[str, GraphNode], all_edges: tuple[GraphEdge, ...],
        ancestry: tuple[str, ...] = (),
    ) -> "ExecutionPlan":
        if root_id not in all_nodes:
            raise MissingNodeError(f"root node missing: {root_id}")
        if root_id in ancestry:
            cycle = ancestry + (root_id,)
            labels = " -> ".join(all_nodes[x].name for x in cycle)
            raise DependencyCycleError(f"dependency cycle: {labels}")

        outgoing: dict[str, list[GraphEdge]] = {}
        for edge in all_edges:
            if edge.relation in RESOLUTION_RELATIONS:
                outgoing.setdefault(edge.source, []).append(edge)
        for edges in outgoing.values():
            edges.sort(key=lambda e: (all_nodes[e.target].name, all_nodes[e.target].version, e.target))

        ordered: list[str] = []
        active: list[str] = list(ancestry)
        visited: set[str] = set()
        selected_names: dict[tuple[NodeKind, str], GraphNode] = {}
        deferred: dict[str, list[DeferredDependency]] = {}

        def visit(node_id: str) -> None:
            if node_id in active:
                cycle = active[active.index(node_id):] + [node_id]
                labels = " -> ".join(all_nodes[x].name for x in cycle)
                raise DependencyCycleError(f"dependency cycle: {labels}")
            if node_id in visited:
                return
            node = all_nodes[node_id]
            key = (node.kind, node.name)
            previous = selected_names.get(key)
            if previous and previous.node_id != node.node_id:
                raise VersionConflictError(
                    f"conflicting versions for {node.name}: {previous.version} and {node.version}"
                )
            selected_names[key] = node
            active.append(node_id)
            for edge in outgoing.get(node_id, ()):
                target = all_nodes[edge.target]
                if edge.constraint and target.version != edge.constraint:
                    raise VersionConflictError(
                        f"{target.name}: expected {edge.constraint}, got {target.version}"
                    )
                if edge.relation == Relation.LOADS:
                    deferred.setdefault(edge.target, []).append(
                        DeferredDependency(edge=edge, ancestry=tuple(active))
                    )
                    continue
                visit(edge.target)
            active.pop()
            visited.add(node_id)
            ordered.append(node_id)

        visit(root_id)
        resolved = {node_id: all_nodes[node_id] for node_id in ordered}
        deferred_map = {
            node_id: tuple(sorted(deps, key=lambda d: (d.edge.source, d.edge.target)))
            for node_id, deps in deferred.items()
        }
        plan_payload = {
            "root": root_id,
            "nodes": [(n.node_id, n.content_hash, n.version, n.abi, n.trust, n.metadata)
                      for n in (resolved[x] for x in ordered)],
            "edges": [(e.source, e.target, e.relation.value, e.constraint)
                      for e in all_edges if e.source in resolved and
                      (e.target in resolved or e.relation == Relation.LOADS)],
            "deferred_targets": [(node_id, all_nodes[node_id].node_id,
                                  all_nodes[node_id].content_hash,
                                  all_nodes[node_id].version,
                                  all_nodes[node_id].abi,
                                  all_nodes[node_id].trust,
                                  all_nodes[node_id].metadata)
                                 for node_id in sorted(deferred_map)],
        }
        plan_hash = hashlib.sha256(_canonical(plan_payload).encode()).hexdigest()
        return ExecutionPlan(
            root_id=root_id, ordered_node_ids=tuple(ordered),
            node_index=MappingProxyType(resolved), plan_hash=plan_hash,
            deferred_dependencies=MappingProxyType(deferred_map),
            graph_nodes=MappingProxyType(dict(all_nodes)), graph_edges=all_edges,
        )


@dataclass(frozen=True, slots=True)
class DeferredDependency:
    edge: GraphEdge
    ancestry: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ExecutionPlan:
    root_id: str
    ordered_node_ids: tuple[str, ...]
    node_index: Mapping[str, GraphNode] = field(repr=False, compare=False)
    plan_hash: str
    deferred_dependencies: Mapping[str, tuple[DeferredDependency, ...]] = field(
        default_factory=dict, repr=False, compare=False
    )
    graph_nodes: Mapping[str, GraphNode] = field(default_factory=dict, repr=False, compare=False)
    graph_edges: tuple[GraphEdge, ...] = field(default=(), repr=False, compare=False)

    def node(self, node_id: str) -> GraphNode:
        try:
            return self.node_index[node_id]
        except KeyError as exc:
            raise MissingNodeError(f"node is not active in this plan: {node_id}") from exc

    def declared_node(self, node_id: str) -> GraphNode:
        if node_id in self.node_index:
            return self.node_index[node_id]
        if node_id in self.deferred_dependencies:
            return self.graph_nodes[node_id]
        raise MissingNodeError(f"node is neither active nor a declared deferred dependency: {node_id}")

    def expand(self, node_id: str) -> "ExecutionPlan":
        dependencies = self.deferred_dependencies.get(node_id)
        if not dependencies:
            raise MissingNodeError(f"node is not a deferred dependency: {node_id}")
        plans = [ApplicationGraph._resolve_snapshot(
            node_id, self.graph_nodes, self.graph_edges, dependency.ancestry
        ) for dependency in dependencies]
        first = plans[0]
        selected: dict[tuple[NodeKind, str], GraphNode] = {}
        for dependency in dependencies:
            for ancestor_id in dependency.ancestry:
                ancestor = self.graph_nodes[ancestor_id]
                selected[(ancestor.kind, ancestor.name)] = ancestor
        for expansion in plans:
            for candidate in expansion.node_index.values():
                key = (candidate.kind, candidate.name)
                previous = selected.get(key)
                if previous is not None and previous.node_id != candidate.node_id:
                    raise VersionConflictError(
                        f"conflicting versions for {candidate.name}: {previous.version} and {candidate.version}"
                    )
                selected[key] = candidate
        return first


@dataclass(frozen=True, slots=True)
class NodeHandle:
    node_id: str
    rights: frozenset[str]
    _token: object = field(default_factory=object, repr=False, compare=False)


class GraphRuntime:
    """Software runtime for active nodes and declared deferred dependencies."""

    def __init__(self, plan: ExecutionPlan) -> None:
        self.plan = plan
        self._implementations: dict[str, Callable[..., Any]] = {}
        self._active_nodes: dict[str, GraphNode] = dict(plan.node_index)
        self._deferred_dependencies: dict[str, tuple[DeferredDependency, ...]] = dict(plan.deferred_dependencies)
        self._expansion_hashes: list[str] = []
        self._lazy_loaders: dict[str, tuple[Any, Callable[[bytes], Callable[..., Any]]]] = {}
        self._load_counts: dict[str, int] = {}
        self._handles: dict[str, NodeHandle] = {}
        self._tokens: dict[str, object] = {}
        self._lock = RLock()

    def _issue_handle(self, node_id: str, rights: frozenset[str]) -> NodeHandle:
        token = object()
        handle = NodeHandle(node_id, rights, token)
        self._tokens[node_id] = token
        self._handles[node_id] = handle
        return handle

    @staticmethod
    def _validate_rights(rights: frozenset[str]) -> frozenset[str]:
        rights = frozenset(rights)
        if not rights or any(not isinstance(right, str) or not right for right in rights):
            raise ValueError("rights must be a non-empty set of non-empty strings")
        return rights

    def bind(self, node_id: str, implementation: Callable[..., Any], *,
             rights: frozenset[str] = frozenset({"call"})) -> NodeHandle:
        self.plan.node(node_id)
        rights = self._validate_rights(rights)
        if not callable(implementation):
            raise TypeError("implementation must be callable")
        with self._lock:
            self._lazy_loaders.pop(node_id, None)
            self._load_counts.pop(node_id, None)
            self._implementations[node_id] = implementation
            return self._issue_handle(node_id, rights)

    @property
    def active_plan_hash(self) -> str:
        with self._lock:
            payload = [self.plan.plan_hash, *sorted(self._expansion_hashes)]
            return hashlib.sha256(_canonical(payload).encode()).hexdigest()

    def bind_lazy(
        self, node_id: str, cas_store: Any,
        factory: Callable[[bytes], Callable[..., Any]], *,
        rights: frozenset[str] = frozenset({"call"}),
    ) -> NodeHandle:
        """Register a CAS-backed provider; fetch, hash-check and build on first call.

        The factory is an application-controlled adapter. This method does not
        execute arbitrary artifact bytes or provide a sandbox.
        """
        rights = self._validate_rights(rights)
        if not callable(factory):
            raise TypeError("factory must be callable")
        with self._lock:
            if node_id not in self._active_nodes and node_id not in self._deferred_dependencies:
                raise MissingNodeError(f"node is not active or declared for lazy expansion: {node_id}")
            self._implementations.pop(node_id, None)
            self._load_counts[node_id] = 0
            self._lazy_loaders[node_id] = (cas_store, factory)
            return self._issue_handle(node_id, rights)

    def is_loaded(self, node_id: str) -> bool:
        with self._lock:
            return node_id in self._implementations

    def load_count(self, node_id: str) -> int:
        with self._lock:
            return self._load_counts.get(node_id, 0)

    def _expand_node(self, node_id: str) -> None:
        if node_id in self._active_nodes:
            return
        dependencies = self._deferred_dependencies.get(node_id)
        if not dependencies:
            raise MissingNodeError(f"node is not active or declared for lazy expansion: {node_id}")

        expansions = [ApplicationGraph._resolve_snapshot(
            node_id, self.plan.graph_nodes, self.plan.graph_edges, dependency.ancestry
        ) for dependency in dependencies]
        additions: dict[str, GraphNode] = {}
        nested: dict[str, list[DeferredDependency]] = {}
        for expansion in expansions:
            for candidate in expansion.node_index.values():
                previous = additions.get(candidate.node_id)
                if previous is not None and previous != candidate:
                    raise GraphError("inconsistent deferred expansion snapshot")
                additions[candidate.node_id] = candidate
                for existing in self._active_nodes.values():
                    if ((candidate.kind, candidate.name) == (existing.kind, existing.name)
                            and candidate.node_id != existing.node_id):
                        raise VersionConflictError(
                            f"conflicting versions for {candidate.name}: {existing.version} and {candidate.version}"
                        )
            for target, target_dependencies in expansion.deferred_dependencies.items():
                nested.setdefault(target, []).extend(target_dependencies)

        self._active_nodes.update(additions)
        self._expansion_hashes.extend(expansion.plan_hash for expansion in expansions)
        for target, target_dependencies in nested.items():
            current = self._deferred_dependencies.get(target, ())
            self._deferred_dependencies[target] = tuple(dict.fromkeys(current + tuple(target_dependencies)))
        for active_id in additions:
            self._deferred_dependencies.pop(active_id, None)
        self._deferred_dependencies.pop(node_id, None)

    def _resolve_implementation(self, node_id: str) -> Callable[..., Any]:
        with self._lock:
            implementation = self._implementations.get(node_id)
            if implementation is not None:
                return implementation
            provider = self._lazy_loaders.get(node_id)
            if provider is None:
                raise MissingNodeError(f"no implementation bound for {node_id}")
            cas_store, factory = provider
            self._expand_node(node_id)
            node = self._active_nodes[node_id]
            artifact = cas_store.get(node.content_hash)
            if artifact is None:
                raise MissingNodeError(f"CAS artifact missing for {node_id}")
            if not isinstance(artifact, bytes):
                raise GraphError("CAS artifact must be bytes")
            actual_hash = hashlib.sha256(artifact).hexdigest()
            if actual_hash != node.content_hash:
                raise GraphError(f"CAS content hash mismatch for {node_id}")
            implementation = factory(artifact)
            if not callable(implementation):
                raise TypeError("lazy factory must return a callable")
            self._implementations[node_id] = implementation
            self._load_counts[node_id] = self._load_counts.get(node_id, 0) + 1
            return implementation

    def call(self, handle: NodeHandle, *args: Any, **kwargs: Any) -> Any:
        if handle.rights.isdisjoint({"call", "execute"}):
            raise CapabilityError("node handle lacks call/execute right")
        with self._lock:
            if self._tokens.get(handle.node_id) is not handle._token:
                raise CapabilityError("unknown, stale, or forged node handle")
            implementation = self._resolve_implementation(handle.node_id)
        return implementation(*args, **kwargs)

    def handle(self, node_id: str) -> NodeHandle:
        with self._lock:
            try:
                return self._handles[node_id]
            except KeyError as exc:
                raise MissingNodeError(f"node has no runtime binding: {node_id}") from exc


__all__ = [
    "NodeKind", "Relation", "GraphError", "MissingNodeError",
    "DependencyCycleError", "VersionConflictError", "CapabilityError",
    "GraphNode", "GraphEdge", "ApplicationGraph", "DeferredDependency", "ExecutionPlan",
    "NodeHandle", "GraphRuntime",
]
