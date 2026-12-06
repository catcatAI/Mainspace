from runtime.operation_lifecycle import OperationState
from runtime.resmgr import ResMgr
from runtime.resmgr_contracts import (
    AccountingAction, AccountingCommand, AccountingDomain,
    AccountingErrorCode, AccountingReceiptState,
)


def test_typed_port_reservation_replay_and_full_payload_binding():
    mgr = ResMgr(root=None, raw_capacity_bytes=100_000)
    port = mgr._accounting_port
    reserve = AccountingCommand(
        "test:reservation:reserve", AccountingAction.RESERVE, 64,
        AccountingDomain.RESERVATION, reservation_id="test:reservation",
    )
    first = port.execute(reserve)
    replay = port.execute(reserve)
    assert first.ok and first.receipt.state is AccountingReceiptState.APPLIED
    assert replay.ok and replay.receipt.state is AccountingReceiptState.REPLAYED
    assert mgr.inflight_bytes() == 64

    different_owner = AccountingCommand(
        "test:reservation:reserve", AccountingAction.RESERVE, 64,
        AccountingDomain.RESERVATION, reservation_id="test:other-reservation",
    )
    conflict = port.execute(different_owner)
    assert not conflict.ok and conflict.error_code is AccountingErrorCode.OPERATION_ID_CONFLICT
    assert mgr.inflight_bytes() == 64

    release = AccountingCommand(
        "test:reservation:release", AccountingAction.RELEASE_RESERVATION, 64,
        AccountingDomain.RESERVATION, reservation_id="test:reservation",
    )
    assert port.execute(release).ok
    assert port.execute(release).receipt.state is AccountingReceiptState.REPLAYED
    assert mgr.inflight_bytes() == 0


def test_typed_port_delta_payload_and_exact_compensation_are_idempotent():
    mgr = ResMgr(root=None, raw_capacity_bytes=100_000)
    port = mgr._accounting_port
    commit = AccountingCommand(
        "update:v1:commit", AccountingAction.APPLY_DELTA, 128,
        AccountingDomain.UPDATE_COMMITTED,
    )
    assert port.execute(commit).ok
    assert port.execute(commit).receipt.state is AccountingReceiptState.REPLAYED
    assert mgr._committed_update_bytes == 128

    mismatch = AccountingCommand(
        "update:v1:commit", AccountingAction.APPLY_DELTA, 129,
        AccountingDomain.UPDATE_COMMITTED,
    )
    conflict = port.execute(mismatch)
    assert not conflict.ok and conflict.error_code is AccountingErrorCode.OPERATION_ID_CONFLICT
    assert mgr._committed_update_bytes == 128

    compensation = AccountingCommand(
        "update:v1:rollback-commit", AccountingAction.COMPENSATE, -128,
        AccountingDomain.UPDATE_COMMITTED,
        related_operation_id="update:v1:commit",
    )
    result = port.execute(compensation)
    assert result.ok and result.receipt.state is AccountingReceiptState.COMPENSATED
    assert mgr._committed_update_bytes == 0
    assert mgr._operation_lifecycle.get("update:v1:commit").state is OperationState.COMPENSATED
    assert port.execute(compensation).receipt.state is AccountingReceiptState.COMPENSATED
    assert mgr._committed_update_bytes == 0


def test_compensation_must_reverse_the_exact_original_domain_and_amount():
    mgr = ResMgr(root=None, raw_capacity_bytes=100_000)
    port = mgr._accounting_port
    original = AccountingCommand(
        "update:v1:commit", AccountingAction.APPLY_DELTA, 32,
        AccountingDomain.UPDATE_COMMITTED,
    )
    assert port.execute(original).ok
    wrong = AccountingCommand(
        "update:v1:rollback-commit", AccountingAction.COMPENSATE, -31,
        AccountingDomain.UPDATE_COMMITTED, related_operation_id="update:v1:commit",
    )
    result = port.execute(wrong)
    assert not result.ok and result.error_code is AccountingErrorCode.INVALID_COMMAND
    assert mgr._committed_update_bytes == 32

    correct = AccountingCommand(
        "update:v1:rollback-commit", AccountingAction.COMPENSATE, -32,
        AccountingDomain.UPDATE_COMMITTED, related_operation_id="update:v1:commit",
    )
    assert port.execute(correct).ok
    assert mgr._committed_update_bytes == 0
    assert mgr._operation_lifecycle.get("update:v1:commit").state is OperationState.COMPENSATED


def test_ambiguous_apply_cannot_be_compensated_and_keeps_capacity_reserved():
    mgr = ResMgr(root=None, raw_capacity_bytes=100_000)
    port = mgr._accounting_port
    original_apply = mgr._ledger.apply_accounting_delta

    def effect_then_raise(domain, delta):
        original_apply(domain, delta)
        if domain == "update_committed" and delta > 0:
            raise RuntimeError("effect outcome ambiguous")

    mgr._ledger.apply_accounting_delta = effect_then_raise
    command = AccountingCommand(
        "update:v2:commit", AccountingAction.APPLY_DELTA, 64,
        AccountingDomain.UPDATE_COMMITTED,
    )
    result = port.execute(command)
    assert not result.ok and result.error_code is AccountingErrorCode.OPERATION_NOT_REPLAYABLE
    assert mgr._operation_lifecycle.get("update:v2:commit").state is OperationState.APPLYING

    compensation = AccountingCommand(
        "update:v2:rollback-commit", AccountingAction.COMPENSATE, -64,
        AccountingDomain.UPDATE_COMMITTED, related_operation_id="update:v2:commit",
    )
    failed = port.execute(compensation)
    assert not failed.ok and failed.error_code is AccountingErrorCode.OPERATION_NOT_REPLAYABLE
    # The ledger still reflects the applied side effect; no blind compensation ran.
    assert mgr._committed_update_bytes == 64


def test_update_snapshot_gc_children_use_typed_port_and_reconcile_evidence():
    mgr = ResMgr(root=None, raw_capacity_bytes=100_000)
    assert mgr.stage_update(roots={"system": "v1"}, data=b"abc", version_id="v1")["ok"]
    assert mgr.verify_update("v1")["ok"]
    assert mgr.commit_update("v1")["ok"]
    snapshot = mgr.create_snapshot(name="s", manifests=["m"], cost_bytes=12,
                                   operation_id="snapshot:s:create")
    assert snapshot["ok"]
    assert mgr.delete_snapshot(snapshot["snapshot_id"])["ok"]
    assert mgr.gc_register_blob(blob_id="blob", size=16)["ok"]
    assert mgr.gc_sweep() == ["blob"]

    report = mgr.reconcile_operation_lifecycle()
    assert report.safe_to_continue, report.findings
    history = mgr.child_operation_history()
    assert {event.action for event in history["update"]} >= {"reserve", "commit", "release"}
    assert history["snapshot"] and history["gc"]


def test_gc_unregister_after_sweep_does_not_double_release_accounting():
    mgr = ResMgr(root=None, raw_capacity_bytes=100_000)
    assert mgr.gc_register_blob(blob_id="blob-after-sweep", size=40)["ok"]
    assert mgr._gc_bytes == 40
    assert mgr.gc_sweep() == ["blob-after-sweep"]
    assert mgr._gc_bytes == 0
    assert mgr._gc.unregister_blob("blob-after-sweep") is True
    assert mgr._gc_bytes == 0
    assert mgr.reconcile_operation_lifecycle().safe_to_continue


def test_compensation_id_payload_conflict_is_rejected_before_second_original_mutates():
    mgr = ResMgr(root=None, raw_capacity_bytes=100_000)
    port = mgr._accounting_port
    first = AccountingCommand(
        "snapshot:first:create", AccountingAction.APPLY_DELTA, 20,
        AccountingDomain.SNAPSHOT,
    )
    second = AccountingCommand(
        "snapshot:second:create", AccountingAction.APPLY_DELTA, 30,
        AccountingDomain.SNAPSHOT,
    )
    assert port.execute(first).ok and port.execute(second).ok

    compensation = AccountingCommand(
        "snapshot:shared:compensate", AccountingAction.COMPENSATE, -20,
        AccountingDomain.SNAPSHOT, related_operation_id="snapshot:first:create",
    )
    assert port.execute(compensation).ok
    conflicting_replay = AccountingCommand(
        "snapshot:shared:compensate", AccountingAction.COMPENSATE, -30,
        AccountingDomain.SNAPSHOT, related_operation_id="snapshot:second:create",
    )
    result = port.execute(conflicting_replay)
    assert not result.ok and result.error_code is AccountingErrorCode.OPERATION_ID_CONFLICT
    assert mgr._operation_lifecycle.get("snapshot:second:create").state is OperationState.APPLIED
    assert mgr._snapshot_bytes == 30


def test_typed_reservation_reports_capacity_and_reserved_cap_errors():
    small = ResMgr(root=None, raw_capacity_bytes=1_000)
    no_space = small._accounting_port.execute(AccountingCommand(
        "test:no-space", AccountingAction.RESERVE, 10_000,
        AccountingDomain.RESERVATION, reservation_id="test:no-space",
    ))
    assert not no_space.ok and no_space.error_code is AccountingErrorCode.NO_SPACE

    reserved_cap = ResMgr(root=None, raw_capacity_bytes=100_000)
    reserved_cap._ledger.isolation_bytes = 20_000
    over_cap = reserved_cap._accounting_port.execute(AccountingCommand(
        "test:reserved-cap", AccountingAction.RESERVE, 1,
        AccountingDomain.RESERVATION, reservation_id="test:reserved-cap",
    ))
    assert not over_cap.ok and over_cap.error_code is AccountingErrorCode.RESERVED_CAP
    assert reserved_cap.inflight_bytes() == 0


def test_reservation_effect_then_raise_is_not_replayed_or_double_reserved():
    mgr = ResMgr(root=None, raw_capacity_bytes=100_000)
    port = mgr._accounting_port
    original_reserve = mgr._ledger.reserve_identified

    def reserve_then_raise(reservation_id, amount, quarantine_bytes, reserved_cap_ratio):
        original_reserve(reservation_id, amount, quarantine_bytes, reserved_cap_ratio)
        raise RuntimeError("reservation applied but response lost")

    mgr._ledger.reserve_identified = reserve_then_raise
    command = AccountingCommand(
        "update:ambiguous:reserve", AccountingAction.RESERVE, 80,
        AccountingDomain.RESERVATION, reservation_id="update:ambiguous",
    )
    first = port.execute(command)
    replay = port.execute(command)
    assert not first.ok and not replay.ok
    assert first.error_code is AccountingErrorCode.OPERATION_NOT_REPLAYABLE
    assert replay.error_code is AccountingErrorCode.OPERATION_NOT_REPLAYABLE
    assert mgr.inflight_bytes() == 80
    assert mgr._operation_lifecycle.get(command.operation_id).state is OperationState.APPLYING


def test_snapshot_and_gc_compensation_use_domain_bound_operation_ids():
    mgr = ResMgr(root=None, raw_capacity_bytes=100_000)
    port = mgr._accounting_port
    for domain, original_id, compensation_id, amount, field in (
        (AccountingDomain.SNAPSHOT, "snapshot:op:create", "snapshot:op:undo", 21, "_snapshot_bytes"),
        (AccountingDomain.GC, "gc:op:register", "gc:op:undo", 34, "_gc_bytes"),
    ):
        original = AccountingCommand(
            original_id, AccountingAction.APPLY_DELTA, amount, domain,
        )
        assert port.execute(original).ok
        compensation = AccountingCommand(
            compensation_id, AccountingAction.COMPENSATE, -amount, domain,
            related_operation_id=original_id,
        )
        assert port.execute(compensation).ok
        assert port.execute(compensation).receipt.state is AccountingReceiptState.COMPENSATED
        assert getattr(mgr, field) == 0
        assert mgr._operation_lifecycle.get(original_id).state is OperationState.COMPENSATED
