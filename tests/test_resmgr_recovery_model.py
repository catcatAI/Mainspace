from dataclasses import replace

import pytest

from runtime.resmgr_lease import InMemoryLeaseBackend
from runtime.resmgr_transaction import InMemoryTransactionJournal
from runtime.resmgr_recovery import (
    CapacityProjection, InMemoryCheckpointStore, create_checkpoint, recover_capacity,
)


class Clock:
    now = 1.0
    def __call__(self): return self.now


def setup():
    leases = InMemoryLeaseBackend(clock=Clock())
    grant = leases.acquire("capacity/root", "owner", 100)
    journal = InMemoryTransactionJournal(lease_backend=leases)
    initial = CapacityProjection(100)
    return grant, journal, initial


def add_committed(journal, grant, tx, used=0, reserved=0):
    payload = {"used_delta": used, "reserved_delta": reserved}
    journal.prepare(grant, tx, payload)
    journal.commit(grant, tx)


def test_crash_before_prepare_has_no_effect():
    grant, journal, initial = setup()
    assert recover_capacity(journal, "capacity/root", initial) == initial


def test_crash_after_prepare_does_not_apply_uncommitted_delta():
    grant, journal, initial = setup()
    journal.prepare(grant, "tx", {"used_delta": 12, "reserved_delta": 0})
    assert recover_capacity(journal, "capacity/root", initial) == initial


def test_commit_before_projection_recovers_exactly_once_on_repeated_recovery():
    grant, journal, initial = setup()
    add_committed(journal, grant, "tx", used=12)
    expected = CapacityProjection(100, used_bytes=12)
    assert recover_capacity(journal, "capacity/root", initial) == expected
    assert recover_capacity(journal, "capacity/root", initial) == expected


def test_abort_is_ignored_after_recovery():
    grant, journal, initial = setup()
    journal.prepare(grant, "tx", {"used_delta": 12, "reserved_delta": 0})
    journal.abort(grant, "tx")
    assert recover_capacity(journal, "capacity/root", initial) == initial


def test_unpublished_checkpoint_candidate_is_ignored():
    grant, journal, initial = setup()
    add_committed(journal, grant, "one", used=10)
    store = InMemoryCheckpointStore()
    store.stage(create_checkpoint(journal, "capacity/root", initial))
    add_committed(journal, grant, "two", used=5)
    assert store.published() is None
    assert recover_capacity(journal, "capacity/root", initial, store) == CapacityProjection(100, 15)


def test_published_checkpoint_plus_uncleared_journal_recovers_suffix_once():
    grant, journal, initial = setup()
    add_committed(journal, grant, "one", used=10)
    store = InMemoryCheckpointStore()
    store.stage(create_checkpoint(journal, "capacity/root", initial))
    store.publish()
    add_committed(journal, grant, "two", used=5)
    expected = CapacityProjection(100, 15)
    assert recover_capacity(journal, "capacity/root", initial, store) == expected
    assert recover_capacity(journal, "capacity/root", initial, store) == expected


def test_checkpoint_rejects_corrupt_checksum_and_wrong_journal_prefix():
    grant, journal, initial = setup()
    add_committed(journal, grant, "one", used=10)
    store = InMemoryCheckpointStore()
    checkpoint = create_checkpoint(journal, "capacity/root", initial)
    store.stage(replace(checkpoint, used_bytes=11))
    store.publish()
    with pytest.raises(ValueError, match="checksum"):
        recover_capacity(journal, "capacity/root", initial, store)

    store = InMemoryCheckpointStore()
    store.stage(checkpoint)
    store.publish()
    add_committed(journal, grant, "two", used=2)
    # Mutate the covered prefix while preserving record sequence; digest must fail.
    journal._records[0] = replace(journal._records[0], payload_json='{"used_delta":9,"reserved_delta":0}')
    with pytest.raises(ValueError, match="checksum mismatch|prefix"):
        recover_capacity(journal, "capacity/root", initial, store)


def test_checkpoint_cannot_split_prepare_from_commit():
    grant, journal, initial = setup()
    journal.prepare(grant, "pending", {"used_delta": 1, "reserved_delta": 0})
    with pytest.raises(ValueError, match="terminal boundary"):
        create_checkpoint(journal, "capacity/root", initial)


def test_capacity_invariant_rejects_overcommit_and_underflow():
    with pytest.raises(ValueError, match="conservation"):
        CapacityProjection(10).apply({"used_delta": 11, "reserved_delta": 0})
    with pytest.raises(ValueError, match="conservation"):
        CapacityProjection(10).apply({"used_delta": -1, "reserved_delta": 0})


def test_recovery_fails_closed_on_sequence_corruption():
    grant, journal, initial = setup()
    add_committed(journal, grant, "one", used=3)
    journal._records[1] = replace(journal._records[1], sequence=7)
    with pytest.raises(ValueError, match="sequence gap"):
        recover_capacity(journal, "capacity/root", initial)


def test_committed_capacity_violation_fails_closed_instead_of_partial_apply():
    grant, journal, initial = setup()
    add_committed(journal, grant, "too-large", used=101)
    with pytest.raises(ValueError, match="conservation"):
        recover_capacity(journal, "capacity/root", initial)


def test_successor_owner_abort_closes_old_prepare_and_allows_checkpoint():
    clock = Clock()
    leases = InMemoryLeaseBackend(clock=clock)
    old_grant = leases.acquire("capacity/root", "owner-a", 5)
    journal = InMemoryTransactionJournal(lease_backend=leases)
    initial = CapacityProjection(100)
    journal.prepare(old_grant, "orphan", {"used_delta": 7, "reserved_delta": 0})

    clock.now += 5
    new_grant = leases.acquire("capacity/root", "owner-b", 5)
    assert new_grant.fencing_epoch > old_grant.fencing_epoch
    journal.abort(new_grant, "orphan")

    checkpoint = create_checkpoint(journal, "capacity/root", initial)
    store = InMemoryCheckpointStore()
    store.stage(checkpoint)
    store.publish()
    assert recover_capacity(journal, "capacity/root", initial, store) == initial


def test_capacity_coordinator_serializes_competing_commits_without_overcommit():
    from concurrent.futures import ThreadPoolExecutor
    from runtime.resmgr_recovery import CapacityTransactionCoordinator

    grant, journal, initial = setup()
    journal.prepare(grant, "left", {"used_delta": 60, "reserved_delta": 0})
    journal.prepare(grant, "right", {"used_delta": 60, "reserved_delta": 0})
    coordinator = CapacityTransactionCoordinator(journal, "capacity/root", initial)

    def attempt(tx):
        try:
            projection, record = coordinator.commit(grant, tx)
            return ("committed", tx, projection, record)
        except ValueError as exc:
            return ("rejected", tx, str(exc), None)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, ["left", "right"]))
    assert sum(result[0] == "committed" for result in results) == 1
    assert sum(result[0] == "rejected" for result in results) == 1
    assert coordinator.projection() == CapacityProjection(100, used_bytes=60)

    rejected = next(result[1] for result in results if result[0] == "rejected")
    coordinator.abort(grant, rejected)
    assert coordinator.projection() == CapacityProjection(100, used_bytes=60)
    assert recover_capacity(journal, "capacity/root", initial) == CapacityProjection(100, 60)


def test_capacity_coordinator_commit_is_idempotent_and_rejects_wrong_resource():
    from runtime.resmgr_recovery import CapacityTransactionCoordinator

    grant, journal, initial = setup()
    journal.prepare(grant, "tx", {"used_delta": 9, "reserved_delta": 0})
    coordinator = CapacityTransactionCoordinator(journal, "capacity/root", initial)
    first = coordinator.commit(grant, "tx")
    second = coordinator.commit(grant, "tx")
    assert first == second
    assert first[0] == CapacityProjection(100, 9)
    with pytest.raises(ValueError, match="resource"):
        CapacityTransactionCoordinator(journal, "another/root", initial).commit(grant, "tx")


def test_capacity_projection_reservation_commit_and_release_preserve_total():
    initial = CapacityProjection(100)
    reserved = initial.apply({"used_delta": 0, "reserved_delta": 80})
    committed = reserved.apply({"used_delta": 80, "reserved_delta": -80})
    released = committed.apply({"used_delta": 0, "reserved_delta": 0})
    assert reserved == CapacityProjection(100, 0, 80)
    assert committed == CapacityProjection(100, 80, 0)
    assert released == committed
    with pytest.raises(ValueError, match="conservation"):
        initial.apply({"used_delta": 0, "reserved_delta": -1})
