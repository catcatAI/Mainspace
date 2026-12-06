"""Background scrub — vol 6 §8.1.

Verifies blob checksums in the background, rate-limited, prioritising
DURABLE and long-unread blobs. On mismatch: repair from a replica if one
exists (mark the bad extent, yellow event); otherwise isolate the blob and
raise a red-level signal. No hardware; verification is in-process.
"""

from __future__ import annotations

import hashlib
import time
import uuid
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Callable, Optional


@dataclass
class ScrubBlob:
    blob_id: str
    data: bytes
    expected_hash: str
    tier: str = "capacity"
    durable: bool = False
    last_read: float = 0.0
    replicas: list[str] = field(default_factory=list)   # replica blob ids
    quarantined: bool = False
    verified_ok: Optional[bool] = None
    last_scrubbed: Optional[float] = None


@dataclass(frozen=True)
class RepairProposal:
    """Immutable staged replacement; applying it is owned by Scrubber."""

    source_replica_id: str
    data: bytes
    expected_hash: str

    def __post_init__(self) -> None:
        if not isinstance(self.source_replica_id, str) or not self.source_replica_id:
            raise ValueError("source_replica_id is required")
        if not isinstance(self.data, bytes):
            raise TypeError("repair proposal data must be bytes")
        actual = hashlib.sha256(self.data).hexdigest()
        if self.expected_hash != actual:
            raise ValueError("repair proposal hash does not match data")


class Scrubber:
    def __init__(self, *, decisions_path: Any = None,
                 rate_per_tick: int = 4,
                 now_fn: Optional[Callable[[], float]] = None,
                 repair_fn: Optional[Callable[[str, str], bool]] = None,
                 repair_stage_fn: Optional[Callable[[ScrubBlob, ScrubBlob], Optional[RepairProposal]]] = None,
                 isolate_fn: Optional[Callable[[str], None]] = None,
                 signal_fn: Optional[Callable[[str, str, int], None]] = None) -> None:
        self.decisions_path = decisions_path
        self.rate_per_tick = max(1, int(rate_per_tick))
        self.now_fn = now_fn or time.time
        self.repair_fn = repair_fn
        self.repair_stage_fn = repair_stage_fn
        self.isolate_fn = isolate_fn
        self.signal_fn = signal_fn
        self.blobs: dict[str, ScrubBlob] = {}
        self._order: list[str] = []
        self._cursor: int = 0
        self._versions: dict[str, int] = {}
        self._inflight: set[str] = set()
        self.stats: dict[str, int] = {
            "scrubbed": 0, "ok": 0, "mismatch": 0, "repaired": 0,
            "isolated": 0,
        }

    def register(self, *, blob_id: str, data: bytes, tier: str = "capacity",
                 durable: bool = False, last_read: float = 0.0,
                 replicas: Optional[list[str]] = None,
                 expected_hash: Optional[str] = None) -> dict[str, Any]:
        if blob_id in self.blobs:
            return {"ok": False, "reason": "already registered"}
        h = expected_hash if expected_hash is not None else hashlib.sha256(data).hexdigest()
        b = ScrubBlob(blob_id=blob_id, data=data, expected_hash=h, tier=tier,
                      durable=durable, last_read=last_read,
                      replicas=list(replicas or []))
        self.blobs[blob_id] = b
        self._order.append(blob_id)
        self._versions[blob_id] = self._versions.get(blob_id, 0) + 1
        return {"ok": True, "blob_id": blob_id, "hash": h}

    def unregister(self, blob_id: str) -> bool:
        if blob_id in self.blobs:
            del self.blobs[blob_id]
            self._versions[blob_id] = self._versions.get(blob_id, 0) + 1
            self._inflight.discard(blob_id)
            self._order = [b for b in self._order if b != blob_id]
            return True
        return False

    def _priority_key(self, b: ScrubBlob) -> tuple[int, float]:
        # DURABLE first (0), then by last_read asc (long-unread first)
        durable_rank = 0 if b.durable else 1
        return (durable_rank, b.last_read)

    def tick(self, now: Optional[float] = None, *, coordination_lock: Any = None) -> list[dict[str, Any]]:
        """Run one bounded scrub batch.

        When called by ResMgr, ``coordination_lock`` is its RLock and is held
        exactly once on entry. External repair/isolation/signal callbacks run
        with that lock released. Each result is committed only if the blob
        generation still matches the captured token.
        """
        now = now if now is not None else self.now_fn()
        results: list[dict[str, Any]] = []
        candidates = [self.blobs[bid] for bid in self._order
                      if bid in self.blobs and not self.blobs[bid].quarantined
                      and bid not in self._inflight]
        candidates.sort(key=self._priority_key)
        for current in candidates[:self.rate_per_tick]:
            bid = current.blob_id
            token = self._versions.get(bid, 0)
            snapshot = deepcopy(current)
            self._inflight.add(bid)
            actual = hashlib.sha256(snapshot.data).hexdigest()
            if actual == snapshot.expected_hash:
                self._inflight.discard(bid)
                live = self.blobs.get(bid)
                if live is None or self._versions.get(bid, 0) != token:
                    results.append({"blob_id": bid, "result": "stale"})
                    continue
                self.stats["scrubbed"] += 1
                self.stats["ok"] += 1
                live.verified_ok = True
                live.last_scrubbed = now
                self._versions[bid] = token + 1
                self._record("scrub.verify", trigger="scrub", inputs={
                    "blob_id": bid, "tier": snapshot.tier, "durable": snapshot.durable,
                }, from_state="stored", to_state="verified", result="ok", reversible=True)
                results.append({"blob_id": bid, "result": "ok"})
                continue

            # Stage a pure immutable repair proposal outside the parent lock.
            # Applying bytes is deferred until generation validation succeeds.
            repaired = False
            staged_proposal: Optional[RepairProposal] = None
            staged_replica_token: Optional[int] = None
            if snapshot.replicas:
                for rep in snapshot.replicas:
                    if self.repair_stage_fn is not None:
                        replica_live = self.blobs.get(rep)
                        replica_token = self._versions.get(rep, 0)
                        replica_snapshot = deepcopy(replica_live) if replica_live is not None else None
                        if replica_snapshot is None:
                            continue
                        if coordination_lock is not None:
                            coordination_lock.release()
                        try:
                            try:
                                staged_proposal = self.repair_stage_fn(deepcopy(snapshot), replica_snapshot)
                                repaired = (
                                    isinstance(staged_proposal, RepairProposal)
                                    and staged_proposal.source_replica_id == rep
                                    and staged_proposal.data == replica_snapshot.data
                                    and staged_proposal.expected_hash == replica_snapshot.expected_hash
                                )
                                if repaired:
                                    staged_replica_token = replica_token
                                else:
                                    staged_proposal = None
                            except Exception:  # noqa: BLE001
                                staged_proposal = None
                                repaired = False
                        finally:
                            if coordination_lock is not None:
                                coordination_lock.acquire()
                        if repaired:
                            break
                    elif self.repair_fn is not None:
                        # Legacy callback compatibility. Its external side
                        # effects cannot be rolled back if the token goes stale.
                        if coordination_lock is not None:
                            coordination_lock.release()
                        try:
                            try:
                                repaired = bool(self.repair_fn(bid, rep))
                            except Exception:  # noqa: BLE001
                                repaired = False
                        finally:
                            if coordination_lock is not None:
                                coordination_lock.acquire()
                        if repaired:
                            break
                    else:
                        replica = self.blobs.get(rep)
                        if replica is not None and hashlib.sha256(replica.data).hexdigest() == replica.expected_hash:
                            repaired = True
                            staged_proposal = RepairProposal(
                                source_replica_id=rep, data=bytes(replica.data),
                                expected_hash=replica.expected_hash,
                            )
                            staged_replica_token = self._versions.get(rep, 0)
                            break
            live = self.blobs.get(bid)
            valid = live is not None and self._versions.get(bid, 0) == token and bid in self._inflight
            if valid and staged_proposal is not None:
                source_live = self.blobs.get(staged_proposal.source_replica_id)
                valid = (source_live is not None and staged_replica_token is not None
                         and self._versions.get(staged_proposal.source_replica_id, 0) == staged_replica_token)
            self._inflight.discard(bid)
            if not valid:
                results.append({"blob_id": bid, "result": "stale"})
                continue
            self.stats["scrubbed"] += 1
            self.stats["mismatch"] += 1
            live.verified_ok = False
            if repaired:
                if staged_proposal is not None:
                    live.data = staged_proposal.data
                    live.expected_hash = staged_proposal.expected_hash
                live.verified_ok = True
                live.last_scrubbed = now
                self.stats["repaired"] += 1
                self._versions[bid] = token + 1
                outcome = "repaired"
                self._record("scrub.repair", trigger="scrub", inputs={
                    "blob_id": bid, "replicas": snapshot.replicas,
                }, from_state="corrupt", to_state="repaired", result="repaired", reversible=True)
            else:
                live.quarantined = True
                self.stats["isolated"] += 1
                self._versions[bid] = token + 1
                outcome = "isolated"
                self._record("scrub.isolate", trigger="scrub", inputs={
                    "blob_id": bid, "durable": snapshot.durable, "tier": snapshot.tier,
                }, from_state="corrupt", to_state="isolated", result="isolated", reversible=False)

            # Notifications are post-commit side effects and never execute
            # under the ResMgr lock. Their failure does not roll back state.
            notifications = []
            if outcome == "isolated" and self.isolate_fn is not None:
                notifications.append((self.isolate_fn, (bid,)))
            if self.signal_fn is not None:
                notifications.append((self.signal_fn, ("scrub", outcome, 1 if outcome == "repaired" else 2)))
            if coordination_lock is not None:
                coordination_lock.release()
            try:
                for callback, args in notifications:
                    try:
                        callback(*args)
                    except Exception:  # noqa: BLE001
                        pass
            finally:
                if coordination_lock is not None:
                    coordination_lock.acquire()
            results.append({"blob_id": bid, "result": outcome})
        return results

    def scrub_all(self, max_ticks: int = 100000) -> dict[str, int]:
        # run until all non-quarantined blobs scrubbed at least once
        seen: set[str] = set()
        for _ in range(max_ticks):
            active = [bid for bid in self._order if not self.blobs[bid].quarantined]
            if not active:
                break
            # check if all scrubbed
            if all(self.blobs[bid].last_scrubbed is not None for bid in active):
                break
            self.tick()
        return dict(self.stats)

    def has_pending_initial_scrub(self) -> bool:
        """Whether any non-quarantined blob still needs its first scrub."""
        return any(not blob.quarantined and blob.last_scrubbed is None
                   for blob in self.blobs.values())

    def status(self) -> dict[str, Any]:
        return {
            "total_blobs": len(self.blobs),
            "quarantined": sum(1 for b in self.blobs.values() if b.quarantined),
            "verified_ok": sum(1 for b in self.blobs.values() if b.verified_ok is True),
            "verified_bad": sum(1 for b in self.blobs.values() if b.verified_ok is False),
            "unscrubbed": sum(1 for b in self.blobs.values() if b.last_scrubbed is None),
            "stats": dict(self.stats),
            "rate_per_tick": self.rate_per_tick,
        }

    def _record(self, rule: str, *, trigger: str, inputs: dict[str, Any],
                from_state: str, to_state: str, result: str, reversible: bool) -> None:
        if self.decisions_path is None:
            return
        try:
            from runtime.diag import decision_record
            decision_record(
                self.decisions_path,
                actor="scrub",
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
