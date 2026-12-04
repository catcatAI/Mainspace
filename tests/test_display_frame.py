from runtime.display import DisplayBroker, FRAME_BUDGETS, COMPOSE_BUDGET_RATIO


def test_frame_budgets():
    db = DisplayBroker(refresh_rate=60)
    assert db.frame_budget_ms() == 16.6
    assert db.compose_budget_ms() == 4.0
    assert db.app_budget_ms() == 11.0


def test_frame_budget_120():
    db = DisplayBroker(refresh_rate=120)
    assert db.frame_budget_ms() == 8.3


def test_frame_budget_144():
    db = DisplayBroker(refresh_rate=144)
    assert db.frame_budget_ms() == 6.9


def test_record_frame_time():
    db = DisplayBroker(refresh_rate=60)
    r = db.record_frame_time(10.0)
    assert r["overbudget"] is False
    r2 = db.record_frame_time(20.0)
    assert r2["overbudget"] is True


def test_input_to_photon():
    db = DisplayBroker()
    db.input_event("e1")
    import time
    time.sleep(0.01)
    r = db.photon_out("e1")
    assert r["ok"] is True
    assert r["latency_ms"] >= 0
    assert db.input_to_photon_p99() >= 0


def test_photon_unknown():
    db = DisplayBroker()
    r = db.photon_out("nonexistent")
    assert r["ok"] is False


def test_direct_scanout():
    db = DisplayBroker()
    s = db.create_surface("job1", 100, 100)
    assert db.enable_direct_scanout(s.surface_id) is True
    assert db.direct_scanout_surface() == s.surface_id
    db.disable_direct_scanout()
    assert db.direct_scanout_surface() is None


def test_direct_scanout_unknown():
    db = DisplayBroker()
    assert db.enable_direct_scanout("nonexistent") is False


def test_frame_stats():
    db = DisplayBroker(refresh_rate=60)
    db.record_frame_time(10.0)
    db.record_frame_time(15.0)
    fs = db.frame_stats()
    assert fs["frames_recorded"] == 2
    assert fs["refresh_rate"] == 60
    assert "avg_frame_ms" in fs
    assert "dropped_frames" in fs


def test_frame_stats_in_display_stats():
    db = DisplayBroker()
    s = db.stats()
    assert "frame_stats" in s


def test_compose_budget_ratio():
    assert COMPOSE_BUDGET_RATIO == 0.25


def test_backward_compat_display():
    db = DisplayBroker()
    s = db.create_surface("job1", 10, 10)
    assert s is not None