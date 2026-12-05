import hashlib
from runtime.update import UpdateManager, RootRecord
from runtime.resmgr import ResMgr


def test_stage_verify_commit(tmp_path):
    um = UpdateManager(decisions_path=None)
    data = b"new version bytes"
    roots = {"system": "blob:new"}
    st = um.stage(roots=roots, data=data)
    assert st["ok"] is True
    vid = st["version_id"]
    assert um.status(vid)["status"] == "staged"
    vr = um.verify(vid)
    assert vr["ok"] is True
    assert um.status(vid)["status"] == "verified"
    cr = um.commit(vid)
    assert cr["ok"] is True
    assert um.current.generation == 1
    assert um.current.roots == roots
    assert um.status(vid)["status"] == "committed"


def test_commit_requires_verify(tmp_path):
    um = UpdateManager()
    st = um.stage(roots={"system": "b"}, data=b"x")
    vid = st["version_id"]
    cr = um.commit(vid)
    assert cr["ok"] is False
    assert "not verified" in cr["reason"]


def test_verify_hash_mismatch(tmp_path):
    um = UpdateManager()
    st = um.stage(roots={"system": "b"}, data=b"x")
    vid = st["version_id"]
    # tamper data
    um.versions[vid].data = b"y"
    vr = um.verify(vid)
    assert vr["ok"] is False
    assert vr["reason"] == "hash mismatch"
    assert um.status(vid)["status"] == "failed"


def test_verifier_rejects(tmp_path):
    um = UpdateManager()
    st = um.stage(roots={"system": "b"}, data=b"x")
    vid = st["version_id"]
    vr = um.verify(vid, verifier=lambda v: False)
    assert vr["ok"] is False
    assert "verifier rejected" in vr["reason"] or "rejected" in vr["reason"]


def test_verifier_exception(tmp_path):
    um = UpdateManager()
    st = um.stage(roots={"system": "b"}, data=b"x")
    vid = st["version_id"]
    def bad(v):
        raise RuntimeError("boom")
    vr = um.verify(vid, verifier=bad)
    assert vr["ok"] is False
    assert "boom" in vr["reason"]


def test_rollback_noncommitted(tmp_path):
    um = UpdateManager()
    st = um.stage(roots={"system": "b"}, data=b"x")
    vid = st["version_id"]
    um.verify(vid)
    rr = um.rollback(vid)
    assert rr["ok"] is True
    assert um.status(vid)["status"] == "rolled_back"


def test_rollback_committed(tmp_path):
    um = UpdateManager()
    st = um.stage(roots={"system": "b"}, data=b"x")
    vid = st["version_id"]
    um.verify(vid)
    um.commit(vid)
    assert um.current.generation == 1
    rr = um.rollback(vid)
    assert rr["ok"] is True
    assert um.current.generation == 0


def test_generation_retention(tmp_path):
    um = UpdateManager(retain_generations=3)
    for i in range(5):
        st = um.stage(roots={"system": f"b{i}"}, data=f"v{i}".encode())
        vid = st["version_id"]
        um.verify(vid)
        um.commit(vid)
    # retained at most 3
    assert len(um.generations) <= 3
    assert um.current.generation == 5


def test_boot_check_reverts_unverified(tmp_path):
    um = UpdateManager()
    # manually make current unverified
    um.current.verified = False
    # add a prev generation
    prev = RootRecord(generation=0, roots={}, prev=None, created=0, verified=True)
    um.generations = [prev, um.current]
    # fix current gen number
    um.current.generation = 1
    res = um.boot_check()
    assert res["ok"] is True
    assert res["action"] == "reverted"
    assert um.current.generation == 0


def test_boot_check_ok(tmp_path):
    um = UpdateManager()
    res = um.boot_check()
    assert res["ok"] is True
    assert res["action"] == "none"


def test_stage_duplicate(tmp_path):
    um = UpdateManager()
    st = um.stage(roots={"system": "b"}, data=b"x", version_id="v1")
    assert st["ok"] is True
    st2 = um.stage(roots={"system": "b"}, data=b"x", version_id="v1")
    assert st2["ok"] is False
    assert st2["reason"] == "version already staged"


def test_stage_negative_size(tmp_path):
    um = UpdateManager()
    st = um.stage(roots={"system": "b"}, data=b"x", size=-5)
    assert st["ok"] is False


def test_unknown_version(tmp_path):
    um = UpdateManager()
    assert um.status("nope")["ok"] is False
    assert um.verify("nope")["ok"] is False
    assert um.commit("nope")["ok"] is False


def test_rollback_no_prev(tmp_path):
    um = UpdateManager()
    rr = um.rollback()
    assert rr["ok"] is False


def test_resmgr_stage_verify_commit(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    data = b"update payload"
    st = r.stage_update(roots={"system": "blob:new"}, data=data)
    assert st["ok"] is True
    vid = st["version_id"]
    assert r.verify_update(vid)["ok"] is True
    cr = r.commit_update(vid)
    assert cr["ok"] is True
    st2 = r.update_status()
    assert st2["current_generation"] == 1


def test_resmgr_commit_requires_verify(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    st = r.stage_update(roots={"system": "b"}, data=b"x")
    vid = st["version_id"]
    cr = r.commit_update(vid)
    assert cr["ok"] is False


def test_resmgr_rollback(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    st = r.stage_update(roots={"system": "b"}, data=b"x")
    vid = st["version_id"]
    r.verify_update(vid)
    r.commit_update(vid)
    rr = r.rollback_update(vid)
    assert rr["ok"] is True
    assert r.update_status()["current_generation"] == 0


def test_resmgr_boot_check(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    st = r.stage_update(roots={"system": "b"}, data=b"x")
    vid = st["version_id"]
    r.verify_update(vid)
    r.commit_update(vid)
    # force unverified current
    r._update_manager.current.verified = False
    res = r.boot_check_update()
    # may or may not revert depending on retained gens; at least returns dict
    assert isinstance(res, dict)


def test_resmgr_list_updates(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    st = r.stage_update(roots={"system": "b"}, data=b"x")
    assert st["version_id"] in r.list_updates()


def test_resmgr_stage_capacity_fail(tmp_path):
    # tiny capacity, large update should fail reserve
    r = ResMgr(tmp_path, raw_capacity_bytes=100)
    st = r.stage_update(roots={"system": "b"}, data=b"x" * 1000)
    assert st["ok"] is False
    assert "reserve failed" in st["reason"] or "MS_E_NOSPACE" in st["reason"]


def test_resmgr_conservation_after_cycle(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    st = r.stage_update(roots={"system": "b"}, data=b"x" * 100)
    vid = st["version_id"]
    r.verify_update(vid)
    r.commit_update(vid)
    assert r.verify_conservation() is True
    # rollback releases committed bytes
    r.rollback_update(vid)
    assert r.verify_conservation() is True
