import time
from runtime.diag import decision_record, read_decisions
from runtime.resmgr import ResMgr


def test_read_decisions_empty(tmp_path):
    p = tmp_path / "decisions.jsonl"
    assert read_decisions(p) == []


def test_read_decisions_filter_since_until(tmp_path):
    p = tmp_path / "decisions.jsonl"
    rid1 = decision_record(p, actor="a", rule="r1", trigger="t", from_state="x",
                           to_state="y", inputs={}, result="ok", reversible=True)
    time.sleep(0.01)
    rid2 = decision_record(p, actor="b", rule="r2", trigger="t", from_state="x",
                           to_state="y", inputs={}, result="ok", reversible=False)
    allr = read_decisions(p)
    assert len(allr) == 2
    first_ts = allr[0]["ts"]
    later = read_decisions(p, since=first_ts + 0.005)
    assert len(later) == 1
    assert later[0]["record_id"] == rid2


def test_read_decisions_filter_actor_rule(tmp_path):
    p = tmp_path / "decisions.jsonl"
    decision_record(p, actor="resmgr", rule="place", trigger="t", from_state="x",
                    to_state="y", inputs={}, result="ok", reversible=True)
    decision_record(p, actor="events", rule="emit", trigger="t", from_state="x",
                    to_state="y", inputs={}, result="ok", reversible=True)
    res = read_decisions(p, actor="events")
    assert len(res) == 1
    assert res[0]["rule"] == "emit"
    res2 = read_decisions(p, rule="place")
    assert len(res2) == 1


def test_resmgr_why_groups(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.reserve(100)
    r.place("o1", "LATENCY", 50)
    w = r.why(range_seconds=3600.0)
    assert w["ok"] is True
    assert w["count"] >= 2
    assert isinstance(w["by_actor"], dict)
    assert isinstance(w["records"], list)


def test_resmgr_why_time_window_excludes_old(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.reserve(100)
    w = r.why(range_seconds=0.0, now=10**18)
    assert w["count"] == 0


def test_resmgr_explain_decision(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.reserve(100)
    w = r.why(range_seconds=3600.0)
    assert w["count"] >= 1
    rid = w["records"][0]["record_id"]
    ex = r.explain_decision(rid)
    assert ex["ok"] is True
    assert ex["record"]["record_id"] == rid


def test_resmgr_explain_unknown(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    assert r.explain_decision("no-such-id")["ok"] is False


def test_resmgr_why_actor_filter(tmp_path):
    r = ResMgr(tmp_path, raw_capacity_bytes=10000)
    r.emit_event(event_type="auto_handled", title="x")
    w = r.why(range_seconds=3600.0, actor="events")
    assert all(rec.get("actor") == "events" for rec in w["records"])
