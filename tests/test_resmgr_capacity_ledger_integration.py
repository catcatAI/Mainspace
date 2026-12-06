from runtime.resmgr import ResMgr
from runtime.resmgr_contracts import AccountingAction, AccountingCommand, AccountingDomain


def test_resmgr_capacity_facade_delegates_to_ledger_and_preserves_dict_shapes():
    resmgr = ResMgr(root=None, raw_capacity_bytes=10_000)
    initial = resmgr.account()
    assert set(initial) == {
        "raw_capacity_bytes", "used_bytes", "reserved_bytes", "inflight_bytes",
        "regenerable_bytes", "free_raw_bytes", "available_bytes",
        "conservation_ok", "frozen",
    }
    assert initial["conservation_ok"]

    durable = resmgr.place("durable", "DURABLE", 100)
    cache = resmgr.place("cache", "DISCARDABLE", 200)
    assert durable["ok"] and cache["ok"]
    assert resmgr.used_bytes() == 100
    assert resmgr.regenerable_bytes() == 200
    assert resmgr.reclaim(["durable", "cache"])["reclaimed"] == ["cache"]
    assert resmgr.has_object("durable") and not resmgr.has_object("cache")
    assert resmgr.account()["conservation_ok"]


def test_legacy_and_identified_update_reservations_are_isolated():
    resmgr = ResMgr(root=None, raw_capacity_bytes=100_000)
    assert resmgr.reserve(64)["ok"]
    staged = resmgr.stage_update(roots={"system": "v1"}, data=b"update", version_id="v1")
    assert staged["ok"]
    assert resmgr._ledger.legacy_inflight_bytes == 64
    assert resmgr._ledger.identified_reservations["update:v1"] == len(b"update")
    assert resmgr.inflight_bytes() == 64 + len(b"update")

    # The legacy amount-only release can consume only the legacy bucket.
    assert resmgr.release_reservation(64)["ok"]
    assert resmgr.inflight_bytes() == len(b"update")
    assert not resmgr.release_reservation(len(b"update"))["ok"]

    assert resmgr.verify_update("v1")["ok"]
    assert resmgr.commit_update("v1")["ok"]
    assert resmgr.inflight_bytes() == 0
    assert resmgr.used_bytes() == len(b"update")
    assert resmgr.rollback_update("v1")["ok"]
    assert resmgr.used_bytes() == 0
    assert resmgr.account()["conservation_ok"]


def test_quarantine_and_restore_move_object_between_u_and_r():
    resmgr = ResMgr(root=None, raw_capacity_bytes=100_000)
    assert resmgr.place("protected", "DURABLE", 512)["ok"]
    used_before = resmgr.used_bytes()
    reserved_before = resmgr.reserved_bytes()
    quarantined = resmgr.quarantine_object("protected", "test")
    assert quarantined["ok"]
    assert not resmgr.has_object("protected")
    assert resmgr.used_bytes() == used_before - 512
    assert resmgr.reserved_bytes() >= reserved_before
    restored = resmgr.restore_quarantine(quarantined["item_id"])
    assert restored["ok"]
    assert resmgr.has_object("protected")
    assert resmgr.used_bytes() == used_before
    assert resmgr.account()["conservation_ok"]


def test_snapshot_and_gc_accounting_are_owned_by_capacity_ledger():
    resmgr = ResMgr(root=None, raw_capacity_bytes=100_000)
    snap = resmgr.create_snapshot(name="s1", manifests=["m"], cost_bytes=128,
                                  operation_id="snapshot:s1:create")
    assert snap["ok"]
    assert resmgr._ledger.snapshot_bytes == 128
    assert resmgr.delete_snapshot(snap["snapshot_id"])["ok"]
    assert resmgr._ledger.snapshot_bytes == 0

    gc = resmgr.gc_register_blob(blob_id="blob-1", size=64)
    assert gc["ok"]
    assert resmgr._ledger.gc_bytes == 64
    assert resmgr.gc_unregister_blob("blob-1")
    assert resmgr._ledger.gc_bytes == 0
    assert resmgr.account()["conservation_ok"]


def test_legacy_private_object_view_is_detached_and_capacity_shape_is_preserved():
    resmgr = ResMgr(root=None, raw_capacity_bytes=10_000)
    assert resmgr.place("viewed", "DURABLE", 100)["ok"]
    old_view = resmgr._objects
    old_view["viewed"]["tier"] = "forged"
    old_view["new-object"] = {"size": 999, "regenerable": False}
    assert resmgr._objects["viewed"]["tier"] == "reliable"
    assert not resmgr.has_object("new-object")

    capacity = resmgr.capacity()
    assert {"available_bytes", "used_bytes", "reserved_bytes", "raw_capacity_bytes", "status", "note"} <= set(capacity)
    assert capacity["used_bytes"] == 100


def test_identified_reservation_is_not_released_by_legacy_public_api():
    resmgr = ResMgr(root=None, raw_capacity_bytes=10_000)
    reserved = resmgr._accounting_port.execute(AccountingCommand(
        "update:isolated:reserve", AccountingAction.RESERVE, 128,
        AccountingDomain.RESERVATION, reservation_id="update:isolated",
    ))
    assert reserved.ok
    failed = resmgr.release_reservation(128)
    assert not failed["ok"]
    assert resmgr.inflight_bytes() == 128
    released = resmgr._accounting_port.execute(AccountingCommand(
        "update:isolated:release", AccountingAction.RELEASE_RESERVATION, 128,
        AccountingDomain.RESERVATION, reservation_id="update:isolated",
    ))
    assert released.ok
    assert resmgr.inflight_bytes() == 0


def test_raw_capacity_validation_and_quarantine_restore_collision_are_fail_closed():
    import pytest

    resmgr = ResMgr(root=None, raw_capacity_bytes=10_000)
    with pytest.raises(ValueError):
        resmgr.set_raw_capacity(-1)
    with pytest.raises(TypeError):
        resmgr.set_raw_capacity(True)

    assert resmgr.place("same-id", "DURABLE", 64)["ok"]
    quarantined = resmgr.quarantine_object("same-id", "test")
    assert quarantined["ok"]
    # A new live object may reuse the identifier while the old copy is quarantined.
    assert resmgr.place("same-id", "DURABLE", 32)["ok"]
    restored = resmgr.restore_quarantine(quarantined["item_id"])
    assert not restored["ok"] and restored["reason"] == "object already registered"
    assert resmgr.has_object("same-id")


def test_legacy_reserve_freeze_and_reserved_cap_dict_compatibility():
    resmgr = ResMgr(root=None, raw_capacity_bytes=1000)
    assert resmgr.freeze(True)["frozen"]
    frozen = resmgr.reserve(1)
    assert not frozen["ok"] and frozen["frozen"]
    resmgr.freeze(False)
    resmgr._isolation_bytes = 200
    over_cap = resmgr.reserve(1)
    assert not over_cap["ok"] and over_cap["over_reserved_cap"]
    resmgr._isolation_bytes = 0
    assert resmgr.reserve(1)["ok"]
    assert resmgr.release_reservation(1)["ok"]
    assert not resmgr.release_reservation(1)["ok"]
