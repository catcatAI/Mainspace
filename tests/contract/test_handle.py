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
    entry, err = ht.acquire(h)
    assert err is None
    ok, err = ht.close(h)
    assert ok
    # still CLOSING because refcount > 0
    e = ht.lookup(h)
    assert e.state == HandleState.CLOSING
    ht.release(h)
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
