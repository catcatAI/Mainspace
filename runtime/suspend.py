"""Suspend/resume manager (vol 12 §5).

Software-level: tracks frozen jobs, saved session state, GPU context loss,
timer correction. No actual SIGSTOP or s2idle.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Optional
from enum import Enum


class SuspendReason(str, Enum):
    LID_CLOSE = "lid_close"
    MANUAL = "manual"
    IDLE = "idle"
    LOW_BATTERY = "low_battery"


class GpuContextState(str, Enum):
    VALID = "valid"
    LOST = "lost"
    REBUILDING = "rebuilding"
    REBUILT = "rebuilt"


@dataclass
class FrozenJob:
    job_id: str
    frozen_at: float
    reason: SuspendReason
    saved_state: dict[str, Any] = field(default_factory=dict)
    gpu_context: GpuContextState = GpuContextState.VALID
    can_rebuild_gpu: bool = True


@dataclass
class SuspendSession:
    session_id: str
    suspended_at: float
    reason: SuspendReason
    frozen_jobs: list[str] = field(default_factory=list)
    timer_base: float = 0.0  # CLOCK_BOOTTIME base for correction
    resumed_at: float | None = None
    gpu_contexts_lost: int = 0


class SuspendManager:
    def __init__(self) -> None:
        self._frozen: dict[str, FrozenJob] = {}
        self._sessions: dict[str, SuspendSession] = {}
        self._suspended: bool = False
        self._current_reason: SuspendReason | None = None
        self._boottime_base: float = 0.0
        self._gpu_contexts: dict[str, GpuContextState] = {}

    def suspend(self, *, reason: SuspendReason | str = SuspendReason.MANUAL,
               session_id: str | None = None,
               job_ids: list[str] | None = None) -> dict[str, Any]:
        if isinstance(reason, str):
            reason = SuspendReason(reason)
        self._suspended = True
        self._current_reason = reason
        self._boottime_base = time.time()
        frozen_list = []
        for jid in (job_ids or []):
            fj = FrozenJob(job_id=jid, frozen_at=time.time(), reason=reason)
            self._frozen[jid] = fj
            self._gpu_contexts[jid] = GpuContextState.VALID
            frozen_list.append(jid)
        sid = session_id or f"suspend-{int(time.time())}"
        ss = SuspendSession(
            session_id=sid,
            suspended_at=time.time(),
            reason=reason,
            frozen_jobs=frozen_list,
            timer_base=self._boottime_base,
        )
        self._sessions[sid] = ss
        return {
            "ok": True,
            "suspended": True,
            "reason": reason.value,
            "session_id": sid,
            "frozen_jobs": frozen_list,
        }

    def resume(self, *, session_id: str | None = None,
               gpu_context_lost: bool = True) -> dict[str, Any]:
        self._suspended = False
        sid = session_id
        if sid is None and self._sessions:
            sid = list(self._sessions.keys())[-1]
        ss = self._sessions.get(sid) if sid else None
        if ss is not None:
            ss.resumed_at = time.time()
            # timer correction: don't count suspended time
            elapsed_suspended = ss.resumed_at - ss.suspended_at
            # gpu context loss handling
            lost_count = 0
            if gpu_context_lost:
                for jid in ss.frozen_jobs:
                    fj = self._frozen.get(jid)
                    if fj is not None:
                        fj.gpu_context = GpuContextState.LOST
                    self._gpu_contexts[jid] = GpuContextState.LOST
                    lost_count += 1
            ss.gpu_contexts_lost = lost_count
        self._current_reason = None
        # unfreeze jobs
        unfrozen = []
        for jid in list(self._frozen.keys()):
            fj = self._frozen[jid]
            if ss is None or jid in (ss.frozen_jobs if ss else []):
                del self._frozen[jid]
                unfrozen.append(jid)
        return {
            "ok": True,
            "suspended": False,
            "session_id": sid,
            "unfrozen_jobs": unfrozen,
            "gpu_contexts_lost": ss.gpu_contexts_lost if ss else 0,
            "timer_correction_ms": int((ss.resumed_at - ss.suspended_at) * 1000) if ss and ss.resumed_at else 0,
        }

    def freeze_job(self, job_id: str, *, reason: SuspendReason | str = SuspendReason.MANUAL,
                   saved_state: dict[str, Any] | None = None) -> FrozenJob:
        if isinstance(reason, str):
            reason = SuspendReason(reason)
        fj = FrozenJob(
            job_id=job_id,
            frozen_at=time.time(),
            reason=reason,
            saved_state=dict(saved_state or {}),
        )
        self._frozen[job_id] = fj
        self._gpu_contexts[job_id] = GpuContextState.VALID
        return fj

    def unfreeze_job(self, job_id: str) -> bool:
        return self._frozen.pop(job_id, None) is not None

    def is_frozen(self, job_id: str) -> bool:
        return job_id in self._frozen

    def frozen_jobs(self) -> list[str]:
        return list(self._frozen.keys())

    def get_frozen(self, job_id: str) -> FrozenJob | None:
        return self._frozen.get(job_id)

    def rebuild_gpu_context(self, job_id: str) -> dict[str, Any]:
        if job_id not in self._gpu_contexts:
            return {"ok": False, "reason": "unknown job"}
        self._gpu_contexts[job_id] = GpuContextState.REBUILDING
        self._gpu_contexts[job_id] = GpuContextState.REBUILT
        fj = self._frozen.get(job_id)
        if fj is not None:
            fj.gpu_context = GpuContextState.REBUILT
        return {"ok": True, "job_id": job_id, "gpu_context": GpuContextState.REBUILT.value}

    def gpu_context_state(self, job_id: str) -> str:
        if job_id in self._gpu_contexts:
            return self._gpu_contexts[job_id].value
        fj = self._frozen.get(job_id)
        if fj is None:
            return GpuContextState.VALID.value
        return fj.gpu_context.value

    def is_suspended(self) -> bool:
        return self._suspended

    def current_reason(self) -> str | None:
        return self._current_reason.value if self._current_reason else None

    def timer_correction(self, measured_ts: float) -> float:
        """Correct a timestamp by subtracting suspended duration."""
        if not self._sessions:
            return measured_ts
        total_suspended = 0.0
        for ss in self._sessions.values():
            if ss.resumed_at is not None:
                total_suspended += ss.resumed_at - ss.suspended_at
            elif self._suspended:
                total_suspended += time.time() - ss.suspended_at
        return measured_ts - total_suspended

    def stats(self) -> dict[str, Any]:
        return {
            "suspended": self._suspended,
            "reason": self._current_reason.value if self._current_reason else None,
            "frozen_jobs": len(self._frozen),
            "sessions": len(self._sessions),
            "gpu_contexts_lost": sum(
                1 for ss in self._sessions.values() if ss.gpu_contexts_lost > 0
            ),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "suspended": self._suspended,
            "reason": self._current_reason.value if self._current_reason else None,
            "frozen": {jid: {
                "job_id": fj.job_id,
                "frozen_at": fj.frozen_at,
                "reason": fj.reason.value,
                "gpu_context": fj.gpu_context.value,
                "can_rebuild_gpu": fj.can_rebuild_gpu,
            } for jid, fj in self._frozen.items()},
            "sessions": {sid: {
                "session_id": ss.session_id,
                "suspended_at": ss.suspended_at,
                "reason": ss.reason.value,
                "frozen_jobs": ss.frozen_jobs,
                "resumed_at": ss.resumed_at,
                "gpu_contexts_lost": ss.gpu_contexts_lost,
            } for sid, ss in self._sessions.items()},
        }


def smoke_suspend() -> dict[str, Any]:
    sm = SuspendManager()
    sm.suspend(reason="manual", job_ids=["job1", "job2"])
    sm.freeze_job("job3", saved_state={"counter": 42})
    res = sm.resume(gpu_context_lost=True)
    return {
        "ok": True,
        "suspended_before": True,
        "resume": res,
        "stats": sm.stats(),
    }


__all__ = ["SuspendManager", "SuspendReason", "GpuContextState",
           "FrozenJob", "SuspendSession", "smoke_suspend"]