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

from runtime.input_adapter_contracts import (
    InputRouteSemantic, InputRouterCompatibilityProjection,
)
from runtime.input_contracts import (
    InputCancellationReasonV2, InputKind, InputPhase, InputStreamCancellationV2,
    ReceiptStatus, RoutingOutcomeV2,
)
from runtime.input_router import CaptureGrant, InputRouter
from runtime.interaction_scene import (
    CaptureGrantStatus, InteractionSceneOwner, PointerCaptureGrantCandidate,
    SceneStatus, TouchBindingCandidate, TouchBindingStatus,
)
from runtime.seat_input_state import SeatInputStateReceipt, StateStatus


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
        self.seat_state, self.scene, self.router = seat_state, scene, router
        self._pending_cancellations: dict[object, InputStreamCancellationV2] = {}
        self._accepted_cancellations: set[object] = set()
        self._pending_limit = pending_cancellation_limit
        self._completed: OrderedDict[tuple[object, str], tuple[object, object, AdapterReceipt]] = OrderedDict()
        self._completed_limit = 256

    @property
    def pending_cancellations(self) -> tuple[InputStreamCancellationV2, ...]:
        return tuple(self._pending_cancellations.values())

    def route(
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
                   (self.seat_state.owner_id, self.seat_state.generation)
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

        # Prepare/read the exact scene binding BEFORE Router admission. These
        # operations are non-mutating; only their exact candidates are committed
        # after Router accepts the event.
        prepared_capture = None
        expected_grant = None
        prepared_touch = None
        expected_binding = None
        if event.kind is InputKind.POINTER and event.phase is InputPhase.BEGIN and event.stream is not None:
            prepared_capture = self.scene.prepare_pointer_capture_grant(envelope, state_receipt, projection.hit_test)
            if isinstance(prepared_capture, PointerCaptureGrantCandidate):
                pass
            elif getattr(prepared_capture, "status", None) not in {CaptureGrantStatus.NOT_ELIGIBLE}:
                status = getattr(prepared_capture, "status", None)
                mapped = AdapterStatus.BACKPRESSURE if status is CaptureGrantStatus.BACKPRESSURE else AdapterStatus.STALE
                return self._receipt(mapped, projection, None, "SceneOwner pointer capture preparation failed before Router admission")
        elif projection.route is InputRouteSemantic.CAPTURED_POINTER:
            grants = [g for g in self.scene.capture_grants if g.stream == event.stream]
            if len(grants) != 1:
                return self._receipt(AdapterStatus.STALE, projection, None, "exact SceneOwner pointer capture missing before Router admission")
            expected_grant = grants[0]
        elif event.kind is InputKind.TOUCH and event.phase is InputPhase.BEGIN:
            prepared_touch = self.scene.prepare_touch_binding(envelope, state_receipt, projection.hit_test)
            if not isinstance(prepared_touch, TouchBindingCandidate):
                status = getattr(prepared_touch, "status", None)
                mapped = AdapterStatus.BACKPRESSURE if status is TouchBindingStatus.BACKPRESSURE else AdapterStatus.STALE
                return self._receipt(mapped, projection, None, "SceneOwner touch preparation failed before Router admission")
        elif projection.route is InputRouteSemantic.TOUCH_HIT and event.phase in {
            InputPhase.UPDATE, InputPhase.END, InputPhase.CANCEL
        }:
            bindings = [b for b in self.scene.touch_bindings if b.stream == event.stream]
            if len(bindings) != 1:
                return self._receipt(AdapterStatus.STALE, projection, None, "exact SceneOwner touch binding missing before Router admission")
            expected_binding = bindings[0]

        event1, decision1 = event, projection.to_legacy_decision()
        admitted = self.router.accept(event1, decision1)
        if admitted not in {ReceiptStatus.ACCEPTED, ReceiptStatus.DUPLICATE}:
            mapped = {
                ReceiptStatus.BACKPRESSURE: AdapterStatus.BACKPRESSURE,
                ReceiptStatus.DEFERRED: AdapterStatus.DEFERRED,
                ReceiptStatus.STALE: AdapterStatus.STALE,
            }.get(admitted, AdapterStatus.REJECTED)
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
            if not self.router.grant_capture(router_grant):
                return self._cancel_after_admission(projection, admitted, "InputRouter refused capture lease")
            committed = self.scene.commit_pointer_capture_grant(envelope, state_receipt, prepared_capture)
            if committed.status is not CaptureGrantStatus.ISSUED:
                return self._cancel_after_admission(projection, admitted, "SceneOwner capture commit failed")
        elif expected_grant is not None:
            committed = self.scene.commit_pointer_capture(envelope, state_receipt, expected_grant)
            if committed.status is not SceneStatus.APPLIED:
                return self._cancel_after_admission(projection, admitted, "SceneOwner pointer capture commit failed")
        elif isinstance(prepared_touch, TouchBindingCandidate):
            committed = self.scene.commit_touch_binding(envelope, state_receipt, prepared_touch)
            if committed.status is not TouchBindingStatus.BOUND:
                return self._cancel_after_admission(projection, admitted, "SceneOwner touch commit failed")
        elif expected_binding is not None:
            committed = self.scene.commit_touch_binding_event(envelope, state_receipt, expected_binding)
            if committed.status is not SceneStatus.APPLIED:
                return self._cancel_after_admission(projection, admitted, "SceneOwner touch commit failed")

        result = self._receipt(
            AdapterStatus.DUPLICATE if admitted is ReceiptStatus.DUPLICATE else AdapterStatus.ROUTED,
            projection, admitted, "event admitted and downstream scene transaction completed",
        )
        self._completed[event_key] = (projection, state_receipt, result)
        self._completed.move_to_end(event_key)
        while len(self._completed) > self._completed_limit:
            self._completed.popitem(last=False)
        return result

    def retry_cancellations(self) -> tuple[AdapterReceipt, ...]:
        results = []
        for stream, cancellation in tuple(self._pending_cancellations.items()):
            status = self.router.cancel_stream_v2(cancellation)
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
        """Reclaim a cancellation only after the caller confirms downstream cleanup."""
        if downstream_reconciled is not True or stream not in self._pending_cancellations:
            return False
        if stream not in self._accepted_cancellations:
            status = self.router.cancel_stream_v2(self._pending_cancellations[stream])
            if status not in {ReceiptStatus.ACCEPTED, ReceiptStatus.DUPLICATE}:
                return False
            self._accepted_cancellations.add(stream)
        status = self.router.acknowledge_cancellation_v2(stream)
        if status not in {ReceiptStatus.ACCEPTED, ReceiptStatus.DUPLICATE}:
            return False
        self._pending_cancellations.pop(stream, None)
        self._accepted_cancellations.discard(stream)
        return True

    def _cancel_after_admission(self, projection, router_status, reason: str) -> AdapterReceipt:
        event = projection.envelope.event
        if event.stream is None:
            return self._receipt(AdapterStatus.REJECTED, projection, router_status,
                                 reason + "; non-stream event cannot use stream cancellation")
        existing = self._pending_cancellations.get(event.stream)
        if existing is None and len(self._pending_cancellations) >= self._pending_limit:
            return self._receipt(AdapterStatus.BACKPRESSURE, projection, router_status,
                                 reason + "; cancellation ledger full, cancellation not submitted")
        cancellation = existing or InputStreamCancellationV2(
            event.stream, projection.envelope.seat,
            InputCancellationReasonV2.EXPLICIT, event.sequence,
        )
        status = self.router.cancel_stream_v2(cancellation)
        if status in {ReceiptStatus.ACCEPTED, ReceiptStatus.DUPLICATE}:
            self._pending_cancellations[event.stream] = cancellation
            self._accepted_cancellations.add(event.stream)
            return self._receipt(AdapterStatus.CANCEL_PENDING, projection, status,
                                 reason + "; Router cancellation accepted; downstream reconciliation required",
                                 cancellation)
        if event.stream not in self._pending_cancellations and len(self._pending_cancellations) >= self._pending_limit:
            return self._receipt(AdapterStatus.BACKPRESSURE, projection, status,
                                 reason + "; cancellation ledger full, fence remains unacknowledged")
        self._pending_cancellations[event.stream] = cancellation
        return self._receipt(AdapterStatus.CANCEL_PENDING, projection, status,
                             reason + "; exact cancellation retained for retry", cancellation)

    @staticmethod
    def _receipt(status, projection, router_status, reason, cancellation=None):
        event = projection.envelope.event
        return AdapterReceipt(status, event.event_id, event.sequence, router_status, reason, cancellation)
