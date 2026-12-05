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
from copy import deepcopy
from pathlib import Path
from typing import Any, Callable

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
from runtime.scrub import Scrubber, RepairProposal, ScrubBlob
from runtime.gc import GCManager
from runtime.keyrotation import KeyRotationManager, KeyedObject
from runtime.events import EventManager, EventType
from runtime.operation_lifecycle import OperationLifecycleLedger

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


class _ReadOnlyChildView:
    """Detached diagnostic view; never exposes a child manager for mutation."""

    __slots__ = ("__target", "__lock", "__methods", "__fields")

    def __init__(self, target: Any, lock: Any, *, methods: tuple[str, ...],
                 fields: tuple[str, ...] = ()) -> None:
        object.__setattr__(self, "_ReadOnlyChildView__target", target)
        object.__setattr__(self, "_ReadOnlyChildView__lock", lock)
        object.__setattr__(self, "_ReadOnlyChildView__methods", frozenset(methods))
        object.__setattr__(self, "_ReadOnlyChildView__fields", frozenset(fields))

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError("ResMgr child views are read-only")

    def __getattr__(self, name: str) -> Any:
        target = object.__getattribute__(self, "_ReadOnlyChildView__target")
        lock = object.__getattribute__(self, "_ReadOnlyChildView__lock")
        methods = object.__getattribute__(self, "_ReadOnlyChildView__methods")
        fields = object.__getattribute__(self, "_ReadOnlyChildView__fields")
        if name in methods:
            member = getattr(target, name)
            if not callable(member):
                raise AttributeError(name)
            def observe(*args: Any, **kwargs: Any) -> Any:
                with lock:
                    return deepcopy(member(*args, **kwargs))
            return observe
        if name in fields:
            with lock:
                return deepcopy(getattr(target, name))
        raise AttributeError(f"{name!r} is not exposed by this read-only view")


class ResMgr:
    def __init__(self, root: Path | None = None, raw_capacity_bytes: int | None = None,
                 migration_scheduler: MigrationScheduler | None = None,
                 scrub_repair_stage_fn: Callable[[ScrubBlob, ScrubBlob], RepairProposal | None] | None = None) -> None:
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
        if migration_scheduler is None:
            self._migration_scheduler = MigrationScheduler(
                decisions_path=self._decisions_path)
        else:
            if not isinstance(migration_scheduler, MigrationScheduler):
                raise TypeError("migration_scheduler must be a MigrationScheduler")
            if migration_scheduler.jobs:
                raise ValueError(
                    "injected MigrationScheduler must be empty; submit jobs through ResMgr"
                )
            # Clone the empty configuration so the caller cannot retain a
            # second mutable reference to ResMgr-owned scheduler state.
            self._migration_scheduler = deepcopy(migration_scheduler)
            self._migration_scheduler.decisions_path = self._decisions_path
        self._recyclable: list[str] = []
        self._committed_update_bytes: int = 0
        self._snapshot_bytes: int = 0
        self._gc_bytes: int = 0
        # In-process idempotency ledger for child accounting callbacks.
        self._operation_lifecycle = OperationLifecycleLedger()
        from runtime.child_operation_journal import ChildOperationJournal
        self._migration_operation_journal = ChildOperationJournal("migration")
        from runtime.quarantine import QuarantineZone
        self._quarantine = QuarantineZone(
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
        self._update_manager = UpdateManager(
            decisions_path=self._decisions_path,
            reserve_fn=_reserve,
            release_fn=_release,
            commit_fn=lambda sz: self._commit_update_bytes(sz),
            rollback_commit_fn=lambda sz: self._rollback_update_bytes(sz),
            accounting_operation_fn=self._apply_update_accounting,
        )
        self._snapshot_store = SnapshotStore(
            capacity_bytes=self._raw_capacity,
            decisions_path=self._decisions_path,
            add_used_fn=lambda sz: self._add_snapshot_bytes(sz),
            remove_used_fn=lambda sz: self._remove_snapshot_bytes(sz),
            accounting_operation_fn=self._apply_snapshot_accounting,
        )
        self._scrubber = Scrubber(
            decisions_path=self._decisions_path,
            rate_per_tick=4,
            repair_stage_fn=scrub_repair_stage_fn,
            signal_fn=self.report_signal,
        )
        self._gc = GCManager(
            capacity_bytes=self._raw_capacity,
            decisions_path=self._decisions_path,
            add_used_fn=lambda sz: self._add_gc_bytes(sz),
            remove_used_fn=lambda sz: self._remove_gc_bytes(sz),
            accounting_operation_fn=self._apply_gc_accounting,
        )
        self._key_rotation = KeyRotationManager(
            decisions_path=self._decisions_path,
        )
        # Caller objects are retained only as terminal-state compatibility
        # write-back targets; the manager owns detached authoritative copies.
        self._key_rotation_compat_targets: dict[str, tuple[KeyedObject, ...]] = {}
        _events_path = (self.root / "events.jsonl") if self.root is not None else None
        self._events = EventManager(
            decisions_path=self._decisions_path,
            events_path=_events_path,
        )

    # Child managers are owned privately. Public compatibility names expose
    # detached, read-only diagnostics only; mutations must use ResMgr methods.
    @property
    def migration_scheduler(self) -> _ReadOnlyChildView:
        return _ReadOnlyChildView(self._migration_scheduler, self._lock, methods=("list_jobs", "status"))

    @property
    def quarantine(self) -> _ReadOnlyChildView:
        return _ReadOnlyChildView(self._quarantine, self._lock, methods=("used_bytes", "available_bytes", "list_items", "get"))

    @property
    def update_manager(self) -> _ReadOnlyChildView:
        return _ReadOnlyChildView(self._update_manager, self._lock, methods=("status", "list_versions"), fields=("current", "versions", "generations"))

    @property
    def snapshot_store(self) -> _ReadOnlyChildView:
        return _ReadOnlyChildView(self._snapshot_store, self._lock, methods=("total_cost_bytes", "list_snapshots", "get"))

    @property
    def scrubber(self) -> _ReadOnlyChildView:
        return _ReadOnlyChildView(self._scrubber, self._lock, methods=("status",))

    @property
    def gc(self) -> _ReadOnlyChildView:
        return _ReadOnlyChildView(self._gc, self._lock, methods=("status", "list_candidates"))

    @property
    def key_rotation(self) -> _ReadOnlyChildView:
        return _ReadOnlyChildView(self._key_rotation, self._lock, methods=("status", "list_jobs"))

    @property
    def events(self) -> _ReadOnlyChildView:
        return _ReadOnlyChildView(self._events, self._lock, methods=("list_events", "active_count", "get"))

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
        total = base + self._isolation_bytes + self._swap_persistent_bytes + self._quarantine.used_bytes()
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
        job = self._migration_scheduler.create_job(
            obj_id=obj_id, from_tier=from_tier, to_tier=to_tier, data=data, **kw)
        # Extension callbacks execute outside the parent lock. The authoritative
        # object mutation and event publication happen only in finalize hooks.
        def _on_commit_operation(j: MigrationJob, operation_id: str) -> None:
            return None
        def _on_rollback_operation(j: MigrationJob, operation_id: str) -> None:
            return None
        def _on_commit_finalize(j: MigrationJob, operation_id: str) -> None:
            def apply_commit() -> None:
                current = self._objects.get(obj_id)
                if current is None:
                    raise RuntimeError("migration target object disappeared")
                if current["tier"] == from_tier:
                    current["tier"] = to_tier
                elif current["tier"] != to_tier:
                    raise RuntimeError("migration target tier changed by another owner")
                self._record("resmgr.migrate", trigger="migrate_commit", inputs={
                    "operation_id": operation_id, "generation": j.generation,
                    "job_id": j.job_id, "obj": obj_id, "from": from_tier, "to": to_tier,
                    "bytes": j.total_bytes,
                }, from_state=from_tier, to_state=to_tier, result="committed", reversible=True)
            self._operation_lifecycle.apply_once(
                operation_id, "migration", "commit", int(j.total_bytes), apply_commit)
            self._migration_operation_journal.append(
                operation_id, "commit", int(j.total_bytes),
                from_state=from_tier, to_state=to_tier)
        def _on_rollback_finalize(j: MigrationJob, operation_id: str) -> None:
            commit_id = f"migration:{j.job_id}:g{j.generation}:commit"
            commit_record = self._operation_lifecycle.get(commit_id)
            if commit_record is not None:
                self._operation_lifecycle.require_compensation(commit_id, operation_id)
                self._operation_lifecycle.begin_compensation(commit_id)
            def apply_rollback() -> None:
                current = self._objects.get(obj_id)
                if current is not None:
                    if current["tier"] == to_tier:
                        current["tier"] = from_tier
                    elif current["tier"] != from_tier:
                        raise RuntimeError("migration rollback rejected stale object tier")
                self._record("resmgr.migrate", trigger="migrate_rollback", inputs={
                    "operation_id": operation_id, "generation": j.generation,
                    "job_id": j.job_id, "obj": obj_id, "from": from_tier, "to": to_tier,
                    "reason": j.rollback_reason or j.error,
                }, from_state=to_tier, to_state=from_tier, result="rolled_back", reversible=True)
            self._operation_lifecycle.apply_once(
                operation_id, "migration", "rollback", int(j.total_bytes), apply_rollback)
            self._migration_operation_journal.append(
                operation_id, "rollback", int(j.total_bytes),
                from_state=to_tier, to_state=from_tier,
                related_operation_id=commit_id if commit_record is not None else None)
            if commit_record is not None:
                self._operation_lifecycle.finish_compensation(commit_id)
        job.on_commit_operation = _on_commit_operation
        job.on_rollback_operation = _on_rollback_operation
        job.on_commit_finalize = _on_commit_finalize
        job.on_rollback_finalize = _on_rollback_finalize
        self._record("resmgr.migrate", trigger="migrate_schedule", inputs={
            "job_id": job.job_id, "obj": obj_id, "from": from_tier, "to": to_tier,
            "bytes": len(data),
        }, from_state=from_tier, to_state=to_tier, result="scheduled", reversible=True)
        return {"ok": True, "job_id": job.job_id, "from": from_tier, "to": to_tier}

    def _execute_migration_callbacks(self, actions: list[dict[str, Any]]) -> list[str]:
        progressed: list[str] = []
        for action in actions:
            # Callback execution deliberately occurs without ResMgr._lock.
            error = self._migration_scheduler.execute_callback(action)
            with self._lock:
                if self._migration_scheduler.finalize_callback(action, error):
                    progressed.append(str(action["job_id"]))
        return progressed

    def tick_migrations(self, now: float | None = None) -> list[str]:
        with self._lock:
            progressed = self._migration_scheduler.tick(now, defer_callbacks=True)
            actions = self._migration_scheduler.take_pending_callbacks()
        progressed.extend(self._execute_migration_callbacks(actions))
        return list(dict.fromkeys(progressed))

    @_resmgr_locked
    def migration_status(self, job_id: str) -> dict[str, Any]:
        return self._migration_scheduler.status(job_id)

    def run_migration(self, job_id: str, max_ticks: int = 100000) -> str:
        """Drive a migration with one ResMgr critical section per scheduler tick.

        A migration may require many ticks. Do not retain the global accounting
        lock across the whole run: unrelated capacity, health and control calls
        must be able to proceed between bounded scheduler steps. The scheduler
        and its jobs remain exclusively mutated through this facade; direct
        child-manager access is a legacy escape hatch, not a synchronization API.
        """
        if isinstance(max_ticks, bool) or not isinstance(max_ticks, int) or max_ticks < 0:
            raise ValueError("max_ticks must be a non-negative integer")
        with self._lock:
            if job_id not in self._migration_scheduler.jobs:
                raise KeyError(job_id)

        terminal = {"completed", "failed", "cancelled", "rolled_back"}
        for _ in range(max_ticks):
            with self._lock:
                job = self._migration_scheduler.jobs.get(job_id)
                if job is None:
                    raise KeyError(job_id)
                if job.state.value in terminal:
                    return job.state.value
                # One bounded prepare/execute/finalize tick; callbacks execute
                # after the prepare lock is released.
                pass
            self.tick_migrations()

        with self._lock:
            job = self._migration_scheduler.jobs.get(job_id)
            if job is None:
                raise KeyError(job_id)
            return job.state.value

    @_resmgr_locked
    def pause_migration(self, job_id: str) -> bool:
        return self._migration_scheduler.pause(job_id)

    @_resmgr_locked
    def resume_migration(self, job_id: str) -> bool:
        return self._migration_scheduler.resume(job_id)

    def cancel_migration(self, job_id: str) -> bool:
        with self._lock:
            result = self._migration_scheduler.cancel(job_id, defer_callbacks=True)
            actions = self._migration_scheduler.take_pending_callbacks()
        self._execute_migration_callbacks(actions)
        return result

    @_resmgr_locked
    def pause_all_migrations(self, reason: str = "") -> None:
        self._migration_scheduler.pause_all(reason)

    @_resmgr_locked
    def resume_all_migrations(self) -> None:
        self._migration_scheduler.resume_all()

    @_resmgr_locked
    def gc_migrations(self, now: float | None = None) -> list[str]:
        return self._migration_scheduler.gc_recyclable(now)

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
        res = self._quarantine.quarantine(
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
        res = self._quarantine.restore(item_id, now=now)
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
        deleted = self._quarantine.expire(now=now)
        if deleted:
            self._record("resmgr.quarantine_expire", trigger="expire", inputs={
                "deleted": deleted,
            }, from_state="quarantined", to_state="deleted", result=f"expired={len(deleted)}",
                reversible=False)
        return deleted

    @_resmgr_locked
    def request_early_quarantine_delete(self, item_id: str,
                                        now: float | None = None) -> dict[str, Any]:
        return self._quarantine.request_early_delete(item_id, now=now)

    @_resmgr_locked
    def early_delete_quarantine(self, item_id: str,
                                now: float | None = None) -> dict[str, Any]:
        res = self._quarantine.early_delete(item_id, now=now)
        if res.get("ok"):
            self._record("resmgr.quarantine_early_delete", trigger="early_delete",
                         inputs={"item_id": item_id, "obj": res["obj"], "size": res["size"]},
                         from_state="quarantined", to_state="deleted", result="early_deleted",
                         reversible=False)
        return res

    @_resmgr_locked
    def quarantine_status(self) -> dict[str, Any]:
        return {
            "capacity_bytes": self._quarantine.capacity_bytes,
            "used_bytes": self._quarantine.used_bytes(),
            "available_bytes": self._quarantine.available_bytes(),
            "items": self._quarantine.list_items(),
        }

    @_resmgr_locked
    def child_operation_history(self) -> dict[str, tuple[Any, ...]]:
        """Return immutable historical evidence from each child subsystem."""
        return {
            "snapshot": self._snapshot_store.operation_journal.events(),
            "gc": self._gc.operation_journal.events(),
            "update": self._update_manager.operation_journal.events(),
            "migration": self._migration_operation_journal.events(),
        }

    @_resmgr_locked
    def reconcile_operation_lifecycle(self, child_observations=None, transaction_phases=None,
                                      transaction_journal=None, transaction_resource_id=None):
        """Reconcile child-owned history and an optional transaction journal.

        Explicit observations/phases remain available for fault injection.
        Default child collection reads immutable in-process journals; an
        optional transaction journal is fully replay-validated before its
        operation bindings are translated to phases. This method is read-only.
        """
        from runtime.operation_reconciliation import OperationReconciliationCoordinator
        phase_map = dict(transaction_phases or {})
        if transaction_journal is None and transaction_resource_id is not None:
            raise ValueError("transaction_journal is required with transaction_resource_id")
        if transaction_journal is not None:
            if not isinstance(transaction_resource_id, str) or not transaction_resource_id.strip():
                raise ValueError("transaction_resource_id is required with a transaction journal")
            # Validate sequence, payload digests, phase transitions and fencing
            # before trusting any phase observation.
            transaction_journal.replay(transaction_resource_id)
            lifecycle = {record.operation_id: record
                         for record in self._operation_lifecycle.records()}
            transaction_bindings = {}
            transaction_phases_by_operation = {}
            duplicate_operations = set()
            for tx in transaction_journal.records(transaction_resource_id):
                payload = json.loads(tx.payload_json)
                operation_id = payload.get("operation_id")
                if not isinstance(operation_id, str) or not operation_id:
                    operation_id = f"transaction:{tx.transaction_id}"
                    transaction_phases_by_operation[operation_id] = "payload_mismatch"
                    continue
                record = lifecycle.get(operation_id)
                amount = payload.get("amount")
                payload_identity = (payload.get("domain"), payload.get("action"), amount)
                if (record is None or isinstance(amount, bool)
                        or payload_identity != (record.domain, record.action, record.amount)):
                    transaction_phases_by_operation[operation_id] = "payload_mismatch"
                    continue
                prior_binding = transaction_bindings.get(tx.transaction_id)
                if prior_binding is not None and prior_binding != operation_id:
                    transaction_phases_by_operation[operation_id] = "conflicting_phases"
                    continue
                transaction_bindings[tx.transaction_id] = operation_id
                if operation_id in transaction_phases_by_operation:
                    # Multiple transaction IDs cannot claim one operation. The
                    # prepare/terminal records of one transaction are expected.
                    if prior_binding != operation_id:
                        duplicate_operations.add(operation_id)
                transaction_phases_by_operation[operation_id] = tx.phase
            for operation_id in duplicate_operations:
                transaction_phases_by_operation[operation_id] = "conflicting_phases"
            for operation_id, phase in transaction_phases_by_operation.items():
                if operation_id in phase_map and phase_map[operation_id] != phase:
                    phase_map[operation_id] = "conflicting_phases"
                else:
                    phase_map[operation_id] = phase
        if child_observations is None:
            journals = (
                self._snapshot_store.operation_journal,
                self._gc.operation_journal,
                self._update_manager.operation_journal,
                self._migration_operation_journal,
            )
            by_id = {}
            for journal in journals:
                for observation in journal.observations():
                    if observation.operation_id in by_id:
                        raise ValueError("duplicate child operation evidence across managers")
                    by_id[observation.operation_id] = observation
            expected = {record.operation_id for record in self._operation_lifecycle.records()}
            child_observations = tuple(by_id[key] for key in sorted(expected & set(by_id)))
        return OperationReconciliationCoordinator().reconcile(
            self._operation_lifecycle.records(), tuple(child_observations or ()),
            transaction_phases=phase_map)

    @_resmgr_locked
    def _apply_update_accounting(self, operation_id: str, action: str, size: int) -> None:
        if not operation_id or isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise ValueError("invalid update accounting operation")
        if action not in ("reserve", "release", "commit", "rollback_commit"):
            raise ValueError(f"unknown update accounting action: {action}")
        def apply() -> None:
            if action == "reserve":
                result = self.reserve(size)
                if not result.get("ok"):
                    raise RuntimeError(result.get("reason", "reserve failed"))
            elif action == "release":
                result = self.release_reservation(size)
                if not result.get("ok"):
                    raise RuntimeError(result.get("reason", "reservation release failed"))
            elif action == "commit":
                self._committed_update_bytes += size
            else:
                if size > self._committed_update_bytes:
                    raise RuntimeError("committed update accounting underflow")
                self._committed_update_bytes -= size
        commit_operation_id = None
        if action == "rollback_commit":
            version_id = operation_id.removeprefix("update:").removesuffix(":rollback-commit")
            commit_operation_id = f"update:{version_id}:commit"
            if self._operation_lifecycle.get(commit_operation_id) is not None:
                self._operation_lifecycle.require_compensation(
                    commit_operation_id, operation_id)
                self._operation_lifecycle.begin_compensation(commit_operation_id)
        try:
            self._operation_lifecycle.apply_once(
                operation_id, "update", action, size, apply)
        except Exception as exc:
            if commit_operation_id is not None and self._operation_lifecycle.get(commit_operation_id) is not None:
                self._operation_lifecycle.compensation_failed(commit_operation_id, str(exc))
            raise
        related = commit_operation_id if action == "rollback_commit" else None
        self._update_manager.operation_journal.append(
            operation_id, action, int(size),
            from_state="accounting_before", to_state="compensation_applied" if related else "accounting_applied",
            related_operation_id=related)
        if commit_operation_id is not None and self._operation_lifecycle.get(commit_operation_id) is not None:
            self._operation_lifecycle.finish_compensation(commit_operation_id)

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
        return self._update_manager.stage(roots=roots, data=data,
                                        version_id=version_id, size=size)

    def verify_update(self, version_id: str,
                      verifier=None) -> dict[str, Any]:
        """Verify a staged version; arbitrary verifier code runs outside ResMgr lock.

        The callback receives a detached snapshot. Its result is committed only
        if the live staged-version identity and verification state are unchanged.
        """
        if verifier is None:
            with self._lock:
                return self._update_manager.verify(version_id)

        with self._lock:
            live = self._update_manager.versions.get(version_id)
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
            current = self._update_manager.versions.get(version_id)
            if current is None or (id(current), current.status, current.stage_hash,
                                   current.size, current.data) != token:
                return {"ok": False, "reason": "staged version changed while verifier was running"}
            if not accepted:
                if callback_error is not None:
                    def _raise_callback_error(_snapshot):
                        raise RuntimeError(callback_error)
                    return self._update_manager.verify(version_id, verifier=_raise_callback_error)
                return self._update_manager.verify(version_id, verifier=lambda _snapshot: False)
            return self._update_manager.verify(version_id, verifier=lambda _snapshot: True)

    @_resmgr_locked
    def commit_update(self, version_id: str) -> dict[str, Any]:
        return self._update_manager.commit(version_id)

    @_resmgr_locked
    def rollback_update(self, version_id: str | None = None) -> dict[str, Any]:
        return self._update_manager.rollback(version_id)

    @_resmgr_locked
    def boot_check_update(self) -> dict[str, Any]:
        return self._update_manager.boot_check()

    @_resmgr_locked
    def update_status(self, version_id: str | None = None) -> dict[str, Any]:
        return self._update_manager.status(version_id)

    @_resmgr_locked
    def list_updates(self) -> list[str]:
        return self._update_manager.list_versions()

    @_resmgr_locked
    def _apply_snapshot_accounting(self, operation_id: str, delta: int) -> None:
        self._apply_accounting_operation(operation_id, "snapshot", delta)

    @_resmgr_locked
    def _apply_gc_accounting(self, operation_id: str, delta: int) -> None:
        self._apply_accounting_operation(operation_id, "gc", delta)

    @_resmgr_locked
    def _apply_accounting_operation(self, operation_id: str, domain: str, delta: int) -> None:
        if not operation_id or not isinstance(operation_id, str):
            raise ValueError("accounting operation_id must be non-empty")
        if isinstance(delta, bool) or not isinstance(delta, int):
            raise TypeError("accounting delta must be an integer")
        if domain not in ("snapshot", "gc"):
            raise ValueError(f"unknown accounting domain: {domain}")
        def apply() -> None:
            current = self._snapshot_bytes if domain == "snapshot" else self._gc_bytes
            if current + delta < 0:
                raise ValueError("accounting operation would make usage negative")
            if domain == "snapshot":
                self._snapshot_bytes += delta
            else:
                self._gc_bytes += delta
        self._operation_lifecycle.apply_once(
            operation_id, domain, "delta", delta, apply)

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
                        now: float | None = None,
                        operation_id: str | None = None) -> dict[str, Any]:
        return self._snapshot_store.create(name=name, manifests=manifests,
                                         cost_bytes=cost_bytes, retention=retention,
                                         owner=owner, now=now, operation_id=operation_id)

    @_resmgr_locked
    def restore_snapshot(self, snapshot_id: str, now: float | None = None) -> dict[str, Any]:
        return self._snapshot_store.restore(snapshot_id, now=now)

    @_resmgr_locked
    def delete_snapshot(self, snapshot_id: str) -> dict[str, Any]:
        return self._snapshot_store.delete(snapshot_id)

    @_resmgr_locked
    def prune_snapshots(self, *, retention: str = "auto", budget_bytes: int,
                        now: float | None = None) -> list[str]:
        return self._snapshot_store.prune(retention=retention, budget_bytes=budget_bytes, now=now)

    @_resmgr_locked
    def snapshot_status(self) -> dict[str, Any]:
        return {
            "total_cost_bytes": self._snapshot_store.total_cost_bytes(),
            "snapshot_bytes": self._snapshot_bytes,
            "snapshots": self._snapshot_store.list_snapshots(),
        }

    @_resmgr_locked
    def list_snapshots(self, retention: str | None = None) -> list[dict[str, Any]]:
        return self._snapshot_store.list_snapshots(retention=retention)

    # ------------------------------------------------------------------ #
    # scrub (vol 6 §8.1)
    # ------------------------------------------------------------------ #
    @_resmgr_locked
    def register_scrub_blob(self, *, blob_id: str, data: bytes, tier: str = "capacity",
                            durable: bool = False, last_read: float = 0.0,
                            replicas=None, expected_hash=None) -> dict[str, Any]:
        return self._scrubber.register(blob_id=blob_id, data=data, tier=tier,
                                      durable=durable, last_read=last_read,
                                      replicas=replicas, expected_hash=expected_hash)

    @_resmgr_locked
    def unregister_scrub_blob(self, blob_id: str) -> bool:
        return self._scrubber.unregister(blob_id)

    def scrub_tick(self, now: float | None = None) -> list[dict[str, Any]]:
        # Scrubber releases this RLock around extension callbacks and validates
        # per-blob generation tokens before committing their results.
        with self._lock:
            return self._scrubber.tick(now=now, coordination_lock=self._lock)

    def scrub_all(self, max_ticks: int = 100000) -> dict[str, int]:
        if not isinstance(max_ticks, int) or isinstance(max_ticks, bool) or max_ticks < 0:
            raise ValueError("max_ticks must be a non-negative integer")
        for _ in range(max_ticks):
            with self._lock:
                active = [bid for bid in self._scrubber._order
                          if bid in self._scrubber.blobs
                          and not self._scrubber.blobs[bid].quarantined]
                if not active or all(self._scrubber.blobs[bid].last_scrubbed is not None
                                     for bid in active):
                    break
            self.scrub_tick()
        return self.scrub_status()["stats"]

    @_resmgr_locked
    def scrub_status(self) -> dict[str, Any]:
        return self._scrubber.status()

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
        return self._gc.register_blob(blob_id=blob_id, size=size)

    @_resmgr_locked
    def gc_unregister_blob(self, blob_id: str) -> bool:
        return self._gc.unregister_blob(blob_id)

    @_resmgr_locked
    def gc_add_root(self, root_id: str, blob_ids: list[str] | None = None) -> dict[str, Any]:
        return self._gc.add_root(root_id=root_id, blob_ids=blob_ids)

    @_resmgr_locked
    def gc_remove_root(self, root_id: str) -> dict[str, Any]:
        return self._gc.remove_root(root_id=root_id)

    @_resmgr_locked
    def gc_add_blob_to_root(self, root_id: str, blob_id: str) -> dict[str, Any]:
        return self._gc.add_blob_to_root(root_id=root_id, blob_id=blob_id)

    @_resmgr_locked
    def gc_remove_blob_from_root(self, root_id: str, blob_id: str) -> dict[str, Any]:
        return self._gc.remove_blob_from_root(root_id=root_id, blob_id=blob_id)

    @_resmgr_locked
    def gc_mark(self) -> set[str]:
        return self._gc.mark()

    @_resmgr_locked
    def gc_sweep(self) -> list[str]:
        return self._gc.sweep()

    @_resmgr_locked
    def gc_collect(self, now: float | None = None) -> list[str]:
        return self._gc.collect(now=now)

    @_resmgr_locked
    def gc_status(self) -> dict[str, Any]:
        return self._gc.status()

    @_resmgr_locked
    def gc_list_candidates(self) -> list[dict[str, Any]]:
        return self._gc.list_candidates()

    # ------------------------------------------------------------------ #
    # encryption key rotation (vol 6 §9)
    # ------------------------------------------------------------------ #
    @_resmgr_locked
    def rotate_keys(self, *, scope: str, old_key: str, new_key: str,
                    objects: list[KeyedObject], **kw: Any) -> dict[str, Any]:
        """Submit detached authoritative objects; mirror terminal state to legacy inputs."""
        if not isinstance(objects, list) or any(type(obj) is not KeyedObject for obj in objects):
            raise TypeError("objects must be a list of KeyedObject instances")
        if len({id(obj) for obj in objects}) != len(objects):
            raise ValueError("the same KeyedObject instance cannot appear more than once")
        object_ids = [obj.obj_id for obj in objects]
        if any(not isinstance(obj_id, str) or not obj_id for obj_id in object_ids):
            raise ValueError("every KeyedObject must have a non-empty obj_id")
        if len(set(object_ids)) != len(object_ids):
            raise ValueError("KeyedObject obj_id values must be unique")
        caller_targets = tuple(objects)
        owned_objects = [replace(obj) for obj in caller_targets]
        job = self._key_rotation.create_job(scope=scope, old_key=old_key,
                                          new_key=new_key, objects=owned_objects, **kw)
        self._key_rotation_compat_targets[job.job_id] = caller_targets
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

    def _sync_key_rotation_compat_targets(self, job_id: str) -> None:
        job = self._key_rotation.jobs.get(job_id)
        if job is None or job.state.value not in {
            "completed", "failed", "cancelled", "rolled_back"
        }:
            return
        targets = self._key_rotation_compat_targets.pop(job_id, ())
        for target, owned in zip(targets, job.objects):
            target.key_id = owned.key_id
            target.rotated = owned.rotated
            target.rotated_bytes = owned.rotated_bytes
            target.verified = owned.verified

    @_resmgr_locked
    def tick_key_rotation(self) -> list[str]:
        progressed = self._key_rotation.tick()
        for job_id in self._key_rotation.list_jobs():
            self._sync_key_rotation_compat_targets(job_id)
        return progressed

    def run_key_rotation(self, job_id: str, max_ticks: int = 100000) -> str:
        """Run key rotation one bounded tick per parent-lock acquisition."""
        if isinstance(max_ticks, bool) or not isinstance(max_ticks, int) or max_ticks < 0:
            raise ValueError("max_ticks must be a non-negative integer")
        terminal = {"completed", "failed", "cancelled", "rolled_back"}
        with self._lock:
            if job_id not in self._key_rotation.jobs:
                raise KeyError(job_id)
        for _ in range(max_ticks):
            with self._lock:
                job = self._key_rotation.jobs.get(job_id)
                if job is None:
                    raise KeyError(job_id)
                if job.state.value in terminal:
                    self._sync_key_rotation_compat_targets(job_id)
                    return job.state.value
                self._key_rotation.tick()
                for completed_id in self._key_rotation.list_jobs():
                    self._sync_key_rotation_compat_targets(completed_id)
        with self._lock:
            job = self._key_rotation.jobs.get(job_id)
            if job is None:
                raise KeyError(job_id)
            self._sync_key_rotation_compat_targets(job_id)
            return job.state.value

    @_resmgr_locked
    def pause_key_rotation(self, job_id: str) -> bool:
        return self._key_rotation.pause(job_id)

    @_resmgr_locked
    def resume_key_rotation(self, job_id: str) -> bool:
        return self._key_rotation.resume(job_id)

    @_resmgr_locked
    def cancel_key_rotation(self, job_id: str) -> bool:
        cancelled = self._key_rotation.cancel(job_id)
        self._sync_key_rotation_compat_targets(job_id)
        return cancelled

    @_resmgr_locked
    def key_rotation_status(self, job_id: str) -> dict[str, Any]:
        return self._key_rotation.status(job_id)

    @_resmgr_locked
    def list_key_rotations(self) -> list[str]:
        return self._key_rotation.list_jobs()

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
        return self._events.emit(event_type=event_type, title=title, detail=detail,
                                dedup_key=dedup_key, decision_refs=decision_refs,
                                extra=extra, now=now)

    @_resmgr_locked
    def acknowledge_event(self, event_id: str, now: float | None = None) -> dict[str, Any]:
        return self._events.acknowledge(event_id, now=now)

    @_resmgr_locked
    def list_events(self, *, acknowledged: bool | None = None,
                    event_type: str | None = None) -> list[dict[str, Any]]:
        return self._events.list_events(acknowledged=acknowledged, event_type=event_type)

    @_resmgr_locked
    def active_event_count(self) -> int:
        return self._events.active_count()

    @_resmgr_locked
    def get_event(self, event_id: str):
        return self._events.get(event_id)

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
