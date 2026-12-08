from dataclasses import replace

import pytest

from test_input_adapter_contracts import bundle
from runtime.input_adapters import AdapterStatus, SyntheticInputAdapter
from runtime.input_adapter_contracts import InputRouteSemantic, InputRouterCompatibilityProjection
from runtime.input_contracts import (
    InputKind, InputPhase, OwnerIdentityStamp, OwnerRevisionStamp, RoutingOutcomeV2,
    InputRoutingDecisionV2,
)
from runtime.input_router import InputRouter
from runtime.seat_input_state import (
    SeatInputStateReceipt, StateStatus, StreamGenerationInspection,
    StreamGenerationStatus,
)


def key_projection():
    values = bundle(InputKind.KEY)
    _, _, _, shell, _, seat, _, envelope, decision, _, _, _ = values
    target = type(decision.target)("wm", "window-1", 7,
                                  __import__("runtime.spatial_contracts", fromlist=["InteractionTargetKind"]).InteractionTargetKind.WINDOW)
    decision = InputRoutingDecisionV2(
        decision.event_id, decision.event_sequence, decision.provider_id,
        decision.device_id, decision.provider_generation, decision.device_generation,
        seat, envelope.provenance, RoutingOutcomeV2.ACCEPTED, target, "focused window",
    )
    projection = InputRouterCompatibilityProjection(
        envelope, decision, InputRouteSemantic.KEYBOARD_FOCUS, shell,
        OwnerRevisionStamp("wm", 3, 8),
    )
    receipt = SeatInputStateReceipt(
        StateStatus.APPLIED, envelope.event.device, envelope.event.event_id,
        envelope.event.sequence, 12, 0, "state contribution applied", seat,
        envelope.provenance.seat_state_owner,
    )
    return projection, receipt


def configured_router(event):
    router = InputRouter("router-test")
    router.register_provider(event.provider)
    router.connect_device(event.device)
    return router


class ReceiptStore:
    owner_id = "seat-owner"
    generation = 1
    identity = OwnerIdentityStamp("seat-owner", 1, "seat-instance-test")

    def __init__(self, receipt):
        self._receipt = receipt

    def reserve_admission(self, receipt, seat, stream=None, **kwargs):
        from types import SimpleNamespace
        return SimpleNamespace(status=StateStatus.APPLIED,
                               reservation=(receipt.device, receipt.event_id, receipt.sequence))

    def release_admission(self, reservation):
        return True

    def receipt(self, device, event_id):
        if (device, event_id) == (self._receipt.device, self._receipt.event_id):
            return self._receipt
        return None

    def inspect_stream_generation(self, device, stream_id, generation):
        return StreamGenerationInspection(
            self.identity, device, stream_id, generation, generation,
            __import__("runtime.input_contracts", fromlist=["InputStreamRef"]).InputStreamRef(
                device, stream_id, generation),
            StreamGenerationStatus.CURRENT_ACTIVE, None, None, None, 12,
        )


def test_key_adapter_routes_exact_applied_projection_to_router():
    projection, state_receipt = key_projection()
    router = configured_router(projection.envelope.event)
    adapter = SyntheticInputAdapter(
        "adapter-test", 1, seat_state=ReceiptStore(state_receipt), scene=object(), router=router,
    )
    result = adapter.route(projection, state_receipt)
    assert result.status is AdapterStatus.ROUTED
    assert result.router_status.value == "accepted"
    replay = adapter.route(projection, state_receipt)
    assert replay.status is AdapterStatus.DUPLICATE
    assert "not repeated" in replay.reason
    assert router.stats().queued_deliveries == 1


def test_adapter_fails_closed_on_non_applied_or_mismatched_state_receipt():
    projection, state_receipt = key_projection()
    router = configured_router(projection.envelope.event)
    adapter = SyntheticInputAdapter(
        "adapter-test", 1, seat_state=ReceiptStore(state_receipt), scene=object(), router=router,
    )
    stale = replace(state_receipt, status=StateStatus.DUPLICATE)
    result = adapter.route(projection, stale)
    assert result.status is AdapterStatus.STALE
    assert router.stats().queued_deliveries == 0


def test_adapter_rejects_non_first_wave_modality_before_router_admission():
    projection, state_receipt = key_projection()
    # Wrong projection type is rejected before any Router admission.
    router = configured_router(projection.envelope.event)
    adapter = SyntheticInputAdapter(
        "adapter-test", 1, seat_state=ReceiptStore(state_receipt), scene=object(), router=router,
    )
    import pytest
    with pytest.raises(TypeError):
        adapter.route(object(), state_receipt)
    assert router.stats().queued_deliveries == 0


def test_cancellation_acknowledgement_waits_for_explicit_downstream_reconciliation():
    projection, state_receipt = key_projection()
    router = configured_router(projection.envelope.event)
    adapter = SyntheticInputAdapter(
        "adapter-test", 1, seat_state=ReceiptStore(state_receipt), scene=object(), router=router,
    )
    from runtime.input_contracts import InputStreamCancellationV2, InputCancellationReasonV2
    from runtime.input_contracts import InputStreamRef
    stream = InputStreamRef(projection.envelope.event.device, "cancel-me", 1)
    cancellation = InputStreamCancellationV2(
        stream, projection.envelope.seat, InputCancellationReasonV2.EXPLICIT, 8,
    )
    adapter._pending_cancellations[stream] = cancellation
    assert adapter.acknowledge_cancellation(stream, downstream_reconciled=False) is False
    assert stream in adapter._pending_cancellations


def test_wheel_adapter_uses_exact_retained_prior_pointer_receipt():
    values = bundle(InputKind.WHEEL)
    _, _, _, shell, event, seat, _, envelope, decision, _, hit, point = values
    projection = InputRouterCompatibilityProjection(
        envelope, decision, InputRouteSemantic.WHEEL_HIT, shell,
        OwnerRevisionStamp("shell", 2, 1), hit, point,
    )
    pointer_receipt = SeatInputStateReceipt(
        StateStatus.APPLIED, point.device, point.event_id,
        point.sequence, 12, 0, "prior pointer sample applied", seat,
        envelope.provenance.seat_state_owner,
    )
    router = configured_router(event)
    adapter = SyntheticInputAdapter(
        "adapter-test", 1, seat_state=ReceiptStore(pointer_receipt),
        scene=object(), router=router,
    )
    result = adapter.route(projection, pointer_receipt)
    assert result.status is AdapterStatus.ROUTED
    assert router.stats().queued_deliveries == 1


def test_pointer_begin_routes_without_capture_when_scene_marks_surface_ineligible():
    from runtime.interaction_scene import CaptureGrantReceipt, CaptureGrantStatus

    values = bundle(InputKind.POINTER)
    _, _, _, shell, event, seat, _, envelope, decision, _, hit, point = values
    projection = InputRouterCompatibilityProjection(
        envelope, decision, InputRouteSemantic.POINTER_HIT, shell,
        OwnerRevisionStamp("shell", 2, 1), hit, point,
    )
    state_receipt = SeatInputStateReceipt(
        StateStatus.APPLIED, event.device, event.event_id, event.sequence,
        12, 0, "pointer applied", seat,
        envelope.provenance.seat_state_owner,
    )

    class Scene:
        capture_grants = ()
        def prepare_pointer_capture_grant(self, *args):
            return CaptureGrantReceipt(CaptureGrantStatus.NOT_ELIGIBLE, None, 1, "capture disabled")

    router = configured_router(event)
    adapter = SyntheticInputAdapter(
        "adapter-test", 1, seat_state=ReceiptStore(state_receipt),
        scene=Scene(), router=router,
    )
    result = adapter.route(projection, state_receipt)
    assert result.status is AdapterStatus.ROUTED
    assert router.stats().queued_deliveries == 1


def test_touch_begin_routes_only_after_exact_scene_binding_commit():
    from runtime.interaction_scene import (
        InteractionContactBinding, TouchBindingCandidate, TouchBindingReceipt,
        TouchBindingStatus,
    )

    values = bundle(InputKind.TOUCH)
    _, _, _, shell, event, seat, _, envelope, decision, target, hit, point = values
    projection = InputRouterCompatibilityProjection(
        envelope, decision, InputRouteSemantic.TOUCH_HIT, shell,
        OwnerRevisionStamp("shell", 2, 1), hit, point,
    )
    state_receipt = SeatInputStateReceipt(
        StateStatus.APPLIED, event.device, event.event_id, event.sequence,
        12, 0, "touch applied", seat,
        envelope.provenance.seat_state_owner,
    )
    binding = InteractionContactBinding(
        event.stream, seat, target, 2, 1, event.mapping,
        shell.focus_scope.scope_id, shell.focus_scope.scope_generation,
        hit.scene, event.sequence,
    )
    candidate = TouchBindingCandidate(
        "scene", 2, hit.scene.revision, envelope, state_receipt, hit, binding,
    )

    class Scene:
        touch_bindings = ()
        def prepare_touch_binding(self, *args):
            return candidate
        def commit_touch_binding(self, *args):
            return TouchBindingReceipt(TouchBindingStatus.BOUND, binding, 1, "committed")

    router = configured_router(event)
    adapter = SyntheticInputAdapter(
        "adapter-test", 1, seat_state=ReceiptStore(state_receipt),
        scene=Scene(), router=router,
    )
    result = adapter.route(projection, state_receipt)
    assert result.status is AdapterStatus.ROUTED
    assert router.stats().queued_deliveries == 1


def test_streamed_event_reserves_cancellation_capacity_before_router_admission():
    from runtime.input_contracts import (
        InputCancellationReasonV2, InputStreamCancellationV2, InputStreamRef,
    )

    values = bundle(InputKind.TOUCH)
    _, _, _, shell, event, seat, _, envelope, decision, _, hit, point = values
    projection = InputRouterCompatibilityProjection(
        envelope, decision, InputRouteSemantic.TOUCH_HIT, shell,
        OwnerRevisionStamp("shell", 2, 1), hit, point,
    )
    state_receipt = SeatInputStateReceipt(
        StateStatus.APPLIED, event.device, event.event_id, event.sequence,
        12, 0, "pointer applied", seat,
        envelope.provenance.seat_state_owner,
    )
    router = configured_router(event)
    adapter = SyntheticInputAdapter(
        "adapter-test", 1, seat_state=ReceiptStore(state_receipt),
        scene=object(), router=router, pending_cancellation_limit=1,
    )
    reserved_stream = InputStreamRef(event.device, "reserved-cancel-slot", 1)
    adapter._pending_cancellations[reserved_stream] = InputStreamCancellationV2(
        reserved_stream, seat, InputCancellationReasonV2.EXPLICIT, event.sequence,
    )
    result = adapter.route(projection, state_receipt)
    assert result.status is AdapterStatus.BACKPRESSURE
    assert router.stats().queued_deliveries == 0
    assert router.stats().live_streams == 0


def test_adapter_rejects_receipt_from_equal_owner_generation_but_foreign_instance():
    from runtime.input_contracts import OwnerIdentityStamp
    projection, state_receipt = key_projection()
    foreign = replace(
        state_receipt,
        state_owner=OwnerIdentityStamp("seat-owner", 1, "another-owner-instance"),
    )
    router = configured_router(projection.envelope.event)
    adapter = SyntheticInputAdapter(
        "adapter-test", 1, seat_state=ReceiptStore(state_receipt), scene=object(), router=router,
    )
    result = adapter.route(projection, foreign)
    assert result.status is AdapterStatus.STALE
    assert router.stats().queued_deliveries == 0


@pytest.mark.parametrize(
    "terminal_event_id,terminal_sequence",
    [("different-event", 7), ("event-7", 6)],
)
def test_adapter_rejects_terminal_receipt_when_owner_retirement_identity_differs(
    terminal_event_id, terminal_sequence,
):
    values = bundle(InputKind.TOUCH)
    _, _, _, shell, event, seat, _, envelope, decision, _, hit, point = values
    envelope = replace(envelope, event=replace(event, phase=InputPhase.END))
    projection = InputRouterCompatibilityProjection(
        envelope, decision, InputRouteSemantic.TOUCH_HIT, shell,
        OwnerRevisionStamp("shell", 2, 1), hit, point,
    )
    state_receipt = SeatInputStateReceipt(
        StateStatus.APPLIED, event.device, event.event_id, event.sequence,
        12, 0, "touch terminal applied", seat,
        envelope.provenance.seat_state_owner,
    )

    class TerminalStore(ReceiptStore):
        def inspect_stream_generation(self, device, stream_id, generation):
            return StreamGenerationInspection(
                self.identity, device, stream_id, generation, generation, None,
                StreamGenerationStatus.CURRENT_ENDED,
                terminal_event_id, terminal_sequence, InputPhase.END, 12,
            )

    router = configured_router(event)
    adapter = SyntheticInputAdapter(
        "adapter-terminal-mismatch", 1,
        seat_state=TerminalStore(state_receipt), scene=object(), router=router,
    )
    result = adapter.route(projection, state_receipt)
    assert result.status is AdapterStatus.STALE
    assert router.stats().queued_deliveries == 0
