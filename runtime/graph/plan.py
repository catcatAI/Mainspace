"""Immutable graph execution-plan value and deferred expansion contract."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from .model import (
    DeferredDependency, GraphEdge, GraphMetadataProvider, GraphNode,
    GraphSnapshot, MissingNodeError, NodeKind, VersionConflictError,
)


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
        # Import the graph resolver lazily to keep the plan value module
        # independent from ApplicationGraph during package initialization.
        from .application_graph import ApplicationGraph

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

__all__ = ["ExecutionPlan"]
