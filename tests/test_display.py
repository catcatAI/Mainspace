from runtime.display import DisplayBroker, Surface


def test_create_surface():
    b = DisplayBroker()
    s = b.create_surface("job1", 4, 4)
    assert isinstance(s, Surface)
    assert s.width == 4 and s.height == 4
    assert b.stats()["alive_surfaces"] == 1


def test_submit_frame():
    b = DisplayBroker()
    s = b.create_surface("job1", 2, 2)
    frame = bytes([255, 0, 0, 255] * 4)
    r = b.submit_frame(s.surface_id, frame)
    assert r["ok"] is True
    assert r["generation"] == 1
    assert b.get_surface(s.surface_id).frame == frame


def test_submit_frame_size_mismatch():
    b = DisplayBroker()
    s = b.create_surface("job1", 2, 2)
    r = b.submit_frame(s.surface_id, b"\x00" * 4)
    assert r["ok"] is False


def test_destroy_surface():
    b = DisplayBroker()
    s = b.create_surface("job1", 2, 2)
    assert b.destroy_surface(s.surface_id) is True
    assert b.destroy_surface(s.surface_id) is False
    assert b.stats()["alive_surfaces"] == 0


def test_recycle_job():
    b = DisplayBroker()
    b.create_surface("job1", 2, 2)
    b.create_surface("job1", 4, 4)
    b.create_surface("job2", 2, 2)
    n = b.recycle_job("job1")
    assert n == 2
    assert b.stats()["alive_surfaces"] == 1


def test_composite():
    b = DisplayBroker()
    s = b.create_surface("job1", 2, 2)
    frame = bytes([0, 255, 0, 255] * 4)
    b.submit_frame(s.surface_id, frame)
    b.set_focus(s.surface_id)
    comp = b.composite()
    assert comp["surface_count"] == 1
    assert comp["surfaces"][0]["focused"] is True
    assert comp["surfaces"][0]["has_frame"] is True


def test_focus_invalid():
    b = DisplayBroker()
    assert b.set_focus("nonexistent") is False


def test_invalid_size():
    b = DisplayBroker()
    try:
        b.create_surface("job1", 0, 4)
        assert False, "expected ValueError"
    except ValueError:
        pass