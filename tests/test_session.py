from runtime.session import SessionManager, SessionType


def test_open_close():
    sm = SessionManager()
    s = sm.open("s1", "user")
    assert s.session_id == "s1"
    assert s.session_type == SessionType.USER
    assert s.active is True
    assert sm.close("s1") is True
    assert sm.get("s1").active is False


def test_session_types():
    sm = SessionManager()
    sm.open("boot1", SessionType.BOOT)
    sm.open("user1", SessionType.USER)
    sm.open("kiosk1", SessionType.KIOSK)
    assert len(sm.by_type("boot")) == 1
    assert len(sm.by_type(SessionType.USER)) == 1
    assert len(sm.by_type("kiosk")) == 1


def test_list_active_only():
    sm = SessionManager()
    sm.open("s1")
    sm.open("s2")
    sm.close("s1")
    assert len(sm.list()) == 2
    assert len(sm.list(active_only=True)) == 1


def test_remove():
    sm = SessionManager()
    sm.open("s1")
    assert sm.remove("s1") is True
    assert sm.get("s1") is None
    assert sm.remove("s1") is False


def test_stats():
    sm = SessionManager()
    sm.open("b1", "boot")
    sm.open("u1", "user")
    st = sm.stats()
    assert st["total"] == 2
    assert st["active"] == 2
    assert st["by_type"]["boot"] == 1
    assert st["by_type"]["user"] == 1


def test_memory_quota():
    sm = SessionManager()
    s = sm.open("s1", memory_quota_bytes=1024, cpu_weight=200)
    assert s.memory_quota_bytes == 1024
    assert s.cpu_weight == 200


def test_to_dict():
    sm = SessionManager()
    sm.open("s1")
    d = sm.to_dict()
    assert "s1" in d
    assert d["s1"]["session_type"] == "user"


def test_list_ids():
    sm = SessionManager()
    sm.open("s1")
    sm.open("s2")
    assert sm.list_ids() == ["s1", "s2"]


def test_active_count():
    sm = SessionManager()
    sm.open("s1")
    sm.open("s2")
    sm.close("s1")
    assert sm.active_count() == 1


def test_get_unknown():
    sm = SessionManager()
    assert sm.get("nonexistent") is None


def test_open_duplicate():
    sm = SessionManager()
    s1 = sm.open("s1")
    s2 = sm.open("s1")
    assert s1 is s2


def test_job_root():
    sm = SessionManager()
    s = sm.open("s1", job_root="job_1")
    assert s.job_root == "job_1"


def test_display_instance():
    sm = SessionManager()
    s = sm.open("s1", display_instance="disp_1")
    assert s.display_instance == "disp_1"


def test_smoke_session():
    from runtime.session import smoke_session
    res = smoke_session()
    assert res["ok"] is True
    assert res["kiosk_closed"] is True