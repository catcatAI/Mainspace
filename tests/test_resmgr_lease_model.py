import pytest

from runtime.resmgr_lease import InMemoryLeaseBackend


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def test_competing_owner_is_denied_until_expiry():
    clock = Clock()
    backend = InMemoryLeaseBackend(clock=clock)
    first = backend.acquire("resmgr/root", "owner-a", 10)
    assert first is not None
    assert first.fencing_epoch == 1
    assert backend.acquire("resmgr/root", "owner-b", 10) is None
    assert backend.validate(first)


def test_expiry_advances_fence_and_rejects_stale_owner():
    clock = Clock()
    backend = InMemoryLeaseBackend(clock=clock)
    stale = backend.acquire("resmgr/root", "owner-a", 5)
    assert stale is not None
    clock.now += 5
    current = backend.acquire("resmgr/root", "owner-b", 5)
    assert current is not None
    assert current.fencing_epoch == stale.fencing_epoch + 1
    assert not backend.validate(stale)
    assert not backend.release(stale)
    assert backend.renew(stale, 5) is None
    assert backend.validate(current)


def test_renew_preserves_epoch_but_replaces_exact_grant():
    clock = Clock()
    backend = InMemoryLeaseBackend(clock=clock)
    first = backend.acquire("resmgr/root", "owner-a", 5)
    renewed = backend.renew(first, 20)
    assert renewed is not None
    assert renewed.fencing_epoch == first.fencing_epoch
    assert renewed.expires_at == 120
    assert not backend.validate(first)
    assert backend.validate(renewed)
    assert backend.release(renewed)
    assert not backend.release(renewed)


def test_release_does_not_reset_monotonic_epoch():
    backend = InMemoryLeaseBackend(clock=Clock())
    first = backend.acquire("resmgr/root", "owner-a", 5)
    assert backend.release(first)
    second = backend.acquire("resmgr/root", "owner-b", 5)
    assert second.fencing_epoch == first.fencing_epoch + 1


def test_ttl_and_identity_are_validated():
    backend = InMemoryLeaseBackend(clock=Clock())
    with pytest.raises(ValueError):
        backend.acquire("", "owner", 1)
    with pytest.raises(ValueError):
        backend.acquire("resource", "owner", 0)
    with pytest.raises(ValueError):
        backend.acquire("resource", "owner", float("inf"))
