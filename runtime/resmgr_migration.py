"""ResMgr-specific Migration orchestration; synchronization remains parent-owned."""

from __future__ import annotations

from typing import Any, Callable

from runtime.migration import MigrationCapacityError, MigrationJob, MigrationScheduler


class ResMgrMigrationCoordinator:
    """Coordinate Migration callbacks without creating or owning a lock.

    `parent_lock` is the ResMgr-owned RLock reference. ResMgr remains the sole
    synchronization authority; this coordinator only enters that lock around
    prepare/finalize phases and always runs extension callbacks outside it.
    """

    def __init__(self, scheduler: MigrationScheduler, parent_lock: Any,
                 ledger: Any, operation_lifecycle: Any, operation_journal: Any,
                 record: Callable[..., Any]) -> None:
        self._scheduler = scheduler
        self._parent_lock = parent_lock
        self._ledger = ledger
        self._operation_lifecycle = operation_lifecycle
        self._operation_journal = operation_journal
        self._record = record

    def schedule_migration(self, obj_id: str, to_tier: str, data: bytes,
                           **kw: Any) -> dict[str, Any]:
        """Schedule and wire ResMgr-owned commit/rollback finalize effects.

        Caller is the locked ResMgr compatibility wrapper. No tier mutation is
        published until the scheduler's locked finalize phase.
        """
        if "copier" in kw:
            return {"ok": False, "reason": "custom copier is not supported through ResMgr; use the bounded built-in copy path"}
        obj = self._ledger.get_object(obj_id)
        if obj is None:
            return {"ok": False, "reason": "unknown object"}
        from_tier = obj.tier
        try:
            job_id = self._scheduler.submit_job(
                obj_id=obj_id, from_tier=from_tier, to_tier=to_tier,
                data=data, **kw,
            )
        except MigrationCapacityError as exc:
            return {"ok": False, "reason": str(exc)}

        # Extension callback phase intentionally performs no owner mutation.
        # Authoritative state changes are isolated in finalize hooks below.
        def on_commit_operation(_job: MigrationJob, _operation_id: str) -> None:
            return None

        def on_rollback_operation(_job: MigrationJob, _operation_id: str) -> None:
            return None

        def on_commit_finalize(job: MigrationJob, operation_id: str) -> None:
            def apply_commit() -> None:
                current = self._ledger.get_object(obj_id)
                if current is None:
                    raise RuntimeError("migration target object disappeared")
                if current.tier == from_tier:
                    self._ledger.update_tier(obj_id, to_tier)
                elif current.tier != to_tier:
                    raise RuntimeError("migration target tier changed by another owner")
                self._record("resmgr.migrate", trigger="migrate_commit", inputs={
                    "operation_id": operation_id, "generation": job.generation,
                    "job_id": job.job_id, "obj": obj_id, "from": from_tier,
                    "to": to_tier, "bytes": job.total_bytes,
                }, from_state=from_tier, to_state=to_tier,
                    result="committed", reversible=True)

            self._operation_lifecycle.apply_once(
                operation_id, "migration", "commit", int(job.total_bytes), apply_commit)
            self._operation_journal.append(
                operation_id, "commit", int(job.total_bytes),
                from_state=from_tier, to_state=to_tier,
            )

        def on_rollback_finalize(job: MigrationJob, operation_id: str) -> None:
            commit_id = f"migration:{job.job_id}:g{job.generation}:commit"
            commit_record = self._operation_lifecycle.get(commit_id)
            if self._operation_lifecycle.get(operation_id) is None:
                self._operation_lifecycle.ensure_capacity("compensation")
            if commit_record is not None:
                self._operation_lifecycle.require_compensation(commit_id, operation_id)
                self._operation_lifecycle.begin_compensation(commit_id)

            def apply_rollback() -> None:
                current = self._ledger.get_object(obj_id)
                if current is not None:
                    if current.tier == to_tier:
                        self._ledger.update_tier(obj_id, from_tier)
                    elif current.tier != from_tier:
                        raise RuntimeError("migration rollback rejected stale object tier")
                self._record("resmgr.migrate", trigger="migrate_rollback", inputs={
                    "operation_id": operation_id, "generation": job.generation,
                    "job_id": job.job_id, "obj": obj_id, "from": from_tier,
                    "to": to_tier, "reason": job.rollback_reason or job.error,
                }, from_state=to_tier, to_state=from_tier,
                    result="rolled_back", reversible=True)

            self._operation_lifecycle.apply_once(
                operation_id, "migration", "rollback", int(job.total_bytes),
                apply_rollback, evidence_class="compensation",
            )
            self._operation_journal.append(
                operation_id, "rollback", int(job.total_bytes),
                from_state=to_tier, to_state=from_tier,
                related_operation_id=commit_id if commit_record is not None else None,
            )
            if commit_record is not None:
                self._operation_lifecycle.finish_compensation(commit_id)

        callbacks_set = self._scheduler.set_callbacks(
            job_id,
            on_commit_operation=on_commit_operation,
            on_rollback_operation=on_rollback_operation,
            on_commit_finalize=on_commit_finalize,
            on_rollback_finalize=on_rollback_finalize,
        )
        if not callbacks_set:
            self._scheduler.cancel(job_id)
            return {"ok": False, "reason": "migration callback registration failed"}
        self._record("resmgr.migrate", trigger="migrate_schedule", inputs={
            "job_id": job_id, "obj": obj_id, "from": from_tier,
            "to": to_tier, "bytes": len(data),
        }, from_state=from_tier, to_state=to_tier,
            result="scheduled", reversible=True)
        return {"ok": True, "job_id": job_id, "from": from_tier, "to": to_tier}

    def execute_callbacks(self, actions: list[dict[str, Any]]) -> list[str]:
        """Execute extension code unlocked; finalize each action under parent lock."""
        progressed: list[str] = []
        for action in actions:
            error = self._scheduler.execute_callback(action)
            with self._parent_lock:
                if self._scheduler.finalize_callback(action, error):
                    progressed.append(str(action["job_id"]))
        return progressed

    def tick_migrations(self, now: float | None = None) -> list[str]:
        with self._parent_lock:
            progressed = self._scheduler.tick(now, defer_callbacks=True)
            actions = self._scheduler.take_pending_callbacks()
        progressed.extend(self.execute_callbacks(actions))
        return list(dict.fromkeys(progressed))

    def cancel_migration(self, job_id: str) -> bool:
        with self._parent_lock:
            result = self._scheduler.cancel(job_id, defer_callbacks=True)
            actions = self._scheduler.take_pending_callbacks()
        self.execute_callbacks(actions)
        return result
