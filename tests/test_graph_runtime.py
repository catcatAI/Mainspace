import pytest

from runtime.graph import (
    ApplicationGraph, DependencyCycleError, GraphNode, GraphRuntime,
    MissingNodeError, NodeKind, Relation, VersionConflictError, CapabilityError,
)


def node(name, version="1.0"):
    return GraphNode.create(NodeKind.LIBRARY, name, version)


def test_resolution_pins_transitive_nodes_and_stable_plan_hash():
    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "app", "1"))
    lib = graph.add_node(node("lib"))
    leaf = graph.add_node(node("leaf"))
    graph.connect(app, lib, Relation.REQUIRES, constraint="1.0")
    graph.connect(lib, leaf, Relation.USES)
    plan = graph.resolve(app.node_id)
    assert set(plan.ordered_node_ids) == {app.node_id, lib.node_id, leaf.node_id}
    assert graph.resolve(app.node_id).plan_hash == plan.plan_hash
    assert plan.node(lib.node_id).version == "1.0"


def test_missing_root_or_edge_endpoint_rejected():
    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "app", "1"))
    with pytest.raises(MissingNodeError):
        graph.resolve("node:missing")
    from runtime.graph import GraphEdge
    with pytest.raises(MissingNodeError):
        graph.add_edge(GraphEdge(app.node_id, "node:missing", Relation.REQUIRES))


def test_dependency_cycle_rejected():
    graph = ApplicationGraph()
    a, b = node("a"), node("b")
    graph.add_node(a); graph.add_node(b)
    graph.connect(a, b)
    graph.connect(b, a)
    with pytest.raises(DependencyCycleError):
        graph.resolve(a.node_id)


def test_version_conflict_rejected_for_same_logical_node():
    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "app", "1"))
    left, right = node("shared", "1.0"), node("shared", "2.0")
    graph.add_node(left); graph.add_node(right)
    graph.connect(app, left)
    graph.connect(app, right)
    with pytest.raises(VersionConflictError):
        graph.resolve(app.node_id)


def test_plan_does_not_resolve_unrelated_nodes():
    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "app", "1"))
    unrelated = graph.add_node(node("unrelated"))
    plan = graph.resolve(app.node_id)
    with pytest.raises(MissingNodeError):
        plan.node(unrelated.node_id)


def test_runtime_uses_pinned_handle_and_enforces_rights():
    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "app", "1"))
    lib = graph.add_node(node("lib"))
    graph.connect(app, lib)
    runtime = GraphRuntime(graph.resolve(app.node_id))
    handle = runtime.bind(lib.node_id, lambda x: x * 2)
    assert runtime.call(handle, 21) == 42
    from runtime.graph import NodeHandle
    forged = NodeHandle(handle.node_id, handle.rights)
    with pytest.raises(CapabilityError):
        runtime.call(forged, 21)
    denied = runtime.bind(lib.node_id, lambda: None, rights=frozenset({"read"}))
    with pytest.raises(CapabilityError):
        runtime.call(denied)
    with pytest.raises(CapabilityError):
        runtime.call(handle)


def test_unpinned_node_cannot_be_bound():
    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "app", "1"))
    lib = node("lib")
    runtime = GraphRuntime(graph.resolve(app.node_id))
    with pytest.raises(MissingNodeError):
        runtime.bind(lib.node_id, lambda: None)


def test_node_identity_and_plan_hash_pin_trust_metadata():
    graph = ApplicationGraph()
    trusted = GraphNode.create(NodeKind.LIBRARY, "lib", "1.0", trust="trusted")
    untrusted = GraphNode.create(NodeKind.LIBRARY, "lib", "1.0", trust="untrusted")
    assert trusted.content_hash == untrusted.content_hash
    assert trusted.node_id != untrusted.node_id
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "trust-app", "1"))
    graph.add_node(trusted); graph.connect(app, trusted)
    trusted_plan = graph.resolve(app.node_id)
    graph2 = ApplicationGraph()
    app2 = graph2.add_node(GraphNode.create(NodeKind.APPLICATION, "trust-app", "1"))
    graph2.add_node(untrusted); graph2.connect(app2, untrusted)
    assert graph2.resolve(app2.node_id).plan_hash != trusted_plan.plan_hash


def test_lazy_cas_binding_loads_once_on_first_call_and_verifies_hash(tmp_path):
    from runtime.cas import CASStore, sha256
    from runtime.graph import GraphError

    store = CASStore(tmp_path / "cas")
    artifact = b"approved implementation descriptor"
    digest = store.put_blob(artifact)
    assert digest == sha256(artifact)

    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "lazy-app", "1"))
    lib = graph.add_node(GraphNode.create(
        NodeKind.LIBRARY, "lazy-lib", "1", content_hash=digest,
    ))
    graph.connect(app, lib, Relation.LOADS)
    runtime = GraphRuntime(graph.resolve(app.node_id))
    factory_calls = []
    runtime.bind_lazy(lib.node_id, store, lambda payload: (
        factory_calls.append(payload) or (lambda value: value + 1)
    ))

    assert not runtime.is_loaded(lib.node_id)
    assert runtime.load_count(lib.node_id) == 0
    handle = runtime.handle(lib.node_id)
    assert runtime.call(handle, 41) == 42
    assert runtime.is_loaded(lib.node_id)
    assert runtime.load_count(lib.node_id) == 1
    assert runtime.call(handle, 1) == 2
    assert runtime.load_count(lib.node_id) == 1
    assert factory_calls == [artifact]

    # A later runtime must reject altered bytes before invoking its factory.
    store._blob_path(digest).write_bytes(b"tampered artifact")
    runtime2 = GraphRuntime(graph.resolve(app.node_id))
    factory2_calls = []
    runtime2.bind_lazy(lib.node_id, store, lambda payload: (
        factory2_calls.append(payload) or (lambda: None)
    ))
    with pytest.raises(GraphError, match="hash mismatch"):
        runtime2.call(runtime2.handle(lib.node_id))
    assert factory2_calls == []
    assert not runtime2.is_loaded(lib.node_id)


def test_lazy_binding_rejects_missing_cas_artifact(tmp_path):
    from runtime.cas import CASStore
    store = CASStore(tmp_path / "cas")
    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "missing-cas-app", "1"))
    lib = graph.add_node(GraphNode.create(
        NodeKind.LIBRARY, "missing-cas-lib", "1", content_hash="a" * 64,
    ))
    graph.connect(app, lib, Relation.LOADS)
    runtime = GraphRuntime(graph.resolve(app.node_id))
    runtime.bind_lazy(lib.node_id, store, lambda payload: (lambda: payload))
    with pytest.raises(MissingNodeError, match="CAS artifact missing"):
        runtime.call(runtime.handle(lib.node_id))


def test_two_applications_share_one_library_node():
    graph = ApplicationGraph()
    app_a = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "app-a", "1"))
    app_b = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "app-b", "1"))
    shared = graph.add_node(GraphNode.create(
        NodeKind.LIBRARY, "shared.math", "1.0",
        content_hash="1" * 64, trust="trusted",
    ))
    graph.connect(app_a, shared, Relation.REQUIRES, constraint="1.0")
    graph.connect(app_b, shared, Relation.REQUIRES, constraint="1.0")

    plan_a = graph.resolve(app_a.node_id)
    plan_b = graph.resolve(app_b.node_id)
    assert plan_a.node(shared.node_id) == plan_b.node(shared.node_id)
    assert shared.node_id in plan_a.ordered_node_ids
    assert shared.node_id in plan_b.ordered_node_ids


def test_new_graph_version_does_not_mutate_existing_execution_plan():
    graph_v1 = ApplicationGraph()
    app = graph_v1.add_node(GraphNode.create(NodeKind.APPLICATION, "versioned-app", "1"))
    lib_v1 = graph_v1.add_node(GraphNode.create(
        NodeKind.LIBRARY, "shared.math", "1.0",
        content_hash="1" * 64, trust="trusted",
    ))
    graph_v1.connect(app, lib_v1, Relation.REQUIRES, constraint="1.0")
    old_plan = graph_v1.resolve(app.node_id)
    old_runtime = GraphRuntime(old_plan)
    old_runtime.bind(lib_v1.node_id, lambda: "v1")

    graph_v2 = ApplicationGraph()
    graph_v2.add_node(app)
    lib_v2 = graph_v2.add_node(GraphNode.create(
        NodeKind.LIBRARY, "shared.math", "2.0",
        content_hash="2" * 64, trust="trusted",
    ))
    graph_v2.connect(app, lib_v2, Relation.REQUIRES, constraint="2.0")
    new_plan = graph_v2.resolve(app.node_id)
    new_runtime = GraphRuntime(new_plan)
    new_runtime.bind(lib_v2.node_id, lambda: "v2")

    assert old_plan.node(lib_v1.node_id).version == "1.0"
    assert new_plan.node(lib_v2.node_id).version == "2.0"
    with pytest.raises(MissingNodeError):
        new_plan.node(lib_v1.node_id)
    assert old_runtime.call(old_runtime.handle(lib_v1.node_id)) == "v1"
    assert new_runtime.call(new_runtime.handle(lib_v2.node_id)) == "v2"


def test_concurrent_first_calls_share_one_lazy_load(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Lock
    from time import sleep
    from runtime.cas import CASStore

    store = CASStore(tmp_path / "concurrent-cas")
    digest = store.put_blob(b"concurrent descriptor")
    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "concurrent-app", "1"))
    lib = graph.add_node(GraphNode.create(
        NodeKind.LIBRARY, "concurrent-lib", "1", content_hash=digest,
    ))
    graph.connect(app, lib, Relation.LOADS)
    runtime = GraphRuntime(graph.resolve(app.node_id))
    factory_calls = []
    calls_lock = Lock()

    def factory(payload):
        sleep(0.01)
        with calls_lock:
            factory_calls.append(payload)
        return lambda value: value * 2

    runtime.bind_lazy(lib.node_id, store, factory)
    handle = runtime.handle(lib.node_id)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda value: runtime.call(handle, value), range(8)))
    assert results == [value * 2 for value in range(8)]
    assert len(factory_calls) == 1
    assert runtime.load_count(lib.node_id) == 1


def test_plan_hash_pins_metadata_even_when_artifact_hash_is_same():
    artifact_hash = "a" * 64
    app = GraphNode.create(NodeKind.APPLICATION, "metadata-app", "1")
    lib_a = GraphNode.create(NodeKind.LIBRARY, "metadata-lib", "1",
                             content_hash=artifact_hash, metadata={"entry": "a"})
    lib_b = GraphNode.create(NodeKind.LIBRARY, "metadata-lib", "1",
                             content_hash=artifact_hash, metadata={"entry": "b"})
    graph_a = ApplicationGraph(); graph_a.add_node(app); graph_a.add_node(lib_a)
    graph_a.connect(app, lib_a)
    graph_b = ApplicationGraph(); graph_b.add_node(app); graph_b.add_node(lib_b)
    graph_b.connect(app, lib_b)
    assert lib_a.node_id == lib_b.node_id
    assert graph_a.resolve(app.node_id).plan_hash != graph_b.resolve(app.node_id).plan_hash


def test_load_edges_are_deferred_until_explicit_expansion():
    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "deferred-app", "1"))
    eager = graph.add_node(node("eager-lib"))
    lazy = graph.add_node(node("lazy-lib"))
    leaf = graph.add_node(node("lazy-leaf"))
    graph.connect(app, eager, Relation.REQUIRES)
    graph.connect(app, lazy, Relation.LOADS)
    graph.connect(lazy, leaf, Relation.USES)

    plan = graph.resolve(app.node_id)
    assert set(plan.ordered_node_ids) == {app.node_id, eager.node_id}
    assert lazy.node_id in plan.deferred_dependencies
    assert plan.declared_node(lazy.node_id) == lazy
    with pytest.raises(MissingNodeError):
        plan.node(lazy.node_id)

    expanded = plan.expand(lazy.node_id)
    assert set(expanded.ordered_node_ids) == {lazy.node_id, leaf.node_id}


def test_lazy_expansion_recursively_defers_nested_loads(tmp_path):
    from runtime.cas import CASStore

    store = CASStore(tmp_path / "nested-cas")
    blobs = {name: name.encode() for name in ("feature", "feature-leaf", "optional-leaf")}
    digests = {name: store.put_blob(blob) for name, blob in blobs.items()}

    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "nested-app", "1"))
    feature = graph.add_node(GraphNode.create(NodeKind.LIBRARY, "feature", "1", content_hash=digests["feature"]))
    leaf = graph.add_node(GraphNode.create(NodeKind.LIBRARY, "feature-leaf", "1", content_hash=digests["feature-leaf"]))
    optional = graph.add_node(GraphNode.create(NodeKind.LIBRARY, "optional-leaf", "1", content_hash=digests["optional-leaf"]))
    graph.connect(app, feature, Relation.LOADS)
    graph.connect(feature, leaf, Relation.REQUIRES)
    graph.connect(feature, optional, Relation.LOADS)

    runtime = GraphRuntime(graph.resolve(app.node_id))
    runtime.bind_lazy(feature.node_id, store, lambda data: (lambda: data))
    assert feature.node_id not in runtime.plan.node_index
    assert runtime.call(runtime.handle(feature.node_id)) == b"feature"
    assert leaf.node_id in runtime._active_nodes
    assert optional.node_id in runtime._deferred_dependencies
    assert optional.node_id not in runtime._active_nodes

    runtime.bind_lazy(optional.node_id, store, lambda data: (lambda: data))
    assert runtime.call(runtime.handle(optional.node_id)) == b"optional-leaf"


def test_lazy_expansion_detects_cycle_crossing_deferred_boundary():
    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "cycle-app", "1"))
    feature = graph.add_node(node("cycle-feature"))
    graph.connect(app, feature, Relation.LOADS)
    graph.connect(feature, app, Relation.REQUIRES)
    plan = graph.resolve(app.node_id)
    with pytest.raises(DependencyCycleError):
        plan.expand(feature.node_id)


def test_lazy_expansion_detects_version_conflict_with_active_plan():
    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "conflict-app", "1"))
    active = graph.add_node(node("shared", "1.0"))
    feature = graph.add_node(node("feature"))
    conflicting = graph.add_node(node("shared", "2.0"))
    graph.connect(app, active, Relation.REQUIRES)
    graph.connect(app, feature, Relation.LOADS)
    graph.connect(feature, conflicting, Relation.REQUIRES)
    runtime = GraphRuntime(graph.resolve(app.node_id))
    runtime.bind_lazy(feature.node_id, object(), lambda _: (lambda: None))
    with pytest.raises(VersionConflictError):
        runtime._expand_node(feature.node_id)


def test_deferred_target_content_and_edges_are_pinned_by_root_plan_hash():
    app = GraphNode.create(NodeKind.APPLICATION, "deferred-hash-app", "1")
    target_a = GraphNode.create(NodeKind.LIBRARY, "lazy-target", "1", content_hash="a" * 64)
    target_b = GraphNode.create(NodeKind.LIBRARY, "lazy-target", "1", content_hash="b" * 64)
    graph_a = ApplicationGraph(); graph_a.add_node(app); graph_a.add_node(target_a)
    graph_a.connect(app, target_a, Relation.LOADS)
    graph_b = ApplicationGraph(); graph_b.add_node(app); graph_b.add_node(target_b)
    graph_b.connect(app, target_b, Relation.LOADS)
    assert graph_a.resolve(app.node_id).plan_hash != graph_b.resolve(app.node_id).plan_hash


def test_execution_plans_share_one_immutable_registry_snapshot():
    graph = ApplicationGraph()
    app_a = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "snapshot-app-a", "1"))
    app_b = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "snapshot-app-b", "1"))
    shared = node("snapshot-shared")
    graph.add_node(shared)
    graph.connect(app_a, shared, Relation.REQUIRES)
    graph.connect(app_b, shared, Relation.REQUIRES)

    plan_a = graph.resolve(app_a.node_id)
    plan_b = graph.resolve(app_b.node_id)
    assert plan_a.graph_snapshot is plan_b.graph_snapshot
    assert plan_a.graph_nodes is plan_b.graph_nodes
    assert plan_a.graph_edges is plan_b.graph_edges
    assert plan_a.graph_snapshot.revision == graph.revision
    with pytest.raises(TypeError):
        plan_a.graph_nodes["forged"] = shared


def test_registry_mutation_publishes_new_snapshot_without_mutating_old_plans():
    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "snapshot-version-app", "1"))
    lib_v1 = node("snapshot-lib", "1.0")
    graph.add_node(lib_v1)
    graph.connect(app, lib_v1, Relation.REQUIRES)
    old_plan = graph.resolve(app.node_id)
    old_snapshot = old_plan.graph_snapshot

    lib_v2 = node("snapshot-lib", "2.0")
    graph.add_node(lib_v2)
    graph.connect(app, lib_v2, Relation.LOADS)
    new_plan = graph.resolve(app.node_id)

    assert new_plan.graph_snapshot is not old_snapshot
    assert new_plan.graph_snapshot.revision > old_snapshot.revision
    assert lib_v2.node_id not in old_plan.graph_nodes
    assert lib_v2.node_id in new_plan.graph_nodes
    assert old_plan.graph_snapshot.nodes is old_plan.graph_nodes


def test_unchanged_registry_reuses_cached_snapshot_and_revision():
    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "stable-snapshot-app", "1"))
    first = graph.snapshot()
    second = graph.snapshot()
    plan = graph.resolve(app.node_id)
    assert first is second is plan.graph_snapshot
    revision = graph.revision
    graph.add_node(app)  # idempotent registration is not a mutation
    assert graph.revision == revision
    assert graph.snapshot() is first


def test_old_plan_expansion_uses_its_original_registry_snapshot():
    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "pinned-snapshot-app", "1"))
    feature = node("pinned-feature")
    later_dependency = node("later-added-dependency")
    graph.add_node(feature)
    graph.add_node(later_dependency)
    graph.connect(app, feature, Relation.LOADS)
    old_plan = graph.resolve(app.node_id)

    graph.connect(feature, later_dependency, Relation.REQUIRES)
    new_plan = graph.resolve(app.node_id)

    old_expansion = old_plan.expand(feature.node_id)
    new_expansion = new_plan.expand(feature.node_id)
    assert later_dependency.node_id not in old_expansion.node_index
    assert later_dependency.node_id in new_expansion.node_index
    assert old_plan.graph_snapshot is not new_plan.graph_snapshot


def test_runtime_close_waits_for_inflight_call():
    import threading
    from runtime.graph import ApplicationGraph, GraphNode, GraphRuntime, NodeKind

    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "close-race-app", "1"))
    runtime = GraphRuntime(graph.resolve(app.node_id))
    entered = threading.Event()
    release = threading.Event()
    close_started = threading.Event()
    close_finished = threading.Event()

    def implementation():
        entered.set()
        assert release.wait(3)
        return "finished"

    handle = runtime.bind(app.node_id, implementation)
    call_thread = threading.Thread(target=lambda: runtime.call(handle))
    call_thread.start()
    assert entered.wait(3)

    def close_runtime():
        close_started.set()
        runtime.close()
        close_finished.set()

    close_thread = threading.Thread(target=close_runtime)
    close_thread.start()
    assert close_started.wait(3)
    assert not close_finished.is_set()
    release.set()
    call_thread.join(3)
    close_thread.join(3)
    assert not call_thread.is_alive()
    assert not close_thread.is_alive()
    assert close_finished.is_set()



def test_presentation_graph_nodes_and_typed_edges_are_not_runtime_dependencies():
    graph = ApplicationGraph()
    shell = graph.add_node(GraphNode.create(NodeKind.PRESENTATION_APP, "mainspace.shell", "1"))
    scene = graph.add_node(GraphNode.create(NodeKind.SCENE, "desktop.scene", "1"))
    theme = graph.add_node(GraphNode.create(NodeKind.THEME, "theme.midnight", "1"))
    audio = graph.add_node(GraphNode.create(NodeKind.AUDIO_SCENE, "system.audio", "1"))
    graph.connect(shell, scene, Relation.CONTAINS)
    graph.connect(scene, theme, Relation.STYLES)
    graph.connect(scene, audio, Relation.EMITS)

    snapshot = graph.snapshot()
    assert {edge.relation for edge in snapshot.edges} == {
        Relation.CONTAINS, Relation.STYLES, Relation.EMITS,
    }
    # Presentation metadata relations are recorded in the graph but do not
    # implicitly load/render/play anything as executable dependencies.
    plan = graph.resolve(shell.node_id)
    assert plan.ordered_node_ids == (shell.node_id,)
