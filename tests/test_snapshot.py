from runtime.snapshot import SnapshotStore, RETENTION_MANUAL, RETENTION_AUTO
from runtime.resmgr import ResMgr


def test_create_deducts_cost(tmp_path):
    store = SnapshotStore(capacity_bytes=10000)
    r = store.create(name="s1", manifests=["b1", "b2"], cost_bytes=500)
    assert r["ok"] is True
    snap = store.get(r["snapshot_id"])
    assert snap is not None
    assert snap.cost_bytes == 500
    assert store.total_cost_bytes() == 500


def test_restore_returns_manifests(tmp_path):
    store = SnapshotStore(capacity_bytes=10000)
    r = store.create(name="s1", manifests=["b1", "b2"], cost_bytes=100)
    sid = r["snapshot_id"]
    rr = store.restore(sid)
    assert rr["ok"] is True
    assert rr["manifests"] == ["b1", "b2"]
    assert store.get(sid).restored_count == 1


def test_restore_unknown(tmp_path):
    store = SnapshotStore(capacity_bytes=10000)
    assert store.restore("nope")["ok"] is False


def test_delete_frees_cost(tmp_path):
    store = SnapshotStore(capacity_bytes=10000)
    r = store.create(name="s1", manifests=["b1"], cost_bytes=300)
    sid = r["snapshot_id"]
    assert store.total_cost_bytes() == 300
    dr = store.delete(sid)
    assert dr["ok"] is True
    assert dr["freed_cost_bytes"] == 300
    assert store.total_cost_bytes() == 0


def test_delete_unknown(tmp_path):
    store = SnapshotStore(capacity_bytes=10000)
    assert store.delete("nope")["ok"] is False


def test_negative_cost_rejected(tmp_path):
    store = SnapshotStore(capacity_bytes=10000)
    r = store.create(name="s", manifests=[], cost_bytes=-1)
    assert r["ok"] is False


def test_prune_removes_oldest_auto(tmp_path):
    store = SnapshotStore(capacity_bytes=10000)
    r1 = store.create(name="a1", manifests=["b1"], cost_bytes=200, retention=RETENTION_AUTO)
    r2 = store.create(name="a2", manifests=["b2"], cost_bytes=200, retention=RETENTION_AUTO)
    r3 = store.create(name="m1", manifests=["b3"], cost_bytes=200, retention=RETENTION_MANUAL)
    # budget 250 -> remove oldest auto until <= 250
    removed = store.prune(retention=RETENTION_AUTO, budget_bytes=250)
    assert r1["snapshot_id"] in removed
    # manual untouched
    assert store.get(r3["snapshot_id"]) is not None
    assert store.total_cost_bytes(retention=RETENTION_AUTO) <= 250


def test_prune_no_removal_if_within_budget(tmp_path):
    store = SnapshotStore(capacity_bytes=10000)
    store.create(name="a1", manifests=["b1"], cost_bytes=100, retention=RETENTION_AUTO)
    removed = store.prune(retention=RETENTION_AUTO, budget_bytes=500)
    assert removed == []


def test_list_filter_retention(tmp_path):
    store = SnapshotStore(capacity_bytes=10000)
    store.create(name="a", manifests=[], cost_bytes=10, retention=RETENTION_AUTO)
    store.create(name="m", manifests=[], cost_bytes=10, retention=RETENTION_MANUAL)
    assert len(store.list_snapshots(retention=RETENTION_AUTO)) == 1
    assert len(store.list_snapshots()) == 2


def test_total_cost_filter(tmp_path):
    store = SnapshotStore(capacity_bytes=10000)
    store.create(name="a", manifests=[], cost_bytes=10, retention=RETENTION_AUTO)
    store.create(name="m", manifests=[], cost_bytes=20, retention=RETENTION_MANUAL)
    assert store.total_cost_bytes(retention=RETENTION_AUTO) == 10
    assert store.total_cost_bytes() == 30


def test_resmgr_create_snapshot_deducts(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    before = r.used_bytes()
    res = r.create_snapshot(name="s", manifests=["b1"], cost_bytes=400)
    assert res["ok"] is True
    assert r.used_bytes() == before + 400
    assert r.verify_conservation() is True


def test_resmgr_restore_snapshot(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    res = r.create_snapshot(name="s", manifests=["b1", "b2"], cost_bytes=100)
    sid = res["snapshot_id"]
    rr = r.restore_snapshot(sid)
    assert rr["ok"] is True
    assert rr["manifests"] == ["b1", "b2"]


def test_resmgr_delete_snapshot_frees(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    res = r.create_snapshot(name="s", manifests=["b1"], cost_bytes=400)
    sid = res["snapshot_id"]
    before = r.used_bytes()
    dr = r.delete_snapshot(sid)
    assert dr["ok"] is True
    assert r.used_bytes() == before - 400
    assert r.verify_conservation() is True


def test_resmgr_prune_snapshots(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.create_snapshot(name="a1", manifests=["b1"], cost_bytes=200, retention="auto")
    r.create_snapshot(name="a2", manifests=["b2"], cost_bytes=200, retention="auto")
    removed = r.prune_snapshots(retention="auto", budget_bytes=250)
    assert len(removed) >= 1
    assert r.snapshot_status()["total_cost_bytes"] <= 250 + 200  # sanity


def test_resmgr_snapshot_status(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.create_snapshot(name="s", manifests=["b1"], cost_bytes=100)
    st = r.snapshot_status()
    assert st["snapshot_bytes"] == 100
    assert len(st["snapshots"]) == 1


def test_resmgr_list_snapshots(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.create_snapshot(name="a", manifests=[], cost_bytes=10, retention="auto")
    r.create_snapshot(name="m", manifests=[], cost_bytes=10, retention="manual")
    assert len(r.list_snapshots(retention="auto")) == 1
    assert len(r.list_snapshots()) == 2


def test_add_used_fn_failure_does_not_crash(tmp_path):
    store = SnapshotStore(capacity_bytes=10000, add_used_fn=lambda sz: (_ for _ in ()).throw(RuntimeError("x")))
    r = store.create(name="s", manifests=[], cost_bytes=10)
    assert r["ok"] is False
    assert "reason" in r
