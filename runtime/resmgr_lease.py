"""Lease/fencing contract model for ResMgr ownership.

This module is an in-memory reference model only. It does not coordinate
processes, persist epochs, or provide crash recovery. A production backend must
atomically persist lease ownership and monotonically increasing fencing epochs.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from threading import RLock
from typing import Callable, Protocol


@dataclass(frozen=True)
class LeaseGrant:
    resource_id: str
    owner_id: str
    fencing_epoch: int
    expires_at: float


class LeaseBackend(Protocol):
    def acquire(self, resource_id: str, owner_id: str, ttl: float) -> LeaseGrant | None: ...
    def renew(self, grant: LeaseGrant, ttl: float) -> LeaseGrant | None: ...
    def release(self, grant: LeaseGrant) -> bool: ...
    def validate(self, grant: LeaseGrant) -> bool: ...


class InMemoryLeaseBackend:
    """Deterministic lease/fencing model; never claim this is cross-process."""

    def __init__(self, *, clock: Callable[[], float]) -> None:
        if not callable(clock):
            raise TypeError("clock must be callable")
        self._clock = clock
        self._lock = RLock()
        self._epochs: dict[str, int] = {}
        self._active: dict[str, LeaseGrant] = {}

    @staticmethod
    def _validate_identity(resource_id: str, owner_id: str) -> None:
        if not isinstance(resource_id, str) or not resource_id.strip():
            raise ValueError("resource_id must be a non-empty string")
        if not isinstance(owner_id, str) or not owner_id.strip():
            raise ValueError("owner_id must be a non-empty string")

    @staticmethod
    def _validate_ttl(ttl: float) -> float:
        if isinstance(ttl, bool) or not isinstance(ttl, (int, float)):
            raise TypeError("ttl must be a finite positive number")
        value = float(ttl)
        if not math.isfinite(value) or value <= 0:
            raise ValueError("ttl must be a finite positive number")
        return value

    def acquire(self, resource_id: str, owner_id: str, ttl: float) -> LeaseGrant | None:
        self._validate_identity(resource_id, owner_id)
        duration = self._validate_ttl(ttl)
        with self._lock:
            now = float(self._clock())
            current = self._active.get(resource_id)
            if current is not None and current.expires_at > now:
                return None
            epoch = self._epochs.get(resource_id, 0) + 1
            self._epochs[resource_id] = epoch
            grant = LeaseGrant(resource_id, owner_id, epoch, now + duration)
            self._active[resource_id] = grant
            return grant

    def renew(self, grant: LeaseGrant, ttl: float) -> LeaseGrant | None:
        duration = self._validate_ttl(ttl)
        if not isinstance(grant, LeaseGrant):
            raise TypeError("grant must be LeaseGrant")
        with self._lock:
            now = float(self._clock())
            current = self._active.get(grant.resource_id)
            if current != grant or grant.expires_at <= now:
                return None
            renewed = LeaseGrant(
                grant.resource_id, grant.owner_id, grant.fencing_epoch, now + duration
            )
            self._active[grant.resource_id] = renewed
            return renewed

    def release(self, grant: LeaseGrant) -> bool:
        if not isinstance(grant, LeaseGrant):
            raise TypeError("grant must be LeaseGrant")
        with self._lock:
            current = self._active.get(grant.resource_id)
            if current != grant:
                return False
            del self._active[grant.resource_id]
            return True

    def validate(self, grant: LeaseGrant) -> bool:
        if not isinstance(grant, LeaseGrant):
            return False
        with self._lock:
            now = float(self._clock())
            current = self._active.get(grant.resource_id)
            return current == grant and grant.expires_at > now

    def current_epoch(self, resource_id: str) -> int:
        with self._lock:
            return self._epochs.get(resource_id, 0)
