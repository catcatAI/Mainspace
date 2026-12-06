"""In-process capacity ledger extracted from the ResMgr composition root.

The parent ResMgr owns synchronization. This component deliberately has no
Lock/RLock and must only be mutated while the caller holds that parent lock.
"""
from __future__ import annotations

from dataclasses import replace
from types import MappingProxyType
from typing import Mapping

from runtime.resmgr_contracts import (
    CapacitySnapshot, ObjectPlacementRecord, PlacementResult, ReclaimResult,
)

EIGHT_GIB = 8 * 1024 ** 3
R_MIN_RATIO = 0.03


class CapacityLedgerError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class CapacityLedger:
    """Own C/U/R/P/X state and object placement records; caller owns locking."""

    def __init__(self, raw_capacity_bytes: int) -> None:
        self._validate_capacity(raw_capacity_bytes)
        self._raw_capacity_bytes = raw_capacity_bytes
        self._objects: dict[str, ObjectPlacementRecord] = {}
        self._legacy_inflight = 0
        self._identified_reservations: dict[str, int] = {}
        self._frozen = False
        self._isolation_bytes = 0
        self._swap_persistent_bytes = 0
        self._committed_update_bytes = 0
        self._snapshot_bytes = 0
        self._gc_bytes = 0

    @staticmethod
    def _validate_capacity(value: int) -> None:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError("raw capacity must be an integer")
        if value < 0:
            raise ValueError("raw capacity must be non-negative")

    @property
    def raw_capacity_bytes(self) -> int:
        return self._raw_capacity_bytes

    def set_raw_capacity(self, value: int) -> None:
        self._validate_capacity(value)
        self._raw_capacity_bytes = value

    @property
    def frozen(self) -> bool:
        return self._frozen

    def set_frozen(self, value: bool) -> None:
        self._frozen = bool(value)

    @property
    def isolation_bytes(self) -> int:
        return self._isolation_bytes

    @isolation_bytes.setter
    def isolation_bytes(self, value: int) -> None:
        self._isolation_bytes = int(value)

    @property
    def swap_persistent_bytes(self) -> int:
        return self._swap_persistent_bytes

    @swap_persistent_bytes.setter
    def swap_persistent_bytes(self, value: int) -> None:
        self._swap_persistent_bytes = int(value)

    @property
    def committed_update_bytes(self) -> int:
        return self._committed_update_bytes

    @property
    def snapshot_bytes(self) -> int:
        return self._snapshot_bytes

    @property
    def gc_bytes(self) -> int:
        return self._gc_bytes

    @property
    def identified_reservations(self) -> Mapping[str, int]:
        return MappingProxyType(dict(self._identified_reservations))

    def object_records_snapshot(self) -> Mapping[str, ObjectPlacementRecord]:
        return MappingProxyType(dict(self._objects))

    def legacy_object_dict_snapshot(self) -> dict[str, dict[str, object]]:
        """Compatibility view for old private white-box tests/diagnostics."""
        return {
            key: {
                "size": value.size_bytes,
                "regenerable": value.regenerable,
                "intent": value.intent,
                "tier": value.tier,
                **({"placement_rule": value.placement_rule}
                   if value.placement_rule is not None else {}),
            }
            for key, value in self._objects.items()
        }

    @property
    def legacy_inflight_bytes(self) -> int:
        return self._legacy_inflight

    def set_legacy_inflight_bytes(self, value: int) -> None:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("legacy inflight bytes must be a non-negative integer")
        self._legacy_inflight = value

    def inflight_bytes(self) -> int:
        return self._legacy_inflight + sum(self._identified_reservations.values())

    def used_bytes(self) -> int:
        return (
            sum(obj.size_bytes for obj in self._objects.values() if not obj.regenerable)
            + self._committed_update_bytes + self._snapshot_bytes + self._gc_bytes
        )

    def regenerable_bytes(self) -> int:
        return sum(obj.size_bytes for obj in self._objects.values() if obj.regenerable)

    def reserved_bytes(self, quarantine_bytes: int) -> int:
        capacity = self._raw_capacity_bytes
        if capacity >= EIGHT_GIB:
            base = max(EIGHT_GIB, int(R_MIN_RATIO * capacity))
        else:
            base = int(R_MIN_RATIO * capacity)
        total = base + self._isolation_bytes + self._swap_persistent_bytes + int(quarantine_bytes)
        return min(total, capacity)

    def available_bytes(self, quarantine_bytes: int) -> int:
        available = (
            self._raw_capacity_bytes - self.used_bytes()
            - self.reserved_bytes(quarantine_bytes) - self.inflight_bytes()
        )
        return max(0, available)

    def free_raw_bytes(self, quarantine_bytes: int) -> int:
        free = (
            self._raw_capacity_bytes - self.used_bytes()
            - self.reserved_bytes(quarantine_bytes) - self.inflight_bytes()
            - self.regenerable_bytes()
        )
        return max(0, free)

    def snapshot(self, quarantine_bytes: int = 0) -> CapacitySnapshot:
        return CapacitySnapshot(
            raw_capacity_bytes=self._raw_capacity_bytes,
            used_bytes=self.used_bytes(),
            reserved_bytes=self.reserved_bytes(quarantine_bytes),
            inflight_bytes=self.inflight_bytes(),
            regenerable_bytes=self.regenerable_bytes(),
            free_raw_bytes=self.free_raw_bytes(quarantine_bytes),
            available_bytes=self.available_bytes(quarantine_bytes),
            frozen=self._frozen,
        )

    def has_object(self, object_id: str) -> bool:
        return object_id in self._objects

    def get_object(self, object_id: str) -> ObjectPlacementRecord | None:
        return self._objects.get(object_id)

    def place(self, record: ObjectPlacementRecord, quarantine_bytes: int = 0) -> PlacementResult:
        if not isinstance(record, ObjectPlacementRecord):
            raise TypeError("record must be ObjectPlacementRecord")
        # Preserve legacy ordering: capacity is checked before duplicate ID.
        if record.size_bytes > self.available_bytes(quarantine_bytes):
            return PlacementResult(False, record.object_id, error_code="MS_E_NOSPACE",
                                   reason="MS_E_NOSPACE")
        if record.object_id in self._objects:
            return PlacementResult(False, record.object_id, error_code="OBJECT_EXISTS",
                                   reason="object already registered")
        self._objects[record.object_id] = record
        return PlacementResult(
            True, record.object_id, tier=record.tier,
            regenerable=record.regenerable, placement_rule=record.placement_rule,
        )

    def update_tier(self, object_id: str, tier: str) -> bool:
        current = self._objects.get(object_id)
        if current is None:
            return False
        self._objects[object_id] = replace(current, tier=tier)
        return True

    def transfer_object_to_reserved(self, record: ObjectPlacementRecord) -> bool:
        """Move an exact non-regenerable object record from U toward Quarantine R."""
        current = self._objects.get(record.object_id)
        if current != record or current is None:
            return False
        del self._objects[record.object_id]
        return True

    def transfer_object_to_used(self, record: ObjectPlacementRecord) -> bool:
        """Restore an exact Quarantine record from R to U without overwriting."""
        current = self._objects.get(record.object_id)
        if current is not None:
            return False
        self._objects[record.object_id] = record
        return True

    def remove_object(self, object_id: str) -> ObjectPlacementRecord | None:
        return self._objects.pop(object_id, None)

    def restore_object(self, record: ObjectPlacementRecord) -> bool:
        if record.object_id in self._objects:
            return False
        self._objects[record.object_id] = record
        return True

    def reclaim(self, object_ids: tuple[str, ...]) -> ReclaimResult:
        freed = 0
        reclaimed: list[str] = []
        skipped: list[str] = []
        for object_id in object_ids:
            record = self._objects.get(object_id)
            if record is None or not record.regenerable:
                skipped.append(object_id)
                continue
            del self._objects[object_id]
            freed += record.size_bytes
            reclaimed.append(object_id)
        return ReclaimResult(True, freed, tuple(reclaimed), tuple(skipped))

    def reserve_legacy(self, amount: int, quarantine_bytes: int = 0,
                       reserved_cap_ratio: float = 0.12) -> None:
        if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
            raise ValueError("reservation amount must be a non-negative integer")
        if self._frozen:
            raise CapacityLedgerError("FROZEN", "MS_E_NOSPACE: frozen")
        reserved = self.reserved_bytes(quarantine_bytes)
        if (reserved > int(reserved_cap_ratio * self._raw_capacity_bytes)
                and self._raw_capacity_bytes > 0):
            raise CapacityLedgerError("RESERVED_CAP", "MS_E_NOSPACE: over_reserved_cap")
        if amount > self.available_bytes(quarantine_bytes):
            raise CapacityLedgerError("NO_SPACE", "MS_E_NOSPACE")
        self._legacy_inflight += amount

    def release_legacy(self, amount: int) -> bool:
        if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
            raise ValueError("reservation amount must be a non-negative integer")
        if amount > self._legacy_inflight:
            return False
        self._legacy_inflight -= amount
        return True

    def reserve_identified(self, reservation_id: str, amount: int,
                           quarantine_bytes: int, reserved_cap_ratio: float) -> None:
        if not isinstance(reservation_id, str) or not reservation_id:
            raise ValueError("reservation_id must be non-empty")
        if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
            raise ValueError("reservation amount must be a non-negative integer")
        if reservation_id in self._identified_reservations:
            raise CapacityLedgerError("RESERVATION_EXISTS", "reservation already exists")
        if self._frozen:
            raise CapacityLedgerError("NO_SPACE", "MS_E_NOSPACE")
        reserved = self.reserved_bytes(quarantine_bytes)
        if reserved > int(reserved_cap_ratio * self._raw_capacity_bytes) and self._raw_capacity_bytes > 0:
            raise CapacityLedgerError("RESERVED_CAP", "MS_E_NOSPACE: over_reserved_cap")
        if amount > self.available_bytes(quarantine_bytes):
            raise CapacityLedgerError("NO_SPACE", "MS_E_NOSPACE")
        self._identified_reservations[reservation_id] = amount

    def release_identified(self, reservation_id: str, amount: int) -> bool:
        if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
            raise ValueError("reservation amount must be a non-negative integer")
        current = self._identified_reservations.get(reservation_id)
        if current is None or current != amount:
            return False
        del self._identified_reservations[reservation_id]
        return True

    def apply_accounting_delta(self, domain: str, delta: int) -> None:
        if isinstance(delta, bool) or not isinstance(delta, int):
            raise TypeError("accounting delta must be an integer")
        field = {
            "update_committed": "_committed_update_bytes",
            "update": "_committed_update_bytes",  # legacy internal alias
            "snapshot": "_snapshot_bytes",
            "gc": "_gc_bytes",
        }.get(domain)
        if field is None:
            raise ValueError(f"unknown accounting domain: {domain}")
        current = getattr(self, field)
        if current + delta < 0:
            raise RuntimeError(f"{domain} accounting underflow")
        setattr(self, field, current + delta)

    def adjust_legacy_accounting(self, domain: str, amount: int, *, add: bool) -> None:
        if isinstance(amount, bool) or not isinstance(amount, int):
            raise TypeError("accounting amount must be an integer")
        field = {
            "update_committed": "_committed_update_bytes",
            "update": "_committed_update_bytes",  # legacy internal alias
            "snapshot": "_snapshot_bytes",
            "gc": "_gc_bytes",
        }.get(domain)
        if field is None:
            raise ValueError(f"unknown accounting domain: {domain}")
        current = getattr(self, field)
        setattr(self, field, current + amount if add else max(0, current - amount))
