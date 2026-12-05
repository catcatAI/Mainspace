"""F2 real-CAS integration cases; execute only in an explicitly approved disposable VM.

These tests use real CAS files, flock, GC and (for process lifetime) multiprocessing.
They must never be selected on the daily development host.
"""
from __future__ import annotations

import multiprocessing
import threading
import time

import pytest

from runtime.application_registry import ApplicationRegistry, ApplicationRegistryError
from runtime.cas import CASStore
from runtime.graph import ApplicationGraph, GraphError, GraphNode, NodeKind, Relation
from runtime.graph_store import CASGraphCatalog


def _published_graph(store: CASStore, name: str = "f2-integration-app"):
    artifact_hash = store.put_blob((name + "-artifact").encode())
    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, name, "1"))
    library = graph.add_node(GraphNode.create(
        NodeKind.LIBRARY, name + "-library", "1", content_hash=artifact_hash,
        trust="trusted",
    ))
    graph.connect(app, library, Relation.REQUIRES)
    catalog = CASGraphCatalog.publish(graph, store)
    return app, library, catalog, artifact_hash


def _publish_and_hold(root: str, name: str, ready, digest_queue) -> None:
    child_store = CASStore(root)
    _, _, catalog, _ = _published_graph(child_store, name)
    digest_queue.put(catalog.catalog_hash)
    ready.set()
    # The publication handle itself owns the lease until this process exits.
    threading.Event().wait(30)


def _gc_once(root: str, result_queue) -> None:
    child_store = CASStore(root)
    result_queue.put(child_store.gc())


def _gc_until_stopped(root: str, ready, stop, _unused=None) -> None:
    child_store = CASStore(root)
    ready.set()
    while not stop.is_set():
        child_store.gc()
        time.sleep(0.005)


def test_f2_i1_publication_lease_excludes_gc(tmp_path):
    store = CASStore(tmp_path / "f2-i1-cas")
    _, _, catalog, artifact_hash = _published_graph(store)
    orphan_hash = store.put_blob(b"unrelated orphan")
    ctx = multiprocessing.get_context("spawn")
    result_queue = ctx.Queue()
    collector = ctx.Process(target=_gc_once, args=(str(store.root), result_queue))

    try:
        assert catalog.publication_lease_active
        collector.start()
        collector.join(5)
        assert not collector.is_alive(), "competing GC process exceeded bounded completion"
        assert collector.exitcode == 0
        report = result_queue.get(timeout=2)
        assert store.has_blob(catalog.catalog_hash)
        assert all(store.has_blob(digest) for digest in catalog.shards.values())
        assert store.has_blob(artifact_hash)
        assert not store.has_blob(orphan_hash)
        assert report["removed_blobs"] >= 1
    finally:
        if collector.is_alive():
            collector.terminate()
            collector.join(5)
        result_queue.close()
        result_queue.join_thread()
        catalog.close()

    store.gc()
    assert not store.has_blob(catalog.catalog_hash)
    assert not store.has_blob(artifact_hash)


def test_f2_i3_registry_temporary_lease_spans_resolve_and_competing_gc(tmp_path, monkeypatch):
    store = CASStore(tmp_path / "f2-i3-cas")
    app, _, catalog, _ = _published_graph(store, "f2-i3-app")
    registry = ApplicationRegistry(store)
    resolving = threading.Event()
    continue_resolve = threading.Event()
    gc_started = threading.Event()
    gc_completed = threading.Event()
    errors: list[BaseException] = []
    original_resolve = registry._resolve_definition
    original_gc_locked = store._gc_locked

    def paused_resolve(digest, root_node_id):
        resolving.set()
        if not continue_resolve.wait(5):
            raise TimeoutError("test barrier timed out while resolving catalog")
        return original_resolve(digest, root_node_id)

    def observed_gc_locked():
        report = original_gc_locked()
        gc_completed.set()
        return report

    monkeypatch.setattr(registry, "_resolve_definition", paused_resolve)
    monkeypatch.setattr(store, "_gc_locked", observed_gc_locked)

    def register():
        try:
            registry.register_version("f2-i3", "1", catalog.catalog_hash, app.node_id)
        except BaseException as exc:  # surfaced in the test thread below
            errors.append(exc)

    def collect():
        gc_started.set()
        store.gc()

    writer = threading.Thread(target=register, daemon=True)
    collector = threading.Thread(target=collect, daemon=True)
    try:
        writer.start()
        assert resolving.wait(5), "Registry did not reach the resolve barrier"
        # Drop the publisher's independent lease so this sweep proves the
        # Registry temporary lease alone protects the catalog during resolve.
        catalog.close()
        collector.start()
        assert gc_started.wait(5), "GC worker did not start"
        # Root leases are separate per-root flock files: GC is allowed to run,
        # but its active-lease scan must preserve the catalog during resolution.
        assert gc_completed.wait(5), "competing GC did not complete within its bound"
        assert store.has_blob(catalog.catalog_hash)
        assert all(store.has_blob(digest) for digest in catalog.shards.values())
    finally:
        continue_resolve.set()
        writer.join(5)
        if collector.ident is not None:
            collector.join(5)
        catalog.close()

    assert not writer.is_alive(), "Registry writer exceeded bounded completion"
    assert not collector.is_alive(), "GC exceeded bounded completion"
    assert not errors, repr(errors)
    assert gc_completed.is_set()
    assert registry.get("f2-i3")["catalog_hash"] == catalog.catalog_hash
    assert store.has_blob(catalog.catalog_hash)


def test_f2_i4_abandoned_publication_is_collectible_after_close(tmp_path):
    store = CASStore(tmp_path / "f2-i4-cas")
    _, _, catalog, artifact_hash = _published_graph(store, "f2-i4-app")
    catalog_hash = catalog.catalog_hash
    shard_hashes = tuple(catalog.shards.values())

    assert catalog.publication_lease_active
    catalog.close()
    assert not catalog.publication_lease_active
    store.gc()

    assert not store.has_blob(catalog_hash)
    assert all(not store.has_blob(digest) for digest in shard_hashes)
    assert not store.has_blob(artifact_hash)


def test_f2_i5_publisher_process_exit_releases_publication_lease(tmp_path):
    store = CASStore(tmp_path / "f2-i5-cas")
    ctx = multiprocessing.get_context("spawn")
    ready = ctx.Event()
    digest_queue = ctx.Queue()
    child = ctx.Process(
        target=_publish_and_hold,
        args=(str(store.root), "f2-i5-child-publisher", ready, digest_queue),
    )
    child.start()
    try:
        assert ready.wait(5), "publisher child did not finish publication"
        catalog_hash = digest_queue.get(timeout=5)
        store.gc()
        assert store.has_blob(catalog_hash)
        child.terminate()
        child.join(5)
        assert not child.is_alive(), "publisher child did not terminate"
        assert child.exitcode is not None
        store.gc()
        assert not store.has_blob(catalog_hash)
    finally:
        if child.is_alive():
            child.terminate()
            child.join(5)
        digest_queue.close()
        digest_queue.join_thread()



def test_f2_i6_missing_or_corrupt_catalog_fails_closed(tmp_path):
    store = CASStore(tmp_path / "f2-i6-cas")
    app, _, missing_catalog, _ = _published_graph(store, "f2-i6-missing")
    registry = ApplicationRegistry(store, tmp_path / "missing-registry.pointer")
    missing_hash = missing_catalog.catalog_hash
    missing_catalog.close()
    store._blob_path(missing_hash).unlink()

    with pytest.raises(ApplicationRegistryError, match="missing or cannot be leased"):
        registry.register_version("missing", "1", missing_hash, app.node_id)
    assert registry._read_pointer() is None

    corrupt_app, _, corrupt_catalog, _ = _published_graph(store, "f2-i6-corrupt")
    corrupt_registry = ApplicationRegistry(store, tmp_path / "corrupt-registry.pointer")
    shard_hash = next(iter(corrupt_catalog.shards.values()))
    store._blob_path(shard_hash).write_bytes(b"not-json")
    try:
        with pytest.raises(GraphError):
            corrupt_registry.register_version(
                "corrupt", "1", corrupt_catalog.catalog_hash, corrupt_app.node_id,
            )
        assert corrupt_registry._read_pointer() is None
    finally:
        corrupt_catalog.close()
    store.gc()
    assert not store.has_blob(corrupt_catalog.catalog_hash)


def test_f2_i7_pointer_failure_compensates_registry_pin(tmp_path, monkeypatch):
    store = CASStore(tmp_path / "f2-i7-cas")
    app, _, catalog, _ = _published_graph(store, "f2-i7-app")
    registry = ApplicationRegistry(store, tmp_path / "registry.pointer")
    roots_before = store.list_roots()

    def fail_pointer(_digest):
        raise OSError("injected pointer replacement failure")

    monkeypatch.setattr(registry, "_write_pointer", fail_pointer)
    with pytest.raises(OSError, match="injected pointer replacement failure"):
        registry.register_version("f2-i7", "1", catalog.catalog_hash, app.node_id)

    assert registry._read_pointer() is None
    assert store.list_roots() == roots_before
    assert catalog.publication_lease_active
    catalog.close()
    store.gc()
    assert not store.has_blob(catalog.catalog_hash)


def test_f2_i9_publisher_registry_and_cross_process_gc_complete_within_bounds(tmp_path):
    store = CASStore(tmp_path / "f2-i9-cas")
    artifact_hash = store.put_blob(b"f2-i9-publisher-artifact")
    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(NodeKind.APPLICATION, "f2-i9-app", "1"))
    library = graph.add_node(GraphNode.create(
        NodeKind.LIBRARY, "f2-i9-library", "1", content_hash=artifact_hash,
        trust="trusted",
    ))
    graph.connect(app, library, Relation.REQUIRES)
    # Keep the not-yet-published artifact alive while the concurrent GC worker
    # is active; the catalog/Registry root takes over this reachability later.
    store.pin_root(artifact_hash)
    registry = ApplicationRegistry(store)
    ctx = multiprocessing.get_context("spawn")
    ready = ctx.Event()
    stop = ctx.Event()
    collector = ctx.Process(
        target=_gc_until_stopped,
        args=(str(store.root), ready, stop, None),
    )
    published = threading.Event()
    publisher_done = threading.Event()
    writer_done = threading.Event()
    catalog_holder: dict[str, CASGraphCatalog] = {}
    errors: list[BaseException] = []

    def publish():
        try:
            catalog_holder["catalog"] = CASGraphCatalog.publish(graph, store)
        except BaseException as exc:
            errors.append(exc)
        finally:
            published.set()
            publisher_done.set()

    def register():
        try:
            if not published.wait(5):
                raise TimeoutError("publisher did not complete within bound")
            catalog = catalog_holder.get("catalog")
            if catalog is None:
                raise RuntimeError("publisher did not return a catalog")
            registry.register_version("f2-i9", "1", catalog.catalog_hash, app.node_id)
            catalog.close()
        except BaseException as exc:
            errors.append(exc)
        finally:
            writer_done.set()

    publisher = threading.Thread(target=publish, daemon=True)
    writer = threading.Thread(target=register, daemon=True)
    collector.start()
    try:
        assert ready.wait(5), "GC child did not start"
        publisher.start()
        writer.start()
        assert publisher_done.wait(5), "publisher exceeded bounded completion"
        assert writer_done.wait(5), "Registry writer exceeded bounded completion"
        publisher.join(5)
        writer.join(5)
        assert not publisher.is_alive(), "publisher thread did not terminate"
        assert not writer.is_alive(), "Registry writer thread did not terminate"
        assert not errors, repr(errors)
        catalog = catalog_holder["catalog"]
        assert registry.get("f2-i9")["catalog_hash"] == catalog.catalog_hash
        assert store.has_blob(catalog.catalog_hash)
    finally:
        stop.set()
        collector.join(5)
        if collector.is_alive():
            collector.terminate()
            collector.join(5)
        if publisher.ident is not None:
            publisher.join(5)
        if writer.ident is not None:
            writer.join(5)
        catalog = catalog_holder.get("catalog")
        if catalog is not None:
            catalog.close()
        store.unpin_root(artifact_hash)

    assert not publisher.is_alive(), "publisher exceeded cleanup bound"
    assert not writer.is_alive(), "Registry writer exceeded cleanup bound"
    assert not collector.is_alive(), "cross-process GC exceeded bounded completion"
    assert collector.exitcode == 0
    assert not errors, repr(errors)
    assert store.has_blob(catalog_holder["catalog"].catalog_hash)
