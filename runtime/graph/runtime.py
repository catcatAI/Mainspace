"""Graph-native in-process execution runtime and capability handles."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from threading import RLock
from typing import Any, Callable

from runtime.storage_contracts import BoundedBlobReader
from .model import (
    DEFAULT_MAX_ARTIFACT_BYTES, CapabilityError, DeferredDependency,
    GraphError, GraphNode, MissingNodeError, NodeKind, VersionConflictError,
    _canonical,
)
from .plan import ExecutionPlan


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
            # Resolve against the pinned source graph only when no metadata
            # provider owns deferred expansion. Keep this import lazy to avoid
            # a runtime/resolver package cycle.
            from .application_graph import ApplicationGraph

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

__all__ = ["NodeHandle", "GraphRuntime"]
