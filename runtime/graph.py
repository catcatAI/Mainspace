"""Graph-native application model (software-only MVP).

The graph is the authoritative dependency model. Namespaces and filesystem
paths are deliberately absent from resolution; callers resolve once and use
pinned node IDs/handles from an immutable execution plan.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from enum import Enum
from threading import RLock
from types import MappingProxyType
from typing import Any, Callable, Mapping, Protocol

from runtime.graph_codec import canonical_json as _canonical
from runtime.storage_contracts import BoundedBlobReader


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
    PRESENTATION_APP = "presentation_app"
    WINDOW = "window"
    WORKSPACE = "workspace"
    SCENE = "scene"
    WIDGET = "widget"
    SEMANTIC_NODE = "semantic_node"
    THEME = "theme"
    DESIGN_TOKEN = "design_token"
    ART_ASSET = "art_asset"
    FONT = "font"
    MATERIAL = "material"
    MODEL_ASSET = "model_asset"
    ANIMATION = "animation"
    TIMELINE = "timeline"
    AUDIO_ASSET = "audio_asset"
    AUDIO_SCENE = "audio_scene"
    AUDIO_POLICY = "audio_policy"
    INPUT_PROFILE = "input_profile"
    GESTURE_MAP = "gesture_map"
    RENDERER = "renderer"
    AUDIO_BACKEND = "audio_backend"
    ACCESSIBILITY_PROFILE = "accessibility_profile"


class Relation(str, Enum):
    REQUIRES = "requires"
    USES = "uses"
    CALLS = "calls"
    LOADS = "loads"
    PROVIDES = "provides"
    OWNS = "owns"
    GRANTS = "grants"
    VERSION_OF = "version_of"
    CONTAINS = "contains"
    RENDERS = "renders"
    STYLES = "styles"
    REFERENCES = "references"
    ANIMATES = "animates"
    EMITS = "emits"
    SPATIALIZES = "spatializes"
    RECEIVES_INPUT = "receives_input"
    EXPOSES_SEMANTICS = "exposes_semantics"
    SUBSTITUTES_FOR = "substitutes_for"
    LOCALIZED_AS = "localized_as"
    REQUIRES_CAPABILITY = "requires_capability"
    USES_BACKEND = "uses_backend"
    AUTHORED_BY = "authored_by"
    LICENSED_UNDER = "licensed_under"


DEFAULT_MAX_ARTIFACT_BYTES = 64 * 1024 * 1024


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
    """Mutable graph registry publishing shared immutable revision snapshots."""

    def __init__(self) -> None:
        self._nodes: dict[str, GraphNode] = {}
        self._edges: set[GraphEdge] = set()
        self._revision = 0
        self._snapshot_cache: GraphSnapshot | None = None
        self._lock = RLock()

    @property
    def nodes(self) -> Mapping[str, GraphNode]:
        with self._lock:
            return MappingProxyType(dict(self._nodes))

    @property
    def edges(self) -> tuple[GraphEdge, ...]:
        with self._lock:
            return tuple(sorted(self._edges, key=lambda e: (e.source, e.target, e.relation.value)))

    @property
    def revision(self) -> int:
        with self._lock:
            return self._revision

    def _changed(self) -> None:
        self._revision += 1
        self._snapshot_cache = None

    def add_node(self, node: GraphNode) -> GraphNode:
        with self._lock:
            existing = self._nodes.get(node.node_id)
            if existing is not None and existing != node:
                raise GraphError(f"node identity collision: {node.node_id}")
            if existing is None:
                self._nodes[node.node_id] = node
                self._changed()
            return node

    def add_edge(self, edge: GraphEdge) -> GraphEdge:
        with self._lock:
            if edge.source not in self._nodes:
                raise MissingNodeError(f"edge source missing: {edge.source}")
            if edge.target not in self._nodes:
                raise MissingNodeError(f"edge target missing: {edge.target}")
            target = self._nodes[edge.target]
            if edge.constraint and target.version != edge.constraint:
                raise VersionConflictError(
                    f"{target.name}: edge requires {edge.constraint}, graph points to {target.version}"
                )
            if edge not in self._edges:
                self._edges.add(edge)
                self._changed()
            return edge

    def connect(
        self, source: GraphNode, target: GraphNode,
        relation: Relation | str = Relation.REQUIRES, *,
        constraint: str | None = None,
    ) -> GraphEdge:
        return self.add_edge(GraphEdge(source.node_id, target.node_id, Relation(relation), constraint))

    def snapshot(self) -> "GraphSnapshot":
        with self._lock:
            if self._snapshot_cache is not None:
                return self._snapshot_cache
            nodes = MappingProxyType(dict(self._nodes))
            edges = tuple(sorted(self._edges, key=lambda e: (e.source, e.target, e.relation.value)))
            outgoing: dict[str, list[GraphEdge]] = {}
            for edge in edges:
                if edge.relation in RESOLUTION_RELATIONS:
                    outgoing.setdefault(edge.source, []).append(edge)
            for source, source_edges in outgoing.items():
                source_edges.sort(key=lambda e: (
                    nodes[e.target].name, nodes[e.target].version, e.target, e.relation.value
                ))
            frozen_outgoing = MappingProxyType({k: tuple(v) for k, v in outgoing.items()})
            payload = {
                "revision": self._revision,
                "nodes": [(n.node_id, n.content_hash, n.version, n.abi, n.trust, n.metadata)
                          for n in sorted(nodes.values(), key=lambda item: item.node_id)],
                "edges": [(e.source, e.target, e.relation.value, e.constraint) for e in edges],
            }
            digest = hashlib.sha256(_canonical(payload).encode()).hexdigest()
            self._snapshot_cache = GraphSnapshot(
                revision=self._revision, snapshot_hash=digest, nodes=nodes,
                edges=edges, outgoing=frozen_outgoing,
            )
            return self._snapshot_cache

    def resolve(self, root_id: str) -> "ExecutionPlan":
        snapshot = self.snapshot()
        return self._resolve_snapshot(root_id, snapshot.nodes, snapshot.edges,
                                      snapshot=snapshot, outgoing=snapshot.outgoing)

    @staticmethod
    def _resolve_snapshot(
        root_id: str, all_nodes: Mapping[str, GraphNode], all_edges: tuple[GraphEdge, ...],
        ancestry: tuple[str, ...] = (), *, snapshot: "GraphSnapshot | None" = None,
        outgoing: Mapping[str, tuple[GraphEdge, ...]] | None = None,
    ) -> "ExecutionPlan":
        if root_id not in all_nodes:
            raise MissingNodeError(f"root node missing: {root_id}")
        if root_id in ancestry:
            cycle = ancestry + (root_id,)
            labels = " -> ".join(all_nodes[x].name for x in cycle)
            raise DependencyCycleError(f"dependency cycle: {labels}")

        if outgoing is None:
            indexed: dict[str, list[GraphEdge]] = {}
            for edge in all_edges:
                if edge.relation in RESOLUTION_RELATIONS:
                    indexed.setdefault(edge.source, []).append(edge)
            for source_edges in indexed.values():
                source_edges.sort(key=lambda e: (
                    all_nodes[e.target].name, all_nodes[e.target].version, e.target, e.relation.value
                ))
            outgoing = {key: tuple(value) for key, value in indexed.items()}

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
        relevant_edges = tuple(sorted(
            (edge for source in resolved for edge in outgoing.get(source, ())),
            key=lambda edge: (edge.source, edge.target, edge.relation.value, edge.constraint or ""),
        ))
        plan_payload = {
            "root": root_id,
            "nodes": [(n.node_id, n.content_hash, n.version, n.abi, n.trust, n.metadata)
                      for n in (resolved[x] for x in ordered)],
            "edges": [(e.source, e.target, e.relation.value, e.constraint)
                      for e in relevant_edges
                      if e.target in resolved or e.relation == Relation.LOADS],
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
            graph_nodes=all_nodes, graph_edges=all_edges,
            graph_snapshot=snapshot,
        )


@dataclass(frozen=True, slots=True)
class GraphSnapshot:
    """Shared immutable registry revision retained by all plans using it."""
    revision: int
    snapshot_hash: str
    nodes: Mapping[str, GraphNode] = field(repr=False, compare=False)
    edges: tuple[GraphEdge, ...] = field(repr=False, compare=False)
    outgoing: Mapping[str, tuple[GraphEdge, ...]] = field(repr=False, compare=False)


@dataclass(frozen=True, slots=True)
class DeferredDependency:
    edge: GraphEdge
    ancestry: tuple[str, ...]


class GraphRootLease(Protocol):
    """Process-lifetime retention handle for an immutable graph root."""

    def close(self) -> None:
        """Release the root lease; repeated close calls should be harmless."""


class GraphMetadataProvider(Protocol):
    """Storage-independent contract used by GraphRuntime for lazy expansion.

    Implementations must keep the metadata addressed by an ExecutionPlan
    immutable for the lifetime of an acquired lease. This is a software
    lifecycle contract, not a process or kernel isolation boundary.
    """

    def acquire_lease(self) -> GraphRootLease:
        """Retain the plan's immutable metadata root for a runtime lifetime."""

    def resolve_deferred(
        self, node_id: str, dependencies: tuple[DeferredDependency, ...]
    ) -> list["ExecutionPlan"]:
        """Resolve the declared deferred dependency paths."""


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
    graph_snapshot: GraphSnapshot | None = field(default=None, repr=False, compare=False)
    metadata_provider: GraphMetadataProvider | None = field(default=None, repr=False, compare=False)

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
            node_id, self.graph_nodes, self.graph_edges, dependency.ancestry,
            snapshot=self.graph_snapshot,
            outgoing=self.graph_snapshot.outgoing if self.graph_snapshot else None,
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
        self._closed = False
        self._lease = None
        provider = plan.metadata_provider
        acquire_lease = getattr(provider, "acquire_lease", None)
        if callable(acquire_lease):
            self._lease = acquire_lease()
        self._implementations: dict[str, Callable[..., Any]] = {}
        self._active_nodes: dict[str, GraphNode] = dict(plan.node_index)
        self._deferred_dependencies: dict[str, tuple[DeferredDependency, ...]] = dict(plan.deferred_dependencies)
        self._expansion_hashes: list[str] = []
        self._lazy_loaders: dict[str, tuple[BoundedBlobReader, Callable[[bytes], Callable[..., Any]], int]] = {}
        self._load_counts: dict[str, int] = {}
        self._handles: dict[str, NodeHandle] = {}
        self._tokens: dict[str, object] = {}
        self._lock = RLock()

    def _ensure_open(self) -> None:
        if self._closed:
            raise GraphError("graph runtime is closed")

    def close(self) -> None:
        """Release runtime resources and its catalog lease; safe to repeat."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._implementations.clear()
            self._lazy_loaders.clear()
            self._handles.clear()
            self._tokens.clear()
            if self._lease is not None:
                self._lease.close()
                self._lease = None

    def __enter__(self) -> "GraphRuntime":
        with self._lock:
            self._ensure_open()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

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
            self._ensure_open()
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
        self, node_id: str, cas_store: BoundedBlobReader,
        factory: Callable[[bytes], Callable[..., Any]], *,
        rights: frozenset[str] = frozenset({"call"}),
        max_artifact_bytes: int = DEFAULT_MAX_ARTIFACT_BYTES,
    ) -> NodeHandle:
        """Register a CAS-backed provider; fetch, hash-check and build on first call.

        The factory is an application-controlled adapter. This method does not
        execute arbitrary artifact bytes or provide a sandbox.
        """
        rights = self._validate_rights(rights)
        if not callable(factory):
            raise TypeError("factory must be callable")
        if (isinstance(max_artifact_bytes, bool) or not isinstance(max_artifact_bytes, int)
                or max_artifact_bytes < 0):
            raise ValueError("max_artifact_bytes must be a non-negative integer")
        with self._lock:
            self._ensure_open()
            if node_id not in self._active_nodes and node_id not in self._deferred_dependencies:
                raise MissingNodeError(f"node is not active or declared for lazy expansion: {node_id}")
            self._implementations.pop(node_id, None)
            self._load_counts[node_id] = 0
            self._lazy_loaders[node_id] = (cas_store, factory, max_artifact_bytes)
            return self._issue_handle(node_id, rights)

    def is_loaded(self, node_id: str) -> bool:
        with self._lock:
            return node_id in self._implementations

    def load_count(self, node_id: str) -> int:
        with self._lock:
            return self._load_counts.get(node_id, 0)

    @property
    def active_node_ids(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(sorted(self._active_nodes))

    @property
    def loaded_node_ids(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(sorted(
                node_id for node_id in self._active_nodes
                if node_id in self._implementations
            ))

    def _expand_node(self, node_id: str) -> None:
        if node_id in self._active_nodes:
            return
        dependencies = self._deferred_dependencies.get(node_id)
        if not dependencies:
            raise MissingNodeError(f"node is not active or declared for lazy expansion: {node_id}")

        snapshot = self.plan.graph_snapshot
        if self.plan.metadata_provider is not None:
            expansions = self.plan.metadata_provider.resolve_deferred(node_id, dependencies)
        else:
            expansions = [ApplicationGraph._resolve_snapshot(
                node_id, self.plan.graph_nodes, self.plan.graph_edges, dependency.ancestry,
                snapshot=snapshot, outgoing=snapshot.outgoing if snapshot else None,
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
            cas_store, factory, max_artifact_bytes = provider
            self._expand_node(node_id)
            node = self._active_nodes[node_id]
            bounded_reader = getattr(cas_store, "get_bounded", None)
            if not callable(bounded_reader):
                raise GraphError("CAS provider does not implement bounded get_bounded()")
            try:
                artifact = bounded_reader(node.content_hash, max_artifact_bytes)
            except (OSError, ValueError) as exc:
                raise GraphError(f"CAS artifact rejected: {exc}") from exc
            if artifact is None:
                raise MissingNodeError(f"CAS artifact missing for {node_id}")
            if not isinstance(artifact, bytes):
                raise GraphError("CAS artifact must be bytes")
            if len(artifact) > max_artifact_bytes:
                raise GraphError("CAS artifact exceeds configured maximum size")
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
        # Keep the lease alive for the full duration of the call. close() takes
        # this same lock and therefore waits for in-flight calls to finish.
        with self._lock:
            self._ensure_open()
            if self._tokens.get(handle.node_id) is not handle._token:
                raise CapabilityError("unknown, stale, or forged node handle")
            implementation = self._resolve_implementation(handle.node_id)
            return implementation(*args, **kwargs)

    def handle(self, node_id: str) -> NodeHandle:
        with self._lock:
            self._ensure_open()
            try:
                return self._handles[node_id]
            except KeyError as exc:
                raise MissingNodeError(f"node has no runtime binding: {node_id}") from exc


__all__ = [
    "NodeKind", "Relation", "GraphError", "MissingNodeError",
    "DependencyCycleError", "VersionConflictError", "CapabilityError",
    "GraphNode", "GraphEdge", "GraphSnapshot", "ApplicationGraph", "DeferredDependency", "ExecutionPlan",
    "NodeHandle", "GraphRuntime", "GraphRootLease", "GraphMetadataProvider",
    "DEFAULT_MAX_ARTIFACT_BYTES",
]
