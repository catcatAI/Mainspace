import pytest

from runtime.input_contracts import (
    CoordinateSpace, DeviceRef, InputEvent, InputKind, InputPhase,
    InputStreamRef, InputTrustClass, KeyPayload, MonotonicStamp,
    PointerPayload, ProviderRef, ReceiptStatus, TextCompositionPayload, TouchPayload, WheelPayload,
)
from runtime.input_router import (
    CaptureGrant, DecisionOutcome, InputRouter, InputRoutingDecision,
    InteractionTargetRef, RouteClass, RouterError,
)
from runtime.spatial_contracts import DisplayMappingRef


@pytest.fixture
def setup_router():
    provider = ProviderRef("owner", "synthetic", 1, InputTrustClass.TEST_PROVIDER)
    device = DeviceRef(provider, "kbd-pointer", 1, "seat-0")
    router = InputRouter("input-router", queue_per_target=2)
    router.register_provider(provider)
    router.connect_device(device)
    target = InteractionTargetRef("shell", "surface-1", 1)
    return router, provider, device, target


def make_event(device, seq, kind=InputKind.KEY, phase=InputPhase.BEGIN, *, stream=None, mapping=None, payload=None):
    if payload is None:
        payload = KeyPayload("KeyA", True)
    return InputEvent(device.provider, device, seq, f"e{seq}",
                      MonotonicStamp("clock-1", seq * 10), kind, phase, payload,
                      stream, mapping,
                      CoordinateSpace.DISPLAY_LOGICAL if mapping else CoordinateSpace.NONE)


def decision(event, target, route=RouteClass.KEYBOARD_FOCUS, *, outcome=DecisionOutcome.ACCEPT,
             mapping=None, revision=1, scope="shell-scope", scope_gen=1):
    return InputRoutingDecision(event.device, event.event_id, event.sequence, route,
                                outcome, target, mapping, revision if mapping else 0,
                                scope, scope_gen, revision)


def test_provider_device_generation_and_capacity_are_fenced(setup_router):
    router, provider, device, _ = setup_router
    with pytest.raises(RouterError):
        router.register_provider(provider)
    replacement = DeviceRef(provider, device.device_id, 2, device.seat_id)
    router.connect_device(replacement)
    assert router.stats().devices == 1
    with pytest.raises(RouterError):
        router.connect_device(device)


def test_event_identity_sequence_gap_and_duplicate_replay(setup_router):
    router, _, device, target = setup_router
    event = make_event(device, 2)
    assert router.accept(event, decision(event, target)) is ReceiptStatus.ACCEPTED
    assert router.accept(event, decision(event, target)) is ReceiptStatus.DUPLICATE
    conflict = InputEvent(device.provider, device, 2, "e2", MonotonicStamp("clock-1", 20),
                          InputKind.KEY, InputPhase.BEGIN, KeyPayload("KeyB", True))
    assert router.accept(conflict, decision(conflict, target)) is ReceiptStatus.REJECTED
    assert len(router.drain(target)) == 1


def test_queue_backpressure_never_silently_drops_key(setup_router):
    router, _, device, target = setup_router
    for seq in (1, 2):
        event = make_event(device, seq)
        assert router.accept(event, decision(event, target)) is ReceiptStatus.ACCEPTED
    event = make_event(device, 3)
    assert router.accept(event, decision(event, target)) is ReceiptStatus.BACKPRESSURE
    assert router.stats().queued_deliveries == 2


def test_pointer_move_coalesces_only_same_stream_mapping_and_target(setup_router):
    router, _, device, target = setup_router
    mapping = DisplayMappingRef("display", "display-0", 1)
    stream = InputStreamRef(device, "pointer-0", 1)
    begin = make_event(device, 1, InputKind.POINTER, InputPhase.BEGIN, stream=stream,
                       mapping=mapping, payload=PointerPayload("p0", 1, 1))
    assert router.accept(begin, decision(begin, target, RouteClass.POINTER_HIT, mapping=mapping)) is ReceiptStatus.ACCEPTED
    for seq, x in ((2, 2), (3, 3), (4, 4)):
        move = make_event(device, seq, InputKind.POINTER, InputPhase.UPDATE, stream=stream,
                          mapping=mapping, payload=PointerPayload("p0", x, x))
        status = router.accept(move, decision(move, target, RouteClass.POINTER_HIT, mapping=mapping))
        assert status is ReceiptStatus.ACCEPTED
    items = router.drain(target, 10)
    assert len(items) == 2
    assert items[-1].event.sequence == 4


def test_capture_is_exact_stream_and_never_routes_wheel_or_key(setup_router):
    router, _, device, target = setup_router
    mapping = DisplayMappingRef("display", "display-0", 1)
    stream = InputStreamRef(device, "pointer-0", 1)
    begin = make_event(device, 1, InputKind.POINTER, InputPhase.BEGIN, stream=stream,
                       mapping=mapping, payload=PointerPayload("p0", 1, 1))
    assert router.accept(begin, decision(begin, target, RouteClass.POINTER_HIT, mapping=mapping)) is ReceiptStatus.ACCEPTED
    grant = CaptureGrant("grant-1", stream, target, mapping, "shell-scope", 1, 2)
    assert router.grant_capture(grant)
    other = InputStreamRef(device, "pointer-1", 1)
    move = make_event(device, 2, InputKind.POINTER, InputPhase.UPDATE, stream=other,
                      mapping=mapping, payload=PointerPayload("p1", 2, 2))
    assert router.accept(move, decision(move, target, RouteClass.CAPTURED_POINTER, mapping=mapping)) is ReceiptStatus.REJECTED
    key = make_event(device, 2, InputKind.KEY, InputPhase.UPDATE)
    assert router.accept(key, decision(key, target, RouteClass.CAPTURED_POINTER)) is ReceiptStatus.REJECTED


def test_defer_does_not_consume_sequence_and_stale_clock_rejected(setup_router):
    router, _, device, target = setup_router
    event = make_event(device, 1)
    assert router.accept(event, decision(event, target, outcome=DecisionOutcome.DEFER)) is ReceiptStatus.DEFERRED
    assert router.accept(event, decision(event, target)) is ReceiptStatus.ACCEPTED
    backwards = InputEvent(device.provider, device, 2, "e2", MonotonicStamp("clock-1", 1),
                           InputKind.KEY, InputPhase.BEGIN, KeyPayload("KeyB", True))
    assert router.accept(backwards, decision(backwards, target)) is ReceiptStatus.STALE


def test_stream_end_fences_capture_and_cancellation_is_idempotent(setup_router):
    router, _, device, target = setup_router
    mapping = DisplayMappingRef("display", "display-0", 1)
    stream = InputStreamRef(device, "pointer-0", 1)
    begin = make_event(device, 1, InputKind.POINTER, InputPhase.BEGIN, stream=stream,
                       mapping=mapping, payload=PointerPayload("p0", 1, 1))
    assert router.accept(begin, decision(begin, target, RouteClass.POINTER_HIT, mapping=mapping)) is ReceiptStatus.ACCEPTED
    assert router.grant_capture(CaptureGrant("g", stream, target, mapping, "shell-scope", 1, 1))
    assert router.cancel_stream(stream, __import__('runtime.input_contracts', fromlist=['CancellationReason']).CancellationReason.EXPLICIT, 2)
    assert not router.cancel_stream(stream, __import__('runtime.input_contracts', fromlist=['CancellationReason']).CancellationReason.EXPLICIT, 3)
    assert router.stats().captures == 0


def test_route_modality_and_owner_mapping_generations_fail_closed(setup_router):
    router, _, device, target = setup_router
    event = make_event(device, 1)
    wrong = decision(event, target, RouteClass.POINTER_HIT)
    assert router.accept(event, wrong) is ReceiptStatus.REJECTED
    assert router.accept(event, decision(event, target, revision=5)) is ReceiptStatus.ACCEPTED
    stale_owner = InteractionTargetRef("shell", "surface-old", 1)
    later = make_event(device, 2)
    assert router.accept(later, decision(later, stale_owner, revision=4)) is ReceiptStatus.REJECTED


def test_mapping_generation_cannot_regress(setup_router):
    router, _, device, target = setup_router
    newer = DisplayMappingRef("display", "display-0", 3)
    first = make_event(device, 1, InputKind.POINTER, InputPhase.BEGIN,
                       stream=InputStreamRef(device, "p", 1), mapping=newer,
                       payload=PointerPayload("p0", 1, 1))
    assert router.accept(first, decision(first, target, RouteClass.POINTER_HIT, mapping=newer, revision=3)) is ReceiptStatus.ACCEPTED
    older = DisplayMappingRef("display", "display-0", 2)
    second = make_event(device, 2, InputKind.POINTER, InputPhase.UPDATE,
                        stream=InputStreamRef(device, "p", 1), mapping=older,
                        payload=PointerPayload("p0", 2, 2))
    assert router.accept(second, decision(second, target, RouteClass.POINTER_HIT, mapping=older, revision=4)) is ReceiptStatus.REJECTED


def test_stream_generation_cannot_be_reused_after_end(setup_router):
    router, _, device, target = setup_router
    mapping = DisplayMappingRef("display", "display-0", 1)
    stream = InputStreamRef(device, "pointer", 1)
    begin = make_event(device, 1, InputKind.POINTER, InputPhase.BEGIN, stream=stream,
                       mapping=mapping, payload=PointerPayload("p0", 0, 0))
    assert router.accept(begin, decision(begin, target, RouteClass.POINTER_HIT, mapping=mapping)) is ReceiptStatus.ACCEPTED
    end = make_event(device, 2, InputKind.POINTER, InputPhase.END, stream=stream,
                     mapping=mapping, payload=PointerPayload("p0", 1, 1))
    assert router.accept(end, decision(end, target, RouteClass.POINTER_HIT, mapping=mapping)) is ReceiptStatus.ACCEPTED
    again = make_event(device, 3, InputKind.POINTER, InputPhase.BEGIN, stream=stream,
                       mapping=mapping, payload=PointerPayload("p0", 0, 0))
    assert router.accept(again, decision(again, target, RouteClass.POINTER_HIT, mapping=mapping)) is ReceiptStatus.REJECTED
    assert router.receipt(device, "e2").sequence == 2


def test_mapping_and_shell_scope_invalidation_purge_before_drain(setup_router):
    router, _, device, target = setup_router
    mapping = DisplayMappingRef("display", "display-0", 1)
    stream = InputStreamRef(device, "pointer", 1)
    begin = make_event(device, 1, InputKind.POINTER, InputPhase.BEGIN, stream=stream,
                       mapping=mapping, payload=PointerPayload("p0", 0, 0))
    assert router.accept(begin, decision(begin, target, RouteClass.POINTER_HIT, mapping=mapping)) is ReceiptStatus.ACCEPTED
    assert router.grant_capture(CaptureGrant("grant", stream, target, mapping, "shell-scope", 1, 1))
    assert router.invalidate_shell_scope("shell-scope", 2,
        __import__('runtime.input_contracts', fromlist=['CancellationReason']).CancellationReason.MODAL_PREEMPTION) == 1
    assert router.stats().captures == 0
    assert router.drain(target, 10) == ()


def test_disconnect_cancels_streams_and_purges_pending_delivery(setup_router):
    router, _, device, target = setup_router
    event = make_event(device, 1)
    assert router.accept(event, decision(event, target)) is ReceiptStatus.ACCEPTED
    router.disconnect_device(device)
    assert router.stats().devices == 0
    assert router.stats().queued_deliveries == 0
    assert router.drain(target, 10) == ()


def test_fixed_cardinality_limits_return_backpressure(setup_router):
    provider = ProviderRef("owner", "p2", 1, InputTrustClass.TEST_PROVIDER)
    device = DeviceRef(provider, "d2", 1, "seat-0")
    router = InputRouter("small", provider_limit=1)
    router.register_provider(ProviderRef("owner", "p1", 1, InputTrustClass.TEST_PROVIDER))
    with pytest.raises(RouterError):
        router.register_provider(provider)


def test_mapping_invalidation_cancels_stream_and_publishes_typed_reason(setup_router):
    from runtime.input_contracts import CancellationReason
    router, _, device, target = setup_router
    mapping = DisplayMappingRef("display", "display-0", 1)
    stream = InputStreamRef(device, "pointer", 1)
    begin = make_event(device, 1, InputKind.POINTER, InputPhase.BEGIN, stream=stream,
                       mapping=mapping, payload=PointerPayload("p0", 0, 0))
    assert router.accept(begin, decision(begin, target, RouteClass.POINTER_HIT, mapping=mapping)) is ReceiptStatus.ACCEPTED
    router.invalidate_mapping(mapping, CancellationReason.MAPPING_CHANGED)
    cancellation = router.cancellation(stream)
    assert cancellation.reason is CancellationReason.MAPPING_CHANGED
    assert cancellation.ingress_sequence == 2
    late = make_event(device, 2, InputKind.POINTER, InputPhase.UPDATE, stream=stream,
                      mapping=mapping, payload=PointerPayload("p0", 1, 1))
    assert router.accept(late, decision(late, target, RouteClass.POINTER_HIT, mapping=mapping)) is ReceiptStatus.REJECTED


def test_backpressure_does_not_consume_event_sequence(setup_router):
    router, _, device, target = setup_router
    for seq in (1, 2):
        event = make_event(device, seq)
        assert router.accept(event, decision(event, target)) is ReceiptStatus.ACCEPTED
    third = make_event(device, 3)
    assert router.accept(third, decision(third, target)) is ReceiptStatus.BACKPRESSURE
    router.drain(target, 10)
    assert router.accept(third, decision(third, target)) is ReceiptStatus.ACCEPTED


def test_wheel_uses_fresh_hit_route_while_pointer_capture_exists(setup_router):
    router, _, device, target = setup_router
    mapping = DisplayMappingRef("display", "display-0", 1)
    stream = InputStreamRef(device, "pointer", 1)
    begin = make_event(device, 1, InputKind.POINTER, InputPhase.BEGIN, stream=stream,
                       mapping=mapping, payload=PointerPayload("p0", 0, 0))
    assert router.accept(begin, decision(begin, target, RouteClass.POINTER_HIT, mapping=mapping)) is ReceiptStatus.ACCEPTED
    assert router.grant_capture(CaptureGrant("grant", stream, target, mapping, "shell-scope", 1, 1))
    wheel = make_event(device, 2, InputKind.WHEEL, InputPhase.UPDATE, mapping=mapping,
                       payload=WheelPayload(0, -1))
    assert router.accept(wheel, decision(wheel, target, RouteClass.WHEEL_HIT, mapping=mapping)) is ReceiptStatus.ACCEPTED
    assert router.stats().captures == 1


def test_touch_and_ime_transitions_are_never_coalesced(setup_router):
    router, _, device, target = setup_router
    mapping = DisplayMappingRef("display", "display-0", 1)
    stream = InputStreamRef(device, "touch-contact", 1)
    begin = make_event(device, 1, InputKind.TOUCH, InputPhase.BEGIN, stream=stream,
                       mapping=mapping, payload=TouchPayload("c0", 0, 0))
    update = make_event(device, 2, InputKind.TOUCH, InputPhase.UPDATE, stream=stream,
                        mapping=mapping, payload=TouchPayload("c0", 1, 1))
    assert router.accept(begin, decision(begin, target, RouteClass.TOUCH_HIT, mapping=mapping)) is ReceiptStatus.ACCEPTED
    assert router.accept(update, decision(update, target, RouteClass.TOUCH_HIT, mapping=mapping)) is ReceiptStatus.ACCEPTED
    assert router.stats().queued_deliveries == 2

    router.drain(target, 10)
    router2, device2, target2 = router, device, target
    for seq in (3, 4):
        text_event = make_event(device2, seq, InputKind.TEXT_COMPOSITION, InputPhase.UPDATE,
                                payload=TextCompositionPayload("ime", seq, "x", 0, 1))
        assert router2.accept(text_event, decision(text_event, target2, RouteClass.TEXT_FOCUS)) is ReceiptStatus.ACCEPTED
    third = make_event(device2, 5, InputKind.TEXT_COMPOSITION, InputPhase.UPDATE,
                       payload=TextCompositionPayload("ime", 3, "x", 0, 1))
    assert router2.accept(third, decision(third, target2, RouteClass.TEXT_FOCUS)) is ReceiptStatus.BACKPRESSURE


def test_target_loss_invalidates_capture_and_pending_delivery(setup_router):
    from runtime.input_contracts import CancellationReason
    router, _, device, target = setup_router
    mapping = DisplayMappingRef("display", "display-0", 1)
    stream = InputStreamRef(device, "pointer", 1)
    begin = make_event(device, 1, InputKind.POINTER, InputPhase.BEGIN, stream=stream,
                       mapping=mapping, payload=PointerPayload("p0", 0, 0))
    assert router.accept(begin, decision(begin, target, RouteClass.POINTER_HIT, mapping=mapping)) is ReceiptStatus.ACCEPTED
    assert router.grant_capture(CaptureGrant("grant", stream, target, mapping, "shell-scope", 1, 1))
    assert router.invalidate_target(target, CancellationReason.OWNER_LOST) == 1
    assert router.stats().captures == 0
    assert router.cancellation(stream).reason is CancellationReason.OWNER_LOST


def test_receipt_view_excludes_payload_and_fingerprint(setup_router):
    router, _, device, target = setup_router
    event = make_event(device, 1)
    assert router.accept(event, decision(event, target)) is ReceiptStatus.ACCEPTED
    receipt = router.receipt(device, event.event_id)
    assert receipt.status is ReceiptStatus.ACCEPTED
    assert not hasattr(receipt, "fingerprint")
    assert not hasattr(receipt, "payload")


def test_input_router_has_no_concrete_owner_or_platform_imports():
    import ast
    from pathlib import Path
    tree = ast.parse(Path("runtime/input_router.py").read_text())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    assert imported <= {"__future__", "collections", "dataclasses", "enum", "threading",
                        "typing", "runtime.input_contracts", "runtime.spatial_contracts"}


def test_v2_cancellation_is_lossless_separate_and_removes_exact_stream_delivery(setup_router):
    from runtime.input_contracts import InputCancellationReasonV2, InputStreamCancellationV2, SeatRef

    router, _, device, target = setup_router
    mapping = DisplayMappingRef("display", "display-0", 1)
    stream = InputStreamRef(device, "touch-or-pointer", 1)
    begin = make_event(device, 1, InputKind.POINTER, InputPhase.BEGIN, stream=stream,
                       mapping=mapping, payload=PointerPayload("p0", 1, 1))
    assert router.accept(begin, decision(begin, target, RouteClass.POINTER_HIT, mapping=mapping)) is ReceiptStatus.ACCEPTED
    assert router.grant_capture(CaptureGrant("capture-v2", stream, target, mapping, "shell-scope", 1, 1))
    cancellation = InputStreamCancellationV2(
        stream, SeatRef("seat-owner", "seat-0", 7),
        InputCancellationReasonV2.UPSTREAM_STATE_LOSS, 2,
    )

    assert router.cancel_stream_v2(cancellation) is ReceiptStatus.ACCEPTED
    assert router.cancellation_v2(stream) == cancellation
    assert router.cancellation(stream) is None  # no lossy Input/1 reason projection
    assert router.stats().live_streams == 0
    assert router.stats().captures == 0
    assert router.stats().queued_deliveries == 0

    late = make_event(device, 2, InputKind.POINTER, InputPhase.UPDATE, stream=stream,
                      mapping=mapping, payload=PointerPayload("p0", 2, 2))
    assert router.accept(late, decision(late, target, RouteClass.POINTER_HIT, mapping=mapping)) is ReceiptStatus.REJECTED


def test_v2_cancellation_exact_duplicate_and_conflicting_replay(setup_router):
    from runtime.input_contracts import InputCancellationReasonV2, InputStreamCancellationV2, SeatRef

    router, _, device, _ = setup_router
    stream = InputStreamRef(device, "stream", 1)
    first = InputStreamCancellationV2(
        stream, SeatRef("seat-owner", "seat-0", 1),
        InputCancellationReasonV2.UPSTREAM_STATE_LOSS, 3,
    )
    assert router.cancel_stream_v2(first) is ReceiptStatus.ACCEPTED
    assert router.cancel_stream_v2(first) is ReceiptStatus.DUPLICATE
    altered = InputStreamCancellationV2(
        stream, first.seat, InputCancellationReasonV2.DEVICE_DISCONNECTED, 3,
    )
    assert router.cancel_stream_v2(altered) is ReceiptStatus.REJECTED
    assert router.cancellation_v2(stream) == first


def test_v2_cancellation_before_begin_fences_same_generation_but_allows_newer(setup_router):
    from runtime.input_contracts import InputCancellationReasonV2, InputStreamCancellationV2, SeatRef

    router, _, device, target = setup_router
    mapping = DisplayMappingRef("display", "display-0", 1)
    stream1 = InputStreamRef(device, "stream", 1)
    cancellation = InputStreamCancellationV2(
        stream1, SeatRef("seat-owner", "seat-0", 1),
        InputCancellationReasonV2.UPSTREAM_STATE_LOSS, 1,
    )
    assert router.cancel_stream_v2(cancellation) is ReceiptStatus.ACCEPTED

    stale_begin = make_event(device, 1, InputKind.POINTER, InputPhase.BEGIN, stream=stream1,
                             mapping=mapping, payload=PointerPayload("p0", 1, 1))
    assert router.accept(stale_begin, decision(stale_begin, target, RouteClass.POINTER_HIT, mapping=mapping)) is ReceiptStatus.REJECTED

    stream2 = InputStreamRef(device, "stream", 2)
    fresh_begin = make_event(device, 1, InputKind.POINTER, InputPhase.BEGIN, stream=stream2,
                             mapping=mapping, payload=PointerPayload("p0", 1, 1))
    assert router.accept(fresh_begin, decision(fresh_begin, target, RouteClass.POINTER_HIT, mapping=mapping)) is ReceiptStatus.ACCEPTED


def test_late_old_v2_cancellation_cannot_cancel_newer_active_stream(setup_router):
    from runtime.input_contracts import InputCancellationReasonV2, InputStreamCancellationV2, SeatRef

    router, _, device, target = setup_router
    mapping = DisplayMappingRef("display", "display-0", 1)
    newer = InputStreamRef(device, "stream", 2)
    begin = make_event(device, 1, InputKind.POINTER, InputPhase.BEGIN, stream=newer,
                       mapping=mapping, payload=PointerPayload("p0", 1, 1))
    assert router.accept(begin, decision(begin, target, RouteClass.POINTER_HIT, mapping=mapping)) is ReceiptStatus.ACCEPTED

    old = InputStreamCancellationV2(
        InputStreamRef(device, "stream", 1), SeatRef("seat-owner", "seat-0", 1),
        InputCancellationReasonV2.UPSTREAM_STATE_LOSS, 2,
    )
    assert router.cancel_stream_v2(old) is ReceiptStatus.STALE
    assert router.stats().live_streams == 1
    assert router.stats().queued_deliveries == 1


def test_future_v2_cancellation_cannot_skip_an_older_live_generation(setup_router):
    from runtime.input_contracts import InputCancellationReasonV2, InputStreamCancellationV2, SeatRef

    router, _, device, target = setup_router
    mapping = DisplayMappingRef("display", "display-0", 1)
    old = InputStreamRef(device, "stream", 1)
    begin = make_event(device, 1, InputKind.POINTER, InputPhase.BEGIN, stream=old,
                       mapping=mapping, payload=PointerPayload("p0", 1, 1))
    assert router.accept(begin, decision(begin, target, RouteClass.POINTER_HIT, mapping=mapping)) is ReceiptStatus.ACCEPTED

    future = InputStreamCancellationV2(
        InputStreamRef(device, "stream", 2), SeatRef("seat-owner", "seat-0", 1),
        InputCancellationReasonV2.UPSTREAM_STATE_LOSS, 2,
    )
    assert router.cancel_stream_v2(future) is ReceiptStatus.REJECTED
    assert router.stats().live_streams == 1
    assert router.stats().queued_deliveries == 1
    assert router.cancellation_v2(future.stream) is None


def test_v2_cancellation_removes_only_exact_stream_from_shared_target_queue(setup_router):
    from runtime.input_contracts import InputCancellationReasonV2, InputStreamCancellationV2, SeatRef

    router, _, device, target = setup_router
    mapping = DisplayMappingRef("display", "display-0", 1)
    first = InputStreamRef(device, "first", 1)
    second = InputStreamRef(device, "second", 1)
    for sequence, stream in ((1, first), (2, second)):
        event = make_event(device, sequence, InputKind.POINTER, InputPhase.BEGIN, stream=stream,
                           mapping=mapping, payload=PointerPayload("p0", sequence, sequence))
        assert router.accept(event, decision(event, target, RouteClass.POINTER_HIT, mapping=mapping)) is ReceiptStatus.ACCEPTED

    cancellation = InputStreamCancellationV2(
        first, SeatRef("seat-owner", "seat-0", 3),
        InputCancellationReasonV2.DEVICE_REPLACED, 3,
    )
    assert router.cancel_stream_v2(cancellation) is ReceiptStatus.ACCEPTED
    drained = router.drain(target, 10)
    assert tuple(intent.event.stream for intent in drained) == (second,)


def test_v2_cancellation_capacity_backpressure_is_atomic(setup_router):
    from runtime.input_contracts import InputCancellationReasonV2, InputStreamCancellationV2, SeatRef

    _, provider, device, _ = setup_router
    router = InputRouter("small-v2", stream_limit=1)
    router.register_provider(provider)
    router.connect_device(device)
    first = InputStreamCancellationV2(
        InputStreamRef(device, "first", 1), SeatRef("seat-owner", "seat-0", 1),
        InputCancellationReasonV2.UPSTREAM_STATE_LOSS, 1,
    )
    second = InputStreamCancellationV2(
        InputStreamRef(device, "second", 1), first.seat,
        InputCancellationReasonV2.UPSTREAM_STATE_LOSS, 2,
    )
    assert router.cancel_stream_v2(first) is ReceiptStatus.ACCEPTED
    before = router.stats()
    assert router.cancel_stream_v2(second) is ReceiptStatus.BACKPRESSURE
    assert router.stats() == before
    assert router.cancellation_v2(second.stream) is None


def test_v2_cancellation_is_cleared_with_exact_device_disconnect(setup_router):
    from runtime.input_contracts import InputCancellationReasonV2, InputStreamCancellationV2, SeatRef

    router, _, device, _ = setup_router
    stream = InputStreamRef(device, "stream", 1)
    cancellation = InputStreamCancellationV2(
        stream, SeatRef("seat-owner", "seat-0", 1),
        InputCancellationReasonV2.SHUTDOWN, 1,
    )
    assert router.cancel_stream_v2(cancellation) is ReceiptStatus.ACCEPTED
    router.disconnect_device(device)
    assert router.cancellation_v2(stream) is None


def test_v2_cancellation_rejects_control_fact_older_than_router_ingress_highwater(setup_router):
    from runtime.input_contracts import InputCancellationReasonV2, InputStreamCancellationV2, SeatRef

    router, _, device, target = setup_router
    mapping = DisplayMappingRef("display", "display-0", 1)
    stream = InputStreamRef(device, "stream", 1)
    begin = make_event(device, 1, InputKind.POINTER, InputPhase.BEGIN, stream=stream,
                       mapping=mapping, payload=PointerPayload("p0", 1, 1))
    assert router.accept(begin, decision(begin, target, RouteClass.POINTER_HIT, mapping=mapping)) is ReceiptStatus.ACCEPTED
    update = make_event(device, 2, InputKind.POINTER, InputPhase.UPDATE, stream=stream,
                        mapping=mapping, payload=PointerPayload("p0", 2, 2))
    assert router.accept(update, decision(update, target, RouteClass.POINTER_HIT, mapping=mapping)) is ReceiptStatus.ACCEPTED

    stale = InputStreamCancellationV2(
        stream, SeatRef("seat-owner", "seat-0", 1),
        InputCancellationReasonV2.UPSTREAM_STATE_LOSS, 1,
    )
    assert router.cancel_stream_v2(stale) is ReceiptStatus.STALE
    assert router.stats().live_streams == 1
    assert router.stats().queued_deliveries == 2
    assert router.cancellation_v2(stream) is None


def test_v2_cancellation_ack_reclaims_full_fact_but_retains_generation_digest(setup_router):
    from runtime.input_contracts import InputCancellationReasonV2, InputStreamCancellationV2, SeatRef

    _, provider, device, _ = setup_router
    router = InputRouter("small-v2-ack", stream_limit=1)
    router.register_provider(provider)
    router.connect_device(device)
    seat = SeatRef("seat-owner", "seat-0", 1)
    stream1 = InputStreamRef(device, "same-stream", 1)
    first = InputStreamCancellationV2(
        stream1, seat, InputCancellationReasonV2.UPSTREAM_STATE_LOSS, 1,
    )
    assert router.cancel_stream_v2(first) is ReceiptStatus.ACCEPTED
    assert router.cancellation_v2(stream1) == first
    assert router.acknowledge_cancellation_v2(stream1) is ReceiptStatus.ACCEPTED
    assert router.cancellation_v2(stream1) is None
    assert router.acknowledge_cancellation_v2(stream1) is ReceiptStatus.DUPLICATE
    assert router.cancel_stream_v2(first) is ReceiptStatus.DUPLICATE
    altered = InputStreamCancellationV2(
        stream1, seat, InputCancellationReasonV2.DEVICE_DISCONNECTED, 1,
    )
    assert router.cancel_stream_v2(altered) is ReceiptStatus.REJECTED

    # Reclamation frees the bounded pending-fact slot; identity high-water remains.
    stream2 = InputStreamRef(device, "same-stream", 2)
    second = InputStreamCancellationV2(
        stream2, seat, InputCancellationReasonV2.UPSTREAM_STATE_LOSS, 2,
    )
    assert router.cancel_stream_v2(second) is ReceiptStatus.ACCEPTED
    assert router.cancellation_v2(stream2) == second


def test_router_admission_reservation_blocks_legacy_admission_and_conflicting_mutations(setup_router):
    from runtime.input_router import RouterError

    router, provider, device, target = setup_router
    event = make_event(device, 1)
    route = decision(event, target)
    token = router.reserve_admission(event, route)
    assert token is not None
    assert router.accept(event, route) is ReceiptStatus.BACKPRESSURE
    changed = InputEvent(
        device.provider, device, event.sequence, event.event_id, event.stamp,
        InputKind.KEY, InputPhase.BEGIN, KeyPayload("KeyB", True),
    )
    assert router.accept_reserved(changed, route, token) is ReceiptStatus.REJECTED
    sibling = DeviceRef(provider, "sibling-device", 1, device.seat_id)
    router.connect_device(sibling)
    sibling_event = make_event(sibling, 1)
    assert router.accept(sibling_event, decision(sibling_event, target)) is ReceiptStatus.ACCEPTED
    assert len(router.drain(target)) == 1
    with pytest.raises(RouterError):
        router.disconnect_device(device)
    with pytest.raises(RouterError):
        router.connect_device(DeviceRef(provider, device.device_id, device.generation + 1, device.seat_id))
    with pytest.raises(RouterError):
        router.register_provider(ProviderRef(
            provider.owner_id, provider.provider_id, provider.generation + 1, provider.trust))
    with pytest.raises(RouterError):
        router.invalidate_target(target, __import__(
            "runtime.input_contracts", fromlist=["CancellationReason"]).CancellationReason.OWNER_LOST)
    assert router.accept_reserved(event, route, token) is ReceiptStatus.ACCEPTED
    assert router.drain(target) == ()
    assert router.release_admission(token) is True
    assert router.release_admission(token) is False
    assert len(router.drain(target)) == 1


def test_router_reservation_token_authorizes_only_its_exact_stream_compensation(setup_router):
    from runtime.input_contracts import (
        CancellationReason, InputCancellationReasonV2, InputStreamCancellationV2, SeatRef,
    )
    from runtime.input_router import CaptureGrant

    router, provider, device, target = setup_router
    mapping = DisplayMappingRef("display", "display-0", 1)
    stream = InputStreamRef(device, "reserved-pointer", 1)
    event = make_event(
        device, 1, InputKind.POINTER, InputPhase.BEGIN,
        stream=stream, mapping=mapping,
        payload=PointerPayload("pointer-0", 12, 14, ("primary",)),
    )
    route = decision(event, target, RouteClass.POINTER_HIT, mapping=mapping)
    token = router.reserve_admission(event, route)
    assert token is not None
    with pytest.raises(RouterError):
        router.invalidate_mapping(mapping, CancellationReason.MAPPING_CHANGED)
    with pytest.raises(RouterError):
        router.invalidate_target(target, CancellationReason.OWNER_LOST)
    with pytest.raises(RouterError):
        router.invalidate_shell_scope("shell-scope", 2, CancellationReason.OWNER_LOST)
    assert router.cancel_stream(stream, CancellationReason.EXPLICIT, 2) is False
    cancellation = InputStreamCancellationV2(
        stream, SeatRef("seat-owner", "seat-0", 1),
        InputCancellationReasonV2.EXPLICIT, 1,
    )
    assert router.cancel_stream_v2(cancellation) is ReceiptStatus.BACKPRESSURE
    assert router.accept_reserved(event, route, token) is ReceiptStatus.ACCEPTED
    grant = CaptureGrant("grant-1", stream, target, mapping, "shell-scope", 1, 1)
    assert router.grant_capture(grant) is False
    assert router.grant_capture(grant, _reservation=token) is True
    assert router.invalidate_capture(stream, CancellationReason.EXPLICIT) is False
    assert router.cancel_stream_v2(cancellation) is ReceiptStatus.BACKPRESSURE
    assert router.cancel_stream_v2(cancellation, _reservation=token) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(stream) is ReceiptStatus.BACKPRESSURE
    assert router.acknowledge_cancellation_v2(stream, _reservation=token) is ReceiptStatus.ACCEPTED
    assert router.release_admission(token) is True



def test_router_fence_reservation_blocks_device_lifecycle_and_binds_exact_cancellation(setup_router):
    from runtime.input_contracts import (
        CancellationReason, InputCancellationReasonV2, InputStreamCancellationV2, SeatRef,
    )

    router, provider, device, target = setup_router
    stream = InputStreamRef(device, "fence-reserved", 1)
    event = make_event(
        device, 1, InputKind.POINTER, InputPhase.BEGIN, stream=stream,
        mapping=DisplayMappingRef("display", "display-0", 1),
        payload=PointerPayload("p0", 10, 10),
    )
    assert router.accept(
        event, decision(event, target, RouteClass.POINTER_HIT, mapping=event.mapping),
    ) is ReceiptStatus.ACCEPTED
    grant = CaptureGrant(
        "fence-capture", stream, target, event.mapping, "shell-scope", 1, 1,
    )
    assert router.grant_capture(grant)
    cancellation = InputStreamCancellationV2(
        stream, SeatRef("seat-owner", "seat-0", 1),
        InputCancellationReasonV2.DEVICE_DISCONNECTED, 2,
    )
    token_result = router.reserve_fence_reconciliation(cancellation)
    assert token_result.status is ReceiptStatus.ACCEPTED
    token = token_result.reservation
    assert token is not None
    assert router.release_fence_reconciliation(token) is False
    assert router.drain(target, 10) == ()
    assert router.cancel_stream(stream, CancellationReason.EXPLICIT, 2) is False
    assert router.invalidate_capture(stream, CancellationReason.EXPLICIT) is False
    with pytest.raises(RouterError):
        router.invalidate_mapping(event.mapping, CancellationReason.MAPPING_CHANGED)
    with pytest.raises(RouterError):
        router.invalidate_target(target, CancellationReason.OWNER_LOST)
    with pytest.raises(RouterError):
        router.invalidate_shell_scope("shell-scope", 2, CancellationReason.OWNER_LOST)
    assert router.accept(make_event(device, 2), decision(make_event(device, 2), target)) is ReceiptStatus.BACKPRESSURE
    with pytest.raises(RouterError):
        router.disconnect_device(device)
    with pytest.raises(RouterError):
        router.register_provider(ProviderRef(
            provider.owner_id, provider.provider_id, provider.generation + 1,
            provider.trust,
        ))
    wrong = InputStreamCancellationV2(
        stream, cancellation.seat, InputCancellationReasonV2.OWNER_LOST, 2,
    )
    assert router.cancel_stream_v2(wrong, _reservation=token) is ReceiptStatus.BACKPRESSURE
    assert router.cancel_stream_v2(cancellation, _reservation=token) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(stream, _reservation=token) is ReceiptStatus.ACCEPTED
    assert router.release_fence_reconciliation(token) is True
    assert router.disconnect_device(device) is None



def test_router_fence_reservation_result_is_typed_and_token_is_instance_bound(setup_router):
    from runtime.input_contracts import InputCancellationReasonV2, InputStreamCancellationV2, SeatRef
    from runtime.input_router import RouterFenceReservationResult

    router, provider, device, target = setup_router
    stream = InputStreamRef(device, "instance-bound-fence", 1)
    event = make_event(
        device, 1, InputKind.POINTER, InputPhase.BEGIN, stream=stream,
        mapping=DisplayMappingRef("display", "display-0", 1),
        payload=PointerPayload("p0", 1, 1),
    )
    assert router.accept(
        event, decision(event, target, RouteClass.POINTER_HIT, mapping=event.mapping),
    ) is ReceiptStatus.ACCEPTED
    cancellation = InputStreamCancellationV2(
        stream, SeatRef("seat-owner", "seat-0", 1),
        InputCancellationReasonV2.UPSTREAM_STATE_LOSS, 2,
    )
    first = router.reserve_fence_reconciliation(cancellation)
    assert isinstance(first, RouterFenceReservationResult)
    assert first.status is ReceiptStatus.ACCEPTED
    assert first.reservation is not None
    assert router.reserve_fence_reconciliation(cancellation).status is ReceiptStatus.BACKPRESSURE

    foreign = InputRouter(router.owner_id, router.generation)
    foreign.register_provider(provider)
    foreign.connect_device(device)
    assert foreign.accept(
        event, decision(event, target, RouteClass.POINTER_HIT, mapping=event.mapping),
    ) is ReceiptStatus.ACCEPTED
    foreign_result = foreign.reserve_fence_reconciliation(cancellation)
    assert foreign_result.status is ReceiptStatus.ACCEPTED
    assert foreign_result.reservation is not None
    assert foreign_result.reservation.router_instance_id != first.reservation.router_instance_id
    assert foreign.cancel_stream_v2(
        cancellation, _reservation=first.reservation,
    ) is ReceiptStatus.BACKPRESSURE
    assert foreign.cancel_stream_v2(
        cancellation, _reservation=foreign_result.reservation,
    ) is ReceiptStatus.ACCEPTED
    assert foreign.acknowledge_cancellation_v2(
        stream, _reservation=foreign_result.reservation,
    ) is ReceiptStatus.ACCEPTED
    assert router.cancel_stream_v2(cancellation, _reservation=first.reservation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(
        stream, _reservation=first.reservation,
    ) is ReceiptStatus.ACCEPTED

    assert router.release_fence_reconciliation(first.reservation) is True
    assert foreign.release_fence_reconciliation(foreign_result.reservation) is True
    later_event = make_event(device, 2)
    assert router.accept(later_event, decision(later_event, target)) is ReceiptStatus.ACCEPTED
    assert router.reserve_fence_reconciliation(
        InputStreamCancellationV2(
            stream, cancellation.seat, cancellation.reason, 1,
        )
    ).status is ReceiptStatus.STALE
