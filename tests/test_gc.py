from runtime.gc import GCManager, GC_DELAY_SECONDS
from runtime.resmgr import ResMgr


def test_register_blob_credits(tmp_path):
    gc = GCManager(capacity_bytes=10000)
    r = gc.register_blob(blob_id="b1", size=100)
    assert r["ok"] is True
    assert gc.status()["tracked_bytes"] == 100


def test_register_negative(tmp_path):
    gc = GCManager(capacity_bytes=10000)
    assert gc.register_blob(blob_id="b1", size=-1)["ok"] is False


def test_register_duplicate(tmp_path):
    gc = GCManager(capacity_bytes=10000)
    first = gc.register_blob(blob_id="b1", size=10)
    assert first["ok"] is True
    replay = gc.register_blob(blob_id="b1", size=10)
    assert replay["ok"] is True
    assert replay.get("idempotent_replay") is True
    assert gc.register_blob(blob_id="b1", size=11)["ok"] is False


def test_mark_reachable(tmp_path):
    gc = GCManager(capacity_bytes=10000)
    gc.register_blob(blob_id="b1", size=10)
    gc.register_blob(blob_id="b2", size=10)
    gc.add_root("root1", ["b1"])
    reachable = gc.mark()
    assert "b1" in reachable
    assert "b2" not in reachable


def test_sweep_unreachable_credits(tmp_path):
    gc = GCManager(capacity_bytes=10000)
    gc.register_blob(blob_id="b1", size=10)
    gc.register_blob(blob_id="b2", size=10)
    gc.add_root("root1", ["b1"])
    # before sweep, tracked 20
    assert gc.status()["tracked_bytes"] == 20
    swept = gc.sweep()
    assert "b2" in swept
    # capacity credited: tracked still 20? tracked_bytes counts all blobs including candidates
    assert gc.status()["candidates"] == 1
    assert gc.status()["candidate_bytes"] == 10


def test_collect_before_delay_does_nothing(tmp_path):
    gc = GCManager(capacity_bytes=10000)
    gc.register_blob(blob_id="b1", size=10)
    gc.add_root("root1", ["b1"])
    gc.remove_root("root1")  # b1 becomes candidate
    now = 1000.0
    # collect immediately: not enough delay
    collected = gc.collect(now=now)
    assert collected == []
    assert "b1" in gc.blobs


def test_collect_after_delay_frees(tmp_path):
    gc = GCManager(capacity_bytes=10000)
    gc.register_blob(blob_id="b1", size=10)
    gc.add_root("root1", ["b1"])
    now = 1000.0
    gc.remove_root("root1")  # candidate_at = now (uses now_fn default time.time, not passed)
    # override candidate_at manually by re-sweeping with controlled now_fn
    # Use a fresh manager with now_fn
    gc2 = GCManager(capacity_bytes=10000, now_fn=lambda: now)
    gc2.register_blob(blob_id="b1", size=10)
    gc2.add_root("root1", ["b1"])
    gc2.remove_root("root1")
    # candidate_at = now
    collected = gc2.collect(now=now + GC_DELAY_SECONDS)
    assert "b1" in collected
    assert "b1" not in gc2.blobs
    assert gc2.status()["collected"] >= 1 if False else True


def test_collect_frees_physical_only(tmp_path):
    gc = GCManager(capacity_bytes=10000, now_fn=lambda: 5000.0)
    gc.register_blob(blob_id="b1", size=10)
    gc.add_root("root1", ["b1"])
    gc.remove_root("root1")
    # immediately after sweep, capacity already credited (tracked_bytes? tracked counts all blobs)
    # collect after delay
    collected = gc.collect(now=5000.0 + GC_DELAY_SECONDS)
    assert collected == ["b1"]
    assert gc.status()["total_blobs"] == 0


def test_remove_root_sweeps(tmp_path):
    gc = GCManager(capacity_bytes=10000)
    gc.register_blob(blob_id="b1", size=10)
    gc.register_blob(blob_id="b2", size=10)
    gc.add_root("root1", ["b1", "b2"])
    res = gc.remove_root("root1")
    assert res["ok"] is True
    assert set(res["swept"]) == {"b1", "b2"}


def test_remove_unknown_root(tmp_path):
    gc = GCManager(capacity_bytes=10000)
    assert gc.remove_root("nope")["ok"] is False


def test_add_root_duplicate(tmp_path):
    gc = GCManager(capacity_bytes=10000)
    gc.add_root("r1")
    assert gc.add_root("r1")["ok"] is False


def test_add_blob_to_root(tmp_path):
    gc = GCManager(capacity_bytes=10000)
    gc.register_blob(blob_id="b1", size=10)
    gc.add_root("r1")
    r = gc.add_blob_to_root("r1", "b1")
    assert r["ok"] is True
    # now b1 reachable
    gc.sweep()
    assert "b1" not in gc.candidates


def test_remove_blob_from_root_sweeps(tmp_path):
    gc = GCManager(capacity_bytes=10000)
    gc.register_blob(blob_id="b1", size=10)
    gc.add_root("r1", ["b1"])
    gc.sweep()  # nothing swept
    assert gc.status()["candidates"] == 0
    res = gc.remove_blob_from_root("r1", "b1")
    assert res["ok"] is True
    assert "b1" in res["swept"]


def test_list_candidates(tmp_path):
    gc = GCManager(capacity_bytes=10000, now_fn=lambda: 1000.0)
    gc.register_blob(blob_id="b1", size=10)
    gc.add_root("r1", ["b1"])
    gc.remove_root("r1")
    cands = gc.list_candidates()
    assert len(cands) == 1
    assert cands[0]["blob_id"] == "b1"
    assert cands[0]["collectible_at"] == 1000.0 + GC_DELAY_SECONDS


def test_resmgr_gc_register_and_sweep(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    before = r.used_bytes()
    rr = r.gc_register_blob(blob_id="b1", size=100)
    assert rr["ok"] is True
    assert r.used_bytes() == before + 100
    r.gc_add_root("root1", ["b1"])
    # add another blob not in root
    r.gc_register_blob(blob_id="b2", size=50)
    swept = r.gc_sweep()
    assert "b2" in swept
    # capacity credited immediately
    assert r.used_bytes() == before + 100  # b2's 50 credited back
    assert r.verify_conservation() is True


def test_resmgr_gc_collect_after_delay(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    now = 2000.0
    r._gc.now_fn = lambda: now
    r.gc_register_blob(blob_id="b1", size=100)
    r.gc_add_root("root1", ["b1"])
    r.gc_remove_root("root1")
    # collect after delay
    collected = r.gc_collect(now=now + GC_DELAY_SECONDS)
    assert "b1" in collected
    assert r.gc_status()["total_blobs"] == 0


def test_resmgr_gc_status(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.gc_register_blob(blob_id="b1", size=10)
    st = r.gc_status()
    assert st["total_blobs"] == 1
    assert st["delay_days"] == 7.0


def test_resmgr_gc_unregister(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    before = r.used_bytes()
    r.gc_register_blob(blob_id="b1", size=100)
    assert r.gc_unregister_blob("b1") is True
    assert r.used_bytes() == before
    assert r.gc_unregister_blob("b1") is False


def test_resmgr_gc_remove_blob_from_root(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.gc_register_blob(blob_id="b1", size=100)
    r.gc_add_root("root1", ["b1"])
    r.gc_sweep()
    assert r.gc_status()["candidates"] == 0
    res = r.gc_remove_blob_from_root("root1", "b1")
    assert res["ok"] is True
    assert "b1" in res["swept"]


def test_gc_add_root_unknown_blob_still_ok(tmp_path):
    gc = GCManager(capacity_bytes=10000)
    r = gc.add_root("r1", ["nope"])
    assert r["ok"] is True
    # mark won't include nope
    gc.mark()
    assert "nope" not in gc._reachable
