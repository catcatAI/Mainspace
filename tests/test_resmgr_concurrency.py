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
