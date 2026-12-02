from runtime.events import EventManager, EventType, DEDUP_WINDOW_SECONDS
from runtime.resmgr import ResMgr


def test_emit_and_list(tmp_path):
    em = EventManager()
    r = em.emit(event_type=EventType.AUTO_HANDLED, title="migration done", detail="moved 1GB")
    assert r["ok"] is True
    assert r["deduped"] is False
    evs = em.list_events()
    assert len(evs) == 1
    assert evs[0]["title"] == "migration done"
    assert evs[0]["type"] == "auto_handled"


def test_dedup_within_24h(tmp_path):
    em = EventManager()
    r1 = em.emit(event_type=EventType.AUTO_HANDLED, title="x", dedup_key="k1")
    r2 = em.emit(event_type=EventType.AUTO_HANDLED, title="x", dedup_key="k1")
    assert r2["deduped"] is True
    assert r2["event_id"] == r1["event_id"]
    assert len(em.list_events()) == 1


def test_dedup_expires_after_window(tmp_path):
    now = 1000.0
    em = EventManager(now_fn=lambda: now)
    r1 = em.emit(event_type=EventType.AUTO_HANDLED, title="x", dedup_key="k1", now=now)
    # after window
    r2 = em.emit(event_type=EventType.AUTO_HANDLED, title="x", dedup_key="k1",
                 now=now + DEDUP_WINDOW_SECONDS + 1)
    assert r2["deduped"] is False
    assert r2["event_id"] != r1["event_id"]


def test_acknowledge(tmp_path):
    em = EventManager()
    r = em.emit(event_type=EventType.NEEDS_ACTION, title="red light")
    eid = r["event_id"]
    assert em.active_count() == 1
    ack = em.acknowledge(eid)
    assert ack["ok"] is True
    assert em.active_count() == 0
    # acknowledge again
    ack2 = em.acknowledge(eid)
    assert ack2["already"] is True


def test_acknowledge_unknown(tmp_path):
    em = EventManager()
    assert em.acknowledge("nope")["ok"] is False


def test_list_filter_acknowledged(tmp_path):
    em = EventManager()
    r1 = em.emit(event_type=EventType.AUTO_HANDLED, title="a")
    r2 = em.emit(event_type=EventType.AUTO_HANDLED, title="b")
    em.acknowledge(r1["event_id"])
    active = em.list_events(acknowledged=False)
    acked = em.list_events(acknowledged=True)
    assert len(active) == 1
    assert len(acked) == 1


def test_list_filter_type(tmp_path):
    em = EventManager()
    em.emit(event_type=EventType.AUTO_HANDLED, title="a")
    em.emit(event_type=EventType.NEEDS_DECISION, title="b")
    auto = em.list_events(event_type="auto_handled")
    assert len(auto) == 1


def test_event_type_string_accepted(tmp_path):
    em = EventManager()
    r = em.emit(event_type="system_limited", title="short circuit")
    assert r["ok"] is True
    assert em.list_events()[0]["type"] == "system_limited"


def test_decision_refs(tmp_path):
    em = EventManager()
    r = em.emit(event_type=EventType.AUTO_HANDLED, title="x", decision_refs=["dec-1", "dec-2"])
    ev = em.get(r["event_id"])
    assert ev.decision_refs == ["dec-1", "dec-2"]


def test_prune_acknowledged(tmp_path):
    now = 1000.0
    em = EventManager(now_fn=lambda: now)
    r = em.emit(event_type=EventType.AUTO_HANDLED, title="x", now=now)
    em.acknowledge(r["event_id"], now=now)
    removed = em.prune_acknowledged(older_than=now + 100)
    assert r["event_id"] in removed
    assert em.get(r["event_id"]) is None


def test_resmgr_emit_and_list(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    res = r.emit_event(event_type="auto_handled", title="done", detail="1GB moved")
    assert res["ok"] is True
    eid = res["event_id"]
    evs = r.list_events()
    assert len(evs) == 1
    assert r.active_event_count() == 1
    r.acknowledge_event(eid)
    assert r.active_event_count() == 0


def test_resmgr_event_dedup(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r1 = r.emit_event(event_type="auto_handled", title="x", dedup_key="k")
    r2 = r.emit_event(event_type="auto_handled", title="x", dedup_key="k")
    assert r2["deduped"] is True
    assert len(r.list_events()) == 1


def test_resmgr_event_persisted_to_path(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.emit_event(event_type="auto_handled", title="persisted")
    p = tmp_path / "events.jsonl"
    assert p.exists()
    import json
    lines = [json.loads(l) for l in p.read_text().splitlines()]
    assert any(l["title"] == "persisted" for l in lines)


def test_resmgr_event_extra(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    res = r.emit_event(event_type="needs_decision", title="conflict",
                       extra={"options": ["a", "b"]})
    evs = r.list_events()
    assert evs[0]["extra"] == {"options": ["a", "b"]}
