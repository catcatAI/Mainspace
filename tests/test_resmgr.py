from pathlib import Path

from runtime.resmgr import ResMgr, EIGHT_GIB


def test_conservation_holds_initially(tmp_path: Path) -> None:
    r = ResMgr(tmp_path, raw_capacity_bytes=1000)
    assert r.verify_conservation()
    a = r.account()
    assert a["raw_capacity_bytes"] == 1000
    assert a["used_bytes"] + a["reserved_bytes"] + a["inflight_bytes"] + a["regenerable_bytes"] + a["free_raw_bytes"] == 1000


def test_available_excludes_regenerable(tmp_path: Path) -> None:
    r = ResMgr(tmp_path, raw_capacity_bytes=1000)
    r.place("o1", "DISCARDABLE", 100)
    # X not counted in A
    before = r.available_bytes()
    assert r.regenerable_bytes() == 100
    # available unchanged by regenerable? Actually available = C-U-R-P; X doesn't affect A
    assert r.available_bytes() == before


def test_place_nospace(tmp_path: Path) -> None:
    r = ResMgr(tmp_path, raw_capacity_bytes=100)
    # R takes 3 (3%), available ~97; place 200 should fail
    res = r.place("big", "DURABLE", 200)
    assert res["ok"] is False
    assert res["reason"] == "MS_E_NOSPACE"


def test_i10_no_delete_nonregenerable(tmp_path: Path) -> None:
    r = ResMgr(tmp_path, raw_capacity_bytes=1000)
    r.place("d", "DURABLE", 10)
    out = r.reclaim(["d"])
    assert out["reclaimed"] == []
    assert out["skipped"] == ["d"]
    assert r.used_bytes() == 10


def test_reclaim_regenerable_frees(tmp_path: Path) -> None:
    r = ResMgr(tmp_path, raw_capacity_bytes=1000)
    r.place("x", "DISCARDABLE", 40)
    out = r.reclaim(["x"])
    assert out["freed_bytes"] == 40
    assert r.regenerable_bytes() == 0
    assert r.verify_conservation()


def test_reserve_and_release(tmp_path: Path) -> None:
    r = ResMgr(tmp_path, raw_capacity_bytes=1000)
    res = r.reserve(100)
    assert res["ok"] is True
    assert r.inflight_bytes() == 100
    r.release_reservation(100)
    assert r.inflight_bytes() == 0
    assert r.verify_conservation()


def test_reserve_nospace(tmp_path: Path) -> None:
    r = ResMgr(tmp_path, raw_capacity_bytes=100)
    # available ~97; reserve 1000 fails
    res = r.reserve(1000)
    assert res["ok"] is False
    assert res["reason"] == "MS_E_NOSPACE"


def test_freeze_blocks_reserve(tmp_path: Path) -> None:
    r = ResMgr(tmp_path, raw_capacity_bytes=1000)
    r.freeze(True)
    res = r.reserve(10)
    assert res["ok"] is False
    assert res.get("frozen") is True
    r.freeze(False)
    assert r.reserve(10)["ok"] is True


def test_r_cap_ratio(tmp_path: Path) -> None:
    # R must not exceed 12% of C via override of isolation
    r = ResMgr(tmp_path, raw_capacity_bytes=1000)
    r._isolation_bytes = 200  # push R over 12%
    # reserved_bytes clamped to C? Actually R = base(30)+200=230, cap check in reserve uses reserved_bytes() > 12% (120)
    res = r.reserve(5)
    assert res["ok"] is False
    assert res.get("over_reserved_cap") is True


def test_health_three_state_max_severity(tmp_path: Path) -> None:
    r = ResMgr(tmp_path, raw_capacity_bytes=1000)
    assert r.health()["level"] == "green"
    r.report_signal("disk", "smart_prefail", 2)
    assert r.health()["level"] == "red"
    r2 = ResMgr(tmp_path / "x", raw_capacity_bytes=1000)
    r2.report_signal("fan", "slow", 1)
    assert r2.health()["level"] == "yellow"


def test_health_inconsistent_capacity_red(tmp_path: Path) -> None:
    r = ResMgr(tmp_path, raw_capacity_bytes=1000)
    # force inconsistency by tampering inflight beyond capacity
    r._inflight = 99999
    assert r.health()["level"] == "red"


def test_override_records(tmp_path: Path) -> None:
    r = ResMgr(tmp_path, raw_capacity_bytes=1000)
    r.place("o", "DURABLE", 10)
    out = r.override("o", "fast", ttl_days=3)
    assert out["ok"] is True
    assert r._objects["o"]["tier"] == "fast"
    assert (tmp_path / "decisions.jsonl").exists()


def test_migrate(tmp_path: Path) -> None:
    r = ResMgr(tmp_path, raw_capacity_bytes=1000)
    r.place("o", "BULK", 10)
    out = r.migrate("o", "fast")
    assert out["ok"] is True
    assert out["from"] == "slow"
    assert out["to"] == "fast"


def test_intent_tier_mapping(tmp_path: Path) -> None:
    r = ResMgr(tmp_path, raw_capacity_bytes=1000)
    for intent, tier in [("DURABLE", "reliable"), ("LATENCY", "fast"),
                         ("DISCARDABLE", "cheap"), ("BULK", "slow")]:
        out = r.place(f"o_{intent}", intent, 1)
        assert out["tier"] == tier


def test_unknown_intent_rejected(tmp_path: Path) -> None:
    r = ResMgr(tmp_path, raw_capacity_bytes=1000)
    out = r.place("o", "NOPE", 1)
    assert out["ok"] is False


def test_large_capacity_r_floor(tmp_path: Path) -> None:
    r = ResMgr(tmp_path, raw_capacity_bytes=EIGHT_GIB * 2)
    # R >= 8 GiB
    assert r.reserved_bytes() >= EIGHT_GIB
    assert r.verify_conservation()
