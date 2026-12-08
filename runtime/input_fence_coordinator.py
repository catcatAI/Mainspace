"""Bounded head-of-line reconciliation for SeatInputStateOwner fences.

The coordinator is an in-process orchestration boundary only. It serializes one
exact upstream fence through Scene, Router submission/acknowledgement, and only
then Seat prefix reclamation. It never nests locks across the three owners.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from threading import RLock

from runtime.input_contracts import ReceiptStatus
from runtime.input_router import InputRouter, RouterFenceReservation
from runtime.interaction_scene import InteractionSceneOwner, SceneStatus
from runtime.seat_input_state import (
    SeatInputStateOwner,
    SeatStateFence,
    StateStatus,
)


class FenceCoordinatorStage(str, Enum):
    IDLE = "idle"
    ROUTER_RESERVATION = "router_reservation"
    SCENE_RECONCILIATION = "scene_reconciliation"
    ROUTER_SUBMISSION = "router_submission"
    ROUTER_ACKNOWLEDGEMENT = "router_acknowledgement"
    UPSTREAM_ACKNOWLEDGEMENT = "upstream_acknowledgement"
    RELEASE = "release"
    COMPLETE = "complete"


class FenceCoordinatorStatus(str, Enum):
    IDLE = "idle"
    APPLIED = "applied"
    DUPLICATE = "duplicate"
    BACKPRESSURE = "backpressure"
    STALE = "stale"
    REJECTED = "rejected"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class FenceCoordinatorResult:
    status: FenceCoordinatorStatus
    stage: FenceCoordinatorStage
    fence_generation: int | None
    reason: str

    @property
    def completed(self) -> bool:
        return self.status in {
            FenceCoordinatorStatus.APPLIED,
            FenceCoordinatorStatus.DUPLICATE,
        } and self.stage in {
            FenceCoordinatorStage.COMPLETE,
            FenceCoordinatorStage.IDLE,
        }


@dataclass(slots=True)
class _PendingHead:
    fence: SeatStateFence
    reservation: RouterFenceReservation
    scene_complete: bool = False
    router_submitted: bool = False
    router_acknowledged: bool = False
    upstream_acknowledged: bool = False


class InputFenceReconciliationCoordinator:
    """One-head-at-a-time, exact retry coordinator for upstream state fences."""

    def __init__(
        self,
        state_owner: SeatInputStateOwner,
        scene_owner: InteractionSceneOwner,
        router: InputRouter,
    ) -> None:
        if not isinstance(state_owner, SeatInputStateOwner):
            raise TypeError("state_owner must be SeatInputStateOwner")
        if not isinstance(scene_owner, InteractionSceneOwner):
            raise TypeError("scene_owner must be InteractionSceneOwner")
        if not isinstance(router, InputRouter):
            raise TypeError("router must be InputRouter")
        self.state_owner = state_owner
        self.scene_owner = scene_owner
        self.router = router
        self._lock = RLock()
        self._pending: _PendingHead | None = None

    @property
    def pending_fence(self) -> SeatStateFence | None:
        with self._lock:
            return None if self._pending is None else self._pending.fence

    def process_next(self) -> FenceCoordinatorResult:
        """Process at most the first unacknowledged fence; retry that exact head."""
        with self._lock:
            pending = self._pending
            if pending is not None and pending.upstream_acknowledged:
                try:
                    released = self.router.release_fence_reconciliation(pending.reservation)
                except Exception as exc:
                    return self._result(
                        FenceCoordinatorStatus.ERROR, FenceCoordinatorStage.RELEASE,
                        pending.fence, f"Router reservation release raised: {exc}",
                    )
                if not released:
                    return self._result(
                        FenceCoordinatorStatus.ERROR, FenceCoordinatorStage.RELEASE,
                        pending.fence, "exact Router fence reservation could not be released",
                    )
                self._pending = None
                return self._result(
                    FenceCoordinatorStatus.APPLIED, FenceCoordinatorStage.COMPLETE,
                    pending.fence, "upstream prefix acknowledged; exact Router reservation released",
                )

            try:
                head = self.state_owner.read_fences(limit=1)
            except Exception as exc:
                return self._result(
                    FenceCoordinatorStatus.ERROR, FenceCoordinatorStage.ROUTER_RESERVATION,
                    pending.fence if pending else None, f"Seat fence read raised: {exc}",
                )
            if not head:
                if pending is not None:
                    if (pending.router_acknowledged
                            and self.state_owner.acknowledged_fence_generation >= pending.fence.fence_generation):
                        pending.upstream_acknowledged = True
                        try:
                            released = self.router.release_fence_reconciliation(pending.reservation)
                        except Exception as exc:
                            return self._result(
                                FenceCoordinatorStatus.ERROR, FenceCoordinatorStage.RELEASE,
                                pending.fence, f"Router reservation release raised after observed upstream ack: {exc}",
                            )
                        if not released:
                            return self._result(
                                FenceCoordinatorStatus.ERROR, FenceCoordinatorStage.RELEASE,
                                pending.fence, "exact Router reservation could not be released after observed upstream ack",
                            )
                        self._pending = None
                        return self._result(
                            FenceCoordinatorStatus.APPLIED, FenceCoordinatorStage.COMPLETE,
                            pending.fence, "observed exact upstream acknowledgement and released Router reservation",
                        )
                    return self._result(
                        FenceCoordinatorStatus.ERROR, FenceCoordinatorStage.UPSTREAM_ACKNOWLEDGEMENT,
                        pending.fence, "pending reservation exists but upstream fence is no longer retained before downstream completion",
                    )
                return FenceCoordinatorResult(
                    FenceCoordinatorStatus.IDLE, FenceCoordinatorStage.IDLE,
                    None, "no unacknowledged SeatStateFence",
                )
            fence = head[0]
            if pending is not None and pending.fence != fence:
                return self._result(
                    FenceCoordinatorStatus.ERROR, FenceCoordinatorStage.ROUTER_RESERVATION,
                    pending.fence, "head fence changed while a prior exact transaction remains pending",
                )
            if pending is None:
                try:
                    reservation_result = self.router.reserve_fence_reconciliation(fence.cancellation)
                except Exception as exc:
                    return self._result(
                        FenceCoordinatorStatus.ERROR, FenceCoordinatorStage.ROUTER_RESERVATION,
                        fence, f"Router reservation raised: {exc}",
                    )
                if reservation_result.status is not ReceiptStatus.ACCEPTED or reservation_result.reservation is None:
                    status = {
                        ReceiptStatus.BACKPRESSURE: FenceCoordinatorStatus.BACKPRESSURE,
                        ReceiptStatus.STALE: FenceCoordinatorStatus.STALE,
                        ReceiptStatus.REJECTED: FenceCoordinatorStatus.REJECTED,
                    }.get(reservation_result.status, FenceCoordinatorStatus.ERROR)
                    return self._result(
                        status, FenceCoordinatorStage.ROUTER_RESERVATION,
                        fence, reservation_result.reason,
                    )
                pending = _PendingHead(fence, reservation_result.reservation)
                self._pending = pending

            if not pending.scene_complete:
                try:
                    scene_receipt = self.scene_owner.apply_upstream_state_fence(fence)
                except Exception as exc:
                    return self._result(
                        FenceCoordinatorStatus.ERROR, FenceCoordinatorStage.SCENE_RECONCILIATION,
                        fence, f"Scene reconciliation raised: {exc}",
                    )
                if scene_receipt.status not in {SceneStatus.APPLIED, SceneStatus.DUPLICATE}:
                    return self._scene_result(scene_receipt.status, fence, scene_receipt.reason)
                pending.scene_complete = True

            if not pending.router_submitted:
                try:
                    submitted = self.router.cancel_stream_v2(
                        fence.cancellation, _reservation=pending.reservation,
                    )
                except Exception as exc:
                    return self._result(
                        FenceCoordinatorStatus.ERROR, FenceCoordinatorStage.ROUTER_SUBMISSION,
                        fence, f"Router cancellation submission raised: {exc}",
                    )
                if submitted not in {ReceiptStatus.ACCEPTED, ReceiptStatus.DUPLICATE}:
                    return self._router_result(
                        submitted, FenceCoordinatorStage.ROUTER_SUBMISSION, fence,
                    )
                pending.router_submitted = True

            if not pending.router_acknowledged:
                try:
                    acknowledged = self.router.acknowledge_cancellation_v2(
                        fence.stream, _reservation=pending.reservation,
                    )
                except Exception as exc:
                    return self._result(
                        FenceCoordinatorStatus.ERROR, FenceCoordinatorStage.ROUTER_ACKNOWLEDGEMENT,
                        fence, f"Router cancellation acknowledgement raised: {exc}",
                    )
                if acknowledged not in {ReceiptStatus.ACCEPTED, ReceiptStatus.DUPLICATE}:
                    return self._router_result(
                        acknowledged, FenceCoordinatorStage.ROUTER_ACKNOWLEDGEMENT, fence,
                    )
                pending.router_acknowledged = True

            if not pending.upstream_acknowledged:
                try:
                    state_ack = self.state_owner.acknowledge_fences(fence.fence_generation)
                except Exception as exc:
                    return self._result(
                        FenceCoordinatorStatus.ERROR, FenceCoordinatorStage.UPSTREAM_ACKNOWLEDGEMENT,
                        fence, f"Seat prefix acknowledgement raised: {exc}",
                    )
                if state_ack.status not in {StateStatus.APPLIED, StateStatus.DUPLICATE}:
                    return self._state_result(state_ack.status, fence, state_ack.reason)
                pending.upstream_acknowledged = True

            try:
                released = self.router.release_fence_reconciliation(pending.reservation)
            except Exception as exc:
                return self._result(
                    FenceCoordinatorStatus.ERROR, FenceCoordinatorStage.RELEASE,
                    fence, f"Router reservation release raised: {exc}",
                )
            if not released:
                return self._result(
                    FenceCoordinatorStatus.ERROR, FenceCoordinatorStage.RELEASE,
                    fence, "exact Router fence reservation could not be released",
                )
            self._pending = None
            return self._result(
                FenceCoordinatorStatus.APPLIED, FenceCoordinatorStage.COMPLETE,
                fence, "Scene, Router cancellation, Router acknowledgement and Seat prefix completed in order",
            )

    @staticmethod
    def _result(status, stage, fence, reason):
        return FenceCoordinatorResult(
            status, stage, None if fence is None else fence.fence_generation, str(reason)[:512],
        )

    @classmethod
    def _router_result(cls, status, stage, fence):
        mapping = {
            ReceiptStatus.BACKPRESSURE: FenceCoordinatorStatus.BACKPRESSURE,
            ReceiptStatus.STALE: FenceCoordinatorStatus.STALE,
            ReceiptStatus.REJECTED: FenceCoordinatorStatus.REJECTED,
        }
        return cls._result(mapping.get(status, FenceCoordinatorStatus.ERROR), stage, fence,
                           f"Router returned {getattr(status, 'value', status)}")

    @classmethod
    def _scene_result(cls, status, fence, reason):
        mapping = {
            SceneStatus.BACKPRESSURE: FenceCoordinatorStatus.BACKPRESSURE,
            SceneStatus.STALE: FenceCoordinatorStatus.STALE,
            SceneStatus.REJECTED: FenceCoordinatorStatus.REJECTED,
        }
        return cls._result(mapping.get(status, FenceCoordinatorStatus.ERROR),
                           FenceCoordinatorStage.SCENE_RECONCILIATION, fence, reason)

    @classmethod
    def _state_result(cls, status, fence, reason):
        mapping = {
            StateStatus.BACKPRESSURE: FenceCoordinatorStatus.BACKPRESSURE,
            StateStatus.STALE: FenceCoordinatorStatus.STALE,
            StateStatus.REJECTED: FenceCoordinatorStatus.REJECTED,
        }
        return cls._result(mapping.get(status, FenceCoordinatorStatus.ERROR),
                           FenceCoordinatorStage.UPSTREAM_ACKNOWLEDGEMENT, fence, reason)
