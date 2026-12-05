import pytest

from runtime.resmgr_lease import InMemoryLeaseBackend
from runtime.resmgr_transaction import InMemoryTransactionJournal


class Clock:
    def __init__(self):
        self.now = 10.0

    def __call__(self):
        return self.now


def setup():
    clock = Clock()
    leases = InMemoryLeaseBackend(clock=clock)
    grant = leases.acquire("resmgr/root", "owner-a", 10)
    assert grant is not None
    return clock, leases, grant, InMemoryTransactionJournal(lease_backend=leases)


def test_prepare_is_not_replayed_until_commit():
    _, _, grant, journal = setup()
    journal.prepare(grant, "tx-1", {"delta": {"used": 4}})
    assert journal.replay("resmgr/root") == {}


def test_commit_is_idempotent_and_replayed_once():
    _, _, grant, journal = setup()
    journal.prepare(grant, "tx-1", {"delta": {"used": 4}})
    first = journal.commit(grant, "tx-1")
    second = journal.commit(grant, "tx-1")
    assert first == second
    assert journal.replay("resmgr/root") == {"tx-1": {"delta": {"used": 4}}}
    assert len(journal.records("resmgr/root")) == 2


def test_abort_is_not_replayed_and_is_terminal():
    _, _, grant, journal = setup()
    journal.prepare(grant, "tx-1", {"delta": {"used": 4}})
    journal.abort(grant, "tx-1")
    assert journal.replay("resmgr/root") == {}
    with pytest.raises(ValueError, match="terminal"):
        journal.commit(grant, "tx-1")
    with pytest.raises(ValueError, match="terminal"):
        journal.prepare(grant, "tx-1", {"delta": {"used": 4}})


def test_stale_epoch_cannot_commit_prepared_transaction():
    clock, leases, old_grant, journal = setup()
    journal.prepare(old_grant, "tx-1", {"delta": {"used": 4}})
    clock.now += 10
    new_grant = leases.acquire("resmgr/root", "owner-b", 10)
    assert new_grant is not None
    assert new_grant.fencing_epoch > old_grant.fencing_epoch
    with pytest.raises(PermissionError, match="stale"):
        journal.commit(old_grant, "tx-1")
    assert journal.replay("resmgr/root") == {}


def test_transaction_id_cannot_be_reused_for_different_payload():
    _, _, grant, journal = setup()
    journal.prepare(grant, "tx-1", {"delta": 1})
    with pytest.raises(ValueError, match="another epoch or payload"):
        journal.prepare(grant, "tx-1", {"delta": 2})


def test_invalid_payload_and_missing_prepare_are_rejected():
    _, _, grant, journal = setup()
    with pytest.raises(ValueError, match="JSON-compatible"):
        journal.prepare(grant, "tx-1", {"bad": float("nan")})
    with pytest.raises(KeyError):
        journal.commit(grant, "missing")


def test_replay_rejects_sequence_gap_and_checksum_corruption():
    from dataclasses import replace

    _, _, grant, journal = setup()
    journal.prepare(grant, "tx-1", {"delta": 1})
    journal.commit(grant, "tx-1")
    journal._records[1] = replace(journal._records[1], sequence=3)
    with pytest.raises(ValueError, match="sequence gap"):
        journal.replay("resmgr/root")

    _, _, grant, journal = setup()
    journal.prepare(grant, "tx-1", {"delta": 1})
    journal.commit(grant, "tx-1")
    journal._records[0] = replace(journal._records[0], payload_json='{"delta":2}')
    with pytest.raises(ValueError, match="checksum mismatch"):
        journal.replay("resmgr/root")


def test_successor_owner_can_abort_orphaned_prepare_but_cannot_commit_it():
    clock, leases, old_grant, journal = setup()
    journal.prepare(old_grant, "orphan", {"delta": {"used": 8}})
    clock.now += 10
    new_grant = leases.acquire("resmgr/root", "owner-b", 10)
    assert new_grant is not None
    assert new_grant.fencing_epoch > old_grant.fencing_epoch

    with pytest.raises(PermissionError, match="stale"):
        journal.commit(old_grant, "orphan")
    with pytest.raises(PermissionError, match="stale"):
        journal.abort(old_grant, "orphan")
    with pytest.raises(ValueError, match="another fencing epoch"):
        journal.commit(new_grant, "orphan")

    terminal = journal.abort(new_grant, "orphan")
    assert terminal.phase == "abort"
    assert terminal.fencing_epoch == new_grant.fencing_epoch
    assert journal.replay("resmgr/root") == {}
    assert journal.abort(new_grant, "orphan") == terminal
    with pytest.raises(ValueError, match="terminal"):
        journal.commit(new_grant, "orphan")


def test_replay_accepts_successor_fenced_abort_and_rejects_regressed_abort_epoch():
    from dataclasses import replace

    clock, leases, old_grant, journal = setup()
    journal.prepare(old_grant, "orphan", {"delta": 1})
    clock.now += 10
    new_grant = leases.acquire("resmgr/root", "owner-b", 10)
    journal.abort(new_grant, "orphan")
    assert journal.replay("resmgr/root") == {}

    journal._records[1] = replace(journal._records[1], fencing_epoch=old_grant.fencing_epoch - 1)
    with pytest.raises(ValueError, match="fencing epoch"):
        journal.replay("resmgr/root")


def test_concurrent_duplicate_prepare_and_commit_are_serialized_and_idempotent():
    from concurrent.futures import ThreadPoolExecutor

    _, _, grant, journal = setup()
    workers = 12
    with ThreadPoolExecutor(max_workers=workers) as pool:
        prepared = list(pool.map(
            lambda _: journal.prepare(grant, "shared", {"delta": 5}), range(workers)
        ))
    assert len(set(prepared)) == 1
    with ThreadPoolExecutor(max_workers=workers) as pool:
        committed = list(pool.map(lambda _: journal.commit(grant, "shared"), range(workers)))
    assert len(set(committed)) == 1
    assert [r.sequence for r in journal.records("resmgr/root")] == [1, 2]
    assert journal.replay("resmgr/root") == {"shared": {"delta": 5}}


def test_concurrent_independent_transactions_keep_contiguous_sequence():
    from concurrent.futures import ThreadPoolExecutor

    _, _, grant, journal = setup()
    count = 20

    def transact(index):
        tx = f"tx-{index}"
        journal.prepare(grant, tx, {"delta": index})
        journal.commit(grant, tx)

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(transact, range(count)))
    records = journal.records("resmgr/root")
    assert [r.sequence for r in records] == list(range(1, count * 2 + 1))
    assert len(journal.replay("resmgr/root")) == count


def test_record_hash_chain_binds_schema_owner_and_previous_digest():
    from dataclasses import replace

    _, _, grant, journal = setup()
    journal.prepare(grant, "tx-1", {"delta": 1})
    journal.commit(grant, "tx-1")
    records = journal.records("resmgr/root")
    assert records[0].schema_version == 1
    assert records[0].owner_id == grant.owner_id
    assert records[0].previous_record_digest == "0" * 64
    assert records[1].previous_record_digest == records[0].record_digest

    journal._records[0] = replace(records[0], owner_id="forged-owner")
    with pytest.raises(ValueError, match="record digest mismatch"):
        journal.replay("resmgr/root")

    _, _, grant, journal = setup()
    journal.prepare(grant, "tx-1", {"delta": 1})
    journal.commit(grant, "tx-1")
    journal._records[1] = replace(journal._records[1], previous_record_digest="f" * 64)
    with pytest.raises(ValueError, match="previous digest mismatch"):
        journal.replay("resmgr/root")

    _, _, grant, journal = setup()
    journal.prepare(grant, "tx-1", {"delta": 1})
    journal._records[0] = replace(journal._records[0], schema_version=2)
    with pytest.raises(ValueError, match="schema version"):
        journal.replay("resmgr/root")


def test_duplicate_prepare_cannot_be_reclaimed_by_a_new_fencing_owner():
    clock, leases, old_grant, journal = setup()
    journal.prepare(old_grant, "same-tx", {"delta": 1})
    clock.now += 10
    new_grant = leases.acquire("resmgr/root", "owner-b", 10)
    assert new_grant is not None
    with pytest.raises(ValueError, match="another epoch or owner"):
        journal.prepare(new_grant, "same-tx", {"delta": 1})


def test_prepare_response_loss_after_in_memory_append_retries_same_record():
    _, _, grant, journal = setup()
    append = journal._append
    lost = {"once": True}

    def append_then_lose_response(*args, **kwargs):
        record = append(*args, **kwargs)
        if args[2] == "prepare" and lost["once"]:
            lost["once"] = False
            raise RuntimeError("injected prepare response loss")
        return record

    journal._append = append_then_lose_response
    with pytest.raises(RuntimeError, match="response loss"):
        journal.prepare(grant, "tx-response", {"delta": 3})
    retried = journal.prepare(grant, "tx-response", {"delta": 3})
    assert retried.phase == "prepare"
    assert len(journal.records("resmgr/root")) == 1


def test_capacity_commit_response_loss_is_resolved_by_transaction_id_replay():
    from runtime.resmgr_recovery import CapacityProjection, CapacityTransactionCoordinator

    _, _, grant, journal = setup()
    initial = CapacityProjection(100)
    journal.prepare(grant, "tx-uncertain", {"used_delta": 14, "reserved_delta": 0})
    coordinator = CapacityTransactionCoordinator(journal, "resmgr/root", initial)
    append = journal._append
    lost = {"once": True}

    def append_then_lose_commit_response(*args, **kwargs):
        record = append(*args, **kwargs)
        if args[2] == "commit" and lost["once"]:
            lost["once"] = False
            raise RuntimeError("injected terminal response loss")
        return record

    journal._append = append_then_lose_commit_response
    with pytest.raises(RuntimeError, match="terminal response loss"):
        coordinator.commit(grant, "tx-uncertain")
    # The authoritative in-memory journal already contains COMMIT. The retry
    # resolves by transaction ID and does not apply the delta twice.
    projection, record = coordinator.commit(grant, "tx-uncertain")
    assert projection == CapacityProjection(100, used_bytes=14)
    assert record.phase == "commit"
    assert len(journal.records("resmgr/root")) == 2
    assert journal.replay("resmgr/root") == {
        "tx-uncertain": {"used_delta": 14, "reserved_delta": 0}
    }


def test_replay_rejects_a_torn_terminal_record_instead_of_skipping_it():
    from dataclasses import replace

    _, _, grant, journal = setup()
    prepare = journal.prepare(grant, "tx-torn", {"delta": 4})
    torn_terminal = replace(
        prepare, sequence=2, phase="commit",
        previous_record_digest=prepare.record_digest,
        record_digest="0" * 64,
    )
    # White-box fault injection models a partially/corruptly published tail;
    # no OS file or storage device is involved.
    journal._records.append(torn_terminal)
    with pytest.raises(ValueError, match="record digest mismatch"):
        journal.replay("resmgr/root")
