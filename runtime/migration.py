"""Migration scheduling (vol 6 §3.4): background, rate-limited, interruptible, atomic.

Software-level implementation: no real block IO. A pluggable copier moves bytes
in chunks under a per-job byte budget (rate limit). Verification (hash) gates
the atomic commit; on any failure the migration rolls back and the source stays
authoritative. Old extents are marked recyclable only after a delay.
"""

from __future__ import annotations

import hashlib
from copy import deepcopy
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional


class MigrationCapacityError(RuntimeError):
    """Admission rejected before a migration job is published."""


class MigrationState(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    VERIFYING = "verifying"
    COMMITTING = "committing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    ROLLED_BACK = "rolled_back"
    ROLLING_BACK = "rolling_back"


@dataclass
class MigrationJob:
    job_id: str
    obj_id: str
    from_tier: str
    to_tier: str
    data: bytes
    total_bytes: int = 0
    chunk_size: int = 1 << 20          # 1 MiB
    bytes_per_tick: int = 4096         # rate limit per tick
    rate_limit_bps: float = 0.0       # informational (bytes/sec)
    verify_ok: bool = True            # inject verification failure
    fail_at_byte: Optional[int] = None  # inject copy failure at byte offset
    commit_delay_s: float = 0.0        # old extent recyclable delay
    on_commit: Optional[Callable[["MigrationJob"], None]] = None
    on_rollback: Optional[Callable[["MigrationJob"], str]] = None
    on_commit_operation: Optional[Callable[["MigrationJob", str], None]] = None
    on_rollback_operation: Optional[Callable[["MigrationJob", str], None]] = None
    on_commit_finalize: Optional[Callable[["MigrationJob", str], None]] = None
    on_rollback_finalize: Optional[Callable[["MigrationJob", str], None]] = None

    state: MigrationState = MigrationState.PENDING
    copied_bytes: int = 0
    dst: bytearray = field(default_factory=bytearray)
    src_hash: str = ""
    dst_hash: Optional[str] = None
    committed: bool = False
    verified: bool = False
    rolled_back: bool = False
    recyclable_at: Optional[float] = None
    error: Optional[str] = None
    paused: bool = False
    cancelled: bool = False
    created_at: float = 0.0
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    last_tick_at: Optional[float] = None
    generation: int = 1
    commit_callback_applied: bool = False
    rollback_callback_applied: bool = False
    rollback_pending_terminal: Optional[MigrationState] = None
    rollback_reason: Optional[str] = None
    rollback_error: Optional[str] = None
    pending_callback_phase: Optional[str] = None
    pending_callback_operation_id: Optional[str] = None

    def __post_init__(self) -> None:
        if self.total_bytes == 0:
            self.total_bytes = len(self.data)
        if not self.src_hash:
            self.src_hash = hashlib.sha256(self.data).hexdigest()


class MigrationScheduler:
    def __init__(self, *, default_bytes_per_tick: int = 4096,
                 global_paused: bool = False,
                 decisions_path: Any = None,
                 max_active_jobs: int = 16,
                 max_retained_jobs: int = 1024,
                 max_job_payload_bytes: int = 64 * 1024 * 1024,
                 max_retained_payload_bytes: int = 512 * 1024 * 1024) -> None:
        self.default_bytes_per_tick = default_bytes_per_tick
        self.global_paused = global_paused
        self.decisions_path = decisions_path
        self.max_active_jobs = self._positive_limit("max_active_jobs", max_active_jobs)
        self.max_retained_jobs = self._positive_limit("max_retained_jobs", max_retained_jobs)
        self.max_job_payload_bytes = self._positive_limit("max_job_payload_bytes", max_job_payload_bytes)
        self.max_retained_payload_bytes = self._positive_limit(
            "max_retained_payload_bytes", max_retained_payload_bytes)
        self.jobs: dict[str, MigrationJob] = {}
        self._order: list[str] = []
        self._next_generation = 1
        self._defer_callbacks = False
        self._pending_callbacks: list[dict[str, Any]] = []
        self._inflight_callbacks: set[tuple[str, int, str, str]] = set()
        self._payload_reservations: dict[str, int] = {}

    @staticmethod
    def _positive_limit(name: str, value: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"{name} must be a positive integer")
        return value

    @staticmethod
    def _terminal_states() -> tuple[MigrationState, ...]:
        return (MigrationState.COMPLETED, MigrationState.FAILED,
                MigrationState.CANCELLED, MigrationState.ROLLED_BACK)

    @staticmethod
    def _callback_token(action: dict[str, Any]) -> tuple[str, int, str, str]:
        return (str(action["job_id"]), int(action["generation"]),
                str(action["phase"]), str(action["operation_id"]))

    def _active_count(self) -> int:
        terminal = self._terminal_states()
        return sum(1 for job in self.jobs.values() if job.state not in terminal)

    def _release_payload(self, job: MigrationJob, *, release_callbacks: bool = True) -> None:
        """Drop manager-owned payload references; this is not secure erasure."""
        job.data = b""
        job.dst.clear()
        self._payload_reservations[job.job_id] = 0
        if release_callbacks:
            job.on_commit = None
            job.on_rollback = None
            job.on_commit_operation = None
            job.on_rollback_operation = None
            job.on_commit_finalize = None
            job.on_rollback_finalize = None

    def capacity(self) -> dict[str, int]:
        """Return detached capacity counters; never exposes jobs or payloads."""
        return {
            "active_jobs": self._active_count(),
            "max_active_jobs": self.max_active_jobs,
            "retained_jobs": len(self.jobs),
            "max_retained_jobs": self.max_retained_jobs,
            "reserved_payload_bytes": sum(self._payload_reservations.values()),
            "max_retained_payload_bytes": self.max_retained_payload_bytes,
            "max_job_payload_bytes": self.max_job_payload_bytes,
            "pending_callbacks": len(self._pending_callbacks),
            "inflight_callbacks": len(self._inflight_callbacks),
        }

    def acknowledge_terminal(self, job_id: str) -> bool:
        job = self.jobs.get(job_id)
        if job is None or job.state not in self._terminal_states():
            return False
        if job.state == MigrationState.COMPLETED and job.recyclable_at is not None:
            return False
        if any(str(action["job_id"]) == job_id for action in self._pending_callbacks):
            return False
        if any(token[0] == job_id for token in self._inflight_callbacks):
            return False
        self._release_payload(job)
        self.jobs.pop(job_id, None)
        self._payload_reservations.pop(job_id, None)
        try:
            self._order.remove(job_id)
        except ValueError:
            pass
        return True

    # ---- submission ----
    def submit(self, job: MigrationJob) -> str:
        # Complete every validation/admission check before changing generation,
        # jobs, order, callback queues or retained-payload accounting.
        if job.job_id in self.jobs:
            raise ValueError(f"duplicate job_id: {job.job_id}")
        if not isinstance(job.data, bytes):
            raise TypeError("migration data must be immutable bytes")
        payload_bytes = len(job.data)
        if isinstance(job.total_bytes, bool) or not isinstance(job.total_bytes, int) or job.total_bytes < 0:
            raise ValueError("total_bytes must be a non-negative integer")
        if job.total_bytes not in (0, payload_bytes):
            raise ValueError("total_bytes must equal len(data)")
        if isinstance(job.bytes_per_tick, bool) or not isinstance(job.bytes_per_tick, int):
            raise ValueError("bytes_per_tick must be an integer")
        if payload_bytes > self.max_job_payload_bytes:
            raise MigrationCapacityError("per-job payload capacity exceeded")
        if len(self.jobs) >= self.max_retained_jobs:
            raise MigrationCapacityError("retained migration job capacity exhausted")
        if self._active_count() >= self.max_active_jobs:
            raise MigrationCapacityError("active migration job capacity exhausted")
        reservation = payload_bytes * 3
        retained_reservation = sum(self._payload_reservations.values())
        if retained_reservation + reservation > self.max_retained_payload_bytes:
            raise MigrationCapacityError("retained migration payload capacity exceeded")

        if job.total_bytes == 0:
            job.total_bytes = payload_bytes
        if job.bytes_per_tick <= 0:
            if (isinstance(self.default_bytes_per_tick, bool) or
                    not isinstance(self.default_bytes_per_tick, int) or
                    self.default_bytes_per_tick <= 0):
                raise ValueError("default_bytes_per_tick must be a positive integer")
        if job.bytes_per_tick <= 0:
            job.bytes_per_tick = self.default_bytes_per_tick
        if not job.created_at:
            job.created_at = time.time()
        job.generation = self._next_generation
        self._next_generation += 1
        self.jobs[job.job_id] = job
        self._order.append(job.job_id)
        self._payload_reservations[job.job_id] = reservation
        return job.job_id

    def create_job(self, *, obj_id: str, from_tier: str, to_tier: str,
                   data: bytes, **kw: Any) -> MigrationJob:
        jid = kw.pop("job_id", None) or f"mig-{uuid.uuid4().hex[:8]}"
        job = MigrationJob(job_id=jid, obj_id=obj_id, from_tier=from_tier,
                           to_tier=to_tier, data=data, **kw)
        self.submit(job)
        return job

    def submit_job(self, *, obj_id: str, from_tier: str, to_tier: str,
                   data: bytes, **kw: Any) -> str:
        """Submit a job without returning the owner-held mutable job object."""
        return self.create_job(obj_id=obj_id, from_tier=from_tier,
                               to_tier=to_tier, data=data, **kw).job_id

    def set_callbacks(self, job_id: str, *, on_commit_operation=None,
                      on_rollback_operation=None, on_commit_finalize=None,
                      on_rollback_finalize=None) -> bool:
        job = self.jobs.get(job_id)
        if job is None or job.state in (
            MigrationState.COMPLETED, MigrationState.FAILED,
            MigrationState.CANCELLED, MigrationState.ROLLED_BACK,
        ):
            return False
        job.on_commit_operation = on_commit_operation
        job.on_rollback_operation = on_rollback_operation
        job.on_commit_finalize = on_commit_finalize
        job.on_rollback_finalize = on_rollback_finalize
        return True

    def is_empty(self) -> bool:
        return not self.jobs

    def set_decisions_path(self, decisions_path) -> None:
        self.decisions_path = decisions_path

    # ---- control ----
    def pause(self, job_id: str) -> bool:
        job = self.jobs.get(job_id)
        if job is None:
            return False
        if job.state in (MigrationState.COMPLETED, MigrationState.FAILED,
                         MigrationState.CANCELLED, MigrationState.ROLLED_BACK):
            return False
        job.paused = True
        if job.state == MigrationState.RUNNING:
            job.state = MigrationState.PAUSED
        return True

    def resume(self, job_id: str) -> bool:
        job = self.jobs.get(job_id)
        if job is None:
            return False
        if job.cancelled:
            return False
        job.paused = False
        if job.state == MigrationState.PAUSED:
            job.state = MigrationState.RUNNING
        return True

    def cancel(self, job_id: str, *, defer_callbacks: bool = False) -> bool:
        job = self.jobs.get(job_id)
        if job is None:
            return False
        if job.state == MigrationState.CANCELLED:
            return True
        if job.state in (MigrationState.COMPLETED, MigrationState.FAILED,
                         MigrationState.ROLLED_BACK):
            return False
        job.cancelled = True
        if job.state not in (MigrationState.FAILED, MigrationState.ROLLED_BACK,
                             MigrationState.CANCELLED):
            self._defer_callbacks = defer_callbacks
            try:
                rolled_back = self._rollback(job, time.time(), reason="cancelled")
            finally:
                self._defer_callbacks = False
            if rolled_back:
                job.state = MigrationState.CANCELLED
                self._release_payload(job)
            else:
                job.rollback_pending_terminal = MigrationState.CANCELLED
        return True

    def pause_all(self, reason: str = "") -> None:
        self.global_paused = True
        for job in self.jobs.values():
            if job.state == MigrationState.RUNNING:
                job.paused = True
                job.state = MigrationState.PAUSED

    def resume_all(self) -> None:
        self.global_paused = False
        for job in self.jobs.values():
            if job.state == MigrationState.PAUSED and not job.cancelled:
                job.paused = False
                job.state = MigrationState.RUNNING

    # ---- ticking ----
    def tick(self, now: Optional[float] = None, *, defer_callbacks: bool = False) -> list[str]:
        if now is None:
            now = time.time()
        progressed: list[str] = []
        self._defer_callbacks = defer_callbacks
        try:
            return self._tick_jobs(now)
        finally:
            self._defer_callbacks = False

    def _tick_jobs(self, now: float) -> list[str]:
        progressed: list[str] = []
        for jid in list(self._order):
            job = self.jobs[jid]
            if job.state == MigrationState.ROLLING_BACK:
                if self._rollback(job, now, reason=job.rollback_reason or "rollback retry"):
                    job.state = job.rollback_pending_terminal or MigrationState.ROLLED_BACK
                    if job.state != MigrationState.COMPLETED:
                        self._release_payload(job)
                    progressed.append(jid)
                continue
            # Rollback recovery is safety work and must continue even while
            # ordinary migration traffic is globally paused.
            if self.global_paused:
                continue
            if job.cancelled:
                if job.state not in (MigrationState.CANCELLED, MigrationState.ROLLED_BACK):
                    if self._rollback(job, now, reason="cancelled"):
                        job.state = MigrationState.CANCELLED
                        self._release_payload(job)
                    progressed.append(jid)
                continue
            if job.paused:
                continue
            if job.state in (MigrationState.COMPLETED, MigrationState.FAILED,
                             MigrationState.CANCELLED, MigrationState.ROLLED_BACK):
                continue
            if job.state == MigrationState.PENDING:
                job.state = MigrationState.RUNNING
                job.started_at = now
                job.last_tick_at = now
            # copy a chunk
            if job.copied_bytes < job.total_bytes:
                job.state = MigrationState.RUNNING
                chunk = min(job.bytes_per_tick, job.total_bytes - job.copied_bytes)
                # inject failure
                if job.fail_at_byte is not None and job.copied_bytes + chunk > job.fail_at_byte:
                    chunk = max(0, job.fail_at_byte - job.copied_bytes)
                if chunk <= 0 and job.fail_at_byte is not None and job.copied_bytes >= job.fail_at_byte:
                    # failure point reached
                    if self._rollback(job, now, reason="copy failure injected"):
                        job.state = MigrationState.FAILED
                        self._release_payload(job)
                    else:
                        job.rollback_pending_terminal = MigrationState.FAILED
                    job.error = "injected copy failure"
                    progressed.append(jid)
                    continue
                # copy bytes (default identity; allow copier override via job attribute)
                src_slice = job.data[job.copied_bytes:job.copied_bytes + chunk]
                copier = getattr(job, "copier", None)
                out = copier(job, src_slice) if copier else src_slice
                job.dst.extend(out)
                job.copied_bytes += len(out)
                job.last_tick_at = now
                progressed.append(jid)
                if job.copied_bytes < job.total_bytes:
                    continue
            # copy complete -> verify
            job.state = MigrationState.VERIFYING
            if not job.verify_ok:
                if self._rollback(job, now, reason="verification failed"):
                    job.state = MigrationState.FAILED
                    self._release_payload(job)
                else:
                    job.rollback_pending_terminal = MigrationState.FAILED
                job.error = "verification failed"
                progressed.append(jid)
                continue
            job.dst_hash = hashlib.sha256(bytes(job.dst)).hexdigest()
            if job.dst_hash != job.src_hash:
                if self._rollback(job, now, reason="hash mismatch"):
                    job.state = MigrationState.FAILED
                    self._release_payload(job)
                else:
                    job.rollback_pending_terminal = MigrationState.FAILED
                job.error = "hash mismatch"
                progressed.append(jid)
                continue
            job.verified = True
            # commit
            job.state = MigrationState.COMMITTING
            if not job.commit_callback_applied:
                operation_id = f"migration:{job.job_id}:g{job.generation}:commit"
                if self._defer_callbacks:
                    self._queue_callback(job, "commit", operation_id, now)
                    progressed.append(jid)
                    continue
                try:
                    if job.on_commit_operation is not None:
                        job.on_commit_operation(job, operation_id)
                    elif job.on_commit is not None:
                        job.on_commit(job)
                    if job.on_commit_finalize is not None:
                        job.on_commit_finalize(job, operation_id)
                    job.commit_callback_applied = True
                except Exception as e:  # noqa: BLE001
                    if self._rollback(job, now, reason=f"commit callback failed: {e}"):
                        job.state = MigrationState.FAILED
                        self._release_payload(job)
                    else:
                        job.rollback_pending_terminal = MigrationState.FAILED
                    job.error = str(e)
                    progressed.append(jid)
                    continue
            job.committed = True
            job.recyclable_at = now + job.commit_delay_s
            job.state = MigrationState.COMPLETED
            job.completed_at = now
            progressed.append(jid)
        return progressed

    def _queue_callback(self, job: MigrationJob, phase: str, operation_id: str,
                        now: float) -> None:
        if job.pending_callback_phase is not None:
            return
        job.pending_callback_phase = phase
        job.pending_callback_operation_id = operation_id
        # This method is called during the locked prepare phase. Capture both
        # the detached callback snapshot and callback reference now; execute()
        # must never re-read the live job outside the parent lock.
        snapshot = deepcopy(job)
        if phase == "commit":
            callback = job.on_commit_operation or job.on_commit
            callback_uses_operation_id = job.on_commit_operation is not None
        else:
            callback = job.on_rollback_operation or job.on_rollback
            callback_uses_operation_id = job.on_rollback_operation is not None
        self._pending_callbacks.append({
            "job_id": job.job_id, "generation": job.generation,
            "phase": phase, "operation_id": operation_id, "now": now,
            "snapshot": snapshot, "callback": callback,
            "callback_uses_operation_id": callback_uses_operation_id,
        })

    def take_pending_callbacks(self) -> list[dict[str, Any]]:
        pending, self._pending_callbacks = self._pending_callbacks, []
        for item in pending:
            self._inflight_callbacks.add(self._callback_token(item))
        return [dict(item) for item in pending]

    def execute_callback(self, action: dict[str, Any]) -> Optional[str]:
        """Run only action-owned callback data; never inspect live scheduler state."""
        callback = action.get("callback")
        if callback is None:
            return None
        snapshot = action.get("snapshot")
        if not isinstance(snapshot, MigrationJob):
            return "missing detached migration callback snapshot"
        try:
            if action.get("callback_uses_operation_id"):
                callback(snapshot, action["operation_id"])
            else:
                callback(snapshot)
        except Exception as exc:  # noqa: BLE001
            return str(exc)
        return None

    def finalize_callback(self, action: dict[str, Any], error: Optional[str] = None) -> bool:
        """Finalize and release the manager-owned detached callback snapshot."""
        try:
            return self._finalize_callback(action, error)
        finally:
            # The action is callback-scoped. A callback that retained its own
            # snapshot reference is outside manager-owned memory accounting.
            action["snapshot"] = None
            action["callback"] = None

    def _finalize_callback(self, action: dict[str, Any], error: Optional[str] = None) -> bool:
        """Publish callback result only if the exact job generation/token survives."""
        self._inflight_callbacks.discard(self._callback_token(action))
        job = self.jobs.get(str(action["job_id"]))
        if job is None or job.generation != action["generation"]:
            return False
        phase = str(action["phase"])
        if (job.pending_callback_phase != phase or
                job.pending_callback_operation_id != action["operation_id"]):
            return False
        job.pending_callback_phase = None
        job.pending_callback_operation_id = None
        now = float(action["now"])
        if phase == "commit":
            if job.cancelled or job.state != MigrationState.COMMITTING:
                # The callback may have produced an external effect while the
                # job was superseded/cancelled. Schedule its compensation; do
                # not publish a stale successful commit.
                self._defer_callbacks = True
                try:
                    if self._rollback(job, now, reason="commit result became stale"):
                        job.state = job.rollback_pending_terminal or MigrationState.CANCELLED
                        self._release_payload(job)
                    else:
                        job.rollback_pending_terminal = job.rollback_pending_terminal or MigrationState.CANCELLED
                finally:
                    self._defer_callbacks = False
                return True
            if error is None:
                try:
                    if job.on_commit_finalize is not None:
                        job.on_commit_finalize(deepcopy(job), action["operation_id"])
                except Exception as exc:  # noqa: BLE001
                    error = str(exc)
            if error is None:
                job.commit_callback_applied = True
                job.committed = True
                job.recyclable_at = now + job.commit_delay_s
                job.state = MigrationState.COMPLETED
                job.completed_at = now
                return True
            self._defer_callbacks = True
            try:
                if self._rollback(job, now, reason=f"commit callback failed: {error}"):
                    job.state = MigrationState.FAILED
                    self._release_payload(job)
                else:
                    job.rollback_pending_terminal = MigrationState.FAILED
            finally:
                self._defer_callbacks = False
            job.error = error
            return True
        if phase == "rollback":
            if error is None:
                try:
                    if job.on_rollback_finalize is not None:
                        job.on_rollback_finalize(deepcopy(job), action["operation_id"])
                except Exception as exc:  # noqa: BLE001
                    error = str(exc)
            if error is None:
                job.rollback_callback_applied = True
                job.rolled_back = True
                job.dst.clear()
                job.copied_bytes = 0
                job.dst_hash = None
                job.verified = False
                job.committed = False
                job.recyclable_at = None
                job.rollback_error = None
                job.state = job.rollback_pending_terminal or MigrationState.ROLLED_BACK
                self._release_payload(job)
                return True
            job.rollback_error = error
            job.state = MigrationState.ROLLING_BACK
            return True
        return False

    def _rollback(self, job: MigrationJob, now: float, reason: str = "") -> bool:
        """Apply rollback callback before publishing rolled-back terminal state.

        A failed callback leaves an explicit ROLLING_BACK state; tick() retries
        it with the same operation ID instead of swallowing the failure.
        """
        job.rollback_reason = reason
        if not job.rollback_callback_applied:
            operation_id = f"migration:{job.job_id}:g{job.generation}:rollback"
            if self._defer_callbacks:
                job.state = MigrationState.ROLLING_BACK
                self._queue_callback(job, "rollback", operation_id, now)
                return False
            try:
                if job.on_rollback_operation is not None:
                    job.on_rollback_operation(job, operation_id)
                elif job.on_rollback is not None:
                    job.on_rollback(job)
                if job.on_rollback_finalize is not None:
                    job.on_rollback_finalize(job, operation_id)
                job.rollback_callback_applied = True
            except Exception as exc:  # noqa: BLE001
                job.rollback_error = str(exc)
                job.state = MigrationState.ROLLING_BACK
                job.error = job.error or reason
                return False
        job.rolled_back = True
        job.dst.clear()
        job.copied_bytes = 0
        job.dst_hash = None
        job.verified = False
        job.committed = False
        job.recyclable_at = None
        job.rollback_error = None
        job.error = job.error or reason
        return True

    def run_to_completion(self, job_id: str, max_ticks: int = 100000) -> MigrationState:
        job = self.jobs[job_id]
        for _ in range(max_ticks):
            if job.state in (MigrationState.COMPLETED, MigrationState.FAILED,
                             MigrationState.CANCELLED, MigrationState.ROLLED_BACK):
                break
            self.tick()
        return job.state

    # ---- recyclable GC ----
    def recyclable_extents(self, now: Optional[float] = None) -> list[MigrationJob]:
        now = now if now is not None else time.time()
        out = []
        for job in self.jobs.values():
            if (job.state == MigrationState.COMPLETED and job.recyclable_at is not None
                    and now >= job.recyclable_at):
                out.append(job)
        return out

    def gc_recyclable(self, now: Optional[float] = None) -> list[str]:
        now = now if now is not None else time.time()
        freed = []
        for job in self.recyclable_extents(now):
            freed.append(job.job_id)
            job.recyclable_at = None  # software marker collected; not physical I/O
            self._release_payload(job)
        return freed

    # ---- status ----
    def status(self, job_id: str) -> dict[str, Any]:
        job = self.jobs.get(job_id)
        if job is None:
            return {"ok": False, "reason": "unknown job"}
        return {
            "ok": True,
            "job_id": job.job_id,
            "obj_id": job.obj_id,
            "from_tier": job.from_tier,
            "to_tier": job.to_tier,
            "state": job.state.value,
            "copied_bytes": job.copied_bytes,
            "total_bytes": job.total_bytes,
            "progress": (job.copied_bytes / job.total_bytes) if job.total_bytes else 1.0,
            "verified": job.verified,
            "committed": job.committed,
            "rolled_back": job.rolled_back,
            "recyclable_at": job.recyclable_at,
            "error": job.error,
            "paused": job.paused,
            "cancelled": job.cancelled,
            "generation": job.generation,
            "commit_callback_applied": job.commit_callback_applied,
            "rollback_callback_applied": job.rollback_callback_applied,
            "rollback_error": job.rollback_error,
            "pending_callback_phase": job.pending_callback_phase,
        }

    def list_jobs(self) -> list[str]:
        return list(self._order)
