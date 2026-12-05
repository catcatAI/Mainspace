import json

import pytest

from runtime.cas import CASStore
from runtime.graph import ApplicationGraph, GraphError, GraphNode, NodeKind, Relation
from runtime.graph_store import CASGraphCatalog


def make_node(name, kind=NodeKind.LIBRARY):
    return GraphNode.create(kind, name, "1.0")


def _publish_and_open(graph, store):
    """Transfer the temporary publisher lease to an unleased read-only view."""
    published = CASGraphCatalog.publish(graph, store)
    try:
        return CASGraphCatalog.open(store, published.catalog_hash)
    finally:
        published.close()


def test_catalog_roundtrip_fetches_only_required_and_deferred_target_shards(tmp_path):
    store = CASStore(tmp_path / "graph-cas")
    graph = ApplicationGraph()
    app = graph.add_node(make_node("catalog-app", NodeKind.APPLICATION))
    hard = graph.add_node(make_node("catalog-hard"))
    lazy = graph.add_node(make_node("catalog-lazy"))
    lazy_leaf = graph.add_node(make_node("catalog-lazy-leaf"))
    graph.connect(app, hard, Relation.REQUIRES)
    graph.connect(app, lazy, Relation.LOADS)
    graph.connect(lazy, lazy_leaf, Relation.REQUIRES)

    published = CASGraphCatalog.publish(graph, store)
    reopened = CASGraphCatalog.open(store, published.catalog_hash)
    assert reopened.catalog_hash == published.catalog_hash
    assert reopened.loaded_shards == frozenset()

    nodes, adjacency = reopened.resolve_metadata(app.node_id)
    assert set(nodes) == {app.node_id, hard.node_id, lazy.node_id}
    assert set(adjacency) == {app.node_id, hard.node_id}
    assert lazy_leaf.node_id not in nodes
    assert lazy.node_id in nodes  # deferred target identity is pinned
    assert reopened.loaded_shards <= set(published.shards)
    published.close()


def test_catalog_loads_deferred_subgraph_only_when_requested(tmp_path):
    store = CASStore(tmp_path / "graph-cas")
    graph = ApplicationGraph()
    app = graph.add_node(make_node("deferred-app", NodeKind.APPLICATION))
    lazy = graph.add_node(make_node("deferred-lib"))
    leaf = graph.add_node(make_node("deferred-leaf"))
    graph.connect(app, lazy, Relation.LOADS)
    graph.connect(lazy, leaf, Relation.USES)
    catalog = _publish_and_open(graph, store)

    nodes, adjacency = catalog.resolve_metadata(app.node_id)
    assert lazy.node_id in nodes
    assert lazy.node_id not in adjacency
    assert leaf.node_id not in nodes

    lazy_node = catalog.node(lazy.node_id)
    assert lazy_node == lazy
    lazy_edges = catalog.outgoing(lazy.node_id)
    assert lazy_edges[0].target == leaf.node_id
    assert catalog.node(leaf.node_id) == leaf


def test_catalog_rejects_missing_or_tampered_root(tmp_path):
    store = CASStore(tmp_path / "graph-cas")
    with pytest.raises(GraphError, match="missing or hash mismatch"):
        CASGraphCatalog.open(store, "a" * 64)


def test_catalog_rejects_tampered_shard(tmp_path):
    store = CASStore(tmp_path / "graph-cas")
    graph = ApplicationGraph()
    app = graph.add_node(make_node("tamper-app", NodeKind.APPLICATION))
    catalog = CASGraphCatalog.publish(graph, store)
    shard_key, shard_hash = next(iter(catalog.shards.items()))
    store._blob_path(shard_hash).write_bytes(b"tampered")
    reopened = CASGraphCatalog.open(store, catalog.catalog_hash)
    with pytest.raises(GraphError, match="shard missing or hash mismatch"):
        reopened.node(app.node_id)
    catalog.close()


def test_catalog_snapshot_is_immutable_across_registry_mutations(tmp_path):
    store = CASStore(tmp_path / "graph-cas")
    graph = ApplicationGraph()
    app = graph.add_node(make_node("immutable-app", NodeKind.APPLICATION))
    old_catalog = CASGraphCatalog.publish(graph, store)
    later = graph.add_node(make_node("later-node"))
    new_catalog = CASGraphCatalog.publish(graph, store)

    with pytest.raises(GraphError, match="node not found"):
        old_catalog.node(later.node_id)
    assert new_catalog.node(later.node_id) == later
    assert old_catalog.graph_hash != new_catalog.graph_hash
    old_catalog.close()
    new_catalog.close()


def test_catalog_resolver_matches_in_memory_plan_hash(tmp_path):
    store = CASStore(tmp_path / "graph-cas")
    graph = ApplicationGraph()
    app = graph.add_node(make_node("parity-app", NodeKind.APPLICATION))
    hard = graph.add_node(make_node("parity-hard"))
    lazy = graph.add_node(make_node("parity-lazy"))
    leaf = graph.add_node(make_node("parity-leaf"))
    graph.connect(app, hard, Relation.REQUIRES)
    graph.connect(app, lazy, Relation.LOADS)
    graph.connect(lazy, leaf, Relation.USES)

    memory_plan = graph.resolve(app.node_id)
    catalog = _publish_and_open(graph, store)
    catalog_plan = catalog.resolve(app.node_id)

    assert catalog_plan.plan_hash == memory_plan.plan_hash
    assert catalog_plan.ordered_node_ids == memory_plan.ordered_node_ids
    assert set(catalog_plan.node_index) == set(memory_plan.node_index)
    assert set(catalog_plan.deferred_dependencies) == set(memory_plan.deferred_dependencies)
    assert catalog_plan.declared_node(lazy.node_id) == lazy


def test_catalog_resolver_scales_with_reachable_metadata_not_total_nodes(tmp_path):
    store = CASStore(tmp_path / "graph-cas")
    graph = ApplicationGraph()
    app = graph.add_node(make_node("scale-app", NodeKind.APPLICATION))
    hard = graph.add_node(make_node("scale-hard"))
    lazy = graph.add_node(make_node("scale-lazy"))
    graph.connect(app, hard, Relation.REQUIRES)
    graph.connect(app, lazy, Relation.LOADS)

    # A large unrelated population should not be materialized by this app plan.
    for index in range(10_000):
        graph.add_node(make_node(f"unrelated-{index:05d}"))

    catalog = _publish_and_open(graph, store)
    plan = catalog.resolve(app.node_id)

    assert len(plan.node_index) == 2
    assert len(plan.deferred_dependencies) == 1
    assert len(catalog.loaded_shards) < len(catalog.shards)
    assert len(plan.graph_nodes) == 3  # root, hard dependency, deferred identity
    assert catalog.shard_read_count == len(catalog.loaded_shards)


def test_catalog_resolver_rejects_cycles_and_version_conflicts(tmp_path):
    store = CASStore(tmp_path / "graph-cas")
    graph = ApplicationGraph()
    app = graph.add_node(make_node("catalog-cycle-app", NodeKind.APPLICATION))
    a = graph.add_node(make_node("catalog-cycle-a"))
    graph.connect(app, a, Relation.REQUIRES)
    graph.connect(a, app, Relation.REQUIRES)
    catalog = _publish_and_open(graph, store)
    from runtime.graph import DependencyCycleError
    with pytest.raises(DependencyCycleError):
        catalog.resolve(app.node_id)

    graph2 = ApplicationGraph()
    root = graph2.add_node(make_node("catalog-conflict-app", NodeKind.APPLICATION))
    v1 = graph2.add_node(GraphNode.create(NodeKind.LIBRARY, "catalog-shared", "1.0"))
    v2 = graph2.add_node(GraphNode.create(NodeKind.LIBRARY, "catalog-shared", "2.0"))
    graph2.connect(root, v1, Relation.REQUIRES)
    graph2.connect(root, v2, Relation.REQUIRES)
    catalog2 = _publish_and_open(graph2, store)
    with pytest.raises(Exception, match="conflicting versions"):
        catalog2.resolve(root.node_id)


def test_catalog_plan_runtime_activates_deferred_subgraph_from_cas(tmp_path):
    from runtime.graph import GraphRuntime

    store = CASStore(tmp_path / "runtime-cas")
    feature_blob = b"feature descriptor"
    leaf_blob = b"leaf descriptor"
    optional_blob = b"optional descriptor"
    feature_hash = store.put_blob(feature_blob)
    leaf_hash = store.put_blob(leaf_blob)
    optional_hash = store.put_blob(optional_blob)

    graph = ApplicationGraph()
    app = graph.add_node(make_node("runtime-cas-app", NodeKind.APPLICATION))
    feature = graph.add_node(GraphNode.create(
        NodeKind.LIBRARY, "runtime-feature", "1", content_hash=feature_hash,
    ))
    leaf = graph.add_node(GraphNode.create(
        NodeKind.LIBRARY, "runtime-leaf", "1", content_hash=leaf_hash,
    ))
    optional = graph.add_node(GraphNode.create(
        NodeKind.LIBRARY, "runtime-optional", "1", content_hash=optional_hash,
    ))
    graph.connect(app, feature, Relation.LOADS)
    graph.connect(feature, leaf, Relation.REQUIRES)
    graph.connect(feature, optional, Relation.LOADS)

    catalog = _publish_and_open(graph, store)
    plan = catalog.resolve(app.node_id)
    runtime = GraphRuntime(plan)
    assert plan.metadata_provider is catalog
    assert feature.node_id not in runtime._active_nodes
    assert optional.node_id not in runtime._deferred_dependencies

    runtime.bind_lazy(feature.node_id, store, lambda data: (lambda: data))
    before_activation_reads = catalog.shard_read_count
    feature_handle = runtime.handle(feature.node_id)
    assert runtime.call(feature_handle) == feature_blob
    assert leaf.node_id in runtime._active_nodes
    assert optional.node_id in runtime._deferred_dependencies
    assert optional.node_id not in runtime._active_nodes
    assert catalog.shard_read_count > before_activation_reads

    runtime.bind_lazy(optional.node_id, store, lambda data: (lambda: data))
    optional_handle = runtime.handle(optional.node_id)
    assert runtime.call(optional_handle) == optional_blob
    assert runtime.load_count(feature.node_id) == 1
    assert runtime.load_count(optional.node_id) == 1
    assert runtime.call(feature_handle) == feature_blob
    assert runtime.load_count(feature.node_id) == 1


def test_catalog_runtime_activation_is_pinned_to_published_catalog(tmp_path):
    from runtime.graph import GraphRuntime

    store = CASStore(tmp_path / "pinned-runtime-cas")
    blob = b"pinned lazy artifact"
    digest = store.put_blob(blob)
    graph = ApplicationGraph()
    app = graph.add_node(make_node("pinned-catalog-app", NodeKind.APPLICATION))
    lazy = graph.add_node(GraphNode.create(
        NodeKind.LIBRARY, "pinned-catalog-lib", "1", content_hash=digest,
    ))
    graph.connect(app, lazy, Relation.LOADS)
    old_catalog = _publish_and_open(graph, store)
    old_plan = old_catalog.resolve(app.node_id)
    old_runtime = GraphRuntime(old_plan)
    old_runtime.bind_lazy(lazy.node_id, store, lambda data: (lambda: data))

    # Publishing another revision must not alter the old catalog-backed runtime.
    graph.add_node(make_node("later-unrelated"))
    new_catalog = _publish_and_open(graph, store)
    assert new_catalog.catalog_hash != old_catalog.catalog_hash
    assert old_runtime.call(old_runtime.handle(lazy.node_id)) == blob
    assert old_plan.metadata_provider is old_catalog


def test_catalog_root_pin_keeps_graph_shards_and_artifacts_alive(tmp_path):
    store = CASStore(tmp_path / "root-pin-cas")
    artifact = b"artifact retained by graph root"
    artifact_hash = store.put_blob(artifact)
    graph = ApplicationGraph()
    app = graph.add_node(make_node("root-pin-app", NodeKind.APPLICATION))
    lib = graph.add_node(GraphNode.create(
        NodeKind.LIBRARY, "root-pin-lib", "1", content_hash=artifact_hash,
    ))
    graph.connect(app, lib, Relation.REQUIRES)
    catalog = CASGraphCatalog.publish(graph, store)
    store.pin_root(catalog.catalog_hash)
    catalog.close()

    orphan_hash = store.put_blob(b"orphan")
    result = store.gc()
    assert result["removed_blobs"] >= 1
    assert store.has_blob(catalog.catalog_hash)
    assert all(store.has_blob(digest) for digest in catalog.shards.values())
    assert store.has_blob(artifact_hash)
    assert not store.has_blob(orphan_hash)
    assert CASGraphCatalog.open(store, catalog.catalog_hash).resolve(app.node_id).node(lib.node_id) == lib


def test_unpin_allows_graph_metadata_and_artifact_collection(tmp_path):
    store = CASStore(tmp_path / "unpin-cas")
    artifact_hash = store.put_blob(b"reclaimable artifact")
    graph = ApplicationGraph()
    app = graph.add_node(make_node("unpin-app", NodeKind.APPLICATION))
    lib = graph.add_node(GraphNode.create(
        NodeKind.LIBRARY, "unpin-lib", "1", content_hash=artifact_hash,
    ))
    graph.connect(app, lib, Relation.REQUIRES)
    catalog = CASGraphCatalog.publish(graph, store)
    store.pin_root(catalog.catalog_hash)
    assert store.unpin_root(catalog.catalog_hash)
    assert not store.unpin_root(catalog.catalog_hash)
    catalog.close()

    store.gc()
    assert not store.has_blob(catalog.catalog_hash)
    assert not store.has_blob(artifact_hash)


def test_multiple_pinned_catalogs_preserve_shared_artifact_until_last_unpin(tmp_path):
    store = CASStore(tmp_path / "shared-roots-cas")
    shared_hash = store.put_blob(b"shared library artifact")
    catalogs = []
    for app_name in ("shared-root-app-a", "shared-root-app-b"):
        graph = ApplicationGraph()
        app = graph.add_node(make_node(app_name, NodeKind.APPLICATION))
        lib = graph.add_node(GraphNode.create(
            NodeKind.LIBRARY, "shared-root-lib", "1", content_hash=shared_hash,
        ))
        graph.connect(app, lib, Relation.REQUIRES)
        catalogs.append(CASGraphCatalog.publish(graph, store))
    for catalog in catalogs:
        store.pin_root(catalog.catalog_hash)
        catalog.close()

    store.unpin_root(catalogs[0].catalog_hash)
    store.gc()
    assert store.has_blob(shared_hash)
    store.unpin_root(catalogs[1].catalog_hash)
    store.gc()
    assert not store.has_blob(shared_hash)


def test_catalog_shard_index_is_immutable(tmp_path):
    store = CASStore(tmp_path / "immutable-index-cas")
    graph = ApplicationGraph()
    app = graph.add_node(make_node("immutable-index-app", NodeKind.APPLICATION))
    catalog = CASGraphCatalog.publish(graph, store)
    with pytest.raises(TypeError):
        catalog.shards["ff"] = "0" * 64
    reopened = CASGraphCatalog.open(store, catalog.catalog_hash)
    with pytest.raises(TypeError):
        reopened.shards["ff"] = "0" * 64
    catalog.close()


def test_runtime_lease_keeps_unpinned_catalog_alive_until_close(tmp_path):
    from runtime.graph import GraphRuntime, GraphError

    store = CASStore(tmp_path / "runtime-lease-cas")
    artifact_hash = store.put_blob(b"runtime-leased artifact")
    graph = ApplicationGraph()
    app = graph.add_node(make_node("leased-runtime-app", NodeKind.APPLICATION))
    lib = graph.add_node(GraphNode.create(
        NodeKind.LIBRARY, "leased-runtime-lib", "1", content_hash=artifact_hash,
    ))
    graph.connect(app, lib, Relation.REQUIRES)
    catalog = CASGraphCatalog.publish(graph, store)
    runtime = GraphRuntime(catalog.resolve(app.node_id))
    catalog.close()  # Runtime now owns an independent lease.

    store.gc()
    assert store.has_blob(catalog.catalog_hash)
    assert all(store.has_blob(value) for value in catalog.shards.values())
    assert store.has_blob(artifact_hash)

    runtime.close()
    runtime.close()  # idempotent
    store.gc()
    assert not store.has_blob(catalog.catalog_hash)
    assert not store.has_blob(artifact_hash)
    with pytest.raises(GraphError, match="runtime is closed"):
        runtime.handle(lib.node_id)


def test_two_runtimes_hold_independent_catalog_leases(tmp_path):
    from runtime.graph import GraphRuntime

    store = CASStore(tmp_path / "two-runtime-leases-cas")
    graph = ApplicationGraph()
    app = graph.add_node(make_node("two-lease-app", NodeKind.APPLICATION))
    catalog = CASGraphCatalog.publish(graph, store)
    first = GraphRuntime(catalog.resolve(app.node_id))
    second = GraphRuntime(catalog.resolve(app.node_id))
    catalog.close()  # Both runtimes now own independent leases.

    first.close()
    store.gc()
    assert store.has_blob(catalog.catalog_hash)

    second.close()
    store.gc()
    assert not store.has_blob(catalog.catalog_hash)


def test_runtime_context_manager_releases_catalog_lease(tmp_path):
    from runtime.graph import GraphRuntime

    store = CASStore(tmp_path / "context-lease-cas")
    graph = ApplicationGraph()
    app = graph.add_node(make_node("context-lease-app", NodeKind.APPLICATION))
    catalog = CASGraphCatalog.publish(graph, store)

    with GraphRuntime(catalog.resolve(app.node_id)) as runtime:
        catalog.close()  # Runtime lease replaces publication lease.
        assert not runtime._lease.closed
        store.gc()
        assert store.has_blob(catalog.catalog_hash)

    assert runtime._lease is None
    store.gc()
    assert not store.has_blob(catalog.catalog_hash)


def test_runtime_lease_is_visible_to_gc_in_another_process(tmp_path):
    import multiprocessing
    from runtime.cas import CASStore

    root = tmp_path / "cross-process-lease-cas"
    store = CASStore(root)
    graph = ApplicationGraph()
    app = graph.add_node(make_node("cross-process-lease-app", NodeKind.APPLICATION))
    catalog = CASGraphCatalog.publish(graph, store)
    ready = multiprocessing.Event()
    release = multiprocessing.Event()

    def hold_lease(path, digest, ready_event, release_event):
        child_store = CASStore(path)
        lease = child_store.acquire_root_lease(digest)
        ready_event.set()
        release_event.wait(5)
        lease.close()

    process = multiprocessing.Process(
        target=hold_lease,
        args=(str(root), catalog.catalog_hash, ready, release),
    )
    process.start()
    try:
        assert ready.wait(5)
        catalog.close()  # Child process now owns the only transient lease.
        store.gc()
        assert store.has_blob(catalog.catalog_hash)
    finally:
        release.set()
        process.join(5)
        if process.is_alive():
            process.terminate()
            process.join(5)
    assert process.exitcode == 0
    store.gc()
    assert not store.has_blob(catalog.catalog_hash)


def test_catalog_persists_presentation_node_kinds_and_descriptive_relations(tmp_path):
    store = CASStore(tmp_path / "presentation-graph-cas")
    graph = ApplicationGraph()
    shell = graph.add_node(make_node("presentation-shell", NodeKind.PRESENTATION_APP))
    scene = graph.add_node(make_node("desktop-scene", NodeKind.SCENE))
    theme = graph.add_node(make_node("dark-theme", NodeKind.THEME))
    audio = graph.add_node(make_node("system-audio", NodeKind.AUDIO_SCENE))
    graph.connect(shell, scene, Relation.CONTAINS)
    graph.connect(scene, theme, Relation.STYLES)
    graph.connect(scene, audio, Relation.EMITS)

    published = CASGraphCatalog.publish(graph, store)
    reopened = CASGraphCatalog.open(store, published.catalog_hash)
    assert reopened.node(shell.node_id).kind == NodeKind.PRESENTATION_APP
    edges = reopened.outgoing(scene.node_id)
    assert {edge.relation for edge in edges} == {Relation.STYLES, Relation.EMITS}
    # Descriptive edges are retained, but do not activate theme/audio nodes.
    resolved_nodes, hard_adjacency = reopened.resolve_metadata(shell.node_id)
    assert set(resolved_nodes) == {shell.node_id}
    assert set(hard_adjacency) == {shell.node_id}
    assert hard_adjacency[shell.node_id] == ()
    assert reopened.resolve(shell.node_id).ordered_node_ids == (shell.node_id,)
    published.close()
