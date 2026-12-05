"""Reference transaction journal contract for ResMgr.

InMemoryTransactionJournal is a deterministic model only. It is not durable,
process-shared, or wired into ResMgr. A production implementation must make
record append atomic and enforce fencing at the storage authority.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from threading import RLock
from typing import Any, Mapping, Protocol

from runtime.resmgr_lease import LeaseGrant, LeaseBackend


@dataclass(frozen=True)
class TransactionRecord:
    sequence: int
    transaction_id: str
    resource_id: str
    fencing_epoch: int
    phase: str
    payload_json: str
    payload_sha256: str
    schema_version: int
    owner_id: str
    previous_record_digest: str
    record_digest: str


class TransactionJournal(Protocol):
    def prepare(self, grant: LeaseGrant, transaction_id: str,
                payload: Mapping[str, Any]) -> TransactionRecord: ...
    def commit(self, grant: LeaseGrant, transaction_id: str) -> TransactionRecord: ...
    def abort(self, grant: LeaseGrant, transaction_id: str) -> TransactionRecord: ...
    def replay(self, resource_id: str) -> dict[str, dict[str, Any]]: ...


class InMemoryTransactionJournal:
    """Atomic-append reference model; deliberately not a durable journal."""

    def __init__(self, *, lease_backend: LeaseBackend) -> None:
        self._leases = lease_backend
        self._lock = RLock()
        self._records: list[TransactionRecord] = []
        self._by_id: dict[tuple[str, str], list[TransactionRecord]] = {}
        self._sequence: dict[str, int] = {}
        self._last_record_digest: dict[str, str] = {}

    @staticmethod
    def _validate_transaction_id(transaction_id: str) -> None:
        if not isinstance(transaction_id, str) or not transaction_id.strip():
            raise ValueError("transaction_id must be a non-empty string")

    @staticmethod
    def _canonical_payload(payload: Mapping[str, Any]) -> tuple[str, str]:
        if not isinstance(payload, Mapping):
            raise TypeError("payload must be a mapping")
        try:
            encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                                 ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("payload must contain finite JSON-compatible values") from exc
        digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        return encoded, digest

    def _check_grant(self, grant: LeaseGrant) -> None:
        if not isinstance(grant, LeaseGrant) or not self._leases.validate(grant):
            raise PermissionError("lease grant is stale, expired, or not authoritative")

    @staticmethod
    def _digest_record_fields(*, sequence: int, transaction_id: str,
                              resource_id: str, fencing_epoch: int, phase: str,
                              payload_json: str, payload_sha256: str,
                              schema_version: int, owner_id: str,
                              previous_record_digest: str) -> str:
        fields = [schema_version, sequence, transaction_id, resource_id,
                  fencing_epoch, phase, owner_id, payload_json, payload_sha256,
                  previous_record_digest]
        encoded = json.dumps(fields, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest()

    def _append(self, grant: LeaseGrant, transaction_id: str, phase: str,
                payload_json: str, payload_sha256: str) -> TransactionRecord:
        with self._lock:
            self._check_grant(grant)
            key = (grant.resource_id, transaction_id)
            existing = self._by_id.get(key, [])
            if existing:
                first = existing[0]
                if first.payload_sha256 != payload_sha256:
                    raise ValueError("transaction_id already belongs to another epoch or payload")
                phases = [record.phase for record in existing]
                if phase in phases:
                    if phase == "prepare" and phases[-1] in {"commit", "abort"}:
                        raise ValueError("transaction is already terminal")
                    if (phase == "prepare"
                            and (first.fencing_epoch != grant.fencing_epoch
                                 or first.owner_id != grant.owner_id)):
                        raise ValueError("transaction_id already belongs to another epoch or owner")
                    return next(record for record in existing if record.phase == phase)
                if phases[-1] in {"commit", "abort"}:
                    raise ValueError("transaction is already terminal")
                if phases != ["prepare"] or phase not in {"commit", "abort"}:
                    raise ValueError("invalid transaction phase transition")
                if phase == "commit" and first.fencing_epoch != grant.fencing_epoch:
                    raise ValueError("prepared transaction belongs to another fencing epoch")
                if phase == "abort" and grant.fencing_epoch < first.fencing_epoch:
                    raise ValueError("abort resolver has a stale fencing epoch")
            elif phase != "prepare":
                raise ValueError("transaction must be prepared before terminal transition")

            sequence = self._sequence.get(grant.resource_id, 0) + 1
            previous_digest = self._last_record_digest.get(grant.resource_id, "0" * 64)
            schema_version = 1
            record_digest = self._digest_record_fields(
                sequence=sequence, transaction_id=transaction_id,
                resource_id=grant.resource_id, fencing_epoch=grant.fencing_epoch,
                phase=phase, payload_json=payload_json,
                payload_sha256=payload_sha256, schema_version=schema_version,
                owner_id=grant.owner_id, previous_record_digest=previous_digest)
            record = TransactionRecord(
                sequence, transaction_id, grant.resource_id, grant.fencing_epoch,
                phase, payload_json, payload_sha256, schema_version, grant.owner_id,
                previous_digest, record_digest)
            # One append is the atomic unit in this in-memory reference model.
            self._records.append(record)
            self._by_id.setdefault(key, []).append(record)
            self._sequence[grant.resource_id] = sequence
            self._last_record_digest[grant.resource_id] = record_digest
            return record

    def prepare(self, grant: LeaseGrant, transaction_id: str,
                payload: Mapping[str, Any]) -> TransactionRecord:
        self._validate_transaction_id(transaction_id)
        encoded, digest = self._canonical_payload(payload)
        return self._append(grant, transaction_id, "prepare", encoded, digest)

    def commit(self, grant: LeaseGrant, transaction_id: str) -> TransactionRecord:
        self._validate_transaction_id(transaction_id)
        with self._lock:
            key = (grant.resource_id, transaction_id)
            records = self._by_id.get(key, [])
            if not records:
                raise KeyError(transaction_id)
            first = records[0]
            return self._append(grant, transaction_id, "commit",
                                first.payload_json, first.payload_sha256)

    def abort(self, grant: LeaseGrant, transaction_id: str) -> TransactionRecord:
        self._validate_transaction_id(transaction_id)
        with self._lock:
            key = (grant.resource_id, transaction_id)
            records = self._by_id.get(key, [])
            if not records:
                raise KeyError(transaction_id)
            first = records[0]
            return self._append(grant, transaction_id, "abort",
                                first.payload_json, first.payload_sha256)

    def records(self, resource_id: str) -> tuple[TransactionRecord, ...]:
        with self._lock:
            return tuple(record for record in self._records if record.resource_id == resource_id)

    def replay(self, resource_id: str) -> dict[str, dict[str, Any]]:
        """Project committed transactions only; prepared/aborted work is ignored."""
        projection: dict[str, dict[str, Any]] = {}
        states: dict[str, str] = {}
        prepared: dict[str, TransactionRecord] = {}
        expected_sequence = 1
        last_epoch = 0
        last_record_digest = "0" * 64
        for record in self.records(resource_id):
            if record.sequence != expected_sequence:
                raise ValueError("journal sequence gap or duplicate")
            expected_sequence += 1
            if record.fencing_epoch < last_epoch:
                raise ValueError("fencing epoch regressed in journal history")
            last_epoch = record.fencing_epoch
            digest = hashlib.sha256(record.payload_json.encode("utf-8")).hexdigest()
            if digest != record.payload_sha256:
                raise ValueError("journal payload checksum mismatch")
            if record.schema_version != 1:
                raise ValueError("unsupported journal schema version")
            if not record.owner_id:
                raise ValueError("journal owner identity is missing")
            if record.previous_record_digest != last_record_digest:
                raise ValueError("journal hash-chain previous digest mismatch")
            expected_record_digest = self._digest_record_fields(
                sequence=record.sequence, transaction_id=record.transaction_id,
                resource_id=record.resource_id, fencing_epoch=record.fencing_epoch,
                phase=record.phase, payload_json=record.payload_json,
                payload_sha256=record.payload_sha256, schema_version=record.schema_version,
                owner_id=record.owner_id,
                previous_record_digest=record.previous_record_digest)
            if expected_record_digest != record.record_digest:
                raise ValueError("journal record digest mismatch")
            last_record_digest = record.record_digest
            try:
                payload = json.loads(record.payload_json)
            except json.JSONDecodeError as exc:
                raise ValueError("journal payload is malformed") from exc
            if not isinstance(payload, dict):
                raise ValueError("journal payload root must be an object")

            prior = states.get(record.transaction_id)
            if record.phase == "prepare":
                if prior is not None:
                    raise ValueError("duplicate prepare in journal history")
                states[record.transaction_id] = "prepare"
                prepared[record.transaction_id] = record
            elif record.phase in {"commit", "abort"}:
                original = prepared.get(record.transaction_id)
                if prior != "prepare" or original is None:
                    raise ValueError(f"{record.phase} without a unique prepare")
                epoch_invalid = (
                    record.fencing_epoch != original.fencing_epoch
                    if record.phase == "commit"
                    else record.fencing_epoch < original.fencing_epoch
                )
                if epoch_invalid or record.payload_sha256 != original.payload_sha256:
                    raise ValueError("terminal record does not match its prepare fencing/payload")
                if record.phase == "commit":
                    projection[record.transaction_id] = payload
                states[record.transaction_id] = record.phase
            else:
                raise ValueError("unknown journal phase")
        return projection
