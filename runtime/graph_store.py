"""Persistent, sharded graph metadata catalog backed by CAS.

This layer stores graph descriptors separately from executable artifacts.
The root catalog is small; node descriptors and outgoing edges are fetched
from content-addressed shards on demand. It is a storage primitive, not yet
a replacement for ApplicationGraph's in-memory resolver.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from threading import RLock
from typing import Any
from types import MappingProxyType

from runtime.cas import CASRootLease, CASStore
from runtime.graph_codec import canonical_json
from runtime.graph import (
    ApplicationGraph, DependencyCycleError, DeferredDependency, ExecutionPlan,
    GraphEdge, GraphError, GraphMetadataProvider, GraphNode, MissingNodeError, NodeKind, Relation,
    RESOLUTION_RELATIONS, VersionConflictError,
)


def _canonical_bytes(value: Any) -> bytes:
    return canonical_json(value).encode("utf-8")


def _shard_key(node_id: str) -> str:
    return hashlib.sha256(node_id.encode("utf-8")).hexdigest()[:2]


def _valid_node_id(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"node:[0-9a-f]{64}", value) is not None


def _validate_catalog_root(root: Any) -> tuple[int, str, Mapping[str, str]]:
    if not isinstance(root, dict) or root.get("format") != "mainspace.graph-catalog/1":
        raise GraphError("unsupported or malformed graph catalog root")
    revision = root.get("revision")
    graph_hash = root.get("graph_hash")
    shards = root.get("shards")
    if isinstance(revision, bool) or not isinstance(revision, int) or revision < 0:
        raise GraphError("invalid graph catalog revision")
    if not isinstance(graph_hash, str) or re.fullmatch(r"[0-9a-f]{64}", graph_hash) is None:
        raise GraphError("invalid graph catalog hash")
    if not isinstance(shards, dict) or any(
        not isinstance(key, str) or re.fullmatch(r"[0-9a-f]{2}", key) is None
        or not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None
        for key, digest in shards.items()
    ):
        raise GraphError("invalid graph catalog shard index")
    return revision, graph_hash, MappingProxyType(dict(shards))


def _validate_shard(key: str, shard: Any) -> dict[str, Any]:
    if not isinstance(key, str) or re.fullmatch(r"[0-9a-f]{2}", key) is None:
        raise GraphError("invalid graph shard key")
    if not isinstance(shard, dict) or not isinstance(shard.get("nodes"), list) or not isinstance(shard.get("outgoing"), dict):
        raise GraphError("malformed graph shard")
    node_ids: set[str] = set()
    for item in shard["nodes"]:
        if not isinstance(item, dict):
            raise GraphError("malformed graph node descriptor")
        try:
            node = _node_from_dict(item)
        except (KeyError, TypeError, ValueError) as exc:
            raise GraphError("malformed graph node descriptor") from exc
        if _shard_key(node.node_id) != key or node.node_id in node_ids:
            raise GraphError("graph node is in the wrong shard or duplicated")
        node_ids.add(node.node_id)
    for source, edges in shard["outgoing"].items():
        if not _valid_node_id(source) or _shard_key(source) != key or source not in node_ids:
            raise GraphError("graph shard outgoing source is not owned by this shard")
        if not isinstance(edges, list):
            raise GraphError("graph shard outgoing edges must be a list")
        for edge in edges:
            if not isinstance(edge, dict) or edge.get("source") != source or not _valid_node_id(edge.get("target")):
                raise GraphError("malformed graph edge identity")
            try:
                Relation(edge.get("relation"))
            except (TypeError, ValueError) as exc:
                raise GraphError("invalid graph edge relation") from exc
            constraint = edge.get("constraint")
            if constraint is not None and not isinstance(constraint, str):
                raise GraphError("invalid graph edge constraint")
    return shard


def _node_to_dict(node: GraphNode) -> dict[str, Any]:
    return {
        "node_id": node.node_id, "kind": node.kind.value, "name": node.name,
        "version": node.version, "content_hash": node.content_hash,
        "abi": node.abi, "trust": node.trust, "metadata": list(node.metadata),
    }


def _node_from_dict(data: dict[str, Any]) -> GraphNode:
    node = GraphNode(
        node_id=data["node_id"], kind=NodeKind(data["kind"]), name=data["name"],
        version=data["version"], content_hash=data["content_hash"],
        abi=data["abi"], trust=data["trust"],
        metadata=tuple((str(k), str(v)) for k, v in data["metadata"]),
    )
    # Verify that the stable identity is internally consistent.
    expected = GraphNode.create(
        node.kind, node.name, node.version, content_hash=node.content_hash,
        abi=node.abi, trust=node.trust, metadata=dict(node.metadata),
    )
    if expected.node_id != node.node_id:
        raise GraphError("catalog node identity mismatch")
    return node


def _edge_to_dict(edge: GraphEdge) -> dict[str, Any]:
    return {"source": edge.source, "target": edge.target,
            "relation": edge.relation.value, "constraint": edge.constraint}


@dataclass
class CASGraphCatalog(GraphMetadataProvider):
    """Read-only view of one immutable CAS-published graph revision."""

    store: CASStore
    catalog_hash: str
    revision: int
    graph_hash: str
    shards: Any
    _cache: dict[str, dict[str, Any]] = field(default_factory=dict, repr=False)
    _lock: RLock = field(default_factory=RLock, repr=False)
    shard_read_count: int = 0
    _publication_lease: CASRootLease | None = field(default=None, repr=False, compare=False)

    @classmethod
    def publish(cls, graph: ApplicationGraph, store: CASStore) -> "CASGraphCatalog":
        """Publish an immutable catalog and retain it until ownership is handed off.

        The returned object owns a temporary publication lease. Callers should
        keep it alive until a Registry snapshot or another durable root has
        taken ownership, then call close() (or use it as a context manager).
        """
        with store.write_transaction():
            catalog = cls._publish_locked(graph, store)
            # Acquire the root lease before the shared GC write barrier exits.
            catalog._publication_lease = store.acquire_root_lease(catalog.catalog_hash)
            return catalog

    @classmethod
    def _publish_locked(cls, graph: ApplicationGraph, store: CASStore) -> "CASGraphCatalog":
        snapshot = graph.snapshot()
        grouped: dict[str, dict[str, Any]] = {}
        for node in snapshot.nodes.values():
            key = _shard_key(node.node_id)
            grouped.setdefault(key, {"nodes": [], "outgoing": {}})
            grouped[key]["nodes"].append(_node_to_dict(node))
        for edge in snapshot.edges:
            key = _shard_key(edge.source)
            grouped.setdefault(key, {"nodes": [], "outgoing": {}})
            grouped[key]["outgoing"].setdefault(edge.source, []).append(_edge_to_dict(edge))

        shard_hashes: dict[str, str] = {}
        for key, payload in sorted(grouped.items()):
            payload["nodes"].sort(key=lambda item: item["node_id"])
            for edges in payload["outgoing"].values():
                edges.sort(key=lambda item: (item["target"], item["relation"], item["constraint"] or ""))
            shard_hashes[key] = store.put_blob(_canonical_bytes(payload))

        root = {
            "format": "mainspace.graph-catalog/1",
            "revision": snapshot.revision,
            "graph_hash": snapshot.snapshot_hash,
            "shards": shard_hashes,
        }
        catalog_hash = store.put_blob(_canonical_bytes(root))
        return cls(store, catalog_hash, snapshot.revision,
                   snapshot.snapshot_hash, MappingProxyType(dict(shard_hashes)))

    @property
    def publication_lease_active(self) -> bool:
        with self._lock:
            return self._publication_lease is not None and not self._publication_lease.closed

    def close(self) -> None:
        """Release only this catalog object's publication lease, if any.

        Runtime leases acquired independently by GraphRuntime are not owned by
        this object and are never released here.
        """
        with self._lock:
            lease = self._publication_lease
            self._publication_lease = None
        if lease is not None:
            lease.close()

    def __enter__(self) -> "CASGraphCatalog":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    @classmethod
    def open(cls, store: CASStore, catalog_hash: str) -> "CASGraphCatalog":
        raw = store.get_blob(catalog_hash)
        if raw is None or hashlib.sha256(raw).hexdigest() != catalog_hash:
            raise GraphError("graph catalog missing or hash mismatch")
        try:
            root = json.loads(raw)
            revision, graph_hash, shards = _validate_catalog_root(root)
            return cls(store, catalog_hash, revision, graph_hash, shards)
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise GraphError("malformed graph catalog") from exc

    def _load_shard(self, key: str) -> dict[str, Any]:
        with self._lock:
            if key in self._cache:
                return self._cache[key]
            digest = self.shards.get(key)
            if digest is None:
                return {"nodes": [], "outgoing": {}}
            raw = self.store.get_blob(digest)
            if raw is None or hashlib.sha256(raw).hexdigest() != digest:
                raise GraphError(f"graph shard missing or hash mismatch: {key}")
            try:
                shard = _validate_shard(key, json.loads(raw))
                self._cache[key] = shard
                self.shard_read_count += 1
                return shard
            except (KeyError, TypeError, ValueError, AttributeError) as exc:
                raise GraphError("malformed graph shard") from exc

    @property
    def loaded_shards(self) -> frozenset[str]:
        with self._lock:
            return frozenset(self._cache)

    def node(self, node_id: str) -> GraphNode:
        shard = self._load_shard(_shard_key(node_id))
        for item in shard["nodes"]:
            if item.get("node_id") == node_id:
                return _node_from_dict(item)
        raise GraphError(f"node not found in graph catalog: {node_id}")

    def outgoing(self, node_id: str) -> tuple[GraphEdge, ...]:
        shard = self._load_shard(_shard_key(node_id))
        items = shard["outgoing"].get(node_id, [])
        edges = tuple(GraphEdge(
            source=item["source"], target=item["target"],
            relation=Relation(item["relation"]), constraint=item.get("constraint"),
        ) for item in items)
        return edges

    def resolve(self, root_id: str, *, _ancestry: tuple[str, ...] = ()) -> ExecutionPlan:
        """Resolve an immutable plan by fetching only reached metadata shards.

        LOADS targets are identity-pinned but their outgoing edges remain
        deferred. The plan retains this immutable catalog as its metadata source.
        """
        nodes: dict[str, GraphNode] = {}
        adjacency: dict[str, tuple[GraphEdge, ...]] = {}
        ordered: list[str] = []
        active: list[str] = list(_ancestry)
        visited: set[str] = set()
        selected: dict[tuple[NodeKind, str], GraphNode] = {}
        deferred: dict[str, list[DeferredDependency]] = {}

        def get_node(node_id: str) -> GraphNode:
            if node_id not in nodes:
                try:
                    nodes[node_id] = self.node(node_id)
                except GraphError as exc:
                    raise MissingNodeError(f"missing graph node: {node_id}") from exc
            return nodes[node_id]

        def get_edges(node_id: str) -> tuple[GraphEdge, ...]:
            if node_id not in adjacency:
                adjacency[node_id] = tuple(
                    edge for edge in self.outgoing(node_id)
                    if edge.relation in RESOLUTION_RELATIONS
                )
            return adjacency[node_id]

        for ancestor_id in _ancestry:
            get_node(ancestor_id)

        def visit(node_id: str) -> None:
            if node_id in active:
                cycle = active[active.index(node_id):] + [node_id]
                labels = " -> ".join(get_node(item).name for item in cycle)
                raise DependencyCycleError(f"dependency cycle: {labels}")
            if node_id in visited:
                return
            node = get_node(node_id)
            key = (node.kind, node.name)
            previous = selected.get(key)
            if previous is not None and previous.node_id != node.node_id:
                raise VersionConflictError(
                    f"conflicting versions for {node.name}: {previous.version} and {node.version}"
                )
            selected[key] = node
            active.append(node_id)
            for edge in get_edges(node_id):
                target = get_node(edge.target)
                if edge.constraint and target.version != edge.constraint:
                    raise VersionConflictError(
                        f"{target.name}: expected {edge.constraint}, got {target.version}"
                    )
                if edge.relation == Relation.LOADS:
                    deferred.setdefault(edge.target, []).append(
                        DeferredDependency(edge=edge, ancestry=tuple(active))
                    )
                else:
                    visit(edge.target)
            active.pop()
            visited.add(node_id)
            ordered.append(node_id)

        visit(root_id)
        deferred_map = {
            node_id: tuple(sorted(deps, key=lambda item: (item.edge.source, item.edge.target)))
            for node_id, deps in deferred.items()
        }
        active_nodes = {node_id: nodes[node_id] for node_id in ordered}
        relevant_edges = tuple(sorted(
            (edge for source in ordered for edge in adjacency.get(source, ())),
            key=lambda edge: (edge.source, edge.target, edge.relation.value, edge.constraint or ""),
        ))
        payload = {
            "root": root_id,
            "nodes": [(n.node_id, n.content_hash, n.version, n.abi, n.trust, n.metadata)
                      for n in (active_nodes[item] for item in ordered)],
            "edges": [(e.source, e.target, e.relation.value, e.constraint)
                      for e in relevant_edges
                      if e.target in active_nodes or e.relation == Relation.LOADS],
            "deferred_targets": [(node_id, nodes[node_id].node_id,
                                  nodes[node_id].content_hash, nodes[node_id].version,
                                  nodes[node_id].abi, nodes[node_id].trust,
                                  nodes[node_id].metadata)
                                 for node_id in sorted(deferred_map)],
        }
        plan_hash = hashlib.sha256(canonical_json(payload).encode()).hexdigest()
        return ExecutionPlan(
            root_id=root_id, ordered_node_ids=tuple(ordered),
            node_index=MappingProxyType(active_nodes), plan_hash=plan_hash,
            deferred_dependencies=MappingProxyType(deferred_map),
            graph_nodes=MappingProxyType(dict(nodes)), graph_edges=relevant_edges,
            graph_snapshot=None, metadata_provider=self,
        )

    def resolve_deferred(self, node_id: str, dependencies: tuple[DeferredDependency, ...]) -> list[ExecutionPlan]:
        """Expand one pinned deferred root for each declaring ancestry."""
        return [
            self.resolve(node_id, _ancestry=dependency.ancestry)
            for dependency in dependencies
        ]

    def acquire_lease(self):
        """Lease this immutable catalog root for a GraphRuntime lifetime."""
        return self.store.acquire_root_lease(self.catalog_hash)

    def resolve_metadata(self, root_id: str) -> tuple[dict[str, GraphNode], dict[str, tuple[GraphEdge, ...]]]:
        """Fetch only shards reached by hard dependencies and deferred targets.

        This returns metadata needed for a resolver walk; callers still perform
        policy/cycle/version validation before constructing an ExecutionPlan.
        """
        nodes: dict[str, GraphNode] = {}
        adjacency: dict[str, tuple[GraphEdge, ...]] = {}
        pending = [(root_id, True)]
        fetched: set[str] = set()
        expanded: set[str] = set()
        while pending:
            node_id, expand = pending.pop()
            if node_id not in fetched:
                nodes[node_id] = self.node(node_id)
                fetched.add(node_id)
            if not expand or node_id in expanded:
                continue
            expanded.add(node_id)
            edges = tuple(
                edge for edge in self.outgoing(node_id)
                if edge.relation in RESOLUTION_RELATIONS
            )
            adjacency[node_id] = edges
            for edge in edges:
                # A LOADS target's identity is pinned now, but its adjacency
                # shard is not fetched until a later activation request.
                pending.append((edge.target, edge.relation != Relation.LOADS))
        return nodes, adjacency


__all__ = ["CASGraphCatalog"]
