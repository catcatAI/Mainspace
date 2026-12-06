"""GC mark-sweep — vol 6 §10.

Roots (current + retained generations + snapshots + quarantine) → mark
reachable blobs → sweep unreachable into candidates (capacity is credited
immediately, because the space is already committable) → collect only after
a 7-day delay (physical free). Capacity face and physical recycle are
deliberately decoupled.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional

from runtime.resmgr_contracts import AccountingAction, AccountingCommand, AccountingDomain, AccountingPort


GC_DELAY_SECONDS = 7 * 86400.0


@dataclass
class GCBlob:
    blob_id: str
    size: int
    roots: set[str] = field(default_factory=set)
    accounted: bool = True
    quarantine_owned: bool = False
    reclaim_authorized: bool = False


@dataclass
class GCCandidate:
    blob_id: str
    size: int
    candidate_at: float
    accounting_released: bool = True


class GCManager:
    def __init__(self, *, capacity_bytes: int, decisions_path: Any = None,
                 delay_seconds: float = GC_DELAY_SECONDS,
                 add_used_fn: Optional[Any] = None,
                 remove_used_fn: Optional[Any] = None,
                 now_fn: Optional[Any] = None,
                 accounting_operation_fn: Optional[Any] = None,
                 accounting_port: Optional[AccountingPort] = None,
                 decision_sink: Any = None) -> None:
        from runtime.resmgr_evidence import JsonlDecisionSink
        self.capacity_bytes = int(capacity_bytes)
        self.decisions_path = decisions_path
        self.decision_sink = decision_sink or JsonlDecisionSink(decisions_path)
        self.delay_seconds = float(delay_seconds)
        self.add_used_fn = add_used_fn
        self.remove_used_fn = remove_used_fn
        self.accounting_operation_fn = accounting_operation_fn
        self.accounting_port = accounting_port
        self.now_fn = now_fn or (lambda: time.time())
        self.blobs: dict[str, GCBlob] = {}
        self.roots: dict[str, set[str]] = {}   # root_id -> set of blob_ids
        self.candidates: dict[str, GCCandidate] = {}
        self._reachable: set[str] = set()
        self.stats = {"marked": 0, "swept": 0, "collected": 0, "freed_bytes": 0}
        from runtime.child_operation_journal import ChildOperationJournal
        self.operation_journal = ChildOperationJournal("gc")

    # ---- blob registry ----
    def register_blob(self, *, blob_id: str, size: int) -> dict[str, Any]:
        if blob_id in self.blobs:
            existing = self.blobs[blob_id]
            if blob_id in self.candidates:
                return {"ok": False, "reason": "blob is already a reclaim candidate"}
            if existing.size == int(size):
                return {"ok": True, "blob_id": blob_id, "size": existing.size,
                        "idempotent_replay": True}
            return {"ok": False, "reason": "blob_id reused with different size"}
        if size < 0:
            return {"ok": False, "reason": "negative size"}
        if self.accounting_port is not None:
            try:
                result = self.accounting_port.execute(AccountingCommand(
                    operation_id=f"gc:{blob_id}:reserve", action=AccountingAction.APPLY_DELTA,
                    amount_bytes=int(size), domain=AccountingDomain.GC,
                ))
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "reason": f"GC accounting reserve failed: {exc}"}
            if not result.ok:
                return {"ok": False, "reason": f"GC accounting reserve failed: {result.reason or result.error_code}"}
        elif self.accounting_operation_fn is not None:
            try:
                self.accounting_operation_fn(f"gc:{blob_id}:reserve", int(size))
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "reason": f"GC accounting reserve failed: {exc}"}
        elif self.add_used_fn is not None:
            try:
                self.add_used_fn(size)
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "reason": f"GC accounting reserve failed: {exc}"}
        self.operation_journal.append(f"gc:{blob_id}:reserve", "delta", int(size),
                                      from_state="absent", to_state="blob_reserved")
        # Publish the blob only after parent accounting accepts its cost.
        existing_roots = {root_id for root_id, bids in self.roots.items()
                          if blob_id in bids}
        self.blobs[blob_id] = GCBlob(blob_id=blob_id, size=int(size),
                                     roots=existing_roots)
        return {"ok": True, "blob_id": blob_id, "size": size}

    def register_quarantine_blob(self, *, blob_id: str, size: int) -> dict[str, Any]:
        """Register a reference-tracked blob whose capacity remains owned by R.

        New quarantine blobs are deliberately not charged to GC/U a second
        time. Existing GC blobs keep their original accounting ownership.
        """
        if not isinstance(blob_id, str) or not blob_id or isinstance(size, bool) or not isinstance(size, int) or size < 0:
            return {"ok": False, "reason": "invalid quarantine blob identity/size"}
        existing = self.blobs.get(blob_id)
        if existing is not None:
            if existing.size != size:
                return {"ok": False, "reason": "GC blob size mismatch"}
            if blob_id in self.candidates:
                return {"ok": False, "reason": "GC blob is already a reclaim candidate"}
            prior_quarantine_owned = existing.quarantine_owned
            prior_reclaim_authorized = existing.reclaim_authorized
            existing.quarantine_owned = True
            existing.reclaim_authorized = False
            return {"ok": True, "blob_id": blob_id, "size": size,
                    "created": False, "accounted": existing.accounted,
                    "prior_quarantine_owned": prior_quarantine_owned,
                    "prior_reclaim_authorized": prior_reclaim_authorized}
        existing_roots = {root_id for root_id, bids in self.roots.items()
                          if blob_id in bids}
        self.blobs[blob_id] = GCBlob(blob_id=blob_id, size=size,
                                     roots=existing_roots, accounted=False,
                                     quarantine_owned=True)
        return {"ok": True, "blob_id": blob_id, "size": size,
                "created": True, "accounted": False,
                "prior_quarantine_owned": False, "prior_reclaim_authorized": False}

    def blob_snapshot(self, blob_id: str) -> dict[str, Any] | None:
        blob = self.blobs.get(blob_id)
        if blob is None:
            return None
        candidate = self.candidates.get(blob_id)
        return {"blob_id": blob.blob_id, "size": blob.size,
                "roots": tuple(sorted(blob.roots)), "accounted": blob.accounted,
                "quarantine_owned": blob.quarantine_owned,
                "reclaim_authorized": blob.reclaim_authorized,
                "candidate": candidate is not None,
                "candidate_ready": candidate is not None and candidate.accounting_released}

    def root_snapshot(self, root_id: str) -> tuple[str, ...] | None:
        roots = self.roots.get(root_id)
        return None if roots is None else tuple(sorted(roots))

    def rollback_quarantine_registration(self, *, blob_id: str, root_id: str,
                                         root_created: bool, blob_created: bool,
                                         prior_quarantine_owned: bool = False,
                                         prior_reclaim_authorized: bool = False) -> None:
        """Undo only registrations created by a failed U→R publication."""
        if root_created and root_id in self.roots:
            self.roots.pop(root_id, None)
            for blob in self.blobs.values():
                blob.roots.discard(root_id)
        blob = self.blobs.get(blob_id)
        if blob_created:
            if (blob is not None and not blob.accounted and not blob.roots
                    and blob_id not in self.candidates):
                self.blobs.pop(blob_id, None)
        elif blob is not None:
            blob.quarantine_owned = prior_quarantine_owned
            blob.reclaim_authorized = prior_reclaim_authorized

    def release_quarantine_root(self, *, root_id: str, blob_id: str) -> dict[str, Any]:
        """Authorize reclaim only when this is the final known reference root."""
        blob = self.blobs.get(blob_id)
        roots = self.roots.get(root_id)
        if blob is None or roots is None or blob_id not in roots:
            return {"ok": False, "state": "unresolved", "reason": "Quarantine root/blob missing"}
        if not blob.quarantine_owned:
            return {"ok": False, "state": "unresolved", "reason": "blob is not Quarantine-owned"}
        other_roots = set(blob.roots) - {root_id}
        if other_roots:
            return {"ok": True, "state": "referenced", "roots": tuple(sorted(other_roots))}
        blob.reclaim_authorized = True
        try:
            removed = self.remove_root(root_id)
            if not removed.get("ok") and root_id in self.roots:
                blob.reclaim_authorized = False
                return {"ok": False, "state": "unresolved", "reason": "root removal failed"}
        except Exception:
            if root_id in self.roots:
                blob.reclaim_authorized = False
                raise
        candidate = self.candidates.get(blob_id)
        if candidate is not None and candidate.accounting_released and root_id not in self.roots:
            return {"ok": True, "state": "candidate", "candidate_id": blob_id}
        if root_id not in self.roots and candidate is not None:
            return {"ok": False, "state": "unresolved",
                    "reason": "candidate accounting outcome is unresolved"}
        if root_id not in self.roots:
            # No candidate means the accounting/sweep stage did not complete.
            # Re-establish the root before returning an unresolved result.
            blob.reclaim_authorized = False
            self.add_root(root_id, [blob_id])
        else:
            blob.reclaim_authorized = False
        return {"ok": False, "state": "unresolved", "reason": "GC candidate not published"}

    def complete_quarantine_restore(self, blob_id: str) -> bool:
        blob = self.blobs.get(blob_id)
        if blob is None or blob_id in self.candidates:
            return False
        blob.quarantine_owned = False
        blob.reclaim_authorized = False
        return True

    def unregister_blob(self, blob_id: str) -> bool:
        # only for blobs never tracked; prefer sweep+collect
        if blob_id in self.blobs:
            b = self.blobs[blob_id]
            candidate = self.candidates.get(blob_id)
            if candidate is not None and not candidate.accounting_released:
                return False
            already_credited = candidate is not None
            if not already_credited and b.accounted and self.accounting_port is not None:
                try:
                    result = self.accounting_port.execute(AccountingCommand(
                        operation_id=f"gc:{blob_id}:release", action=AccountingAction.APPLY_DELTA,
                        amount_bytes=-int(b.size), domain=AccountingDomain.GC,
                    ))
                except Exception:  # noqa: BLE001
                    return False
                if not result.ok:
                    return False
            elif not already_credited and b.accounted and self.accounting_operation_fn is not None:
                try:
                    self.accounting_operation_fn(f"gc:{blob_id}:release", -int(b.size))
                except Exception:  # noqa: BLE001
                    return False
            elif not already_credited and b.accounted and self.remove_used_fn is not None:
                try:
                    self.remove_used_fn(b.size)
                except Exception:  # noqa: BLE001
                    return False
            if not already_credited and b.accounted:
                self.operation_journal.append(f"gc:{blob_id}:release", "delta", -int(b.size),
                                              from_state="blob_tracked", to_state="blob_unregistered")
            del self.blobs[blob_id]
            self.candidates.pop(blob_id, None)
            return True
        return False

    # ---- roots ----
    def add_root(self, root_id: str, blob_ids: Optional[list[str]] = None) -> dict[str, Any]:
        if root_id in self.roots:
            return {"ok": False, "reason": "root already exists"}
        requested = set(blob_ids or [])
        if any(bid in self.candidates for bid in requested):
            return {"ok": False, "reason": "cannot root a reclaim candidate"}
        self.roots[root_id] = requested
        # track blob->root membership
        for bid in self.roots[root_id]:
            if bid in self.blobs:
                self.blobs[bid].roots.add(root_id)
        self._record("gc.add_root", trigger="add_root", inputs={
            "root_id": root_id, "blobs": list(self.roots[root_id]),
        }, from_state="none", to_state="root", result="added", reversible=True)
        return {"ok": True, "root_id": root_id}

    def remove_root(self, root_id: str) -> dict[str, Any]:
        if root_id not in self.roots:
            return {"ok": False, "reason": "unknown root"}
        del self.roots[root_id]
        for b in self.blobs.values():
            b.roots.discard(root_id)
        # mark + sweep
        swept = self.sweep()
        self._record("gc.remove_root", trigger="remove_root", inputs={
            "root_id": root_id, "swept": swept,
        }, from_state="root", to_state="removed", result=f"swept={len(swept)}",
            reversible=True)
        return {"ok": True, "root_id": root_id, "swept": swept}

    def add_blob_to_root(self, root_id: str, blob_id: str) -> dict[str, Any]:
        if root_id not in self.roots:
            return {"ok": False, "reason": "unknown root"}
        if blob_id not in self.blobs:
            return {"ok": False, "reason": "unknown blob"}
        if blob_id in self.candidates:
            return {"ok": False, "reason": "cannot root a reclaim candidate"}
        self.roots[root_id].add(blob_id)
        self.blobs[blob_id].roots.add(root_id)
        return {"ok": True}

    def remove_blob_from_root(self, root_id: str, blob_id: str) -> dict[str, Any]:
        if root_id not in self.roots:
            return {"ok": False, "reason": "unknown root"}
        self.roots[root_id].discard(blob_id)
        if blob_id in self.blobs:
            self.blobs[blob_id].roots.discard(root_id)
        swept = self.sweep()
        return {"ok": True, "swept": swept}

    # ---- mark ----
    def mark(self) -> set[str]:
        reachable: set[str] = set()
        # roots directly reference blobs; (no transitive edges in this model,
        # but we keep a visited set for future extension)
        stack = list(self._root_blobs())
        visited: set[str] = set()
        while stack:
            bid = stack.pop()
            if bid in visited:
                continue
            visited.add(bid)
            if bid in self.blobs:
                reachable.add(bid)
        self._reachable = reachable
        self.stats["marked"] = len(reachable)
        self._record("gc.mark", trigger="mark", inputs={
            "reachable": len(reachable), "total_blobs": len(self.blobs),
        }, from_state="all", to_state="marked", result=f"reachable={len(reachable)}",
            reversible=True)
        return set(reachable)

    def _root_blobs(self) -> set[str]:
        out: set[str] = set()
        for bids in self.roots.values():
            out |= bids
        return out

    # ---- sweep ----
    def sweep(self) -> list[str]:
        self.mark()
        newly_swept: list[str] = []
        now = self.now_fn()
        for bid, blob in list(self.blobs.items()):
            if bid in self._reachable:
                continue
            if blob.quarantine_owned and not blob.reclaim_authorized:
                continue
            if bid in self.candidates:
                continue

            # Publish a candidate before any accounting release. If the
            # accounting response is ambiguous, the candidate remains pending
            # and callers must keep Quarantine R charged.
            candidate = GCCandidate(blob_id=bid, size=blob.size,
                                    candidate_at=now,
                                    accounting_released=not blob.accounted)
            self.candidates[bid] = candidate
            if blob.accounted:
                try:
                    if self.accounting_port is not None:
                        result = self.accounting_port.execute(AccountingCommand(
                            operation_id=f"gc:{bid}:release", action=AccountingAction.APPLY_DELTA,
                            amount_bytes=-int(blob.size), domain=AccountingDomain.GC,
                        ))
                        if not result.ok:
                            continue
                    elif self.accounting_operation_fn is not None:
                        self.accounting_operation_fn(f"gc:{bid}:release", -int(blob.size))
                    elif self.remove_used_fn is not None:
                        self.remove_used_fn(blob.size)
                    self.operation_journal.append(f"gc:{bid}:release", "delta", -int(blob.size),
                                                  from_state="blob_tracked", to_state="reclaim_candidate")
                    candidate.accounting_released = True
                except Exception:  # noqa: BLE001 — retain pending candidate; never re-run ambiguous release
                    continue
            newly_swept.append(bid)
            self.stats["swept"] += 1
            self._record("gc.sweep", trigger="sweep", inputs={
                "blob_id": bid, "size": blob.size,
                "accounting_released": candidate.accounting_released,
            }, from_state="reachable", to_state="candidate", result="swept",
                reversible=False)
        return newly_swept

    # ---- collect ----
    def collect(self, now: Optional[float] = None) -> list[str]:
        now = now if now is not None else self.now_fn()
        collected: list[str] = []
        for bid, cand in list(self.candidates.items()):
            if cand.accounting_released and now >= cand.candidate_at + self.delay_seconds:
                # Physical collection is a separate historical lifecycle event;
                # it does not alter the earlier capacity-accounting operation.
                self.operation_journal.append(f"gc:{bid}:collect:{int(cand.candidate_at)}", "collect",
                                              int(cand.size), from_state="candidate",
                                              to_state="physically_collected")
                if bid in self.blobs:
                    del self.blobs[bid]
                del self.candidates[bid]
                collected.append(bid)
                self.stats["collected"] += 1
                self.stats["freed_bytes"] += cand.size
                self._record("gc.collect", trigger="collect", inputs={
                    "blob_id": bid, "size": cand.size, "delayed_days": self.delay_seconds / 86400.0,
                }, from_state="candidate", to_state="freed", result="collected",
                    reversible=False)
        return collected

    def collect_all_ready(self, now: Optional[float] = None) -> list[str]:
        return self.collect(now=now)

    # ---- status ----
    def status(self) -> dict[str, Any]:
        return {
            "total_blobs": len(self.blobs),
            "roots": len(self.roots),
            "reachable": len(self._reachable),
            "candidates": len(self.candidates),
            "candidate_bytes": sum(c.size for c in self.candidates.values()),
            "tracked_bytes": sum(b.size for b in self.blobs.values()),
            "delay_days": self.delay_seconds / 86400.0,
            "stats": dict(self.stats),
        }

    def list_candidates(self) -> list[dict[str, Any]]:
        out = []
        for bid, c in self.candidates.items():
            out.append({"blob_id": bid, "size": c.size, "candidate_at": c.candidate_at,
                        "collectible_at": c.candidate_at + self.delay_seconds,
                        "accounting_released": c.accounting_released})
        return out

    def operation_events(self):
        return self.operation_journal.events()

    def operation_observations(self):
        return self.operation_journal.observations()

    def _record(self, rule: str, *, trigger: str, inputs: dict[str, Any],
                from_state: str, to_state: str, result: str, reversible: bool) -> None:
        from runtime.resmgr_evidence import append_decision_record
        self.last_decision_append = append_decision_record(
            self.decision_sink, actor="gc", rule=rule, trigger=trigger,
            from_state=from_state, to_state=to_state, inputs=inputs,
            result=result, reversible=reversible, policy_id="PO_RESOURCE",
        )