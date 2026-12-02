"""Migration scheduling (vol 6 §3.4): background, rate-limited, interruptible, atomic.

Software-level implementation: no real block IO. A pluggable copier moves bytes
in chunks under a per-job byte budget (rate limit). Verification (hash) gates
the atomic commit; on any failure the migration rolls back and the source stays
authoritative. Old extents are marked recyclable only after a delay.
"""

from __future__ import annotations

import hashlib
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional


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

    def __post_init__(self) -> None:
        if self.total_bytes == 0:
            self.total_bytes = len(self.data)
        if not self.src_hash:
            self.src_hash = hashlib.sha256(self.data).hexdigest()


class MigrationScheduler:
    def __init__(self, *, default_bytes_per_tick: int = 4096,
                 global_paused: bool = False,
                 decisions_path: Any = None) -> None:
        self.default_bytes_per_tick = default_bytes_per_tick
        self.global_paused = global_paused
        self.decisions_path = decisions_path
        self.jobs: dict[str, MigrationJob] = {}
        self._order: list[str] = []

    # ---- submission ----
    def submit(self, job: MigrationJob) -> str:
        if job.job_id in self.jobs:
            raise ValueError(f"duplicate job_id: {job.job_id}")
        if not job.created_at:
            job.created_at = time.time()
        if job.bytes_per_tick <= 0:
            job.bytes_per_tick = self.default_bytes_per_tick
        self.jobs[job.job_id] = job
        self._order.append(job.job_id)
        return job.job_id

    def create_job(self, *, obj_id: str, from_tier: str, to_tier: str,
                   data: bytes, **kw: Any) -> MigrationJob:
        jid = kw.pop("job_id", None) or f"mig-{uuid.uuid4().hex[:8]}"
        job = MigrationJob(job_id=jid, obj_id=obj_id, from_tier=from_tier,
                           to_tier=to_tier, data=data, **kw)
        self.submit(job)
        return job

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

    def cancel(self, job_id: str) -> bool:
        job = self.jobs.get(job_id)
        if job is None:
            return False
        if job.state in (MigrationState.COMPLETED,):
            return False
        job.cancelled = True
        if job.state not in (MigrationState.FAILED, MigrationState.ROLLED_BACK,
                             MigrationState.CANCELLED):
            self._rollback(job, time.time(), reason="cancelled")
            job.state = MigrationState.CANCELLED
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
    def tick(self, now: Optional[float] = None) -> list[str]:
        if now is None:
            now = time.time()
        if self.global_paused:
            return []
        progressed: list[str] = []
        for jid in list(self._order):
            job = self.jobs[jid]
            if job.cancelled:
                if job.state not in (MigrationState.CANCELLED, MigrationState.ROLLED_BACK):
                    self._rollback(job, now, reason="cancelled")
                    job.state = MigrationState.CANCELLED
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
                    self._rollback(job, now, reason="copy failure injected")
                    job.state = MigrationState.FAILED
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
                self._rollback(job, now, reason="verification failed")
                job.state = MigrationState.FAILED
                job.error = "verification failed"
                progressed.append(jid)
                continue
            job.dst_hash = hashlib.sha256(bytes(job.dst)).hexdigest()
            if job.dst_hash != job.src_hash:
                self._rollback(job, now, reason="hash mismatch")
                job.state = MigrationState.FAILED
                job.error = "hash mismatch"
                progressed.append(jid)
                continue
            job.verified = True
            # commit
            job.state = MigrationState.COMMITTING
            job.committed = True
            if job.on_commit is not None:
                try:
                    job.on_commit(job)
                except Exception as e:  # noqa: BLE001
                    self._rollback(job, now, reason=f"commit callback failed: {e}")
                    job.state = MigrationState.FAILED
                    job.error = str(e)
                    progressed.append(jid)
                    continue
            job.recyclable_at = now + job.commit_delay_s
            job.state = MigrationState.COMPLETED
            job.completed_at = now
            progressed.append(jid)
        return progressed

    def _rollback(self, job: MigrationJob, now: float, reason: str = "") -> None:
        job.rolled_back = True
        job.dst.clear()
        job.copied_bytes = 0
        job.dst_hash = None
        job.verified = False
        job.committed = False
        job.recyclable_at = None
        if job.on_rollback is not None:
            try:
                job.on_rollback(job)
            except Exception:  # noqa: BLE001
                pass
        job.error = job.error or reason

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
            job.recyclable_at = None  # mark collected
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
        }

    def list_jobs(self) -> list[str]:
        return list(self._order)
