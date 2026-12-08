"""First-wave synthetic input adapter transaction coordinator (W4.13-A3.2.4.1).

The adapter composes already-resolved immutable input/2 projections with the
bounded SeatInputStateOwner, InteractionSceneOwner and InputRouter references.
It does not discover/authenticate providers, resolve focus, hit-test on behalf
of callers, or perform platform I/O.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, replace
from enum import Enum
from threading import RLock

from runtime.input_adapter_contracts import (
    InputRouteSemantic, InputRouterCompatibilityProjection,
)
from runtime.input_contracts import (
    InputCancellationReasonV2, InputKind, InputPhase, InputStreamCancellationV2,
    ReceiptStatus, RoutingOutcomeV2,
)
from runtime.input_router import CaptureGrant, InputRouter, RouterAdmissionReservation
from runtime.interaction_scene import (
    CaptureGrantStatus, InteractionSceneOwner, PointerCaptureGrantCandidate,
    SceneStatus, TouchBindingCandidate, TouchBindingStatus,
)
from runtime.seat_input_state import (
    SeatInputStateReceipt, StateStatus, StreamGenerationStatus, SeatAdmissionReservation,
)


class AdapterStatus(str, Enum):
    ROUTED = "routed"
    DUPLICATE = "duplicate"
    NEUTRAL = "neutral"
    DEFERRED = "deferred"
    REJECTED = "rejected"
    STALE = "stale"
    BACKPRESSURE = "backpressure"
    CANCEL_PENDING = "cancel_pending"


@dataclass(frozen=True, slots=True)
class AdapterReceipt:
    status: AdapterStatus
    event_id: str
    sequence: int
    router_status: ReceiptStatus | None
    reason: str
    cancellation: InputStreamCancellationV2 | None = None


class SyntheticInputAdapter:
    """Cross-owner admission/commit seam for KEY, POINTER, WHEEL and basic TOUCH.

    The caller supplies a fully validated projection and the exact APPLIED
    SeatInputStateReceipt. This keeps decision/focus/hit-test policy outside
    the adapter while making Router admission precede every mutating scene
    commit. The caller must retry the same envelope/projection/receipt.
    """

    def __init__(
        self,
        owner_id: str,
        generation: int,
        *,
        seat_state,
        scene: InteractionSceneOwner,
        router: InputRouter,
        pending_cancellation_limit: int = 128,
    ) -> None:
        if (not isinstance(owner_id, str) or not owner_id.strip()
                or isinstance(generation, bool) or not isinstance(generation, int) or generation < 1):
            raise ValueError("adapter identity/generation is invalid")
        if (isinstance(pending_cancellation_limit, bool)
                or not isinstance(pending_cancellation_limit, int)
                or pending_cancellation_limit < 1 or pending_cancellation_limit > 256):
            raise ValueError("pending cancellation capacity is invalid")
        self.owner_id, self.generation = owner_id, generation
        self._lock = RLock()
        self.seat_state, self.scene, self.router = seat_state, scene, router
        self._pending_cancellations: dict[object, InputStreamCancellationV2] = {}
        self._pending_reservations: dict[object, tuple[SeatAdmissionReservation | None, RouterAdmissionReservation]] = {}
        self._accepted_cancellations: set[object] = set()
        self._pending_limit = pending_cancellation_limit
        self._completed: OrderedDict[tuple[object, str], tuple[object, object, AdapterReceipt]] = OrderedDict()
        self._completed_limit = 256

    @property
    def pending_cancellations(self) -> tuple[InputStreamCancellationV2, ...]:
        with self._lock:
            return tuple(self._pending_cancellations.values())

    def route(
        self,
        projection: InputRouterCompatibilityProjection,
        state_receipt: SeatInputStateReceipt,
    ) -> AdapterReceipt:
        with self._lock:
            return self._route_locked(projection, state_receipt)

    def _route_locked(
        self,
        projection: InputRouterCompatibilityProjection,
        state_receipt: SeatInputStateReceipt,
    ) -> AdapterReceipt:
        if not isinstance(projection, InputRouterCompatibilityProjection):
            raise TypeError("route requires a validated InputRouterCompatibilityProjection")
        envelope, decision = projection.envelope, projection.decision
        event = envelope.event
        event_key = (event.device, event.event_id)
        prior = self._completed.get(event_key)
        if prior is not None:
            if prior[0] == projection and prior[1] == state_receipt:
                old = prior[2]
                return replace(old, status=AdapterStatus.DUPLICATE, reason="exact adapter replay; downstream commit not repeated")
            return self._receipt(AdapterStatus.REJECTED, projection, None, "event identity replayed with changed projection or state receipt")
        if event.stream is not None and event.stream in self._pending_cancellations:
            return self._receipt(AdapterStatus.CANCEL_PENDING, projection, None, "exact stream cancellation awaits downstream reconciliation",
                                 self._pending_cancellations[event.stream])
        if not isinstance(state_receipt, SeatInputStateReceipt):
            return self._receipt(AdapterStatus.REJECTED, projection, None, "exact seat-state receipt required")
        provenance_seat = envelope.provenance.seat
        provenance_owner = envelope.provenance.seat_state_owner
        live_owner = getattr(self.seat_state, "identity", None)
        if event.kind is InputKind.WHEEL:
            # WHEEL is stateless in SeatInputStateOwner. Its evidence is the
            # exact retained APPLIED receipt for the prior pointer sample.
            point = projection.spatial_point
            expected_identity = None if point is None else (point.device, point.event_id, point.sequence)
            supplied_identity = (state_receipt.device, state_receipt.event_id, state_receipt.sequence)
        else:
            expected_identity = (event.device, event.event_id, event.sequence)
            supplied_identity = (state_receipt.device, state_receipt.event_id, state_receipt.sequence)
        retained_receipt = (
            None if expected_identity is None
            else self.seat_state.receipt(expected_identity[0], expected_identity[1])
        )
        if (state_receipt.status is not StateStatus.APPLIED
                or expected_identity is None
                or supplied_identity != expected_identity
                or state_receipt.seat != envelope.seat
                or (provenance_seat.owner_id, provenance_seat.generation) !=
                   (envelope.seat.owner_id, envelope.seat.generation)
                or provenance_owner is None
                or provenance_owner != live_owner
                or state_receipt.state_owner != live_owner
                or retained_receipt != state_receipt):
            return self._receipt(AdapterStatus.STALE, projection, None,
                                 "state receipt is not the exact retained APPLIED receipt from the provenance-bound owner")
        if event.kind not in {InputKind.KEY, InputKind.POINTER, InputKind.WHEEL, InputKind.TOUCH}:
            return self._receipt(AdapterStatus.REJECTED, projection, None, "modality is outside first-wave adapter scope")
        if projection.route not in {
            InputRouteSemantic.KEYBOARD_FOCUS, InputRouteSemantic.POINTER_HIT,
            InputRouteSemantic.CAPTURED_POINTER, InputRouteSemantic.WHEEL_HIT,
            InputRouteSemantic.TOUCH_HIT,
        }:
            return self._receipt(AdapterStatus.REJECTED, projection, None, "route semantic is outside first-wave scope")
        if event.kind is InputKind.TOUCH or (event.kind is InputKind.POINTER and event.stream is not None):
            if event.stream is None:
                return self._receipt(AdapterStatus.STALE, projection, None,
                                     "streamed modality lacks exact InputStreamRef")
            inspection = self.seat_state.inspect_stream_generation(
                event.device, event.stream.stream_id, event.stream.generation)
            if event.phase in {InputPhase.BEGIN, InputPhase.UPDATE}:
                valid_generation = (
                    inspection.status is StreamGenerationStatus.CURRENT_ACTIVE
                    and inspection.active_stream == event.stream)
            elif event.phase in {InputPhase.END, InputPhase.CANCEL}:
                valid_generation = (
                    inspection.status is StreamGenerationStatus.CURRENT_ENDED
                    and inspection.terminal_event_id == event.event_id
                    and inspection.terminal_sequence == event.sequence
                    and inspection.terminal_phase is event.phase
                )
            else:
                valid_generation = False
            if not valid_generation:
                return self._receipt(
                    AdapterStatus.STALE, projection, None,
                    "stream generation is not current for this exact applied event "
                    f"(inspection={inspection.status.value})",
                )
        if (event.stream is not None and event.stream not in self._pending_cancellations
                and len(self._pending_cancellations) >= self._pending_limit):
            return self._receipt(AdapterStatus.BACKPRESSURE, projection, None,
                                 "no reserved cancellation capacity for a streamed event")
        if decision.outcome is not RoutingOutcomeV2.ACCEPTED:
            mapped = {
                RoutingOutcomeV2.NEUTRAL: AdapterStatus.NEUTRAL,
                RoutingOutcomeV2.DEFERRED: AdapterStatus.DEFERRED,
                RoutingOutcomeV2.STALE: AdapterStatus.STALE,
                RoutingOutcomeV2.REJECTED: AdapterStatus.REJECTED,
            }[decision.outcome]
            return self._receipt(mapped, projection, None, decision.reason)

        # Acquire both owner reservations in the fixed Seat -> Router order.
        seat_result = self.seat_state.reserve_admission(
            state_receipt, envelope.seat, event.stream,
            prior_pointer_sample=event.kind is InputKind.WHEEL,
            pointer_mapping=(projection.spatial_point.mapping
                             if event.kind is InputKind.WHEEL and projection.spatial_point is not None
                             else None),
        )
        if seat_result.status is not StateStatus.APPLIED or seat_result.reservation is None:
            mapped = AdapterStatus.BACKPRESSURE if seat_result.status is StateStatus.BACKPRESSURE else AdapterStatus.STALE
            return self._receipt(mapped, projection, None, "SeatInputStateOwner admission reservation failed: " + seat_result.reason)
        seat_reservation = seat_result.reservation
        event1, decision1 = event, projection.to_legacy_decision()
        try:
            router_reservation = self.router.reserve_admission(event1, decision1)
        except Exception:
            if seat_reservation is not None:
                self.seat_state.release_admission(seat_reservation)
            raise
        if router_reservation is None:
            if seat_reservation is not None:
                self.seat_state.release_admission(seat_reservation)
            return self._receipt(AdapterStatus.BACKPRESSURE, projection, None, "InputRouter admission reservation unavailable")

        # Prepare/read the exact scene binding BEFORE Router admission. These
        # operations are non-mutating; only their exact candidates are committed
        # after Router accepts the event.
        prepared_capture = None
        expected_grant = None
        prepared_touch = None
        expected_binding = None
        if event.kind is InputKind.POINTER and event.phase is InputPhase.BEGIN and event.stream is not None:
            try:
                prepared_capture = self.scene.prepare_pointer_capture_grant(envelope, state_receipt, projection.hit_test)
            except Exception:
                self._release_reservations(seat_reservation, router_reservation)
                raise
            if isinstance(prepared_capture, PointerCaptureGrantCandidate):
                pass
            elif getattr(prepared_capture, "status", None) not in {CaptureGrantStatus.NOT_ELIGIBLE}:
                status = getattr(prepared_capture, "status", None)
                mapped = AdapterStatus.BACKPRESSURE if status is CaptureGrantStatus.BACKPRESSURE else AdapterStatus.STALE
                self._release_reservations(seat_reservation, router_reservation)
                return self._receipt(mapped, projection, None, "SceneOwner pointer capture preparation failed before Router admission")
        elif projection.route is InputRouteSemantic.CAPTURED_POINTER:
            try:
                grants = [g for g in self.scene.capture_grants if g.stream == event.stream]
            except Exception:
                self._release_reservations(seat_reservation, router_reservation)
                raise
            if len(grants) != 1:
                self._release_reservations(seat_reservation, router_reservation)
                return self._receipt(AdapterStatus.STALE, projection, None, "exact SceneOwner pointer capture missing before Router admission")
            expected_grant = grants[0]
        elif event.kind is InputKind.TOUCH and event.phase is InputPhase.BEGIN:
            try:
                prepared_touch = self.scene.prepare_touch_binding(envelope, state_receipt, projection.hit_test)
            except Exception:
                self._release_reservations(seat_reservation, router_reservation)
                raise
            if not isinstance(prepared_touch, TouchBindingCandidate):
                status = getattr(prepared_touch, "status", None)
                mapped = AdapterStatus.BACKPRESSURE if status is TouchBindingStatus.BACKPRESSURE else AdapterStatus.STALE
                self._release_reservations(seat_reservation, router_reservation)
                return self._receipt(mapped, projection, None, "SceneOwner touch preparation failed before Router admission")
        elif projection.route is InputRouteSemantic.TOUCH_HIT and event.phase in {
            InputPhase.UPDATE, InputPhase.END, InputPhase.CANCEL
        }:
            try:
                bindings = [b for b in self.scene.touch_bindings if b.stream == event.stream]
            except Exception:
                self._release_reservations(seat_reservation, router_reservation)
                raise
            if len(bindings) != 1:
                self._release_reservations(seat_reservation, router_reservation)
                return self._receipt(AdapterStatus.STALE, projection, None, "exact SceneOwner touch binding missing before Router admission")
            expected_binding = bindings[0]

        try:
            admitted = self.router.accept_reserved(event1, decision1, router_reservation)
        except Exception:
            self._release_reservations(seat_reservation, router_reservation)
            raise
        if admitted not in {ReceiptStatus.ACCEPTED, ReceiptStatus.DUPLICATE}:
            mapped = {
                ReceiptStatus.BACKPRESSURE: AdapterStatus.BACKPRESSURE,
                ReceiptStatus.DEFERRED: AdapterStatus.DEFERRED,
                ReceiptStatus.STALE: AdapterStatus.STALE,
            }.get(admitted, AdapterStatus.REJECTED)
            self._release_reservations(seat_reservation, router_reservation)
            return self._receipt(mapped, projection, admitted, "InputRouter did not admit the event")

        # All scene mutations occur strictly after Router admission.
        if isinstance(prepared_capture, PointerCaptureGrantCandidate):
            grant = prepared_capture.grant
            router_grant = CaptureGrant(
                grant.grant_id, grant.stream,
                type(decision1.target)(grant.target.owner_id, grant.target.target_id, grant.target_owner_generation),
                grant.display_mapping, grant.shell_scope_id, grant.shell_scope_generation,
                grant.target_owner_revision,
            )
            try:
                capture_granted = self.router.grant_capture(router_grant, _reservation=router_reservation)
            except Exception as exc:
                return self._cancel_after_admission(projection, admitted, "InputRouter capture grant raised: " + str(exc), seat_reservation, router_reservation)
            if not capture_granted:
                return self._cancel_after_admission(projection, admitted, "InputRouter refused capture lease", seat_reservation, router_reservation)
            try:
                committed = self.scene.commit_pointer_capture_grant(envelope, state_receipt, prepared_capture)
            except Exception as exc:
                return self._cancel_after_admission(projection, admitted, "SceneOwner capture commit raised: " + str(exc), seat_reservation, router_reservation)
            if committed.status is not CaptureGrantStatus.ISSUED:
                return self._cancel_after_admission(projection, admitted, "SceneOwner capture commit failed", seat_reservation, router_reservation)
        elif expected_grant is not None:
            try:
                committed = self.scene.commit_pointer_capture(envelope, state_receipt, expected_grant)
            except Exception as exc:
                return self._cancel_after_admission(projection, admitted, "SceneOwner pointer commit raised: " + str(exc), seat_reservation, router_reservation)
            if committed.status is not SceneStatus.APPLIED:
                return self._cancel_after_admission(projection, admitted, "SceneOwner pointer capture commit failed", seat_reservation, router_reservation)
        elif isinstance(prepared_touch, TouchBindingCandidate):
            try:
                committed = self.scene.commit_touch_binding(envelope, state_receipt, prepared_touch)
            except Exception as exc:
                return self._cancel_after_admission(projection, admitted, "SceneOwner touch commit raised: " + str(exc), seat_reservation, router_reservation)
            if committed.status is not TouchBindingStatus.BOUND:
                return self._cancel_after_admission(projection, admitted, "SceneOwner touch commit failed", seat_reservation, router_reservation)
        elif expected_binding is not None:
            try:
                committed = self.scene.commit_touch_binding_event(envelope, state_receipt, expected_binding)
            except Exception as exc:
                return self._cancel_after_admission(projection, admitted, "SceneOwner touch event commit raised: " + str(exc), seat_reservation, router_reservation)
            if committed.status is not SceneStatus.APPLIED:
                return self._cancel_after_admission(projection, admitted, "SceneOwner touch commit failed", seat_reservation, router_reservation)

        self._release_reservations(seat_reservation, router_reservation)
        result = self._receipt(
            AdapterStatus.DUPLICATE if admitted is ReceiptStatus.DUPLICATE else AdapterStatus.ROUTED,
            projection, admitted, "event admitted and downstream scene transaction completed",
        )
        self._completed[event_key] = (projection, state_receipt, result)
        self._completed.move_to_end(event_key)
        while len(self._completed) > self._completed_limit:
            self._completed.popitem(last=False)
        return result

    def _release_reservations(self, seat_reservation, router_reservation) -> None:
        if router_reservation is not None:
            self.router.release_admission(router_reservation)
        if seat_reservation is not None:
            self.seat_state.release_admission(seat_reservation)

    def retry_cancellations(self) -> tuple[AdapterReceipt, ...]:
        with self._lock:
            return self._retry_cancellations_locked()

    def _retry_cancellations_locked(self) -> tuple[AdapterReceipt, ...]:
        results = []
        for stream, cancellation in tuple(self._pending_cancellations.items()):
            pair = self._pending_reservations.get(stream)
            try:
                status = self.router.cancel_stream_v2(cancellation, _reservation=None if pair is None else pair[1])
            except Exception:
                status = ReceiptStatus.BACKPRESSURE
            if status in {ReceiptStatus.ACCEPTED, ReceiptStatus.DUPLICATE}:
                self._accepted_cancellations.add(stream)
                results.append(AdapterReceipt(AdapterStatus.CANCEL_PENDING, cancellation.stream.stream_id,
                                               cancellation.ingress_sequence, status,
                                               "exact cancellation accepted; downstream reconciliation is still required before acknowledgement",
                                               cancellation))
            else:
                results.append(AdapterReceipt(AdapterStatus.BACKPRESSURE, cancellation.stream.stream_id,
                                               cancellation.ingress_sequence, status,
                                               "exact cancellation remains pending", cancellation))
        return tuple(results)

    def acknowledge_cancellation(self, stream, *, downstream_reconciled: bool) -> bool:
        with self._lock:
            return self._acknowledge_cancellation_locked(stream, downstream_reconciled=downstream_reconciled)

    def _acknowledge_cancellation_locked(self, stream, *, downstream_reconciled: bool) -> bool:
        """Reclaim a cancellation only after the caller confirms downstream cleanup."""
        if downstream_reconciled is not True or stream not in self._pending_cancellations:
            return False
        if stream not in self._accepted_cancellations:
            pair = self._pending_reservations.get(stream)
            try:
                status = self.router.cancel_stream_v2(self._pending_cancellations[stream], _reservation=None if pair is None else pair[1])
            except Exception:
                status = ReceiptStatus.BACKPRESSURE
            if status not in {ReceiptStatus.ACCEPTED, ReceiptStatus.DUPLICATE}:
                return False
            self._accepted_cancellations.add(stream)
        pair = self._pending_reservations.get(stream)
        try:
            status = self.router.acknowledge_cancellation_v2(stream, _reservation=None if pair is None else pair[1])
        except Exception:
            status = ReceiptStatus.BACKPRESSURE
        if status not in {ReceiptStatus.ACCEPTED, ReceiptStatus.DUPLICATE}:
            return False
        self._pending_cancellations.pop(stream, None)
        pair = self._pending_reservations.pop(stream, None)
        if pair is not None:
            self._release_reservations(pair[0], pair[1])
        self._accepted_cancellations.discard(stream)
        return True

    def _cancel_after_admission(self, projection, router_status, reason: str,
                                 seat_reservation=None, router_reservation=None) -> AdapterReceipt:
        event = projection.envelope.event
        if event.stream is None:
            self._release_reservations(seat_reservation, router_reservation)
            return self._receipt(AdapterStatus.REJECTED, projection, router_status,
                                 reason + "; non-stream event cannot use stream cancellation")
        existing = self._pending_cancellations.get(event.stream)
        if existing is None and len(self._pending_cancellations) >= self._pending_limit:
            self._release_reservations(seat_reservation, router_reservation)
            return self._receipt(AdapterStatus.BACKPRESSURE, projection, router_status,
                                 reason + "; cancellation ledger full, cancellation not submitted")
        cancellation = existing or InputStreamCancellationV2(
            event.stream, projection.envelope.seat,
            InputCancellationReasonV2.EXPLICIT, event.sequence,
        )
        try:
            status = self.router.cancel_stream_v2(cancellation, _reservation=router_reservation)
        except Exception:
            status = ReceiptStatus.BACKPRESSURE
        if status in {ReceiptStatus.ACCEPTED, ReceiptStatus.DUPLICATE}:
            self._pending_cancellations[event.stream] = cancellation
            self._pending_reservations[event.stream] = (seat_reservation, router_reservation)
            self._accepted_cancellations.add(event.stream)
            return self._receipt(AdapterStatus.CANCEL_PENDING, projection, status,
                                 reason + "; Router cancellation accepted; downstream reconciliation required",
                                 cancellation)
        if event.stream not in self._pending_cancellations and len(self._pending_cancellations) >= self._pending_limit:
            return self._receipt(AdapterStatus.BACKPRESSURE, projection, status,
                                 reason + "; cancellation ledger full, fence remains unacknowledged")
        self._pending_cancellations[event.stream] = cancellation
        self._pending_reservations[event.stream] = (seat_reservation, router_reservation)
        return self._receipt(AdapterStatus.CANCEL_PENDING, projection, status,
                             reason + "; exact cancellation retained for retry", cancellation)

    @staticmethod
    def _receipt(status, projection, router_status, reason, cancellation=None):
        event = projection.envelope.event
        return AdapterReceipt(status, event.event_id, event.sequence, router_status, reason, cancellation)
