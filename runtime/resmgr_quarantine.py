"""ResMgr-specific Quarantine transfer and GC handoff coordination.

The coordinator creates no lock. Every call is made under the ResMgr-owned
parent RLock; the accounting port and child managers retain their own roles.
"""

from __future__ import annotations

import hashlib
import time
import uuid
from typing import Any

from runtime.capacity_ledger import CapacityLedger
from runtime.gc import GCManager
from runtime.quarantine import QuarantineZone


class ResMgrQuarantineCoordinator:
    def __init__(self, ledger: CapacityLedger, quarantine: QuarantineZone,
                 gc: GCManager, parent_lock: Any, accounting_port: Any,
                 operation_lifecycle: Any) -> None:
        self._ledger = ledger
        self._quarantine = quarantine
        self._gc = gc
        self._parent_lock = parent_lock
        self._accounting_port = accounting_port
        self._operation_lifecycle = operation_lifecycle


    def quarantine_object(self, obj_id: str, reason: str, owner: str = "",
                          ttl_days: int = 30, now: float | None = None,
                          operation_id: str | None = None,
                          item_id: str | None = None) -> dict[str, Any]:
        """Build and execute the authoritative USED→RESERVED facade operation."""
        from runtime.resmgr_contracts import (
            AccountingAction, AccountingCommand, AccountingDomain, CapacityBucket,
        )
        if operation_id is not None and item_id is None:
            item_id = "q-" + hashlib.sha256(operation_id.encode("utf-8")).hexdigest()[:24]
        item_id = item_id or f"q-{uuid.uuid4().hex}"
        operation_id = operation_id or f"quarantine:{item_id}:to-reserved"
        existing_item = self._quarantine.get_snapshot(item_id)
        record = self._ledger.get_object(obj_id)
        if existing_item is not None:
            if existing_item.obj_id != obj_id or existing_item.object_record is None:
                return {"ok": False, "reason": "quarantine item identity/record mismatch"}
            record = existing_item.object_record
        if record is None:
            return {"ok": False, "reason": "unknown object"}
        command = AccountingCommand(
            operation_id=operation_id, action=AccountingAction.TRANSFER,
            amount_bytes=record.size_bytes, domain=AccountingDomain.CAPACITY_TRANSFER,
            source_bucket=CapacityBucket.USED, target_bucket=CapacityBucket.RESERVED,
            object_id=obj_id, quarantine_item_id=item_id, object_record=record,
            transfer_reason=reason, transfer_owner=owner, transfer_ttl_days=ttl_days,
            transfer_now=now,
        )
        preflight = self._quarantine.preflight_transfer_in(
            item_id=item_id, obj_id=obj_id, size=record.size_bytes,
            reason=reason, owner=owner, tier=record.tier, ttl_days=ttl_days,
            now=(now if now is not None else time.time()), object_record=record,
            transfer_operation_id=operation_id, gc_blob_id=obj_id,
            gc_root_id=f"quarantine:{item_id}",
        )
        journal_preflight = self._quarantine.preflight_transfer_record(
            operation_id=operation_id, size=record.size_bytes,
            source="used", target="reserved",
        )
        if not preflight.get("ok") or not journal_preflight.get("ok"):
            reason_text = (preflight.get("reason") if not preflight.get("ok")
                           else journal_preflight.get("reason"))
            return {"ok": False, "reason": reason_text, "operation_id": operation_id,
                    "item_id": item_id}
        result = self._accounting_port.execute(command)
        if not result.ok:
            return {"ok": False, "reason": result.reason or result.error_code.value,
                    "error_code": result.error_code.value, "operation_id": operation_id,
                    "item_id": item_id}
        self._quarantine.record_transfer(
            operation_id=operation_id, object_id=obj_id, item_id=item_id,
            size=record.size_bytes, source="used", target="reserved",
        )
        receipt = result.receipt
        return {"ok": True, "item_id": item_id,
                "expires_at": self._quarantine.get_snapshot(item_id).expires_at,
                "operation_id": operation_id, "receipt": receipt}

    def restore_quarantine(self, item_id: str, now: float | None = None,
                           operation_id: str | None = None) -> dict[str, Any]:
        """Build and execute the authoritative RESERVED→USED facade operation."""
        from runtime.resmgr_contracts import (
            AccountingAction, AccountingCommand, AccountingDomain, CapacityBucket,
        )
        item = self._quarantine.get_snapshot(item_id)
        if item is None:
            return {"ok": False, "reason": "unknown item"}
        if item.object_record is None:
            return {"ok": False, "reason": "quarantine item lacks exact object record"}
        operation_id = operation_id or f"quarantine:{item_id}:to-used"
        prior_restore = self._operation_lifecycle.get(operation_id)
        if self._ledger.has_object(item.obj_id) and prior_restore is None:
            return {"ok": False, "reason": "object already registered"}
        command = AccountingCommand(
            operation_id=operation_id, action=AccountingAction.TRANSFER,
            amount_bytes=item.object_record.size_bytes, domain=AccountingDomain.CAPACITY_TRANSFER,
            source_bucket=CapacityBucket.RESERVED, target_bucket=CapacityBucket.USED,
            object_id=item.obj_id, quarantine_item_id=item_id,
            object_record=item.object_record, related_operation_id=item.transfer_operation_id,
            transfer_now=now,
        )
        journal_preflight = self._quarantine.preflight_transfer_record(
            operation_id=operation_id, size=item.object_record.size_bytes,
            source="reserved", target="used",
            related_operation_id=item.transfer_operation_id,
        )
        if not journal_preflight.get("ok"):
            return {"ok": False, "reason": journal_preflight.get("reason"),
                    "operation_id": operation_id}
        result = self._accounting_port.execute(command)
        if not result.ok:
            return {"ok": False, "reason": result.reason or result.error_code.value,
                    "error_code": result.error_code.value, "operation_id": operation_id}
        self._quarantine.record_transfer(
            operation_id=operation_id, object_id=item.obj_id, item_id=item_id,
            size=item.object_record.size_bytes, source="reserved", target="used",
            related_operation_id=item.transfer_operation_id,
        )
        return {"ok": True, "item_id": item_id, "obj": item.obj_id,
                "size": item.size, "tier": item.tier, "object_record": item.object_record,
                "operation_id": operation_id, "receipt": result.receipt}

    def apply_transfer(self, command) -> None:
        """Apply/resolve one typed U↔R transfer using detached owner evidence.

        The caller holds the single ResMgr RLock. Child methods own no lock.
        Effect-then-raise is resolved only when both owners expose the exact
        expected state; otherwise the operation remains APPLYING/fail-closed.
        """
        from runtime.resmgr_contracts import CapacityBucket

        record = command.object_record
        assert record is not None
        item_id = command.quarantine_item_id
        assert item_id is not None
        source, target = command.source_bucket, command.target_bucket
        if source is CapacityBucket.USED and target is CapacityBucket.RESERVED:
            previous = self._quarantine.get_snapshot(item_id)
            preflight = self._quarantine.preflight_transfer_in(
                item_id=item_id, obj_id=record.object_id, size=record.size_bytes,
                reason=command.transfer_reason, owner=command.transfer_owner,
                tier=record.tier, ttl_days=command.transfer_ttl_days,
                now=(command.transfer_now if command.transfer_now is not None else time.time()),
                object_record=record, transfer_operation_id=command.operation_id,
                gc_blob_id=record.object_id, gc_root_id=f"quarantine:{item_id}",
            )
            if not preflight.get("ok"):
                raise RuntimeError(preflight.get("reason", "Quarantine admission rejected"))
            previous = self._quarantine.get_snapshot(item_id)
            if previous is not None and (
                previous.obj_id != record.object_id or previous.object_record != record
                or previous.transfer_operation_id != command.operation_id
            ):
                raise ValueError("quarantine item ID conflicts with transfer payload")

            blob_id = record.object_id
            quarantine_root = f"quarantine:{item_id}"
            object_root = f"resmgr-object:{record.object_id}"
            prior_blob = self._gc.blob_snapshot(blob_id)
            try:
                registration = self._gc.register_quarantine_blob(
                    blob_id=blob_id, size=record.size_bytes
                )
            except Exception:
                observed_blob = self._gc.blob_snapshot(blob_id)
                if (prior_blob is None and observed_blob is not None
                        and observed_blob["size"] == record.size_bytes
                        and not observed_blob["candidate"]):
                    registration = {"ok": True, "created": True}
                else:
                    raise
            if not registration.get("ok"):
                raise RuntimeError(registration.get("reason", "GC blob registration failed"))
            blob_created = bool(registration.get("created"))
            prior_quarantine_owned = bool(registration.get("prior_quarantine_owned", False))
            prior_reclaim_authorized = bool(registration.get("prior_reclaim_authorized", False))
            object_root_created = False
            quarantine_root_created = False
            object_root_removed = False

            try:
                object_roots = self._gc.root_snapshot(object_root)
                if object_roots is None:
                    try:
                        added = self._gc.add_root(object_root, [blob_id])
                        if not added.get("ok"):
                            raise RuntimeError(added.get("reason", "object root registration failed"))
                        object_root_created = True
                    except Exception:
                        if self._gc.root_snapshot(object_root) == (blob_id,):
                            object_root_created = True
                        else:
                            raise
                elif tuple(object_roots) != (blob_id,):
                    raise RuntimeError("object root payload mismatch")

                quarantine_roots = self._gc.root_snapshot(quarantine_root)
                if quarantine_roots is None:
                    try:
                        added = self._gc.add_root(quarantine_root, [blob_id])
                        if not added.get("ok"):
                            raise RuntimeError(added.get("reason", "Quarantine root registration failed"))
                        quarantine_root_created = True
                    except Exception:
                        if self._gc.root_snapshot(quarantine_root) == (blob_id,):
                            quarantine_root_created = True
                        else:
                            raise
                elif tuple(quarantine_roots) != (blob_id,):
                    raise RuntimeError("Quarantine root payload mismatch")

                # Transfer the GC ownership root from U to Quarantine. The new
                # Quarantine root is already published, so removing the U root
                # cannot make this blob unreachable.
                if self._gc.root_snapshot(object_root) is not None:
                    try:
                        removed = self._gc.remove_root(object_root)
                        if not removed.get("ok") and self._gc.root_snapshot(object_root) is not None:
                            raise RuntimeError("could not transfer object GC root to Quarantine")
                    except Exception:
                        if self._gc.root_snapshot(object_root) is not None:
                            raise
                    object_root_removed = self._gc.root_snapshot(object_root) is None

                item = self._quarantine.get_snapshot(item_id)
                if item is None:
                    try:
                        result = self._quarantine.transfer_in(
                            item_id=item_id, obj_id=record.object_id, size=record.size_bytes,
                            reason=command.transfer_reason, owner=command.transfer_owner,
                            tier=record.tier, ttl_days=command.transfer_ttl_days,
                            now=(command.transfer_now if command.transfer_now is not None else time.time()),
                            object_record=record, transfer_operation_id=command.operation_id,
                            gc_blob_id=blob_id, gc_root_id=quarantine_root,
                        )
                        if not result.get("ok"):
                            raise RuntimeError(result.get("reason", "Quarantine publication failed"))
                    except Exception:
                        observed = self._quarantine.get_snapshot(item_id)
                        if (observed is None or observed.obj_id != record.object_id
                                or observed.object_record != record
                                or observed.transfer_operation_id != command.operation_id):
                            raise
                        # Child effect happened before its response failed.

                item = self._quarantine.get_snapshot(item_id)
                if (item is None or item.deleted or item.restored
                        or item.object_record != record or item.gc_blob_id != blob_id
                        or item.gc_root_id != quarantine_root):
                    raise RuntimeError("Quarantine publication outcome is unresolved")

                current = self._ledger.get_object(record.object_id)
                if current == record:
                    try:
                        moved = self._ledger.transfer_object_to_reserved(record)
                        if not moved and self._ledger.get_object(record.object_id) is not None:
                            raise RuntimeError("USED→RESERVED ledger transfer was not applied")
                    except Exception:
                        if self._ledger.get_object(record.object_id) is not None:
                            self._quarantine.rollback_transfer_in(item_id, previous)
                            raise
                        # Ledger effect happened before its response failed.
                elif current is not None:
                    raise RuntimeError("USED object record differs from transfer payload")
                if self._ledger.has_object(record.object_id):
                    raise RuntimeError("USED→RESERVED transfer remains unresolved")
                return
            except Exception:
                # Restore the object GC root before removing a newly-created
                # Quarantine root. This preserves reachability during rollback.
                if object_root_removed and self._gc.root_snapshot(object_root) is None:
                    self._gc.add_root(object_root, [blob_id])
                if previous is None or self._quarantine.get_snapshot(item_id) is None:
                    self._gc.rollback_quarantine_registration(
                        blob_id=blob_id, root_id=quarantine_root,
                        root_created=quarantine_root_created, blob_created=blob_created,
                        prior_quarantine_owned=prior_quarantine_owned,
                        prior_reclaim_authorized=prior_reclaim_authorized,
                    )
                raise

        if source is CapacityBucket.RESERVED and target is CapacityBucket.USED:
            item = self._quarantine.get_snapshot(item_id)
            if item is None or item.object_record != record:
                raise RuntimeError("Quarantine item or exact object record is missing")
            if item.transfer_operation_id is None:
                raise RuntimeError("original U→R transfer identity is missing")
            if command.related_operation_id != item.transfer_operation_id:
                raise ValueError("restore must link to the exact original transfer operation")
            blob_id = item.gc_blob_id
            quarantine_root = item.gc_root_id
            if not blob_id or not quarantine_root:
                raise RuntimeError("Quarantine GC ownership evidence is missing")
            blob = self._gc.blob_snapshot(blob_id)
            if blob is None or blob["size"] != record.size_bytes or blob["candidate"]:
                raise RuntimeError("GC blob is missing, mismatched, or already a candidate")
            if self._gc.root_snapshot(quarantine_root) != (blob_id,):
                raise RuntimeError("Quarantine GC root evidence is missing or mismatched")

            object_root = f"resmgr-object:{record.object_id}"
            object_root_created = False
            object_roots = self._gc.root_snapshot(object_root)
            if object_roots is None:
                try:
                    added = self._gc.add_root(object_root, [blob_id])
                    if not added.get("ok"):
                        raise RuntimeError(added.get("reason", "object GC root publication failed"))
                    object_root_created = True
                except Exception:
                    if self._gc.root_snapshot(object_root) == (blob_id,):
                        object_root_created = True
                    else:
                        raise
            elif tuple(object_roots) != (blob_id,):
                raise RuntimeError("object GC root payload mismatch")

            previous = item
            current = self._ledger.get_object(record.object_id)
            if current is not None and current != record:
                if object_root_created:
                    self._gc.remove_root(object_root)
                raise RuntimeError("object ID is occupied by a different placement record")
            if current is None:
                try:
                    moved = self._ledger.transfer_object_to_used(record)
                    if not moved and self._ledger.get_object(record.object_id) != record:
                        raise RuntimeError("RESERVED→USED ledger transfer failed")
                except Exception:
                    if self._ledger.get_object(record.object_id) != record:
                        if object_root_created:
                            self._gc.remove_root(object_root)
                        raise
                    # Ledger effect happened before its response failed.

            try:
                if not item.restored:
                    result = self._quarantine.transfer_out(
                        item_id, command.transfer_now if command.transfer_now is not None else time.time()
                    )
                    if not result.get("ok"):
                        raise RuntimeError(result.get("reason", "Quarantine restore failed"))
            except Exception:
                observed = self._quarantine.get_snapshot(item_id)
                if observed is None or not observed.restored:
                    if self._ledger.get_object(record.object_id) == record:
                        if not self._ledger.transfer_object_to_reserved(record):
                            raise RuntimeError("restore failed and ledger rollback is unresolved")
                    if object_root_created:
                        self._gc.remove_root(object_root)
                    raise
                # Child effect happened before its response failed.

            try:
                removed = self._gc.remove_root(quarantine_root)
                if not removed.get("ok") and self._gc.root_snapshot(quarantine_root) is not None:
                    raise RuntimeError("Quarantine GC root removal failed")
            except Exception:
                if self._gc.root_snapshot(quarantine_root) is not None:
                    self._quarantine.rollback_transfer_out(item_id, previous)
                    if self._ledger.get_object(record.object_id) == record:
                        self._ledger.transfer_object_to_reserved(record)
                    if object_root_created:
                        self._gc.remove_root(object_root)
                    raise
                # Root removal effect happened before its response failed.
            if not self._gc.complete_quarantine_restore(blob_id):
                raise RuntimeError("GC ownership could not be transferred back to the object")
            return
        raise ValueError("unsupported Quarantine transfer direction")

    def handoff_item(self, item_id: str) -> bool:
        """Release R only after GC authorizes and publishes the final-root candidate."""
        item = self._quarantine.get_snapshot(item_id)
        if item is None or item.restored or item.deleted:
            return False
        blob_id, root_id = item.gc_blob_id, item.gc_root_id
        if not blob_id or not root_id:
            self._quarantine.mark_gc_retained(item_id, "unknown")
            return False
        blob = self._gc.blob_snapshot(blob_id)
        if blob is None or blob["size"] != item.size or not blob["quarantine_owned"]:
            self._quarantine.mark_gc_retained(item_id, "unknown")
            return False
        if blob["candidate"]:
            if blob["candidate_ready"]:
                return self._quarantine.mark_gc_candidate(item_id, blob_id)
            self._quarantine.mark_gc_retained(item_id, "unknown")
            return False
        root = self._gc.root_snapshot(root_id)
        if root is None or blob_id not in root or root_id not in blob["roots"]:
            self._quarantine.mark_gc_retained(item_id, "unknown")
            return False
        other_roots = set(blob["roots"]) - {root_id}
        if other_roots:
            self._quarantine.mark_gc_retained(item_id, "referenced")
            return False
        try:
            handoff = self._gc.release_quarantine_root(root_id=root_id, blob_id=blob_id)
        except Exception:
            after = self._gc.blob_snapshot(blob_id)
            if (after is not None and after["candidate_ready"]
                    and self._gc.root_snapshot(root_id) is None):
                return self._quarantine.mark_gc_candidate(item_id, blob_id)
            self._quarantine.mark_gc_retained(item_id, "unknown")
            return False
        if handoff.get("state") == "candidate":
            after = self._gc.blob_snapshot(blob_id)
            if after is not None and after["candidate_ready"]:
                return self._quarantine.mark_gc_candidate(item_id, blob_id)
            self._quarantine.mark_gc_retained(item_id, "unknown")
            return False
        if handoff.get("state") == "referenced":
            self._quarantine.mark_gc_retained(item_id, "referenced")
            return False
        self._quarantine.mark_gc_retained(item_id, "unknown")
        return False

    def expire_items(self, now: float | None = None) -> list[str]:
        """Run one bounded TTL handoff batch under the caller's parent lock."""
        eligible = self._quarantine.eligible_expired_batch(now, limit=64)
        return [item_id for item_id in eligible if self.handoff_item(item_id)]

    def early_delete_item(self, item_id: str, now: float | None = None) -> dict[str, Any]:
        """Apply the legacy 24-hour early-delete protocol and GC handoff."""
        if not self._quarantine.early_delete_eligible(item_id, now):
            return self._quarantine.early_delete(item_id, now)
        handed_off = self.handoff_item(item_id)
        if handed_off:
            return {"ok": True, "item_id": item_id, "gc_candidate": True}
        item = self._quarantine.get_snapshot(item_id)
        reason = ("still referenced" if item is not None
                  and item.gc_handoff_state == "retained_referenced"
                  else "GC handoff unresolved; item retained")
        return {"ok": False, "reason": reason, "item_id": item_id}

    def acknowledge_terminal(self, item_id: str) -> bool:
        """Release retained item metadata only after GC ownership proof."""
        item = self._quarantine.get_snapshot(item_id)
        if item is None or not item.gc_blob_id or not item.gc_root_id:
            return False
        blob = self._gc.blob_snapshot(item.gc_blob_id)
        if item.restored:
            if blob is None or blob["size"] != item.size:
                return False
            object_root = f"resmgr-object:{item.obj_id}"
            if (blob["quarantine_owned"] or blob["candidate"]
                    or self._gc.root_snapshot(item.gc_root_id) is not None
                    or self._gc.root_snapshot(object_root) != (item.gc_blob_id,)):
                return False
        elif item.deleted and item.gc_handoff_state == "candidate":
            if self._gc.root_snapshot(item.gc_root_id) is not None:
                return False
            if blob is not None:
                if blob["size"] != item.size or not blob["candidate_ready"]:
                    return False
            else:
                collected = any(
                    event.action == "collect" and event.from_state == "candidate"
                    and event.to_state == "physically_collected"
                    and event.amount == item.size
                    and event.operation_id.startswith(f"gc:{item.gc_blob_id}:collect:")
                    for event in self._gc.operation_events()
                )
                if not collected:
                    return False
        else:
            return False
        return self._quarantine._acknowledge_terminal(item_id)

