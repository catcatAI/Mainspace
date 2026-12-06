import pytest

from runtime.migration import (
    MigrationCapacityError,
    MigrationScheduler,
    MigrationState,
)
from runtime.resmgr import ResMgr


def test_active_and_retained_admission_reject_before_any_publication():
    scheduler = MigrationScheduler(max_active_jobs=1, max_retained_jobs=2)
    first = scheduler.create_job(
        obj_id="a", from_tier="fast", to_tier="slow", data=b"a" * 4,
    )
    generation_before = scheduler._next_generation
    order_before = scheduler.list_jobs()
    with pytest.raises(MigrationCapacityError, match="active"):
        scheduler.submit_job(obj_id="b", from_tier="fast", to_tier="slow", data=b"b")
    assert scheduler._next_generation == generation_before
    assert scheduler.list_jobs() == order_before
    assert scheduler.capacity()["active_jobs"] == 1

    scheduler.cancel(first.job_id)
    second = scheduler.create_job(
        obj_id="b", from_tier="fast", to_tier="slow", data=b"b",
    )
    with pytest.raises(MigrationCapacityError, match="retained"):
        scheduler.submit_job(obj_id="c", from_tier="fast", to_tier="slow", data=b"c")
    assert scheduler.list_jobs() == [first.job_id, second.job_id]


def test_three_times_payload_reservation_and_aggregate_backpressure():
    scheduler = MigrationScheduler(
        max_job_payload_bytes=8,
        max_retained_payload_bytes=30,
    )
    first = scheduler.create_job(
        obj_id="a", from_tier="fast", to_tier="slow", data=b"a" * 6,
    )
    assert scheduler.capacity()["reserved_payload_bytes"] == 18
    generation_before = scheduler._next_generation
    with pytest.raises(MigrationCapacityError, match="payload"):
        scheduler.submit_job(obj_id="b", from_tier="fast", to_tier="slow", data=b"b" * 5)
    assert scheduler._next_generation == generation_before
    assert scheduler.list_jobs() == [first.job_id]
    with pytest.raises(MigrationCapacityError, match="per-job"):
        scheduler.submit_job(obj_id="large", from_tier="fast", to_tier="slow", data=b"x" * 9)


def test_invalid_payload_length_and_mutable_data_are_rejected_before_publish():
    scheduler = MigrationScheduler()
    with pytest.raises(ValueError, match="total_bytes"):
        scheduler.create_job(
            obj_id="bad-length", from_tier="a", to_tier="b",
            data=b"abc", total_bytes=4,
        )
    with pytest.raises(TypeError, match="immutable bytes"):
        scheduler.create_job(
            obj_id="mutable", from_tier="a", to_tier="b",
            data=bytearray(b"abc"),
        )
    assert scheduler.list_jobs() == []
    assert scheduler._next_generation == 1


def test_paused_jobs_still_consume_active_capacity():
    scheduler = MigrationScheduler(max_active_jobs=1)
    job = scheduler.create_job(
        obj_id="paused", from_tier="a", to_tier="b", data=b"x" * 8,
        bytes_per_tick=1,
    )
    scheduler.tick(now=1.0)
    assert job.state is MigrationState.RUNNING
    assert scheduler.pause(job.job_id)
    assert job.state is MigrationState.PAUSED
    with pytest.raises(MigrationCapacityError, match="active"):
        scheduler.submit_job(obj_id="other", from_tier="a", to_tier="b", data=b"y")


def test_failed_terminal_releases_payload_but_keeps_queryable_metadata_until_ack():
    scheduler = MigrationScheduler()
    job = scheduler.create_job(
        obj_id="failure", from_tier="a", to_tier="b", data=b"payload",
        verify_ok=False,
    )
    scheduler.run_to_completion(job.job_id)
    assert job.state is MigrationState.FAILED
    assert job.data == b""
    assert job.dst == bytearray()
    assert scheduler.capacity()["reserved_payload_bytes"] == 0
    status = scheduler.status(job.job_id)
    assert status["state"] == "failed"
    assert status["total_bytes"] == len(b"payload")
    assert job.src_hash
    assert job.on_commit is None and job.on_rollback is None
    assert scheduler.acknowledge_terminal(job.job_id)
    assert scheduler.status(job.job_id) == {"ok": False, "reason": "unknown job"}


def test_completed_payload_waits_for_recyclable_collection_before_release_and_ack():
    scheduler = MigrationScheduler()
    job = scheduler.create_job(
        obj_id="complete", from_tier="a", to_tier="b", data=b"payload",
        commit_delay_s=5.0,
    )
    scheduler.tick(now=100.0)
    assert job.state is MigrationState.COMPLETED
    assert job.data == b"payload"
    assert len(job.dst) == len(b"payload")
    assert scheduler.capacity()["reserved_payload_bytes"] == 3 * len(b"payload")
    assert scheduler.acknowledge_terminal(job.job_id) is False
    assert scheduler.gc_recyclable(now=104.9) == []
    assert job.data == b"payload"
    assert scheduler.gc_recyclable(now=105.0) == [job.job_id]
    assert job.data == b""
    assert job.dst == bytearray()
    assert scheduler.capacity()["reserved_payload_bytes"] == 0
    assert scheduler.acknowledge_terminal(job.job_id) is True


def test_pending_and_inflight_callback_actions_block_acknowledgement():
    scheduler = MigrationScheduler()
    called = []
    job = scheduler.create_job(
        obj_id="callback", from_tier="a", to_tier="b", data=b"x",
        on_commit=lambda snapshot: called.append(snapshot.job_id),
    )
    scheduler.tick(now=1.0, defer_callbacks=True)
    assert scheduler.acknowledge_terminal(job.job_id) is False
    action = scheduler.take_pending_callbacks()[0]
    assert scheduler.capacity()["pending_callbacks"] == 0
    assert scheduler.capacity()["inflight_callbacks"] == 1
    assert scheduler.acknowledge_terminal(job.job_id) is False
    assert scheduler.execute_callback(action) is None
    assert called == [job.job_id]
    assert scheduler.finalize_callback(action) is True
    assert job.state is MigrationState.COMPLETED
    assert scheduler.acknowledge_terminal(job.job_id) is False
    scheduler.gc_recyclable(now=1.0)
    assert scheduler.acknowledge_terminal(job.job_id) is True


def test_detached_callback_snapshot_and_callable_are_captured_at_prepare():
    scheduler = MigrationScheduler()
    seen = []

    def original(snapshot, operation_id):
        seen.append((snapshot.data, bytes(snapshot.dst), operation_id))

    def replacement(snapshot, operation_id):
        raise AssertionError("callback must be captured during prepare")

    job = scheduler.create_job(
        obj_id="snapshot", from_tier="a", to_tier="b", data=b"snapshot-data",
        on_commit_operation=original,
    )
    scheduler.tick(now=2.0, defer_callbacks=True)
    action = scheduler.take_pending_callbacks()[0]
    job.on_commit_operation = replacement
    job.data = b"mutated-live-data"
    job.dst.clear()
    assert scheduler.execute_callback(action) is None
    assert seen == [(b"snapshot-data", b"snapshot-data", action["operation_id"])]
    assert scheduler.finalize_callback(action) is True


def test_resmgr_exposes_capacity_and_explicit_acknowledgement():
    mgr = ResMgr(
        raw_capacity_bytes=4096,
        migration_max_active_jobs=2,
        migration_max_retained_jobs=3,
        migration_max_job_payload_bytes=64,
        migration_max_retained_payload_bytes=192,
    )
    assert mgr.place("resmgr-cap", "DURABLE", 8)["ok"]
    scheduled = mgr.schedule_migration("resmgr-cap", "capacity", b"12345678")
    assert scheduled["ok"]
    assert mgr.migration_capacity()["active_jobs"] == 1
    assert mgr.migration_scheduler.capacity()["reserved_payload_bytes"] == 24
    assert mgr.run_migration(scheduled["job_id"]) == "completed"
    assert mgr.acknowledge_migration(scheduled["job_id"]) is False
    assert mgr.gc_migrations() == [scheduled["job_id"]]
    assert mgr.acknowledge_migration(scheduled["job_id"]) is True
    assert mgr.migration_status(scheduled["job_id"]) == {"ok": False, "reason": "unknown job"}


def test_resmgr_capacity_backpressure_returns_failure_without_partial_job():
    mgr = ResMgr(
        raw_capacity_bytes=4096,
        migration_max_active_jobs=1,
        migration_max_job_payload_bytes=8,
        migration_max_retained_payload_bytes=24,
    )
    assert mgr.place("first", "DURABLE", 8)["ok"]
    assert mgr.place("second", "DURABLE", 8)["ok"]
    first = mgr.schedule_migration("first", "capacity", b"12345678")
    before = mgr.migration_capacity()
    rejected = mgr.schedule_migration("second", "capacity", b"x")
    assert rejected["ok"] is False
    assert "active" in rejected["reason"]
    after = mgr.migration_capacity()
    assert after == before
    assert mgr.migration_scheduler.list_jobs() == [first["job_id"]]
