from runtime.scheduling import SchedulingManager, SchedClass


def test_register_classify():
    sm = SchedulingManager()
    j = sm.register("job1", "foreground")
    assert j.sched_class == SchedClass.FOREGROUND
    assert j.cpu_weight == 100


def test_classify():
    sm = SchedulingManager()
    sm.register("job1", SchedClass.BACKGROUND)
    r = sm.classify("job1", SchedClass.FOREGROUND)
    assert r["ok"] is True
    assert r["from"] == "background"
    assert r["to"] == "foreground"


def test_latency_critical():
    sm = SchedulingManager()
    j = sm.register("job1", SchedClass.LATENCY_CRITICAL)
    assert j.cpu_pct_limit == 5.0
    assert j.rttime_ms == 2000


def test_background_pause():
    sm = SchedulingManager()
    sm.register("bg1", SchedClass.BACKGROUND)
    sm.pause_background("test")
    assert sm.background_paused() is True
    j = sm.get("bg1")
    assert j.throttled is True
    sm.resume_background()
    assert sm.background_paused() is False
    assert j.throttled is False


def test_gaming_detection():
    sm = SchedulingManager()
    sm.register("game", SchedClass.FOREGROUND)
    sm.update_signals("game", fullscreen=True, has_gpu_submit=True, has_input_grab=True)
    assert sm.is_gaming() is True


def test_auto_pause():
    sm = SchedulingManager()
    sm.register("bg1", SchedClass.BACKGROUND)
    sm.register("game", SchedClass.FOREGROUND)
    sm.update_signals("game", fullscreen=True, has_gpu_submit=True, has_input_grab=True)
    r = sm.auto_pause_background()
    assert r["paused"] is True
    assert sm.background_paused() is True


def test_performance_mode():
    sm = SchedulingManager()
    sm.register("bg1", SchedClass.BACKGROUND)
    r = sm.set_performance_mode("quiet")
    assert r["ok"] is True
    assert sm.background_paused() is True
    r2 = sm.set_performance_mode("performance")
    assert r2["ok"] is True
    assert sm.background_paused() is False


def test_by_class():
    sm = SchedulingManager()
    sm.register("fg1", SchedClass.FOREGROUND)
    sm.register("bg1", SchedClass.BACKGROUND)
    sm.register("bg2", SchedClass.BACKGROUND)
    assert len(sm.by_class("background")) == 2
    assert len(sm.by_class(SchedClass.FOREGROUND)) == 1


def test_stats():
    sm = SchedulingManager()
    sm.register("fg1", SchedClass.FOREGROUND)
    sm.register("bg1", SchedClass.BACKGROUND)
    st = sm.stats()
    assert st["total_jobs"] == 2
    assert st["by_class"]["foreground"] == 1
    assert st["by_class"]["background"] == 1


def test_smoke():
    from runtime.scheduling import smoke_scheduling
    res = smoke_scheduling()
    assert res["ok"] is True
    assert res["is_gaming"] is True
    assert res["background_paused"] is True


def test_unregister():
    sm = SchedulingManager()
    sm.register("job1")
    assert sm.unregister("job1") is True
    assert sm.get("job1") is None


def test_set_foreground():
    sm = SchedulingManager()
    sm.register("job1", SchedClass.BACKGROUND)
    r = sm.set_foreground("job1")
    assert r["ok"] is True
    assert r["to"] == "foreground"


def test_unknown_mode():
    sm = SchedulingManager()
    r = sm.set_performance_mode("turbo")
    assert r["ok"] is False