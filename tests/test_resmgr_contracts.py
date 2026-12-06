from dataclasses import FrozenInstanceError

import pytest

from runtime.resmgr_contracts import (
    AccountingAction,
    AccountingCommand,
    AccountingDomain,
    AccountingErrorCode,
    AccountingReceipt,
    AccountingReceiptState,
    AccountingResult,
    CapacityBucket,
    CapacityObservation,
    CapacitySnapshot,
    ObjectPlacementRecord,
    PlacementResult,
    ReclaimResult,
)


def test_capacity_snapshot_encodes_existing_c_u_r_p_x_equations():
    snapshot = CapacitySnapshot(
        raw_capacity_bytes=1000, used_bytes=100, reserved_bytes=100,
        inflight_bytes=50, regenerable_bytes=200, free_raw_bytes=550,
        available_bytes=750, frozen=False,
    )
    assert snapshot.conservation_ok
    inconsistent = CapacitySnapshot(
        raw_capacity_bytes=1000, used_bytes=100, reserved_bytes=100,
        inflight_bytes=50, regenerable_bytes=200, free_raw_bytes=549,
        available_bytes=750, frozen=False,
    )
    assert not inconsistent.conservation_ok
    with pytest.raises(FrozenInstanceError):
        snapshot.used_bytes = 200


def test_object_placement_record_is_immutable_and_validated():
    record = ObjectPlacementRecord("obj-1", 64, True, "LATENCY", "fast", "P1")
    assert record.object_id == "obj-1" and record.size_bytes == 64
    with pytest.raises(FrozenInstanceError):
        record.tier = "slow"
    with pytest.raises(ValueError):
        ObjectPlacementRecord("", 1, False, "DURABLE", "reliable")
    with pytest.raises(TypeError):
        ObjectPlacementRecord("obj", True, False, "DURABLE", "reliable")


def test_reservation_commands_require_stable_reservation_identity():
    command = AccountingCommand(
        operation_id="update:v1:reserve", action=AccountingAction.RESERVE,
        amount_bytes=128, domain=AccountingDomain.RESERVATION,
        reservation_id="update:v1",
    )
    assert command.reservation_id == "update:v1"
    release = AccountingCommand(
        operation_id="update:v1:release", action=AccountingAction.RELEASE_RESERVATION,
        amount_bytes=128, domain=AccountingDomain.RESERVATION,
        reservation_id="update:v1",
    )
    assert release.action is AccountingAction.RELEASE_RESERVATION
    with pytest.raises(ValueError, match="reservation_id"):
        AccountingCommand("bad", AccountingAction.RESERVE, 1, AccountingDomain.RESERVATION)


def test_delta_and_compensation_commands_bind_domain_and_original_operation():
    delta = AccountingCommand(
        "snapshot:s1:create", AccountingAction.APPLY_DELTA, 256,
        AccountingDomain.SNAPSHOT,
    )
    compensation = AccountingCommand(
        "snapshot:s1:compensate", AccountingAction.COMPENSATE, -256,
        AccountingDomain.SNAPSHOT, related_operation_id="snapshot:s1:create",
    )
    assert delta.amount_bytes == 256
    assert compensation.related_operation_id == delta.operation_id
    with pytest.raises(ValueError, match="related_operation_id"):
        AccountingCommand("bad", AccountingAction.COMPENSATE, -1, AccountingDomain.GC)


def test_quarantine_accounting_transfer_is_explicit_and_identity_bound():
    record = ObjectPlacementRecord("obj-q1", 512, False, "DURABLE", "reliable", "rule-A")
    transfer = AccountingCommand(
        "quarantine:q1:to-r", AccountingAction.TRANSFER, 512,
        AccountingDomain.CAPACITY_TRANSFER, source_bucket=CapacityBucket.USED,
        target_bucket=CapacityBucket.RESERVED, object_id="obj-q1",
        quarantine_item_id="q1", object_record=record,
    )
    assert transfer.source_bucket is CapacityBucket.USED
    assert transfer.target_bucket is CapacityBucket.RESERVED
    with pytest.raises(ValueError, match="must differ"):
        AccountingCommand(
            "bad", AccountingAction.TRANSFER, 1, AccountingDomain.CAPACITY_TRANSFER,
            source_bucket=CapacityBucket.USED, target_bucket=CapacityBucket.USED,
            object_id="obj-q1", quarantine_item_id="q1", object_record=record,
        )


def test_accounting_result_requires_exactly_one_success_or_failure_shape():
    receipt = AccountingReceipt(
        "gc:b1:reserve", AccountingAction.APPLY_DELTA, AccountingDomain.GC,
        32, AccountingReceiptState.APPLIED,
    )
    result = AccountingResult(True, receipt=receipt)
    assert result.ok and result.receipt is receipt
    failed = AccountingResult(False, error_code=AccountingErrorCode.NO_SPACE,
                              reason="insufficient capacity")
    assert not failed.ok and failed.error_code is AccountingErrorCode.NO_SPACE
    with pytest.raises(ValueError):
        AccountingResult(True)
    with pytest.raises(ValueError):
        AccountingResult(False, receipt=receipt)


def test_capacity_observation_is_read_only_and_source_identified():
    observed = CapacityObservation(1000, "injected-test-provider", 123.5)
    assert observed.total_bytes == 1000
    with pytest.raises(FrozenInstanceError):
        observed.total_bytes = 0
    with pytest.raises(ValueError):
        CapacityObservation(-1, "invalid", 1.0)


def test_placement_and_reclaim_results_have_typed_shapes():
    placed = PlacementResult(True, "obj", tier="fast", regenerable=True)
    reclaimed = ReclaimResult(True, 16, ("obj",), ("protected",))
    assert placed.ok and reclaimed.freed_bytes == 16
    with pytest.raises(ValueError):
        PlacementResult(False, "obj")
    with pytest.raises(TypeError):
        ReclaimResult(True, 1, ["obj"], ())
