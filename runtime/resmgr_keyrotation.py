"""ResMgr KeyRotation orchestration and caller-compatibility coordination.

The coordinator deliberately owns no lock. Its caller (ResMgr) must hold the
single parent RLock for every operation that mutates manager or compatibility
state. The legacy runtime.keyrotation module remains the job-engine API.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Callable

from runtime.keyrotation import KeyRotationCapacityError, KeyRotationManager, KeyedObject


class ResMgrKeyRotationCoordinator:
    """Coordinate detached jobs, callback wiring and terminal caller write-back."""

    def __init__(self, manager: KeyRotationManager,
                 record: Callable[..., Any]) -> None:
        self.manager = manager
        self._record = record
        self.compat_targets: dict[str, tuple[KeyedObject, ...]] = {}

    def submit(self, *, scope: str, old_key: str, new_key: str,
               objects: list[KeyedObject], **kw: Any) -> dict[str, Any]:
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
        try:
            job_id = self.manager.submit_job(scope=scope, old_key=old_key,
                                             new_key=new_key, objects=owned_objects, **kw)
        except KeyRotationCapacityError as exc:
            return {"ok": False, "reason": str(exc)}
        # Publish caller refs only after manager admission succeeds.
        self.compat_targets[job_id] = caller_targets
        callbacks_set = self.manager.set_callbacks(
            job_id,
            on_commit=lambda j: self._record("keyrotation.commit", trigger="commit",
                inputs={"job_id": j.job_id, "scope": scope, "objects": len(j.objects)},
                from_state=old_key, to_state=new_key, result="committed", reversible=True),
            on_rollback=lambda j: self._record("keyrotation.rollback", trigger="rollback",
                inputs={"job_id": j.job_id, "scope": scope, "reason": j.error},
                from_state=new_key, to_state=old_key, result="rolled_back", reversible=True),
        )
        if not callbacks_set:
            self.compat_targets.pop(job_id, None)
            self.manager.cancel(job_id)
            self.manager.acknowledge_terminal(job_id)
            return {"ok": False, "reason": "key rotation callback registration failed"}
        self._record("keyrotation.schedule", trigger="schedule", inputs={
            "job_id": job_id, "scope": scope, "objects": len(objects),
        }, from_state=old_key, to_state=new_key, result="scheduled", reversible=True)
        return {"ok": True, "job_id": job_id, "scope": scope,
                "objects": len(objects)}

    def sync_terminal(self, job_id: str) -> None:
        outcomes = self.manager.terminal_object_results(job_id)
        if outcomes is None:
            return
        targets = self.compat_targets.pop(job_id, ())
        for target, owned in zip(targets, outcomes):
            target.key_id = owned.key_id
            target.rotated = owned.rotated
            target.rotated_bytes = owned.rotated_bytes
            target.verified = owned.verified

    def sync_all_terminal(self) -> None:
        for job_id in self.manager.list_jobs():
            self.sync_terminal(job_id)

    def tick(self) -> list[str]:
        progressed = self.manager.tick()
        self.sync_all_terminal()
        return progressed

    def pause(self, job_id: str) -> bool:
        return self.manager.pause(job_id)

    def resume(self, job_id: str) -> bool:
        return self.manager.resume(job_id)

    def cancel(self, job_id: str) -> bool:
        result = self.manager.cancel(job_id)
        self.sync_terminal(job_id)
        return result

    def status(self, job_id: str) -> dict[str, Any]:
        return self.manager.status(job_id)

    def list_jobs(self) -> list[str]:
        return self.manager.list_jobs()

    def acknowledge_terminal(self, job_id: str) -> bool:
        if job_id in self.compat_targets:
            return False
        return self.manager.acknowledge_terminal(job_id)
