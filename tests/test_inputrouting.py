from runtime.display import DisplayBroker
from runtime.inputrouting import InputRouter, InputEvent


def test_focus():
    b = DisplayBroker()
    s = b.create_surface("j1", 4, 4)
    r = InputRouter(b)
    assert r.set_focus(s.surface_id) is True
    assert r.focus() == s.surface_id
    assert r.set_focus("nonexistent") is False


def test_grab():
    b = DisplayBroker()
    s = b.create_surface("j1", 4, 4)
    r = InputRouter(b)
    assert r.grab(s.surface_id) is True
    assert r.grabbed() == s.surface_id
    r.ungrab()
    assert r.grabbed() is None


def test_dispatch_to_focus():
    b = DisplayBroker()
    s = b.create_surface("j1", 4, 4)
    r = InputRouter(b)
    r.set_focus(s.surface_id)
    res = r.dispatch("key", {"code": "A"})
    assert res["ok"] is True
    assert res["event"]["surface_id"] == s.surface_id
    assert r.queue_depth(s.surface_id) == 1


def test_dispatch_grab_overrides_focus():
    b = DisplayBroker()
    s1 = b.create_surface("j1", 4, 4)
    s2 = b.create_surface("j1", 4, 4)
    r = InputRouter(b)
    r.set_focus(s1.surface_id)
    r.grab(s2.surface_id)
    res = r.dispatch("mouse", {"x": 1})
    assert res["event"]["surface_id"] == s2.surface_id


def test_poll():
    b = DisplayBroker()
    s = b.create_surface("j1", 4, 4)
    r = InputRouter(b)
    r.set_focus(s.surface_id)
    r.dispatch("key", {"code": "A"})
    r.dispatch("key", {"code": "B"})
    polled = r.poll(s.surface_id, 10)
    assert len(polled) == 2
    assert r.queue_depth(s.surface_id) == 0


def test_dispatch_no_target():
    b = DisplayBroker()
    r = InputRouter(b)
    res = r.dispatch("key", {})
    assert res["ok"] is False


def test_recycle_surface():
    b = DisplayBroker()
    s = b.create_surface("j1", 4, 4)
    r = InputRouter(b)
    r.set_focus(s.surface_id)
    r.grab(s.surface_id)
    r.dispatch("key", {})
    n = r.recycle_surface(s.surface_id)
    assert n == 1
    assert r.focus() is None
    assert r.grabbed() is None


def test_clear():
    b = DisplayBroker()
    s = b.create_surface("j1", 4, 4)
    r = InputRouter(b)
    r.set_focus(s.surface_id)
    r.dispatch("key", {})
    r.dispatch("key", {})
    assert r.clear(s.surface_id) == 2
    assert r.clear() == 0


def test_stats():
    b = DisplayBroker()
    s = b.create_surface("j1", 4, 4)
    r = InputRouter(b)
    r.set_focus(s.surface_id)
    r.dispatch("key", {})
    st = r.stats()
    assert st["focus"] == s.surface_id
    assert st["total_events"] == 1
    assert st["queued_surfaces"] == 1