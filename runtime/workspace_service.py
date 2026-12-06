"""Bounded in-memory canonical Workspace service owner (W4.11-D3B1).

Owns WorkspaceRef catalog, display labels, ordering and active selection only.
It does not own WindowRecord membership, files, processes or display hardware.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from threading import RLock

from runtime.spatial_contracts import SpatialContractError, WorkspaceRef


class WorkspaceError(SpatialContractError):
    """Invalid Workspace service state, request or owner acknowledgement."""


class WorkspaceCapabilityId(str, Enum):
    CREATE = "PO_WORKSPACE_CREATE"
    SELECT = "PO_WORKSPACE_SELECT"
    REORDER = "PO_WORKSPACE_REORDER"


class WorkspaceDecisionKind(str, Enum):
    ALLOW = "allow"
    DENY = "deny"
    DEFER = "defer"


class WorkspaceMutationStatus(str, Enum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    DUPLICATE = "duplicate"


class WorkspaceSelectionAckOutcome(str, Enum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    STALE = "stale"


def _required(value: object, name: str, *, max_bytes: int = 256) -> None:
    if not isinstance(value, str) or not value.strip():
        raise WorkspaceError(f"{name} must be a non-empty string")
    if len(value.encode("utf-8")) > max_bytes:
        raise WorkspaceError(f"{name} exceeds the {max_bytes}-byte limit")


def _positive(value: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise WorkspaceError(f"{name} must be a positive integer")


@dataclass(frozen=True, slots=True)
class WorkspaceServiceLimits:
    max_workspaces: int = 32
    max_receipts: int = 256
    max_requesters: int = 64
    max_label_bytes: int = 128

    def __post_init__(self) -> None:
        for name, value in (("max_workspaces", self.max_workspaces),
                            ("max_receipts", self.max_receipts),
                            ("max_requesters", self.max_requesters),
                            ("max_label_bytes", self.max_label_bytes)):
            _positive(value, name)
        if self.max_label_bytes > 128:
            raise WorkspaceError("max_label_bytes cannot exceed the frozen 128-byte label contract")


@dataclass(frozen=True, slots=True)
class WorkspaceRecord:
    ref: WorkspaceRef
    display_name: str

    def __post_init__(self) -> None:
        if not isinstance(self.ref, WorkspaceRef):
            raise WorkspaceError("WorkspaceRecord.ref must be a WorkspaceRef")
        _required(self.display_name, "Workspace display name", max_bytes=128)


@dataclass(frozen=True, slots=True)
class WorkspaceRequestRef:
    request_id: str
    source_owner: str
    target_owner: str
    idempotency_key: str
    fingerprint: str
    target_generation: int = 1
    contract_version: str = "workspace-model/1"
    source_generation: int = 1
    request_sequence: int = 1

    def __post_init__(self) -> None:
        for name, value in (("request id", self.request_id), ("request source owner", self.source_owner),
                            ("request target owner", self.target_owner), ("idempotency key", self.idempotency_key),
                            ("request fingerprint", self.fingerprint), ("contract version", self.contract_version)):
            _required(value, name)
        _positive(self.target_generation, "request target generation")
        _positive(self.source_generation, "request source generation")
        _positive(self.request_sequence, "request sequence")


@dataclass(frozen=True, slots=True)
class WorkspaceDecision:
    issuer_owner: str
    issuer_generation: int
    decision_id: str
    request_id: str
    request_fingerprint: str
    requester_owner: str
    requester_generation: int
    capability_id: WorkspaceCapabilityId
    subject_owner: str
    subject_id: str
    subject_generation: int
    outcome: WorkspaceDecisionKind
    reason_code: str

    def __post_init__(self) -> None:
        for name, value in (("issuer owner", self.issuer_owner), ("decision id", self.decision_id),
                            ("request id", self.request_id), ("request fingerprint", self.request_fingerprint),
                            ("requester owner", self.requester_owner), ("subject owner", self.subject_owner),
                            ("subject id", self.subject_id), ("reason code", self.reason_code)):
            _required(value, name)
        _positive(self.issuer_generation, "issuer generation")
        _positive(self.requester_generation, "requester generation")
        _positive(self.subject_generation, "subject generation")
        if not isinstance(self.capability_id, WorkspaceCapabilityId):
            raise WorkspaceError("capability_id must be a stable WorkspaceCapabilityId")
        if not isinstance(self.outcome, WorkspaceDecisionKind):
            raise WorkspaceError("workspace decision must be ALLOW, DENY or DEFER")


@dataclass(frozen=True, slots=True)
class WorkspaceRequestCursor:
    source_owner: str
    source_generation: int
    highest_sequence: int

    def __post_init__(self) -> None:
        _required(self.source_owner, "request cursor owner")
        _positive(self.source_generation, "request cursor generation")
        _positive(self.highest_sequence, "request cursor sequence")


@dataclass(frozen=True, slots=True)
class WorkspaceRequestReceipt:
    idempotency_key: str
    request_id: str
    source_owner: str
    source_generation: int
    request_sequence: int
    fingerprint: str
    status: WorkspaceMutationStatus
    reason: str
    workspace_ref: WorkspaceRef | None
    selection_ack: "WorkspaceSelectionAck | None" = None


@dataclass(frozen=True, slots=True)
class WorkspaceSelectionAck:
    owner_id: str
    owner_generation: int
    target: WorkspaceRef
    source_revision: int
    outcome: WorkspaceSelectionAckOutcome
    reason: str

    def __post_init__(self) -> None:
        _required(self.owner_id, "Workspace selection acknowledgement owner")
        _positive(self.owner_generation, "Workspace selection acknowledgement owner generation")
        if not isinstance(self.target, WorkspaceRef):
            raise WorkspaceError("Workspace selection acknowledgement target must be a WorkspaceRef")
        if self.target.owner_id != self.owner_id:
            raise WorkspaceError("Workspace selection acknowledgement target has a foreign owner")
        _positive(self.source_revision, "Workspace selection acknowledgement revision")
        if not isinstance(self.outcome, WorkspaceSelectionAckOutcome):
            raise WorkspaceError("Workspace selection acknowledgement outcome must be typed")
        _required(self.reason, "Workspace selection acknowledgement reason")


@dataclass(frozen=True, slots=True)
class WorkspaceSnapshot:
    owner_id: str
    owner_generation: int
    revision: int
    records: tuple[WorkspaceRecord, ...]
    active_workspace: WorkspaceRef

    def __post_init__(self) -> None:
        _required(self.owner_id, "Workspace snapshot owner")
        _positive(self.owner_generation, "Workspace snapshot owner generation")
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 0:
            raise WorkspaceError("Workspace snapshot revision must be a non-negative integer")
        if not isinstance(self.records, tuple) or any(
            not isinstance(record, WorkspaceRecord) for record in self.records
        ):
            raise WorkspaceError("Workspace snapshot records must be an immutable tuple of WorkspaceRecord")
        if not isinstance(self.active_workspace, WorkspaceRef):
            raise WorkspaceError("active_workspace must be a WorkspaceRef")
        refs = tuple(record.ref for record in self.records)
        if any(ref.owner_id != self.owner_id for ref in refs):
            raise WorkspaceError("Workspace snapshot contains a foreign owner")
        workspace_ids = tuple(ref.workspace_id for ref in refs)
        if len(workspace_ids) != len(set(workspace_ids)):
            raise WorkspaceError("Workspace snapshot contains duplicate Workspace IDs")
        if self.active_workspace not in refs:
            raise WorkspaceError("active WorkspaceRef must exist in the snapshot")

    @property
    def workspaces(self) -> tuple[WorkspaceRef, ...]:
        return tuple(record.ref for record in self.records)


@dataclass(frozen=True, slots=True)
class WorkspaceServiceState:
    owner_id: str
    owner_generation: int
    policy_owner: str
    policy_generation: int
    records: tuple[WorkspaceRecord, ...]
    active_workspace: WorkspaceRef
    revision: int
    receipts: tuple[WorkspaceRequestReceipt, ...]
    request_cursors: tuple[WorkspaceRequestCursor, ...]
    limits: WorkspaceServiceLimits

    def snapshot(self) -> WorkspaceSnapshot:
        return WorkspaceSnapshot(self.owner_id, self.owner_generation, self.revision,
                                 self.records, self.active_workspace)


@dataclass(frozen=True, slots=True)
class WorkspaceMutationResult:
    status: WorkspaceMutationStatus
    reason: str
    workspace_ref: WorkspaceRef | None
    snapshot: WorkspaceSnapshot
    selection_ack: WorkspaceSelectionAck | None = None


class WorkspaceService:
    """Synchronous, bounded, in-memory canonical Workspace owner."""

    def __init__(self, *, owner_id: str, policy_owner: str,
                 initial_workspace_id: str = "workspace-1",
                 initial_display_name: str = "Workspace 1",
                 owner_generation: int = 1, policy_generation: int = 1,
                 limits: WorkspaceServiceLimits = WorkspaceServiceLimits()):
        _required(owner_id, "Workspace service owner")
        _required(policy_owner, "Workspace capability policy owner")
        _positive(owner_generation, "Workspace owner generation")
        _positive(policy_generation, "Workspace policy generation")
        if not isinstance(limits, WorkspaceServiceLimits):
            raise WorkspaceError("limits must be WorkspaceServiceLimits")
        _required(initial_workspace_id, "initial Workspace id")
        _required(initial_display_name, "initial Workspace display name", max_bytes=limits.max_label_bytes)
        initial_ref = WorkspaceRef(owner_id, initial_workspace_id, 1)
        initial_record = WorkspaceRecord(initial_ref, initial_display_name)
        if limits.max_workspaces < 1:
            raise WorkspaceError("Workspace service requires room for its initial workspace")
        self._state = WorkspaceServiceState(
            owner_id, owner_generation, policy_owner, policy_generation,
            (initial_record,), initial_ref, 0, (), (), limits,
        )
        self._lock = RLock()

    def snapshot(self) -> WorkspaceSnapshot:
        with self._lock:
            return self._state.snapshot()

    def create_workspace(self, request: WorkspaceRequestRef, decision: WorkspaceDecision,
                         workspace_id: str, display_name: str) -> WorkspaceMutationResult:
        with self._lock:
            _required(workspace_id, "Workspace id")
            _required(display_name, "Workspace display name", max_bytes=self._state.limits.max_label_bytes)
            workspace_ref = WorkspaceRef(self._state.owner_id, workspace_id, 1)
            guard = self._guard(request, decision, WorkspaceCapabilityId.CREATE,
                                workspace_ref.workspace_id, workspace_ref.generation)
            if guard is not None:
                return guard
            if any(record.ref.workspace_id == workspace_id for record in self._state.records):
                return self._reject("Workspace id cannot be reused")
            if len(self._state.records) >= self._state.limits.max_workspaces:
                return self._reject("Workspace catalog capacity backpressure")
            record = WorkspaceRecord(workspace_ref, display_name)
            next_state = replace(self._state, records=self._state.records + (record,),
                                 revision=self._state.revision + 1)
            return self._commit(next_state, request, "Workspace created", workspace_ref)

    def select_workspace(self, request: WorkspaceRequestRef, decision: WorkspaceDecision,
                         workspace_ref: WorkspaceRef) -> WorkspaceMutationResult:
        with self._lock:
            if not isinstance(workspace_ref, WorkspaceRef):
                return self._reject("workspace_ref must be a WorkspaceRef")
            guard = self._guard(request, decision, WorkspaceCapabilityId.SELECT,
                                workspace_ref.workspace_id, workspace_ref.generation)
            if guard is not None:
                return guard
            if not self._contains(workspace_ref):
                return self._reject("WorkspaceRef is stale or foreign")
            next_state = replace(self._state, active_workspace=workspace_ref,
                                 revision=self._state.revision + 1)
            ack = WorkspaceSelectionAck(
                self._state.owner_id, self._state.owner_generation, workspace_ref,
                next_state.revision, WorkspaceSelectionAckOutcome.ACCEPTED,
                "Workspace selection committed",
            )
            return self._commit(next_state, request, "Workspace selected", workspace_ref, ack)

    def reorder_workspace(self, request: WorkspaceRequestRef, decision: WorkspaceDecision,
                          workspace_ref: WorkspaceRef,
                          before_ref: WorkspaceRef | None) -> WorkspaceMutationResult:
        with self._lock:
            if not isinstance(workspace_ref, WorkspaceRef):
                return self._reject("workspace_ref must be a WorkspaceRef")
            if before_ref is not None and not isinstance(before_ref, WorkspaceRef):
                return self._reject("before_ref must be a WorkspaceRef or None")
            guard = self._guard(request, decision, WorkspaceCapabilityId.REORDER,
                                workspace_ref.workspace_id, workspace_ref.generation)
            if guard is not None:
                return guard
            if not self._contains(workspace_ref):
                return self._reject("WorkspaceRef to reorder is stale or foreign")
            if before_ref is not None and not self._contains(before_ref):
                return self._reject("before_ref is stale or foreign")
            if before_ref == workspace_ref:
                return self._reject("Workspace cannot be reordered before itself")
            records = list(self._state.records)
            moving = next(record for record in records if record.ref == workspace_ref)
            records.remove(moving)
            if before_ref is None:
                records.append(moving)
            else:
                index = next(i for i, record in enumerate(records) if record.ref == before_ref)
                records.insert(index, moving)
            ordered = tuple(records)
            if ordered == self._state.records:
                return self._commit(self._state, request, "Workspace order unchanged", workspace_ref)
            next_state = replace(self._state, records=ordered,
                                 revision=self._state.revision + 1)
            return self._commit(next_state, request, "Workspace order updated", workspace_ref)

    def update_owner_generation(self, *, source_owner: str, generation: int) -> WorkspaceSnapshot:
        with self._lock:
            if source_owner != self._state.owner_id:
                raise WorkspaceError("Workspace owner generation update has a foreign source")
            _positive(generation, "Workspace owner generation")
            if generation <= self._state.owner_generation:
                raise WorkspaceError("Workspace owner generation must advance monotonically")
            self._state = replace(self._state, owner_generation=generation,
                                  revision=self._state.revision + 1)
            return self._state.snapshot()

    def update_policy_generation(self, *, source_owner: str, generation: int) -> WorkspaceSnapshot:
        with self._lock:
            if source_owner != self._state.policy_owner:
                raise WorkspaceError("Workspace policy generation update has a foreign source")
            _positive(generation, "Workspace policy generation")
            if generation <= self._state.policy_generation:
                raise WorkspaceError("Workspace policy generation must advance monotonically")
            self._state = replace(self._state, policy_generation=generation,
                                  revision=self._state.revision + 1)
            return self._state.snapshot()

    def _contains(self, ref: WorkspaceRef) -> bool:
        return isinstance(ref, WorkspaceRef) and ref in tuple(record.ref for record in self._state.records)

    def _guard(self, request: WorkspaceRequestRef, decision: WorkspaceDecision,
               capability_id: WorkspaceCapabilityId, subject_id: str,
               subject_generation: int) -> WorkspaceMutationResult | None:
        state = self._state
        if not isinstance(request, WorkspaceRequestRef):
            return self._reject("request must be a WorkspaceRequestRef")
        if request.target_owner != state.owner_id:
            return self._reject("request target is not Workspace service")
        if request.target_generation != state.owner_generation:
            return self._reject("request targets a stale Workspace owner generation")
        if request.contract_version != "workspace-model/1":
            return self._reject("unsupported Workspace request contract version")
        for receipt in state.receipts:
            if receipt.idempotency_key == request.idempotency_key:
                if (receipt.request_id != request.request_id or receipt.fingerprint != request.fingerprint
                        or receipt.source_owner != request.source_owner
                        or receipt.source_generation != request.source_generation):
                    return self._reject("Workspace idempotency key reused with different request identity")
                return WorkspaceMutationResult(
                    WorkspaceMutationStatus.DUPLICATE, receipt.reason,
                    receipt.workspace_ref, state.snapshot(), receipt.selection_ack,
                )
        if not isinstance(decision, WorkspaceDecision):
            return self._reject("decision must be a WorkspaceDecision")
        if decision.issuer_owner != state.policy_owner:
            return self._reject("Workspace decision has a foreign issuer")
        if decision.issuer_generation != state.policy_generation:
            return self._reject("Workspace decision is stale")
        if decision.requester_owner != request.source_owner or decision.requester_generation != request.source_generation:
            return self._reject("Workspace decision is not bound to request source identity")
        if decision.request_id != request.request_id or decision.request_fingerprint != request.fingerprint:
            return self._reject("Workspace decision is not bound to exact request/fingerprint")
        if decision.capability_id != capability_id:
            return self._reject("Workspace decision does not match stable capability ID")
        if (decision.subject_owner != state.owner_id or decision.subject_id != subject_id
                or decision.subject_generation != subject_generation):
            return self._reject("Workspace decision does not match exact subject identity/generation")
        if decision.outcome != WorkspaceDecisionKind.ALLOW:
            return self._reject(f"Workspace capability is {decision.outcome.value}: {decision.reason_code}")
        matching = [cursor for cursor in state.request_cursors
                    if cursor.source_owner == request.source_owner]
        if matching:
            latest = max(matching, key=lambda item: item.source_generation)
            if request.source_generation < latest.source_generation:
                return self._reject("Workspace request source generation is stale")
            if (request.source_generation == latest.source_generation
                    and request.request_sequence <= latest.highest_sequence):
                return self._reject("Workspace request sequence is stale or already consumed")
        elif len(state.request_cursors) >= state.limits.max_requesters:
            return self._reject("Workspace requester cursor capacity backpressure")
        return None

    def _commit(self, next_state: WorkspaceServiceState, request: WorkspaceRequestRef,
                reason: str, workspace_ref: WorkspaceRef,
                selection_ack: WorkspaceSelectionAck | None = None) -> WorkspaceMutationResult:
        receipt = WorkspaceRequestReceipt(
            request.idempotency_key, request.request_id, request.source_owner,
            request.source_generation, request.request_sequence, request.fingerprint,
            WorkspaceMutationStatus.ACCEPTED, reason, workspace_ref, selection_ack,
        )
        receipts = (next_state.receipts + (receipt,))[-next_state.limits.max_receipts:]
        cursors = tuple(cursor for cursor in next_state.request_cursors
                        if cursor.source_owner != request.source_owner)
        cursors += (WorkspaceRequestCursor(request.source_owner, request.source_generation,
                                           request.request_sequence),)
        self._state = replace(next_state, receipts=receipts, request_cursors=cursors)
        return WorkspaceMutationResult(WorkspaceMutationStatus.ACCEPTED, reason,
                                       workspace_ref, self._state.snapshot(), selection_ack)

    def _reject(self, reason: str) -> WorkspaceMutationResult:
        return WorkspaceMutationResult(WorkspaceMutationStatus.REJECTED, reason,
                                       None, self._state.snapshot(), None)


__all__ = [
    "WorkspaceCapabilityId", "WorkspaceDecision", "WorkspaceDecisionKind",
    "WorkspaceError", "WorkspaceMutationResult", "WorkspaceMutationStatus",
    "WorkspaceRecord", "WorkspaceRequestCursor", "WorkspaceRequestReceipt",
    "WorkspaceRequestRef", "WorkspaceSelectionAck", "WorkspaceSelectionAckOutcome",
    "WorkspaceService", "WorkspaceServiceLimits", "WorkspaceServiceState",
    "WorkspaceSnapshot",
]
