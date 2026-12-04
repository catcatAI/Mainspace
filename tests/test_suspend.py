from runtime.suspend import SuspendManager, SuspendReason, GpuContextState


def test_suspend_resume():
    sm = SuspendManager()
    r = sm.suspend(reason="manual", job_ids=["job1"])
    assert r["ok"] is True
    assert sm.is_suspended() is True
    r2 = sm.resume()
    assert r2["ok"] is True
    assert sm.is_suspended() is False


def test_freeze_job():
    sm = SuspendManager()
    fj = sm.freeze_job("job1", saved_state={"counter": 42})
    assert fj.job_id == "job1"
    assert sm.is_frozen("job1") is True
    assert sm.get_frozen("job1").saved_state == {"counter": 42}


def test_unfreeze():
    sm = SuspendManager()
    sm.freeze_job("job1")
    assert sm.unfreeze_job("job1") is True
    assert sm.is_frozen("job1") is False


def test_gpu_context():
    sm = SuspendManager()
    sm.suspend(reason="manual", job_ids=["job1"])
    sm.resume(gpu_context_lost=True)
    # gpu context should be lost then rebuildable
    r = sm.rebuild_gpu_context("job1")
    assert r["ok"] is True
    assert r["gpu_context"] == "rebuilt"


def test_gpu_context_unknown():
    sm = SuspendManager()
    r = sm.rebuild_gpu_context("nonexistent")
    assert r["ok"] is False


def test_timer_correction():
    sm = SuspendManager()
    sm.suspend(reason="manual")
    import time
    time.sleep(0.01)
    sm.resume()
    corrected = sm.timer_correction(100.0)
    assert corrected <= 100.0


def test_stats():
    sm = SuspendManager()
    sm.suspend(reason="manual", job_ids=["j1"])
    st = sm.stats()
    assert st["suspended"] is True
    assert st["frozen_jobs"] == 1


def test_to_dict():
    sm = SuspendManager()
    sm.suspend(reason="lid_close", job_ids=["j1"])
    d = sm.to_dict()
    assert d["suspended"] is True
    assert "j1" in d["frozen"]


def test_reasons():
    sm = SuspendManager()
    for r in ["lid_close", "manual", "idle", "low_battery"]:
        sm2 = SuspendManager()
        res = sm2.suspend(reason=r)
        assert res["reason"] == r


def test_smoke():
    from runtime.suspend import smoke_suspend
    res = smoke_suspend()
    assert res["ok"] is True


def test_current_reason():
    sm = SuspendManager()
    sm.suspend(reason="manual")
    assert sm.current_reason() == "manual"
    sm.resume()
    assert sm.current_reason() is None


def test_frozen_jobs_list():
    sm = SuspendManager()
    sm.freeze_job("j1")
    sm.freeze_job("j2")
    assert len(sm.frozen_jobs()) == 2