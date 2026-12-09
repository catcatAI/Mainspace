import hashlib
import json
from pathlib import Path

import pytest

from runtime.demo_bundled_apps_v2 import BUILTIN_DEMO_APPS
from runtime.demo_checkpoint import (
    DemoCheckpointError, DemoCheckpointManager, DemoCheckpointStore,
)
from runtime.demo_contracts import (
    DEMO_CHECKPOINT_SCHEMA, DemoAppCheckpoint, DemoCheckpointEnvelope,
)
from runtime.demo_host import MainspaceDemoHost


class FakeRuntime:
    def __init__(self, root):
        self.root = root
        self.state = type("State", (), {"value": "READY"})()
    def start(self, mode="software"):
        return {"ok": True}
    def stop(self, mode="drain", reason=""):
        return {"ok": True, "clean": True}


class FakeClock:
    def __init__(self):
        self.monotonic_value = 100.0
        self.wall_value = 1_800_000_000_000_000_000
    def monotonic(self):
        return self.monotonic_value
    def wall(self):
        self.wall_value += 1_000_000
        return self.wall_value
    def advance(self, seconds):
        self.monotonic_value += seconds
        self.wall_value += int(seconds * 1_000_000_000)


def make_host(root):
    host = MainspaceDemoHost(
        root, runtime_factory=FakeRuntime, bundled_apps=BUILTIN_DEMO_APPS,
    )
    host.start()
    return host


def make_envelope(generation, *, owner="mainspace-demo-host", previous=None,
                  workspace_hash=None):
    workspace_hash = workspace_hash or hashlib.sha256(b"workspace").hexdigest()
    payload = b"{}"
    state = DemoAppCheckpoint(
        "org.mainspace.text-editor", "1.0.0", "text-document/1",
        payload, hashlib.sha256(payload).hexdigest(),
    )
    return DemoCheckpointEnvelope(
        schema_version=DEMO_CHECKPOINT_SCHEMA,
        owner_id=owner, owner_generation=1, generation=generation,
        created_at_unix_ns=1_800_000_000_000_000_000 + generation,
        workspace_revision=int(workspace_hash[:16], 16),
        workspace_manifest_sha256=workspace_hash,
        app_states=(state,), previous_generation=previous,
    )


def test_checkpoint_store_publish_readback_and_previous_generation_fallback(tmp_path):
    store = DemoCheckpointStore(tmp_path / "checkpoints")
    first = make_envelope(1)
    second = make_envelope(2, previous=1)
    assert store.publish(first) == first
    assert store.publish(second) == second
    assert store.load_latest() == second

    current_path = tmp_path / "checkpoints" / "generation-00000000000000000002.json"
    current_path.write_text("{corrupt", encoding="utf-8")
    assert store.load_latest() == first


def test_checkpoint_store_falls_back_to_previous_pointer_when_latest_pointer_is_corrupt(tmp_path):
    store = DemoCheckpointStore(tmp_path / "checkpoints")
    first = make_envelope(1)
    second = make_envelope(2, previous=1)
    store.publish(first)
    store.publish(second)
    (tmp_path / "checkpoints" / "latest.json").write_text("not-json", encoding="utf-8")
    assert store.load_latest() == first


def test_checkpoint_store_rejects_stale_generation_and_previous_reference(tmp_path):
    store = DemoCheckpointStore(tmp_path / "checkpoints")
    store.publish(make_envelope(1))
    with pytest.raises(DemoCheckpointError):
        store.publish(make_envelope(3, previous=1))
    with pytest.raises(DemoCheckpointError):
        store.publish(make_envelope(2, previous=None))


def test_checkpoint_pointer_publication_failure_preserves_previous_generation(tmp_path, monkeypatch):
    store = DemoCheckpointStore(tmp_path / "checkpoints")
    first = make_envelope(1)
    store.publish(first)
    original = store._atomic_publish

    def fail_latest(final_path, data, *, exclusive):
        if final_path.name == "latest.json":
            raise OSError("injected pointer publication failure")
        return original(final_path, data, exclusive=exclusive)

    monkeypatch.setattr(store, "_atomic_publish", fail_latest)
    with pytest.raises(OSError):
        store.publish(make_envelope(2, previous=1))
    assert store.load_latest() == first


def test_checkpoint_manager_default_interval_manual_save_and_periodic_deadline(tmp_path):
    clock = FakeClock()
    host = make_host(tmp_path / "demo")
    try:
        manager = DemoCheckpointManager(
            host, host.paths.root / "checkpoints",
            wall_clock_ns=clock.wall, monotonic=clock.monotonic,
        )
        assert manager.enabled is True
        assert manager.interval_minutes == 30
        assert manager.tick() is None
        first = manager.save_now("manual")
        assert first["generation"] == 1
        assert first["pending"] is False
        clock.advance(30 * 60)
        assert manager.tick() is None  # no dirty owner state; timer is rescheduled
        manager.mark_dirty()
        clock.advance(30 * 60)
        clock.advance(1)
        periodic = manager.tick()
        assert periodic["generation"] == 2
        assert periodic["pending"] is False
    finally:
        assert host.close().clean


def test_checkpoint_interval_settings_validate_and_survive_manager_restart(tmp_path):
    host = make_host(tmp_path / "demo")
    try:
        manager = DemoCheckpointManager(host, host.paths.root / "checkpoints")
        configured = manager.configure(enabled=False, interval_minutes=45)
        assert configured["enabled"] is False
        assert configured["interval_minutes"] == 45
        with pytest.raises(ValueError):
            manager.configure(enabled=True, interval_minutes=9)
        with pytest.raises(ValueError):
            manager.configure(enabled=True, interval_minutes=True)
        second = DemoCheckpointManager(host, host.paths.root / "checkpoints")
        assert second.enabled is False
        assert second.interval_minutes == 45
    finally:
        assert host.close().clean


def test_failed_checkpoint_does_not_advance_generation_or_last_success(tmp_path, monkeypatch):
    clock = FakeClock()
    host = make_host(tmp_path / "demo")
    try:
        manager = DemoCheckpointManager(
            host, host.paths.root / "checkpoints",
            wall_clock_ns=clock.wall, monotonic=clock.monotonic,
        )
        first = manager.save_now()
        previous_success = first["last_success_at_unix_ns"]
        original = manager.store._atomic_publish

        def fail_pointer(final_path, data, *, exclusive):
            if final_path.name == "latest.json":
                raise OSError("simulated pointer failure")
            return original(final_path, data, exclusive=exclusive)

        monkeypatch.setattr(manager.store, "_atomic_publish", fail_pointer)
        failed = manager.save_now()
        assert failed["generation"] == 1
        assert failed["last_success_at_unix_ns"] == previous_success
        assert failed["pending"] is True
        assert failed["last_error"]
        assert manager.store.load_latest().generation == 1
    finally:
        assert host.close().clean


def test_owner_mismatch_blocks_checkpoint_publication(tmp_path):
    host = make_host(tmp_path / "demo")
    try:
        store = DemoCheckpointStore(host.paths.root / "checkpoints")
        store.publish(make_envelope(1, owner="different-owner"))
        manager = DemoCheckpointManager(host, host.paths.root / "checkpoints")
        assert manager.recovery_status == "owner_mismatch"
        result = manager.save_now()
        assert result["generation"] == 0
        assert result["pending"] is True
        assert "owner mismatch" in result["last_error"]
        assert store.load_latest().owner_id == "different-owner"
    finally:
        assert host.close().clean


def test_workspace_manifest_change_is_reported_without_rollback(tmp_path):
    root = tmp_path / "demo"
    host = make_host(root)
    try:
        manager = DemoCheckpointManager(host, host.paths.root / "checkpoints")
        manager.save_now()
        path = host.workspace_owner
        from runtime.demo_contracts import DemoWorkspacePath
        path.write_file(DemoWorkspacePath(host.workspace_ref, ("new.txt",)), b"current user data")
        restarted_manager = DemoCheckpointManager(host, host.paths.root / "checkpoints")
        assert restarted_manager.recovery_status == "workspace_changed_since_checkpoint"
        assert path.read_file(DemoWorkspacePath(host.workspace_ref, ("new.txt",))) == b"current user data"
        assert "not rolled back" in restarted_manager.last_error
        updated = restarted_manager.save_now()
        assert updated["generation"] == 2
        assert updated["recovery_status"] == "verified"
    finally:
        assert host.close().clean


def test_checkpoint_status_discloses_local_only_guarantee(tmp_path):
    host = make_host(tmp_path / "demo")
    try:
        manager = DemoCheckpointManager(host, host.paths.root / "checkpoints")
        assert "not power-loss durable" in manager.status()["guarantee"]
    finally:
        assert host.close().clean


def test_app_schema_mismatch_is_reported_without_resurrecting_instances(tmp_path):
    host = make_host(tmp_path / "demo")
    try:
        store = DemoCheckpointStore(host.paths.root / "checkpoints")
        manifest = host.workspace_owner.snapshot_manifest()
        payload = b"{}"
        old_state = DemoAppCheckpoint(
            "org.mainspace.text-editor", "1.0.0", "text-document/1",
            payload, hashlib.sha256(payload).hexdigest(),
        )
        old = DemoCheckpointEnvelope(
            schema_version=DEMO_CHECKPOINT_SCHEMA, owner_id=host.workspace_ref.owner_id,
            owner_generation=host.workspace_ref.generation, generation=1,
            created_at_unix_ns=1_800_000_000_000_000_001,
            workspace_revision=manifest.revision,
            workspace_manifest_sha256=manifest.sha256,
            app_states=(old_state,), previous_generation=None,
        )
        store.publish(old)
        manager = DemoCheckpointManager(host, host.paths.root / "checkpoints")
        assert manager.recovery_status == "app_schema_mismatch"
        assert manager.generation == 1
        assert manager.save_now()["generation"] == 2
    finally:
        assert host.close().clean



def test_restart_deadline_is_relative_to_last_successful_checkpoint(tmp_path):
    clock = FakeClock()
    root = tmp_path / "demo"
    first_host = make_host(root)
    try:
        first = DemoCheckpointManager(
            first_host, first_host.paths.root / "checkpoints",
            wall_clock_ns=clock.wall, monotonic=clock.monotonic,
        )
        first.save_now("manual")
    finally:
        assert first_host.close().clean

    clock.advance(20 * 60)
    second_host = make_host(root)
    try:
        second = DemoCheckpointManager(
            second_host, second_host.paths.root / "checkpoints",
            wall_clock_ns=clock.wall, monotonic=clock.monotonic,
        )
        second.mark_dirty()
        clock.advance(10 * 60 - 1)
        assert second.tick() is None
        clock.advance(1)
        result = second.tick()
        assert result["generation"] == 2
    finally:
        assert second_host.close().clean
