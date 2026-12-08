"""Focused acceptance tests for the F-04 head-of-line fence coordinator."""
from dataclasses import replace

import pytest

from runtime.input_contracts import ReceiptStatus
from runtime.input_fence_coordinator import (
    FenceCoordinatorStage,
    FenceCoordinatorStatus,
    InputFenceReconciliationCoordinator,
)
from runtime.input_router import RouterError
from runtime.seat_input_state import FenceReason, StateStatus
from runtime.interaction_scene import SceneStatus

from test_input_pipeline_integration import pointer_begin_pipeline


def _pipeline():
    return pointer_begin_pipeline()


def _emit_disconnect_fence():
    (adapter, router, scene, projection, receipt, state, provider, device,
     seat, shell, mapping, scene_snapshot, coordinator) = _pipeline()
    assert adapter.route(projection, receipt).status.value == "routed"
    assert state.disconnect_device(device, FenceReason.DEVICE_DISCONNECTED).status is StateStatus.APPLIED
    (fence,) = state.read_fences(limit=1)
    return router, scene, state, fence, provider, device, seat


def test_coordinator_processes_one_exact_head_in_required_order():
    router, scene, state, fence, *_ = _emit_disconnect_fence()
    coordinator = InputFenceReconciliationCoordinator(state, scene, router)

    result = coordinator.process_next()

    assert result.status is FenceCoordinatorStatus.APPLIED
    assert result.stage is FenceCoordinatorStage.COMPLETE
    assert result.fence_generation == fence.fence_generation
    assert state.fences == ()
    assert state.acknowledged_fence_generation == fence.fence_generation
    assert router.cancellation_v2(fence.stream) is None
    assert coordinator.pending_fence is None
    assert coordinator.process_next().status is FenceCoordinatorStatus.IDLE


def test_router_inactive_or_sequence_overtaken_fence_fails_closed():
    router, scene, state, fence, *_ = _emit_disconnect_fence()
    router.disconnect_device(fence.stream.device)
    coordinator = InputFenceReconciliationCoordinator(state, scene, router)

    result = coordinator.process_next()

    assert result.status is FenceCoordinatorStatus.STALE
    assert result.stage is FenceCoordinatorStage.ROUTER_RESERVATION
    assert state.fences == (fence,)
    assert state.acknowledged_fence_generation == 0
    assert scene.revision >= 0


def test_router_fence_reservation_blocks_same_device_mutations_until_upstream_ack():
    router, scene, state, fence, *_ = _emit_disconnect_fence()
    token_result = router.reserve_fence_reconciliation(fence.cancellation)
    assert token_result.status is ReceiptStatus.ACCEPTED
    token = token_result.reservation
    assert token is not None

    with pytest.raises(RouterError):
        router.disconnect_device(fence.stream.device)
    assert router.cancel_stream_v2(fence.cancellation) is ReceiptStatus.BACKPRESSURE
    assert router.cancel_stream_v2(fence.cancellation, _reservation=token) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(fence.stream) is ReceiptStatus.BACKPRESSURE
    assert router.acknowledge_cancellation_v2(fence.stream, _reservation=token) is ReceiptStatus.ACCEPTED

    assert state.acknowledge_fences(fence.fence_generation).status is StateStatus.APPLIED
    assert router.release_fence_reconciliation(token) is True
    assert router.disconnect_device(fence.stream.device) is None


def test_coordinator_retains_exact_head_and_router_reservation_across_backpressure(monkeypatch):
    router, scene, state, fence, *_ = _emit_disconnect_fence()
    coordinator = InputFenceReconciliationCoordinator(state, scene, router)
    original_submit = router.cancel_stream_v2
    calls = {"count": 0}

    def blocked_once(cancellation, _reservation=None):
        if cancellation == fence.cancellation and calls["count"] == 0:
            calls["count"] += 1
            return ReceiptStatus.BACKPRESSURE
        return original_submit(cancellation, _reservation=_reservation)

    monkeypatch.setattr(router, "cancel_stream_v2", blocked_once)
    first = coordinator.process_next()
    assert first.status is FenceCoordinatorStatus.BACKPRESSURE
    assert first.stage is FenceCoordinatorStage.ROUTER_SUBMISSION
    assert coordinator.pending_fence == fence
    assert state.fences == (fence,)
    assert state.acknowledged_fence_generation == 0
    with pytest.raises(RouterError):
        router.disconnect_device(fence.stream.device)

    monkeypatch.setattr(router, "cancel_stream_v2", original_submit)
    second = coordinator.process_next()
    assert second.status is FenceCoordinatorStatus.APPLIED
    assert second.fence_generation == fence.fence_generation
    assert coordinator.pending_fence is None
    assert state.fences == ()


def test_scene_duplicate_is_accepted_and_router_ack_backpressure_retries(monkeypatch):
    router, scene, state, fence, *_ = _emit_disconnect_fence()
    assert scene.apply_upstream_state_fence(fence).status is SceneStatus.APPLIED
    coordinator = InputFenceReconciliationCoordinator(state, scene, router)
    original_ack = router.acknowledge_cancellation_v2
    calls = {"count": 0}

    def blocked_once(stream, _reservation=None):
        if stream == fence.stream and calls["count"] == 0:
            calls["count"] += 1
            return ReceiptStatus.BACKPRESSURE
        return original_ack(stream, _reservation=_reservation)

    monkeypatch.setattr(router, "acknowledge_cancellation_v2", blocked_once)
    first = coordinator.process_next()
    assert first.status is FenceCoordinatorStatus.BACKPRESSURE
    assert first.stage is FenceCoordinatorStage.ROUTER_ACKNOWLEDGEMENT
    assert coordinator.pending_fence == fence
    assert state.fences == (fence,)
    assert router.cancellation_v2(fence.stream) == fence.cancellation

    monkeypatch.setattr(router, "acknowledge_cancellation_v2", original_ack)
    second = coordinator.process_next()
    assert second.status is FenceCoordinatorStatus.APPLIED
    assert state.fences == ()
    assert coordinator.pending_fence is None



def test_upstream_ack_backpressure_retains_router_reservation_until_retry(monkeypatch):
    router, scene, state, fence, *_ = _emit_disconnect_fence()
    coordinator = InputFenceReconciliationCoordinator(state, scene, router)
    original_ack = state.acknowledge_fences
    calls = {"count": 0}

    def blocked_once(generation):
        if generation == fence.fence_generation and calls["count"] == 0:
            calls["count"] += 1
            from runtime.seat_input_state import FenceAckReceipt
            return FenceAckReceipt(
                state.owner_id, state.generation, StateStatus.BACKPRESSURE,
                state.revision, state.fence_generation, state.read_fence_generation,
                state.acknowledged_fence_generation, "injected upstream acknowledgement backpressure",
            )
        return original_ack(generation)

    monkeypatch.setattr(state, "acknowledge_fences", blocked_once)
    first = coordinator.process_next()
    assert first.status is FenceCoordinatorStatus.BACKPRESSURE
    assert first.stage is FenceCoordinatorStage.UPSTREAM_ACKNOWLEDGEMENT
    assert state.fences == (fence,)
    assert router.cancellation_v2(fence.stream) is None
    with pytest.raises(RouterError):
        router.disconnect_device(fence.stream.device)

    monkeypatch.setattr(state, "acknowledge_fences", original_ack)
    second = coordinator.process_next()
    assert second.status is FenceCoordinatorStatus.APPLIED
    assert state.fences == ()
    assert coordinator.pending_fence is None


def test_scene_exception_retains_head_and_retries_exact_fact(monkeypatch):
    router, scene, state, fence, *_ = _emit_disconnect_fence()
    coordinator = InputFenceReconciliationCoordinator(state, scene, router)
    original_apply = scene.apply_upstream_state_fence
    calls = {"count": 0}

    def fail_once(candidate):
        if candidate == fence and calls["count"] == 0:
            calls["count"] += 1
            raise RuntimeError("injected Scene failure")
        return original_apply(candidate)

    monkeypatch.setattr(scene, "apply_upstream_state_fence", fail_once)
    first = coordinator.process_next()
    assert first.status is FenceCoordinatorStatus.ERROR
    assert first.stage is FenceCoordinatorStage.SCENE_RECONCILIATION
    assert coordinator.pending_fence == fence
    with pytest.raises(RouterError):
        router.disconnect_device(fence.stream.device)

    monkeypatch.setattr(scene, "apply_upstream_state_fence", original_apply)
    second = coordinator.process_next()
    assert second.status is FenceCoordinatorStatus.APPLIED
    assert state.fences == ()



def test_router_sequence_overtake_returns_stale_without_scene_or_upstream_mutation():
    from dataclasses import replace
    from test_input_router import make_event
    from runtime.input_contracts import InputKind, InputPhase, MonotonicStamp, PointerPayload
    from runtime.input_router import RouteClass

    (adapter, router, scene, projection, receipt, state, provider, device,
     seat, shell, mapping, scene_snapshot, _) = _pipeline()
    assert adapter.route(projection, receipt).status.value == "routed"
    assert state.disconnect_device(device, FenceReason.DEVICE_DISCONNECTED).status is StateStatus.APPLIED
    (fence,) = state.read_fences(limit=1)

    legacy = projection.to_legacy_decision()
    for sequence in (3, 4):
        event = make_event(
            device, sequence, InputKind.POINTER, InputPhase.UPDATE,
            stream=projection.envelope.event.stream,
            mapping=projection.envelope.event.mapping,
            payload=PointerPayload("pointer-0", 20 + sequence, 20 + sequence, ("primary",)),
        )
        event = replace(
            event,
            stamp=MonotonicStamp(
                projection.envelope.event.stamp.clock_domain_id,
                projection.envelope.event.stamp.monotonic_ns + sequence,
            ),
        )
        route = replace(
            legacy, event_id=event.event_id, sequence=event.sequence,
            route_class=RouteClass.CAPTURED_POINTER,
        )
        assert router.accept(event, route) is ReceiptStatus.ACCEPTED

    coordinator = InputFenceReconciliationCoordinator(state, scene, router)
    scene_revision = scene.revision
    result = coordinator.process_next()

    assert result.status is FenceCoordinatorStatus.STALE
    assert result.stage is FenceCoordinatorStage.ROUTER_RESERVATION
    assert scene.revision == scene_revision
    assert state.fences == (fence,)
    assert state.acknowledged_fence_generation == 0



def test_concurrent_process_next_calls_are_serialized_and_do_not_double_ack():
    from concurrent.futures import ThreadPoolExecutor

    router, scene, state, fence, *_ = _emit_disconnect_fence()
    coordinator = InputFenceReconciliationCoordinator(state, scene, router)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = tuple(pool.map(lambda _: coordinator.process_next(), range(2)))

    assert sorted(result.status.value for result in results) == ["applied", "idle"]
    assert state.fences == ()
    assert state.acknowledged_fence_generation == fence.fence_generation
    assert coordinator.pending_fence is None
