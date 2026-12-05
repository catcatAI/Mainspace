import pytest

from runtime.resmgr import ResMgr


@pytest.mark.parametrize(
    "view_name, blocked_members",
    [
        ("migration_scheduler", ("create_job", "tick", "cancel", "jobs")),
        ("quarantine", ("quarantine", "restore", "delete", "items")),
        ("update_manager", ("stage", "verify", "commit", "rollback")),
        ("snapshot_store", ("create", "restore", "delete", "snapshots")),
        ("scrubber", ("register", "unregister", "tick", "blobs")),
        ("gc", ("register_blob", "unregister_blob", "sweep", "collect", "blobs")),
        ("key_rotation", ("create_job", "tick", "cancel", "jobs")),
        ("events", ("emit", "acknowledge", "events")),
    ],
)
def test_every_public_child_view_blocks_mutation_and_live_state_escape(view_name, blocked_members):
    mgr = ResMgr(raw_capacity_bytes=100_000)
    view = getattr(mgr, view_name)
    with pytest.raises(AttributeError):
        setattr(view, "injected", True)
    for member in blocked_members:
        with pytest.raises(AttributeError):
            getattr(view, member)


def test_child_view_fields_and_method_results_are_detached():
    mgr = ResMgr(raw_capacity_bytes=100_000)
    staged = mgr.stage_update(roots={"system": "v2"}, data=b"data", version_id="v2")
    assert staged["ok"]
    detached_root = mgr.update_manager.current
    detached_root.generation = 999
    assert mgr._update_manager.current.generation == 0

    created = mgr.create_snapshot(name="original", manifests=["m"], cost_bytes=3)
    assert created["ok"]
    detached_snapshot = mgr.snapshot_store.get(created["snapshot_id"])
    detached_snapshot.name = "tampered"
    assert mgr._snapshot_store.get(created["snapshot_id"]).name == "original"

    detached_gc_status = mgr.gc.status()
    detached_gc_status["stats"]["collected"] = 999
    assert mgr._gc.stats["collected"] == 0

    detached_scrub_status = mgr.scrubber.status()
    detached_scrub_status["stats"]["processed"] = 999
    assert mgr._scrubber.status()["stats"].get("processed", 0) != 999

    detached_versions = mgr.update_manager.versions
    detached_versions["v2"].status = "tampered"
    assert mgr._update_manager.versions["v2"].status == "staged"
