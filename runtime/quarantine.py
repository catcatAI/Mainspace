"""Isolation zone (quarantine) — vol 6 §7.

The only place automation may move non-regenerable data. Items are retained
for a TTL (default 30 days), counted as R (system reserved) not U, and may
be restored before expiry. Auto-deletion happens only after TTL; under space
pressure early deletion requires a 24-hour wait and a yellow-light notice.
"""

from __future__ import annotations

import math
import time
import uuid
from dataclasses import dataclass, field, replace
from typing import Any, Optional

from runtime.resmgr_contracts import ObjectPlacementRecord
from runtime.child_operation_journal import ChildOperationJournal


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
    object_record: ObjectPlacementRecord | None = None
    gc_blob_id: str | None = None
    gc_handoff_pending: bool = False
    gc_handoff_state: str = "none"
    gc_root_id: str | None = None
    transfer_operation_id: str | None = None

    @property
    def expires_at(self) -> float:
        return self.quarantined_at + self.ttl_seconds


class QuarantineZone:
    def __init__(self, capacity_bytes: int, decisions_path: Any = None, *,
                 decision_sink: Any = None, max_active_items: int = 4096,
                 max_retained_items: int = 65536,
                 max_journal_records: int = 65536,
                 max_item_id_chars: int = 256,
                 max_object_id_chars: int = 256,
                 max_operation_id_chars: int = 256,
                 max_owner_chars: int = 256,
                 max_reason_chars: int = 1024,
                 max_ttl_days: int = 36500) -> None:
        from runtime.resmgr_evidence import JsonlDecisionSink
        if isinstance(capacity_bytes, bool) or not isinstance(capacity_bytes, int) or capacity_bytes < 0:
            raise ValueError("capacity_bytes must be a non-negative integer")
        self.capacity_bytes = capacity_bytes
        self.max_active_items = self._positive_limit("max_active_items", max_active_items)
        self.max_retained_items = self._positive_limit("max_retained_items", max_retained_items)
        self.max_journal_records = self._positive_limit("max_journal_records", max_journal_records)
        self.max_item_id_chars = self._positive_limit("max_item_id_chars", max_item_id_chars)
        self.max_object_id_chars = self._positive_limit("max_object_id_chars", max_object_id_chars)
        self.max_operation_id_chars = self._positive_limit("max_operation_id_chars", max_operation_id_chars)
        self.max_owner_chars = self._positive_limit("max_owner_chars", max_owner_chars)
        self.max_reason_chars = self._positive_limit("max_reason_chars", max_reason_chars)
        self.max_ttl_days = self._positive_limit("max_ttl_days", max_ttl_days)
        self.decisions_path = decisions_path
        self.decision_sink = decision_sink or JsonlDecisionSink(decisions_path)
        self.items: dict[str, QuarantinedItem] = {}
        self._order: list[str] = []
        self._expiry_cursor: str | None = None
        self.operation_journal = ChildOperationJournal("quarantine")

    @staticmethod
    def _positive_limit(name: str, value: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"{name} must be a positive integer")
        return value

    def _active_count(self) -> int:
        return sum(1 for item in self.items.values() if not item.restored and not item.deleted)

    @staticmethod
    def _bounded_string(name: str, value: Any, limit: int, *, allow_empty: bool = True) -> str | None:
        if not isinstance(value, str):
            return f"{name} must be a string"
        if not allow_empty and not value:
            return f"{name} must be non-empty"
        if len(value) > limit:
            return f"{name} exceeds {limit} characters"
        return None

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
    def preflight_quarantine(self, *, obj_id: str, size: int, reason: str,
                             owner: str = "", tier: str = "reliable",
                             ttl_days: int = 30, now: Optional[float] = None,
                             capacity_bytes: Optional[int] = None,
                             item_id: str | None = None,
                             object_record: ObjectPlacementRecord | None = None,
                             gc_blob_id: str | None = None,
                             gc_root_id: str | None = None,
                             transfer_operation_id: str | None = None) -> dict[str, Any]:
        """Check item/count/metadata/byte admission without publishing state."""
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            return {"ok": False, "reason": "size must be a non-negative integer"}
        if (isinstance(ttl_days, bool) or not isinstance(ttl_days, int)
                or not 1 <= ttl_days <= self.max_ttl_days):
            return {"ok": False, "reason": f"ttl_days must be a positive integer no greater than {self.max_ttl_days}"}
        for name, value, limit, allow_empty in (
            ("obj_id", obj_id, self.max_object_id_chars, False),
            ("reason", reason, self.max_reason_chars, True),
            ("owner", owner, self.max_owner_chars, True), ("tier", tier, 128, False),
        ):
            error = self._bounded_string(name, value, limit, allow_empty=allow_empty)
            if error:
                return {"ok": False, "reason": error}
        if item_id is not None:
            error = self._bounded_string("item_id", item_id, self.max_item_id_chars, allow_empty=False)
            if error:
                return {"ok": False, "reason": error}
        if transfer_operation_id is not None:
            error = self._bounded_string("transfer_operation_id", transfer_operation_id,
                                         self.max_operation_id_chars,
                                         allow_empty=False)
            if error:
                return {"ok": False, "reason": error}
        for name, value in (("gc_blob_id", gc_blob_id), ("gc_root_id", gc_root_id)):
            if value is not None:
                error = self._bounded_string(name, value, 256, allow_empty=False)
                if error:
                    return {"ok": False, "reason": error}
        if object_record is not None:
            if not isinstance(object_record, ObjectPlacementRecord):
                return {"ok": False, "reason": "object_record must be ObjectPlacementRecord"}
            if object_record.object_id != obj_id or object_record.size_bytes != size:
                return {"ok": False, "reason": "object record identity/size mismatch"}
        if now is not None:
            if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(float(now)):
                return {"ok": False, "reason": "now must be finite numeric"}
        cap = capacity_bytes if capacity_bytes is not None else self.capacity_bytes
        if isinstance(cap, bool) or not isinstance(cap, int) or cap < 0:
            return {"ok": False, "reason": "capacity_bytes must be a non-negative integer"}

        if item_id is not None and item_id in self.items:
            existing = self.items[item_id]
            if (existing.obj_id != obj_id or existing.size != size
                    or existing.object_record != object_record
                    or existing.reason != reason or existing.owner != owner
                    or existing.tier != tier or existing.ttl_seconds != float(ttl_days) * 86400.0
                    or existing.gc_blob_id != gc_blob_id
                    or existing.gc_root_id != gc_root_id):
                return {"ok": False, "reason": "quarantine item ID reused with different payload"}
            if existing.deleted or existing.restored or existing.gc_handoff_state != "none":
                return {"ok": False, "reason": "quarantine item is no longer transferable"}
            if transfer_operation_id != existing.transfer_operation_id:
                return {"ok": False, "reason": "quarantine transfer operation ID mismatch"}
            return {"ok": True, "item_id": item_id, "idempotent_replay": True}

        if len(self.items) >= self.max_retained_items:
            return {"ok": False, "reason": "MS_E_QUARANTINE_HISTORY_FULL"}
        if self._active_count() >= self.max_active_items:
            return {"ok": False, "reason": "MS_E_QUARANTINE_ITEM_LIMIT"}
        used = self.used_bytes()
        if used + size > cap:
            return {"ok": False, "reason": "MS_E_QUARANTINE_FULL",
                    "capacity_bytes": cap, "used_bytes": used}
        return {"ok": True, "item_id": item_id, "idempotent_replay": False}

    def preflight_transfer_in(self, *, item_id: str, obj_id: str, size: int,
                              reason: str, owner: str, tier: str, ttl_days: int,
                              now: float, object_record: ObjectPlacementRecord,
                              transfer_operation_id: str, gc_blob_id: str,
                              gc_root_id: str) -> dict[str, Any]:
        return self.preflight_quarantine(
            item_id=item_id, obj_id=obj_id, size=size, reason=reason, owner=owner,
            tier=tier, ttl_days=ttl_days, now=now, object_record=object_record,
            transfer_operation_id=transfer_operation_id, gc_blob_id=gc_blob_id,
            gc_root_id=gc_root_id,
        )

    def quarantine(self, *, obj_id: str, size: int, reason: str, owner: str = "",
                   tier: str = "reliable", ttl_days: int = 30, now: Optional[float] = None,
                   capacity_bytes: Optional[int] = None, item_id: str | None = None,
                   object_record: ObjectPlacementRecord | None = None,
                   gc_blob_id: str | None = None, gc_root_id: str | None = None,
                   transfer_operation_id: str | None = None) -> dict[str, Any]:
        now = now if now is not None else time.time()
        item_id = item_id if item_id is not None else f"q-{uuid.uuid4().hex[:8]}"
        preflight = self.preflight_quarantine(
            item_id=item_id, obj_id=obj_id, size=size, reason=reason, owner=owner,
            tier=tier, ttl_days=ttl_days, now=now, capacity_bytes=capacity_bytes,
            object_record=object_record, gc_blob_id=gc_blob_id, gc_root_id=gc_root_id,
            transfer_operation_id=transfer_operation_id,
        )
        if not preflight.get("ok"):
            return preflight
        existing = self.items.get(item_id)
        if existing is not None:
            existing.transfer_operation_id = transfer_operation_id or existing.transfer_operation_id
            return {"ok": True, "item_id": item_id, "expires_at": existing.expires_at,
                    "idempotent_replay": True}
        item = QuarantinedItem(
            item_id=item_id, obj_id=obj_id, owner=owner, reason=reason,
            size=size, tier=tier, quarantined_at=float(now),
            ttl_seconds=float(ttl_days) * 86400.0,
            object_record=object_record, gc_blob_id=gc_blob_id, gc_root_id=gc_root_id,
            transfer_operation_id=transfer_operation_id,
        )
        self.items[item_id] = item
        self._order.append(item_id)
        self._record("quarantine.add", trigger="quarantine", inputs={
            "item_id": item_id, "obj": obj_id, "size": size, "reason": reason,
            "ttl_days": ttl_days, "owner": owner,
        }, from_state="active", to_state="quarantined", result="ok", reversible=True)
        return {"ok": True, "item_id": item_id, "expires_at": item.expires_at}

    def transfer_in(self, *, item_id: str, obj_id: str, size: int, reason: str,
                    owner: str, tier: str, ttl_days: int, now: float,
                    object_record: ObjectPlacementRecord,
                    transfer_operation_id: str, gc_blob_id: str,
                    gc_root_id: str) -> dict[str, Any]:
        """Idempotently activate the reserved-side representation of an object."""
        return self.quarantine(
            item_id=item_id, obj_id=obj_id, size=size, reason=reason, owner=owner,
            tier=tier, ttl_days=ttl_days, now=now, object_record=object_record,
            transfer_operation_id=transfer_operation_id, gc_blob_id=gc_blob_id,
            gc_root_id=gc_root_id,
        )

    def rollback_transfer_in(self, item_id: str,
                             previous: QuarantinedItem | None) -> None:
        """Restore the exact prior item state after a failed U→R transfer."""
        if previous is None:
            self.items.pop(item_id, None)
            if item_id in self._order:
                self._order.remove(item_id)
            return
        self.items[item_id] = replace(previous)
        if item_id not in self._order:
            self._order.append(item_id)

    def transfer_out(self, item_id: str, now: float) -> dict[str, Any]:
        """Mark an active Quarantine item restored after U has been published."""
        return self.restore(item_id, now=now)

    def rollback_transfer_out(self, item_id: str, previous: QuarantinedItem) -> None:
        """Restore an exact active Quarantine state after failed R→U publication."""
        self.items[item_id] = replace(previous)
        if item_id not in self._order:
            self._order.append(item_id)

    def eligible_expired(self, now: Optional[float] = None) -> list[str]:
        now = now if now is not None else time.time()
        return [item_id for item_id in self._order
                if not self.items[item_id].restored and not self.items[item_id].deleted
                and now >= self.items[item_id].expires_at]

    def eligible_expired_batch(self, now: Optional[float] = None,
                               limit: int = 64) -> list[str]:
        """Return a rotating bounded batch; failed handoffs cannot starve later items."""
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            raise ValueError("limit must be a positive integer")
        eligible = set(self.eligible_expired(now))
        if not eligible or not self._order:
            return []
        try:
            start = (self._order.index(self._expiry_cursor) + 1) % len(self._order) if self._expiry_cursor else 0
        except ValueError:
            start = 0
        selected = []
        for offset in range(len(self._order)):
            item_id = self._order[(start + offset) % len(self._order)]
            if item_id in eligible:
                selected.append(item_id)
                if len(selected) >= limit:
                    break
        if selected:
            self._expiry_cursor = selected[-1]
        return selected

    def early_delete_eligible(self, item_id: str, now: Optional[float] = None) -> bool:
        item = self.items.get(item_id)
        if item is None or item.deleted or item.restored or item.delete_requested_at is None:
            return False
        now = now if now is not None else time.time()
        return now >= item.delete_requested_at + 86400.0

    def mark_gc_retained(self, item_id: str, reason: str) -> bool:
        item = self.items.get(item_id)
        if item is None or item.restored or item.deleted:
            return False
        item.gc_handoff_pending = False
        item.gc_handoff_state = "retained_referenced" if reason == "referenced" else "unresolved"
        return True

    def mark_gc_candidate(self, item_id: str, candidate_id: str) -> bool:
        item = self.items.get(item_id)
        if item is None or item.restored or item.deleted:
            return False
        if item.gc_handoff_state not in ("none", "retained_referenced", "unresolved"):
            return False
        item.gc_handoff_pending = False
        item.gc_handoff_state = "candidate"
        item.deleted = True
        self._record("quarantine.gc_handoff", trigger="gc_handoff", inputs={
            "item_id": item_id, "obj": item.obj_id, "size": item.size,
            "candidate_id": candidate_id,
        }, from_state="quarantined", to_state="gc_candidate", result="candidate",
            reversible=False)
        return True

    def preflight_transfer_record(self, *, operation_id: str, size: int,
                                  source: str, target: str,
                                  related_operation_id: str | None = None) -> dict[str, Any]:
        if source not in ("used", "reserved") or target not in ("reserved", "used") or source == target:
            return {"ok": False, "reason": "unsupported Quarantine journal transfer direction"}
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            return {"ok": False, "reason": "journal transfer size must be non-negative integer"}
        if self._bounded_string("operation_id", operation_id,
                                 self.max_operation_id_chars, allow_empty=False):
            return {"ok": False, "reason": "invalid journal operation_id"}
        if related_operation_id is not None and self._bounded_string(
            "related_operation_id", related_operation_id, 256, allow_empty=False
        ):
            return {"ok": False, "reason": "invalid journal related_operation_id"}
        action = f"{source}_to_{target}"
        from_state = "used" if source == "used" else "quarantined"
        to_state = "quarantined" if target == "reserved" else "restored"
        prior = next((event for event in self.operation_journal.events()
                      if event.operation_id == operation_id), None)
        if prior is not None:
            if (prior.action != action or prior.amount != size
                    or prior.from_state != from_state or prior.to_state != to_state
                    or prior.related_operation_id != related_operation_id):
                return {"ok": False, "reason": "quarantine journal operation ID payload conflict"}
            return {"ok": True, "idempotent_replay": True}
        if len(self.operation_journal.events()) >= self.max_journal_records:
            return {"ok": False, "reason": "MS_E_QUARANTINE_JOURNAL_FULL"}
        return {"ok": True, "idempotent_replay": False}

    def record_transfer(self, *, operation_id: str, object_id: str,
                        item_id: str, size: int, source: str, target: str,
                        related_operation_id: str | None = None) -> None:
        preflight = self.preflight_transfer_record(
            operation_id=operation_id, size=size, source=source, target=target,
            related_operation_id=related_operation_id,
        )
        if not preflight.get("ok"):
            raise ValueError(preflight.get("reason", "Quarantine journal capacity rejected"))
        action = f"{source}_to_{target}"
        self.operation_journal.append(
            operation_id, action, size,
            from_state="used" if source == "used" else "quarantined",
            to_state="quarantined" if target == "reserved" else "restored",
            related_operation_id=related_operation_id,
        )

    def _acknowledge_terminal(self, item_id: str) -> bool:
        """Drop terminal item metadata after ResMgr has verified the owner proof."""
        item = self.items.get(item_id)
        if item is None:
            return False
        if not item.restored and not (item.deleted and item.gc_handoff_state == "candidate"):
            return False
        self.items.pop(item_id, None)
        try:
            self._order.remove(item_id)
        except ValueError:
            pass
        if self._expiry_cursor == item_id:
            self._expiry_cursor = None
        return True

    def operation_events(self):
        return self.operation_journal.events()

    def operation_observations(self):
        return self.operation_journal.observations()

    def restore(self, item_id: str, now: Optional[float] = None) -> dict[str, Any]:
        item = self.items.get(item_id)
        if item is None:
            return {"ok": False, "reason": "unknown item"}
        if item.deleted:
            return {"ok": False, "reason": "already deleted"}
        if item.gc_handoff_pending or item.gc_handoff_state == "candidate":
            return {"ok": False, "reason": "GC handoff is not reversible"}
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
                "tier": item.tier, "object_record": item.object_record}

    def expire(self, now: Optional[float] = None) -> list[str]:
        """Return TTL-eligible items; never release R without GC candidate proof."""
        return self.eligible_expired(now)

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
        if item_id not in self.items:
            return {"ok": False, "reason": "unknown item"}
        if not self.early_delete_eligible(item_id, now):
            item = self.items[item_id]
            if item.delete_requested_at is None:
                return {"ok": False, "reason": "not requested"}
            return {"ok": False, "reason": "24h wait not elapsed",
                    "eligible_after": item.delete_requested_at + 86400.0}
        return {"ok": False, "reason": "GC candidate handoff required"}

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
                "gc_handoff_state": it.gc_handoff_state,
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

    def retention_snapshot(self) -> dict[str, int]:
        return {
            "active_items": self._active_count(),
            "max_active_items": self.max_active_items,
            "retained_items": len(self.items),
            "max_retained_items": self.max_retained_items,
            "journal_records": len(self.operation_journal.events()),
            "max_journal_records": self.max_journal_records,
        }

    def _record(self, rule: str, *, trigger: str, inputs: dict[str, Any],
                from_state: str, to_state: str, result: str, reversible: bool) -> None:
        from runtime.resmgr_evidence import append_decision_record
        self.last_decision_append = append_decision_record(
            self.decision_sink, actor="quarantine", rule=rule, trigger=trigger,
            from_state=from_state, to_state=to_state, inputs=inputs,
            result=result, reversible=reversible, policy_id="PO_RESOURCE",
        )