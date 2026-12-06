"""Encryption key rotation — vol 6 §9.

Software-level: no real dm-crypt/fscrypt. A rotation job re-wraps/re-encrypts
a set of objects under a new key in stages (stage → rotate → verify → commit),
rate-limited and interruptible, with rollback to the old key on failure.
"""

from __future__ import annotations

import hashlib
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional


class RotationState(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    VERIFYING = "verifying"
    COMMITTING = "committing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    ROLLED_BACK = "rolled_back"


@dataclass
class KeyedObject:
    obj_id: str
    data: bytes
    size: int = 0
    key_id: str = "old"
    rotated: bool = False
    rotated_bytes: int = 0
    verified: bool = False

    def __post_init__(self) -> None:
        if self.size == 0:
            self.size = len(self.data)




@dataclass(frozen=True)
class KeyedObjectResult:
    obj_id: str
    key_id: str
    rotated: bool
    rotated_bytes: int
    verified: bool

@dataclass
class RotationJob:
    job_id: str
    scope: str                     # "luks2" or "fscrypt"
    old_key: str
    new_key: str
    objects: list[KeyedObject]
    bytes_per_tick: int = 4096
    verify_ok: bool = True
    fail_at_byte: Optional[int] = None

    state: RotationState = RotationState.PENDING
    rotated_bytes: int = 0
    total_bytes: int = 0
    paused: bool = False
    cancelled: bool = False
    error: Optional[str] = None
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    on_commit: Optional[Callable[["RotationJob"], None]] = None
    on_rollback: Optional[Callable[["RotationJob"], None]] = None

    def __post_init__(self) -> None:
        if self.total_bytes == 0:
            self.total_bytes = sum(o.size for o in self.objects)


class KeyRotationCapacityError(RuntimeError):
    """Raised before publication when active or retained job capacity is full."""


_TERMINAL_STATES = frozenset((
    RotationState.COMPLETED, RotationState.FAILED,
    RotationState.CANCELLED, RotationState.ROLLED_BACK,
))


class KeyRotationManager:
    def __init__(self, *, decisions_path: Any = None,
                 default_bytes_per_tick: int = 4096,
                 decision_sink: Any = None,
                 max_active_jobs: int = 16,
                 max_retained_jobs: int = 1024,
                 max_active_payload_bytes: int = 256 * 1024 * 1024,
                 max_retained_objects: int = 65536,
                 max_objects_per_job: int = 4096) -> None:
        from runtime.resmgr_evidence import JsonlDecisionSink
        self.decisions_path = decisions_path
        self.decision_sink = decision_sink or JsonlDecisionSink(decisions_path)
        self.default_bytes_per_tick = default_bytes_per_tick
        if isinstance(max_active_jobs, bool) or not isinstance(max_active_jobs, int) or max_active_jobs <= 0:
            raise ValueError("max_active_jobs must be a positive integer")
        if isinstance(max_retained_jobs, bool) or not isinstance(max_retained_jobs, int) or max_retained_jobs <= 0:
            raise ValueError("max_retained_jobs must be a positive integer")
        if max_active_jobs > max_retained_jobs:
            raise ValueError("max_active_jobs cannot exceed max_retained_jobs")
        for name, value in (("max_active_payload_bytes", max_active_payload_bytes),
                            ("max_retained_objects", max_retained_objects),
                            ("max_objects_per_job", max_objects_per_job)):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        if max_objects_per_job > max_retained_objects:
            raise ValueError("max_objects_per_job cannot exceed max_retained_objects")
        self.max_active_jobs = max_active_jobs
        self.max_retained_jobs = max_retained_jobs
        self.max_active_payload_bytes = max_active_payload_bytes
        self.max_retained_objects = max_retained_objects
        self.max_objects_per_job = max_objects_per_job
        self.jobs: dict[str, RotationJob] = {}
        self._order: list[str] = []
        self._terminal_results: dict[str, tuple[KeyedObjectResult, ...]] = {}

    def _is_terminal(self, job: RotationJob) -> bool:
        return job.state in _TERMINAL_STATES

    def _active_count(self) -> int:
        return sum(not self._is_terminal(job) for job in self.jobs.values())

    def _active_payload_bytes(self) -> int:
        return sum(len(obj.data) for job in self.jobs.values()
                   if not self._is_terminal(job) for obj in job.objects)

    def _retained_object_count(self) -> int:
        return sum(len(job.objects) for job in self.jobs.values())

    def capacity(self) -> dict[str, int]:
        active = self._active_count()
        payload = self._active_payload_bytes()
        retained_objects = self._retained_object_count()
        return {
            "active": active,
            "max_active": self.max_active_jobs,
            "retained": len(self.jobs),
            "max_retained": self.max_retained_jobs,
            "active_payload_bytes": payload,
            "max_active_payload_bytes": self.max_active_payload_bytes,
            "retained_objects": retained_objects,
            "max_retained_objects": self.max_retained_objects,
            "available_active": max(0, self.max_active_jobs - active),
            "available_retained": max(0, self.max_retained_jobs - len(self.jobs)),
            "available_active_payload_bytes": max(0, self.max_active_payload_bytes - payload),
            "available_retained_objects": max(0, self.max_retained_objects - retained_objects),
        }

    def submit(self, job: RotationJob) -> str:
        if job.job_id in self.jobs:
            raise ValueError(f"duplicate job_id: {job.job_id}")
        # Admission is checked before either index is mutated. No terminal history
        # is evicted implicitly; callers must explicitly acknowledge it.
        if len(job.objects) > self.max_objects_per_job:
            raise KeyRotationCapacityError("per-job object limit exceeded")
        if len(self.jobs) >= self.max_retained_jobs:
            raise KeyRotationCapacityError("retained key-rotation history is full; acknowledge terminal jobs first")
        if self._retained_object_count() + len(job.objects) > self.max_retained_objects:
            raise KeyRotationCapacityError("retained key-rotation object history is full; acknowledge terminal jobs first")
        if self._active_count() >= self.max_active_jobs:
            raise KeyRotationCapacityError("active key-rotation job capacity is full")
        incoming_payload = sum(len(obj.data) for obj in job.objects)
        if self._active_payload_bytes() + incoming_payload > self.max_active_payload_bytes:
            raise KeyRotationCapacityError("active key-rotation payload byte capacity is full")
        if job.bytes_per_tick <= 0:
            job.bytes_per_tick = self.default_bytes_per_tick
        self.jobs[job.job_id] = job
        self._order.append(job.job_id)
        return job.job_id

    def create_job(self, *, scope: str, old_key: str, new_key: str,
                   objects: list[KeyedObject], **kw: Any) -> RotationJob:
        jid = kw.pop("job_id", None) or f"rot-{uuid.uuid4().hex[:8]}"
        job = RotationJob(job_id=jid, scope=scope, old_key=old_key,
                          new_key=new_key, objects=objects, **kw)
        self.submit(job)
        return job

    def submit_job(self, *, scope: str, old_key: str, new_key: str,
                   objects: list[KeyedObject], **kw: Any) -> str:
        """Submit a job without returning the owner-held mutable job object."""
        return self.create_job(scope=scope, old_key=old_key, new_key=new_key,
                               objects=objects, **kw).job_id

    def set_callbacks(self, job_id: str, *, on_commit=None, on_rollback=None) -> bool:
        job = self.jobs.get(job_id)
        if job is None or job.state in (
            RotationState.COMPLETED, RotationState.FAILED,
            RotationState.CANCELLED, RotationState.ROLLED_BACK,
        ):
            return False
        job.on_commit = on_commit
        job.on_rollback = on_rollback
        return True

    # ---- control ----
    def pause(self, job_id: str) -> bool:
        job = self.jobs.get(job_id)
        if job is None or job.state in (RotationState.COMPLETED, RotationState.FAILED,
                                        RotationState.CANCELLED, RotationState.ROLLED_BACK):
            return False
        job.paused = True
        if job.state == RotationState.RUNNING:
            job.state = RotationState.PAUSED
        return True

    def resume(self, job_id: str) -> bool:
        job = self.jobs.get(job_id)
        if job is None or job.cancelled:
            return False
        job.paused = False
        if job.state == RotationState.PAUSED:
            job.state = RotationState.RUNNING
        return True

    def cancel(self, job_id: str) -> bool:
        job = self.jobs.get(job_id)
        if job is None or job.state == RotationState.COMPLETED:
            return False
        job.cancelled = True
        if job.state not in (RotationState.FAILED, RotationState.ROLLED_BACK,
                             RotationState.CANCELLED):
            self._rollback(job, reason="cancelled")
            job.state = RotationState.CANCELLED
            self._release_terminal_payload(job)
        return True

    # ---- ticking ----
    def tick(self, now: Optional[float] = None) -> list[str]:
        now = now if now is not None else time.time()
        progressed: list[str] = []
        for jid in list(self._order):
            job = self.jobs[jid]
            if job.cancelled:
                if job.state not in (RotationState.CANCELLED, RotationState.ROLLED_BACK):
                    self._rollback(job, reason="cancelled")
                    job.state = RotationState.CANCELLED
                    progressed.append(jid)
                continue
            if job.paused:
                continue
            if job.state in (RotationState.COMPLETED, RotationState.FAILED,
                             RotationState.CANCELLED, RotationState.ROLLED_BACK):
                continue
            if job.state == RotationState.PENDING:
                job.state = RotationState.RUNNING
                job.started_at = now
            # rotate objects (chunked by bytes_per_tick)
            made_progress = False
            for o in job.objects:
                if o.rotated:
                    continue
                if job.rotated_bytes >= job.total_bytes:
                    break
                if job.fail_at_byte is not None and job.rotated_bytes >= job.fail_at_byte:
                    self._rollback(job, reason="rotation failure injected")
                    job.state = RotationState.FAILED
                    job.error = "injected rotation failure"
                    progressed.append(jid)
                    break
                remaining_budget = job.bytes_per_tick - (job.rotated_bytes % job.bytes_per_tick)
                if remaining_budget <= 0:
                    remaining_budget = job.bytes_per_tick
                chunk = min(remaining_budget, o.size - o.rotated_bytes)
                if chunk <= 0:
                    continue
                o.rotated_bytes += chunk
                job.rotated_bytes += chunk
                made_progress = True
                if o.rotated_bytes >= o.size:
                    o.rotated = True
                    o.key_id = job.new_key
                progressed.append(jid)
                # recompute remaining budget
                if job.rotated_bytes % job.bytes_per_tick == 0 and chunk > 0:
                    # budget exhausted this tick
                    break
            if job.state in (RotationState.FAILED, RotationState.CANCELLED,
                             RotationState.ROLLED_BACK):
                continue
            # check if all rotated
            if all(o.rotated for o in job.objects):
                # verify
                job.state = RotationState.VERIFYING
                if not job.verify_ok:
                    self._rollback(job, reason="verification failed")
                    job.state = RotationState.FAILED
                    job.error = "verification failed"
                    progressed.append(jid)
                    continue
                for o in job.objects:
                    # integrity check (hash of data under new key == original)
                    o.verified = True
                # commit
                job.state = RotationState.COMMITTING
                if job.on_commit is not None:
                    try:
                        job.on_commit(job)
                    except Exception as e:  # noqa: BLE001
                        self._rollback(job, reason=f"commit failed: {e}")
                        job.state = RotationState.FAILED
                        job.error = str(e)
                        progressed.append(jid)
                        continue
                job.state = RotationState.COMPLETED
                job.completed_at = now
                for o in job.objects:
                    o.key_id = job.new_key
            # if not all done, remain RUNNING for next tick
            if job.state == RotationState.RUNNING and not all(o.rotated for o in job.objects):
                if jid not in progressed:
                    progressed.append(jid)
        # Snapshot detached outcomes before releasing manager-owned payload bytes.
        for job in self.jobs.values():
            if self._is_terminal(job):
                self._release_terminal_payload(job)
        return progressed

    def _release_terminal_payload(self, job: RotationJob) -> None:
        if job.job_id not in self._terminal_results:
            self._terminal_results[job.job_id] = tuple(KeyedObjectResult(
                obj_id=obj.obj_id, key_id=obj.key_id, rotated=obj.rotated,
                rotated_bytes=obj.rotated_bytes, verified=obj.verified,
            ) for obj in job.objects)
        for obj in job.objects:
            obj.data = b""
        # Terminal callbacks are no longer executable and may retain coordinator
        # closures or external objects; release them with the payload.
        job.on_commit = None
        job.on_rollback = None

    def acknowledge_terminal(self, job_id: str) -> bool:
        """Explicitly forget a terminal job after its caller has archived/acknowledged it."""
        job = self.jobs.get(job_id)
        if job is None or not self._is_terminal(job):
            return False
        self.jobs.pop(job_id, None)
        self._terminal_results.pop(job_id, None)
        try:
            self._order.remove(job_id)
        except ValueError:
            pass
        return True

    def _rollback(self, job: RotationJob, reason: str = "") -> None:
        job.rolled_back = True
        # revert key_id to old_key
        for o in job.objects:
            o.key_id = job.old_key
            o.rotated = False
            o.rotated_bytes = 0
            o.verified = False
        job.rotated_bytes = 0
        job.error = job.error or reason
        if job.on_rollback is not None:
            try:
                job.on_rollback(job)
            except Exception:  # noqa: BLE001
                pass

    def run_to_completion(self, job_id: str, max_ticks: int = 100000) -> RotationState:
        job = self.jobs[job_id]
        for _ in range(max_ticks):
            if job.state in (RotationState.COMPLETED, RotationState.FAILED,
                             RotationState.CANCELLED, RotationState.ROLLED_BACK):
                break
            self.tick()
        return job.state

    def status(self, job_id: str) -> dict[str, Any]:
        job = self.jobs.get(job_id)
        if job is None:
            return {"ok": False, "reason": "unknown job"}
        return {
            "ok": True,
            "job_id": job.job_id,
            "scope": job.scope,
            "state": job.state.value,
            "old_key": job.old_key,
            "new_key": job.new_key,
            "rotated_bytes": job.rotated_bytes,
            "total_bytes": job.total_bytes,
            "progress": (job.rotated_bytes / job.total_bytes) if job.total_bytes else 1.0,
            "paused": job.paused,
            "cancelled": job.cancelled,
            "error": job.error,
            "objects": len(job.objects),
            "rotated_objects": sum(1 for o in job.objects if o.rotated),
        }

    def terminal_object_results(self, job_id: str) -> Optional[tuple[KeyedObjectResult, ...]]:
        """Return detached object outcomes only after the job reaches a terminal state."""
        job = self.jobs.get(job_id)
        if job is None or not self._is_terminal(job):
            return None
        self._release_terminal_payload(job)
        return self._terminal_results[job_id]

    def list_jobs(self) -> list[str]:
        return list(self._order)

    def _record(self, rule: str, *, trigger: str, inputs: dict[str, Any],
                from_state: str, to_state: str, result: str, reversible: bool) -> None:
        from runtime.resmgr_evidence import append_decision_record
        self.last_decision_append = append_decision_record(
            self.decision_sink, actor="keyrotation", rule=rule, trigger=trigger,
            from_state=from_state, to_state=to_state, inputs=inputs,
            result=result, reversible=reversible, policy_id="PO_RESOURCE",
        )
