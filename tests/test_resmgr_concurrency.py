from concurrent.futures import ThreadPoolExecutor

from runtime.resmgr import ResMgr


def test_concurrent_place_never_overcommits_resource_ledger():
    resmgr = ResMgr(raw_capacity_bytes=10_000)
    ids = [f"object-{i}" for i in range(200)]

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(
            lambda oid: resmgr.place(oid, "DURABLE", 100), ids
        ))

    accepted = [r for r in results if r.get("ok")]
    assert len(accepted) == 97  # A = 10,000 - 3% reserved = 9,700
    assert resmgr.used_bytes() == 9_700
    assert resmgr.available_bytes() == 0
    assert resmgr.verify_conservation()


def test_concurrent_reserve_and_release_preserve_inflight_conservation():
    resmgr = ResMgr(raw_capacity_bytes=10_000)
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(lambda _: resmgr.reserve(100), range(200)))

    accepted = sum(1 for r in results if r.get("ok"))
    assert accepted == 97
    assert resmgr.inflight_bytes() == 9_700
    assert resmgr.verify_conservation()

    with ThreadPoolExecutor(max_workers=16) as pool:
        released = list(pool.map(lambda _: resmgr.release_reservation(100), range(accepted)))
    assert all(r.get("ok") for r in released)
    assert resmgr.inflight_bytes() == 0
    assert resmgr.verify_conservation()


def test_concurrent_reclaim_of_same_object_is_idempotent():
    resmgr = ResMgr(raw_capacity_bytes=10_000)
    assert resmgr.place("shared", "LATENCY", 256, regenerable=True)["ok"]

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(lambda _: resmgr.reclaim(["shared"]), range(64)))

    assert sum("shared" in r["reclaimed"] for r in results) == 1
    assert resmgr.regenerable_bytes() == 0
    assert resmgr.verify_conservation()


def test_run_migration_uses_facade_and_preserves_accounting():
    resmgr = ResMgr(raw_capacity_bytes=10_000)
    assert resmgr.place("migrating", "DURABLE", 100)["ok"]
    scheduled = resmgr.schedule_migration(
        "migrating", "capacity", b"x" * 100, bytes_per_tick=10,
    )
    assert scheduled["ok"]

    state = resmgr.run_migration(scheduled["job_id"], max_ticks=32)

    assert state == "completed"
    assert resmgr._objects["migrating"]["tier"] == "capacity"
    assert resmgr.migration_status(scheduled["job_id"])["committed"] is True
    assert resmgr.verify_conservation()


def test_run_migration_zero_tick_budget_does_not_advance_job():
    resmgr = ResMgr(raw_capacity_bytes=10_000)
    assert resmgr.place("pending", "DURABLE", 100)["ok"]
    scheduled = resmgr.schedule_migration(
        "pending", "capacity", b"x" * 100, bytes_per_tick=10,
    )

    state = resmgr.run_migration(scheduled["job_id"], max_ticks=0)

    assert state == "pending"
    assert resmgr.migration_status(scheduled["job_id"])["copied_bytes"] == 0


def test_child_manager_views_are_detached_and_read_only():
    resmgr = ResMgr(raw_capacity_bytes=10_000)
    assert resmgr.place("viewed", "DURABLE", 10)["ok"]
    staged = resmgr.stage_update(roots={"system": "v1"}, data=b"payload")
    assert staged["ok"]

    view = resmgr.update_manager
    detached_current = view.current
    detached_current.verified = False
    detached_versions = view.versions
    detached_versions[staged["version_id"]].status = "tampered"

    assert resmgr.update_status(staged["version_id"])["status"] == "staged"
    try:
        view.current = detached_current
    except AttributeError:
        pass
    else:
        raise AssertionError("child view accepted attribute mutation")

    migration_view = resmgr.migration_scheduler
    try:
        migration_view.jobs = {}
    except AttributeError:
        pass
    else:
        raise AssertionError("migration view exposed mutable scheduler state")


def test_injected_migration_scheduler_is_cloned_and_must_be_empty():
    from runtime.migration import MigrationScheduler

    supplied = MigrationScheduler(default_bytes_per_tick=17)
    resmgr = ResMgr(raw_capacity_bytes=10_000, migration_scheduler=supplied)
    supplied.default_bytes_per_tick = 999
    supplied.create_job(obj_id="external", from_tier="a", to_tier="b", data=b"x")

    assert resmgr._migration_scheduler.default_bytes_per_tick == 17
    assert resmgr.migration_scheduler.list_jobs() == []

    supplied_with_jobs = MigrationScheduler()
    supplied_with_jobs.create_job(obj_id="external", from_tier="a", to_tier="b", data=b"x")
    try:
        ResMgr(raw_capacity_bytes=10_000, migration_scheduler=supplied_with_jobs)
    except ValueError as exc:
        assert "must be empty" in str(exc)
    else:
        raise AssertionError("ResMgr accepted a scheduler with externally owned jobs")
