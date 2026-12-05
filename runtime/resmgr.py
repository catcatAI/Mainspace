"""Resource manager: software-level capacity/health accounting (Phase 2 skeleton).

Implements the capacity face (vol 5) in software only:
  - Capacity conservation: C = U + R + P + X + free_raw ; A = C - U - R - P
  - Decision records (I12) appended to decisions.jsonl
  - Three-state health lamp (max severity, not average)
  - Freeze / override escape hatches

No system state is modified. Hardware signals are read-only inputs.
"""

from __future__ import annotations

import json
from dataclasses import replace
import os
import time
from pathlib import Path
from typing import Any

try:
    import psutil
    _PSUTIL = True
except ImportError:  # pragma: no cover
    psutil = None  # type: ignore[assignment]
    _PSUTIL = False

from runtime.diag import decision_record
from runtime.migration import MigrationScheduler, MigrationJob
from runtime.quarantine import QuarantineZone
from runtime.update import UpdateManager
from runtime.snapshot import SnapshotStore
from runtime.scrub import Scrubber
from runtime.gc import GCManager
from runtime.keyrotation import KeyRotationManager, KeyedObject
from runtime.events import EventManager, EventType

EIGHT_GIB = 8 * 1024 ** 3
R_MIN_RATIO = 0.03
R_CAP_RATIO = 0.12

INTENT_TIER = {
    "DURABLE": "reliable",
    "LATENCY": "fast",
    "DISCARDABLE": "cheap",
    "BULK": "slow",
}


def _resmgr_locked(method):
    """Serialize ResMgr ledger and child-manager transitions with a reentrant lock."""
    def wrapped(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    wrapped.__name__ = method.__name__
    wrapped.__doc__ = method.__doc__
    return wrapped


class ResMgr:
    def __init__(self, root: Path | None = None, raw_capacity_bytes: int | None = None,
                 migration_scheduler: MigrationScheduler | None = None) -> None:
        import threading
        self._lock = threading.RLock()
        self.root = Path(root) if root is not None else None
        self._decisions_path = (self.root / "decisions.jsonl") if self.root is not None else None

        if raw_capacity_bytes is not None:
            self._raw_capacity = int(raw_capacity_bytes)
        elif _PSUTIL:
            try:
                self._raw_capacity = int(psutil.disk_usage("/").total)
            except OSError:
                self._raw_capacity = int(psutil.virtual_memory().total)
        else:
            self._raw_capacity = 0

        # ledger: obj_id -> {size, regenerable, intent, tier}
        self._objects: dict[str, dict[str, Any]] = {}
        self._inflight: int = 0  # P: in-flight commitments
        self._freeze: bool = False
        self._overrides: dict[str, dict[str, Any]] = {}  # obj_id -> {tier, expires_at}
        self._signals: dict[str, int] = {}  # component/signal -> severity 0/1/2
        self._isolation_bytes: int = 0
        self._swap_persistent_bytes: int = 0
        self.migration_scheduler = migration_scheduler if migration_scheduler is not None else MigrationScheduler(
            decisions_path=self._decisions_path)
        self._recyclable: list[str] = []
        self._committed_update_bytes: int = 0
        self._snapshot_bytes: int = 0
        self._gc_bytes: int = 0
        from runtime.quarantine import QuarantineZone
        self.quarantine = QuarantineZone(
            capacity_bytes=QuarantineZone.default_cap(self._raw_capacity),
            decisions_path=self._decisions_path)
        def _reserve(sz: int) -> None:
            r = self.reserve(sz)
            if not r.get("ok"):
                raise RuntimeError(r.get("reason", "reserve failed"))
        def _release(sz: int) -> None:
            result = self.release_reservation(sz)
            if not result.get("ok"):
                raise RuntimeError(result.get("reason", "reservation release failed"))
        self.update_manager = UpdateManager(
            decisions_path=self._decisions_path,
            reserve_fn=_reserve,
            release_fn=_release,
            commit_fn=lambda sz: self._commit_update_bytes(sz),
            rollback_commit_fn=lambda sz: self._rollback_update_bytes(sz),
        )
        self.snapshot_store = SnapshotStore(
            capacity_bytes=self._raw_capacity,
            decisions_path=self._decisions_path,
            add_used_fn=lambda sz: self._add_snapshot_bytes(sz),
            remove_used_fn=lambda sz: self._remove_snapshot_bytes(sz),
        )
        self.scrubber = Scrubber(
            decisions_path=self._decisions_path,
            rate_per_tick=4,
            signal_fn=self.report_signal,
        )
        self.gc = GCManager(
            capacity_bytes=self._raw_capacity,
            decisions_path=self._decisions_path,
            add_used_fn=lambda sz: self._add_gc_bytes(sz),
            remove_used_fn=lambda sz: self._remove_gc_bytes(sz),
        )
        self.key_rotation = KeyRotationManager(
            decisions_path=self._decisions_path,
        )
        _events_path = (self.root / "events.jsonl") if self.root is not None else None
        self.events = EventManager(
            decisions_path=self._decisions_path,
            events_path=_events_path,
        )

    # ------------------------------------------------------------------ #
    # capacity primitives
    # ------------------------------------------------------------------ #
    @_resmgr_locked
    def raw_capacity(self) -> int:
        return self._raw_capacity

    @_resmgr_locked
    def set_raw_capacity(self, c: int) -> None:
        self._raw_capacity = int(c)
        self._record("resmgr.capacity.set_raw", trigger="set_raw_capacity",
                     inputs={"raw_capacity_bytes": self._raw_capacity},
                     from_state="n/a", to_state="n/a", result="ok", reversible=True)

    @_resmgr_locked
    def _reserved_system(self) -> int:
        c = self._raw_capacity
        if c >= EIGHT_GIB:
            base = max(EIGHT_GIB, int(R_MIN_RATIO * c))
        else:
            base = int(R_MIN_RATIO * c)
        total = base + self._isolation_bytes + self._swap_persistent_bytes + self.quarantine.used_bytes()
        # never exceed raw capacity
        if total > c:
            total = c
        return total

    @_resmgr_locked
    def used_bytes(self) -> int:
        return (sum(o["size"] for o in self._objects.values() if not o["regenerable"])
                + self._committed_update_bytes + self._snapshot_bytes + self._gc_bytes)

    @_resmgr_locked
    def has_object(self, obj_id: str) -> bool:
        """Return whether an object is currently present in the resource ledger."""
        return obj_id in self._objects

    @_resmgr_locked
    def regenerable_bytes(self) -> int:
        return sum(o["size"] for o in self._objects.values() if o["regenerable"])

    @_resmgr_locked
    def reserved_bytes(self) -> int:
        return self._reserved_system()

    @_resmgr_locked
    def inflight_bytes(self) -> int:
        return self._inflight

    @_resmgr_locked
    def free_raw_bytes(self) -> int:
        c = self._raw_capacity
        u = self.used_bytes()
        r = self.reserved_bytes()
        p = self.inflight_bytes()
        x = self.regenerable_bytes()
        free = c - u - r - p - x
        return free if free >= 0 else 0

    @_resmgr_locked
    def available_bytes(self) -> int:
        # A = C - U - R - P  (X deliberately excluded)
        a = self._raw_capacity - self.used_bytes() - self.reserved_bytes() - self.inflight_bytes()
        return a if a >= 0 else 0

    @_resmgr_locked
    def account(self) -> dict[str, Any]:
        c = self._raw_capacity
        u = self.used_bytes()
        r = self.reserved_bytes()
        p = self.inflight_bytes()
        x = self.regenerable_bytes()
        free = self.free_raw_bytes()
        a = self.available_bytes()
        lhs = u + r + p + x + free
        conservation_ok = (lhs == c) and (a == c - u - r - p)
        return {
            "raw_capacity_bytes": c,
            "used_bytes": u,            # U
            "reserved_bytes": r,        # R
            "inflight_bytes": p,        # P
            "regenerable_bytes": x,     # X
            "free_raw_bytes": free,
            "available_bytes": a,       # A
            "conservation_ok": conservation_ok,
            "frozen": self._freeze,
        }

    @_resmgr_locked
    def capacity(self) -> dict[str, Any]:
        # backward-compatible shape + new fields
        acct = self.account()
        base: dict[str, Any] = {
            "available_bytes": acct["available_bytes"],
            "used_bytes": acct["used_bytes"],
            "reserved_bytes": acct["reserved_bytes"],
            "raw_capacity_bytes": acct["raw_capacity_bytes"],
            "status": "ok" if acct["conservation_ok"] else "inconsistent",
            "note": "software-level accounting (vol5 capacity face)",
        }
        if _PSUTIL:
            try:
                vm = psutil.virtual_memory()
                base["mem_total_bytes"] = vm.total
                base["mem_available_bytes"] = vm.available
            except Exception:  # noqa: BLE001
                pass
            try:
                du = psutil.disk_usage("/")
                base["disk_total_bytes"] = du.total
                base["disk_used_bytes"] = du.used
                base["disk_free_bytes"] = du.free
            except OSError:
                pass
        base.update({
            "inflight_bytes": acct["inflight_bytes"],
            "regenerable_bytes": acct["regenerable_bytes"],
            "free_raw_bytes": acct["free_raw_bytes"],
            "conservation_ok": acct["conservation_ok"],
            "frozen": acct["frozen"],
        })
        if not _PSUTIL:
            base.setdefault("note", "psutil unavailable")
        return base

    @_resmgr_locked
    def verify_conservation(self) -> bool:
        return bool(self.account()["conservation_ok"])

    # ------------------------------------------------------------------ #
    # verbs
    # ------------------------------------------------------------------ #
    @_resmgr_locked
    def _record(self, rule: str, *, trigger: str, inputs: dict[str, Any],
                from_state: str, to_state: str, result: str, reversible: bool,
                actor: str = "resmgr") -> str | None:
        if self._decisions_path is None:
            return None
        return decision_record(
            self._decisions_path,
            actor=actor,
            rule=rule,
            trigger=trigger,
            from_state=from_state,
            to_state=to_state,
            inputs=inputs,
            result=result,
            reversible=reversible,
            policy_id="PO_RESOURCE",
        )

    @_resmgr_locked
    def place(self, obj_id: str, intent: str, size: int, **hints: Any) -> dict[str, Any]:
        intent = intent.upper()
        if intent not in INTENT_TIER:
            return {"ok": False, "reason": f"unknown intent: {intent}"}
        if size < 0:
            return {"ok": False, "reason": "negative size"}
        # Optional placement-rule mode (vol 6 §3.3) when hints are supplied.
        use_placement = bool(hints)
        if use_placement:
            from runtime.placement import classify, PlacementInput
            pi = PlacementInput(
                intent=intent,
                size=size,
                is_metadata=bool(hints.get("is_metadata", False)),
                regenerable=bool(hints.get("regenerable", intent == "DISCARDABLE")),
                access_30d=int(hints.get("access_30d", 0)),
                sequential_ratio=float(hints.get("sequential_ratio", 0.0)),
                durability=int(hints.get("durability", 1)),
                has_fast_redundancy=bool(hints.get("has_fast_redundancy", False)),
                fast_space_available=bool(hints.get("fast_space_available", True)),
            )
            decision = classify(pi)
            regenerable = pi.regenerable
            tier = decision.tier
            placement_rule = decision.rule
        else:
            regenerable = (intent == "DISCARDABLE")
            tier = INTENT_TIER[intent]
            placement_rule = None
        # capacity check against A (conservative)
        if size > self.available_bytes():
            self._record("resmgr.place", trigger="place", inputs={
                "obj": obj_id, "intent": intent, "size": size,
                "available_bytes": self.available_bytes(),
            }, from_state="none", to_state="none",
                result="MS_E_NOSPACE", reversible=True)
            return {"ok": False, "reason": "MS_E_NOSPACE", "tier": None}
        if obj_id in self._objects:
            return {"ok": False, "reason": "object already registered"}
        obj_rec = {
            "size": int(size),
            "regenerable": regenerable,
            "intent": intent,
            "tier": tier,
        }
        if placement_rule is not None:
            obj_rec["placement_rule"] = placement_rule
        self._objects[obj_id] = obj_rec
        place_inputs = {
            "obj": obj_id, "intent": intent, "size": size,
            "regenerable": regenerable, "tier": tier,
            "available_before": self.available_bytes() + size,
        }
        if placement_rule is not None:
            place_inputs["placement_rule"] = placement_rule
        self._record("resmgr.place", trigger="place", inputs=place_inputs,
                     from_state="unplaced", to_state=tier, result="placed", reversible=True)
        result = {"ok": True, "obj": obj_id, "tier": tier, "regenerable": regenerable}
        if placement_rule is not None:
            result["placement_rule"] = placement_rule
        return result

    @_resmgr_locked
    def migrate(self, obj_id: str, to_tier: str) -> dict[str, Any]:
        if obj_id not in self._objects:
            return {"ok": False, "reason": "unknown object"}
        o = self._objects[obj_id]
        from_tier = o["tier"]
        o["tier"] = to_tier
        self._record("resmgr.migrate", trigger="migrate", inputs={
            "obj": obj_id, "from": from_tier, "to": to_tier, "size": o["size"],
        }, from_state=from_tier, to_state=to_tier, result="migrated", reversible=True)
        return {"ok": True, "obj": obj_id, "from": from_tier, "to": to_tier}

    @_resmgr_locked
    def schedule_migration(self, obj_id: str, to_tier: str, data: bytes, **kw: Any) -> dict[str, Any]:
        """Schedule a background migration job (vol 6 §3.4). Returns job_id.

        The object's tier is NOT changed until the job commits. The scheduler
        runs via tick_migrations().
        """
        if "copier" in kw:
            return {"ok": False, "reason": "custom copier is not supported through ResMgr; use the bounded built-in copy path"}
        if obj_id not in self._objects:
            return {"ok": False, "reason": "unknown object"}
        o = self._objects[obj_id]
        from_tier = o["tier"]
        job = self.migration_scheduler.create_job(
            obj_id=obj_id, from_tier=from_tier, to_tier=to_tier, data=data, **kw)
        # on_commit updates tier + records; on_rollback leaves tier unchanged
        def _on_commit(j: MigrationJob) -> None:
            if obj_id in self._objects:
                self._objects[obj_id]["tier"] = to_tier
            self._record("resmgr.migrate", trigger="migrate_commit", inputs={
                "job_id": j.job_id, "obj": obj_id, "from": from_tier, "to": to_tier,
                "bytes": j.total_bytes,
            }, from_state=from_tier, to_state=to_tier, result="committed", reversible=True)
        def _on_rollback(j: MigrationJob) -> None:
            self._record("resmgr.migrate", trigger="migrate_rollback", inputs={
                "job_id": j.job_id, "obj": obj_id, "from": from_tier, "to": to_tier,
                "reason": j.error,
            }, from_state=from_tier, to_state=from_tier, result="rolled_back", reversible=True)
        job.on_commit = _on_commit
        job.on_rollback = _on_rollback
        self._record("resmgr.migrate", trigger="migrate_schedule", inputs={
            "job_id": job.job_id, "obj": obj_id, "from": from_tier, "to": to_tier,
            "bytes": len(data),
        }, from_state=from_tier, to_state=to_tier, result="scheduled", reversible=True)
        return {"ok": True, "job_id": job.job_id, "from": from_tier, "to": to_tier}

    @_resmgr_locked
    def tick_migrations(self, now: float | None = None) -> list[str]:
        return self.migration_scheduler.tick(now)

    @_resmgr_locked
    def migration_status(self, job_id: str) -> dict[str, Any]:
        return self.migration_scheduler.status(job_id)

    @_resmgr_locked
    def run_migration(self, job_id: str, max_ticks: int = 100000) -> str:
        return self.migration_scheduler.run_to_completion(job_id, max_ticks).value

    @_resmgr_locked
    def pause_migration(self, job_id: str) -> bool:
        return self.migration_scheduler.pause(job_id)

    @_resmgr_locked
    def resume_migration(self, job_id: str) -> bool:
        return self.migration_scheduler.resume(job_id)

    @_resmgr_locked
    def cancel_migration(self, job_id: str) -> bool:
        return self.migration_scheduler.cancel(job_id)

    @_resmgr_locked
    def pause_all_migrations(self, reason: str = "") -> None:
        self.migration_scheduler.pause_all(reason)

    @_resmgr_locked
    def resume_all_migrations(self) -> None:
        self.migration_scheduler.resume_all()

    @_resmgr_locked
    def gc_migrations(self, now: float | None = None) -> list[str]:
        return self.migration_scheduler.gc_recyclable(now)

    @_resmgr_locked
    def reclaim(self, obj_ids: list[str], urgency: str = "normal") -> dict[str, Any]:
        freed = 0
        reclaimed: list[str] = []
        skipped: list[str] = []
        for oid in obj_ids:
            o = self._objects.get(oid)
            if o is None:
                skipped.append(oid)
                continue
            if not o["regenerable"]:
                # I10: never delete non-regenerable
                skipped.append(oid)
                continue
            size = o["size"]
            del self._objects[oid]
            freed += size
            reclaimed.append(oid)
        self._record("resmgr.reclaim", trigger="reclaim", inputs={
            "obj_ids": obj_ids, "urgency": urgency, "freed_bytes": freed,
            "reclaimed": reclaimed, "skipped": skipped,
        }, from_state="placed", to_state="reclaimed", result=f"freed={freed}",
            reversible=True)
        return {"ok": True, "freed_bytes": freed, "reclaimed": reclaimed, "skipped": skipped}

    @_resmgr_locked
    def reserve(self, size: int, ttl: int = 0, actor: str = "main") -> dict[str, Any]:
        if size < 0:
            return {"ok": False, "reason": "negative size"}
        if self._freeze:
            self._record("resmgr.reserve", trigger="reserve", inputs={
                "size": size, "ttl": ttl, "actor": actor, "frozen": True,
            }, from_state="frozen", to_state="frozen", result="MS_E_NOSPACE",
                reversible=True)
            return {"ok": False, "reason": "MS_E_NOSPACE", "frozen": True}
        # R cap check: reserved (system R) must not exceed 12% of C
        r = self.reserved_bytes()
        if r > int(R_CAP_RATIO * self._raw_capacity) and self._raw_capacity > 0:
            self._record("resmgr.reserve", trigger="reserve", inputs={
                "size": size, "ttl": ttl, "actor": actor,
                "reserved_bytes": r, "cap_ratio": R_CAP_RATIO,
            }, from_state="over_cap", to_state="over_cap", result="MS_E_NOSPACE",
                reversible=True)
            return {"ok": False, "reason": "MS_E_NOSPACE", "over_reserved_cap": True}
        if size > self.available_bytes():
            self._record("resmgr.reserve", trigger="reserve", inputs={
                "size": size, "ttl": ttl, "actor": actor,
                "available_bytes": self.available_bytes(),
            }, from_state="insufficient", to_state="insufficient",
                result="MS_E_NOSPACE", reversible=True)
            return {"ok": False, "reason": "MS_E_NOSPACE"}
        self._inflight += int(size)
        self._record("resmgr.reserve", trigger="reserve", inputs={
            "size": size, "ttl": ttl, "actor": actor,
            "inflight_after": self._inflight,
        }, from_state="available", to_state="committed", result="ok", reversible=True)
        return {"ok": True, "size": size, "ttl": ttl, "inflight_after": self._inflight}

    @_resmgr_locked
    def release_reservation(self, size: int) -> dict[str, Any]:
        if size < 0:
            return {"ok": False, "reason": "negative size"}
        amount = int(size)
        if amount > self._inflight:
            self._record("resmgr.release_reservation", trigger="release", inputs={
                "size": amount, "inflight_before": self._inflight,
            }, from_state="committed", to_state="committed",
                result="MS_E_RESERVATION_UNDERFLOW", reversible=True)
            return {"ok": False, "reason": "MS_E_RESERVATION_UNDERFLOW",
                    "inflight_bytes": self._inflight}
        self._inflight -= amount
        self._record("resmgr.release_reservation", trigger="release", inputs={
            "size": amount, "inflight_after": self._inflight,
        }, from_state="committed", to_state="available", result="ok", reversible=True)
        return {"ok": True, "inflight_after": self._inflight}

    @_resmgr_locked
    def freeze(self, on: bool) -> dict[str, Any]:
        self._freeze = bool(on)
        self._record("resmgr.freeze", trigger="freeze", inputs={"on": self._freeze},
                     from_state="active" if not self._freeze else "frozen",
                     to_state="frozen" if self._freeze else "active",
                     result="frozen" if self._freeze else "active", reversible=True)
        return {"ok": True, "frozen": self._freeze}

    @_resmgr_locked
    def override(self, obj_id: str, tier: str, ttl_days: int = 7) -> dict[str, Any]:
        expires = time.time() + ttl_days * 86400
        self._overrides[obj_id] = {"tier": tier, "expires_at": expires}
        if obj_id in self._objects:
            self._objects[obj_id]["tier"] = tier
        self._record("resmgr.override", trigger="override", inputs={
            "obj": obj_id, "tier": tier, "ttl_days": ttl_days,
        }, from_state="auto", to_state=tier, result="overridden", reversible=True)
        return {"ok": True, "obj": obj_id, "tier": tier, "expires_at": expires}

    # ------------------------------------------------------------------ #
    # quarantine / isolation zone (vol 6 §7)
    # ------------------------------------------------------------------ #
    @_resmgr_locked
    def quarantine_object(self, obj_id: str, reason: str, owner: str = "",
                          ttl_days: int = 30, now: float | None = None) -> dict[str, Any]:
        if obj_id not in self._objects:
            return {"ok": False, "reason": "unknown object"}
        o = self._objects[obj_id]
        res = self.quarantine.quarantine(
            obj_id=obj_id, size=o["size"], reason=reason, owner=owner,
            tier=o["tier"], ttl_days=ttl_days, now=now,
        )
        if not res.get("ok"):
            return res
        # move accounting: remove from U, size now counted in R via zone
        del self._objects[obj_id]
        self._record("resmgr.quarantine", trigger="quarantine", inputs={
            "item_id": res["item_id"], "obj": obj_id, "reason": reason,
            "size": o["size"], "ttl_days": ttl_days,
        }, from_state=o["tier"], to_state="quarantined", result="ok", reversible=True)
        return res

    @_resmgr_locked
    def restore_quarantine(self, item_id: str, now: float | None = None) -> dict[str, Any]:
        res = self.quarantine.restore(item_id, now=now)
        if not res.get("ok"):
            return res
        # re-add object to U
        self._objects[res["obj"]] = {
            "size": res["size"],
            "regenerable": False,
            "intent": "DURABLE",
            "tier": res["tier"],
        }
        self._record("resmgr.quarantine_restore", trigger="restore", inputs={
            "item_id": item_id, "obj": res["obj"], "size": res["size"],
        }, from_state="quarantined", to_state=res["tier"], result="ok", reversible=True)
        return res

    @_resmgr_locked
    def expire_quarantine(self, now: float | None = None) -> list[str]:
        deleted = self.quarantine.expire(now=now)
        if deleted:
            self._record("resmgr.quarantine_expire", trigger="expire", inputs={
                "deleted": deleted,
            }, from_state="quarantined", to_state="deleted", result=f"expired={len(deleted)}",
                reversible=False)
        return deleted

    @_resmgr_locked
    def request_early_quarantine_delete(self, item_id: str,
                                        now: float | None = None) -> dict[str, Any]:
        return self.quarantine.request_early_delete(item_id, now=now)

    @_resmgr_locked
    def early_delete_quarantine(self, item_id: str,
                                now: float | None = None) -> dict[str, Any]:
        res = self.quarantine.early_delete(item_id, now=now)
        if res.get("ok"):
            self._record("resmgr.quarantine_early_delete", trigger="early_delete",
                         inputs={"item_id": item_id, "obj": res["obj"], "size": res["size"]},
                         from_state="quarantined", to_state="deleted", result="early_deleted",
                         reversible=False)
        return res

    @_resmgr_locked
    def quarantine_status(self) -> dict[str, Any]:
        return {
            "capacity_bytes": self.quarantine.capacity_bytes,
            "used_bytes": self.quarantine.used_bytes(),
            "available_bytes": self.quarantine.available_bytes(),
            "items": self.quarantine.list_items(),
        }

    @_resmgr_locked
    def _commit_update_bytes(self, size: int) -> None:
        self._committed_update_bytes += int(size)

    @_resmgr_locked
    def _rollback_update_bytes(self, size: int) -> None:
        amount = int(size)
        if amount < 0 or amount > self._committed_update_bytes:
            raise RuntimeError("committed update accounting underflow")
        self._committed_update_bytes -= amount

    # ------------------------------------------------------------------ #
    # atomic update (vol 6 §6)
    # ------------------------------------------------------------------ #
    @_resmgr_locked
    def stage_update(self, *, roots: dict[str, str], data: bytes,
                     version_id: str | None = None, size: int | None = None) -> dict[str, Any]:
        return self.update_manager.stage(roots=roots, data=data,
                                        version_id=version_id, size=size)

    def verify_update(self, version_id: str,
                      verifier=None) -> dict[str, Any]:
        """Verify a staged version; arbitrary verifier code runs outside ResMgr lock.

        The callback receives a detached snapshot. Its result is committed only
        if the live staged-version identity and verification state are unchanged.
        """
        if verifier is None:
            with self._lock:
                return self.update_manager.verify(version_id)

        with self._lock:
            live = self.update_manager.versions.get(version_id)
            if live is None:
                return {"ok": False, "reason": "unknown version"}
            if live.status not in ("staged", "verified"):
                return {"ok": False, "reason": f"cannot verify in state {live.status}"}
            token = (id(live), live.status, live.stage_hash, live.size, live.data)
            snapshot = replace(live, roots=dict(live.roots), data=bytes(live.data))

        callback_error = None
        try:
            accepted = bool(verifier(snapshot))
        except Exception as exc:  # noqa: BLE001
            accepted = False
            callback_error = str(exc)

        with self._lock:
            current = self.update_manager.versions.get(version_id)
            if current is None or (id(current), current.status, current.stage_hash,
                                   current.size, current.data) != token:
                return {"ok": False, "reason": "staged version changed while verifier was running"}
            if not accepted:
                if callback_error is not None:
                    def _raise_callback_error(_snapshot):
                        raise RuntimeError(callback_error)
                    return self.update_manager.verify(version_id, verifier=_raise_callback_error)
                return self.update_manager.verify(version_id, verifier=lambda _snapshot: False)
            return self.update_manager.verify(version_id, verifier=lambda _snapshot: True)

    @_resmgr_locked
    def commit_update(self, version_id: str) -> dict[str, Any]:
        return self.update_manager.commit(version_id)

    @_resmgr_locked
    def rollback_update(self, version_id: str | None = None) -> dict[str, Any]:
        return self.update_manager.rollback(version_id)

    @_resmgr_locked
    def boot_check_update(self) -> dict[str, Any]:
        return self.update_manager.boot_check()

    @_resmgr_locked
    def update_status(self, version_id: str | None = None) -> dict[str, Any]:
        return self.update_manager.status(version_id)

    @_resmgr_locked
    def list_updates(self) -> list[str]:
        return self.update_manager.list_versions()

    @_resmgr_locked
    def _add_snapshot_bytes(self, size: int) -> None:
        self._snapshot_bytes += int(size)

    @_resmgr_locked
    def _remove_snapshot_bytes(self, size: int) -> None:
        self._snapshot_bytes = max(0, self._snapshot_bytes - int(size))

    # ------------------------------------------------------------------ #
    # snapshots (vol 6 §5)
    # ------------------------------------------------------------------ #
    @_resmgr_locked
    def create_snapshot(self, *, name: str, manifests: list[str], cost_bytes: int,
                        retention: str = "manual", owner: str = "",
                        now: float | None = None) -> dict[str, Any]:
        return self.snapshot_store.create(name=name, manifests=manifests,
                                         cost_bytes=cost_bytes, retention=retention,
                                         owner=owner, now=now)

    @_resmgr_locked
    def restore_snapshot(self, snapshot_id: str, now: float | None = None) -> dict[str, Any]:
        return self.snapshot_store.restore(snapshot_id, now=now)

    @_resmgr_locked
    def delete_snapshot(self, snapshot_id: str) -> dict[str, Any]:
        return self.snapshot_store.delete(snapshot_id)

    @_resmgr_locked
    def prune_snapshots(self, *, retention: str = "auto", budget_bytes: int,
                        now: float | None = None) -> list[str]:
        return self.snapshot_store.prune(retention=retention, budget_bytes=budget_bytes, now=now)

    @_resmgr_locked
    def snapshot_status(self) -> dict[str, Any]:
        return {
            "total_cost_bytes": self.snapshot_store.total_cost_bytes(),
            "snapshot_bytes": self._snapshot_bytes,
            "snapshots": self.snapshot_store.list_snapshots(),
        }

    @_resmgr_locked
    def list_snapshots(self, retention: str | None = None) -> list[dict[str, Any]]:
        return self.snapshot_store.list_snapshots(retention=retention)

    # ------------------------------------------------------------------ #
    # scrub (vol 6 §8.1)
    # ------------------------------------------------------------------ #
    @_resmgr_locked
    def register_scrub_blob(self, *, blob_id: str, data: bytes, tier: str = "capacity",
                            durable: bool = False, last_read: float = 0.0,
                            replicas=None, expected_hash=None) -> dict[str, Any]:
        return self.scrubber.register(blob_id=blob_id, data=data, tier=tier,
                                      durable=durable, last_read=last_read,
                                      replicas=replicas, expected_hash=expected_hash)

    @_resmgr_locked
    def unregister_scrub_blob(self, blob_id: str) -> bool:
        return self.scrubber.unregister(blob_id)

    @_resmgr_locked
    def scrub_tick(self, now: float | None = None) -> list[dict[str, Any]]:
        return self.scrubber.tick(now=now)

    @_resmgr_locked
    def scrub_all(self, max_ticks: int = 100000) -> dict[str, int]:
        return self.scrubber.scrub_all(max_ticks=max_ticks)

    @_resmgr_locked
    def scrub_status(self) -> dict[str, Any]:
        return self.scrubber.status()

    @_resmgr_locked
    def _add_gc_bytes(self, size: int) -> None:
        self._gc_bytes += int(size)

    @_resmgr_locked
    def _remove_gc_bytes(self, size: int) -> None:
        self._gc_bytes = max(0, self._gc_bytes - int(size))

    # ------------------------------------------------------------------ #
    # GC mark-sweep (vol 6 §10)
    # ------------------------------------------------------------------ #
    @_resmgr_locked
    def gc_register_blob(self, *, blob_id: str, size: int) -> dict[str, Any]:
        return self.gc.register_blob(blob_id=blob_id, size=size)

    @_resmgr_locked
    def gc_unregister_blob(self, blob_id: str) -> bool:
        return self.gc.unregister_blob(blob_id)

    @_resmgr_locked
    def gc_add_root(self, root_id: str, blob_ids: list[str] | None = None) -> dict[str, Any]:
        return self.gc.add_root(root_id=root_id, blob_ids=blob_ids)

    @_resmgr_locked
    def gc_remove_root(self, root_id: str) -> dict[str, Any]:
        return self.gc.remove_root(root_id=root_id)

    @_resmgr_locked
    def gc_add_blob_to_root(self, root_id: str, blob_id: str) -> dict[str, Any]:
        return self.gc.add_blob_to_root(root_id=root_id, blob_id=blob_id)

    @_resmgr_locked
    def gc_remove_blob_from_root(self, root_id: str, blob_id: str) -> dict[str, Any]:
        return self.gc.remove_blob_from_root(root_id=root_id, blob_id=blob_id)

    @_resmgr_locked
    def gc_mark(self) -> set[str]:
        return self.gc.mark()

    @_resmgr_locked
    def gc_sweep(self) -> list[str]:
        return self.gc.sweep()

    @_resmgr_locked
    def gc_collect(self, now: float | None = None) -> list[str]:
        return self.gc.collect(now=now)

    @_resmgr_locked
    def gc_status(self) -> dict[str, Any]:
        return self.gc.status()

    @_resmgr_locked
    def gc_list_candidates(self) -> list[dict[str, Any]]:
        return self.gc.list_candidates()

    # ------------------------------------------------------------------ #
    # encryption key rotation (vol 6 §9)
    # ------------------------------------------------------------------ #
    @_resmgr_locked
    def rotate_keys(self, *, scope: str, old_key: str, new_key: str,
                    objects: list[KeyedObject], **kw: Any) -> dict[str, Any]:
        job = self.key_rotation.create_job(scope=scope, old_key=old_key,
                                          new_key=new_key, objects=objects, **kw)
        job.on_commit = lambda j: self._record("keyrotation.commit", trigger="commit",
            inputs={"job_id": j.job_id, "scope": scope, "objects": len(j.objects)},
            from_state=old_key, to_state=new_key, result="committed", reversible=True)
        job.on_rollback = lambda j: self._record("keyrotation.rollback", trigger="rollback",
            inputs={"job_id": j.job_id, "scope": scope, "reason": j.error},
            from_state=new_key, to_state=old_key, result="rolled_back", reversible=True)
        self._record("keyrotation.schedule", trigger="schedule", inputs={
            "job_id": job.job_id, "scope": scope, "objects": len(objects),
        }, from_state=old_key, to_state=new_key, result="scheduled", reversible=True)
        return {"ok": True, "job_id": job.job_id, "scope": scope,
                "objects": len(objects)}

    @_resmgr_locked
    def tick_key_rotation(self) -> list[str]:
        return self.key_rotation.tick()

    @_resmgr_locked
    def run_key_rotation(self, job_id: str, max_ticks: int = 100000) -> str:
        return self.key_rotation.run_to_completion(job_id, max_ticks).value

    @_resmgr_locked
    def pause_key_rotation(self, job_id: str) -> bool:
        return self.key_rotation.pause(job_id)

    @_resmgr_locked
    def resume_key_rotation(self, job_id: str) -> bool:
        return self.key_rotation.resume(job_id)

    @_resmgr_locked
    def cancel_key_rotation(self, job_id: str) -> bool:
        return self.key_rotation.cancel(job_id)

    @_resmgr_locked
    def key_rotation_status(self, job_id: str) -> dict[str, Any]:
        return self.key_rotation.status(job_id)

    @_resmgr_locked
    def list_key_rotations(self) -> list[str]:
        return self.key_rotation.list_jobs()

    # ------------------------------------------------------------------ #
    # diagnostic query (vol 14 §1.2 resmgr.why)
    # ------------------------------------------------------------------ #
    @_resmgr_locked
    def why(self, *, range_seconds: float = 86400.0, now: float | None = None,
            actor: str | None = None, rule: str | None = None,
            limit: int = 200) -> dict[str, Any]:
        import time as _t
        from runtime.diag import read_decisions
        now = now if now is not None else _t.time()
        since = now - range_seconds
        records = read_decisions(self._decisions_path, since=since, actor=actor,
                                 rule=rule)
        records = records[-limit:]
        by_actor: dict[str, int] = {}
        by_rule: dict[str, int] = {}
        reversible = 0
        for r in records:
            by_actor[r.get("actor", "?")] = by_actor.get(r.get("actor", "?"), 0) + 1
            by_rule[r.get("rule", "?")] = by_rule.get(r.get("rule", "?"), 0) + 1
            if r.get("reversible"):
                reversible += 1
        return {
            "ok": True,
            "range_seconds": range_seconds,
            "since": since,
            "now": now,
            "count": len(records),
            "reversible_count": reversible,
            "by_actor": by_actor,
            "by_rule": by_rule,
            "records": records,
        }

    @_resmgr_locked
    def explain_decision(self, record_id: str) -> dict[str, Any]:
        from runtime.diag import read_decisions
        records = read_decisions(self._decisions_path)
        for r in records:
            if r.get("record_id") == record_id:
                return {"ok": True, "record": r}
        return {"ok": False, "reason": "unknown record"}

    # ------------------------------------------------------------------ #
    # event face (vol 5 §6 / vol 14 §5)
    # ------------------------------------------------------------------ #
    @_resmgr_locked
    def emit_event(self, *, event_type, title: str, detail: str = "",
                   dedup_key: str | None = None, decision_refs: list[str] | None = None,
                   extra: dict[str, Any] | None = None, now: float | None = None) -> dict[str, Any]:
        return self.events.emit(event_type=event_type, title=title, detail=detail,
                                dedup_key=dedup_key, decision_refs=decision_refs,
                                extra=extra, now=now)

    @_resmgr_locked
    def acknowledge_event(self, event_id: str, now: float | None = None) -> dict[str, Any]:
        return self.events.acknowledge(event_id, now=now)

    @_resmgr_locked
    def list_events(self, *, acknowledged: bool | None = None,
                    event_type: str | None = None) -> list[dict[str, Any]]:
        return self.events.list_events(acknowledged=acknowledged, event_type=event_type)

    @_resmgr_locked
    def active_event_count(self) -> int:
        return self.events.active_count()

    @_resmgr_locked
    def get_event(self, event_id: str):
        return self.events.get(event_id)

    # ------------------------------------------------------------------ #
    # health (three-state lamp, max severity)
    # ------------------------------------------------------------------ #
    @_resmgr_locked
    def report_signal(self, component: str, signal: str, severity: int) -> None:
        sev = max(0, min(2, int(severity)))
        key = f"{component}.{signal}"
        self._signals[key] = max(self._signals.get(key, 0), sev)

    @_resmgr_locked
    def health(self) -> dict[str, Any]:
        # base components from psutil (read-only)
        components: dict[str, Any] = {}
        max_sev = 0
        if _PSUTIL:
            try:
                components["cpu_percent"] = psutil.cpu_percent(interval=0.0)
            except Exception:  # noqa: BLE001
                components["cpu_percent"] = None
            try:
                mem = psutil.virtual_memory()
                components["memory_percent"] = mem.percent
                if mem.percent > 90:
                    self._signals["mem.pressure"] = max(self._signals.get("mem.pressure", 0), 1)
            except Exception:  # noqa: BLE001
                components["memory_percent"] = None
            try:
                components["load_avg"] = os.getloadavg() if hasattr(os, "getloadavg") else None
            except OSError:
                components["load_avg"] = None
        else:
            components["note"] = "psutil unavailable"

        # capacity inconsistency -> red (closed condition: data possibly wrong)
        if not self.verify_conservation():
            self._signals["capacity.inconsistent"] = 2
        # frozen -> yellow
        if self._freeze:
            self._signals["resmgr.frozen"] = max(self._signals.get("resmgr.frozen", 0), 1)

        for sev in self._signals.values():
            if sev > max_sev:
                max_sev = sev
        lamp = {0: "green", 1: "yellow", 2: "red"}.get(max_sev, "green")
        return {
            "level": lamp,
            "max_severity": max_sev,
            "components": components,
            "signals": dict(self._signals),
            "note": "software-level health (max severity, not average)",
        }
