"""Typed, immutable domain contracts for the ResMgr decomposition.

These declarations are the typed contract baseline. CapacityLedger implements
the CapacityLedgerPort and ResMgr delegates its C/U/R/P/X state to it. The
AccountingPort and HostCapacityProvider remain contract-only until later B3
slices; child managers still use the compatibility callback adapters.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from typing import Protocol


class CapacityBucket(str, Enum):
    USED = "used"
    RESERVED = "reserved"
    INFLIGHT = "inflight"
    REGENERABLE = "regenerable"


class AccountingDomain(str, Enum):
    RESERVATION = "reservation"
    UPDATE_COMMITTED = "update_committed"
    SNAPSHOT = "snapshot"
    GC = "gc"
    CAPACITY_TRANSFER = "capacity_transfer"


class AccountingAction(str, Enum):
    RESERVE = "reserve"
    RELEASE_RESERVATION = "release_reservation"
    APPLY_DELTA = "apply_delta"
    COMPENSATE = "compensate"
    TRANSFER = "transfer"


class AccountingErrorCode(str, Enum):
    INVALID_COMMAND = "invalid_command"
    FROZEN = "frozen"
    NO_SPACE = "no_space"
    RESERVED_CAP = "reserved_cap"
    UNKNOWN_RESERVATION = "unknown_reservation"
    RESERVATION_UNDERFLOW = "reservation_underflow"
    ACCOUNTING_UNDERFLOW = "accounting_underflow"
    OPERATION_ID_CONFLICT = "operation_id_conflict"
    OPERATION_NOT_REPLAYABLE = "operation_not_replayable"
    STALE_GENERATION = "stale_generation"
    EVIDENCE_CAPACITY = "evidence_capacity"


class AccountingReceiptState(str, Enum):
    APPLIED = "applied"
    REPLAYED = "replayed"
    COMPENSATED = "compensated"


@dataclass(frozen=True)
class CapacitySnapshot:
    """Immutable projection of C/U/R/P/X and the two derived capacity faces."""
    raw_capacity_bytes: int
    used_bytes: int
    reserved_bytes: int
    inflight_bytes: int
    regenerable_bytes: int
    free_raw_bytes: int
    available_bytes: int
    frozen: bool

    def __post_init__(self) -> None:
        for name in (
            "raw_capacity_bytes", "used_bytes", "reserved_bytes",
            "inflight_bytes", "regenerable_bytes", "free_raw_bytes",
            "available_bytes",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} must be an integer")
        if not isinstance(self.frozen, bool):
            raise TypeError("frozen must be bool")

    @property
    def conservation_ok(self) -> bool:
        return (
            self.raw_capacity_bytes
            == self.used_bytes + self.reserved_bytes + self.inflight_bytes
            + self.regenerable_bytes + self.free_raw_bytes
            and self.available_bytes
            == self.raw_capacity_bytes - self.used_bytes
            - self.reserved_bytes - self.inflight_bytes
        )


@dataclass(frozen=True)
class ObjectPlacementRecord:
    object_id: str
    size_bytes: int
    regenerable: bool
    intent: str
    tier: str
    placement_rule: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.object_id, str) or not self.object_id:
            raise ValueError("object_id must be non-empty")
        if isinstance(self.size_bytes, bool) or not isinstance(self.size_bytes, int):
            raise TypeError("size_bytes must be an integer")
        if self.size_bytes < 0:
            raise ValueError("size_bytes must be non-negative")
        if not isinstance(self.regenerable, bool):
            raise TypeError("regenerable must be bool")
        if not isinstance(self.intent, str) or not self.intent:
            raise ValueError("intent must be non-empty")
        if not isinstance(self.tier, str) or not self.tier:
            raise ValueError("tier must be non-empty")
        if self.placement_rule is not None and not isinstance(self.placement_rule, str):
            raise TypeError("placement_rule must be str or None")


@dataclass(frozen=True)
class PlacementResult:
    ok: bool
    object_id: str
    tier: str | None = None
    regenerable: bool | None = None
    error_code: str | None = None
    reason: str | None = None
    placement_rule: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.ok, bool):
            raise TypeError("ok must be bool")
        if self.ok and self.error_code is not None:
            raise ValueError("successful placement cannot carry error_code")
        if not self.ok and self.error_code is None:
            raise ValueError("failed placement requires error_code")


@dataclass(frozen=True)
class ReclaimResult:
    ok: bool
    freed_bytes: int
    reclaimed: tuple[str, ...]
    skipped: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.ok, bool):
            raise TypeError("ok must be bool")
        if isinstance(self.freed_bytes, bool) or not isinstance(self.freed_bytes, int):
            raise TypeError("freed_bytes must be an integer")
        if self.freed_bytes < 0:
            raise ValueError("freed_bytes must be non-negative")
        if not isinstance(self.reclaimed, tuple) or not isinstance(self.skipped, tuple):
            raise TypeError("reclaimed and skipped must be tuples")


@dataclass(frozen=True)
class AccountingCommand:
    """One idempotent accounting transition with explicit reservation linkage."""
    operation_id: str
    action: AccountingAction
    amount_bytes: int
    domain: AccountingDomain
    reservation_id: str | None = None
    related_operation_id: str | None = None
    source_bucket: CapacityBucket | None = None
    target_bucket: CapacityBucket | None = None
    object_id: str | None = None
    quarantine_item_id: str | None = None
    object_record: ObjectPlacementRecord | None = None
    transfer_reason: str = ""
    transfer_owner: str = ""
    transfer_ttl_days: int = 30
    transfer_now: float | None = None

    @property
    def payload_identity(self) -> tuple[object, ...]:
        return (
            self.action.value, self.domain.value, self.amount_bytes,
            self.reservation_id, self.related_operation_id,
            self.source_bucket.value if self.source_bucket is not None else None,
            self.target_bucket.value if self.target_bucket is not None else None,
            self.object_id, self.quarantine_item_id,
            (self.object_record.object_id, self.object_record.size_bytes,
             self.object_record.regenerable, self.object_record.intent,
             self.object_record.tier, self.object_record.placement_rule)
            if self.object_record is not None else None,
            self.transfer_reason, self.transfer_owner, self.transfer_ttl_days,
            self.transfer_now,
        )

    def __post_init__(self) -> None:
        if not isinstance(self.operation_id, str) or not self.operation_id:
            raise ValueError("operation_id must be non-empty")
        if not isinstance(self.action, AccountingAction):
            raise TypeError("action must be AccountingAction")
        if not isinstance(self.domain, AccountingDomain):
            raise TypeError("domain must be AccountingDomain")
        if isinstance(self.amount_bytes, bool) or not isinstance(self.amount_bytes, int):
            raise TypeError("amount_bytes must be an integer")
        if self.action in (AccountingAction.RESERVE, AccountingAction.RELEASE_RESERVATION):
            if self.domain is not AccountingDomain.RESERVATION:
                raise ValueError("reservation actions require RESERVATION domain")
            if not self.reservation_id:
                raise ValueError("reservation actions require reservation_id")
            if self.related_operation_id is not None:
                raise ValueError("reservation actions cannot carry compensation links")
            if self.amount_bytes < 0:
                raise ValueError("reservation amount must be non-negative")
        elif self.action is AccountingAction.APPLY_DELTA:
            if self.domain in (AccountingDomain.RESERVATION, AccountingDomain.CAPACITY_TRANSFER):
                raise ValueError("APPLY_DELTA requires an accounted usage domain")
            if self.reservation_id is not None or self.related_operation_id is not None:
                raise ValueError("APPLY_DELTA cannot carry reservation/compensation links")
        elif self.action is AccountingAction.COMPENSATE:
            if self.domain in (AccountingDomain.RESERVATION, AccountingDomain.CAPACITY_TRANSFER):
                raise ValueError("COMPENSATE requires an accounted usage domain")
            if self.reservation_id is not None:
                raise ValueError("COMPENSATE cannot carry reservation_id")
            if self.source_bucket is not None or self.target_bucket is not None:
                raise ValueError("COMPENSATE cannot carry transfer buckets")
            if not self.related_operation_id:
                raise ValueError("COMPENSATE requires related_operation_id")
            if self.related_operation_id == self.operation_id:
                raise ValueError("compensation operation must differ from original")
        elif self.action is AccountingAction.TRANSFER:
            if self.domain is not AccountingDomain.CAPACITY_TRANSFER:
                raise ValueError("bucket transfer requires CAPACITY_TRANSFER domain")
            if self.reservation_id is not None:
                raise ValueError("TRANSFER cannot carry reservation_id")
            if self.related_operation_id == self.operation_id:
                raise ValueError("transfer compensation must reference another operation")
            if (self.source_bucket is CapacityBucket.USED
                    and self.target_bucket is CapacityBucket.RESERVED
                    and self.related_operation_id is not None):
                raise ValueError("USED→RESERVED transfer cannot carry a compensation link")
            if (self.source_bucket is CapacityBucket.RESERVED
                    and self.target_bucket is CapacityBucket.USED
                    and (not isinstance(self.related_operation_id, str)
                         or not self.related_operation_id)):
                raise ValueError("RESERVED→USED restore requires original transfer operation ID")
            if self.amount_bytes < 0:
                raise ValueError("transfer amount must be non-negative")
            if self.source_bucket is None or self.target_bucket is None:
                raise ValueError("TRANSFER requires source and target buckets")
            if self.source_bucket is self.target_bucket:
                raise ValueError("TRANSFER source and target must differ")
            if {self.source_bucket, self.target_bucket} != {
                CapacityBucket.USED, CapacityBucket.RESERVED,
            }:
                raise ValueError("only USED <-> RESERVED transfers are currently specified")
            if not isinstance(self.object_id, str) or not self.object_id:
                raise ValueError("TRANSFER requires object_id")
            if not isinstance(self.quarantine_item_id, str) or not self.quarantine_item_id:
                raise ValueError("TRANSFER requires quarantine_item_id")
            if not isinstance(self.object_record, ObjectPlacementRecord):
                raise TypeError("TRANSFER requires exact ObjectPlacementRecord")
            if self.object_record.object_id != self.object_id:
                raise ValueError("TRANSFER object_id does not match object_record")
            if self.object_record.size_bytes != self.amount_bytes:
                raise ValueError("TRANSFER amount must equal object record size")
            if self.object_record.regenerable:
                raise ValueError("only non-regenerable USED objects may enter Quarantine")
            if not isinstance(self.transfer_reason, str) or not isinstance(self.transfer_owner, str):
                raise TypeError("transfer reason and owner must be strings")
            if isinstance(self.transfer_ttl_days, bool) or not isinstance(self.transfer_ttl_days, int):
                raise TypeError("transfer_ttl_days must be an integer")
            if self.transfer_ttl_days <= 0:
                raise ValueError("transfer_ttl_days must be positive")
            if self.transfer_now is not None:
                if isinstance(self.transfer_now, bool) or not isinstance(self.transfer_now, (int, float)):
                    raise TypeError("transfer_now must be numeric")
                if not math.isfinite(float(self.transfer_now)):
                    raise ValueError("transfer_now must be finite")
        if self.action is not AccountingAction.TRANSFER and (
            self.source_bucket is not None or self.target_bucket is not None
        ):
            raise ValueError("source/target buckets are only valid for TRANSFER")


@dataclass(frozen=True)
class AccountingReceipt:
    operation_id: str
    action: AccountingAction
    domain: AccountingDomain
    amount_bytes: int
    state: AccountingReceiptState
    reservation_id: str | None = None
    related_operation_id: str | None = None
    object_id: str | None = None
    quarantine_item_id: str | None = None
    source_bucket: CapacityBucket | None = None
    target_bucket: CapacityBucket | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.operation_id, str) or not self.operation_id:
            raise ValueError("operation_id must be non-empty")
        if not isinstance(self.action, AccountingAction):
            raise TypeError("action must be AccountingAction")
        if not isinstance(self.domain, AccountingDomain):
            raise TypeError("domain must be AccountingDomain")
        if isinstance(self.amount_bytes, bool) or not isinstance(self.amount_bytes, int):
            raise TypeError("amount_bytes must be an integer")
        if not isinstance(self.state, AccountingReceiptState):
            raise TypeError("state must be AccountingReceiptState")
        if self.action in (AccountingAction.RESERVE, AccountingAction.RELEASE_RESERVATION):
            if not self.reservation_id:
                raise ValueError("reservation receipt requires reservation_id")
        if self.action is AccountingAction.TRANSFER:
            if not self.object_id or not self.quarantine_item_id:
                raise ValueError("transfer receipt requires object and quarantine item IDs")
            if self.source_bucket is None or self.target_bucket is None:
                raise ValueError("transfer receipt requires source and target buckets")


@dataclass(frozen=True)
class AccountingResult:
    ok: bool
    receipt: AccountingReceipt | None = None
    error_code: AccountingErrorCode | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.ok, bool):
            raise TypeError("ok must be bool")
        if self.ok:
            if self.receipt is None or self.error_code is not None:
                raise ValueError("successful accounting result requires receipt only")
        elif self.receipt is not None or self.error_code is None:
            raise ValueError("failed accounting result requires error_code and no receipt")


@dataclass(frozen=True)
class CapacityObservation:
    total_bytes: int
    source: str
    observed_at: float

    def __post_init__(self) -> None:
        if isinstance(self.total_bytes, bool) or not isinstance(self.total_bytes, int):
            raise TypeError("total_bytes must be an integer")
        if self.total_bytes < 0:
            raise ValueError("total_bytes must be non-negative")
        if not isinstance(self.source, str) or not self.source:
            raise ValueError("source must be non-empty")
        if isinstance(self.observed_at, bool) or not isinstance(self.observed_at, (int, float)):
            raise TypeError("observed_at must be numeric")
        if not math.isfinite(float(self.observed_at)):
            raise ValueError("observed_at must be finite")


class AccountingPort(Protocol):
    """Synchronous in-process accounting transition port; caller owns locking."""
    def execute(self, command: AccountingCommand) -> AccountingResult: ...


class HostCapacityProvider(Protocol):
    """Read-only capacity observation; implementations must not mutate devices."""
    def observe(self) -> CapacityObservation: ...


class CapacityLedgerPort(Protocol):
    """Capacity authority API implemented by the in-process CapacityLedger."""
    def snapshot(self, quarantine_bytes: int = 0) -> CapacitySnapshot: ...
    def place(self, record: ObjectPlacementRecord,
              quarantine_bytes: int = 0) -> PlacementResult: ...
    def reclaim(self, object_ids: tuple[str, ...]) -> ReclaimResult: ...
