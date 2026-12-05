"""Mutable application graph registry and immutable snapshot publication."""
from __future__ import annotations

import hashlib
from threading import RLock
from types import MappingProxyType
from typing import Mapping

from .model import (
    GraphEdge, GraphError, GraphNode, GraphSnapshot, MissingNodeError,
    Relation, RESOLUTION_RELATIONS, VersionConflictError, _canonical,
)
from .plan import ExecutionPlan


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
        ancestry: tuple[str, ...] = (), *, snapshot: GraphSnapshot | None = None,
        outgoing: Mapping[str, tuple[GraphEdge, ...]] | None = None,
    ) -> ExecutionPlan:
        from .resolver import resolve_snapshot

        return resolve_snapshot(
            root_id, all_nodes, all_edges, ancestry,
            snapshot=snapshot, outgoing=outgoing,
        )

__all__ = ["ApplicationGraph"]
