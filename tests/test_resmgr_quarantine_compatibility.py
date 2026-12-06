import inspect

import pytest

from runtime.quarantine import QuarantineZone, QuarantinedItem
from runtime.resmgr import ResMgr


def test_quarantine_import_and_low_level_item_projection_remain_compatible():
    zone = QuarantineZone(capacity_bytes=1024)
    result = zone.quarantine(
        obj_id="low-level", size=12, reason="compat", owner="test",
        ttl_days=2, now=100.0, item_id="q-low-level",
    )
    assert set(result) == {"ok", "item_id", "expires_at"}
    assert result["ok"] is True
    snapshot = zone.get_snapshot("q-low-level")
    assert isinstance(snapshot, QuarantinedItem)
    assert snapshot.expires_at == result["expires_at"]
    snapshot.reason = "detached mutation"
    assert zone.get_snapshot("q-low-level").reason == "compat"
    assert zone.list_items() == [{
        "item_id": "q-low-level", "obj_id": "low-level", "owner": "test",
        "reason": "compat", "size": 12, "tier": "reliable",
        "quarantined_at": 100.0, "expires_at": 100.0 + 2 * 86400.0,
        "restored": False, "deleted": False, "gc_handoff_state": "none",
    }]
    assert zone.capacity_snapshot() == {
        "capacity_bytes": 1024, "used_bytes": 12, "available_bytes": 1012,
    }


def test_resmgr_quarantine_public_wrapper_signatures_are_preserved():
    expected = {
        "quarantine_object": ("self", "obj_id", "reason", "owner", "ttl_days", "now", "operation_id", "item_id"),
        "restore_quarantine": ("self", "item_id", "now", "operation_id"),
        "expire_quarantine": ("self", "now"),
        "request_early_quarantine_delete": ("self", "item_id", "now"),
        "early_delete_quarantine": ("self", "item_id", "now"),
        "quarantine_status": ("self",),
    }
    for name, parameters in expected.items():
        assert tuple(inspect.signature(getattr(ResMgr, name)).parameters) == parameters


def test_resmgr_quarantine_view_is_readonly_and_only_exposes_detached_observations():
    mgr = ResMgr(raw_capacity_bytes=4096)
    assert mgr.place("view-object", "DURABLE", 32)["ok"]
    moved = mgr.quarantine_object("view-object", "view", operation_id="view:to-r")
    assert moved["ok"]
    view = mgr.quarantine
    assert view.used_bytes() == 32
    assert view.available_bytes() >= 0
    assert view.list_items()[0]["item_id"] == moved["item_id"]
    snapshot = view.get_snapshot(moved["item_id"])
    snapshot.reason = "forged"
    assert view.get_snapshot(moved["item_id"]).reason == "view"
    assert view.capacity_snapshot()["used_bytes"] == 32
    assert view.retention_snapshot()["active_items"] == 1
    assert mgr.quarantine_capacity()["retained_items"] == 1
    for forbidden in ("items", "_order", "get", "operation_journal",
                      "transfer_in", "mark_gc_candidate", "rollback_transfer_in"):
        with pytest.raises(AttributeError):
            getattr(view, forbidden)


def test_resmgr_quarantine_wrapper_receipts_status_and_history_shapes_remain_stable():
    mgr = ResMgr(raw_capacity_bytes=4096)
    assert mgr.place("shape-object", "DURABLE", 24)["ok"]
    moved = mgr.quarantine_object(
        "shape-object", "shape", owner="owner", ttl_days=2,
        now=100.0, operation_id="shape:to-r", item_id="q-shape",
    )
    assert set(moved) == {"ok", "item_id", "expires_at", "operation_id", "receipt"}
    assert moved["receipt"].operation_id == "shape:to-r"
    status = mgr.quarantine_status()
    assert set(status) == {"capacity_bytes", "used_bytes", "available_bytes", "items"}
    assert status["used_bytes"] == 24
    assert status["items"][0]["item_id"] == "q-shape"
    restored = mgr.restore_quarantine("q-shape", now=101.0, operation_id="shape:to-u")
    assert set(restored) == {
        "ok", "item_id", "obj", "size", "tier", "object_record", "operation_id", "receipt",
    }
    assert restored["ok"] is True
    history = mgr.child_operation_history()
    assert "quarantine" in history
    assert [event.action for event in history["quarantine"]] == [
        "used_to_reserved", "reserved_to_used",
    ]
    observations = mgr._quarantine.operation_observations()
    assert len(observations) == 2
