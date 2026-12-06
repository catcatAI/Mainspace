import inspect

from runtime.migration import MigrationScheduler, MigrationState
from runtime.resmgr import ResMgr


def test_migration_imports_and_resmgr_wrapper_signatures_remain_stable():
    assert MigrationScheduler is not None
    expected = {
        "migrate": ("self", "obj_id", "to_tier"),
        "schedule_migration": ("self", "obj_id", "to_tier", "data", "kw"),
        "tick_migrations": ("self", "now"),
        "migration_status": ("self", "job_id"),
        "run_migration": ("self", "job_id", "max_ticks"),
        "pause_migration": ("self", "job_id"),
        "resume_migration": ("self", "job_id"),
        "cancel_migration": ("self", "job_id"),
        "pause_all_migrations": ("self", "reason"),
        "resume_all_migrations": ("self",),
        "gc_migrations": ("self", "now"),
    }
    for name, parameters in expected.items():
        assert tuple(inspect.signature(getattr(ResMgr, name)).parameters) == parameters


def test_migration_status_shape_and_readonly_child_view_are_preserved():
    mgr = ResMgr(raw_capacity_bytes=4096)
    assert mgr.place("mig-view", "DURABLE", 8)["ok"]
    scheduled = mgr.schedule_migration("mig-view", "capacity", b"payload")
    assert set(scheduled) == {"ok", "job_id", "from", "to"}
    status = mgr.migration_status(scheduled["job_id"])
    assert set(status) == {
        "ok", "job_id", "obj_id", "from_tier", "to_tier", "state",
        "copied_bytes", "total_bytes", "progress", "verified", "committed",
        "rolled_back", "recyclable_at", "error", "paused", "cancelled",
        "generation", "commit_callback_applied", "rollback_callback_applied",
        "rollback_error", "pending_callback_phase",
    }
    assert mgr.migration_scheduler.list_jobs() == [scheduled["job_id"]]
    assert mgr.migration_scheduler.status(scheduled["job_id"]) == status
    try:
        _ = mgr.migration_scheduler.jobs
    except AttributeError:
        pass
    else:
        raise AssertionError("read-only migration view exposed live jobs")


def test_resmgr_migration_operation_callback_runs_unlocked_finalize_runs_locked():
    mgr = ResMgr(raw_capacity_bytes=4096)
    assert mgr.place("mig-lock", "DURABLE", 8)["ok"]
    scheduled = mgr.schedule_migration(
        "mig-lock", "capacity", b"payload", bytes_per_tick=64,
    )
    job = mgr._migration_scheduler.jobs[scheduled["job_id"]]
    original_finalize = job.on_commit_finalize
    phases = []

    def operation(snapshot, operation_id):
        assert not mgr._lock._is_owned()
        assert snapshot.job_id == job.job_id
        phases.append(("operation", operation_id))

    def finalize(snapshot, operation_id):
        assert mgr._lock._is_owned()
        phases.append(("finalize", operation_id))
        original_finalize(snapshot, operation_id)

    job.on_commit_operation = operation
    job.on_commit_finalize = finalize
    assert mgr.run_migration(job.job_id) == "completed"
    assert [phase for phase, _ in phases] == ["operation", "finalize"]
    assert phases[0][1] == phases[1][1]
    assert mgr.migration_status(job.job_id)["committed"] is True


def test_resmgr_migration_rollback_operation_unlocked_finalize_locked():
    mgr = ResMgr(raw_capacity_bytes=4096)
    assert mgr.place("mig-rollback-lock", "DURABLE", 8)["ok"]
    scheduled = mgr.schedule_migration(
        "mig-rollback-lock", "capacity", b"payload",
        bytes_per_tick=64, verify_ok=False,
    )
    job = mgr._migration_scheduler.jobs[scheduled["job_id"]]
    original_finalize = job.on_rollback_finalize
    phases = []

    def operation(snapshot, operation_id):
        assert not mgr._lock._is_owned()
        phases.append(("operation", operation_id))

    def finalize(snapshot, operation_id):
        assert mgr._lock._is_owned()
        phases.append(("finalize", operation_id))
        original_finalize(snapshot, operation_id)

    job.on_rollback_operation = operation
    job.on_rollback_finalize = finalize
    assert mgr.run_migration(job.job_id) == "failed"
    assert [phase for phase, _ in phases] == ["operation", "finalize"]
    assert phases[0][1] == phases[1][1]
    status = mgr.migration_status(job.job_id)
    assert status["rolled_back"] is True
    assert status["rollback_callback_applied"] is True


def test_migration_rollback_retry_and_global_pause_recovery_are_preserved():
    scheduler = MigrationScheduler(default_bytes_per_tick=128)
    attempts = {"count": 0}

    def rollback(_job, _operation_id):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise RuntimeError("temporary rollback callback failure")

    job = scheduler.create_job(
        obj_id="retry", from_tier="a", to_tier="b", data=b"x" * 32,
        verify_ok=False, on_rollback_operation=rollback,
    )
    scheduler.tick(now=10.0)
    assert job.state is MigrationState.ROLLING_BACK
    assert job.rollback_error == "temporary rollback callback failure"
    scheduler.pause_all("ordinary work paused")
    progressed = scheduler.tick(now=11.0)
    assert job.job_id in progressed
    assert job.state is MigrationState.FAILED
    assert job.rollback_callback_applied is True
    assert attempts["count"] == 2


def test_migration_stale_commit_action_is_compensated_after_cancel():
    scheduler = MigrationScheduler(default_bytes_per_tick=128)
    effects = {"commit": 0, "rollback": 0}
    job = scheduler.create_job(
        obj_id="stale", from_tier="a", to_tier="b", data=b"x" * 16,
        on_commit_operation=lambda _snapshot, _op: effects.__setitem__("commit", effects["commit"] + 1),
        on_rollback_operation=lambda _snapshot, _op: effects.__setitem__("rollback", effects["rollback"] + 1),
    )
    scheduler.tick(now=20.0, defer_callbacks=True)
    commit_action = scheduler.take_pending_callbacks()[0]
    assert commit_action["phase"] == "commit"
    assert scheduler.cancel(job.job_id, defer_callbacks=True)
    assert job.state is MigrationState.ROLLING_BACK
    error = scheduler.execute_callback(commit_action)
    assert scheduler.finalize_callback(commit_action, error)
    rollback_action = scheduler.take_pending_callbacks()[0]
    assert rollback_action["phase"] == "rollback"
    error = scheduler.execute_callback(rollback_action)
    assert scheduler.finalize_callback(rollback_action, error)
    assert job.state is MigrationState.CANCELLED
    assert job.committed is False
    assert effects == {"commit": 1, "rollback": 1}


def test_migration_recyclable_delay_and_collection_marker_are_preserved():
    mgr = ResMgr(raw_capacity_bytes=4096)
    assert mgr.place("mig-recycle", "DURABLE", 8)["ok"]
    scheduled = mgr.schedule_migration(
        "mig-recycle", "capacity", b"payload", bytes_per_tick=64,
        commit_delay_s=5.0,
    )
    job_id = scheduled["job_id"]
    assert job_id in mgr.tick_migrations(now=100.0)
    assert mgr.migration_status(job_id)["recyclable_at"] == 105.0
    assert mgr.gc_migrations(now=104.0) == []
    assert mgr.gc_migrations(now=105.0) == [job_id]
    assert mgr.migration_status(job_id)["recyclable_at"] is None
