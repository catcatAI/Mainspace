"""Pure-memory checkpoint and recovery reference model for ResMgr.

This module deliberately performs no filesystem I/O. It models validation and
replay ordering; it is not a durable checkpoint store or crash-safe WAL.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from threading import RLock
from typing import Iterable

from runtime.resmgr_transaction import InMemoryTransactionJournal, TransactionRecord


@dataclass(frozen=True)
class CapacityProjection:
    capacity_bytes: int
    used_bytes: int = 0
    reserved_bytes: int = 0

    def __post_init__(self) -> None:
        capacity = _integer(self.capacity_bytes, "capacity_bytes")
        used = _integer(self.used_bytes, "used_bytes")
        reserved = _integer(self.reserved_bytes, "reserved_bytes")
        if capacity < 0 or used < 0 or reserved < 0 or used + reserved > capacity:
            raise ValueError("capacity conservation invariant violated")

    def apply(self, payload: dict) -> "CapacityProjection":
        if set(payload) != {"used_delta", "reserved_delta"}:
            raise ValueError("capacity transaction payload has an invalid schema")
        used = self.used_bytes + _integer(payload["used_delta"], "used_delta")
        reserved = self.reserved_bytes + _integer(payload["reserved_delta"], "reserved_delta")
        if used < 0 or reserved < 0 or used + reserved > self.capacity_bytes:
            raise ValueError("capacity conservation invariant violated")
        return CapacityProjection(self.capacity_bytes, used, reserved)


def _integer(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field} must be an integer")
    return value


def _record_digest(records: Iterable[TransactionRecord]) -> str:
    data = [
        [r.schema_version, r.sequence, r.transaction_id, r.resource_id,
         r.fencing_epoch, r.phase, r.owner_id, r.payload_json, r.payload_sha256,
         r.previous_record_digest, r.record_digest]
        for r in records
    ]
    encoded = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _apply_commits(base: CapacityProjection, records: tuple[TransactionRecord, ...]) -> CapacityProjection:
    result = base
    for record in records:
        if record.phase == "commit":
            result = result.apply(json.loads(record.payload_json))
    return result


def _is_terminal_boundary(records: tuple[TransactionRecord, ...]) -> bool:
    states: dict[str, str] = {}
    for record in records:
        if record.phase == "prepare":
            if record.transaction_id in states:
                raise ValueError("duplicate prepare before checkpoint")
            states[record.transaction_id] = "prepare"
        elif record.phase in {"commit", "abort"}:
            if states.get(record.transaction_id) != "prepare":
                raise ValueError("invalid transaction history before checkpoint")
            states[record.transaction_id] = record.phase
        else:
            raise ValueError("unknown journal phase")
    return all(state in {"commit", "abort"} for state in states.values())


@dataclass(frozen=True)
class Checkpoint:
    resource_id: str
    schema_version: int
    last_sequence: int
    last_committed_sequence: int
    journal_digest: str
    capacity_bytes: int
    used_bytes: int
    reserved_bytes: int
    checksum: str

    @classmethod
    def build(cls, resource_id: str, records: tuple[TransactionRecord, ...],
              projection: CapacityProjection) -> "Checkpoint":
        last_sequence = records[-1].sequence if records else 0
        last_commit = max((r.sequence for r in records if r.phase == "commit"), default=0)
        digest = _record_digest(records)
        fields = [resource_id, 1, last_sequence, last_commit, digest,
                  projection.capacity_bytes, projection.used_bytes, projection.reserved_bytes]
        checksum = hashlib.sha256(json.dumps(fields, separators=(",", ":")).encode()).hexdigest()
        return cls(*fields, checksum)

    def valid_checksum(self) -> bool:
        fields = [self.resource_id, self.schema_version, self.last_sequence,
                  self.last_committed_sequence, self.journal_digest,
                  self.capacity_bytes, self.used_bytes, self.reserved_bytes]
        expected = hashlib.sha256(json.dumps(fields, separators=(",", ":")).encode()).hexdigest()
        return self.checksum == expected


class InMemoryCheckpointStore:
    """Candidate visibility is separate from publication; memory only."""
    def __init__(self) -> None:
        self._candidate: Checkpoint | None = None
        self._published: Checkpoint | None = None

    def stage(self, checkpoint: Checkpoint) -> None:
        self._candidate = checkpoint

    def publish(self) -> None:
        if self._candidate is None:
            raise ValueError("no checkpoint candidate staged")
        self._published = self._candidate
        self._candidate = None

    def published(self) -> Checkpoint | None:
        return self._published


def create_checkpoint(journal: InMemoryTransactionJournal, resource_id: str,
                      initial: CapacityProjection) -> Checkpoint:
    records = journal.records(resource_id)
    # Validate the complete journal before taking a snapshot.
    journal.replay(resource_id)
    if not _is_terminal_boundary(records):
        raise ValueError("checkpoint requires a transaction-terminal boundary")
    projection = _apply_commits(initial, records)
    return Checkpoint.build(resource_id, records, projection)


def recover_capacity(journal: InMemoryTransactionJournal, resource_id: str,
                     initial: CapacityProjection,
                     store: InMemoryCheckpointStore | None = None) -> CapacityProjection:
    records = journal.records(resource_id)
    # Full validation is fail-closed, including records covered by checkpoint.
    journal.replay(resource_id)
    checkpoint = store.published() if store is not None else None
    if checkpoint is None:
        return _apply_commits(initial, records)
    if not checkpoint.valid_checksum() or checkpoint.schema_version != 1:
        raise ValueError("checkpoint checksum or schema validation failed")
    if checkpoint.resource_id != resource_id:
        raise ValueError("checkpoint resource mismatch")
    if checkpoint.last_sequence < 0 or checkpoint.last_sequence > len(records):
        raise ValueError("checkpoint sequence is outside journal history")
    prefix = records[:checkpoint.last_sequence]
    if any(r.sequence != i + 1 for i, r in enumerate(prefix)):
        raise ValueError("checkpoint prefix sequence mismatch")
    if _record_digest(prefix) != checkpoint.journal_digest:
        raise ValueError("checkpoint does not match journal prefix")
    if not _is_terminal_boundary(prefix):
        raise ValueError("checkpoint splits an in-flight transaction")
    expected_last_commit = max((r.sequence for r in prefix if r.phase == "commit"), default=0)
    if expected_last_commit != checkpoint.last_committed_sequence:
        raise ValueError("checkpoint committed sequence mismatch")
    expected_prefix = _apply_commits(initial, prefix)
    saved = CapacityProjection(checkpoint.capacity_bytes, checkpoint.used_bytes,
                               checkpoint.reserved_bytes)
    if saved != expected_prefix:
        raise ValueError("checkpoint projection does not match journal prefix")
    if saved.capacity_bytes != initial.capacity_bytes:
        raise ValueError("checkpoint capacity mismatch")
    return _apply_commits(saved, records[checkpoint.last_sequence:])


class CapacityTransactionCoordinator:
    """Serializes typed capacity validation and journal commit in one process.

    All capacity commits for a resource must pass through the same coordinator
    instance. Direct journal commits bypass this domain invariant. This model is
    neither process-shared nor durable.
    """

    def __init__(self, journal: InMemoryTransactionJournal, resource_id: str,
                 initial: CapacityProjection) -> None:
        if not isinstance(resource_id, str) or not resource_id.strip():
            raise ValueError("resource_id must be a non-empty string")
        self._journal = journal
        self._resource_id = resource_id
        self._initial = initial
        self._lock = RLock()

    def projection(self) -> CapacityProjection:
        with self._lock:
            return _apply_commits(self._initial, self._journal.records(self._resource_id))

    def commit(self, grant, transaction_id: str) -> tuple[CapacityProjection, TransactionRecord]:
        with self._lock:
            if grant.resource_id != self._resource_id:
                raise ValueError("lease resource does not match capacity coordinator")
            records = self._journal.records(self._resource_id)
            tx_records = [r for r in records if r.transaction_id == transaction_id]
            if not tx_records:
                raise KeyError(transaction_id)
            phases = [r.phase for r in tx_records]
            current = _apply_commits(self._initial, records)
            if "commit" in phases:
                return current, next(r for r in tx_records if r.phase == "commit")
            if "abort" in phases:
                raise ValueError("transaction is already aborted")
            if phases != ["prepare"]:
                raise ValueError("transaction is not in a committable prepared state")
            prepared = tx_records[0]
            candidate = current.apply(json.loads(prepared.payload_json))
            committed = self._journal.commit(grant, transaction_id)
            return candidate, committed

    def abort(self, grant, transaction_id: str) -> TransactionRecord:
        with self._lock:
            if grant.resource_id != self._resource_id:
                raise ValueError("lease resource does not match capacity coordinator")
            return self._journal.abort(grant, transaction_id)
