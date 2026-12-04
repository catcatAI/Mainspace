import time

from runtime.health import HealthMonitor, GREEN, YELLOW, RED


def test_report_and_evaluate():
    h = HealthMonitor(debounce_s=1.0)
    now = 100.0
    h.report("cpu.high", YELLOW, now=now)
    s = h.evaluate(now=now)
    # debounced: yellow -> green (one level lower, min 0)
    assert s["lamp"] in ("green", "yellow")


def test_debounce_escalation():
    h = HealthMonitor(debounce_s=1.0)
    now = 100.0
    h.report("disk.fail", RED, now=now)
    s1 = h.evaluate(now=now)
    # immediate: red debounced to yellow
    assert s1["lamp"] == "yellow"
    s2 = h.evaluate(now=now + 2.0)
    assert s2["lamp"] == "red"


def test_closed_list():
    h = HealthMonitor(debounce_s=0.0, red_closed_actions={"read", "status"})
    now = 100.0
    h.report("x", RED, now=now)
    h.evaluate(now=now)
    assert h.is_allowed("read") is True
    assert h.is_allowed("status") is True
    assert h.is_allowed("write") is False


def test_clear():
    h = HealthMonitor(debounce_s=0.0)
    now = 100.0
    h.report("x", YELLOW, now=now)
    h.clear("x")
    s = h.evaluate(now=now)
    assert s["lamp"] == "green"


def test_reset():
    h = HealthMonitor(debounce_s=0.0)
    now = 100.0
    h.report("x", RED, now=now)
    h.evaluate(now=now)
    h.reset()
    s = h.status(now=now)
    assert s["lamp"] == "green"
    assert s["signal_count"] == 0


def test_escalation_history():
    h = HealthMonitor(debounce_s=0.0)
    now = 100.0
    h.report("x", YELLOW, now=now)
    h.evaluate(now=now)
    assert len(h.escalation_history()) >= 1


def test_max_severity():
    h = HealthMonitor(debounce_s=0.0)
    now = 100.0
    h.report("a", YELLOW, now=now)
    h.report("b", RED, now=now)
    s = h.evaluate(now=now)
    assert s["level"] == RED


def test_smoke():
    from runtime.health import smoke_health
    res = smoke_health()
    assert res["ok"] is True