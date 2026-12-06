from runtime.operation_lifecycle import OperationState
from runtime.resmgr import ResMgr
from runtime.resmgr_contracts import ObjectPlacementRecord, AccountingReceiptState


def _manager_with_record():
    mgr = ResMgr(root=None, raw_capacity_bytes=100_000)
    record = ObjectPlacementRecord(
        "object-transfer", 321, False, "DURABLE", "reliable", "placement-rule-X"
    )
    assert mgr._ledger.place(record, mgr._quarantine.used_bytes()).ok
    return mgr, record


def test_quarantine_restore_preserves_exact_record_and_is_replayable():
    mgr, record = _manager_with_record()
    moved = mgr.quarantine_object("object-transfer", "test", operation_id="op:to-r",
                                  item_id="q:stable", now=10.0)
    assert moved["ok"]
    assert mgr._ledger.get_object(record.object_id) is None
    item = mgr._quarantine.get_snapshot("q:stable")
    assert item.object_record == record
    assert mgr._quarantine.used_bytes() == record.size_bytes

    replay = mgr.quarantine_object("object-transfer", "test", operation_id="op:to-r",
                                   item_id="q:stable", now=10.0)
    assert replay["ok"] and replay["receipt"].state is AccountingReceiptState.REPLAYED
    assert mgr._quarantine.used_bytes() == record.size_bytes

    restored = mgr.restore_quarantine("q:stable", now=20.0, operation_id="op:to-u")
    assert restored["ok"]
    assert mgr._ledger.get_object(record.object_id) == record
    assert mgr._quarantine.used_bytes() == 0
    replay_restore = mgr.restore_quarantine("q:stable", now=20.0, operation_id="op:to-u")
    assert replay_restore["ok"]
    assert replay_restore["receipt"].state is AccountingReceiptState.REPLAYED
    assert mgr._ledger.get_object(record.object_id) == record
    assert mgr.account()["conservation_ok"]


def test_transfer_operation_id_conflict_does_not_mutate_second_object():
    mgr, first = _manager_with_record()
    second = ObjectPlacementRecord("other-object", 111, False, "DURABLE", "reliable")
    assert mgr._ledger.place(second, mgr._quarantine.used_bytes()).ok
    assert mgr.quarantine_object(first.object_id, "first", operation_id="same-op",
                                 item_id="q-first")["ok"]
    conflict = mgr.quarantine_object(second.object_id, "second", operation_id="same-op",
                                    item_id="q-second")
    assert not conflict["ok"]
    assert mgr._ledger.get_object(second.object_id) == second
    assert mgr._quarantine.get_snapshot("q-second") is None


def test_quarantine_child_effect_then_raise_is_observed_and_completed():
    mgr, record = _manager_with_record()
    original = mgr._quarantine.transfer_in

    def effect_then_raise(**kwargs):
        original(**kwargs)
        raise RuntimeError("child response lost after publication")

    mgr._quarantine.transfer_in = effect_then_raise
    result = mgr.quarantine_object(record.object_id, "test", operation_id="effect:child",
                                   item_id="q-effect-child")
    assert result["ok"]
    assert mgr._ledger.get_object(record.object_id) is None
    assert mgr._quarantine.get_snapshot("q-effect-child").object_record == record
    assert mgr._operation_lifecycle.get("effect:child").state is OperationState.APPLIED


def test_ledger_effect_then_raise_is_observed_and_completed():
    mgr, record = _manager_with_record()
    original = mgr._ledger.transfer_object_to_reserved

    def effect_then_raise(value):
        original(value)
        raise RuntimeError("ledger response lost after removal")

    mgr._ledger.transfer_object_to_reserved = effect_then_raise
    result = mgr.quarantine_object(record.object_id, "test", operation_id="effect:ledger",
                                   item_id="q-effect-ledger")
    assert result["ok"]
    assert mgr._ledger.get_object(record.object_id) is None
    assert mgr._quarantine.get_snapshot("q-effect-ledger").object_record == record


def test_restore_ledger_effect_then_raise_is_observed_and_completed():
    mgr, record = _manager_with_record()
    quarantined = mgr.quarantine_object(record.object_id, "test", operation_id="restore:src",
                                        item_id="q-restore-ledger")
    assert quarantined["ok"]
    original = mgr._ledger.transfer_object_to_used

    def effect_then_raise(value):
        original(value)
        raise RuntimeError("ledger response lost after restore")

    mgr._ledger.transfer_object_to_used = effect_then_raise
    restored = mgr.restore_quarantine("q-restore-ledger", operation_id="restore:dst")
    assert restored["ok"]
    assert mgr._ledger.get_object(record.object_id) == record
    assert mgr._quarantine.get_snapshot("q-restore-ledger").restored


def test_restore_child_effect_then_raise_is_observed_and_completed():
    mgr, record = _manager_with_record()
    assert mgr.quarantine_object(record.object_id, "test", operation_id="restore2:src",
                                 item_id="q-restore-child")["ok"]
    original = mgr._quarantine.transfer_out

    def effect_then_raise(item_id, now):
        original(item_id, now)
        raise RuntimeError("child response lost after restore")

    mgr._quarantine.transfer_out = effect_then_raise
    restored = mgr.restore_quarantine("q-restore-child", operation_id="restore2:dst")
    assert restored["ok"]
    assert mgr._ledger.get_object(record.object_id) == record
    assert mgr._quarantine.get_snapshot("q-restore-child").restored


def test_restore_child_failure_before_effect_rolls_back_u_publication():
    mgr, record = _manager_with_record()
    assert mgr.quarantine_object(record.object_id, "test", operation_id="rollback:src",
                                 item_id="q-rollback")["ok"]
    original = mgr._quarantine.transfer_out

    def fail_before_effect(item_id, now):
        raise RuntimeError("injected before child mutation")

    mgr._quarantine.transfer_out = fail_before_effect
    failed = mgr.restore_quarantine("q-rollback", operation_id="rollback:dst")
    assert not failed["ok"]
    assert mgr._ledger.get_object(record.object_id) is None
    assert not mgr._quarantine.get_snapshot("q-rollback").restored
    assert mgr._quarantine.used_bytes() == record.size_bytes
    assert original is not None


def test_quarantine_child_failure_before_effect_leaves_used_record_intact():
    mgr, record = _manager_with_record()

    def fail_before_effect(**kwargs):
        raise RuntimeError("injected before Quarantine mutation")

    mgr._quarantine.transfer_in = fail_before_effect
    failed = mgr.quarantine_object(record.object_id, "test", operation_id="fail:before",
                                  item_id="q-fail-before")
    assert not failed["ok"]
    assert mgr._ledger.get_object(record.object_id) == record
    assert mgr._quarantine.get_snapshot("q-fail-before") is None
    assert mgr._quarantine.used_bytes() == 0
    assert mgr._operation_lifecycle.get("fail:before").state is OperationState.APPLYING


def test_quarantine_transfer_evidence_reconciles_with_lifecycle_authority():
    mgr, record = _manager_with_record()
    moved = mgr.quarantine_object(record.object_id, "test", operation_id="evidence:to-r",
                                  item_id="q-evidence")
    assert moved["ok"]
    restored = mgr.restore_quarantine("q-evidence", operation_id="evidence:to-u")
    assert restored["ok"]
    report = mgr.reconcile_operation_lifecycle()
    assert report.safe_to_continue, report.findings
    history = mgr.child_operation_history()["quarantine"]
    assert [event.action for event in history] == ["used_to_reserved", "reserved_to_used"]
    assert history[1].related_operation_id == "evidence:to-r"


def test_quarantine_ledger_failure_before_effect_rolls_back_child_publication():
    mgr, record = _manager_with_record()

    def fail_before_effect(value):
        raise RuntimeError("injected before ledger mutation")

    mgr._ledger.transfer_object_to_reserved = fail_before_effect
    failed = mgr.quarantine_object(record.object_id, "test", operation_id="ledger:before",
                                  item_id="q-ledger-before")
    assert not failed["ok"]
    assert mgr._ledger.get_object(record.object_id) == record
    assert mgr._quarantine.get_snapshot("q-ledger-before") is None
    assert mgr._quarantine.used_bytes() == 0


def test_transfer_receipt_exposes_stable_object_item_and_direction():
    mgr, record = _manager_with_record()
    result = mgr.quarantine_object(record.object_id, "test", operation_id="receipt:to-r",
                                   item_id="q-receipt")
    assert result["ok"]
    receipt = result["receipt"]
    assert receipt.operation_id == "receipt:to-r"
    assert receipt.object_id == record.object_id
    assert receipt.quarantine_item_id == "q-receipt"
    assert receipt.source_bucket.value == "used"
    assert receipt.target_bucket.value == "reserved"


def test_expiry_gc_candidate_handoff_releases_r_but_does_not_physically_collect():
    mgr = ResMgr(root=None, raw_capacity_bytes=100_000)
    record = ObjectPlacementRecord("expire-object", 77, False, "DURABLE", "reliable")
    assert mgr._ledger.place(record, mgr._quarantine.used_bytes()).ok
    moved = mgr.quarantine_object(record.object_id, "ttl", ttl_days=1, now=1000.0)
    assert moved["ok"]
    item_id = moved["item_id"]
    assert mgr._quarantine.used_bytes() == 77
    assert mgr._gc.root_snapshot(f"quarantine:{item_id}") == (record.object_id,)

    expired = mgr.expire_quarantine(now=moved["expires_at"] + 1)
    assert expired == [item_id]
    assert mgr._quarantine.used_bytes() == 0
    assert mgr._gc.blob_snapshot(record.object_id)["candidate"]
    assert mgr._gc.collect(now=1000.0 + 86400.0) == []
    assert mgr._gc.blob_snapshot(record.object_id) is not None
    assert mgr.account()["conservation_ok"]


def test_expiry_with_external_reference_retains_quarantine_and_r():
    mgr = ResMgr(root=None, raw_capacity_bytes=100_000)
    record = ObjectPlacementRecord("shared-object", 88, False, "DURABLE", "reliable")
    assert mgr._ledger.place(record, mgr._quarantine.used_bytes()).ok
    assert mgr._gc.register_quarantine_blob(blob_id=record.object_id, size=record.size_bytes)["ok"]
    assert mgr._gc.add_root("external-reference", [record.object_id])["ok"]
    moved = mgr.quarantine_object(record.object_id, "shared", ttl_days=1, now=1000.0)
    assert moved["ok"]
    item_id = moved["item_id"]

    assert mgr.expire_quarantine(now=moved["expires_at"] + 1) == []
    item = mgr._quarantine.get_snapshot(item_id)
    assert item.gc_handoff_state == "retained_referenced"
    assert not item.deleted
    assert mgr._quarantine.used_bytes() == record.size_bytes
    assert set(mgr._gc.blob_snapshot(record.object_id)["roots"]) == {
        "external-reference", f"quarantine:{item_id}"
    }
    # A generic sweep cannot reclaim a Quarantine-owned blob without explicit handoff.
    assert mgr.gc_sweep() == []
    assert mgr._quarantine.used_bytes() == record.size_bytes


def test_unknown_or_mismatched_gc_reference_evidence_retains_r():
    mgr, record = _manager_with_record()
    moved = mgr.quarantine_object(record.object_id, "unknown", ttl_days=1, now=1000.0)
    assert moved["ok"]
    item_id = moved["item_id"]
    mgr._gc.roots.pop(f"quarantine:{item_id}")
    mgr._gc.blobs[record.object_id].roots.discard(f"quarantine:{item_id}")
    assert mgr.gc_sweep() == []
    assert mgr.expire_quarantine(now=moved["expires_at"] + 1) == []
    assert mgr._quarantine.used_bytes() == record.size_bytes
    assert mgr._quarantine.get_snapshot(item_id).gc_handoff_state == "unresolved"

    mgr2, record2 = _manager_with_record()
    moved2 = mgr2.quarantine_object(record2.object_id, "mismatch", ttl_days=1, now=1000.0)
    mgr2._gc.blobs[record2.object_id].size += 1
    assert mgr2.expire_quarantine(now=moved2["expires_at"] + 1) == []
    assert mgr2._quarantine.used_bytes() == record2.size_bytes


def test_early_delete_waits_for_24h_then_uses_same_gc_handoff():
    mgr, record = _manager_with_record()
    moved = mgr.quarantine_object(record.object_id, "pressure", now=1000.0)
    item_id = moved["item_id"]
    assert mgr.request_early_quarantine_delete(item_id, now=1000.0)["ok"]
    early = mgr.early_delete_quarantine(item_id, now=1000.0 + 100)
    assert not early["ok"] and early["reason"] == "24h wait not elapsed"
    assert mgr._quarantine.used_bytes() == record.size_bytes
    handed = mgr.early_delete_quarantine(item_id, now=1000.0 + 86400.0)
    assert handed["ok"] and handed["gc_candidate"]
    assert mgr._quarantine.used_bytes() == 0
    assert mgr._gc.blob_snapshot(record.object_id)["candidate"]


def test_gc_root_removal_effect_then_raise_is_reconciled_before_r_release():
    mgr, record = _manager_with_record()
    moved = mgr.quarantine_object(record.object_id, "effect", ttl_days=1, now=1000.0)
    item_id = moved["item_id"]
    original = mgr._gc.remove_root

    def effect_then_raise(root_id):
        result = original(root_id)
        if root_id == f"quarantine:{item_id}":
            raise RuntimeError("GC root removal response lost")
        return result

    mgr._gc.remove_root = effect_then_raise
    expired = mgr.expire_quarantine(now=moved["expires_at"] + 1)
    assert expired == [item_id]
    assert mgr._quarantine.used_bytes() == 0
    assert mgr._gc.blob_snapshot(record.object_id)["candidate"]


def test_gc_root_removal_before_effect_keeps_r_and_blocks_global_sweep():
    mgr, record = _manager_with_record()
    moved = mgr.quarantine_object(record.object_id, "fail", ttl_days=1, now=1000.0)
    item_id = moved["item_id"]

    def fail_before_effect(root_id):
        raise RuntimeError("GC root removal rejected")

    mgr._gc.remove_root = fail_before_effect
    assert mgr.expire_quarantine(now=moved["expires_at"] + 1) == []
    assert mgr._quarantine.used_bytes() == record.size_bytes
    assert mgr._gc.root_snapshot(f"quarantine:{item_id}") == (record.object_id,)
    assert mgr.gc_sweep() == []


def test_restore_transfers_gc_root_back_to_object_owner():
    mgr, record = _manager_with_record()
    moved = mgr.quarantine_object(record.object_id, "restore", item_id="q-root-restore",
                                  operation_id="root-restore:to-r")
    assert moved["ok"]
    restored = mgr.restore_quarantine("q-root-restore", operation_id="root-restore:to-u")
    assert restored["ok"]
    assert mgr._gc.root_snapshot("resmgr-object:" + record.object_id) == (record.object_id,)
    assert mgr._gc.root_snapshot("quarantine:q-root-restore") is None
    assert not mgr._gc.blob_snapshot(record.object_id)["quarantine_owned"]
    assert mgr._gc.blob_snapshot(record.object_id)["roots"] == ("resmgr-object:" + record.object_id,)


def test_restore_gc_root_removal_effect_then_raise_is_reconciled():
    mgr, record = _manager_with_record()
    moved = mgr.quarantine_object(record.object_id, "restore-effect", item_id="q-root-effect",
                                  operation_id="root-effect:to-r")
    assert moved["ok"]
    original = mgr._gc.remove_root

    def effect_then_raise(root_id):
        result = original(root_id)
        if root_id == "quarantine:q-root-effect":
            raise RuntimeError("restore root removal response lost")
        return result

    mgr._gc.remove_root = effect_then_raise
    restored = mgr.restore_quarantine("q-root-effect", operation_id="root-effect:to-u")
    assert restored["ok"]
    assert mgr._ledger.get_object(record.object_id) == record
    assert mgr._gc.root_snapshot("quarantine:q-root-effect") is None
    assert mgr._gc.root_snapshot("resmgr-object:" + record.object_id) == (record.object_id,)


def test_gc_accounting_effect_then_raise_keeps_quarantine_r_until_reconciled():
    mgr, record = _manager_with_record()
    # Model a pre-existing GC-accounted representation of the same blob.
    assert mgr._gc.register_blob(blob_id=record.object_id, size=record.size_bytes)["ok"]
    moved = mgr.quarantine_object(record.object_id, "accounting-ambiguous",
                                  ttl_days=1, now=1000.0)
    assert moved["ok"]
    original = mgr._ledger.apply_accounting_delta

    def effect_then_raise(domain, delta):
        original(domain, delta)
        if domain == "gc" and delta < 0:
            raise RuntimeError("GC accounting response lost")

    mgr._ledger.apply_accounting_delta = effect_then_raise
    assert mgr.expire_quarantine(now=moved["expires_at"] + 1) == []
    item = mgr._quarantine.get_snapshot(moved["item_id"])
    blob = mgr._gc.blob_snapshot(record.object_id)
    assert not item.deleted and item.gc_handoff_state == "unresolved"
    assert item.size == mgr._quarantine.used_bytes() == record.size_bytes
    assert blob["candidate"] and not blob["candidate_ready"]
    assert mgr._gc.collect(now=10**12) == []
    report = mgr.reconcile_operation_lifecycle()
    from runtime.operation_reconciliation import ReconciliationStatus
    assert not report.safe_to_continue
    assert report.by_status(ReconciliationStatus.UNRESOLVED_APPLY)


def test_external_root_registered_before_blob_is_still_observed():
    mgr, record = _manager_with_record()
    assert mgr._gc.add_root("external-before-register", [record.object_id])["ok"]
    moved = mgr.quarantine_object(record.object_id, "pre-existing-root",
                                  ttl_days=1, now=1000.0)
    assert moved["ok"]
    assert "external-before-register" in mgr._gc.blob_snapshot(record.object_id)["roots"]
    assert mgr.expire_quarantine(now=moved["expires_at"] + 1) == []
    assert mgr._quarantine.used_bytes() == record.size_bytes
    assert mgr._quarantine.get_snapshot(moved["item_id"]).gc_handoff_state == "retained_referenced"
