import hashlib
from pathlib import Path

from runtime.migration import MigrationScheduler, MigrationJob, MigrationState
from runtime.resmgr import ResMgr


def _data(n: int = 1000) -> bytes:
    return ("x" * n).encode()[:n] if False else bytes(range(256)) * (n // 256 + 1)[:n]


def test_basic_completes(tmp_path: Path) -> None:
    sched = MigrationScheduler(default_bytes_per_tick=10000)
    data = b"hello migration " * 10
    job = sched.create_job(obj_id="o1", from_tier="fast", to_tier="capacity", data=data)
    st = sched.run_to_completion(job.job_id)
    assert st == MigrationState.COMPLETED
    assert job.committed is True
    assert job.verified is True
    assert job.dst_hash == job.src_hash
    assert job.recyclable_at is not None


def test_rate_limiting_multiple_ticks(tmp_path: Path) -> None:
    data = b"a" * 1000
    sched = MigrationScheduler(default_bytes_per_tick=100)
    job = sched.create_job(obj_id="o", from_tier="fast", to_tier="capacity", data=data, bytes_per_tick=100)
    # tick until complete, count ticks
    ticks = 0
    while job.state not in (MigrationState.COMPLETED, MigrationState.FAILED):
        sched.tick()
        ticks += 1
        if ticks > 1000:
            break
    assert job.state == MigrationState.COMPLETED
    # 1000 bytes / 100 per tick = 10 ticks minimum
    assert ticks >= 10


def test_pause_resumes(tmp_path: Path) -> None:
    data = b"b" * 500
    sched = MigrationScheduler(default_bytes_per_tick=50)
    job = sched.create_job(obj_id="o", from_tier="fast", to_tier="capacity", data=data, bytes_per_tick=50)
    # tick a bit
    for _ in range(3):
        sched.tick()
    assert job.copied_bytes > 0 and job.copied_bytes < 500
    sched.pause(job.job_id)
    before = job.copied_bytes
    for _ in range(5):
        sched.tick()
    assert job.copied_bytes == before
    assert job.state == MigrationState.PAUSED
    sched.resume(job.job_id)
    assert job.state == MigrationState.RUNNING
    sched.run_to_completion(job.job_id)
    assert job.state == MigrationState.COMPLETED


def test_global_pause(tmp_path: Path) -> None:
    data = b"c" * 200
    sched = MigrationScheduler(default_bytes_per_tick=50)
    job = sched.create_job(obj_id="o", from_tier="fast", to_tier="capacity", data=data, bytes_per_tick=50)
    sched.tick()
    sched.pause_all("game mode")
    assert sched.global_paused is True
    before = job.copied_bytes
    sched.tick()
    assert job.copied_bytes == before
    sched.resume_all()
    sched.run_to_completion(job.job_id)
    assert job.state == MigrationState.COMPLETED


def test_cancel_rolls_back(tmp_path: Path) -> None:
    data = b"d" * 500
    sched = MigrationScheduler(default_bytes_per_tick=50)
    job = sched.create_job(obj_id="o", from_tier="fast", to_tier="capacity", data=data, bytes_per_tick=50)
    for _ in range(2):
        sched.tick()
    assert job.copied_bytes > 0
    sched.cancel(job.job_id)
    assert job.state == MigrationState.CANCELLED
    assert job.rolled_back is True
    assert job.committed is False
    assert job.copied_bytes == 0


def test_verification_failure_rollback(tmp_path: Path) -> None:
    data = b"e" * 200
    sched = MigrationScheduler(default_bytes_per_tick=10000)
    job = sched.create_job(obj_id="o", from_tier="fast", to_tier="capacity", data=data, verify_ok=False)
    st = sched.run_to_completion(job.job_id)
    assert st == MigrationState.FAILED
    assert job.rolled_back is True
    assert job.committed is False
    assert job.error == "verification failed"


def test_copy_failure_injected(tmp_path: Path) -> None:
    data = b"f" * 200
    sched = MigrationScheduler(default_bytes_per_tick=50)
    job = sched.create_job(obj_id="o", from_tier="fast", to_tier="capacity", data=data,
                           bytes_per_tick=50, fail_at_byte=120)
    st = sched.run_to_completion(job.job_id)
    assert st == MigrationState.FAILED
    assert job.rolled_back is True
    assert job.error == "injected copy failure"


def test_hash_mismatch_rollback(tmp_path: Path) -> None:
    data = b"g" * 200
    sched = MigrationScheduler(default_bytes_per_tick=10000)
    job = sched.create_job(obj_id="o", from_tier="fast", to_tier="capacity", data=data)
    # tamper dst by overriding copier? Instead use verify_ok True but corrupt data mid-flight via subclass
    # Simulate by setting a custom copier that flips a byte on last chunk
    original = job.data
    flipped = bytearray(original)
    flipped[0] ^= 1
    # make job data differ? Instead inject via a copier that returns corrupted bytes for final chunk
    # Simpler: mark verify_ok True but replace src_hash with wrong value by tampering job after creation
    job.src_hash = "0" * 64
    st = sched.run_to_completion(job.job_id)
    assert st == MigrationState.FAILED
    assert job.error == "hash mismatch"
    assert job.rolled_back is True


def test_atomic_commit_callback(tmp_path: Path) -> None:
    data = b"h" * 100
    committed_flag = {"v": False}
    def on_commit(j):
        committed_flag["v"] = True
    sched = MigrationScheduler(default_bytes_per_tick=10000)
    job = sched.create_job(obj_id="o", from_tier="fast", to_tier="capacity", data=data, on_commit=on_commit)
    sched.run_to_completion(job.job_id)
    assert committed_flag["v"] is True
    assert job.committed is True


def test_commit_callback_failure_rolls_back(tmp_path: Path) -> None:
    data = b"i" * 100
    def on_commit(j):
        raise RuntimeError("manifest write failed")
    sched = MigrationScheduler(default_bytes_per_tick=10000)
    job = sched.create_job(obj_id="o", from_tier="fast", to_tier="capacity", data=data, on_commit=on_commit)
    st = sched.run_to_completion(job.job_id)
    assert st == MigrationState.FAILED
    assert job.rolled_back is True
    assert job.committed is False


def test_recyclable_delay_and_gc(tmp_path: Path) -> None:
    data = b"j" * 50
    sched = MigrationScheduler(default_bytes_per_tick=10000)
    job = sched.create_job(obj_id="o", from_tier="fast", to_tier="capacity", data=data, commit_delay_s=10.0)
    now = 1000.0
    # run with explicit now by ticking manually not possible (run uses time.time). Use tick with now.
    sched.tick(now=now)
    assert job.state == MigrationState.COMPLETED
    assert job.recyclable_at == now + 10.0
    # not recyclable yet
    assert sched.recyclable_extents(now=now) == []
    # after delay
    assert len(sched.recyclable_extents(now=now + 10.0)) == 1
    freed = sched.gc_recyclable(now=now + 10.0)
    assert job.job_id in freed


def test_resmgr_schedule_and_run(tmp_path: Path) -> None:
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.place("o", "DURABLE", 10)
    before_tier = r._objects["o"]["tier"]
    data = b"k" * 100
    res = r.schedule_migration("o", "capacity", data, bytes_per_tick=10000)
    assert res["ok"] is True
    jid = res["job_id"]
    assert r.migration_status(jid)["state"] == "pending"
    st = r.run_migration(jid)
    assert st == "completed"
    assert r._objects["o"]["tier"] == "capacity"
    assert r.migration_status(jid)["committed"] is True


def test_resmgr_migration_failure_keeps_tier(tmp_path: Path) -> None:
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.place("o", "DURABLE", 10)
    original_tier = r._objects["o"]["tier"]
    data = b"l" * 100
    res = r.schedule_migration("o", "capacity", data, bytes_per_tick=10000, verify_ok=False)
    jid = res["job_id"]
    st = r.run_migration(jid)
    assert st == "failed"
    assert r._objects["o"]["tier"] == original_tier


def test_resmgr_pause_cancel(tmp_path: Path) -> None:
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.place("o", "DURABLE", 10)
    data = b"m" * 500
    res = r.schedule_migration("o", "capacity", data, bytes_per_tick=50)
    jid = res["job_id"]
    r.tick_migrations()
    r.pause_migration(jid)
    assert r.migration_status(jid)["paused"] is True
    r.cancel_migration(jid)
    assert r.migration_status(jid)["state"] == "cancelled"


def test_resmgr_pause_all(tmp_path: Path) -> None:
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.place("o1", "DURABLE", 10)
    r.place("o2", "DURABLE", 10)
    r.schedule_migration("o1", "capacity", b"n" * 200, bytes_per_tick=50)
    r.schedule_migration("o2", "capacity", b"o" * 200, bytes_per_tick=50)
    r.tick_migrations()
    r.pause_all_migrations("game mode")
    # ticks should not progress
    before = [r.migration_status(j)["copied_bytes"] for j in r.migration_scheduler.list_jobs()]
    r.tick_migrations()
    after = [r.migration_status(j)["copied_bytes"] for j in r.migration_scheduler.list_jobs()]
    assert before == after
    r.resume_all_migrations()
    for j in r.migration_scheduler.list_jobs():
        r.run_migration(j)
    for j in r.migration_scheduler.list_jobs():
        assert r.migration_status(j)["state"] == "completed"


def test_unknown_object_schedule_fails(tmp_path: Path) -> None:
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    res = r.schedule_migration("nope", "capacity", b"x")
    assert res["ok"] is False


def test_status_unknown_job(tmp_path: Path) -> None:
    sched = MigrationScheduler()
    assert sched.status("nope")["ok"] is False
