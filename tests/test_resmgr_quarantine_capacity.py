from runtime.quarantine import QuarantineZone
from runtime.resmgr import ResMgr


def test_zero_byte_item_admission_is_bounded_by_active_and_retained_counts():
    zone = QuarantineZone(
        capacity_bytes=100,
        max_active_items=2,
        max_retained_items=3,
    )
    first = zone.quarantine(obj_id="a", size=0, reason="", now=1.0, item_id="q-a")
    second = zone.quarantine(obj_id="b", size=0, reason="", now=1.0, item_id="q-b")
    assert first["ok"] and second["ok"]
    active_rejected = zone.quarantine(obj_id="c", size=0, reason="", now=1.0, item_id="q-c")
    assert not active_rejected["ok"]
    assert active_rejected["reason"] == "MS_E_QUARANTINE_ITEM_LIMIT"
    assert zone.restore(first["item_id"], now=2.0)["ok"]
    assert zone.restore(second["item_id"], now=2.0)["ok"]
    third = zone.quarantine(obj_id="c", size=0, reason="", now=3.0, item_id="q-c")
    assert third["ok"]
    retained_rejected = zone.quarantine(obj_id="d", size=0, reason="", now=3.0, item_id="q-d")
    assert not retained_rejected["ok"]
    assert retained_rejected["reason"] == "MS_E_QUARANTINE_HISTORY_FULL"
    assert zone._acknowledge_terminal(first["item_id"])
    fourth = zone.quarantine(obj_id="d", size=0, reason="", now=4.0, item_id="q-d")
    assert fourth["ok"]


def test_quarantine_metadata_and_ttl_validation_fail_before_publication():
    zone = QuarantineZone(capacity_bytes=100)
    assert not zone.quarantine(obj_id="", size=0, reason="r")["ok"]
    assert not zone.quarantine(obj_id="x", size=True, reason="r")["ok"]
    assert not zone.quarantine(obj_id="x", size=0, reason="r", ttl_days=0)["ok"]
    assert not zone.quarantine(obj_id="x", size=0, reason="r", ttl_days=36501)["ok"]
    assert not zone.quarantine(obj_id="x", size=0, reason="r" * 1025)["ok"]
    assert not zone.quarantine(obj_id="x", size=0, reason="r", owner="o" * 257)["ok"]
    assert not zone.quarantine(obj_id="x", size=0, reason="r", now=float("inf"))["ok"]
    assert zone.list_items(include_deleted=True, include_restored=True) == []


def test_resmgr_quarantine_preflight_rejects_before_gc_or_ledger_side_effects():
    mgr = ResMgr(raw_capacity_bytes=100_000, quarantine_max_active_items=1)
    assert mgr.place("first-q", "DURABLE", 10)["ok"]
    assert mgr.place("second-q", "DURABLE", 20)["ok"]
    first = mgr.quarantine_object("first-q", "limit", operation_id="limit:first")
    assert first["ok"]
    second = mgr.quarantine_object("second-q", "limit", operation_id="limit:second")
    assert not second["ok"]
    assert second["reason"] == "MS_E_QUARANTINE_ITEM_LIMIT"
    assert mgr._ledger.get_object("second-q") is not None
    assert mgr._gc.blob_snapshot("second-q") is None
    assert mgr._gc.root_snapshot("quarantine:" + second["item_id"]) is None
    assert mgr._operation_lifecycle.get("limit:second") is None


def test_quarantine_journal_capacity_backpressures_before_transfer_and_allows_exact_replay():
    mgr = ResMgr(raw_capacity_bytes=100_000, quarantine_max_journal_records=1)
    assert mgr.place("journal-a", "DURABLE", 10)["ok"]
    assert mgr.place("journal-b", "DURABLE", 10)["ok"]
    first = mgr.quarantine_object(
        "journal-a", "journal", operation_id="journal:one", item_id="q-journal-one",
    )
    assert first["ok"]
    replay = mgr.quarantine_object(
        "journal-a", "journal", operation_id="journal:one", item_id="q-journal-one",
    )
    assert replay["ok"] and replay["receipt"].state.value == "replayed"
    second = mgr.quarantine_object(
        "journal-b", "journal", operation_id="journal:two", item_id="q-journal-two",
    )
    assert not second["ok"]
    assert second["reason"] == "MS_E_QUARANTINE_JOURNAL_FULL"
    assert mgr._ledger.get_object("journal-b") is not None
    assert mgr._gc.blob_snapshot("journal-b") is None
    assert mgr._operation_lifecycle.get("journal:two") is None


def test_restore_journal_capacity_rejection_does_not_restore_or_mutate_u():
    mgr = ResMgr(raw_capacity_bytes=100_000, quarantine_max_journal_records=1)
    assert mgr.place("journal-restore", "DURABLE", 10)["ok"]
    moved = mgr.quarantine_object(
        "journal-restore", "journal", operation_id="journal:restore:in", item_id="q-restore-journal",
    )
    assert moved["ok"]
    rejected = mgr.restore_quarantine("q-restore-journal", operation_id="journal:restore:out")
    assert not rejected["ok"]
    assert rejected["reason"] == "MS_E_QUARANTINE_JOURNAL_FULL"
    assert mgr._ledger.get_object("journal-restore") is None
    assert not mgr._quarantine.get_snapshot("q-restore-journal").restored
    assert mgr._operation_lifecycle.get("journal:restore:out") is None


def test_terminal_acknowledgement_requires_restored_or_ready_gc_candidate_proof():
    mgr = ResMgr(raw_capacity_bytes=100_000)
    assert mgr.place("ack-restore", "DURABLE", 10)["ok"]
    restored_item = mgr.quarantine_object("ack-restore", "ack", operation_id="ack:restore:in")
    assert restored_item["ok"]
    assert not mgr.acknowledge_quarantine_item(restored_item["item_id"])
    assert mgr.restore_quarantine(restored_item["item_id"], operation_id="ack:restore:out")["ok"]
    assert mgr.acknowledge_quarantine_item(restored_item["item_id"])
    assert mgr._quarantine.get_snapshot(restored_item["item_id"]) is None

    assert mgr.place("ack-delete", "DURABLE", 10)["ok"]
    deleted_item = mgr.quarantine_object(
        "ack-delete", "ack", ttl_days=1, now=1000.0, operation_id="ack:delete:in",
    )
    assert deleted_item["ok"]
    assert mgr.expire_quarantine(now=deleted_item["expires_at"] + 1) == [deleted_item["item_id"]]
    assert mgr.acknowledge_quarantine_item(deleted_item["item_id"])
    assert mgr._quarantine.get_snapshot(deleted_item["item_id"]) is None


def test_terminal_acknowledgement_accepts_gc_collection_journal_proof_after_blob_removed():
    mgr = ResMgr(raw_capacity_bytes=100_000)
    assert mgr.place("ack-collected", "DURABLE", 10)["ok"]
    moved = mgr.quarantine_object(
        "ack-collected", "collect", ttl_days=1, now=1000.0,
        operation_id="ack:collect:in",
    )
    assert moved["ok"]
    item_id = moved["item_id"]
    assert mgr.expire_quarantine(now=moved["expires_at"] + 1) == [item_id]
    assert mgr.gc_collect(now=10**12) == ["ack-collected"]
    assert mgr._gc.blob_snapshot("ack-collected") is None
    assert mgr.acknowledge_quarantine_item(item_id)


def test_expiry_handoff_batch_is_bounded_and_rotates_without_starvation():
    mgr = ResMgr(raw_capacity_bytes=1_000_000)
    item_ids = []
    for index in range(65):
        obj_id = f"batch-{index}"
        assert mgr.place(obj_id, "DURABLE", 1)["ok"]
        moved = mgr.quarantine_object(
            obj_id, "batch", ttl_days=1, now=1000.0,
            operation_id=f"batch:op:{index}",
        )
        assert moved["ok"]
        item_ids.append(moved["item_id"])
    first_batch = mgr.expire_quarantine(now=1000.0 + 86401.0)
    assert len(first_batch) == 64
    assert item_ids[-1] not in first_batch
    second_batch = mgr.expire_quarantine(now=1000.0 + 86402.0)
    assert second_batch == [item_ids[-1]]
    assert mgr._quarantine.used_bytes() == 0


def test_quarantine_retention_capacity_is_observable_without_exposing_mutable_state():
    mgr = ResMgr(raw_capacity_bytes=100_000, quarantine_max_active_items=3,
                 quarantine_max_retained_items=7, quarantine_max_journal_records=9)
    snapshot = mgr.quarantine_capacity()
    assert snapshot["max_active_items"] == 3
    assert snapshot["max_retained_items"] == 7
    assert snapshot["max_journal_records"] == 9
    assert snapshot["active_items"] == 0
    assert snapshot["retained_items"] == 0
    assert snapshot["journal_records"] == 0
    assert callable(mgr.quarantine.retention_snapshot)
    assert not hasattr(mgr.quarantine, "_acknowledge_terminal")


def test_explicit_empty_item_id_is_rejected_instead_of_replaced():
    zone = QuarantineZone(capacity_bytes=100)
    result = zone.quarantine(obj_id="empty-id", size=0, reason="", item_id="")
    assert not result["ok"]
    assert "item_id" in result["reason"]
    assert zone.list_items(include_deleted=True, include_restored=True) == []


def test_direct_quarantine_replay_cannot_rebind_transfer_identity():
    zone = QuarantineZone(capacity_bytes=100)
    first = zone.quarantine(obj_id="identity", size=0, reason="", item_id="q-identity")
    assert first["ok"]
    replay = zone.quarantine(
        obj_id="identity", size=0, reason="", item_id="q-identity",
        transfer_operation_id="forged-operation",
    )
    assert not replay["ok"]
    assert zone.get_snapshot("q-identity").transfer_operation_id is None


def test_quarantine_journal_preflight_rejects_oversized_related_operation_before_effect():
    zone = QuarantineZone(capacity_bytes=100)
    result = zone.preflight_transfer_record(
        operation_id="restore", size=0, source="reserved", target="used",
        related_operation_id="x" * 257,
    )
    assert not result["ok"]
    assert "related_operation_id" in result["reason"]
    assert zone.operation_events() == ()


def test_metadata_and_ttl_limits_are_configurable_and_validate_positive_integers():
    zone = QuarantineZone(
        capacity_bytes=100, max_item_id_chars=5, max_object_id_chars=5,
        max_operation_id_chars=5, max_owner_chars=4, max_reason_chars=6,
        max_ttl_days=7,
    )
    assert zone.quarantine(obj_id="123456", size=0, reason="r")["ok"] is False
    assert zone.quarantine(obj_id="valid", size=0, reason="r" * 7)["ok"] is False
    assert zone.quarantine(obj_id="valid", size=0, reason="r", owner="o" * 5)["ok"] is False
    assert zone.quarantine(obj_id="valid", size=0, reason="r", ttl_days=8)["ok"] is False
    assert zone.quarantine(obj_id="valid", size=0, reason="r", item_id="id-too-long")["ok"] is False
    assert zone.preflight_transfer_record(
        operation_id="op-too-long", size=0, source="used", target="reserved",
    )["ok"] is False
    for name in ("max_item_id_chars", "max_object_id_chars", "max_operation_id_chars",
                 "max_owner_chars", "max_reason_chars", "max_ttl_days"):
        try:
            QuarantineZone(capacity_bytes=1, **{name: True})
        except ValueError:
            pass
        else:
            raise AssertionError(f"{name} accepted bool")
