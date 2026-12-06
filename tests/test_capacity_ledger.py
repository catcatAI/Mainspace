import pytest

from runtime.capacity_ledger import CapacityLedger, CapacityLedgerError
from runtime.resmgr_contracts import ObjectPlacementRecord


def test_capacity_ledger_owns_c_u_r_p_x_without_creating_a_second_lock():
    ledger = CapacityLedger(10_000)
    assert not hasattr(ledger, "_lock")
    placed_u = ledger.place(ObjectPlacementRecord("u", 100, False, "DURABLE", "reliable"), 0)
    placed_x = ledger.place(ObjectPlacementRecord("x", 200, True, "DISCARDABLE", "cheap"), 0)
    assert placed_u.ok and placed_x.ok
    ledger.reserve_legacy(50)
    ledger.reserve_identified("update:v1", 70, 0, 0.12)
    snapshot = ledger.snapshot(0)
    assert snapshot.used_bytes == 100
    assert snapshot.regenerable_bytes == 200
    assert snapshot.inflight_bytes == 120
    assert snapshot.conservation_ok


def test_legacy_reservation_bucket_cannot_release_identified_reservation():
    ledger = CapacityLedger(10_000)
    ledger.reserve_identified("update:v2", 128, 0, 0.12)
    assert ledger.inflight_bytes() == 128
    assert ledger.legacy_inflight_bytes == 0
    assert not ledger.release_legacy(128)
    assert ledger.identified_reservations["update:v2"] == 128
    assert ledger.release_identified("update:v2", 128)
    assert ledger.inflight_bytes() == 0


def test_identified_reservation_payload_and_release_amount_are_exact():
    ledger = CapacityLedger(10_000)
    ledger.reserve_identified("snapshot:s1", 64, 0, 0.12)
    with pytest.raises(CapacityLedgerError, match="already exists"):
        ledger.reserve_identified("snapshot:s1", 64, 0, 0.12)
    assert not ledger.release_identified("snapshot:s1", 63)
    assert ledger.release_identified("snapshot:s1", 64)


def test_place_reclaim_and_tier_updates_preserve_object_semantics():
    ledger = CapacityLedger(10_000)
    assert ledger.place(ObjectPlacementRecord("durable", 100, False, "DURABLE", "reliable"), 0).ok
    assert ledger.place(ObjectPlacementRecord("cache", 200, True, "DISCARDABLE", "cheap"), 0).ok
    assert ledger.update_tier("durable", "capacity")
    result = ledger.reclaim(("durable", "cache", "missing"))
    assert result.freed_bytes == 200
    assert result.reclaimed == ("cache",)
    assert result.skipped == ("durable", "missing")
    assert ledger.get_object("durable").tier == "capacity"


def test_quarantine_transfer_can_remove_and_restore_exact_object_record():
    ledger = CapacityLedger(10_000)
    record = ObjectPlacementRecord("quarantined", 512, False, "DURABLE", "reliable")
    assert ledger.place(record, 0).ok
    removed = ledger.remove_object("quarantined")
    assert removed == record
    assert ledger.used_bytes() == 0
    assert ledger.restore_object(removed)
    assert ledger.get_object("quarantined") == record
    assert not ledger.restore_object(record)


def test_accounting_delta_is_idempotency_neutral_but_underflow_safe():
    ledger = CapacityLedger(10_000)
    ledger.apply_accounting_delta("snapshot", 128)
    ledger.apply_accounting_delta("gc", 64)
    ledger.apply_accounting_delta("update_committed", 32)
    assert ledger.used_bytes() == 224
    ledger.apply_accounting_delta("snapshot", -128)
    with pytest.raises(RuntimeError, match="underflow"):
        ledger.apply_accounting_delta("gc", -65)
    assert ledger.snapshot(0).conservation_ok


def test_capacity_shrink_is_observable_as_inconsistent_and_invalid_values_rejected():
    ledger = CapacityLedger(1000)
    ledger.place(ObjectPlacementRecord("used", 900, False, "DURABLE", "reliable"), 0)
    ledger.set_raw_capacity(500)
    assert not ledger.snapshot(0).conservation_ok
    with pytest.raises(ValueError):
        ledger.set_raw_capacity(-1)
    with pytest.raises(TypeError):
        ledger.set_raw_capacity(True)


def test_legacy_reserve_checks_freeze_reserved_cap_and_available_capacity():
    ledger = CapacityLedger(1000)
    with pytest.raises(CapacityLedgerError) as frozen:
        ledger.set_frozen(True)
        ledger.reserve_legacy(1)
    assert frozen.value.code == "FROZEN"
    ledger.set_frozen(False)
    ledger.isolation_bytes = 200
    with pytest.raises(CapacityLedgerError) as over_cap:
        ledger.reserve_legacy(1, reserved_cap_ratio=0.12)
    assert over_cap.value.code == "RESERVED_CAP"
    ledger.isolation_bytes = 0
    ledger.place(ObjectPlacementRecord("fill", 900, False, "DURABLE", "reliable"), 0)
    with pytest.raises(CapacityLedgerError) as no_space:
        ledger.reserve_legacy(100, reserved_cap_ratio=0.12)
    assert no_space.value.code == "NO_SPACE"
