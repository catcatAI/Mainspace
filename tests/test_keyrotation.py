from runtime.keyrotation import KeyRotationManager, KeyedObject, RotationState
from runtime.resmgr import ResMgr


def test_basic_rotation_completes(tmp_path):
    km = KeyRotationManager()
    objs = [KeyedObject(obj_id="o1", data=b"secret1", key_id="old"),
            KeyedObject(obj_id="o2", data=b"secret2", key_id="old")]
    job = km.create_job(scope="fscrypt", old_key="old", new_key="new", objects=objs)
    st = km.run_to_completion(job.job_id)
    assert st == RotationState.COMPLETED
    assert all(o.key_id == "new" for o in objs)
    assert all(o.rotated for o in objs)
    assert all(o.verified for o in objs)


def test_rate_limiting(tmp_path):
    km = KeyRotationManager(default_bytes_per_tick=5)
    objs = [KeyedObject(obj_id=f"o{i}", data=b"x" * 20, key_id="old") for i in range(3)]
    job = km.create_job(scope="fscrypt", old_key="old", new_key="new", objects=objs,
                        bytes_per_tick=5)
    ticks = 0
    while km.jobs[job.job_id].state not in (RotationState.COMPLETED, RotationState.FAILED):
        km.tick()
        ticks += 1
        if ticks > 1000:
            break
    assert km.jobs[job.job_id].state == RotationState.COMPLETED
    assert ticks >= 3


def test_pause_resume(tmp_path):
    km = KeyRotationManager(default_bytes_per_tick=5)
    objs = [KeyedObject(obj_id="o1", data=b"x" * 100, key_id="old")]
    job = km.create_job(scope="luks2", old_key="old", new_key="new", objects=objs,
                        bytes_per_tick=5)
    km.tick()
    assert km.jobs[job.job_id].rotated_bytes > 0
    km.pause(job.job_id)
    before = km.jobs[job.job_id].rotated_bytes
    for _ in range(5):
        km.tick()
    assert km.jobs[job.job_id].rotated_bytes == before
    assert km.jobs[job.job_id].state == RotationState.PAUSED
    km.resume(job.job_id)
    km.run_to_completion(job.job_id)
    assert km.jobs[job.job_id].state == RotationState.COMPLETED


def test_cancel_rolls_back(tmp_path):
    km = KeyRotationManager(default_bytes_per_tick=5)
    objs = [KeyedObject(obj_id="o1", data=b"x" * 100, key_id="old")]
    job = km.create_job(scope="fscrypt", old_key="old", new_key="new", objects=objs,
                        bytes_per_tick=5)
    km.tick()
    km.cancel(job.job_id)
    j = km.jobs[job.job_id]
    assert j.state == RotationState.CANCELLED
    assert j.rolled_back is True
    assert all(o.key_id == "old" for o in objs)
    assert all(not o.rotated for o in objs)


def test_verify_failure_rollback(tmp_path):
    km = KeyRotationManager()
    objs = [KeyedObject(obj_id="o1", data=b"x", key_id="old")]
    job = km.create_job(scope="fscrypt", old_key="old", new_key="new", objects=objs,
                        verify_ok=False)
    st = km.run_to_completion(job.job_id)
    assert st == RotationState.FAILED
    assert km.jobs[job.job_id].rolled_back is True
    assert all(o.key_id == "old" for o in objs)


def test_injected_failure_rollback(tmp_path):
    km = KeyRotationManager(default_bytes_per_tick=5)
    objs = [KeyedObject(obj_id="o1", data=b"x" * 100, key_id="old")]
    job = km.create_job(scope="fscrypt", old_key="old", new_key="new", objects=objs,
                        bytes_per_tick=5, fail_at_byte=30)
    st = km.run_to_completion(job.job_id)
    assert st == RotationState.FAILED
    assert km.jobs[job.job_id].rolled_back is True
    assert "injected" in (km.jobs[job.job_id].error or "")


def test_commit_callback_failure(tmp_path):
    km = KeyRotationManager()
    objs = [KeyedObject(obj_id="o1", data=b"x", key_id="old")]
    job = km.create_job(scope="fscrypt", old_key="old", new_key="new", objects=objs)
    def bad(j):
        raise RuntimeError("commit boom")
    job.on_commit = bad
    st = km.run_to_completion(job.job_id)
    assert st == RotationState.FAILED
    assert km.jobs[job.job_id].rolled_back is True


def test_status(tmp_path):
    km = KeyRotationManager()
    objs = [KeyedObject(obj_id="o1", data=b"abc", key_id="old")]
    job = km.create_job(scope="luks2", old_key="old", new_key="new", objects=objs)
    st = km.status(job.job_id)
    assert st["ok"] is True
    assert st["scope"] == "luks2"
    assert st["state"] == "pending"
    assert st["total_bytes"] == 3


def test_status_unknown(tmp_path):
    km = KeyRotationManager()
    assert km.status("nope")["ok"] is False


def test_run_to_completion_already_done(tmp_path):
    km = KeyRotationManager()
    objs = [KeyedObject(obj_id="o1", data=b"x", key_id="old")]
    job = km.create_job(scope="fscrypt", old_key="old", new_key="new", objects=objs)
    km.run_to_completion(job.job_id)
    # second run should not error
    st = km.run_to_completion(job.job_id)
    assert st == RotationState.COMPLETED


def test_resmgr_rotate_keys(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    objs = [KeyedObject(obj_id="o1", data=b"secret", key_id="old")]
    res = r.rotate_keys(scope="fscrypt", old_key="old", new_key="new", objects=objs)
    assert res["ok"] is True
    jid = res["job_id"]
    st = r.run_key_rotation(jid)
    assert st == "completed"
    assert r.key_rotation_status(jid)["state"] == "completed"
    assert objs[0].key_id == "new"


def test_resmgr_rotation_failure_keeps_old_key(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    objs = [KeyedObject(obj_id="o1", data=b"secret", key_id="old")]
    res = r.rotate_keys(scope="fscrypt", old_key="old", new_key="new", objects=objs,
                        verify_ok=False)
    jid = res["job_id"]
    st = r.run_key_rotation(jid)
    assert st == "failed"
    assert objs[0].key_id == "old"


def test_resmgr_pause_cancel(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    objs = [KeyedObject(obj_id="o1", data=b"x" * 100, key_id="old")]
    res = r.rotate_keys(scope="luks2", old_key="old", new_key="new", objects=objs,
                        bytes_per_tick=5)
    jid = res["job_id"]
    r.tick_key_rotation()
    r.pause_key_rotation(jid)
    assert r.key_rotation_status(jid)["paused"] is True
    r.cancel_key_rotation(jid)
    assert r.key_rotation_status(jid)["state"] == "cancelled"


def test_resmgr_list_rotations(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    objs = [KeyedObject(obj_id="o1", data=b"x", key_id="old")]
    res = r.rotate_keys(scope="fscrypt", old_key="old", new_key="new", objects=objs)
    assert res["job_id"] in r.list_key_rotations()


def test_resmgr_tick_key_rotation(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    objs = [KeyedObject(obj_id="o1", data=b"x" * 50, key_id="old")]
    res = r.rotate_keys(scope="fscrypt", old_key="old", new_key="new", objects=objs,
                        bytes_per_tick=10)
    jid = res["job_id"]
    progressed = r.tick_key_rotation()
    assert jid in progressed
