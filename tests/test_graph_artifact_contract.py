import hashlib

import pytest

from runtime.graph import (
    ApplicationGraph,
    GraphError,
    GraphNode,
    GraphRuntime,
    NodeKind,
    Relation,
)


class MemoryBoundedReader:
    def __init__(self, payload):
        self.payload = payload
        self.requests = []

    def get_bounded(self, digest, max_bytes):
        self.requests.append((digest, max_bytes))
        return self.payload


def make_lazy_runtime(payload):
    digest = hashlib.sha256(payload).hexdigest()
    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "bounded-app", "1"))
    library = graph.add_node(GraphNode.create(
        NodeKind.LIBRARY, "bounded-lib", "1", content_hash=digest,
    ))
    graph.connect(app, library, Relation.LOADS)
    return GraphRuntime(graph.resolve(app.node_id)), library


def test_graph_runtime_passes_explicit_artifact_bound_to_provider():
    payload = b"small"
    runtime, library = make_lazy_runtime(payload)
    reader = MemoryBoundedReader(payload)
    factory_calls = []
    runtime.bind_lazy(
        library.node_id,
        reader,
        lambda raw: (factory_calls.append(raw) or (lambda: raw)),
        max_artifact_bytes=16,
    )
    assert runtime.call(runtime.handle(library.node_id)) == payload
    assert reader.requests == [(library.content_hash, 16)]
    assert factory_calls == [payload]


def test_graph_runtime_rejects_provider_result_over_configured_bound_before_factory():
    payload = b"larger-than-limit"
    runtime, library = make_lazy_runtime(payload)
    reader = MemoryBoundedReader(payload)
    factory_calls = []
    runtime.bind_lazy(
        library.node_id,
        reader,
        lambda raw: (factory_calls.append(raw) or (lambda: raw)),
        max_artifact_bytes=4,
    )
    with pytest.raises(GraphError, match="exceeds configured maximum"):
        runtime.call(runtime.handle(library.node_id))
    assert reader.requests == [(library.content_hash, 4)]
    assert factory_calls == []
    assert not runtime.is_loaded(library.node_id)


def test_graph_runtime_rejects_legacy_unbounded_provider():
    runtime, library = make_lazy_runtime(b"payload")
    runtime.bind_lazy(library.node_id, object(), lambda raw: (lambda: raw))
    with pytest.raises(GraphError, match="bounded get_bounded"):
        runtime.call(runtime.handle(library.node_id))


@pytest.mark.parametrize("limit", [-1, True, 1.5, "16"])
def test_graph_runtime_rejects_invalid_artifact_bounds(limit):
    runtime, library = make_lazy_runtime(b"x")
    with pytest.raises(ValueError, match="max_artifact_bytes"):
        runtime.bind_lazy(
            library.node_id,
            MemoryBoundedReader(b"x"),
            lambda raw: (lambda: raw),
            max_artifact_bytes=limit,
        )
