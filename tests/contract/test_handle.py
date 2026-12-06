from runtime.contract.handle import HandleTable, HandleState, RIGHT_READ, RIGHT_WRITE
from runtime.contract.errors import MsError


def test_grant_and_lookup():
    ht = HandleTable()
    h = ht.grant("obj1", RIGHT_READ)
    e = ht.lookup(h)
    assert e is not None
    assert e.object_ref == "obj1"
    assert e.state == HandleState.VALID


def test_close_frees_when_no_refcount():
    ht = HandleTable()
    h = ht.grant("obj1", RIGHT_READ)
    ok, err = ht.close(h)
    assert ok and err is None
    e = ht.lookup(h)
    assert e is not None
    assert e.state == HandleState.FREED


def test_close_grace():
    ht = HandleTable()
    h = ht.grant("obj1", RIGHT_READ)
    lease, err = ht.acquire(h)
    assert err is None
    ok, err = ht.close(h)
    assert ok
    # still CLOSING because refcount > 0
    e = ht.lookup(h)
    assert e.state == HandleState.CLOSING
    assert ht.release(lease) is True
    e = ht.lookup(h)
    assert e.state == HandleState.FREED


def test_revoke():
    ht = HandleTable()
    h = ht.grant("obj1", RIGHT_READ)
    ok, err = ht.revoke(h)
    assert ok
    e = ht.lookup(h)
    assert e.state == HandleState.FREED


def test_stale_vs_bad():
    ht = HandleTable()
    h = ht.grant("obj1", RIGHT_READ)
    ht.close(h)
    _, err = ht.acquire(h)
    assert err == MsError.MS_E_STALE_HANDLE
    # never-existed index
    _, err2 = ht.acquire(0x000000010000FFFF)  # gen=1, idx unlikely
    assert err2 in (MsError.MS_E_BAD_HANDLE, MsError.MS_E_STALE_HANDLE)


def test_generation_increments_on_reuse():
    ht = HandleTable()
    h1 = ht.grant("obj1", RIGHT_READ)
    ht.close(h1)
    h2 = ht.grant("obj2", RIGHT_READ)
    assert h2 != h1
    e2 = ht.lookup(h2)
    assert e2.object_ref == "obj2"


def test_check_rights_rejects_freed_closing_and_revoking_handles():
    ht = HandleTable()
    h = ht.grant("obj1", RIGHT_READ)

    lease, err = ht.acquire(h)
    assert err is None
    assert ht.close(h)[0] is True
    assert ht.check_rights(h, RIGHT_READ) is False
    assert ht.release(lease) is True
    assert ht.check_rights(h, RIGHT_READ) is False

    h2 = ht.grant("obj2", RIGHT_READ)
    lease2, err = ht.acquire(h2)
    assert err is None
    assert ht.revoke(h2)[0] is True
    assert ht.check_rights(h2, RIGHT_READ) is False
    assert ht.release(lease2) is True
    assert ht.check_rights(h2, RIGHT_READ) is False


def test_inspect_and_snapshot_are_immutable_copies():
    from dataclasses import FrozenInstanceError

    ht = HandleTable()
    h = ht.grant("obj1", RIGHT_READ)
    view = ht.inspect(h)
    assert view is not None
    assert view.object_ref == "obj1"
    try:
        view.rights = RIGHT_WRITE
        assert False, "HandleView must be immutable"
    except FrozenInstanceError:
        pass

    snapshot = ht.snapshot()
    assert snapshot[0].encode() == h
    assert isinstance(ht.all_entries()[0], type(view))


def test_release_after_close_frees_once_and_slot_reuse_invalidates_old_generation():
    ht = HandleTable()
    h1 = ht.grant("obj1", RIGHT_READ)
    lease, err = ht.acquire(h1)
    assert err is None
    assert ht.close(h1)[0] is True
    assert ht.release(lease) is True
    assert ht.inspect(h1).state == HandleState.FREED
    h2 = ht.grant("obj2", RIGHT_WRITE)
    assert h2 != h1
    assert ht.inspect(h1) is None
    assert ht.inspect(h2).object_ref == "obj2"


def test_unique_operation_lease_rejects_double_release_and_checks_rights():
    ht = HandleTable()
    h = ht.grant("obj", RIGHT_READ)
    denied, err = ht.acquire(h, RIGHT_WRITE)
    assert denied is None
    assert err == MsError.MS_E_RIGHTS

    lease, err = ht.acquire(h, RIGHT_READ)
    assert err is None
    assert lease.object_ref == "obj"
    assert ht.release(lease) is True
    assert ht.release(lease) is False
    assert ht.inspect(h).refcount == 0


def test_legacy_lookup_returns_mutable_detached_entry_copy():
    ht = HandleTable()
    handle = ht.grant("owner-object", RIGHT_READ)

    legacy = ht.lookup(handle)
    assert legacy is not None
    assert legacy.object_ref == "owner-object"
    assert legacy.state == HandleState.VALID

    # Preserve the legacy mutable data shape without exposing owner state.
    legacy.object_ref = "forged-object"
    legacy.rights = RIGHT_WRITE
    legacy.state = HandleState.FREED
    legacy.refcount = 900

    current = ht.inspect(handle)
    assert current is not None
    assert current.object_ref == "owner-object"
    assert current.rights == RIGHT_READ
    assert current.state == HandleState.VALID
    assert current.refcount == 0

    fresh = ht.lookup(handle)
    assert fresh is not None and fresh.object_ref == "owner-object"
    assert fresh is not legacy


def test_internal_handle_transitions_do_not_depend_on_legacy_lookup_copy():
    ht = HandleTable()
    handle = ht.grant("transition-object", RIGHT_READ)
    legacy = ht.lookup(handle)
    assert legacy is not None
    legacy.state = HandleState.REVOKING

    lease, error = ht.acquire(handle, RIGHT_READ)
    assert error is None and lease is not None
    assert ht.close(handle)[0] is True
    assert ht.inspect(handle).state == HandleState.CLOSING
    assert ht.release(lease) is True
    assert ht.inspect(handle).state == HandleState.FREED


def test_handle_table_identity_is_unique_and_read_only():
    import pytest
    first = HandleTable()
    second = HandleTable()
    assert first.identity and second.identity and first.identity != second.identity
    with pytest.raises(AttributeError):
        first.identity = "forged"
