"""Software-only Presentation Supervisor model for frame continuity.

No pixels are rendered and no display, GPU, window-system, or OS API is used.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from threading import RLock
from functools import wraps
from types import MappingProxyType
from typing import Mapping

from runtime.presentation import Rect
from runtime.scene import SceneFrame
from runtime.presentation_asset_pipeline import (
    FrameAssetStatus, PreparedFrameAssets, PreparedAssetFallback,
    PresentationAssetPreparer,
)
from runtime.resource_priority import (
    PolicyDecision,
    PresentationMode,
)


def _owner_locked(method):
    """Serialize state access; release external leases only after Gate/lock exit."""
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        gate = self._freshness_gate
        if gate is None:
            with self._state_lock:
                result = method(self, *args, **kwargs)
                releases, self._deferred_releases = self._deferred_releases, []
        else:
            with gate.hold():
                with self._state_lock:
                    result = method(self, *args, **kwargs)
                    releases, self._deferred_releases = self._deferred_releases, []
        for item in releases:
            self._release_prepared(item)
        return result
    return wrapped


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
    REJECTED_PREPARATION = "rejected_preparation"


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
    asset_fallbacks: tuple[PreparedAssetFallback, ...] = ()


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
                 max_frame_commands: int = 2048, max_apps: int = 256,
                 asset_preparer: PresentationAssetPreparer | None = None,
                 freshness_gate=None) -> None:
        for name, value in (
            ("max_pending_frames", max_pending_frames),
            ("max_frame_commands", max_frame_commands),
            ("max_apps", max_apps),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise PresentationSupervisorError(f"{name} must be a positive integer")
        self._freshness_gate = freshness_gate
        self._state_lock = RLock()
        self._reservation_sequence = 0
        self._reservations: dict[str, int] = {}
        self._polling: dict[str, tuple[int, PreparedFrameAssets]] = {}
        self._deferred_releases: list[PreparedFrameAssets] = []
        self.max_pending_frames = max_pending_frames
        self.max_frame_commands = max_frame_commands
        if asset_preparer is not None and not isinstance(asset_preparer, PresentationAssetPreparer):
            raise PresentationSupervisorError("asset_preparer must be PresentationAssetPreparer")
        self.max_apps = max_apps
        self.asset_preparer = asset_preparer
        self._pending_prepared: dict[str, PreparedFrameAssets] = {}
        self._active_prepared: dict[str, PreparedFrameAssets] = {}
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
        with self._critical():
            with self._state_lock:
                self._mode = decision.budget.presentation_mode
                self._shell = SystemShellSurface(
                    visible=True,
                    message=f"System status: {decision.state.value}",
                    presentation_mode=self._mode,
                )
                releases = []
                if self._mode is PresentationMode.STATIC:
                    self._rejected_count += len(self._pending)
                    self._pending.clear()
                    self._reservations.clear()
                    polling_candidates = {id(item[1]) for item in self._polling.values()}
                    releases = [item for item in self._pending_prepared.values()
                                if id(item) not in polling_candidates]
                    self._pending_prepared.clear()
        for item in releases:
            self._release_prepared(item)

    @_owner_locked
    def set_system_message(self, message: str) -> None:
        if not isinstance(message, str) or not message.strip():
            raise PresentationSupervisorError("system message must be non-empty")
        self._shell = SystemShellSurface(True, message, self._mode)

    def _submit_frame_locked(self, application_id: str, frame: SceneFrame, *,
                             now: float, preserve_prepared: bool = False) -> SubmitResult:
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
        self._reservations.pop(application_id, None)
        if pending is not None:
            self._coalesced_count += 1
        if not preserve_prepared:
            replaced_prepared = self._pending_prepared.pop(application_id, None)
            if replaced_prepared is not None:
                polling = self._polling.get(application_id)
                if polling is None or polling[1] is not replaced_prepared:
                    self._deferred_releases.append(replaced_prepared)
        self._pending[application_id] = FrameSubmission(
            application_id, frame, float(now))
        return SubmitResult(status, "latest frame retained for bounded presentation")

    @_owner_locked
    def submit_frame(self, application_id: str, frame: SceneFrame, *,
                     now: float) -> SubmitResult:
        return self._submit_frame_locked(application_id, frame, now=now)

    def _release_prepared(self, prepared: PreparedFrameAssets | None) -> int:
        if prepared is None or self.asset_preparer is None:
            return 0
        return self.asset_preparer.release_frame(prepared)

    def _record_preparation_failure(self, application_id: str,
                                    candidate: PreparedFrameAssets) -> None:
        diagnostics = tuple(candidate.fallbacks.values())
        current = self._applications.get(application_id)
        if current is not None:
            self._applications[application_id] = AppPresentationState(
                application_id, current.status, current.last_known_good,
                current.fallback, diagnostics,
            )
            return
        self._applications[application_id] = AppPresentationState(
            application_id, AppVisualStatus.FAILED, None,
            SystemFallbackSurface(application_id, "Frame preparation failed",
                                 self._frame_bounds(candidate.frame)),
            diagnostics,
        )
        self._generation += 1

    def _critical(self):
        """Return the shared Gate context or a no-op context for standalone use."""
        from contextlib import nullcontext
        return self._freshness_gate.hold() if self._freshness_gate is not None else nullcontext()

    def _next_reservation_locked(self, application_id: str) -> int:
        self._reservation_sequence += 1
        token = self._reservation_sequence
        self._reservations[application_id] = token
        return token

    def submit_prepared_frame(self, application_id: str, frame: SceneFrame, *,
                              now: float) -> SubmitResult:
        """Two-phase preparation with rollback to the prior pending frame on failure."""
        if self.asset_preparer is None:
            raise PresentationSupervisorError("asset_preparer is not configured")
        if not isinstance(application_id, str) or not application_id.strip():
            raise PresentationSupervisorError("application_id is required")
        with self._critical():
            with self._state_lock:
                if application_id in self._polling or application_id in self._reservations:
                    return SubmitResult(SubmitStatus.REJECTED_QUEUE,
                                        "an asset preparation callback is already in progress for this application")
                previous_submission = self._pending.get(application_id)
                result = self._submit_frame_locked(
                    application_id, frame, now=now, preserve_prepared=True)
                if result.status not in {SubmitStatus.ACCEPTED, SubmitStatus.COALESCED}:
                    return result
                submission = self._pending.get(application_id)
                if submission is None or submission.frame is not frame:
                    return SubmitResult(SubmitStatus.REJECTED_STALE,
                                        "candidate was superseded before preparation reservation")
                token = self._next_reservation_locked(application_id)
        try:
            candidate = self.asset_preparer.begin_frame(
                application_id, frame, lease_scope_id=f"g{frame.generation}")
        except Exception:
            with self._critical():
                with self._state_lock:
                    if self._reservations.get(application_id) == token:
                        self._reservations.pop(application_id, None)
                        if self._pending.get(application_id) is submission:
                            if previous_submission is None:
                                self._pending.pop(application_id, None)
                            else:
                                self._pending[application_id] = previous_submission
            raise

        release_candidate = False
        release_previous: PreparedFrameAssets | None = None
        result_after = result
        with self._critical():
            with self._state_lock:
                current = self._pending.get(application_id)
                valid = (self._reservations.get(application_id) == token
                         and current is submission and current.frame is frame
                         and self._mode is not PresentationMode.STATIC)
                if not valid:
                    release_candidate = True
                    result_after = SubmitResult(
                        SubmitStatus.REJECTED_STALE,
                        "preparation result invalidated by a newer frame, close or policy change")
                else:
                    self._reservations.pop(application_id, None)
                    if candidate.status in {FrameAssetStatus.BACKPRESSURED, FrameAssetStatus.STALE}:
                        if previous_submission is None:
                            self._pending.pop(application_id, None)
                        else:
                            self._pending[application_id] = previous_submission
                        self._rejected_count += 1
                        release_candidate = True
                        result_after = SubmitResult(
                            SubmitStatus.REJECTED_QUEUE,
                            f"candidate asset preparation is {candidate.status.value}")
                    elif candidate.status is FrameAssetStatus.READY_WITH_FALLBACK:
                        if previous_submission is None:
                            self._pending.pop(application_id, None)
                        else:
                            self._pending[application_id] = previous_submission
                        self._record_preparation_failure(application_id, candidate)
                        self._rejected_count += 1
                        release_candidate = True
                        result_after = SubmitResult(
                            SubmitStatus.REJECTED_PREPARATION,
                            "candidate contains unavailable assets; last-known-good retained")
                    elif any(item.error_code == "AssetAsyncCapacityError"
                             for item in candidate.fallbacks.values()):
                        if previous_submission is None:
                            self._pending.pop(application_id, None)
                        else:
                            self._pending[application_id] = previous_submission
                        self._rejected_count += 1
                        release_candidate = True
                        result_after = SubmitResult(
                            SubmitStatus.REJECTED_QUEUE,
                            "candidate asset admission was partially backpressured")
                    else:
                        release_previous = self._pending_prepared.get(application_id)
                        self._pending_prepared[application_id] = candidate
        if release_candidate:
            self._release_prepared(candidate)
        if release_previous is not None:
            self._release_prepared(release_previous)
        return result_after

    def poll_prepared_frames(self) -> Mapping[str, FrameAssetStatus]:
        """Poll each reserved candidate outside locks, then commit only exact live tokens."""
        if self.asset_preparer is None:
            raise PresentationSupervisorError("asset_preparer is not configured")
        with self._critical():
            with self._state_lock:
                work = []
                for app_id, candidate in tuple(self._pending_prepared.items()):
                    if app_id in self._polling or app_id in self._reservations:
                        continue
                    token = self._next_reservation_locked(app_id)
                    self._polling[app_id] = (token, candidate)
                    work.append((app_id, candidate, token))
        statuses: dict[str, FrameAssetStatus] = {}
        releases: list[PreparedFrameAssets] = []
        for app_id, candidate, token in work:
            try:
                updated = self.asset_preparer.poll_frame(candidate)
            except Exception:
                release_original = False
                with self._critical():
                    with self._state_lock:
                        still_reserved = self._reservations.get(app_id) == token
                        if still_reserved:
                            self._reservations.pop(app_id, None)
                        else:
                            release_original = True
                        if self._polling.get(app_id, (None, None))[0] == token:
                            self._polling.pop(app_id, None)
                if release_original:
                    self._release_prepared(candidate)
                raise
            statuses[app_id] = updated.status
            with self._critical():
                with self._state_lock:
                    valid = (self._reservations.get(app_id) == token
                             and self._pending_prepared.get(app_id) is candidate)
                    if not valid:
                        releases.append(updated)
                        if self._polling.get(app_id, (None, None))[0] == token:
                            self._polling.pop(app_id, None)
                        continue
                    self._reservations.pop(app_id, None)
                    self._polling.pop(app_id, None)
                    if updated.status is FrameAssetStatus.STALE:
                        self._pending_prepared.pop(app_id, None)
                        self._pending.pop(app_id, None)
                        releases.append(updated)
                    elif updated.status is FrameAssetStatus.READY_WITH_FALLBACK:
                        self._pending_prepared.pop(app_id, None)
                        self._pending.pop(app_id, None)
                        self._record_preparation_failure(app_id, updated)
                        releases.append(updated)
                    else:
                        self._pending_prepared[app_id] = updated
        for item in releases:
            self._release_prepared(item)
        return MappingProxyType(statuses)

    def active_prepared_frame(self, application_id: str) -> PreparedFrameAssets | None:
        """Return the immutable prepared resources owned by the visible frame."""
        with self._state_lock:
            return self._active_prepared.get(application_id)

    def pending_prepared_frame(self, application_id: str) -> PreparedFrameAssets | None:
        """Return the immutable candidate preparation state, if one exists."""
        with self._state_lock:
            return self._pending_prepared.get(application_id)

    def close_application(self, application_id: str) -> bool:
        """Invalidate in-flight callbacks, detach leases under Gate, release outside."""
        with self._critical():
            with self._state_lock:
                self._reservations.pop(application_id, None)
                existed = application_id in self._applications or application_id in self._pending
                self._pending.pop(application_id, None)
                pending = self._pending_prepared.pop(application_id, None)
                polling = self._polling.get(application_id)
                if polling is not None and polling[1] is pending:
                    pending = None  # the in-flight poll owns retirement
                active = self._active_prepared.pop(application_id, None)
                self._applications.pop(application_id, None)
        self._release_prepared(pending)
        self._release_prepared(active)
        return existed

    def _policy_queue_limit(self) -> int:
        # FULL/REDUCED/STATIC are the only modes. Static is rejected above.
        return self.max_pending_frames if self._mode is PresentationMode.FULL else min(2, self.max_pending_frames)

    def present_pending(self) -> PresentationSnapshot:
        """Promote immutable candidates under Gate; retire old leases afterward."""
        releases: list[PreparedFrameAssets] = []
        with self._critical():
            with self._state_lock:
                promoted: list[str] = []
                for application_id, submission in sorted(
                        self._pending.items(), key=lambda item: (item[1].submitted_at, item[0])):
                    if application_id in self._reservations:
                        continue
                    candidate = self._pending_prepared.get(application_id)
                    if candidate is not None and candidate.status is not FrameAssetStatus.READY:
                        continue
                    old_active = self._active_prepared.get(application_id)
                    self._applications[application_id] = AppPresentationState(
                        application_id=application_id,
                        status=AppVisualStatus.RUNNING,
                        last_known_good=submission.frame,
                        fallback=None,
                        asset_fallbacks=tuple(candidate.fallbacks.values()) if candidate is not None else (),
                    )
                    if candidate is not None:
                        self._active_prepared[application_id] = candidate
                        self._pending_prepared.pop(application_id, None)
                    elif application_id in self._active_prepared:
                        self._active_prepared.pop(application_id, None)
                    promoted.append(application_id)
                    if old_active is not None and old_active is not candidate:
                        releases.append(old_active)
                for application_id in promoted:
                    self._pending.pop(application_id, None)
                    self._reservations.pop(application_id, None)
                if promoted:
                    self._generation += 1
                snapshot = self._snapshot_locked()
        for item in releases:
            self._release_prepared(item)
        return snapshot

    def mark_stalled(self, application_id: str, *,
                     message: str = "Application stopped updating") -> PresentationSnapshot:
        return self._mark_unhealthy(application_id, AppVisualStatus.STALLED, message)

    def mark_failed(self, application_id: str, *,
                    message: str = "Application failed") -> PresentationSnapshot:
        return self._mark_unhealthy(application_id, AppVisualStatus.FAILED, message)

    @_owner_locked
    def _mark_unhealthy(self, application_id: str, status: AppVisualStatus,
                        message: str) -> PresentationSnapshot:
        if application_id not in self._applications:
            raise PresentationSupervisorError("application has no presented frame")
        if not isinstance(message, str) or not message.strip():
            raise PresentationSupervisorError("fallback message must be non-empty")
        self._pending.pop(application_id, None)
        self._reservations.pop(application_id, None)
        pending_prepared = self._pending_prepared.pop(application_id, None)
        polling = self._polling.get(application_id)
        if pending_prepared is not None and (polling is None or polling[1] is not pending_prepared):
            self._deferred_releases.append(pending_prepared)
        current = self._applications[application_id]
        fallback = SystemFallbackSurface(
            application_id, message,
            self._frame_bounds(current.last_known_good),
        )
        self._applications[application_id] = AppPresentationState(
            application_id, status, current.last_known_good, fallback,
            current.asset_fallbacks)
        self._generation += 1
        return self.snapshot()

    @_owner_locked
    def resume_app(self, application_id: str) -> PresentationSnapshot:
        current = self._applications.get(application_id)
        if current is None:
            raise PresentationSupervisorError("application has no retained frame")
        self._applications[application_id] = AppPresentationState(
            application_id, AppVisualStatus.RUNNING, current.last_known_good, None,
            current.asset_fallbacks)
        self._generation += 1
        return self.snapshot()

    def _snapshot_locked(self) -> PresentationSnapshot:
        return PresentationSnapshot(
            generation=self._generation,
            shell=self._shell,
            applications=MappingProxyType(dict(self._applications)),
            pending_count=len(self._pending),
            coalesced_count=self._coalesced_count,
            rejected_count=self._rejected_count,
        )

    def snapshot(self) -> PresentationSnapshot:
        """Read immutable state under the local lock; callers may already hold Gate."""
        with self._state_lock:
            return self._snapshot_locked()



__all__ = [
    "PresentationSupervisorError", "AppVisualStatus", "SubmitStatus",
    "SystemShellSurface", "SystemFallbackSurface", "AppPresentationState",
    "FrameSubmission", "SubmitResult", "PresentationSnapshot",
    "PresentationSupervisor",
]
