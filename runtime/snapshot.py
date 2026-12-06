"""Snapshots — vol 6 §5.

A snapshot is a set of manifest references, not data copies. Creation is
near-zero cost in bytes but its potential COW cost is deducted from A up
front (enters U), so the capacity face never lies. Restore swaps the
manifest pointer without copying. Retention is automatic except for manual
snapshots (I10).
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional

from runtime.resmgr_contracts import AccountingAction, AccountingCommand, AccountingDomain, AccountingPort


RETENTION_MANUAL = "manual"
RETENTION_AUTO = "auto"
RETENTION_UPDATE = "update"
RETENTION_APP = "app"


@dataclass
class Snapshot:
    snapshot_id: str
    name: str
    manifests: list[str]
    retention: str
    owner: str
    created_at: float
    cost_bytes: int            # potential COW cost deducted from A
    restored_count: int = 0


class SnapshotStore:
    def __init__(self, *, capacity_bytes: int, decisions_path: Any = None,
                 add_used_fn: Optional[Any] = None,
                 remove_used_fn: Optional[Any] = None,
                 accounting_operation_fn: Optional[Any] = None,
                 accounting_port: Optional[AccountingPort] = None) -> None:
        self.capacity_bytes = int(capacity_bytes)
        self.decisions_path = decisions_path
        self.add_used_fn = add_used_fn
        self.remove_used_fn = remove_used_fn
        self.accounting_operation_fn = accounting_operation_fn
        self.accounting_port = accounting_port
        self.snapshots: dict[str, Snapshot] = {}
        self._order: list[str] = []
        self._create_operations: dict[str, tuple[tuple[Any, ...], str]] = {}
        self._deleted_snapshots: set[str] = set()
        from runtime.child_operation_journal import ChildOperationJournal
        self.operation_journal = ChildOperationJournal("snapshot")

    # ---- create ----
    def create(self, *, name: str, manifests: list[str], cost_bytes: int,
               retention: str = RETENTION_MANUAL, owner: str = "",
               now: Optional[float] = None,
               operation_id: Optional[str] = None) -> dict[str, Any]:
        if cost_bytes < 0:
            return {"ok": False, "reason": "negative cost"}
        now = now if now is not None else time.time()
        create_payload = (name, tuple(manifests), int(cost_bytes), retention, owner)
        if operation_id is not None and operation_id in self._create_operations:
            prior_payload, existing_id = self._create_operations[operation_id]
            if prior_payload != create_payload:
                return {"ok": False, "reason": "operation_id reused with different snapshot payload"}
            existing = self.snapshots.get(existing_id)
            if existing is not None:
                return {"ok": True, "snapshot_id": existing_id,
                        "cost_bytes": existing.cost_bytes,
                        "created_at": existing.created_at, "idempotent_replay": True}
            return {"ok": False, "reason": "create operation already completed but snapshot is no longer present",
                    "snapshot_id": existing_id}
        sid = f"snap-{uuid.uuid4().hex[:8]}"
        snap = Snapshot(snapshot_id=sid, name=name, manifests=list(manifests),
                        retention=retention, owner=owner, created_at=now,
                        cost_bytes=int(cost_bytes))
        # A caller may supply operation_id to retry an ambiguous create.
        accounting_id = operation_id or f"snapshot:{sid}:reserve"
        # deduct potential cost up front (enters U)
        if self.accounting_port is not None:
            try:
                result = self.accounting_port.execute(AccountingCommand(
                    operation_id=accounting_id, action=AccountingAction.APPLY_DELTA,
                    amount_bytes=int(cost_bytes), domain=AccountingDomain.SNAPSHOT,
                ))
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "reason": f"snapshot accounting reserve failed: {exc}",
                        "operation_id": accounting_id}
            if not result.ok:
                return {"ok": False, "reason": f"snapshot accounting reserve failed: {result.reason or result.error_code}",
                        "operation_id": accounting_id}
        elif self.accounting_operation_fn is not None:
            try:
                self.accounting_operation_fn(accounting_id, int(cost_bytes))
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "reason": f"snapshot accounting reserve failed: {exc}",
                        "operation_id": accounting_id}
        elif self.add_used_fn is not None:
            try:
                self.add_used_fn(cost_bytes)
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "reason": f"snapshot accounting reserve failed: {exc}"}
        # Publish only after the parent accounting callback succeeds.
        self.operation_journal.append(accounting_id, "delta", int(cost_bytes),
                                      from_state="absent", to_state="snapshot_created")
        self.snapshots[sid] = snap
        self._order.append(sid)
        if operation_id is not None:
            self._create_operations[operation_id] = (create_payload, sid)
        self._record("snapshot.create", trigger="create", inputs={
            "snapshot_id": sid, "name": name, "cost_bytes": cost_bytes,
            "retention": retention, "manifests": len(manifests),
        }, from_state="none", to_state="snapshot", result="created", reversible=True)
        return {"ok": True, "snapshot_id": sid, "cost_bytes": cost_bytes,
                "created_at": now}

    # ---- restore (pointer swap, no copy) ----
    def restore(self, snapshot_id: str, now: Optional[float] = None) -> dict[str, Any]:
        snap = self.snapshots.get(snapshot_id)
        if snap is None:
            return {"ok": False, "reason": "unknown snapshot"}
        snap.restored_count += 1
        self._record("snapshot.restore", trigger="restore", inputs={
            "snapshot_id": snapshot_id, "name": snap.name,
            "manifests": len(snap.manifests),
        }, from_state="current", to_state="restored", result="restored", reversible=True)
        return {"ok": True, "snapshot_id": snapshot_id, "name": snap.name,
                "manifests": list(snap.manifests)}

    # ---- delete ----
    def delete(self, snapshot_id: str) -> dict[str, Any]:
        snap = self.snapshots.get(snapshot_id)
        if snap is None:
            if snapshot_id in self._deleted_snapshots:
                return {"ok": True, "snapshot_id": snapshot_id, "already_deleted": True}
            return {"ok": False, "reason": "unknown snapshot"}
        # manual snapshots: caller confirms; auto can be pruned
        accounting_id = f"snapshot:{snapshot_id}:release"
        if self.accounting_port is not None:
            try:
                result = self.accounting_port.execute(AccountingCommand(
                    operation_id=accounting_id, action=AccountingAction.APPLY_DELTA,
                    amount_bytes=-int(snap.cost_bytes), domain=AccountingDomain.SNAPSHOT,
                ))
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "reason": f"snapshot accounting release failed: {exc}",
                        "operation_id": accounting_id}
            if not result.ok:
                return {"ok": False, "reason": f"snapshot accounting release failed: {result.reason or result.error_code}",
                        "operation_id": accounting_id}
        elif self.accounting_operation_fn is not None:
            try:
                self.accounting_operation_fn(accounting_id, -int(snap.cost_bytes))
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "reason": f"snapshot accounting release failed: {exc}",
                        "operation_id": accounting_id}
        elif self.remove_used_fn is not None:
            try:
                self.remove_used_fn(snap.cost_bytes)
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "reason": f"snapshot accounting release failed: {exc}"}
        # Preserve immutable evidence before the live object is removed.
        self.operation_journal.append(accounting_id, "delta", -int(snap.cost_bytes),
                                      from_state="snapshot", to_state="snapshot_deleted")
        del self.snapshots[snapshot_id]
        self._deleted_snapshots.add(snapshot_id)
        self._order = [s for s in self._order if s != snapshot_id]
        self._record("snapshot.delete", trigger="delete", inputs={
            "snapshot_id": snapshot_id, "name": snap.name, "cost_bytes": snap.cost_bytes,
        }, from_state="snapshot", to_state="deleted", result="deleted", reversible=True)
        return {"ok": True, "snapshot_id": snapshot_id, "freed_cost_bytes": snap.cost_bytes}

    # ---- retention / auto-prune ----
    def prune(self, *, retention: str = RETENTION_AUTO,
              budget_bytes: int, now: Optional[float] = None) -> list[str]:
        """Remove oldest snapshots of given retention until total cost <= budget."""
        now = now if now is not None else time.time()
        candidates = [self.snapshots[sid] for sid in self._order
                      if self.snapshots[sid].retention == retention]
        total = sum(s.cost_bytes for s in candidates)
        removed: list[str] = []
        # oldest first
        for snap in sorted(candidates, key=lambda s: s.created_at):
            if total <= budget_bytes:
                break
            res = self.delete(snap.snapshot_id)
            if res.get("ok"):
                removed.append(snap.snapshot_id)
                total -= snap.cost_bytes
        if removed:
            self._record("snapshot.prune", trigger="prune", inputs={
                "retention": retention, "budget_bytes": budget_bytes,
                "removed": removed,
            }, from_state="over_budget", to_state="pruned", result=f"removed={len(removed)}",
                reversible=False)
        return removed

    def total_cost_bytes(self, retention: Optional[str] = None) -> int:
        snaps = self.snapshots.values()
        if retention is not None:
            snaps = (s for s in snaps if s.retention == retention)
        return sum(s.cost_bytes for s in snaps)

    def list_snapshots(self, retention: Optional[str] = None) -> list[dict[str, Any]]:
        out = []
        for sid in self._order:
            s = self.snapshots[sid]
            if retention is not None and s.retention != retention:
                continue
            out.append({
                "snapshot_id": s.snapshot_id,
                "name": s.name,
                "retention": s.retention,
                "owner": s.owner,
                "manifests": len(s.manifests),
                "cost_bytes": s.cost_bytes,
                "created_at": s.created_at,
                "restored_count": s.restored_count,
            })
        return out

    def get(self, snapshot_id: str) -> Optional[Snapshot]:
        return self.snapshots.get(snapshot_id)

    def operation_events(self):
        return self.operation_journal.events()

    def operation_observations(self):
        return self.operation_journal.observations()

    def _record(self, rule: str, *, trigger: str, inputs: dict[str, Any],
                from_state: str, to_state: str, result: str, reversible: bool) -> None:
        if self.decisions_path is None:
            return
        try:
            from runtime.diag import decision_record
            decision_record(
                self.decisions_path,
                actor="snapshot",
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
