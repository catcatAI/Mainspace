"""Software-level scheduling classification (vol 12 §3).

No actual kernel scheduling; tracks job classes, CPU weights, throttling
decisions and background-work windows.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Optional
from enum import Enum


class SchedClass(str, Enum):
    FOREGROUND = "foreground"
    BACKGROUND = "background"
    LATENCY_CRITICAL = "latency_critical"


# CPU weight per class (relative)
CLASS_WEIGHTS = {
    SchedClass.FOREGROUND: 100,
    SchedClass.BACKGROUND: 10,
    SchedClass.LATENCY_CRITICAL: 200,
}

# Max CPU% for latency-critical (vol 12 §3.1: ≤ 5%)
LC_MAX_CPU_PCT = 5.0
# RTTIME limit (ms) for latency-critical
LC_RTTIME_MS = 2000


@dataclass
class JobSched:
    job_id: str
    sched_class: SchedClass = SchedClass.BACKGROUND
    cpu_weight: int = 10
    cpu_pct_limit: float = 0.0  # 0 = unlimited
    rttime_ms: int = 0
    throttled: bool = False
    last_input_ts: float = 0.0
    fullscreen: bool = False
    has_gpu_submit: bool = False
    has_input_grab: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "sched_class": self.sched_class.value,
            "cpu_weight": self.cpu_weight,
            "cpu_pct_limit": self.cpu_pct_limit,
            "rttime_ms": self.rttime_ms,
            "throttled": self.throttled,
            "last_input_ts": self.last_input_ts,
            "fullscreen": self.fullscreen,
            "has_gpu_submit": self.has_gpu_submit,
            "has_input_grab": self.has_input_grab,
        }


class SchedulingManager:
    def __init__(self, *, core_scheduling_enabled: bool = False) -> None:
        self._jobs: dict[str, JobSched] = {}
        self.core_scheduling_enabled = core_scheduling_enabled
        self._background_paused: bool = False
        self._background_pause_reason: str = ""
        self._idle_since: float | None = None
        self._performance_mode: str = "balanced"  # balanced/performance/quiet

    def register(self, job_id: str, sched_class: str | SchedClass = SchedClass.BACKGROUND,
                *, cpu_weight: int | None = None) -> JobSched:
        if isinstance(sched_class, str):
            sched_class = SchedClass(sched_class)
        if job_id in self._jobs:
            return self._jobs[job_id]
        j = JobSched(
            job_id=job_id,
            sched_class=sched_class,
            cpu_weight=cpu_weight if cpu_weight is not None else CLASS_WEIGHTS[sched_class],
        )
        if sched_class == SchedClass.LATENCY_CRITICAL:
            j.cpu_pct_limit = LC_MAX_CPU_PCT
            j.rttime_ms = LC_RTTIME_MS
        self._jobs[job_id] = j
        return j

    def unregister(self, job_id: str) -> bool:
        return self._jobs.pop(job_id, None) is not None

    def get(self, job_id: str) -> JobSched | None:
        return self._jobs.get(job_id)

    def classify(self, job_id: str, sched_class: str | SchedClass) -> dict[str, Any]:
        if isinstance(sched_class, str):
            sched_class = SchedClass(sched_class)
        j = self._jobs.get(job_id)
        if j is None:
            j = self.register(job_id, sched_class)
        old = j.sched_class
        j.sched_class = sched_class
        j.cpu_weight = CLASS_WEIGHTS[sched_class]
        if sched_class == SchedClass.LATENCY_CRITICAL:
            j.cpu_pct_limit = LC_MAX_CPU_PCT
            j.rttime_ms = LC_RTTIME_MS
        else:
            j.cpu_pct_limit = 0.0
            j.rttime_ms = 0
        return {"ok": True, "job_id": job_id, "from": old.value,
                "to": sched_class.value, "cpu_weight": j.cpu_weight}

    def set_foreground(self, job_id: str) -> dict[str, Any]:
        return self.classify(job_id, SchedClass.FOREGROUND)

    def set_background(self, job_id: str) -> dict[str, Any]:
        return self.classify(job_id, SchedClass.BACKGROUND)

    def set_latency_critical(self, job_id: str) -> dict[str, Any]:
        return self.classify(job_id, SchedClass.LATENCY_CRITICAL)

    def update_input(self, job_id: str, ts: float | None = None) -> None:
        j = self._jobs.get(job_id)
        if j is not None:
            j.last_input_ts = ts if ts is not None else time.time()

    def update_signals(self, job_id: str, *, fullscreen: bool | None = None,
                       has_gpu_submit: bool | None = None,
                       has_input_grab: bool | None = None) -> None:
        j = self._jobs.get(job_id)
        if j is None:
            return
        if fullscreen is not None:
            j.fullscreen = fullscreen
        if has_gpu_submit is not None:
            j.has_gpu_submit = has_gpu_submit
        if has_input_grab is not None:
            j.has_input_grab = has_input_grab

    def is_gaming(self) -> bool:
        """Detect gaming: fullscreen + gpu submit + input grab."""
        for j in self._jobs.values():
            if j.fullscreen and j.has_gpu_submit and j.has_input_grab:
                return True
        return False

    def pause_background(self, reason: str = "") -> None:
        self._background_paused = True
        self._background_pause_reason = reason
        for j in self._jobs.values():
            if j.sched_class == SchedClass.BACKGROUND:
                j.throttled = True

    def resume_background(self) -> None:
        self._background_paused = False
        self._background_pause_reason = ""
        for j in self._jobs.values():
            if j.sched_class == SchedClass.BACKGROUND:
                j.throttled = False

    def background_paused(self) -> bool:
        return self._background_paused

    def background_pause_reason(self) -> str:
        return self._background_pause_reason

    def set_performance_mode(self, mode: str) -> dict[str, Any]:
        if mode not in ("balanced", "performance", "quiet"):
            return {"ok": False, "reason": "unknown mode"}
        self._performance_mode = mode
        if mode == "performance":
            self.resume_background()
        elif mode == "quiet":
            self.pause_background("quiet mode")
        return {"ok": True, "mode": mode}

    def performance_mode(self) -> str:
        return self._performance_mode

    def auto_pause_background(self) -> dict[str, Any]:
        """Auto-pause background work if gaming detected."""
        if self.is_gaming():
            if not self._background_paused:
                self.pause_background("gaming detected")
                return {"paused": True, "reason": "gaming detected"}
            return {"paused": True, "reason": self._background_pause_reason}
        return {"paused": False, "reason": ""}

    def by_class(self, sched_class: str | SchedClass) -> list[JobSched]:
        if isinstance(sched_class, str):
            sched_class = SchedClass(sched_class)
        return [j for j in self._jobs.values() if j.sched_class == sched_class]

    def list_jobs(self) -> list[JobSched]:
        return list(self._jobs.values())

    def list_ids(self) -> list[str]:
        return list(self._jobs.keys())

    def stats(self) -> dict[str, Any]:
        counts = {c.value: 0 for c in SchedClass}
        for j in self._jobs.values():
            counts[j.sched_class.value] += 1
        return {
            "total_jobs": len(self._jobs),
            "by_class": counts,
            "background_paused": self._background_paused,
            "background_pause_reason": self._background_pause_reason,
            "performance_mode": self._performance_mode,
            "is_gaming": self.is_gaming(),
            "core_scheduling_enabled": self.core_scheduling_enabled,
        }

    def to_dict(self) -> dict[str, Any]:
        return {jid: j.to_dict() for jid, j in self._jobs.items()}


def smoke_scheduling() -> dict[str, Any]:
    sm = SchedulingManager()
    sm.register("fg_job", SchedClass.FOREGROUND)
    sm.register("bg_job", SchedClass.BACKGROUND)
    sm.register("lc_job", SchedClass.LATENCY_CRITICAL)
    sm.update_signals("lc_job", fullscreen=True, has_gpu_submit=True, has_input_grab=True)
    sm.auto_pause_background()
    return {
        "ok": True,
        "stats": sm.stats(),
        "is_gaming": sm.is_gaming(),
        "background_paused": sm.background_paused(),
        "lc_job": sm.get("lc_job").to_dict(),
    }


__all__ = ["SchedClass", "JobSched", "SchedulingManager", "smoke_scheduling"]