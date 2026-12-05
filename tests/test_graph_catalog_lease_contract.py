from contextlib import contextmanager
from hashlib import sha256

import pytest

from runtime.application_registry import ApplicationRegistry, ApplicationRegistryError
from runtime.graph import ApplicationGraph, GraphNode, NodeKind
from runtime.graph_store import CASGraphCatalog


class _Lease:
    def __init__(self, events=None):
        self.closed = False
        self.close_count = 0
        self.events = events if events is not None else []

    def close(self):
        if not self.closed:
            self.closed = True
            self.close_count += 1
            self.events.append("lease_release")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()


class _PublishStore:
    def __init__(self):
        self.in_write_transaction = False
        self.blobs = {}
        self.leases = []
        self.lease = None
        self.lease_acquired_inside_barrier = False
        self.lease_acquired_outside_barrier = False

    @contextmanager
    def write_transaction(self):
        assert not self.in_write_transaction
        self.in_write_transaction = True
        try:
            yield
        finally:
            self.in_write_transaction = False

    def put_blob(self, payload):
        digest = sha256(payload).hexdigest()
        self.blobs[digest] = payload
        return digest

    def acquire_root_lease(self, digest):
        assert digest in self.blobs
        lease = _Lease()
        self.leases.append(lease)
        if self.in_write_transaction:
            self.lease_acquired_inside_barrier = True
        else:
            self.lease_acquired_outside_barrier = True
        if self.lease is None:
            self.lease = lease
        return lease


def _graph():
    graph = ApplicationGraph()
    graph.add_node(GraphNode.create(NodeKind.APPLICATION, "lease-contract-app", "1"))
    return graph


def test_catalog_publication_lease_is_acquired_before_write_barrier_release():
    store = _PublishStore()
    catalog = CASGraphCatalog.publish(_graph(), store)
    assert store.lease_acquired_inside_barrier
    assert not store.in_write_transaction
    assert catalog.publication_lease_active
    assert not store.lease.closed
    catalog.close()
    catalog.close()
    assert store.lease.close_count == 1
    assert not catalog.publication_lease_active


def test_catalog_context_manager_releases_only_publication_lease():
    store = _PublishStore()
    with CASGraphCatalog.publish(_graph(), store) as catalog:
        assert catalog.publication_lease_active
    assert store.lease.closed
    assert store.lease.close_count == 1


class _RegistryStore:
    def __init__(self, events):
        self.events = events
        self.lease = _Lease(events)

    def acquire_root_lease(self, digest):
        self.events.append("lease_acquire")
        return self.lease


class _RegistryLock:
    def __init__(self, events):
        self.events = events

    def __enter__(self):
        self.events.append("registry_lock_enter")

    def __exit__(self, exc_type, exc, tb):
        self.events.append("registry_lock_exit")


def _fake_registry(events, *, publish_error=None, existing=None, acquire_error=None):
    registry = ApplicationRegistry.__new__(ApplicationRegistry)
    registry.store = _RegistryStore(events)
    if acquire_error is not None:
        def acquire(_digest):
            events.append("lease_acquire_failed")
            raise acquire_error
        registry.store.acquire_root_lease = acquire
    registry._resolve_definition = lambda digest, root: (
        events.append("resolve") or {
            "catalog_hash": digest, "root_node_id": root,
            "plan_hash": "plan-hash", "registered_at": 1.0,
        }
    )
    registry._locked = lambda: _RegistryLock(events)
    registry._read_pointer = lambda: None
    registry._read_snapshot = lambda _digest: {
        "format": ApplicationRegistry.FORMAT,
        "revision": 0,
        "applications": existing or {},
    }

    def publish(_old_digest, _snapshot):
        events.append("publish")
        if not registry.store.lease.closed:
            events.append("publish_with_lease")
        if publish_error is not None:
            raise publish_error
        return "registry-root"

    registry._publish = publish
    return registry


def test_registry_lease_spans_resolve_registry_lock_and_pointer_publication():
    events = []
    registry = _fake_registry(events)
    result = registry.register_version("app", "1", "a" * 64, "node:root")
    assert result["plan_hash"] == "plan-hash"
    assert events.index("lease_acquire") < events.index("resolve")
    assert events.index("resolve") < events.index("registry_lock_enter")
    assert events.index("registry_lock_enter") < events.index("publish_with_lease")
    assert events.index("publish_with_lease") < events.index("registry_lock_exit")
    assert events[-1] == "lease_release"
    assert registry.store.lease.closed


def test_registry_failure_releases_temporary_lease_without_owning_publisher_lease():
    events = []
    registry = _fake_registry(events, publish_error=RuntimeError("pointer failure"))
    publisher_lease = _Lease()
    with pytest.raises(RuntimeError, match="pointer failure"):
        registry.register_version("app", "1", "a" * 64, "node:root")
    assert registry.store.lease.closed
    assert publisher_lease.closed is False


def test_registry_missing_catalog_fails_before_resolution_or_publication():
    events = []
    registry = _fake_registry(events, acquire_error=ValueError("missing root"))
    with pytest.raises(ApplicationRegistryError, match="catalog root is missing"):
        registry.register_version("app", "1", "a" * 64, "node:root")
    assert "resolve" not in events
    assert "publish" not in events


def test_registry_idempotent_registration_releases_temporary_lease():
    events = []
    definition = {
        "catalog_hash": "a" * 64,
        "root_node_id": "node:root",
        "plan_hash": "plan-hash",
        "registered_at": 0.5,
    }
    existing = {"app": {
        "active_version": "1", "previous_active_version": None,
        "versions": {"1": definition},
    }}
    registry = _fake_registry(events, existing=existing)
    result = registry.register_version("app", "1", "a" * 64, "node:root")
    assert result == definition
    assert "publish" not in events
    assert registry.store.lease.closed


def test_registry_handoff_keeps_publisher_lease_until_caller_closes_handle():
    store = _PublishStore()
    catalog = CASGraphCatalog.publish(_graph(), store)
    publisher_lease = store.leases[0]
    events = []
    registry = ApplicationRegistry.__new__(ApplicationRegistry)
    registry.store = store
    registry._resolve_definition = lambda digest, root: {
        "catalog_hash": digest, "root_node_id": root,
        "plan_hash": "plan-hash", "registered_at": 1.0,
    }
    registry._locked = lambda: _RegistryLock(events)
    registry._read_pointer = lambda: None
    registry._read_snapshot = lambda _digest: {
        "format": ApplicationRegistry.FORMAT, "revision": 0, "applications": {},
    }
    registry._publish = lambda _old, _snapshot: "registry-root"

    registry.register_version("app", "1", catalog.catalog_hash, "node:root")
    assert store.lease_acquired_outside_barrier
    assert len(store.leases) == 2
    assert store.leases[1].closed  # Registry temporary lease released after pin/pointer.
    assert not publisher_lease.closed  # Publisher still owns its independent handoff lease.
    catalog.close()
    assert publisher_lease.closed
