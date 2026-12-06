"""In-process operation lifecycle authority reference model.

This module formalizes idempotent operation identity and compensation state.
It is deliberately memory-only: it is not a WAL, durable transaction manager,
or cross-process coordinator.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Optional


class OperationState(str, Enum):
    APPLYING = "applying"
    APPLIED = "applied"
    COMPENSATION_REQUIRED = "compensation_required"
    COMPENSATING = "compensating"
    COMPENSATED = "compensated"
    FAILED = "failed"


@dataclass(frozen=True)
class OperationRecord:
    operation_id: str
    domain: str
    action: str
    amount: int
    state: OperationState
    compensation_operation_id: Optional[str] = None
    error: Optional[str] = None
    payload_identity: Optional[tuple[Any, ...]] = None


class OperationLifecycleLedger:
    """Single-process idempotency/lifecycle authority; caller supplies locking."""

    def __init__(self) -> None:
        self._records: dict[str, OperationRecord] = {}

    def get(self, operation_id: str) -> Optional[OperationRecord]:
        return self._records.get(operation_id)

    def records(self) -> tuple[OperationRecord, ...]:
        return tuple(self._records.values())

    def apply_once(self, operation_id: str, domain: str, action: str,
                   amount: int, effect: Callable[[], None], *,
                   payload_identity: tuple[Any, ...] | None = None) -> bool:
        self._validate(operation_id, domain, action, amount)
        prior = self._records.get(operation_id)
        identity = payload_identity if payload_identity is not None else (domain, action, amount)
        if prior is not None:
            prior_identity = (prior.payload_identity if prior.payload_identity is not None
                              else (prior.domain, prior.action, prior.amount))
            if prior_identity != identity:
                raise ValueError("operation_id reused with different payload")
            if prior.state == OperationState.APPLIED:
                return False
            raise RuntimeError(f"operation is not safely replayable in state {prior.state.value}")
        # Publish APPLYING before invoking the effect. If the effect raises,
        # its outcome may be ambiguous; retain the operation and fail closed
        # rather than blindly executing a potentially duplicated side effect.
        self._records[operation_id] = OperationRecord(
            operation_id, domain, action, amount, OperationState.APPLYING,
            payload_identity=payload_identity)
        try:
            effect()
        except Exception as exc:
            self._records[operation_id] = OperationRecord(
                operation_id, domain, action, amount, OperationState.APPLYING,
                error=str(exc), payload_identity=payload_identity)
            raise
        self._records[operation_id] = OperationRecord(
            operation_id, domain, action, amount, OperationState.APPLIED,
            payload_identity=payload_identity)
        return True

    def require_compensation(self, operation_id: str, compensation_operation_id: str, *,
                             allow_applying: bool = True) -> OperationRecord:
        prior = self._require(operation_id)
        if not compensation_operation_id:
            raise ValueError("compensation operation_id must be non-empty")
        if prior.compensation_operation_id is not None and prior.compensation_operation_id != compensation_operation_id:
            raise ValueError("compensation operation_id mismatch")
        if prior.state == OperationState.COMPENSATED:
            return prior
        allowed_states = [OperationState.APPLIED,
                          OperationState.COMPENSATION_REQUIRED,
                          OperationState.COMPENSATING]
        if allow_applying:
            allowed_states.append(OperationState.APPLYING)
        if prior.state not in tuple(allowed_states):
            raise RuntimeError(f"cannot compensate operation in state {prior.state.value}")
        record = OperationRecord(prior.operation_id, prior.domain, prior.action,
                                 prior.amount, OperationState.COMPENSATION_REQUIRED,
                                 compensation_operation_id,
                                 payload_identity=prior.payload_identity)
        self._records[operation_id] = record
        return record

    def begin_compensation(self, operation_id: str) -> OperationRecord:
        prior = self._require(operation_id)
        if prior.state == OperationState.COMPENSATING:
            return prior
        if prior.state != OperationState.COMPENSATION_REQUIRED:
            raise RuntimeError(f"cannot begin compensation in state {prior.state.value}")
        record = OperationRecord(prior.operation_id, prior.domain, prior.action,
                                 prior.amount, OperationState.COMPENSATING,
                                 prior.compensation_operation_id,
                                 payload_identity=prior.payload_identity)
        self._records[operation_id] = record
        return record

    def finish_compensation(self, operation_id: str) -> OperationRecord:
        prior = self._require(operation_id)
        if prior.state == OperationState.COMPENSATED:
            return prior
        if prior.state != OperationState.COMPENSATING:
            raise RuntimeError(f"cannot finish compensation in state {prior.state.value}")
        record = OperationRecord(prior.operation_id, prior.domain, prior.action,
                                 prior.amount, OperationState.COMPENSATED,
                                 prior.compensation_operation_id,
                                 payload_identity=prior.payload_identity)
        self._records[operation_id] = record
        return record

    def compensation_failed(self, operation_id: str, error: str) -> OperationRecord:
        prior = self._require(operation_id)
        if prior.state not in (OperationState.COMPENSATING, OperationState.COMPENSATION_REQUIRED):
            raise RuntimeError(f"cannot fail compensation in state {prior.state.value}")
        record = OperationRecord(prior.operation_id, prior.domain, prior.action,
                                 prior.amount, OperationState.COMPENSATION_REQUIRED,
                                 prior.compensation_operation_id, str(error),
                                 payload_identity=prior.payload_identity)
        self._records[operation_id] = record
        return record

    def _require(self, operation_id: str) -> OperationRecord:
        if not operation_id or operation_id not in self._records:
            raise KeyError(operation_id)
        return self._records[operation_id]

    @staticmethod
    def _validate(operation_id: str, domain: str, action: str, amount: int) -> None:
        if not all(isinstance(value, str) and value for value in (operation_id, domain, action)):
            raise ValueError("operation identity fields must be non-empty strings")
        if isinstance(amount, bool) or not isinstance(amount, int):
            raise TypeError("operation amount must be an integer")
