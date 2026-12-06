import ast
from pathlib import Path

import pytest

from runtime.keyrotation import KeyedObject, KeyRotationManager
from runtime.migration import MigrationScheduler
from runtime.resmgr import ResMgr
from runtime.update import UpdateManager


def test_migration_submit_and_callback_configuration_do_not_return_live_job():
    scheduler = MigrationScheduler()
    job_id = scheduler.submit_job(
        obj_id="obj-1", from_tier="reliable", to_tier="capacity", data=b"payload"
    )
    assert isinstance(job_id, str)
    assert scheduler.set_callbacks(job_id, on_commit_operation=lambda _job: None)
    status = scheduler.status(job_id)
    assert status["job_id"] == job_id
    status["state"] = "forged"
    assert scheduler.status(job_id)["state"] != "forged"
    assert scheduler.is_empty() is False


def test_key_rotation_submit_and_terminal_results_are_detached():
    manager = KeyRotationManager(default_bytes_per_tick=16)
    job_id = manager.submit_job(
        scope="test", old_key="old", new_key="new",
        objects=[KeyedObject(obj_id="o1", key_id="old", data=b"secret")],
    )
    assert isinstance(job_id, str)
    committed = []
    assert manager.set_callbacks(job_id, on_commit=lambda job: committed.append(job.job_id))
    for _ in range(20):
        state = manager.status(job_id)["state"]
        if state in {"completed", "failed", "cancelled", "rolled_back"}:
            break
        manager.tick(job_id)
    assert committed == [job_id]
    results = manager.terminal_object_results(job_id)
    assert results and results[0].key_id == "new"
    assert manager.status(job_id)["state"] == "completed"


def test_update_verification_snapshot_is_detached_and_revalidated():
    manager = UpdateManager()
    staged = manager.stage(roots={"system": "v1"}, data=b"payload", version_id="v1")
    assert staged["ok"]
    snapshot, token, error = manager.capture_verification_snapshot("v1")
    assert error is None
    snapshot.roots["system"] = "forged"
    snapshot.size = 999
    result = manager.apply_verification_result("v1", token, True)
    assert result["ok"]
    assert manager.versions["v1"].roots["system"] == "v1"
    assert manager.versions["v1"].size == len(b"payload")

    snapshot2, token2, error2 = manager.capture_verification_snapshot("v1")
    assert error2 is None
    manager.versions["v1"].size += 1  # simulate an unexpected concurrent owner-side mutation
    stale = manager.apply_verification_result("v1", token2, True)
    assert not stale["ok"] and "changed" in stale["reason"]


def test_resmgr_verifier_runs_on_detached_snapshot_and_cannot_mutate_live_version():
    mgr = ResMgr(root=None, raw_capacity_bytes=100_000)
    assert mgr.stage_update(roots={"system": "v1"}, data=b"payload", version_id="v1")["ok"]

    def verifier(snapshot):
        snapshot.roots["system"] = "attacker-change"
        snapshot.data = b"changed"
        snapshot.size = 1
        return True

    assert mgr.verify_update("v1", verifier=verifier)["ok"]
    observed = mgr.update_manager.versions["v1"]
    assert observed.roots["system"] == "v1"
    assert observed.size == len(b"payload")


def test_resmgr_child_state_access_uses_owner_apis_not_mutable_child_maps():
    source = (Path("runtime/resmgr.py").read_text()
              + Path("runtime/resmgr_migration.py").read_text()
              + Path("runtime/resmgr_quarantine.py").read_text())
    forbidden = (
        "_migration_scheduler.jobs", "_key_rotation.jobs", "_scrubber.blobs",
        "_scrubber._order", "_update_manager.versions",
        "_snapshot_store.operation_journal", "_gc.operation_journal",
        "_update_manager.operation_journal",
    )
    for access in forbidden:
        assert access not in source, access
    assert "operation_observations()" in source
    assert "capture_verification_snapshot(" in source
    assert "submit_job(" in source
