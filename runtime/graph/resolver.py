"""Deterministic graph dependency resolver and immutable plan builder."""
from __future__ import annotations

import hashlib
from types import MappingProxyType
from typing import Mapping

from .model import (
    DeferredDependency, DependencyCycleError, GraphEdge, GraphNode,
    GraphSnapshot, MissingNodeError, NodeKind, Relation, RESOLUTION_RELATIONS,
    VersionConflictError, _canonical,
)
from .plan import ExecutionPlan


def resolve_snapshot(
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

__all__ = ["resolve_snapshot"]
