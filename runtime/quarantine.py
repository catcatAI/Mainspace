"""Isolation zone (quarantine) — vol 6 §7.

The only place automation may move non-regenerable data. Items are retained
for a TTL (default 30 days), counted as R (system reserved) not U, and may
be restored before expiry. Auto-deletion happens only after TTL; under space
pressure early deletion requires a 24-hour wait and a yellow-light notice.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field, replace
from typing import Any, Optional


@dataclass
class QuarantinedItem:
    item_id: str
    obj_id: str
    owner: str
    reason: str
    size: int
    tier: str
    quarantined_at: float
    ttl_seconds: float
    restored: bool = False
    deleted: bool = False
    delete_requested_at: Optional[float] = None

    @property
    def expires_at(self) -> float:
        return self.quarantined_at + self.ttl_seconds


class QuarantineZone:
    def __init__(self, capacity_bytes: int, decisions_path: Any = None) -> None:
        self.capacity_bytes = int(capacity_bytes)
        self.decisions_path = decisions_path
        self.items: dict[str, QuarantinedItem] = {}
        self._order: list[str] = []

    # ---- capacity ----
    def used_bytes(self) -> int:
        return sum(it.size for it in self.items.values()
                   if not it.restored and not it.deleted)

    def available_bytes(self) -> int:
        return max(0, self.capacity_bytes - self.used_bytes())

    @staticmethod
    def default_cap(capacity_bytes: int) -> int:
        return max(16 * 1024 ** 3, int(0.02 * capacity_bytes))

    # ---- quarantine ----
    def quarantine(self, *, obj_id: str, size: int, reason: str, owner: str = "",
                   tier: str = "reliable", ttl_days: int = 30, now: Optional[float] = None,
                   capacity_bytes: Optional[int] = None) -> dict[str, Any]:
        if size < 0:
            return {"ok": False, "reason": "negative size"}
        now = now if now is not None else time.time()
        cap = capacity_bytes if capacity_bytes is not None else self.capacity_bytes
        if self.used_bytes() + size > cap:
            return {"ok": False, "reason": "MS_E_QUARANTINE_FULL", "capacity_bytes": cap,
                    "used_bytes": self.used_bytes()}
        item_id = f"q-{uuid.uuid4().hex[:8]}"
        item = QuarantinedItem(
            item_id=item_id, obj_id=obj_id, owner=owner, reason=reason,
            size=int(size), tier=tier, quarantined_at=now,
            ttl_seconds=float(ttl_days) * 86400.0,
        )
        self.items[item_id] = item
        self._order.append(item_id)
        self._record("quarantine.add", trigger="quarantine", inputs={
            "item_id": item_id, "obj": obj_id, "size": size, "reason": reason,
            "ttl_days": ttl_days, "owner": owner,
        }, from_state="active", to_state="quarantined", result="ok", reversible=True)
        return {"ok": True, "item_id": item_id, "expires_at": item.expires_at}

    def restore(self, item_id: str, now: Optional[float] = None) -> dict[str, Any]:
        item = self.items.get(item_id)
        if item is None:
            return {"ok": False, "reason": "unknown item"}
        if item.deleted:
            return {"ok": False, "reason": "already deleted"}
        if item.restored:
            return {"ok": False, "reason": "already restored"}
        now = now if now is not None else time.time()
        if now > item.expires_at:
            return {"ok": False, "reason": "expired"}
        item.restored = True
        self._record("quarantine.restore", trigger="restore", inputs={
            "item_id": item_id, "obj": item.obj_id, "size": item.size,
        }, from_state="quarantined", to_state="restored", result="ok", reversible=True)
        return {"ok": True, "item_id": item_id, "obj": item.obj_id, "size": item.size,
                "tier": item.tier}

    def expire(self, now: Optional[float] = None) -> list[str]:
        """Delete items past TTL. Returns list of deleted item_ids."""
        now = now if now is not None else time.time()
        deleted: list[str] = []
        for item_id in list(self._order):
            item = self.items[item_id]
            if item.restored or item.deleted:
                continue
            if now >= item.expires_at:
                item.deleted = True
                deleted.append(item_id)
                self._record("quarantine.expire", trigger="expire", inputs={
                    "item_id": item_id, "obj": item.obj_id, "size": item.size,
                }, from_state="quarantined", to_state="deleted", result="expired",
                    reversible=False)
        return deleted

    def request_early_delete(self, item_id: str, now: Optional[float] = None) -> dict[str, Any]:
        """Mark an item for early deletion (space pressure). Requires 24h wait."""
        item = self.items.get(item_id)
        if item is None:
            return {"ok": False, "reason": "unknown item"}
        if item.deleted or item.restored:
            return {"ok": False, "reason": "not active"}
        now = now if now is not None else time.time()
        item.delete_requested_at = now
        self._record("quarantine.early_delete_request", trigger="early_delete", inputs={
            "item_id": item_id, "obj": item.obj_id,
        }, from_state="quarantined", to_state="pending_early_delete", result="requested",
            reversible=True)
        return {"ok": True, "item_id": item_id, "eligible_after": now + 86400.0}

    def early_delete(self, item_id: str, now: Optional[float] = None) -> dict[str, Any]:
        item = self.items.get(item_id)
        if item is None:
            return {"ok": False, "reason": "unknown item"}
        if item.deleted or item.restored:
            return {"ok": False, "reason": "not active"}
        now = now if now is not None else time.time()
        if item.delete_requested_at is None:
            return {"ok": False, "reason": "not requested"}
        if now < item.delete_requested_at + 86400.0:
            return {"ok": False, "reason": "24h wait not elapsed",
                    "eligible_after": item.delete_requested_at + 86400.0}
        item.deleted = True
        self._record("quarantine.early_delete", trigger="early_delete", inputs={
            "item_id": item_id, "obj": item.obj_id, "size": item.size,
        }, from_state="quarantined", to_state="deleted", result="early_deleted",
            reversible=False)
        return {"ok": True, "item_id": item_id, "obj": item.obj_id, "size": item.size}

    def list_items(self, include_deleted: bool = False,
                   include_restored: bool = False) -> list[dict[str, Any]]:
        out = []
        for item_id in self._order:
            it = self.items[item_id]
            if it.deleted and not include_deleted:
                continue
            if it.restored and not include_restored:
                continue
            out.append({
                "item_id": it.item_id,
                "obj_id": it.obj_id,
                "owner": it.owner,
                "reason": it.reason,
                "size": it.size,
                "tier": it.tier,
                "quarantined_at": it.quarantined_at,
                "expires_at": it.expires_at,
                "restored": it.restored,
                "deleted": it.deleted,
            })
        return out

    def get(self, item_id: str) -> Optional[QuarantinedItem]:
        """Legacy internal lookup; callers must not retain the live item."""
        return self.items.get(item_id)

    def get_snapshot(self, item_id: str) -> Optional[QuarantinedItem]:
        """Return a detached record for read-only orchestration decisions."""
        item = self.items.get(item_id)
        return None if item is None else replace(item)

    def capacity_snapshot(self) -> dict[str, int]:
        used = self.used_bytes()
        return {
            "capacity_bytes": self.capacity_bytes,
            "used_bytes": used,
            "available_bytes": max(0, self.capacity_bytes - used),
        }

    def _record(self, rule: str, *, trigger: str, inputs: dict[str, Any],
                from_state: str, to_state: str, result: str, reversible: bool) -> None:
        if self.decisions_path is None:
            return
        try:
            from runtime.diag import decision_record
            decision_record(
                self.decisions_path,
                actor="quarantine",
                rule=rule,
                trigger=trigger,
                from_state=from_state,
                to_state=to_state,
                inputs=inputs,
                result=result,
                reversible=reversible,
                policy_id="PO_RESOURCE",
            )
        except Exception:  # noqa: BLE001
            pass
