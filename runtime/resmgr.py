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
import hashlib
from dataclasses import replace
from functools import wraps
import os
import time
import uuid
from copy import deepcopy
from pathlib import Path
from typing import Any, Callable

try:
    import psutil
    _PSUTIL = True
except ImportError:  # pragma: no cover
    psutil = None  # type: ignore[assignment]
    _PSUTIL = False

from runtime.resmgr_evidence import DecisionRecord, JsonlDecisionSink, JsonlEventStore
from runtime.migration import MigrationScheduler, MigrationJob
from runtime.quarantine import QuarantineZone
from runtime.update import UpdateManager
from runtime.snapshot import SnapshotStore
from runtime.scrub import Scrubber, RepairProposal, ScrubBlob
from runtime.gc import GCManager
from runtime.keyrotation import KeyRotationManager, KeyedObject
from runtime.resmgr_keyrotation import ResMgrKeyRotationCoordinator
from runtime.resmgr_migration import ResMgrMigrationCoordinator
from runtime.events import EventManager, EventType
from runtime.operation_lifecycle import OperationLifecycleLedger
from runtime.capacity_ledger import CapacityLedger, CapacityLedgerError
from runtime.resmgr_contracts import ObjectPlacementRecord
from runtime.resmgr_accounting import ResMgrAccountingPort
from runtime.resmgr_diagnostics import DecisionQueryService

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
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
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
                 scrub_repair_stage_fn: Callable[[ScrubBlob, ScrubBlob], RepairProposal | None] | None = None,
                 decision_sink: Any = None,
                 operation_evidence_limit: int = 65536,
                 operation_evidence_compensation_reserve: int | None = None,
                 key_rotation_max_active_jobs: int = 16,
                 key_rotation_max_retained_jobs: int = 1024,
                 key_rotation_max_active_payload_bytes: int = 256 * 1024 * 1024,
                 key_rotation_max_retained_objects: int = 65536,
                 key_rotation_max_objects_per_job: int = 4096,
                 migration_max_active_jobs: int | None = None,
                 migration_max_retained_jobs: int | None = None,
                 migration_max_job_payload_bytes: int | None = None,
                 migration_max_retained_payload_bytes: int | None = None) -> None:
        import threading
        self._lock = threading.RLock()
        self.root = Path(root) if root is not None else None
        self._decisions_path = (self.root / "decisions.jsonl") if self.root is not None else None
        self._decision_sink = decision_sink or JsonlDecisionSink(self._decisions_path)
        self._decision_queries = DecisionQueryService(self._decisions_path)
        from runtime.resmgr_evidence import AppendReceipt, AppendStatus
        self._last_decision_append = AppendReceipt(AppendStatus.NOT_CONFIGURED)
        from runtime.resmgr_evidence import EvidencePinRegistry
        self._evidence_pins = EvidencePinRegistry()

        if raw_capacity_bytes is not None:
            observed_capacity = int(raw_capacity_bytes)
        elif _PSUTIL:
            try:
                observed_capacity = int(psutil.disk_usage("/").total)
            except OSError:
                observed_capacity = int(psutil.virtual_memory().total)
        else:
            observed_capacity = 0

        # CapacityLedger is the sole owner of C/U/R/P/X and placement state.
        # ResMgr remains the synchronization owner and compatibility facade.
        self._ledger = CapacityLedger(observed_capacity)
        self._overrides: dict[str, dict[str, Any]] = {}  # obj_id -> {tier, expires_at}
        self._signals: dict[str, int] = {}  # component/signal -> severity 0/1/2
        migration_limits = {
            "max_active_jobs": migration_max_active_jobs,
            "max_retained_jobs": migration_max_retained_jobs,
            "max_job_payload_bytes": migration_max_job_payload_bytes,
            "max_retained_payload_bytes": migration_max_retained_payload_bytes,
        }
        migration_limits = {key: value for key, value in migration_limits.items() if value is not None}
        if migration_scheduler is None:
            self._migration_scheduler = MigrationScheduler(
                decisions_path=self._decisions_path, **migration_limits)
        else:
            if not isinstance(migration_scheduler, MigrationScheduler):
                raise TypeError("migration_scheduler must be a MigrationScheduler")
            if not migration_scheduler.is_empty():
                raise ValueError(
                    "injected MigrationScheduler must be empty; submit jobs through ResMgr"
                )
            # Clone the empty configuration so the caller cannot retain a
            # second mutable reference to ResMgr-owned scheduler state.
            self._migration_scheduler = deepcopy(migration_scheduler)
            self._migration_scheduler.set_decisions_path(self._decisions_path)
            if migration_limits:
                for key, value in migration_limits.items():
                    MigrationScheduler._positive_limit(key, value)
                    setattr(self._migration_scheduler, key, value)
        self._recyclable: list[str] = []
        # In-process idempotency ledger for child accounting callbacks.
        self._operation_lifecycle = OperationLifecycleLedger(
            max_records=operation_evidence_limit,
            compensation_reserve=operation_evidence_compensation_reserve,
        )
        from runtime.child_operation_journal import ChildOperationJournal
        self._migration_operation_journal = ChildOperationJournal("migration")
        self._migration_coordinator = ResMgrMigrationCoordinator(
            self._migration_scheduler, self._lock, self._ledger,
            self._operation_lifecycle, self._migration_operation_journal,
            lambda *args, **kwargs: self._record(*args, **kwargs),
        )
        from runtime.quarantine import QuarantineZone
        self._quarantine = QuarantineZone(
            capacity_bytes=QuarantineZone.default_cap(self._ledger.raw_capacity_bytes),
            decisions_path=self._decisions_path, decision_sink=self._decision_sink)
        self._accounting_port = ResMgrAccountingPort(
            self._ledger, self._operation_lifecycle,
            quarantine_bytes_provider=lambda: self._quarantine.used_bytes(),
            transfer_effect=self._apply_quarantine_transfer,
        )
        self._update_manager = UpdateManager(
            decisions_path=self._decisions_path,
            accounting_port=self._accounting_port,
            decision_sink=self._decision_sink,
        )
        self._snapshot_store = SnapshotStore(
            capacity_bytes=self._ledger.raw_capacity_bytes,
            decisions_path=self._decisions_path,
            accounting_port=self._accounting_port,
            decision_sink=self._decision_sink,
        )
        self._scrubber = Scrubber(
            decisions_path=self._decisions_path,
            rate_per_tick=4,
            repair_stage_fn=scrub_repair_stage_fn,
            signal_fn=self.report_signal,
            decision_sink=self._decision_sink,
        )
        self._gc = GCManager(
            capacity_bytes=self._ledger.raw_capacity_bytes,
            decisions_path=self._decisions_path,
            accounting_port=self._accounting_port,
            decision_sink=self._decision_sink,
        )
        self._key_rotation = KeyRotationManager(
            decisions_path=self._decisions_path,
            decision_sink=self._decision_sink,
            max_active_jobs=key_rotation_max_active_jobs,
            max_retained_jobs=key_rotation_max_retained_jobs,
            max_active_payload_bytes=key_rotation_max_active_payload_bytes,
            max_retained_objects=key_rotation_max_retained_objects,
            max_objects_per_job=key_rotation_max_objects_per_job,
        )
        self._key_rotation_coordinator = ResMgrKeyRotationCoordinator(
            self._key_rotation, lambda *args, **kwargs: self._record(*args, **kwargs),
        )
        # Compatibility alias retained for existing white-box consumers.
        self._key_rotation_compat_targets = self._key_rotation_coordinator.compat_targets
        _events_path = (self.root / "events.jsonl") if self.root is not None else None
        self._events = EventManager(
            decisions_path=self._decisions_path,
            events_path=_events_path,
            decision_sink=self._decision_sink,
            event_store=JsonlEventStore(_events_path),
        )

    # Legacy private field projections. Mutations route into the ledger;
    # `_objects` is a detached snapshot and cannot mutate authoritative state.
    @property
    def _raw_capacity(self) -> int:
        return self._ledger.raw_capacity_bytes

    @_raw_capacity.setter
    def _raw_capacity(self, value: int) -> None:
        self._ledger.set_raw_capacity(value)

    @property
    def _objects(self) -> dict[str, dict[str, Any]]:
        return self._ledger.legacy_object_dict_snapshot()

    @property
    def _inflight(self) -> int:
        return self._ledger.inflight_bytes()

    @_inflight.setter
    def _inflight(self, value: int) -> None:
        self._ledger.set_legacy_inflight_bytes(value)

    @property
    def _freeze(self) -> bool:
        return self._ledger.frozen

    @_freeze.setter
    def _freeze(self, value: bool) -> None:
        self._ledger.set_frozen(value)

    @property
    def _isolation_bytes(self) -> int:
        return self._ledger.isolation_bytes

    @_isolation_bytes.setter
    def _isolation_bytes(self, value: int) -> None:
        self._ledger.isolation_bytes = value

    @property
    def _swap_persistent_bytes(self) -> int:
        return self._ledger.swap_persistent_bytes

    @_swap_persistent_bytes.setter
    def _swap_persistent_bytes(self, value: int) -> None:
        self._ledger.swap_persistent_bytes = value

    @property
    def _committed_update_bytes(self) -> int:
        return self._ledger.committed_update_bytes

    @property
    def _snapshot_bytes(self) -> int:
        return self._ledger.snapshot_bytes

    @property
    def _gc_bytes(self) -> int:
        return self._ledger.gc_bytes

    # Child managers are owned privately. Public compatibility names expose
    # detached, read-only diagnostics only; mutations must use ResMgr methods.
    @property
    def migration_scheduler(self) -> _ReadOnlyChildView:
        return _ReadOnlyChildView(self._migration_scheduler, self._lock,
                                  methods=("list_jobs", "status", "capacity"))

    @property
    def quarantine(self) -> _ReadOnlyChildView:
        return _ReadOnlyChildView(self._quarantine, self._lock, methods=("used_bytes", "available_bytes", "list_items", "get_snapshot", "capacity_snapshot"))

    @property
    def update_manager(self) -> _ReadOnlyChildView:
        return _ReadOnlyChildView(self._update_manager, self._lock, methods=("status", "list_versions"), fields=("current", "versions", "generations"))

    @property
    def snapshot_store(self) -> _ReadOnlyChildView:
        return _ReadOnlyChildView(self._snapshot_store, self._lock, methods=("total_cost_bytes", "list_snapshots", "get"))

    @property
    def scrubber(self) -> _ReadOnlyChildView:
        return _ReadOnlyChildView(self._scrubber, self._lock, methods=("status", "has_pending_initial_scrub"))

    @property
    def gc(self) -> _ReadOnlyChildView:
        return _ReadOnlyChildView(self._gc, self._lock, methods=("status", "list_candidates"))

    @property
    def key_rotation(self) -> _ReadOnlyChildView:
        return _ReadOnlyChildView(self._key_rotation, self._lock,
                                  methods=("status", "list_jobs", "terminal_object_results", "capacity"))

    @property
    def events(self) -> _ReadOnlyChildView:
        return _ReadOnlyChildView(self._events, self._lock, methods=("list_events", "active_count", "get"))

    # ------------------------------------------------------------------ #
    # capacity primitives
    # ------------------------------------------------------------------ #
    @_resmgr_locked
    def raw_capacity(self) -> int:
        return self._ledger.raw_capacity_bytes

    @_resmgr_locked
    def set_raw_capacity(self, c: int) -> None:
        self._ledger.set_raw_capacity(c)
        self._record("resmgr.capacity.set_raw", trigger="set_raw_capacity",
                     inputs={"raw_capacity_bytes": self._raw_capacity},
                     from_state="n/a", to_state="n/a", result="ok", reversible=True)

    @_resmgr_locked
    def _reserved_system(self) -> int:
        return self._ledger.reserved_bytes(self._quarantine.used_bytes())

    @_resmgr_locked
    def used_bytes(self) -> int:
        return self._ledger.used_bytes()

    @_resmgr_locked
    def has_object(self, obj_id: str) -> bool:
        """Return whether an object is currently present in the resource ledger."""
        return self._ledger.has_object(obj_id)

    @_resmgr_locked
    def regenerable_bytes(self) -> int:
        return self._ledger.regenerable_bytes()

    @_resmgr_locked
    def reserved_bytes(self) -> int:
        return self._ledger.reserved_bytes(self._quarantine.used_bytes())

    @_resmgr_locked
    def inflight_bytes(self) -> int:
        return self._ledger.inflight_bytes()

    @_resmgr_locked
    def free_raw_bytes(self) -> int:
        return self._ledger.free_raw_bytes(self._quarantine.used_bytes())

    @_resmgr_locked
    def available_bytes(self) -> int:
        # A = C - U - R - P  (X deliberately excluded)
        return self._ledger.available_bytes(self._quarantine.used_bytes())

    @_resmgr_locked
    def account(self) -> dict[str, Any]:
        snapshot = self._ledger.snapshot(self._quarantine.used_bytes())
        return {
            "raw_capacity_bytes": snapshot.raw_capacity_bytes,
            "used_bytes": snapshot.used_bytes,
            "reserved_bytes": snapshot.reserved_bytes,
            "inflight_bytes": snapshot.inflight_bytes,
            "regenerable_bytes": snapshot.regenerable_bytes,
            "free_raw_bytes": snapshot.free_raw_bytes,
            "available_bytes": snapshot.available_bytes,
            "conservation_ok": snapshot.conservation_ok,
            "frozen": snapshot.frozen,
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
        try:
            receipt = self._decision_sink.append(DecisionRecord(
                actor=actor, rule=rule, trigger=trigger,
                from_state=from_state, to_state=to_state, inputs=inputs,
                result=result, reversible=reversible, policy_id="PO_RESOURCE",
            ))
        except Exception as exc:  # injected sink failure is diagnostic, not operation authority
            from runtime.resmgr_evidence import AppendReceipt, AppendStatus
            receipt = AppendReceipt(AppendStatus.FAILED,
                                    error=f"{type(exc).__name__}: {exc}")
        # Diagnostic evidence failure is observable but does not turn an already
        # applied resource transition into a false operation failure.
        self._last_decision_append = receipt
        return receipt.record_id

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
        available_before = self.available_bytes()
        placement = self._ledger.place(
            ObjectPlacementRecord(
                object_id=obj_id, size_bytes=int(size), regenerable=regenerable,
                intent=intent, tier=tier, placement_rule=placement_rule,
            ), self._quarantine.used_bytes(),
        )
        if not placement.ok:
            if placement.error_code == "MS_E_NOSPACE":
                self._record("resmgr.place", trigger="place", inputs={
                    "obj": obj_id, "intent": intent, "size": size,
                    "available_bytes": available_before,
                }, from_state="none", to_state="none",
                    result="MS_E_NOSPACE", reversible=True)
                return {"ok": False, "reason": "MS_E_NOSPACE", "tier": None}
            return {"ok": False, "reason": placement.reason or "object already registered"}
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
        o = self._ledger.get_object(obj_id)
        if o is None:
            return {"ok": False, "reason": "unknown object"}
        from_tier = o.tier
        self._ledger.update_tier(obj_id, to_tier)
        self._record("resmgr.migrate", trigger="migrate", inputs={
            "obj": obj_id, "from": from_tier, "to": to_tier, "size": o.size_bytes,
        }, from_state=from_tier, to_state=to_tier, result="migrated", reversible=True)
        return {"ok": True, "obj": obj_id, "from": from_tier, "to": to_tier}

    @_resmgr_locked
    def schedule_migration(self, obj_id: str, to_tier: str, data: bytes, **kw: Any) -> dict[str, Any]:
        """Schedule a background migration job (vol 6 §3.4). Returns job_id."""
        return self._migration_coordinator.schedule_migration(obj_id, to_tier, data, **kw)

    def _execute_migration_callbacks(self, actions: list[dict[str, Any]]) -> list[str]:
        """Compatibility delegate; orchestration lives in the migration coordinator."""
        return self._migration_coordinator.execute_callbacks(actions)

    def tick_migrations(self, now: float | None = None) -> list[str]:
        return self._migration_coordinator.tick_migrations(now)

    @_resmgr_locked
    def migration_status(self, job_id: str) -> dict[str, Any]:
        return self._migration_scheduler.status(job_id)

    @_resmgr_locked
    def migration_capacity(self) -> dict[str, int]:
        return self._migration_scheduler.capacity()

    @_resmgr_locked
    def acknowledge_migration(self, job_id: str) -> bool:
        """Explicitly discard an eligible terminal migration history record."""
        return self._migration_scheduler.acknowledge_terminal(job_id)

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
            initial = self._migration_scheduler.status(job_id)
            if not initial.get("ok"):
                raise KeyError(job_id)

        terminal = {"completed", "failed", "cancelled", "rolled_back"}
        for _ in range(max_ticks):
            with self._lock:
                state = self._migration_scheduler.status(job_id)
                if not state.get("ok"):
                    raise KeyError(job_id)
                if state["state"] in terminal:
                    return state["state"]
                # One bounded prepare/execute/finalize tick; callbacks execute
                # after the prepare lock is released.
                pass
            self.tick_migrations()

        with self._lock:
            state = self._migration_scheduler.status(job_id)
            if not state.get("ok"):
                raise KeyError(job_id)
            return state["state"]

    @_resmgr_locked
    def pause_migration(self, job_id: str) -> bool:
        return self._migration_scheduler.pause(job_id)

    @_resmgr_locked
    def resume_migration(self, job_id: str) -> bool:
        return self._migration_scheduler.resume(job_id)

    def cancel_migration(self, job_id: str) -> bool:
        return self._migration_coordinator.cancel_migration(job_id)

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
        ledger_result = self._ledger.reclaim(tuple(obj_ids))
        freed = ledger_result.freed_bytes
        reclaimed = list(ledger_result.reclaimed)
        skipped = list(ledger_result.skipped)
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
        try:
            self._ledger.reserve_legacy(
                int(size), self._quarantine.used_bytes(), R_CAP_RATIO
            )
        except CapacityLedgerError as exc:
            if exc.code == "FROZEN":
                self._record("resmgr.reserve", trigger="reserve", inputs={
                    "size": size, "ttl": ttl, "actor": actor, "frozen": True,
                }, from_state="frozen", to_state="frozen", result="MS_E_NOSPACE",
                    reversible=True)
                return {"ok": False, "reason": "MS_E_NOSPACE", "frozen": True}
            if exc.code == "RESERVED_CAP":
                self._record("resmgr.reserve", trigger="reserve", inputs={
                    "size": size, "ttl": ttl, "actor": actor,
                    "reserved_bytes": self.reserved_bytes(), "cap_ratio": R_CAP_RATIO,
                }, from_state="over_cap", to_state="over_cap", result="MS_E_NOSPACE",
                    reversible=True)
                return {"ok": False, "reason": "MS_E_NOSPACE", "over_reserved_cap": True}
            self._record("resmgr.reserve", trigger="reserve", inputs={
                "size": size, "ttl": ttl, "actor": actor,
                "available_bytes": self.available_bytes(),
            }, from_state="insufficient", to_state="insufficient",
                result="MS_E_NOSPACE", reversible=True)
            return {"ok": False, "reason": "MS_E_NOSPACE"}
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
        if amount > self._ledger.legacy_inflight_bytes:
            self._record("resmgr.release_reservation", trigger="release", inputs={
                "size": amount, "inflight_before": self._inflight,
            }, from_state="committed", to_state="committed",
                result="MS_E_RESERVATION_UNDERFLOW", reversible=True)
            return {"ok": False, "reason": "MS_E_RESERVATION_UNDERFLOW",
                    "inflight_bytes": self._inflight}
        self._ledger.release_legacy(amount)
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
        if self._ledger.has_object(obj_id):
            self._ledger.update_tier(obj_id, tier)
        self._record("resmgr.override", trigger="override", inputs={
            "obj": obj_id, "tier": tier, "ttl_days": ttl_days,
        }, from_state="auto", to_state=tier, result="overridden", reversible=True)
        return {"ok": True, "obj": obj_id, "tier": tier, "expires_at": expires}

    # ------------------------------------------------------------------ #
    # quarantine / isolation zone (vol 6 §7)
    # ------------------------------------------------------------------ #
    def _apply_quarantine_transfer(self, command) -> None:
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

    def _handoff_quarantine_item(self, item_id: str) -> bool:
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

    @_resmgr_locked
    def quarantine_object(self, obj_id: str, reason: str, owner: str = "",
                          ttl_days: int = 30, now: float | None = None,
                          operation_id: str | None = None,
                          item_id: str | None = None) -> dict[str, Any]:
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
        return {"ok": True, "item_id": item_id, "expires_at": self._quarantine.get_snapshot(item_id).expires_at,
                "operation_id": operation_id, "receipt": receipt}

    @_resmgr_locked
    def restore_quarantine(self, item_id: str, now: float | None = None,
                            operation_id: str | None = None) -> dict[str, Any]:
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

    @_resmgr_locked
    def expire_quarantine(self, now: float | None = None) -> list[str]:
        eligible = self._quarantine.expire(now)
        return [item_id for item_id in eligible
                if self._handoff_quarantine_item(item_id)]

    @_resmgr_locked
    def request_early_quarantine_delete(self, item_id: str,
                                        now: float | None = None) -> dict[str, Any]:
        return self._quarantine.request_early_delete(item_id, now=now)

    @_resmgr_locked
    def early_delete_quarantine(self, item_id: str,
                                now: float | None = None) -> dict[str, Any]:
        if not self._quarantine.early_delete_eligible(item_id, now):
            return self._quarantine.early_delete(item_id, now)
        handed_off = self._handoff_quarantine_item(item_id)
        if handed_off:
            return {"ok": True, "item_id": item_id, "gc_candidate": True}
        item = self._quarantine.get_snapshot(item_id)
        reason = ("still referenced" if item is not None
                  and item.gc_handoff_state == "retained_referenced"
                  else "GC handoff unresolved; item retained")
        return {"ok": False, "reason": reason, "item_id": item_id}

    @_resmgr_locked
    def quarantine_status(self) -> dict[str, Any]:
        return {
            **self._quarantine.capacity_snapshot(),
            "items": self._quarantine.list_items(),
        }

    @_resmgr_locked
    def child_operation_history(self) -> dict[str, tuple[Any, ...]]:
        """Return immutable historical evidence from each child subsystem."""
        return {
            "snapshot": self._snapshot_store.operation_events(),
            "gc": self._gc.operation_events(),
            "update": self._update_manager.operation_events(),
            "migration": self._migration_operation_journal.events(),
            "quarantine": self._quarantine.operation_events(),
        }

    @_resmgr_locked
    def operation_evidence_capacity(self) -> dict[str, int]:
        return self._operation_lifecycle.capacity_snapshot()

    @_resmgr_locked
    def export_operation_evidence(self):
        """Return a detached, content-addressed snapshot of in-process operation evidence."""
        from runtime.resmgr_evidence import OperationEvidenceBundle
        history = self.child_operation_history()
        observations = tuple(
            item for journal in (
                self._snapshot_store.operation_observations(),
                self._gc.operation_observations(),
                self._update_manager.operation_observations(),
                self._migration_operation_journal.observations(),
                self._quarantine.operation_observations(),
            ) for item in journal
        )
        return OperationEvidenceBundle(
            lifecycle_records=self._operation_lifecycle.records(),
            child_events=history, child_observations=observations,
            reconciliation=self.reconcile_operation_lifecycle(),
        )

    @_resmgr_locked
    def pin_operation_evidence(self, bundle) -> str:
        return self._evidence_pins.pin(bundle)

    @_resmgr_locked
    def release_operation_evidence_pin(self, token: str) -> bool:
        return self._evidence_pins.release_pin(token)

    @_resmgr_locked
    def acknowledge_operation_evidence_archive(self, receipt) -> bool:
        return self._evidence_pins.acknowledge_archive(receipt)

    @_resmgr_locked
    def operation_evidence_can_release(self, bundle) -> bool:
        """Whether a matching durable archive receipt exists and no export pin remains.

        This predicate does not itself delete/compact operation evidence.
        """
        return self._evidence_pins.can_release(bundle)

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
            child_sources = (
                self._snapshot_store.operation_observations(),
                self._gc.operation_observations(),
                self._update_manager.operation_observations(),
                self._migration_operation_journal.observations(),
                self._quarantine.operation_observations(),
            )
            by_id = {}
            for observations in child_sources:
                for observation in observations:
                    if observation.operation_id in by_id:
                        raise ValueError("duplicate child operation evidence across managers")
                    by_id[observation.operation_id] = observation
            expected = {record.operation_id for record in self._operation_lifecycle.records()}
            child_observations = tuple(by_id[key] for key in sorted(expected & set(by_id)))
        return OperationReconciliationCoordinator().reconcile(
            self._operation_lifecycle.records(), tuple(child_observations or ()),
            transaction_phases=phase_map)

    # ------------------------------------------------------------------ #
    # atomic update (vol 6 §6)
    # ------------------------------------------------------------------ #
    @_resmgr_locked
    def stage_update(self, *, roots: dict[str, str], data: bytes,
                     version_id: str | None = None, size: int | None = None) -> dict[str, Any]:
        return self._update_manager.stage(roots=roots, data=data,
                                        version_id=version_id, size=size)

    def verify_update(self, version_id: str, verifier=None) -> dict[str, Any]:
        """Verify with detached snapshot; external verifier runs outside parent lock."""
        if verifier is None:
            with self._lock:
                return self._update_manager.verify(version_id)

        with self._lock:
            snapshot, token, error = self._update_manager.capture_verification_snapshot(version_id)
            if error is not None:
                return error

        callback_error = None
        try:
            accepted = bool(verifier(snapshot))
        except Exception as exc:  # noqa: BLE001
            accepted = False
            callback_error = str(exc)

        with self._lock:
            return self._update_manager.apply_verification_result(
                version_id, token, accepted, callback_error=callback_error
            )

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
                if not self._scrubber.has_pending_initial_scrub():
                    break
            self.scrub_tick()
        return self.scrub_status()["stats"]

    @_resmgr_locked
    def scrub_status(self) -> dict[str, Any]:
        return self._scrubber.status()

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
        return self._key_rotation_coordinator.submit(
            scope=scope, old_key=old_key, new_key=new_key, objects=objects, **kw,
        )

    def _sync_key_rotation_compat_targets(self, job_id: str) -> None:
        self._key_rotation_coordinator.sync_terminal(job_id)

    @_resmgr_locked
    def tick_key_rotation(self) -> list[str]:
        return self._key_rotation_coordinator.tick()

    def run_key_rotation(self, job_id: str, max_ticks: int = 100000) -> str:
        """Run one bounded tick per parent-lock acquisition; coordinator owns no lock."""
        if isinstance(max_ticks, bool) or not isinstance(max_ticks, int) or max_ticks < 0:
            raise ValueError("max_ticks must be a non-negative integer")
        terminal = {"completed", "failed", "cancelled", "rolled_back"}
        with self._lock:
            initial = self._key_rotation_coordinator.status(job_id)
            if not initial.get("ok"):
                raise KeyError(job_id)
        for _ in range(max_ticks):
            with self._lock:
                state = self._key_rotation_coordinator.status(job_id)
                if not state.get("ok"):
                    raise KeyError(job_id)
                if state["state"] in terminal:
                    self._key_rotation_coordinator.sync_terminal(job_id)
                    return state["state"]
                self._key_rotation_coordinator.tick()
        with self._lock:
            state = self._key_rotation_coordinator.status(job_id)
            if not state.get("ok"):
                raise KeyError(job_id)
            self._key_rotation_coordinator.sync_terminal(job_id)
            return state["state"]

    @_resmgr_locked
    def pause_key_rotation(self, job_id: str) -> bool:
        return self._key_rotation_coordinator.pause(job_id)

    @_resmgr_locked
    def resume_key_rotation(self, job_id: str) -> bool:
        return self._key_rotation_coordinator.resume(job_id)

    @_resmgr_locked
    def cancel_key_rotation(self, job_id: str) -> bool:
        return self._key_rotation_coordinator.cancel(job_id)

    @_resmgr_locked
    def key_rotation_status(self, job_id: str) -> dict[str, Any]:
        return self._key_rotation_coordinator.status(job_id)

    @_resmgr_locked
    def list_key_rotations(self) -> list[str]:
        return self._key_rotation_coordinator.list_jobs()

    @_resmgr_locked
    def key_rotation_capacity(self) -> dict[str, int]:
        return self._key_rotation_coordinator.manager.capacity()

    @_resmgr_locked
    def acknowledge_key_rotation(self, job_id: str) -> bool:
        """Explicitly release retained terminal history after caller-side archival."""
        return self._key_rotation_coordinator.acknowledge_terminal(job_id)

    # ------------------------------------------------------------------ #
    # diagnostic query (vol 14 §1.2 resmgr.why)
    # ------------------------------------------------------------------ #
    @_resmgr_locked
    def why(self, *, range_seconds: float = 86400.0, now: float | None = None,
            actor: str | None = None, rule: str | None = None,
            limit: int = 200) -> dict[str, Any]:
        return self._decision_queries.why(
            range_seconds=range_seconds, now=now, actor=actor, rule=rule, limit=limit
        )

    @_resmgr_locked
    def explain_decision(self, record_id: str) -> dict[str, Any]:
        return self._decision_queries.explain_decision(record_id)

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
