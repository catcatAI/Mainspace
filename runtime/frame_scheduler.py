"""Pure software frame-deadline scheduler and priority-inversion model.

This module operates only on synthetic work items and integer time units.
It does not call OS scheduling, locks, timers, display APIs, or devices.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from typing import Mapping


class FrameSchedulingError(ValueError):
    pass


class WorkClass(str, Enum):
    OS_CRITICAL = "os_critical"
    PRESENTATION_CONTROL = "presentation_control"
    APP_INTERACTIVE = "app_interactive"
    APP_BACKGROUND = "app_background"


_PRIORITY = {
    WorkClass.OS_CRITICAL: 0,
    WorkClass.PRESENTATION_CONTROL: 1,
    WorkClass.APP_INTERACTIVE: 2,
    WorkClass.APP_BACKGROUND: 3,
}


@dataclass(frozen=True)
class FrameWork:
    work_id: str
    application_id: str
    work_class: WorkClass
    submitted_at: float
    deadline: float
    cost: float
    generation: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.work_id, str) or not self.work_id.strip():
            raise FrameSchedulingError("work_id is required")
        if not isinstance(self.application_id, str) or not self.application_id.strip():
            raise FrameSchedulingError("application_id is required")
        if not isinstance(self.work_class, WorkClass):
            raise FrameSchedulingError("work_class must be WorkClass")
        for name in ("submitted_at", "deadline", "cost"):
            value = getattr(self, name)
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value)):
                raise FrameSchedulingError(f"{name} must be finite")
        if self.deadline <= self.submitted_at:
            raise FrameSchedulingError("deadline must follow submission")
        if self.cost <= 0:
            raise FrameSchedulingError("cost must be positive")
        if isinstance(self.generation, bool) or not isinstance(self.generation, int) or self.generation < 0:
            raise FrameSchedulingError("generation must be a non-negative integer")


@dataclass(frozen=True)
class DispatchResult:
    now: float
    executed: tuple[str, ...]
    deferred: tuple[str, ...]
    expired: tuple[str, ...]
    deadline_missed: tuple[str, ...]
    consumed_budget: float
    remaining_budget: float
    queue_depth: int


class FrameDeadlineScheduler:
    """Deterministic priority/deadline scheduler with bounded in-memory queue."""

    def __init__(self, *, max_queue: int = 256) -> None:
        if isinstance(max_queue, bool) or not isinstance(max_queue, int) or max_queue < 1:
            raise FrameSchedulingError("max_queue must be a positive integer")
        self.max_queue = max_queue
        self._queue: dict[str, FrameWork] = {}
        self._last_now: float | None = None
        self._last_generation: dict[str, int] = {}

    def submit(self, work: FrameWork) -> bool:
        if not isinstance(work, FrameWork):
            raise FrameSchedulingError("work must be FrameWork")
        if work.work_id in self._queue:
            raise FrameSchedulingError("duplicate work_id")
        replace_ids = []
        if work.work_class in (WorkClass.APP_INTERACTIVE, WorkClass.APP_BACKGROUND):
            previous = self._last_generation.get(work.application_id, -1)
            if work.generation <= previous:
                raise FrameSchedulingError("application frame generation is stale")
            # Only the newest pending frame per app is useful; coalesce older work.
            replace_ids = [queued_id for queued_id, queued in self._queue.items()
                           if queued.application_id == work.application_id
                           and queued.work_class in (WorkClass.APP_INTERACTIVE, WorkClass.APP_BACKGROUND)]
        if len(self._queue) - len(replace_ids) >= self.max_queue:
            raise FrameSchedulingError("work queue is full")
        for queued_id in replace_ids:
            del self._queue[queued_id]
        if work.work_class in (WorkClass.APP_INTERACTIVE, WorkClass.APP_BACKGROUND):
            self._last_generation[work.application_id] = work.generation
        self._queue[work.work_id] = work
        return True

    def dispatch(self, *, now: float, budget: float,
                 class_budgets: Mapping[WorkClass, float] | None = None) -> DispatchResult:
        for name, value in (("now", now), ("budget", budget)):
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or value < 0):
                raise FrameSchedulingError(f"{name} must be finite and non-negative")
        if self._last_now is not None and now < self._last_now:
            raise FrameSchedulingError("dispatch time must be monotonic")
        if class_budgets is not None:
            if not isinstance(class_budgets, Mapping):
                raise FrameSchedulingError("class_budgets must be a mapping")
            if any(not isinstance(key, WorkClass) for key in class_budgets):
                raise FrameSchedulingError("class budget keys must be WorkClass")
            for value in class_budgets.values():
                if (isinstance(value, bool) or not isinstance(value, (int, float))
                        or not math.isfinite(value) or value < 0):
                    raise FrameSchedulingError("class budgets must be finite and non-negative")
        self._last_now = float(now)

        class_remaining = (dict(class_budgets) if class_budgets is not None else None)
        executed: list[str] = []
        deferred: list[str] = []
        expired: list[str] = []
        missed: list[str] = []
        remaining = float(budget)
        ordered = sorted(
            self._queue.values(),
            key=lambda item: (_PRIORITY[item.work_class], item.deadline,
                              item.submitted_at, item.work_id),
        )
        for work in ordered:
            if work.deadline <= now:
                expired.append(work.work_id)
                del self._queue[work.work_id]
                continue
            if now + work.cost > work.deadline:
                missed.append(work.work_id)
                del self._queue[work.work_id]
                continue
            class_remaining_budget = (
                class_remaining.get(work.work_class, 0.0)
                if class_remaining is not None else None
            )
            if (work.cost <= remaining
                    and (class_remaining_budget is None or work.cost <= class_remaining_budget)):
                executed.append(work.work_id)
                remaining -= work.cost
                if class_remaining is not None:
                    class_remaining[work.work_class] = class_remaining_budget - work.cost
                del self._queue[work.work_id]
            else:
                deferred.append(work.work_id)

        return DispatchResult(
            now=float(now), executed=tuple(executed), deferred=tuple(deferred),
            expired=tuple(expired), deadline_missed=tuple(missed),
            consumed_budget=float(budget) - remaining,
            remaining_budget=remaining, queue_depth=len(self._queue),
        )

    @property
    def queue_depth(self) -> int:
        return len(self._queue)


@dataclass(frozen=True)
class LockContention:
    lock_id: str
    owner_class: WorkClass
    waiter_class: WorkClass
    critical_section_cost: float
    max_critical_section_cost: float = 1.0

    def __post_init__(self) -> None:
        if not isinstance(self.lock_id, str) or not self.lock_id.strip():
            raise FrameSchedulingError("lock_id is required")
        if not isinstance(self.owner_class, WorkClass) or not isinstance(self.waiter_class, WorkClass):
            raise FrameSchedulingError("lock classes must be WorkClass")
        for name in ("critical_section_cost", "max_critical_section_cost"):
            value = getattr(self, name)
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or value <= 0):
                raise FrameSchedulingError(f"{name} must be finite and positive")
        if self.critical_section_cost > self.max_critical_section_cost:
            raise FrameSchedulingError("critical section exceeds configured bound")


@dataclass(frozen=True)
class LockAnalysis:
    lock_id: str
    base_owner_class: WorkClass
    effective_owner_class: WorkClass
    waiter_class: WorkClass
    priority_inheritance_applied: bool
    inversion_present: bool
    bounded_blocking_cost: float


def analyze_lock_contention(contention: LockContention, *,
                            priority_inheritance: bool = True) -> LockAnalysis:
    """Model priority inheritance; no actual lock is acquired or modified."""
    if not isinstance(contention, LockContention):
        raise FrameSchedulingError("contention must be LockContention")
    if not isinstance(priority_inheritance, bool):
        raise FrameSchedulingError("priority_inheritance must be bool")
    owner_rank = _PRIORITY[contention.owner_class]
    waiter_rank = _PRIORITY[contention.waiter_class]
    inversion = owner_rank > waiter_rank
    inherited = inversion and priority_inheritance
    effective = contention.waiter_class if inherited else contention.owner_class
    return LockAnalysis(
        lock_id=contention.lock_id,
        base_owner_class=contention.owner_class,
        effective_owner_class=effective,
        waiter_class=contention.waiter_class,
        priority_inheritance_applied=inherited,
        inversion_present=inversion and not inherited,
        bounded_blocking_cost=float(contention.critical_section_cost),
    )


__all__ = [
    "FrameSchedulingError", "WorkClass", "FrameWork", "DispatchResult",
    "FrameDeadlineScheduler", "LockContention", "LockAnalysis",
    "analyze_lock_contention",
]
