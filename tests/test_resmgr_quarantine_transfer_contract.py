import pytest

from runtime.resmgr_contracts import (
    AccountingAction, AccountingCommand, AccountingDomain, CapacityBucket,
    ObjectPlacementRecord,
)


def _command(**overrides):
    values = dict(
        operation_id="quarantine:q-1:to-reserved",
        action=AccountingAction.TRANSFER,
        amount_bytes=73,
        domain=AccountingDomain.CAPACITY_TRANSFER,
        source_bucket=CapacityBucket.USED,
        target_bucket=CapacityBucket.RESERVED,
        object_id="object-1",
        quarantine_item_id="q-1",
        object_record=ObjectPlacementRecord(
            "object-1", 73, False, "DURABLE", "reliable", "placement-A"
        ),
        transfer_reason="user request",
        transfer_owner="owner-A",
        transfer_ttl_days=30,
        transfer_now=100.0,
    )
    values.update(overrides)
    return AccountingCommand(**values)


def test_transfer_payload_binds_direction_object_item_full_record_and_policy():
    base = _command()
    different_operation = _command(operation_id="different-op")
    # Operation ID is the lifecycle map key; payload identity binds the effect.
    assert different_operation.operation_id != base.operation_id
    assert different_operation.payload_identity == base.payload_identity
    assert base.payload_identity != _command(
        source_bucket=CapacityBucket.RESERVED, target_bucket=CapacityBucket.USED,
        related_operation_id="quarantine:original:to-reserved",
    ).payload_identity
    assert base.payload_identity != _command(
        object_id="object-2",
        object_record=ObjectPlacementRecord("object-2", 73, False,
                                             "DURABLE", "reliable", "placement-A"),
    ).payload_identity
    assert base.payload_identity != _command(quarantine_item_id="q-2").payload_identity
    assert base.payload_identity != _command(
        object_record=ObjectPlacementRecord("object-1", 73, False,
                                             "DURABLE", "reliable", "placement-B")
    ).payload_identity
    assert base.payload_identity != _command(transfer_reason="different").payload_identity
    assert base.payload_identity != _command(transfer_owner="owner-B").payload_identity
    assert base.payload_identity != _command(transfer_ttl_days=31).payload_identity
    assert base.payload_identity != _command(transfer_now=101.0).payload_identity


def test_transfer_rejects_record_identity_and_amount_mismatch():
    with pytest.raises(ValueError, match="does not match"):
        _command(object_record=ObjectPlacementRecord(
            "other-object", 73, False, "DURABLE", "reliable"
        ))
    with pytest.raises(ValueError, match="size"):
        _command(amount_bytes=72)


def test_transfer_rejects_regenerable_objects_and_invalid_ttl_or_time():
    with pytest.raises(ValueError, match="non-regenerable"):
        _command(object_record=ObjectPlacementRecord(
            "object-1", 73, True, "LATENCY", "fast"
        ))
    with pytest.raises(ValueError, match="positive"):
        _command(transfer_ttl_days=0)
    with pytest.raises(ValueError, match="finite"):
        _command(transfer_now=float("inf"))


def test_transfer_rejects_same_bucket_and_non_quarantine_bucket_pairs():
    with pytest.raises(ValueError, match="must differ"):
        _command(target_bucket=CapacityBucket.USED)
    with pytest.raises(ValueError, match="only USED"):
        _command(target_bucket=CapacityBucket.INFLIGHT)


def test_restore_transfer_requires_exact_original_operation_link():
    with pytest.raises(ValueError, match="original transfer operation"):
        _command(source_bucket=CapacityBucket.RESERVED,
                 target_bucket=CapacityBucket.USED, related_operation_id=None)
    restore = _command(source_bucket=CapacityBucket.RESERVED,
                       target_bucket=CapacityBucket.USED,
                       related_operation_id="quarantine:original:to-reserved")
    assert restore.related_operation_id == "quarantine:original:to-reserved"


def test_quarantine_transfer_cannot_claim_compensation_link():
    with pytest.raises(ValueError, match="cannot carry a compensation link"):
        _command(related_operation_id="unrelated-operation")
