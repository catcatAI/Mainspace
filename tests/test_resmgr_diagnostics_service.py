from runtime.resmgr import ResMgr
from runtime.resmgr_diagnostics import DecisionQueryService


def test_why_preserves_filters_aggregation_order_and_result_shape():
    rows = [
        {"record_id": "d1", "ts": 60.0, "actor": "resmgr", "rule": "place", "reversible": True},
        {"record_id": "d2", "ts": 80.0, "actor": "gc", "rule": "sweep", "reversible": False},
        {"record_id": "d3", "ts": 95.0, "actor": "resmgr", "rule": "place", "reversible": True},
    ]
    calls = []

    def reader(path, **filters):
        calls.append((path, filters))
        return list(rows)

    service = DecisionQueryService("virtual/decisions.jsonl", reader=reader)
    result = service.why(range_seconds=50.0, now=100.0, actor="resmgr",
                         rule="place", limit=1)
    assert calls == [("virtual/decisions.jsonl", {
        "since": 50.0, "actor": "resmgr", "rule": "place",
    })]
    assert result == {
        "ok": True, "range_seconds": 50.0, "since": 50.0, "now": 100.0,
        "count": 1, "reversible_count": 1,
        "by_actor": {"resmgr": 1}, "by_rule": {"place": 1},
        "records": [rows[-1]],
    }


def test_explain_decision_preserves_found_and_unknown_shapes():
    row = {"record_id": "decision-7", "actor": "resmgr", "rule": "place"}
    service = DecisionQueryService("virtual/decisions.jsonl",
                                   reader=lambda _path, **_filters: [row])
    assert service.explain_decision("decision-7") == {"ok": True, "record": row}
    assert service.explain_decision("missing") == {
        "ok": False, "reason": "unknown record",
    }


def test_query_service_preserves_legacy_missing_path_reader_behavior():
    called = []

    def reader(path, **kwargs):
        called.append((path, kwargs))
        if path is None:
            raise AttributeError("legacy reader requires a path")
        return []

    service = DecisionQueryService(None, reader=reader)
    try:
        service.why(now=10.0)
    except AttributeError as exc:
        assert "requires a path" in str(exc)
    else:
        raise AssertionError("missing-path behavior changed unexpectedly")
    assert called == [(None, {"since": 10.0 - 86400.0, "actor": None, "rule": None})]


def test_resmgr_keeps_locked_compatibility_wrappers_for_decision_queries():
    mgr = ResMgr(raw_capacity_bytes=1000)

    class StubQueries:
        def why(self, **kwargs):
            return {"ok": True, "received": kwargs}

        def explain_decision(self, record_id):
            return {"ok": True, "record_id": record_id}

    mgr._decision_queries = StubQueries()
    assert mgr.why(range_seconds=12.0, now=50.0, actor="a", rule="r", limit=3) == {
        "ok": True,
        "received": {"range_seconds": 12.0, "now": 50.0, "actor": "a", "rule": "r", "limit": 3},
    }
    assert mgr.explain_decision("d-1") == {"ok": True, "record_id": "d-1"}
