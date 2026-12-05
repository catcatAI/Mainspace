from dataclasses import dataclass

import pytest

from runtime.application_registry import ApplicationRegistry, ApplicationRegistryError
from runtime.cas import CASStore
from runtime.graph import ApplicationGraph, GraphNode, GraphRuntime, NodeKind, Relation
from runtime.graph_store import CASGraphCatalog
from runtime.graph_supervisor import GraphApplicationSupervisor


def _published_application(store):
    artifact = b"registered-library-artifact"
    artifact_hash = store.put_blob(artifact)
    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "registered-app", "1"))
    library = graph.add_node(GraphNode.create(
        NodeKind.LIBRARY, "registered-library", "1",
        content_hash=artifact_hash, trust="trusted",
    ))
    graph.connect(app, library, Relation.REQUIRES)
    catalog = CASGraphCatalog.publish(graph, store)
    return app, library, catalog, artifact_hash


def test_registry_persists_application_definition_and_reopens_pinned_plan(tmp_path):
    store = CASStore(tmp_path / "registry-cas")
    app, library, catalog, artifact_hash = _published_application(store)
    registry = ApplicationRegistry(store)

    entry = registry.register("engineering", catalog.catalog_hash, app.node_id)
    catalog.close()  # Registry snapshot now owns the durable reference.
    assert entry["catalog_hash"] == catalog.catalog_hash
    assert entry["root_node_id"] == app.node_id
    assert entry["plan_hash"] == catalog.resolve(app.node_id).plan_hash
    revision = registry.list()["revision"]

    reopened = ApplicationRegistry(store)
    reopened_catalog, plan = reopened.resolve("engineering")
    assert reopened_catalog.catalog_hash == catalog.catalog_hash
    assert plan.plan_hash == entry["plan_hash"]
    assert plan.node(library.node_id).content_hash == artifact_hash
    assert reopened.list()["revision"] == revision

    # Re-registering the same immutable application definition is idempotent.
    reopened.register("engineering", catalog.catalog_hash, app.node_id)
    assert reopened.list()["revision"] == revision


def test_registry_root_recursively_protects_catalog_shards_and_artifacts_from_gc(tmp_path):
    store = CASStore(tmp_path / "registry-gc-cas")
    app, library, catalog, artifact_hash = _published_application(store)
    registry = ApplicationRegistry(store)
    registry.register("keep-me", catalog.catalog_hash, app.node_id)
    catalog.close()

    report = store.gc()
    assert store.has_blob(catalog.catalog_hash)
    assert store.has_blob(artifact_hash)
    for shard_hash in catalog.shards.values():
        assert store.has_blob(shard_hash)
    assert report["removed_blobs"] == 0


def test_unregister_releases_registry_reference_and_gc_can_collect_catalog(tmp_path):
    store = CASStore(tmp_path / "registry-unregister-cas")
    app, _, catalog, artifact_hash = _published_application(store)
    registry = ApplicationRegistry(store)
    registry.register("temporary", catalog.catalog_hash, app.node_id)
    catalog.close()

    assert registry.unregister("temporary")
    assert not registry.unregister("temporary")
    store.gc()
    assert not store.has_blob(catalog.catalog_hash)
    assert not store.has_blob(artifact_hash)
    assert registry.list()["applications"] == {}


def test_registry_corrupt_pointer_fails_closed(tmp_path):
    store = CASStore(tmp_path / "registry-corrupt-cas")
    registry = ApplicationRegistry(store)
    registry.pointer_path.write_text("not-a-digest", encoding="utf-8")
    with pytest.raises(ApplicationRegistryError, match="pointer is corrupt"):
        registry.list()


@dataclass
class _RegisteredApp:
    plan: object
    runtime: GraphRuntime

    def close(self):
        self.runtime.close()


def test_supervisor_starts_fresh_runtime_from_registered_plan(tmp_path):
    store = CASStore(tmp_path / "registry-supervisor-cas")
    app_node, library, catalog, _ = _published_application(store)
    registry = ApplicationRegistry(store)
    registry.register("calc", catalog.catalog_hash, app_node.node_id)

    def factory(restored_catalog, plan):
        runtime = GraphRuntime(plan)
        runtime.bind(library.node_id, lambda x: x * 4)
        return _RegisteredApp(plan, runtime)

    def dispatch(app, operation, *args):
        assert operation == "scale"
        return app.runtime.call(app.runtime.handle(library.node_id), *args)

    supervisor = GraphApplicationSupervisor()
    instance_id = supervisor.start_registered(registry, "calc", factory, dispatch)
    assert supervisor.invoke(instance_id, "scale", 6) == 24
    assert supervisor.snapshot()["instances"][0]["plan_hash"] == registry.get("calc")["plan_hash"]
    supervisor.close_all()
    catalog.close()


def test_concurrent_registry_writers_do_not_lose_application_entries(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    store = CASStore(tmp_path / "registry-concurrent-cas")
    app_a, _, catalog_a, _ = _published_application(store)
    app_b, _, catalog_b, _ = _published_application(store)
    registry_a = ApplicationRegistry(store)
    registry_b = ApplicationRegistry(store)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(registry_a.register, "first", catalog_a.catalog_hash, app_a.node_id),
            pool.submit(registry_b.register, "second", catalog_b.catalog_hash, app_b.node_id),
        ]
        for future in futures:
            future.result()

    assert set(ApplicationRegistry(store).list()["applications"]) == {"first", "second"}
    catalog_a.close()
    catalog_b.close()
    store.gc()
    assert store.has_blob(catalog_a.catalog_hash)
    assert store.has_blob(catalog_b.catalog_hash)


def _published_version(store, version, factor):
    artifact_hash = store.put_blob(f"registered-library-{version}".encode())
    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "versioned-app", version))
    library = graph.add_node(GraphNode.create(
        NodeKind.LIBRARY, "versioned-library", version,
        content_hash=artifact_hash, trust="trusted",
    ))
    graph.connect(app, library, Relation.REQUIRES)
    catalog = CASGraphCatalog.publish(graph, store)
    return app, library, catalog, artifact_hash, factor


def test_registry_keeps_v1_and_v2_and_switches_only_new_instances(tmp_path):
    store = CASStore(tmp_path / "registry-version-cas")
    app1, lib1, cat1, _, factor1 = _published_version(store, "1.0", 2)
    app2, lib2, cat2, _, factor2 = _published_version(store, "2.0", 3)
    registry = ApplicationRegistry(store)
    registry.register_version("calc", "1.0", cat1.catalog_hash, app1.node_id)
    cat1.close()

    def factory_for(library, factor):
        def factory(catalog, plan):
            runtime = GraphRuntime(plan)
            runtime.bind(library.node_id, lambda x: x * factor)
            return _RegisteredApp(plan, runtime)
        return factory

    def dispatch(app, operation, *args):
        return app.runtime.call(app.runtime.handle(
            lib1.node_id if lib1.node_id in app.plan.node_index else lib2.node_id
        ), *args)

    supervisor = GraphApplicationSupervisor()
    old_id = supervisor.start_registered(registry, "calc", factory_for(lib1, factor1), dispatch)
    assert supervisor.invoke(old_id, "scale", 5) == 10

    registry.register_version("calc", "2.0", cat2.catalog_hash, app2.node_id)
    cat2.close()
    registry.activate_version("calc", "2.0")
    new_id = supervisor.start_registered(registry, "calc", factory_for(lib2, factor2), dispatch)
    assert supervisor.invoke(old_id, "scale", 5) == 10
    assert supervisor.invoke(new_id, "scale", 5) == 15
    states = {item["instance_id"]: item for item in supervisor.snapshot()["instances"]}
    assert states[old_id]["application_version"] == "1.0"
    assert states[new_id]["application_version"] == "2.0"
    assert registry.get("calc")["active_version"] == "2.0"
    assert registry.resolve("calc", "1.0")[1].plan_hash == cat1.resolve(app1.node_id).plan_hash
    supervisor.close_all()


def test_registry_rollback_and_failed_activation_leave_active_unchanged(tmp_path):
    store = CASStore(tmp_path / "registry-rollback-cas")
    app1, _, cat1, _, _ = _published_version(store, "1", 2)
    app2, _, cat2, _, _ = _published_version(store, "2", 3)
    registry = ApplicationRegistry(store)
    registry.register_version("calc", "1", cat1.catalog_hash, app1.node_id)
    cat1.close()
    before = registry.get("calc")
    with pytest.raises(ApplicationRegistryError, match="not registered"):
        registry.activate_version("calc", "missing")
    assert registry.get("calc")["active_version"] == before["active_version"]
    registry.register_version("calc", "2", cat2.catalog_hash, app2.node_id)
    cat2.close()
    registry.activate_version("calc", "2")
    assert registry.rollback("calc")["catalog_hash"] == cat1.catalog_hash
    assert registry.get("calc")["active_version"] == "1"
    assert registry.rollback("calc")["catalog_hash"] == cat2.catalog_hash


def test_gc_keeps_all_registered_versions_then_active_runtime_lease(tmp_path):
    store = CASStore(tmp_path / "registry-version-gc-cas")
    app1, lib1, cat1, artifact1, _ = _published_version(store, "1", 2)
    app2, _, cat2, artifact2, _ = _published_version(store, "2", 3)
    registry = ApplicationRegistry(store)
    registry.register_version("calc", "1", cat1.catalog_hash, app1.node_id)
    registry.register_version("calc", "2", cat2.catalog_hash, app2.node_id)
    cat1.close()
    cat2.close()
    registry.activate_version("calc", "2")

    # A live v1 Runtime leases its immutable catalog even after the registry
    # stops retaining v1. This is the old-instance/update safety property.
    old_catalog, old_plan = registry.resolve("calc", "1")
    old_runtime = GraphRuntime(old_plan)
    assert old_runtime._lease is not None
    registry.remove_version("calc", "1")
    store.gc()
    assert store.has_blob(cat1.catalog_hash)
    assert store.has_blob(artifact1)
    assert store.has_blob(cat2.catalog_hash)
    assert store.has_blob(artifact2)
    old_runtime.close()
    store.gc()
    assert not store.has_blob(cat1.catalog_hash)
    assert not store.has_blob(artifact1)
    assert store.has_blob(cat2.catalog_hash)


def test_registry_reads_legacy_v1_snapshot_and_migrates_on_mutation(tmp_path):
    import hashlib
    import json

    store = CASStore(tmp_path / "registry-legacy-cas")
    app, _, catalog, _ = _published_application(store)
    plan = catalog.resolve(app.node_id)
    legacy = {
        "format": "mainspace.application-registry/1", "revision": 7,
        "applications": {"legacy": {
            "catalog_hash": catalog.catalog_hash, "root_node_id": app.node_id,
            "plan_hash": plan.plan_hash, "registered_at": 1.0,
        }},
    }
    digest = store.put_pinned_blob(json.dumps(legacy, sort_keys=True, separators=(",", ":")).encode())
    registry = ApplicationRegistry(store)
    registry.pointer_path.write_text(digest + "\n", encoding="utf-8")
    assert registry.get("legacy")["selected_version"] == "1"
    registry.register("another", catalog.catalog_hash, app.node_id)
    catalog.close()
    migrated = json.loads(store.get_blob(registry.list()["registry_hash"]))
    assert migrated["format"] == "mainspace.application-registry/2"
    assert migrated["revision"] == 8


def test_registered_version_is_immutable_and_active_version_cannot_be_removed(tmp_path):
    store = CASStore(tmp_path / "registry-immutable-cas")
    app1, _, cat1, _, _ = _published_version(store, "1", 2)
    app2, _, cat2, _, _ = _published_version(store, "2", 3)
    registry = ApplicationRegistry(store)
    registry.register_version("calc", "1.0", cat1.catalog_hash, app1.node_id)
    cat1.close()
    with pytest.raises(ApplicationRegistryError, match="immutable"):
        registry.register_version("calc", "1.0", cat2.catalog_hash, app2.node_id)
    cat2.close()
    with pytest.raises(ApplicationRegistryError, match="active"):
        registry.remove_version("calc", "1.0")
    assert registry.get("calc")["catalog_hash"] == cat1.catalog_hash


def test_supervisor_can_explicitly_start_a_non_active_retained_version(tmp_path):
    store = CASStore(tmp_path / "registry-explicit-version-cas")
    app1, lib1, cat1, _, _ = _published_version(store, "1", 2)
    app2, lib2, cat2, _, _ = _published_version(store, "2", 3)
    registry = ApplicationRegistry(store)
    registry.register_version("calc", "1", cat1.catalog_hash, app1.node_id)
    registry.register_version("calc", "2", cat2.catalog_hash, app2.node_id)
    cat1.close()
    cat2.close()
    registry.activate_version("calc", "2")

    def factory(catalog, plan):
        runtime = GraphRuntime(plan)
        library_id = lib1.node_id if lib1.node_id in plan.node_index else lib2.node_id
        runtime.bind(library_id, lambda value: value + 10)
        return _RegisteredApp(plan, runtime)

    def dispatch(app, operation, value):
        node_id = lib1.node_id if lib1.node_id in app.plan.node_index else lib2.node_id
        return app.runtime.call(app.runtime.handle(node_id), value)

    supervisor = GraphApplicationSupervisor()
    instance_id = supervisor.start_registered(
        registry, "calc", factory, dispatch, version="1"
    )
    assert supervisor.invoke(instance_id, "run", 5) == 15
    instance = supervisor.snapshot()["instances"][0]
    assert instance["application_version"] == "1"
    assert instance["plan_hash"] == cat1.resolve(app1.node_id).plan_hash
    supervisor.close_all()
