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


class Scrubber:
    def __init__(self, *, decisions_path: Any = None,
                 rate_per_tick: int = 4,
                 now_fn: Optional[Callable[[], float]] = None,
                 repair_fn: Optional[Callable[[str, str], bool]] = None,
                 isolate_fn: Optional[Callable[[str], None]] = None,
                 signal_fn: Optional[Callable[[str, str, int], None]] = None) -> None:
        self.decisions_path = decisions_path
        self.rate_per_tick = max(1, int(rate_per_tick))
        self.now_fn = now_fn or time.time
        self.repair_fn = repair_fn
        self.isolate_fn = isolate_fn
        self.signal_fn = signal_fn
        self.blobs: dict[str, ScrubBlob] = {}
        self._order: list[str] = []
        self._cursor: int = 0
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
        return {"ok": True, "blob_id": blob_id, "hash": h}

    def unregister(self, blob_id: str) -> bool:
        if blob_id in self.blobs:
            del self.blobs[blob_id]
            self._order = [b for b in self._order if b != blob_id]
            return True
        return False

    def _priority_key(self, b: ScrubBlob) -> tuple[int, float]:
        # DURABLE first (0), then by last_read asc (long-unread first)
        durable_rank = 0 if b.durable else 1
        return (durable_rank, b.last_read)

    def tick(self, now: Optional[float] = None) -> list[dict[str, Any]]:
        now = now if now is not None else self.now_fn()
        results: list[dict[str, Any]] = []
        # pick next batch by priority among not-yet-scrubbed-this-round
        candidates = [self.blobs[bid] for bid in self._order
                      if not self.blobs[bid].quarantined]
        # sort by priority
        candidates.sort(key=self._priority_key)
        # rotate cursor for fairness across ticks
        batch = candidates[:self.rate_per_tick]
        for b in batch:
            r = self._scrub_one(b, now)
            results.append(r)
        return results

    def _scrub_one(self, b: ScrubBlob, now: float) -> dict[str, Any]:
        self.stats["scrubbed"] += 1
        actual = hashlib.sha256(b.data).hexdigest()
        if actual == b.expected_hash:
            b.verified_ok = True
            b.last_scrubbed = now
            self.stats["ok"] += 1
            self._record("scrub.verify", trigger="scrub", inputs={
                "blob_id": b.blob_id, "tier": b.tier, "durable": b.durable,
            }, from_state="stored", to_state="verified", result="ok", reversible=True)
            return {"blob_id": b.blob_id, "result": "ok"}
        # mismatch
        self.stats["mismatch"] += 1
        b.verified_ok = False
        # try repair from replica
        repaired = False
        if b.replicas:
            for rep in b.replicas:
                if self.repair_fn is not None:
                    try:
                        if self.repair_fn(b.blob_id, rep):
                            repaired = True
                            break
                    except Exception:  # noqa: BLE001
                        repaired = False
                else:
                    # default: repair succeeds if replica registered & hash matches
                    rep_blob = self.blobs.get(rep)
                    if rep_blob is not None and hashlib.sha256(rep_blob.data).hexdigest() == rep_blob.expected_hash:
                        b.data = bytes(rep_blob.data)
                        b.expected_hash = rep_blob.expected_hash
                        repaired = True
                        break
        if repaired:
            self.stats["repaired"] += 1
            b.verified_ok = True
            b.last_scrubbed = now
            if self.signal_fn is not None:
                try:
                    self.signal_fn("scrub", "repaired", 1)
                except Exception:  # noqa: BLE001
                    pass
            self._record("scrub.repair", trigger="scrub", inputs={
                "blob_id": b.blob_id, "replicas": b.replicas,
            }, from_state="corrupt", to_state="repaired", result="repaired", reversible=True)
            return {"blob_id": b.blob_id, "result": "repaired"}
        # no replica -> isolate (quarantine) + red signal
        b.quarantined = True
        self.stats["isolated"] += 1
        if self.isolate_fn is not None:
            try:
                self.isolate_fn(b.blob_id)
            except Exception:  # noqa: BLE001
                pass
        if self.signal_fn is not None:
            try:
                self.signal_fn("scrub", "isolated", 2)
            except Exception:  # noqa: BLE001
                pass
        self._record("scrub.isolate", trigger="scrub", inputs={
            "blob_id": b.blob_id, "durable": b.durable, "tier": b.tier,
        }, from_state="corrupt", to_state="isolated", result="isolated", reversible=False)
        return {"blob_id": b.blob_id, "result": "isolated"}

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
