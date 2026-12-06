from runtime.migration import MigrationState
from runtime.resmgr import ResMgr
from runtime.resmgr_migration import ResMgrMigrationCoordinator


def test_resmgr_migration_coordinator_uses_parent_lock_without_owning_one():
    mgr = ResMgr(raw_capacity_bytes=4096)
    coordinator = mgr._migration_coordinator
    assert isinstance(coordinator, ResMgrMigrationCoordinator)
    assert coordinator._parent_lock is mgr._lock
    assert not hasattr(coordinator, "_lock")
    assert coordinator._scheduler is mgr._migration_scheduler
    assert coordinator._operation_journal is mgr._migration_operation_journal


def test_resmgr_facade_delegates_schedule_tick_and_preserves_commit_effect():
    mgr = ResMgr(raw_capacity_bytes=4096)
    assert mgr.place("coordinator-commit", "DURABLE", 8)["ok"]
    scheduled = mgr.schedule_migration("coordinator-commit", "capacity", b"payload")
    assert scheduled["ok"]
    job = mgr._migration_scheduler.jobs[scheduled["job_id"]]
    observed = []

    def extension(snapshot, operation_id):
        assert not mgr._lock._is_owned()
        observed.append((snapshot.job_id, operation_id))

    job.on_commit_operation = extension
    progressed = mgr.tick_migrations(now=10.0)
    assert scheduled["job_id"] in progressed
    assert observed == [(scheduled["job_id"], f"migration:{scheduled['job_id']}:g{job.generation}:commit")]
    assert job.state is MigrationState.COMPLETED
    assert mgr._ledger.get_object("coordinator-commit").tier == "capacity"
    assert mgr._migration_operation_journal.events()[-1].action == "commit"


def test_resmgr_coordinator_cancel_runs_rollback_extension_unlocked():
    mgr = ResMgr(raw_capacity_bytes=4096)
    assert mgr.place("coordinator-cancel", "DURABLE", 8)["ok"]
    scheduled = mgr.schedule_migration(
        "coordinator-cancel", "capacity", b"payload", bytes_per_tick=1,
    )
    assert scheduled["ok"]
    job = mgr._migration_scheduler.jobs[scheduled["job_id"]]
    mgr.tick_migrations(now=20.0)
    observed = []

    def rollback(snapshot, operation_id):
        assert not mgr._lock._is_owned()
        observed.append((snapshot.job_id, operation_id))

    job.on_rollback_operation = rollback
    assert mgr.cancel_migration(job.job_id)
    assert observed == [(job.job_id, f"migration:{job.job_id}:g{job.generation}:rollback")]
    assert job.state is MigrationState.CANCELLED
    assert mgr._ledger.get_object("coordinator-cancel").tier == "reliable"
