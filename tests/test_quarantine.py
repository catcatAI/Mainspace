from runtime.quarantine import QuarantineZone
from runtime.resmgr import ResMgr


def test_quarantine_basic(tmp_path):
    z = QuarantineZone(capacity_bytes=1000)
    r = z.quarantine(obj_id="o1", size=100, reason="user delete", ttl_days=30)
    assert r["ok"] is True
    assert z.used_bytes() == 100
    assert z.available_bytes() == 900
    items = z.list_items()
    assert len(items) == 1
    assert items[0]["obj_id"] == "o1"


def test_quarantine_full_rejects(tmp_path):
    z = QuarantineZone(capacity_bytes=100)
    z.quarantine(obj_id="a", size=90, reason="r")
    r = z.quarantine(obj_id="b", size=20, reason="r")
    assert r["ok"] is False
    assert r["reason"] == "MS_E_QUARANTINE_FULL"


def test_restore_before_expiry(tmp_path):
    z = QuarantineZone(capacity_bytes=1000)
    r = z.quarantine(obj_id="o1", size=100, reason="r", ttl_days=30)
    item_id = r["item_id"]
    now = r["expires_at"] - 10
    rr = z.restore(item_id, now=now)
    assert rr["ok"] is True
    assert rr["obj"] == "o1"
    assert z.used_bytes() == 0
    # cannot restore twice
    assert z.restore(item_id, now=now)["ok"] is False


def test_restore_after_expiry_fails(tmp_path):
    z = QuarantineZone(capacity_bytes=1000)
    r = z.quarantine(obj_id="o1", size=100, reason="r", ttl_days=1)
    item_id = r["item_id"]
    rr = z.restore(item_id, now=r["expires_at"] + 1)
    assert rr["ok"] is False
    assert rr["reason"] == "expired"


def test_expire_reports_eligibility_without_releasing_r(tmp_path):
    z = QuarantineZone(capacity_bytes=1000)
    r1 = z.quarantine(obj_id="a", size=50, reason="r", ttl_days=1)
    r2 = z.quarantine(obj_id="b", size=50, reason="r", ttl_days=100)
    now = r1["expires_at"] + 1
    eligible = z.expire(now=now)
    assert r1["item_id"] in eligible
    assert r2["item_id"] not in eligible
    assert z.used_bytes() == 100  # Only GC candidate handoff may release R.


def test_expire_does_not_delete_restored(tmp_path):
    z = QuarantineZone(capacity_bytes=1000)
    r = z.quarantine(obj_id="a", size=50, reason="r", ttl_days=1)
    z.restore(r["item_id"], now=r["expires_at"] - 10)
    deleted = z.expire(now=r["expires_at"] + 1)
    assert r["item_id"] not in deleted


def test_early_delete_requires_24h(tmp_path):
    z = QuarantineZone(capacity_bytes=1000)
    r = z.quarantine(obj_id="a", size=50, reason="r")
    item_id = r["item_id"]
    z.request_early_delete(item_id, now=1000.0)
    # too soon
    res = z.early_delete(item_id, now=1000.0 + 100)
    assert res["ok"] is False
    assert res["reason"] == "24h wait not elapsed"
    # after 24h the child reports eligibility but still requires GC handoff.
    res2 = z.early_delete(item_id, now=1000.0 + 86400.0)
    assert res2["ok"] is False
    assert res2["reason"] == "GC candidate handoff required"
    assert z.used_bytes() == 50


def test_early_delete_without_request_fails(tmp_path):
    z = QuarantineZone(capacity_bytes=1000)
    r = z.quarantine(obj_id="a", size=50, reason="r")
    res = z.early_delete(r["item_id"], now=10000.0)
    assert res["ok"] is False
    assert res["reason"] == "not requested"


def test_default_cap(tmp_path):
    assert QuarantineZone.default_cap(1000) == 16 * 1024 ** 3
    assert QuarantineZone.default_cap(10 * 1024 ** 4) == int(0.02 * 10 * 1024 ** 4)


def test_list_excludes_deleted_by_default(tmp_path):
    z = QuarantineZone(capacity_bytes=1000)
    r = z.quarantine(obj_id="a", size=50, reason="r", ttl_days=1)
    assert z.mark_gc_candidate(r["item_id"], "cand-1") is True
    assert z.list_items() == []
    assert len(z.list_items(include_deleted=True)) == 1


def test_resmgr_quarantine_moves_accounting(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.place("o", "DURABLE", 100)
    before_u = r.used_bytes()
    before_r = r.reserved_bytes()
    res = r.quarantine_object("o", reason="test", ttl_days=30)
    assert res["ok"] is True
    # U decreased by 100, R increased by 100 (via zone)
    assert r.used_bytes() == before_u - 100
    assert r.reserved_bytes() == before_r + 100
    # conservation still holds
    assert r.verify_conservation() is True
    # object gone
    assert "o" not in r._objects


def test_resmgr_restore_quarantine(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.place("o", "DURABLE", 100)
    qres = r.quarantine_object("o", reason="test", ttl_days=30)
    item_id = qres["item_id"]
    now = qres["expires_at"] - 10
    rr = r.restore_quarantine(item_id, now=now)
    assert rr["ok"] is True
    assert "o" in r._objects
    assert r.used_bytes() > 0


def test_resmgr_expire_quarantine_releases_r_only_after_gc_candidate(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.place("o", "DURABLE", 100)
    qres = r.quarantine_object("o", reason="test", ttl_days=1, now=1000.0)
    item_id = qres["item_id"]
    deleted = r.expire_quarantine(now=qres["expires_at"] + 1)
    assert item_id in deleted
    assert r.quarantine_status()["used_bytes"] == 0
    assert r._gc.blob_snapshot("o")["candidate"]
    assert r._quarantine.get_snapshot(item_id).deleted


def test_resmgr_quarantine_unknown(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    assert r.quarantine_object("nope", reason="x")["ok"] is False


def test_resmgr_quarantine_status(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.place("o", "DURABLE", 50)
    r.quarantine_object("o", reason="r")
    st = r.quarantine_status()
    assert st["used_bytes"] == 50
    assert len(st["items"]) == 1


def test_resmgr_early_delete_quarantine(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.place("o", "DURABLE", 50)
    qres = r.quarantine_object("o", reason="r", ttl_days=30)
    item_id = qres["item_id"]
    r.request_early_quarantine_delete(item_id, now=1000.0)
    res = r.early_delete_quarantine(item_id, now=1000.0 + 100)
    assert res["ok"] is False
    res2 = r.early_delete_quarantine(item_id, now=1000.0 + 86400.0)
    assert res2["ok"] is True
    assert res2["gc_candidate"] is True
    assert r.quarantine_status()["used_bytes"] == 0
