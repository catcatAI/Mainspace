"""Software-only Presentation Supervisor model for frame continuity.

No pixels are rendered and no display, GPU, window-system, or OS API is used.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from types import MappingProxyType
from typing import Mapping

from runtime.presentation import Rect
from runtime.scene import SceneFrame
from runtime.resource_priority import (
    PolicyDecision,
    PresentationMode,
)


class PresentationSupervisorError(ValueError):
    pass


class AppVisualStatus(str, Enum):
    RUNNING = "running"
    STALLED = "stalled"
    FAILED = "failed"


class SubmitStatus(str, Enum):
    ACCEPTED = "accepted"
    COALESCED = "coalesced"
    REJECTED_POLICY = "rejected_policy"
    REJECTED_QUEUE = "rejected_queue"
    REJECTED_STALE = "rejected_stale"


@dataclass(frozen=True)
class SystemShellSurface:
    """System-owned status/recovery surface, independent of application frames."""

    visible: bool = True
    message: str = "Mainspace ready"
    presentation_mode: PresentationMode = PresentationMode.FULL


@dataclass(frozen=True)
class SystemFallbackSurface:
    """Bounded system-owned replacement overlay for one failed/stalled app."""

    application_id: str
    message: str
    bounds: Rect | None


@dataclass(frozen=True)
class AppPresentationState:
    application_id: str
    status: AppVisualStatus
    last_known_good: SceneFrame | None
    fallback: SystemFallbackSurface | None


@dataclass(frozen=True)
class FrameSubmission:
    application_id: str
    frame: SceneFrame
    submitted_at: float


@dataclass(frozen=True)
class SubmitResult:
    status: SubmitStatus
    reason: str


@dataclass(frozen=True)
class PresentationSnapshot:
    generation: int
    shell: SystemShellSurface
    applications: Mapping[str, AppPresentationState]
    pending_count: int
    coalesced_count: int
    rejected_count: int


class PresentationSupervisor:
    """Owns bounded app frame submissions and retained last-known-good frames."""

    def __init__(self, *, max_pending_frames: int = 3,
                 max_frame_commands: int = 2048, max_apps: int = 256) -> None:
        for name, value in (
            ("max_pending_frames", max_pending_frames),
            ("max_frame_commands", max_frame_commands),
            ("max_apps", max_apps),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise PresentationSupervisorError(f"{name} must be a positive integer")
        self.max_pending_frames = max_pending_frames
        self.max_frame_commands = max_frame_commands
        self.max_apps = max_apps
        self._applications: dict[str, AppPresentationState] = {}
        self._pending: dict[str, FrameSubmission] = {}
        self._shell = SystemShellSurface()
        self._mode = PresentationMode.FULL
        self._last_now: float | None = None
        self._generation = 0
        self._coalesced_count = 0
        self._rejected_count = 0

    @staticmethod
    def _validate_frame(frame: SceneFrame, max_commands: int) -> None:
        if not isinstance(frame, SceneFrame):
            raise PresentationSupervisorError("frame must be a SceneFrame")
        if len(frame.commands) > max_commands:
            raise PresentationSupervisorError("frame command budget exceeded")

    @staticmethod
    def _frame_bounds(frame: SceneFrame) -> Rect | None:
        commands = getattr(frame, "commands", ())
        if not commands:
            return None
        left = min(command.bounds.x for command in commands)
        top = min(command.bounds.y for command in commands)
        right = max(command.bounds.x + command.bounds.width for command in commands)
        bottom = max(command.bounds.y + command.bounds.height for command in commands)
        return Rect(left, top, right - left, bottom - top)

    def set_policy(self, decision: PolicyDecision) -> None:
        if not isinstance(decision, PolicyDecision):
            raise PresentationSupervisorError("decision must be a PolicyDecision")
        self._mode = decision.budget.presentation_mode
        self._shell = SystemShellSurface(
            visible=True,
            message=f"System status: {decision.state.value}",
            presentation_mode=self._mode,
        )
        if self._mode is PresentationMode.STATIC:
            self._rejected_count += len(self._pending)
            self._pending.clear()

    def set_system_message(self, message: str) -> None:
        if not isinstance(message, str) or not message.strip():
            raise PresentationSupervisorError("system message must be non-empty")
        self._shell = SystemShellSurface(True, message, self._mode)

    def submit_frame(self, application_id: str, frame: SceneFrame, *,
                     now: float) -> SubmitResult:
        if not isinstance(application_id, str) or not application_id.strip():
            raise PresentationSupervisorError("application_id is required")
        if (isinstance(now, bool) or not isinstance(now, (int, float))
                or not math.isfinite(now)):
            raise PresentationSupervisorError("now must be a finite timestamp")
        if self._last_now is not None and now < self._last_now:
            raise PresentationSupervisorError("submission time must be monotonic")
        self._validate_frame(frame, self.max_frame_commands)
        self._last_now = float(now)

        if self._mode is PresentationMode.STATIC:
            self._rejected_count += 1
            return SubmitResult(SubmitStatus.REJECTED_POLICY,
                                "static presentation policy preserves current frames")
        current = self._applications.get(application_id)
        pending = self._pending.get(application_id)
        newest_generation = -1
        if current is not None and current.last_known_good is not None:
            newest_generation = current.last_known_good.generation
        if pending is not None:
            newest_generation = max(newest_generation, pending.frame.generation)
        if frame.generation <= newest_generation:
            self._rejected_count += 1
            return SubmitResult(SubmitStatus.REJECTED_STALE,
                                "frame generation is not newer than retained state")
        known_apps = set(self._applications) | set(self._pending)
        if current is None and application_id not in known_apps and len(known_apps) >= self.max_apps:
            self._rejected_count += 1
            return SubmitResult(SubmitStatus.REJECTED_QUEUE,
                                "application presentation budget exceeded")
        if pending is None and len(self._pending) >= min(
                self.max_pending_frames, self._policy_queue_limit()):
            self._rejected_count += 1
            return SubmitResult(SubmitStatus.REJECTED_QUEUE,
                                "frame submission queue is full")

        status = SubmitStatus.COALESCED if pending is not None else SubmitStatus.ACCEPTED
        if pending is not None:
            self._coalesced_count += 1
        self._pending[application_id] = FrameSubmission(
            application_id, frame, float(now))
        return SubmitResult(status, "latest frame retained for bounded presentation")

    def _policy_queue_limit(self) -> int:
        # FULL/REDUCED/STATIC are the only modes. Static is rejected above.
        return self.max_pending_frames if self._mode is PresentationMode.FULL else min(2, self.max_pending_frames)

    def present_pending(self) -> PresentationSnapshot:
        for application_id, submission in sorted(
                self._pending.items(), key=lambda item: (item[1].submitted_at, item[0])):
            self._applications[application_id] = AppPresentationState(
                application_id=application_id,
                status=AppVisualStatus.RUNNING,
                last_known_good=submission.frame,
                fallback=None,
            )
        self._pending.clear()
        self._generation += 1
        return self.snapshot()

    def mark_stalled(self, application_id: str, *,
                     message: str = "Application stopped updating") -> PresentationSnapshot:
        return self._mark_unhealthy(application_id, AppVisualStatus.STALLED, message)

    def mark_failed(self, application_id: str, *,
                    message: str = "Application failed") -> PresentationSnapshot:
        return self._mark_unhealthy(application_id, AppVisualStatus.FAILED, message)

    def _mark_unhealthy(self, application_id: str, status: AppVisualStatus,
                        message: str) -> PresentationSnapshot:
        if application_id not in self._applications:
            raise PresentationSupervisorError("application has no presented frame")
        if not isinstance(message, str) or not message.strip():
            raise PresentationSupervisorError("fallback message must be non-empty")
        self._pending.pop(application_id, None)
        current = self._applications[application_id]
        fallback = SystemFallbackSurface(
            application_id, message,
            self._frame_bounds(current.last_known_good),
        )
        self._applications[application_id] = AppPresentationState(
            application_id, status, current.last_known_good, fallback)
        self._generation += 1
        return self.snapshot()

    def resume_app(self, application_id: str) -> PresentationSnapshot:
        current = self._applications.get(application_id)
        if current is None:
            raise PresentationSupervisorError("application has no retained frame")
        self._applications[application_id] = AppPresentationState(
            application_id, AppVisualStatus.RUNNING, current.last_known_good, None)
        self._generation += 1
        return self.snapshot()

    def snapshot(self) -> PresentationSnapshot:
        return PresentationSnapshot(
            generation=self._generation,
            shell=self._shell,
            applications=MappingProxyType(dict(self._applications)),
            pending_count=len(self._pending),
            coalesced_count=self._coalesced_count,
            rejected_count=self._rejected_count,
        )


__all__ = [
    "PresentationSupervisorError", "AppVisualStatus", "SubmitStatus",
    "SystemShellSurface", "SystemFallbackSurface", "AppPresentationState",
    "FrameSubmission", "SubmitResult", "PresentationSnapshot",
    "PresentationSupervisor",
]
