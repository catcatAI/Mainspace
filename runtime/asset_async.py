"""Bounded cooperative asset-load lifecycle; no thread, codec or device backend."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol
from threading import Lock
from functools import wraps

from runtime.asset_decode import AssetDecodeService, DecodeLimits, DecodedImage
from runtime.assets import AssetBudgetExceeded, AssetError, AssetIntegrityError, AssetManifest
from runtime.resource_priority import ResourceBudget


class AssetAsyncError(AssetError):
    pass


class AssetAsyncStaleError(AssetAsyncError):
    pass


class AssetAsyncCapacityError(AssetBudgetExceeded):
    """Admission backpressure; no new job or scene generation was published."""


class AssetLoadStatus(str, Enum):
    PENDING = "pending"
    READY = "ready"
    FAILED = "failed"
    CANCELLED = "cancelled"
    STALE = "stale"


class _JobState(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True)
class AssetKey:
    asset_id: str
    version: str
    content_hash: str

    @classmethod
    def from_manifest(cls, manifest: AssetManifest) -> "AssetKey":
        return cls(manifest.asset_id, manifest.version, manifest.content_hash)


@dataclass(frozen=True)
class AssetRequestHandle:
    request_id: int
    key: AssetKey
    scene_id: str
    scene_generation: int
    consumer_id: str
    alt_text: str


@dataclass(frozen=True)
class AssetFallback:
    asset_id: str
    version: str
    alt_text: str
    reason: str
    error_code: str | None = None
    placeholder_kind: str = "asset-unavailable"
    preserve_bounds: bool = True
    preserve_semantics: bool = True


@dataclass(frozen=True)
class AssetLoadOutcome:
    status: AssetLoadStatus
    handle: AssetRequestHandle
    decoded_image: DecodedImage | None = None
    fallback: AssetFallback | None = None
    error_code: str | None = None


@dataclass(frozen=True)
class AssetWorkProgress:
    consumed_bytes: int
    complete: bool = False
    decoded_image: DecodedImage | None = None
    error_code: str | None = None
    error_message: str | None = None

    def __post_init__(self) -> None:
        if (isinstance(self.consumed_bytes, bool)
                or not isinstance(self.consumed_bytes, int)
                or self.consumed_bytes < 0):
            raise AssetAsyncError("worker consumed_bytes must be a non-negative integer")
        if not isinstance(self.complete, bool):
            raise AssetAsyncError("worker complete must be bool")
        if self.error_code is not None and (
            not isinstance(self.error_code, str) or not self.error_code
            or len(self.error_code) > 64
        ):
            raise AssetAsyncError("worker error_code must be 1..64 characters")
        if self.error_message is not None and (
            not isinstance(self.error_message, str) or len(self.error_message) > 256
        ):
            raise AssetAsyncError("worker error_message exceeds 256 characters")
        if self.error_message is not None and self.error_code is None:
            raise AssetAsyncError("worker error_message requires error_code")
        if self.complete:
            if self.error_code is None and not isinstance(self.decoded_image, DecodedImage):
                raise AssetAsyncError("completed worker step requires decoded_image or error_code")
            if self.error_code is not None and self.decoded_image is not None:
                raise AssetAsyncError("failed worker step cannot also return decoded_image")
        elif self.decoded_image is not None or self.error_code is not None:
            raise AssetAsyncError("nonterminal worker step cannot publish result or error")


@dataclass(frozen=True)
class AssetAsyncLimits:
    max_pending_jobs: int = 64
    max_retained_jobs: int = 256
    max_inflight: int = 4
    max_leases_per_asset: int = 64
    max_total_encoded_bytes: int = 64 * 1024 * 1024
    max_total_decoded_bytes: int = 64 * 1024 * 1024
    max_steps_per_tick: int = 16
    max_step_bytes: int = 256 * 1024
    max_scene_generations: int = 1024

    def __post_init__(self) -> None:
        for name in (
            "max_pending_jobs", "max_retained_jobs", "max_inflight",
            "max_leases_per_asset", "max_total_encoded_bytes",
            "max_total_decoded_bytes", "max_steps_per_tick", "max_step_bytes",
            "max_scene_generations",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise AssetAsyncError(f"{name} must be a positive integer")
        if self.max_inflight > self.max_pending_jobs:
            raise AssetAsyncError("max_inflight cannot exceed max_pending_jobs")
        if self.max_retained_jobs < self.max_pending_jobs:
            raise AssetAsyncError("max_retained_jobs cannot be below max_pending_jobs")


@dataclass(frozen=True)
class AssetPumpReport:
    started_jobs: int = 0
    worker_steps: int = 0
    completed_jobs: int = 0
    failed_jobs: int = 0
    consumed_bytes: int = 0


class AsyncAssetWorker(Protocol):
    """Nonblocking worker adapter. Real completions must be marshalled to pump owner."""

    def start(self, manifest: AssetManifest, limits: DecodeLimits) -> Any:
        """Create a task token only; do not perform blocking load/decode here."""
        ...

    def step(self, token: Any, budget_bytes: int) -> AssetWorkProgress:
        """Perform no more than budget_bytes work and return explicit progress."""
        ...

    def cancel(self, token: Any) -> None:
        """Request cancellation; must not mutate coordinator state through callbacks."""
        ...


@dataclass
class _AssetJob:
    job_id: int
    key: AssetKey
    manifest: AssetManifest
    state: _JobState
    reserved_encoded_bytes: int
    reserved_decoded_bytes: int
    leases: dict[int, AssetRequestHandle] = field(default_factory=dict)
    token: Any = None
    decoded_image: DecodedImage | None = None
    error_code: str | None = None
    error_message: str | None = None


def _coordinator_locked(method):
    """Serialize public state access; callbacks must never re-enter this coordinator."""
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapped


class AssetAsyncCoordinator:
    """Deterministic cooperative queue with coalesced leases and generation fencing.

    Worker start/step/cancel callbacks execute under the coordinator's non-reentrant
    lock. Implementations must be bounded and must not call back into this coordinator
    or into Presentation/owner APIs.
    """

    def __init__(self, worker: AsyncAssetWorker, decoder: AssetDecodeService, *,
                 limits: AssetAsyncLimits | None = None) -> None:
        if not all(callable(getattr(worker, name, None)) for name in ("start", "step", "cancel")):
            raise AssetAsyncError("worker must provide start/step/cancel")
        if not isinstance(decoder, AssetDecodeService):
            raise AssetAsyncError("decoder must be AssetDecodeService")
        if limits is not None and not isinstance(limits, AssetAsyncLimits):
            raise AssetAsyncError("limits must be AssetAsyncLimits")
        self._lock = Lock()
        self.worker = worker
        self.decoder = decoder
        self.limits = limits or AssetAsyncLimits()
        self._jobs_by_key: dict[AssetKey, _AssetJob] = {}
        self._jobs_by_id: dict[int, _AssetJob] = {}
        self._leases: dict[int, AssetRequestHandle] = {}
        self._queued: deque[int] = deque()
        self._running: deque[int] = deque()
        self._scene_generations: dict[str, int] = {}
        self._next_job_id = 1
        self._next_request_id = 1
        self._reserved_encoded_bytes = 0
        self._reserved_decoded_bytes = 0

    @property
    @_coordinator_locked
    def queued_count(self) -> int:
        return len(self._queued)

    @property
    @_coordinator_locked
    def inflight_count(self) -> int:
        return len(self._running)

    @property
    @_coordinator_locked
    def retained_job_count(self) -> int:
        return len(self._jobs_by_id)

    @property
    @_coordinator_locked
    def lease_count(self) -> int:
        return len(self._leases)

    @property
    @_coordinator_locked
    def reserved_encoded_bytes(self) -> int:
        return self._reserved_encoded_bytes

    @property
    @_coordinator_locked
    def reserved_decoded_bytes(self) -> int:
        return self._reserved_decoded_bytes

    @property
    @_coordinator_locked
    def scene_generation_count(self) -> int:
        return len(self._scene_generations)

    @_coordinator_locked
    def submit(self, manifest: AssetManifest, *, scene_id: str,
               scene_generation: int, consumer_id: str) -> AssetRequestHandle:
        self.decoder.validate_manifest(manifest)
        self._validate_label("scene_id", scene_id)
        self._validate_label("consumer_id", consumer_id)
        if (isinstance(scene_generation, bool) or not isinstance(scene_generation, int)
                or scene_generation < 1):
            raise AssetAsyncError("scene_generation must be a positive integer")

        current = self._scene_generations.get(scene_id)
        new_scene_slot = current is None
        if new_scene_slot and len(self._scene_generations) >= self.limits.max_scene_generations:
            raise AssetAsyncCapacityError("scene generation registry capacity exhausted")
        if current is not None and scene_generation < current:
            raise AssetAsyncStaleError("request scene generation is stale")
        generation_advance = current is not None and scene_generation > current

        key = AssetKey.from_manifest(manifest)
        job = self._jobs_by_key.get(key)
        if job is not None:
            if job.manifest != manifest:
                raise AssetIntegrityError("asset key was rebound to different manifest metadata")
            if len(job.leases) >= self.limits.max_leases_per_asset:
                raise AssetAsyncCapacityError("asset lease count budget exceeded")
            handle = self._new_handle(key, scene_id, scene_generation, consumer_id,
                                      manifest.alt_text)
            # Publish the new-generation lease before fencing old leases. If this
            # is the only consumer of a shared job, adding first prevents the old
            # generation cleanup from retiring the job underneath the new request.
            job.leases[handle.request_id] = handle
            self._leases[handle.request_id] = handle
            if new_scene_slot:
                self._scene_generations[scene_id] = scene_generation
            elif generation_advance:
                self._advance_scene_generation(scene_id, scene_generation)
            return handle

        active_jobs = sum(
            1 for item in self._jobs_by_id.values()
            if item.state in {_JobState.QUEUED, _JobState.RUNNING}
        )
        if active_jobs >= self.limits.max_pending_jobs:
            raise AssetAsyncCapacityError("pending asset job capacity exhausted")
        if len(self._jobs_by_id) >= self.limits.max_retained_jobs:
            raise AssetAsyncCapacityError("retained asset job capacity exhausted")

        encoded_reservation = manifest.byte_length
        if self._reserved_encoded_bytes + encoded_reservation > self.limits.max_total_encoded_bytes:
            raise AssetAsyncCapacityError("reserved encoded asset memory budget exhausted")
        if manifest.width is not None:
            decoded_reservation = manifest.width * manifest.height * 4
        else:
            decoded_reservation = self.decoder.limits.max_decoded_bytes
        if decoded_reservation > self.limits.max_total_decoded_bytes:
            raise AssetAsyncCapacityError("single asset decoded reservation exceeds total budget")
        if self._reserved_decoded_bytes + decoded_reservation > self.limits.max_total_decoded_bytes:
            raise AssetAsyncCapacityError("reserved decoded asset memory budget exhausted")

        # Publish the generation, scene slot and job only after every admission check.
        if new_scene_slot:
            self._scene_generations[scene_id] = scene_generation
        elif generation_advance:
            self._advance_scene_generation(scene_id, scene_generation)
        job_id = self._next_job_id
        self._next_job_id += 1
        job = _AssetJob(job_id, key, manifest, _JobState.QUEUED,
                        encoded_reservation, decoded_reservation)
        handle = self._new_handle(key, scene_id, scene_generation, consumer_id,
                                  manifest.alt_text)
        job.leases[handle.request_id] = handle
        self._jobs_by_key[key] = job
        self._jobs_by_id[job_id] = job
        self._leases[handle.request_id] = handle
        self._queued.append(job_id)
        self._reserved_encoded_bytes += encoded_reservation
        self._reserved_decoded_bytes += decoded_reservation
        return handle

    @staticmethod
    def _validate_label(name: str, value: str) -> None:
        if not isinstance(value, str) or not value.strip() or len(value) > 256:
            raise AssetAsyncError(f"{name} must be a non-empty string of at most 256 characters")

    def _new_handle(self, key: AssetKey, scene_id: str, generation: int,
                    consumer_id: str, alt_text: str) -> AssetRequestHandle:
        request_id = self._next_request_id
        self._next_request_id += 1
        return AssetRequestHandle(request_id, key, scene_id, generation,
                                  consumer_id, alt_text)

    @_coordinator_locked
    def advance_scene_generation(self, scene_id: str, generation: int) -> int:
        return self._advance_scene_generation(scene_id, generation)

    def _advance_scene_generation(self, scene_id: str, generation: int) -> int:
        self._validate_label("scene_id", scene_id)
        if isinstance(generation, bool) or not isinstance(generation, int) or generation < 1:
            raise AssetAsyncError("scene generation must be a positive integer")
        current = self._scene_generations.get(scene_id)
        if current is None and len(self._scene_generations) >= self.limits.max_scene_generations:
            raise AssetAsyncCapacityError("scene generation registry capacity exhausted")
        if current is not None and generation < current:
            raise AssetAsyncStaleError("scene generation cannot move backwards")
        if current == generation:
            return 0
        self._scene_generations[scene_id] = generation
        stale_handles = [
            handle for handle in self._leases.values()
            if handle.scene_id == scene_id and handle.scene_generation < generation
        ]
        released = sum(1 for handle in stale_handles if self._release(handle))
        return released

    @_coordinator_locked
    def forget_scene(self, scene_id: str) -> bool:
        """Explicitly release a scene-generation slot after all leases are gone."""
        self._validate_label("scene_id", scene_id)
        if any(handle.scene_id == scene_id for handle in self._leases.values()):
            raise AssetAsyncError("cannot forget scene while asset leases remain")
        return self._scene_generations.pop(scene_id, None) is not None

    @_coordinator_locked
    def release(self, handle: AssetRequestHandle) -> bool:
        return self._release(handle)

    def _release(self, handle: AssetRequestHandle) -> bool:
        if not isinstance(handle, AssetRequestHandle):
            raise AssetAsyncError("release requires AssetRequestHandle")
        current = self._leases.get(handle.request_id)
        if current != handle:
            return False
        self._leases.pop(handle.request_id, None)
        job = self._jobs_by_key.get(handle.key)
        if job is None:
            return False
        job.leases.pop(handle.request_id, None)
        if not job.leases:
            self._retire_job(job)
        return True

    cancel = release

    def _retire_job(self, job: _AssetJob) -> None:
        if job.state is _JobState.QUEUED:
            try:
                self._queued.remove(job.job_id)
            except ValueError:
                pass
        elif job.state is _JobState.RUNNING:
            try:
                self.worker.cancel(job.token)
            except Exception:
                pass
            try:
                self._running.remove(job.job_id)
            except ValueError:
                pass
        self._reserved_encoded_bytes -= job.reserved_encoded_bytes
        self._reserved_decoded_bytes -= job.reserved_decoded_bytes
        self._jobs_by_key.pop(job.key, None)
        self._jobs_by_id.pop(job.job_id, None)

    @_coordinator_locked
    def poll(self, handle: AssetRequestHandle) -> AssetLoadOutcome:
        if not isinstance(handle, AssetRequestHandle):
            raise AssetAsyncError("poll requires AssetRequestHandle")
        current_generation = self._scene_generations.get(handle.scene_id)
        if (current_generation is not None
                and handle.scene_generation < current_generation):
            return AssetLoadOutcome(
                AssetLoadStatus.STALE, handle,
                fallback=self._fallback(handle, "scene generation is stale", "STALE"),
                error_code="STALE",
            )
        if self._leases.get(handle.request_id) != handle:
            return AssetLoadOutcome(
                AssetLoadStatus.CANCELLED, handle,
                fallback=self._fallback(handle, "asset request lease was released", "CANCELLED"),
                error_code="CANCELLED",
            )
        job = self._jobs_by_key.get(handle.key)
        if job is None:
            return AssetLoadOutcome(
                AssetLoadStatus.CANCELLED, handle,
                fallback=self._fallback(handle, "asset job is no longer retained", "CANCELLED"),
                error_code="CANCELLED",
            )
        if job.state in {_JobState.QUEUED, _JobState.RUNNING}:
            return AssetLoadOutcome(
                AssetLoadStatus.PENDING, handle,
                fallback=self._fallback(handle, "asset is pending", "PENDING"),
                error_code="PENDING",
            )
        if job.state is _JobState.READY:
            return AssetLoadOutcome(AssetLoadStatus.READY, handle,
                                    decoded_image=job.decoded_image)
        return AssetLoadOutcome(
            AssetLoadStatus.FAILED, handle,
            fallback=self._fallback(handle, job.error_message or "asset load failed",
                                    job.error_code or "ASSET_FAILED"),
            error_code=job.error_code or "ASSET_FAILED",
        )

    @staticmethod
    def _fallback(handle: AssetRequestHandle, reason: str,
                  error_code: str) -> AssetFallback:
        return AssetFallback(
            handle.key.asset_id, handle.key.version, handle.alt_text,
            reason[:256], error_code[:64],
        )

    @_coordinator_locked
    def pump(self, budget: ResourceBudget) -> AssetPumpReport:
        if not isinstance(budget, ResourceBudget):
            raise AssetAsyncError("pump requires ResourceBudget")
        remaining = budget.asset_decode_budget_kib_per_tick * 1024
        if remaining <= 0:
            return AssetPumpReport()

        started = 0
        completed = 0
        failed = 0
        while self._queued and len(self._running) < self.limits.max_inflight:
            job_id = self._queued.popleft()
            job = self._jobs_by_id.get(job_id)
            if job is None or job.state is not _JobState.QUEUED:
                continue
            try:
                job.token = self.worker.start(job.manifest, self.decoder.limits)
                job.state = _JobState.RUNNING
                self._running.append(job_id)
                started += 1
            except Exception as exc:
                self._fail_job(job, "WORKER_START_FAILED", str(exc))
                failed += 1

        steps = 0
        consumed_total = 0
        visits = len(self._running)
        while self._running and visits > 0 and steps < self.limits.max_steps_per_tick and remaining > 0:
            job_id = self._running.popleft()
            visits -= 1
            job = self._jobs_by_id.get(job_id)
            if job is None or job.state is not _JobState.RUNNING:
                continue
            step_budget = min(remaining, self.limits.max_step_bytes)
            steps += 1
            try:
                progress = self.worker.step(job.token, step_budget)
                if not isinstance(progress, AssetWorkProgress):
                    raise AssetAsyncError("worker returned invalid progress type")
                if progress.consumed_bytes > step_budget:
                    raise AssetAsyncError("worker exceeded per-step byte budget")
                remaining -= progress.consumed_bytes
                consumed_total += progress.consumed_bytes
                if progress.error_code is not None:
                    self._fail_job(job, progress.error_code, progress.error_message or progress.error_code)
                    failed += 1
                elif progress.complete:
                    try:
                        decoded = self.decoder.validate_decoded(job.manifest, progress.decoded_image)
                        actual_bytes = len(decoded.rgba8)
                        if actual_bytes > job.reserved_decoded_bytes:
                            raise AssetBudgetExceeded("decoded image exceeded reserved memory")
                        self._reserved_encoded_bytes -= job.reserved_encoded_bytes
                        job.reserved_encoded_bytes = 0
                        self._reserved_decoded_bytes -= (job.reserved_decoded_bytes - actual_bytes)
                        job.reserved_decoded_bytes = actual_bytes
                        job.decoded_image = decoded
                        job.state = _JobState.READY
                        completed += 1
                    except Exception as exc:
                        self._fail_job(job, type(exc).__name__, str(exc))
                        failed += 1
                else:
                    self._running.append(job_id)
            except Exception as exc:
                self._fail_job(job, "WORKER_STEP_FAILED", str(exc))
                failed += 1

        return AssetPumpReport(started, steps, completed, failed, consumed_total)

    def _fail_job(self, job: _AssetJob, error_code: str, message: str) -> None:
        if job.state is _JobState.RUNNING:
            try:
                self.worker.cancel(job.token)
            except Exception:
                pass
        try:
            self._running.remove(job.job_id)
        except ValueError:
            pass
        try:
            self._queued.remove(job.job_id)
        except ValueError:
            pass
        self._reserved_encoded_bytes -= job.reserved_encoded_bytes
        self._reserved_decoded_bytes -= job.reserved_decoded_bytes
        job.reserved_encoded_bytes = 0
        job.reserved_decoded_bytes = 0
        job.decoded_image = None
        job.error_code = str(error_code)[:64] or "ASSET_FAILED"
        job.error_message = str(message)[:256] or job.error_code
        job.state = _JobState.FAILED

    @_coordinator_locked
    def snapshot(self) -> dict[str, int]:
        return {
            "queued_jobs": len(self._queued),
            "inflight_jobs": len(self._running),
            "retained_jobs": len(self._jobs_by_id),
            "leases": len(self._leases),
            "reserved_encoded_bytes": self._reserved_encoded_bytes,
            "reserved_decoded_bytes": self._reserved_decoded_bytes,
            "scene_generation_slots": len(self._scene_generations),
        }


__all__ = [
    "AssetAsyncError", "AssetAsyncStaleError", "AssetAsyncCapacityError",
    "AssetLoadStatus", "AssetKey",
    "AssetRequestHandle", "AssetFallback", "AssetLoadOutcome",
    "AssetWorkProgress", "AssetAsyncLimits", "AssetPumpReport",
    "AsyncAssetWorker", "AssetAsyncCoordinator",
]
