import hashlib

import runtime.graph as graph_module
from runtime.application_registry import (
    ApplicationRegistry,
    _serialize_snapshot,
)
from runtime.graph import ApplicationGraph, GraphNode, NodeKind, Relation
from runtime.graph_store import (
    _canonical_bytes,
    _edge_to_dict,
    _node_to_dict,
    _shard_key,
)
from runtime.graph_supervisor import GraphApplicationSupervisor
from runtime.supervisor import Supervisor as OSSupervisor


def _golden_graph():
    app = GraphNode.create(
        NodeKind.APPLICATION,
        "golden.app",
        "1.0",
        content_hash="1" * 64,
        trust="trusted",
    )
    library = GraphNode.create(
        NodeKind.LIBRARY,
        "golden.lib",
        "2.0",
        content_hash="2" * 64,
        abi="mainspace/2",
        trust="verified",
    )
    graph = ApplicationGraph()
    graph.add_node(app)
    graph.add_node(library)
    graph.connect(app, library, Relation.REQUIRES, constraint="2.0")
    return graph, app, library


def test_graph_public_export_manifest_and_supervisor_paths_are_stable():
    assert graph_module.__all__ == [
        "NodeKind", "Relation", "GraphError", "MissingNodeError",
        "DependencyCycleError", "VersionConflictError", "CapabilityError",
        "GraphNode", "GraphEdge", "GraphSnapshot", "ApplicationGraph",
        "DeferredDependency", "ExecutionPlan", "NodeHandle", "GraphRuntime",
        "GraphRootLease", "GraphMetadataProvider", "DEFAULT_MAX_ARTIFACT_BYTES",
    ]
    assert OSSupervisor is not GraphApplicationSupervisor


def test_graph_node_identity_and_execution_plan_hash_golden_vectors():
    graph, app, library = _golden_graph()
    assert app.node_id == (
        "node:276d51ee79eb67475d1dc05f180e3c3508b1ddcc66344b0408f605e093c920d3"
    )
    assert library.node_id == (
        "node:cebc2a37833335b1525d2de3801c537aa5a95567961265eadca263c60ab368ef"
    )
    assert graph.resolve(app.node_id).plan_hash == (
        "46a34a25925309e46a80469e56af53425830c0b975b97e17b8f6f133125b12f4"
    )


def test_graph_catalog_v1_shard_and_root_hashes_are_golden():
    graph, app, library = _golden_graph()
    snapshot = graph.snapshot()
    grouped = {}
    for node in snapshot.nodes.values():
        key = _shard_key(node.node_id)
        grouped.setdefault(key, {"nodes": [], "outgoing": {}})
        grouped[key]["nodes"].append(_node_to_dict(node))
    for edge in snapshot.edges:
        key = _shard_key(edge.source)
        grouped.setdefault(key, {"nodes": [], "outgoing": {}})
        grouped[key]["outgoing"].setdefault(edge.source, []).append(_edge_to_dict(edge))

    shard_digests = {}
    expected_shards = {
        "5a": "e952f5fc295d4084a1353902229329bfa8614d8695dcd582a2ea7341f6fbc9e5",
        "c8": "271d13449909c74a44a5ae9ed3401c94a25ed75639ff8451d8bbfa7937b04bc2",
    }
    for key, payload in sorted(grouped.items()):
        payload["nodes"].sort(key=lambda item: item["node_id"])
        for edges in payload["outgoing"].values():
            edges.sort(key=lambda item: (item["target"], item["relation"], item["constraint"] or ""))
        encoded = _canonical_bytes(payload)
        shard_digests[key] = hashlib.sha256(encoded).hexdigest()
        assert shard_digests[key] == expected_shards[key]

    root = {
        "format": "mainspace.graph-catalog/1",
        "revision": snapshot.revision,
        "graph_hash": snapshot.snapshot_hash,
        "shards": shard_digests,
    }
    root_bytes = _canonical_bytes(root)
    assert root_bytes.decode("utf-8") == (
        '{"format":"mainspace.graph-catalog/1",'
        '"graph_hash":"af8eaf896392d598a8aaa273d6d0059c175f121e81db74905dfe2ed0b844c011",'
        '"revision":3,"shards":{'
        '"5a":"e952f5fc295d4084a1353902229329bfa8614d8695dcd582a2ea7341f6fbc9e5",'
        '"c8":"271d13449909c74a44a5ae9ed3401c94a25ed75639ff8451d8bbfa7937b04bc2"}}'
    )
    assert hashlib.sha256(root_bytes).hexdigest() == (
        "a14e3d1b58a1c00dee68841a4815fe805a39cea290d3ef0e99990548dcf35b0e"
    )


def test_application_registry_v1_v2_snapshot_bytes_and_digest_are_golden():
    assert ApplicationRegistry.FORMAT == "mainspace.application-registry/2"
    assert ApplicationRegistry.LEGACY_FORMAT == "mainspace.application-registry/1"
    snapshot = {
        "format": ApplicationRegistry.FORMAT,
        "revision": 3,
        "applications": {
            "golden.app": {
                "active_version": "2.0",
                "previous_active_version": "1.0",
                "versions": {
                    "1.0": {
                        "catalog_hash": "a" * 64,
                        "root_node_id": "node:276d51ee79eb67475d1dc05f180e3c3508b1ddcc66344b0408f605e093c920d3",
                        "plan_hash": "b" * 64,
                        "registered_at": 1.0,
                    },
                    "2.0": {
                        "catalog_hash": "c" * 64,
                        "root_node_id": "node:276d51ee79eb67475d1dc05f180e3c3508b1ddcc66344b0408f605e093c920d3",
                        "plan_hash": "d" * 64,
                        "registered_at": 2.0,
                    },
                },
            },
        },
    }
    encoded = _serialize_snapshot(snapshot)
    assert encoded.decode("utf-8") == (
        '{"applications":{"golden.app":{"active_version":"2.0",'
        '"previous_active_version":"1.0","versions":{"1.0":{"catalog_hash":"'
        + "a" * 64
        + '","plan_hash":"'
        + "b" * 64
        + '","registered_at":1.0,"root_node_id":"node:276d51ee79eb67475d1dc05f180e3c3508b1ddcc66344b0408f605e093c920d3"},'
        '"2.0":{"catalog_hash":"'
        + "c" * 64
        + '","plan_hash":"'
        + "d" * 64
        + '","registered_at":2.0,"root_node_id":"node:276d51ee79eb67475d1dc05f180e3c3508b1ddcc66344b0408f605e093c920d3"}}}},'
        '"format":"mainspace.application-registry/2","revision":3}'
    )
    assert hashlib.sha256(encoded).hexdigest() == (
        "b69d38f8f81c016895326ed1128f9ef45ba3fc0aa253c4a2e0e7eb00a40b6e5e"
    )
