"""Pure-memory cross-subsystem operation reconciliation contract.

The model compares lifecycle authority, child-manager evidence, and optional
transaction-journal phase observations. It does not perform repair and does not
claim that the observations are durable or crash-consistent.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Mapping, Optional, Sequence

from runtime.operation_lifecycle import OperationRecord, OperationState


class ObservationState(str, Enum):
    APPLIED = "applied"
    COMPENSATED = "compensated"
    ABSENT = "absent"


class ReconciliationStatus(str, Enum):
    CONSISTENT = "consistent"
    UNRESOLVED_APPLY = "unresolved_apply"
    MISSING_CHILD_EVIDENCE = "missing_child_evidence"
    CHILD_PAYLOAD_MISMATCH = "child_payload_mismatch"
    CHILD_STATE_MISMATCH = "child_state_mismatch"
    MISSING_COMPENSATION = "missing_compensation"
    COMPENSATION_MISMATCH = "compensation_mismatch"
    TRANSACTION_PENDING = "transaction_pending"
    TRANSACTION_CONFLICT = "transaction_conflict"
    ORPHAN_CHILD_EVIDENCE = "orphan_child_evidence"


@dataclass(frozen=True)
class ChildOperationObservation:
    operation_id: str
    domain: str
    action: str
    amount: int
    state: ObservationState
    related_operation_id: Optional[str] = None


@dataclass(frozen=True)
class ReconciliationFinding:
    operation_id: str
    status: ReconciliationStatus
    detail: str


@dataclass(frozen=True)
class ReconciliationReport:
    findings: tuple[ReconciliationFinding, ...]

    @property
    def consistent(self) -> bool:
        return bool(self.findings) and all(
            finding.status == ReconciliationStatus.CONSISTENT
            for finding in self.findings
        )

    @property
    def safe_to_continue(self) -> bool:
        return self.consistent

    def by_status(self, status: ReconciliationStatus) -> tuple[ReconciliationFinding, ...]:
        return tuple(item for item in self.findings if item.status == status)


class OperationReconciliationCoordinator:
    """Deterministically reconcile immutable observations; never mutates owners."""

    _TERMINAL_TRANSACTION_PHASES = {"commit", "abort"}

    def reconcile(
        self,
        operations: Sequence[OperationRecord],
        child_observations: Sequence[ChildOperationObservation],
        transaction_phases: Optional[Mapping[str, str]] = None,
    ) -> ReconciliationReport:
        phase_map = dict(transaction_phases or {})
        operation_map = {record.operation_id: record for record in operations}
        if len(operation_map) != len(operations):
            raise ValueError("duplicate operation IDs in lifecycle authority")
        child_map: dict[str, ChildOperationObservation] = {}
        for observation in child_observations:
            if observation.operation_id in child_map:
                raise ValueError("duplicate child operation observation")
            self._validate_observation(observation)
            child_map[observation.operation_id] = observation

        findings: list[ReconciliationFinding] = []
        for record in operations:
            child = child_map.pop(record.operation_id, None)
            phase = phase_map.get(record.operation_id)
            status, detail = self._reconcile_one(record, child, phase,
                                                 operation_map, child_map)
            findings.append(ReconciliationFinding(record.operation_id, status, detail))

        for operation_id in sorted(child_map):
            findings.append(ReconciliationFinding(
                operation_id, ReconciliationStatus.ORPHAN_CHILD_EVIDENCE,
                "child evidence has no matching lifecycle authority record"))
        for operation_id, phase in sorted(phase_map.items()):
            if operation_id not in operation_map:
                findings.append(ReconciliationFinding(
                    operation_id, ReconciliationStatus.TRANSACTION_CONFLICT,
                    f"transaction phase {phase!r} has no lifecycle authority record"))
        return ReconciliationReport(tuple(findings))

    def _reconcile_one(self, record: OperationRecord,
                       child: Optional[ChildOperationObservation],
                       phase: Optional[str],
                       operations: Mapping[str, OperationRecord],
                       remaining_children: Mapping[str, ChildOperationObservation]
                       ) -> tuple[ReconciliationStatus, str]:
        if phase is not None and phase not in {"prepare", "commit", "abort"}:
            return ReconciliationStatus.TRANSACTION_CONFLICT, "unknown transaction phase"
        if phase == "prepare":
            return ReconciliationStatus.TRANSACTION_PENDING, "transaction has PREPARE without terminal record"
        if phase == "abort" and record.state in (OperationState.APPLIED, OperationState.COMPENSATED):
            return ReconciliationStatus.TRANSACTION_CONFLICT, "journal ABORT conflicts with applied lifecycle effect"
        if phase == "commit" and record.state in (OperationState.COMPENSATION_REQUIRED,
                                                    OperationState.COMPENSATING):
            return ReconciliationStatus.TRANSACTION_CONFLICT, "journal COMMIT conflicts with compensation in progress"

        if record.state == OperationState.APPLYING:
            return ReconciliationStatus.UNRESOLVED_APPLY, "effect outcome is ambiguous; fail closed"
        if record.state == OperationState.FAILED:
            return ReconciliationStatus.TRANSACTION_CONFLICT, "operation is terminally failed"
        if record.state in (OperationState.APPLIED, OperationState.COMPENSATION_REQUIRED,
                            OperationState.COMPENSATING):
            if child is None:
                return ReconciliationStatus.MISSING_CHILD_EVIDENCE, "no child-manager evidence for lifecycle operation"
            if (child.domain, child.action, child.amount) != (record.domain, record.action, record.amount):
                return ReconciliationStatus.CHILD_PAYLOAD_MISMATCH, "child evidence payload differs from lifecycle authority"
            if child.state != ObservationState.APPLIED:
                return ReconciliationStatus.CHILD_STATE_MISMATCH, "child evidence does not show the original effect applied"
            if record.state in (OperationState.COMPENSATION_REQUIRED, OperationState.COMPENSATING):
                compensation_id = record.compensation_operation_id
                compensation = operations.get(compensation_id or "")
                compensation_child = remaining_children.get(compensation_id or "")
                if compensation is None or compensation_child is None:
                    return ReconciliationStatus.MISSING_COMPENSATION, "compensation authority or child evidence is missing"
                if (compensation.state != OperationState.APPLIED
                        or compensation_child.state != ObservationState.APPLIED
                        or compensation_child.related_operation_id != record.operation_id):
                    return ReconciliationStatus.COMPENSATION_MISMATCH, "compensation is not consistently applied or linked"
                if record.state in (OperationState.COMPENSATION_REQUIRED, OperationState.COMPENSATING):
                    return ReconciliationStatus.COMPENSATION_MISMATCH, "compensation effect exists but original lifecycle is not terminally compensated"
            return ReconciliationStatus.CONSISTENT, "lifecycle and child evidence agree"
        if record.state == OperationState.COMPENSATED:
            if child is None:
                return ReconciliationStatus.MISSING_CHILD_EVIDENCE, "original child effect evidence is missing despite compensation"
            if (child.domain, child.action, child.amount) != (record.domain, record.action, record.amount):
                return ReconciliationStatus.CHILD_PAYLOAD_MISMATCH, "original child evidence payload differs from lifecycle authority"
            if child.state != ObservationState.APPLIED:
                return ReconciliationStatus.CHILD_STATE_MISMATCH, "original child effect is not evidenced as applied"
            compensation_id = record.compensation_operation_id
            compensation = operations.get(compensation_id or "")
            compensation_child = remaining_children.get(compensation_id or "")
            if compensation is None or compensation_child is None:
                return ReconciliationStatus.MISSING_COMPENSATION, "completed compensation evidence is missing"
            if (compensation.state != OperationState.APPLIED
                    or compensation_child.state != ObservationState.APPLIED
                    or compensation_child.related_operation_id != record.operation_id):
                return ReconciliationStatus.COMPENSATION_MISMATCH, "completed compensation does not match linked child evidence"
            return ReconciliationStatus.CONSISTENT, "original operation and compensation agree"
        return ReconciliationStatus.TRANSACTION_CONFLICT, "unsupported lifecycle state"

    @staticmethod
    def _validate_observation(observation: ChildOperationObservation) -> None:
        if not observation.operation_id or not observation.domain or not observation.action:
            raise ValueError("child observation identity fields must be non-empty")
        if isinstance(observation.amount, bool) or not isinstance(observation.amount, int):
            raise TypeError("child observation amount must be an integer")
