import hashlib
from runtime.scrub import Scrubber
from runtime.resmgr import ResMgr


def test_register_and_status(tmp_path):
    s = Scrubber()
    r = s.register(blob_id="b1", data=b"hello", durable=True)
    assert r["ok"] is True
    assert s.status()["total_blobs"] == 1
    assert s.status()["unscrubbed"] == 1


def test_scrub_ok(tmp_path):
    s = Scrubber(rate_per_tick=10)
    data = b"hello world"
    s.register(blob_id="b1", data=data)
    res = s.tick()
    assert len(res) == 1
    assert res[0]["result"] == "ok"
    assert s.status()["verified_ok"] == 1


def test_scrub_mismatch_no_replica_isolates(tmp_path):
    s = Scrubber(rate_per_tick=10)
    data = b"hello"
    r = s.register(blob_id="b1", data=data)
    # tamper
    s.blobs["b1"].data = b"tampered"
    res = s.tick()
    assert res[0]["result"] == "isolated"
    assert s.blobs["b1"].quarantined is True
    assert s.stats["isolated"] == 1


def test_scrub_repair_from_replica(tmp_path):
    s = Scrubber(rate_per_tick=10)
    data = b"hello"
    s.register(blob_id="b1", data=data, replicas=["b2"])
    s.register(blob_id="b2", data=data, durable=True)
    # tamper b1
    s.blobs["b1"].data = b"tampered"
    res = s.tick()
    b1r = [r for r in res if r["blob_id"] == "b1"][0]
    assert b1r["result"] == "repaired"
    assert s.blobs["b1"].data == data
    assert s.stats["repaired"] == 1


def test_custom_repair_fn(tmp_path):
    calls = []
    def repair(bid, rep):
        calls.append((bid, rep))
        return True
    s = Scrubber(rate_per_tick=10, repair_fn=repair)
    data = b"hello"
    s.register(blob_id="b1", data=data, replicas=["b2"])
    s.blobs["b1"].data = b"tampered"
    res = s.tick()
    assert res[0]["result"] == "repaired"
    assert calls == [("b1", "b2")]


def test_custom_isolate_fn(tmp_path):
    isolated = []
    s = Scrubber(rate_per_tick=10, isolate_fn=lambda bid: isolated.append(bid))
    data = b"hello"
    s.register(blob_id="b1", data=data)
    s.blobs["b1"].data = b"tampered"
    s.tick()
    assert isolated == ["b1"]


def test_signal_fn_called(tmp_path):
    signals = []
    s = Scrubber(rate_per_tick=10, signal_fn=lambda c, sig, sev: signals.append((c, sig, sev)))
    data = b"hello"
    s.register(blob_id="b1", data=data)
    s.blobs["b1"].data = b"tampered"
    s.tick()
    assert ("scrub", "isolated", 2) in signals


def test_rate_limiting(tmp_path):
    s = Scrubber(rate_per_tick=2)
    for i in range(5):
        s.register(blob_id=f"b{i}", data=f"d{i}".encode())
    res = s.tick()
    assert len(res) == 2


def test_priority_durable_first(tmp_path):
    s = Scrubber(rate_per_tick=1)
    s.register(blob_id="cold", data=b"cold", durable=False, last_read=0.0)
    s.register(blob_id="hot", data=b"hot", durable=True, last_read=100.0)
    res = s.tick()
    assert res[0]["blob_id"] == "hot"


def test_scrub_all(tmp_path):
    s = Scrubber(rate_per_tick=10)
    for i in range(5):
        s.register(blob_id=f"b{i}", data=f"d{i}".encode())
    stats = s.scrub_all()
    assert stats["scrubbed"] >= 5
    assert stats["ok"] == 5
    assert s.status()["unscrubbed"] == 0


def test_unregister(tmp_path):
    s = Scrubber()
    s.register(blob_id="b1", data=b"x")
    assert s.unregister("b1") is True
    assert s.status()["total_blobs"] == 0
    assert s.unregister("b1") is False


def test_resmgr_register_and_tick(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    rr = r.register_scrub_blob(blob_id="b1", data=b"hello", durable=True)
    assert rr["ok"] is True
    res = r.scrub_tick()
    assert len(res) == 1
    assert res[0]["result"] == "ok"
    st = r.scrub_status()
    assert st["verified_ok"] == 1


def test_resmgr_scrub_mismatch_signals(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.register_scrub_blob(blob_id="b1", data=b"hello")
    # tamper
    r._scrubber.blobs["b1"].data = b"tampered"
    res = r.scrub_tick()
    assert res[0]["result"] == "isolated"
    # health should have red signal
    h = r.health()
    assert h["level"] in ("yellow", "red")


def test_resmgr_scrub_all(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    for i in range(3):
        r.register_scrub_blob(blob_id=f"b{i}", data=f"d{i}".encode())
    stats = r.scrub_all()
    assert stats["ok"] == 3
    assert r.scrub_status()["unscrubbed"] == 0


def test_resmgr_unregister(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.register_scrub_blob(blob_id="b1", data=b"x")
    assert r.unregister_scrub_blob("b1") is True
    assert r.scrubber.status()["total_blobs"] == 0
