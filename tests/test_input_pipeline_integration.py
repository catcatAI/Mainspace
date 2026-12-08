"""A3.3 real-owner synthetic input pipeline composition (test-only)."""
import pytest
from runtime.input_adapter_contracts import (
    InputRouteSemantic, InputRouterCompatibilityProjection, SpatialPointEvidence,
)
from runtime.input_adapters import AdapterStatus, SyntheticInputAdapter
from runtime.input_contracts import (
    BaselineValidity, CoordinateSpace, DeviceRef, InputKind, InputModality,
    InputEventEnvelopeV2, InputPhase, InputRoutingDecisionV2, InputStateResync, InputStreamRef,
    ModalityBaseline, MonotonicStamp, OwnerRevisionStamp, PointerPayload,
    ProviderRef, ResyncReason, RoutingOutcomeV2, SeatRef, InputTrustClass, TouchPayload,
)
from runtime.input_router import InputRouter
from runtime.seat_input_state import (DeviceInputProfile, FenceReason, SeatInputStateOwner, StateModality, StateStatus)
from runtime.interaction_scene import (
    InputDisposition, InteractionInputScope, InteractionSceneOwner, SceneLimits, SceneStatus, SpatialModality, SurfaceBand,
)
from runtime.spatial_contracts import HitTestOutcome

from test_interaction_scene import (
    SHELL, commit_shell, event_envelope, make_catalog, mapping_snapshot, new_shell,
    publish, scene_bundle, shell_surface_descriptor, window_record,
)


def pointer_begin_pipeline(*, max_event_receipts=None, max_stream_identities=None, catalog_transform=None, include_touch=False, scene_limits=None, state_max_fences=None):
    mapping = mapping_snapshot()
    coordinator = new_shell(mapping)
    shell, _ = commit_shell(coordinator, mapping, records=(window_record(mapping.ref),))
    catalog = make_catalog(shell, mapping)
    if catalog_transform is not None:
        catalog = catalog_transform(shell, mapping, catalog)
    scene_owner = InteractionSceneOwner(
        owner_id="integration-scene", generation=1,
        **({} if scene_limits is None else {"limits": scene_limits}),
    )
    scene = publish(scene_owner, shell, mapping, catalog)
    state_owner = SeatInputStateOwner(
        owner_id="seat-owner", generation=1,
        **({} if max_event_receipts is None else {"max_event_receipts": max_event_receipts}),
        **({} if max_stream_identities is None else {"max_stream_identities": max_stream_identities}),
        **({} if state_max_fences is None else {"max_fences": state_max_fences}),
    )
    provider = ProviderRef("provider-owner", "provider", 1, InputTrustClass.TEST_PROVIDER)
    device = DeviceRef(provider, "device-1", 1, "seat-0")
    seat = SeatRef("seat-owner", "seat-0", 1)
    assert state_owner.register_device(
        DeviceInputProfile(
            device,
            frozenset({StateModality.POINTER, StateModality.TOUCH} if include_touch else {StateModality.POINTER}),
            "pointer-0",
        ), seat,
    ).status is StateStatus.APPLIED
    baseline = InputStateResync(
        provider, device, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
        (ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),)
        + ((ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE),) if include_touch else ()),
    )
    assert state_owner.apply_resync(baseline).status is StateStatus.APPLIED
    stream = InputStreamRef(device, "integration-pointer", 1)
    envelope = event_envelope(
        provider, device, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("pointer-0", 20, 20, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    state_owner=state_owner, )
    state_receipt = state_owner.apply_event(envelope)
    assert state_receipt.status is StateStatus.APPLIED
    event = envelope.event
    hit = scene_owner.hit_test(
        scene, mapping.ref, event.payload.x, event.payload.y,
        SpatialModality.POINTER, CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert hit.outcome is HitTestOutcome.HIT
    descriptor = scene_owner.surface_descriptor(scene, hit.target)
    target_owner = OwnerRevisionStamp(
        hit.target.owner_id, descriptor.target_owner_generation,
        descriptor.target_owner_revision,
    )
    decision = InputRoutingDecisionV2(
        event.event_id, event.sequence, provider.provider_id, device.device_id,
        provider.generation, device.generation, seat, envelope.provenance,
        RoutingOutcomeV2.ACCEPTED, hit.target, "exact synthetic pointer hit",
    )
    point = SpatialPointEvidence(
        provider, device, seat.seat_id, event.event_id, event.sequence,
        event.stamp, mapping.ref, event.coordinate_space.value,
        event.payload.x, event.payload.y,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    projection = InputRouterCompatibilityProjection(
        envelope, decision, InputRouteSemantic.POINTER_HIT,
        shell, target_owner, hit, point,
    )
    router = InputRouter("integration-router")
    router.register_provider(provider)
    router.connect_device(device)
    adapter = SyntheticInputAdapter(
        "integration-adapter", 1, seat_state=state_owner,
        scene=scene_owner, router=router,
    )
    return (adapter, router, scene_owner, projection, state_receipt,
            state_owner, provider, device, seat, shell, mapping, scene, coordinator)


def test_real_seat_scene_projection_adapter_router_pointer_capture_pipeline():
    adapter, router, scene_owner, projection, state_receipt, *_ = pointer_begin_pipeline()
    result = adapter.route(projection, state_receipt)
    assert result.status is AdapterStatus.ROUTED
    assert router.stats().queued_deliveries == 1
    assert router.stats().captures == 1
    assert len(scene_owner.capture_grants) == 1
    assert scene_owner.capture_grants[0].stream == projection.envelope.event.stream
    # Same event ID with changed decision content is not an exact replay.
    from dataclasses import replace
    changed_decision = replace(projection.decision, reason="changed route reason")
    changed_projection = replace(projection, decision=changed_decision)
    changed = adapter.route(changed_projection, state_receipt)
    assert changed.status is AdapterStatus.REJECTED
    # Exact replay is resolved by the adapter ledger and cannot repeat either commit.
    replay = adapter.route(projection, state_receipt)
    assert replay.status is AdapterStatus.DUPLICATE
    assert router.stats().queued_deliveries == 1
    assert router.stats().captures == 1
    assert len(scene_owner.capture_grants) == 1


def test_real_pointer_captured_update_commits_only_after_router_admission():
    (adapter, router, scene_owner, begin_projection, begin_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, coordinator) = pointer_begin_pipeline()
    assert adapter.route(begin_projection, begin_receipt).status is AdapterStatus.ROUTED
    stream = begin_projection.envelope.event.stream
    update = event_envelope(
        provider, device, seat, 3, InputKind.POINTER, InputPhase.UPDATE,
        PointerPayload("pointer-0", 35, 45, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    state_owner=state_owner, )
    update_receipt = state_owner.apply_event(update)
    assert update_receipt.status is StateStatus.APPLIED
    hit = scene_owner.preview_pointer_capture(update, update_receipt)
    descriptor = scene_owner.surface_descriptor(scene, hit.target)
    target_owner = OwnerRevisionStamp(
        hit.target.owner_id, descriptor.target_owner_generation,
        descriptor.target_owner_revision,
    )
    decision = InputRoutingDecisionV2(
        update.event.event_id, update.event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        update.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
        "exact captured pointer target",
    )
    point = SpatialPointEvidence(
        provider, device, seat.seat_id, update.event.event_id,
        update.event.sequence, update.event.stamp, mapping.ref,
        update.event.coordinate_space.value, update.event.payload.x,
        update.event.payload.y,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    projection = InputRouterCompatibilityProjection(
        update, decision, InputRouteSemantic.CAPTURED_POINTER,
        shell, target_owner, hit, point,
    )
    result = adapter.route(projection, update_receipt)
    assert result.status is AdapterStatus.ROUTED
    assert scene_owner.capture_grants[0].last_sequence == 3
    assert router.stats().captures == 1

    end = event_envelope(
        provider, device, seat, 4, InputKind.POINTER, InputPhase.END,
        PointerPayload("pointer-0", 35, 45, ()),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    state_owner=state_owner, )
    end_receipt = state_owner.apply_event(end)
    assert end_receipt.status is StateStatus.APPLIED
    end_hit = scene_owner.preview_pointer_capture(end, end_receipt)
    end_decision = InputRoutingDecisionV2(
        end.event.event_id, end.event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        end.provenance, RoutingOutcomeV2.ACCEPTED, end_hit.target,
        "exact captured pointer end",
    )
    end_descriptor = scene_owner.surface_descriptor(scene, end_hit.target)
    end_owner = OwnerRevisionStamp(
        end_hit.target.owner_id, end_descriptor.target_owner_generation,
        end_descriptor.target_owner_revision,
    )
    end_point = SpatialPointEvidence(
        provider, device, seat.seat_id, end.event.event_id, end.event.sequence,
        end.event.stamp, mapping.ref, end.event.coordinate_space.value,
        end.event.payload.x, end.event.payload.y,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    end_projection = InputRouterCompatibilityProjection(
        end, end_decision, InputRouteSemantic.CAPTURED_POINTER,
        shell, end_owner, end_hit, end_point,
    )
    assert adapter.route(end_projection, end_receipt).status is AdapterStatus.ROUTED
    assert scene_owner.capture_grants == ()
    assert router.stats().captures == 0


def test_real_touch_begin_commits_exact_binding_after_router_acceptance():
    scene_owner, _, shell, mapping, _, _, scene = scene_bundle()
    state_owner = SeatInputStateOwner(owner_id="seat-owner", generation=1)
    provider = ProviderRef("provider-owner", "provider", 1, InputTrustClass.TEST_PROVIDER)
    device = DeviceRef(provider, "touch-device", 1, "seat-0")
    seat = SeatRef("seat-owner", "seat-0", 1)
    assert state_owner.register_device(
        DeviceInputProfile(device, frozenset({StateModality.TOUCH})), seat,
    ).status is StateStatus.APPLIED
    baseline = InputStateResync(
        provider, device, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
        (ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE),),
    )
    assert state_owner.apply_resync(baseline).status is StateStatus.APPLIED
    stream = InputStreamRef(device, "contact-1", 1)
    envelope = event_envelope(
        provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("contact-1", 20, 20),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    state_owner=state_owner, )
    state_receipt = state_owner.apply_event(envelope)
    assert state_receipt.status is StateStatus.APPLIED
    hit = scene_owner.hit_test(
        scene, mapping.ref, 20, 20, SpatialModality.TOUCH,
        CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    descriptor = scene_owner.surface_descriptor(scene, hit.target)
    target_owner = OwnerRevisionStamp(
        hit.target.owner_id, descriptor.target_owner_generation,
        descriptor.target_owner_revision,
    )
    decision = InputRoutingDecisionV2(
        envelope.event.event_id, envelope.event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        envelope.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
        "exact touch begin target",
    )
    point = SpatialPointEvidence(
        provider, device, seat.seat_id, envelope.event.event_id,
        envelope.event.sequence, envelope.event.stamp, mapping.ref,
        envelope.event.coordinate_space.value, 20, 20,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    projection = InputRouterCompatibilityProjection(
        envelope, decision, InputRouteSemantic.TOUCH_HIT,
        shell, target_owner, hit, point,
    )
    router = InputRouter("touch-integration-router")
    router.register_provider(provider)
    router.connect_device(device)
    adapter = SyntheticInputAdapter(
        "touch-integration-adapter", 1, seat_state=state_owner,
        scene=scene_owner, router=router,
    )
    result = adapter.route(projection, state_receipt)
    assert result.status is AdapterStatus.ROUTED
    assert len(scene_owner.touch_bindings) == 1
    assert scene_owner.touch_bindings[0].stream == stream
    assert router.stats().queued_deliveries == 1

    update = event_envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.UPDATE,
        TouchPayload("contact-1", 30, 35),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    state_owner=state_owner, )
    update_receipt = state_owner.apply_event(update)
    update_hit = scene_owner.preview_touch_binding(update, update_receipt)
    update_decision = InputRoutingDecisionV2(
        update.event.event_id, update.event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        update.provenance, RoutingOutcomeV2.ACCEPTED, update_hit.target,
        "exact touch update target",
    )
    update_descriptor = scene_owner.surface_descriptor(scene, update_hit.target)
    update_owner = OwnerRevisionStamp(
        update_hit.target.owner_id, update_descriptor.target_owner_generation,
        update_descriptor.target_owner_revision,
    )
    update_point = SpatialPointEvidence(
        provider, device, seat.seat_id, update.event.event_id,
        update.event.sequence, update.event.stamp, mapping.ref,
        update.event.coordinate_space.value, 30, 35,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    update_projection = InputRouterCompatibilityProjection(
        update, update_decision, InputRouteSemantic.TOUCH_HIT,
        shell, update_owner, update_hit, update_point,
    )
    assert adapter.route(update_projection, update_receipt).status is AdapterStatus.ROUTED
    assert scene_owner.touch_bindings[0].last_sequence == 3

    end = event_envelope(
        provider, device, seat, 4, InputKind.TOUCH, InputPhase.END,
        TouchPayload("contact-1", 30, 35),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    state_owner=state_owner, )
    end_receipt = state_owner.apply_event(end)
    end_hit = scene_owner.preview_touch_binding(end, end_receipt)
    end_decision = InputRoutingDecisionV2(
        end.event.event_id, end.event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        end.provenance, RoutingOutcomeV2.ACCEPTED, end_hit.target,
        "exact touch end target",
    )
    end_descriptor = scene_owner.surface_descriptor(scene, end_hit.target)
    end_owner = OwnerRevisionStamp(
        end_hit.target.owner_id, end_descriptor.target_owner_generation,
        end_descriptor.target_owner_revision,
    )
    end_point = SpatialPointEvidence(
        provider, device, seat.seat_id, end.event.event_id, end.event.sequence,
        end.event.stamp, mapping.ref, end.event.coordinate_space.value,
        30, 35, OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    end_projection = InputRouterCompatibilityProjection(
        end, end_decision, InputRouteSemantic.TOUCH_HIT,
        shell, end_owner, end_hit, end_point,
    )
    assert adapter.route(end_projection, end_receipt).status is AdapterStatus.ROUTED
    assert scene_owner.touch_bindings == ()


def test_real_keyboard_state_receipt_routes_through_projection_and_router():
    from test_input_adapters import key_projection
    from runtime.input_contracts import (
        BaselineValidity, InputModality, InputStateResync, ModalityBaseline, ResyncReason,
    )
    from runtime.seat_input_state import DeviceInputProfile, SeatInputStateOwner

    from dataclasses import replace
    projection, _ = key_projection()
    event, seat = projection.envelope.event, projection.envelope.seat
    state_owner = SeatInputStateOwner(owner_id=seat.owner_id, generation=seat.generation)
    provenance = replace(projection.envelope.provenance, seat_state_owner=state_owner.identity)
    envelope = replace(projection.envelope, provenance=provenance)
    projection = replace(projection, envelope=envelope,
                         decision=replace(projection.decision, provenance=provenance))
    assert state_owner.register_device(
        DeviceInputProfile(event.device, frozenset({StateModality.KEYBOARD})), seat,
    ).status is StateStatus.APPLIED
    baseline = InputStateResync(
        event.provider, event.device, seat, event.stamp.clock_domain_id,
        1, 6, 1, ResyncReason.PROVIDER_PAUSE,
        (ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE),),
    )
    assert state_owner.apply_resync(baseline).status is StateStatus.APPLIED
    receipt = state_owner.apply_event(projection.envelope)
    assert receipt.status is StateStatus.APPLIED
    router = InputRouter("keyboard-integration-router")
    router.register_provider(event.provider)
    router.connect_device(event.device)
    adapter = SyntheticInputAdapter(
        "keyboard-integration-adapter", 1, seat_state=state_owner,
        scene=object(), router=router,
    )
    assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
    assert router.stats().queued_deliveries == 1


def test_real_wheel_uses_prior_pointer_sample_without_advancing_seat_state():
    from dataclasses import replace
    from runtime.input_contracts import WheelPayload
    from runtime.spatial_contracts import HitTestOutcome

    (adapter, router, scene_owner, pointer_projection, pointer_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, coordinator) = pointer_begin_pipeline()
    assert adapter.route(pointer_projection, pointer_receipt).status is AdapterStatus.ROUTED
    before_revision = state_owner.revision
    pointer_carrier = event_envelope(
        provider, device, seat, 3, InputKind.POINTER, InputPhase.UPDATE,
        PointerPayload("pointer-0", 20, 20, ("primary",)),
        shell=shell, mapping=mapping, scene=scene,
        stream=pointer_projection.envelope.event.stream,
    state_owner=state_owner, )
    wheel_event = replace(
        pointer_carrier.event, kind=InputKind.WHEEL, phase=InputPhase.UPDATE,
        payload=WheelPayload(0, 1), stream=None, mapping=mapping.ref,
        coordinate_space=CoordinateSpace.DISPLAY_LOGICAL,
    )
    wheel = InputEventEnvelopeV2(wheel_event, seat, pointer_carrier.provenance)
    sample = state_owner.latest_pointer_for_wheel(
        seat, mapping.ref, wheel.event.stamp, wheel.event.event_id,
    )
    assert sample is not None
    hit = scene_owner.hit_test(
        scene, mapping.ref, sample.x, sample.y,
        SpatialModality.WHEEL, CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert hit.outcome is HitTestOutcome.HIT
    descriptor = scene_owner.surface_descriptor(scene, hit.target)
    target_owner = OwnerRevisionStamp(
        hit.target.owner_id, descriptor.target_owner_generation,
        descriptor.target_owner_revision,
    )
    decision = InputRoutingDecisionV2(
        wheel.event.event_id, wheel.event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        wheel.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
        "wheel uses exact prior pointer sample",
    )
    point = SpatialPointEvidence(
        sample.device.provider, sample.device, seat.seat_id, sample.event_id,
        sample.sequence, sample.stamp, sample.mapping, sample.coordinate_space,
        sample.x, sample.y,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    projection = InputRouterCompatibilityProjection(
        wheel, decision, InputRouteSemantic.WHEEL_HIT,
        shell, target_owner, hit, point,
    )
    result = adapter.route(projection, pointer_receipt)
    assert result.status is AdapterStatus.ROUTED
    assert state_owner.revision == before_revision
    assert router.stats().queued_deliveries == 2


def test_real_device_disconnect_delivers_exact_state_fence_before_router_ack():
    from runtime.seat_input_state import FenceReason

    (adapter, router, scene_owner, projection, receipt,
     state_owner, provider, device, seat, shell, mapping, scene, coordinator) = pointer_begin_pipeline()
    assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
    stream = projection.envelope.event.stream
    assert scene_owner.capture_grants[0].stream == stream

    disconnected = state_owner.disconnect_device(device, FenceReason.DEVICE_DISCONNECTED)
    assert disconnected.status is StateStatus.APPLIED
    fences = state_owner.read_fences()
    assert len(fences) == 1
    fence = fences[0]
    assert fence.stream == stream

    # Downstream SceneOwner is reconciled before Router's exact V2 fact is acked.
    scene_result = scene_owner.apply_upstream_state_fence(fence)
    assert scene_result.status.value == "applied"
    assert scene_owner.capture_grants == ()
    from runtime.input_contracts import ReceiptStatus
    assert router.cancel_stream_v2(fence.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(stream) is ReceiptStatus.ACCEPTED
    state_ack = state_owner.acknowledge_fences(fence.fence_generation)
    assert state_ack.status is StateStatus.APPLIED
    assert state_owner.fences == ()


def test_router_backpressure_does_not_publish_scene_capture_or_advance_scene_state():
    from dataclasses import replace
    from runtime.input_contracts import InputStreamRef
    from runtime.input_router import ReceiptStatus

    (adapter, router, scene_owner, first_projection, first_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, coordinator) = pointer_begin_pipeline()
    # Fill the exact target queue with the first accepted pointer BEGIN.
    router = InputRouter("backpressure-router", queue_per_target=1)
    router.register_provider(provider)
    router.connect_device(device)
    assert router.accept(
        first_projection.envelope.event, first_projection.to_legacy_decision(),
    ) is ReceiptStatus.ACCEPTED
    scene_revision_before = scene_owner.revision
    second_stream = InputStreamRef(device, "integration-pointer-second", 1)
    second = event_envelope(
        provider, device, seat, 3, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("pointer-0", 25, 25, ("secondary",)),
        shell=shell, mapping=mapping, scene=scene, stream=second_stream,
    state_owner=state_owner, )
    second_receipt = state_owner.apply_event(second)
    assert second_receipt.status is StateStatus.APPLIED
    hit = scene_owner.hit_test(
        scene, mapping.ref, 25, 25, SpatialModality.POINTER,
        CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    descriptor = scene_owner.surface_descriptor(scene, hit.target)
    target_owner = OwnerRevisionStamp(
        hit.target.owner_id, descriptor.target_owner_generation,
        descriptor.target_owner_revision,
    )
    decision = InputRoutingDecisionV2(
        second.event.event_id, second.event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        second.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
        "backpressure target",
    )
    point = SpatialPointEvidence(
        provider, device, seat.seat_id, second.event.event_id,
        second.event.sequence, second.event.stamp, mapping.ref,
        second.event.coordinate_space.value, 25, 25,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    second_projection = InputRouterCompatibilityProjection(
        second, decision, InputRouteSemantic.POINTER_HIT,
        shell, target_owner, hit, point,
    )
    adapter = SyntheticInputAdapter(
        "backpressure-adapter", 1, seat_state=state_owner,
        scene=scene_owner, router=router,
    )
    result = adapter.route(second_projection, second_receipt)
    assert result.status is AdapterStatus.BACKPRESSURE
    assert router.stats().queued_deliveries == 1
    assert router.stats().captures == 0
    assert scene_owner.capture_grants == ()
    assert scene_owner.revision == scene_revision_before


def test_scene_revision_race_after_prepare_cancels_exact_router_stream_without_partial_grant():
    from test_interaction_scene import commit_shell, make_catalog, window_record
    from runtime.input_contracts import ReceiptStatus

    (base_adapter, _, scene_owner, projection, state_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, coordinator) = pointer_begin_pipeline()
    # Publish a strictly newer, otherwise compatible scene during Router.accept:
    # adapter has prepared against the old revision, but commit must reject it.
    shell2, _ = commit_shell(
        coordinator, mapping, records=(window_record(mapping.ref),),
        wm_revision=2, sequence=2,
    )
    catalog2 = make_catalog(shell2, mapping)

    class RacingRouter(InputRouter):
        def accept(self, event, decision):
            publication = scene_owner.publish_scene(shell2, mapping, catalog2)
            assert publication.status.value == "applied", publication.reason
            return super().accept(event, decision)

    router = RacingRouter("scene-race-router")
    router.register_provider(provider)
    router.connect_device(device)
    adapter = SyntheticInputAdapter(
        "scene-race-adapter", 1, seat_state=state_owner,
        scene=scene_owner, router=router,
    )
    result = adapter.route(projection, state_receipt)
    assert result.status is AdapterStatus.CANCEL_PENDING
    assert result.cancellation.stream == projection.envelope.event.stream
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert scene_owner.capture_grants == ()
    assert len(adapter.pending_cancellations) == 1
    assert adapter.acknowledge_cancellation(
        projection.envelope.event.stream, downstream_reconciled=False,
    ) is False
    assert adapter.acknowledge_cancellation(
        projection.envelope.event.stream, downstream_reconciled=True,
    ) is True
    assert adapter.pending_cancellations == ()


def test_real_pointer_cancel_uses_exact_capture_binding_and_releases_both_owners():
    (adapter, router, scene_owner, begin_projection, begin_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(begin_projection, begin_receipt).status is AdapterStatus.ROUTED
    stream = begin_projection.envelope.event.stream
    cancel = event_envelope(
        provider, device, seat, 3, InputKind.POINTER, InputPhase.CANCEL,
        PointerPayload("pointer-0", 20, 20, ()),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    state_owner=state_owner, )
    cancel_receipt = state_owner.apply_event(cancel)
    assert cancel_receipt.status is StateStatus.APPLIED
    hit = scene_owner.preview_pointer_capture(cancel, cancel_receipt)
    descriptor = scene_owner.surface_descriptor(scene, hit.target)
    target_owner = OwnerRevisionStamp(
        hit.target.owner_id, descriptor.target_owner_generation,
        descriptor.target_owner_revision,
    )
    decision = InputRoutingDecisionV2(
        cancel.event.event_id, cancel.event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        cancel.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
        "exact pointer cancellation",
    )
    point = SpatialPointEvidence(
        provider, device, seat.seat_id, cancel.event.event_id,
        cancel.event.sequence, cancel.event.stamp, mapping.ref,
        cancel.event.coordinate_space.value, cancel.event.payload.x,
        cancel.event.payload.y,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    projection = InputRouterCompatibilityProjection(
        cancel, decision, InputRouteSemantic.CAPTURED_POINTER,
        shell, target_owner, hit, point,
    )
    result = adapter.route(projection, cancel_receipt)
    assert result.status is AdapterStatus.ROUTED
    assert scene_owner.capture_grants == ()
    assert router.stats().captures == 0


def test_mapping_invalidation_rejects_old_projection_before_router_admission():
    (adapter, router, scene_owner, projection, receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    invalidated = scene_owner.invalidate_mapping(mapping.ref)
    assert invalidated.status.value == "applied"
    result = adapter.route(projection, receipt)
    assert result.status is AdapterStatus.STALE
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert scene_owner.capture_grants == ()


def test_real_touch_cancel_removes_exact_contact_binding_after_router_admission():
    scene_owner, _, shell, mapping, _, _, scene = scene_bundle()
    state_owner = SeatInputStateOwner(owner_id="seat-owner", generation=1)
    provider = ProviderRef("provider-owner", "provider", 1, InputTrustClass.TEST_PROVIDER)
    device = DeviceRef(provider, "touch-cancel-device", 1, "seat-0")
    seat = SeatRef("seat-owner", "seat-0", 1)
    assert state_owner.register_device(
        DeviceInputProfile(device, frozenset({StateModality.TOUCH})), seat,
    ).status is StateStatus.APPLIED
    baseline = InputStateResync(
        provider, device, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
        (ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE),),
    )
    assert state_owner.apply_resync(baseline).status is StateStatus.APPLIED
    router = InputRouter("touch-cancel-router")
    router.register_provider(provider)
    router.connect_device(device)
    adapter = SyntheticInputAdapter(
        "touch-cancel-adapter", 1, seat_state=state_owner,
        scene=scene_owner, router=router,
    )
    stream = InputStreamRef(device, "contact-cancel", 1)

    def project(envelope, receipt, *, preview=False):
        if preview:
            hit = scene_owner.preview_touch_binding(envelope, receipt)
        else:
            hit = scene_owner.hit_test(
                scene, mapping.ref, envelope.event.payload.x,
                envelope.event.payload.y, SpatialModality.TOUCH,
                CoordinateSpace.DISPLAY_LOGICAL.value,
            )
        descriptor = scene_owner.surface_descriptor(scene, hit.target)
        target_owner = OwnerRevisionStamp(
            hit.target.owner_id, descriptor.target_owner_generation,
            descriptor.target_owner_revision,
        )
        decision = InputRoutingDecisionV2(
            envelope.event.event_id, envelope.event.sequence, provider.provider_id,
            device.device_id, provider.generation, device.generation, seat,
            envelope.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
            "exact touch cancellation lifecycle",
        )
        point = SpatialPointEvidence(
            provider, device, seat.seat_id, envelope.event.event_id,
            envelope.event.sequence, envelope.event.stamp, mapping.ref,
            envelope.event.coordinate_space.value, envelope.event.payload.x,
            envelope.event.payload.y,
            OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
        state_owner_instance_id=state_owner.identity.instance_id, )
        return InputRouterCompatibilityProjection(
            envelope, decision, InputRouteSemantic.TOUCH_HIT,
            shell, target_owner, hit, point,
        )

    begin = event_envelope(
        provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("contact-cancel", 20, 20),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    state_owner=state_owner, )
    begin_receipt = state_owner.apply_event(begin)
    assert adapter.route(project(begin, begin_receipt), begin_receipt).status is AdapterStatus.ROUTED
    assert len(scene_owner.touch_bindings) == 1

    cancel = event_envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.CANCEL,
        TouchPayload("contact-cancel", 20, 20),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    state_owner=state_owner, )
    cancel_receipt = state_owner.apply_event(cancel)
    cancel_projection = project(cancel, cancel_receipt, preview=True)
    assert adapter.route(cancel_projection, cancel_receipt).status is AdapterStatus.ROUTED
    assert scene_owner.touch_bindings == ()
    assert router.stats().live_streams == 0
    # BEGIN and CANCEL intents remain queued for ordered target delivery.
    assert router.stats().queued_deliveries == 2


def test_unknown_pointer_baseline_fails_closed_before_router_or_scene_mutation():
    from runtime.seat_input_state import DeviceInputProfile, SeatInputStateOwner

    (_, _, scene_owner, projection, _, _old_state, provider, device, seat,
     _shell, _mapping, _scene, _) = pointer_begin_pipeline()
    unknown_state = SeatInputStateOwner(owner_id=seat.owner_id, generation=seat.generation)
    assert unknown_state.register_device(
        DeviceInputProfile(device, frozenset({StateModality.POINTER}), "pointer-0"), seat,
    ).status is StateStatus.APPLIED
    receipt = unknown_state.apply_event(projection.envelope)
    assert receipt.status is StateStatus.RESYNC_REQUIRED

    router = InputRouter("unknown-baseline-router")
    router.register_provider(provider)
    router.connect_device(device)
    adapter = SyntheticInputAdapter(
        "unknown-baseline-adapter", 1, seat_state=unknown_state,
        scene=scene_owner, router=router,
    )
    before_revision = scene_owner.revision
    result = adapter.route(projection, receipt)
    assert result.status is AdapterStatus.STALE
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert scene_owner.revision == before_revision
    assert scene_owner.capture_grants == ()


def test_evicted_exact_state_receipt_fails_closed_before_router_or_scene_mutation():
    (adapter, router, scene_owner, projection, original_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline(
        max_event_receipts=1,
    )
    stream = projection.envelope.event.stream
    later = event_envelope(
        provider, device, seat, 3, InputKind.POINTER, InputPhase.UPDATE,
        PointerPayload("pointer-0", 25, 25, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    state_owner=state_owner, )
    later_receipt = state_owner.apply_event(later)
    assert later_receipt.status is StateStatus.APPLIED
    assert state_owner.receipt(device, projection.envelope.event.event_id) is None
    before_scene_revision = scene_owner.revision
    result = adapter.route(projection, original_receipt)
    assert result.status is AdapterStatus.STALE
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert scene_owner.capture_grants == ()
    assert scene_owner.revision == before_scene_revision


def test_router_cancellation_backpressure_retries_exact_fact_before_downstream_ack():
    from test_interaction_scene import commit_shell, make_catalog, window_record
    from runtime.input_contracts import ReceiptStatus

    (_, _, scene_owner, projection, state_receipt, state_owner, provider,
     device, _, _, mapping, _, coordinator) = pointer_begin_pipeline()
    shell2, _ = commit_shell(
        coordinator, mapping, records=(window_record(mapping.ref),),
        wm_revision=2, sequence=2,
    )
    catalog2 = make_catalog(shell2, mapping)

    class BackpressureOnceRouter(InputRouter):
        blocked = False
        def accept(self, event, decision):
            publication = scene_owner.publish_scene(shell2, mapping, catalog2)
            assert publication.status.value == "applied", publication.reason
            return super().accept(event, decision)
        def cancel_stream_v2(self, cancellation, **kwargs):
            if not self.blocked:
                self.blocked = True
                return ReceiptStatus.BACKPRESSURE
            return super().cancel_stream_v2(cancellation, **kwargs)

    router = BackpressureOnceRouter("cancel-retry-router")
    router.register_provider(provider)
    router.connect_device(device)
    adapter = SyntheticInputAdapter(
        "cancel-retry-adapter", 1, seat_state=state_owner,
        scene=scene_owner, router=router,
    )
    first = adapter.route(projection, state_receipt)
    assert first.status is AdapterStatus.CANCEL_PENDING
    exact_fact = first.cancellation
    assert exact_fact is not None
    assert router.stats().queued_deliveries == 1
    assert router.cancellation_v2(exact_fact.stream) is None
    assert adapter.pending_cancellations == (exact_fact,)
    assert len(state_owner._admission_reservations) == 1
    assert len(router._admission_reservations) == 1

    retried = adapter.retry_cancellations()
    assert len(retried) == 1
    assert retried[0].status is AdapterStatus.CANCEL_PENDING
    assert retried[0].router_status is ReceiptStatus.ACCEPTED
    assert retried[0].cancellation == exact_fact
    assert router.stats().queued_deliveries == 0
    assert router.stats().live_streams == 0
    assert router.cancellation_v2(exact_fact.stream) == exact_fact
    assert adapter.pending_cancellations == (exact_fact,)

    assert adapter.acknowledge_cancellation(
        exact_fact.stream, downstream_reconciled=False,
    ) is False
    assert router.cancellation_v2(exact_fact.stream) == exact_fact
    assert adapter.acknowledge_cancellation(
        exact_fact.stream, downstream_reconciled=True,
    ) is True
    assert router.cancellation_v2(exact_fact.stream) is None
    assert adapter.pending_cancellations == ()
    assert state_owner._admission_reservations == {}
    assert router._admission_reservations == {}


def test_touch_binding_scene_revision_race_cancels_router_stream_without_partial_binding():
    from test_interaction_scene import commit_shell, make_catalog, window_record

    scene_owner, coordinator, shell, mapping, _, _, scene = scene_bundle()
    state_owner = SeatInputStateOwner(owner_id="touch-race-seat", generation=1)
    provider = ProviderRef("touch-race-provider", "provider", 1, InputTrustClass.TEST_PROVIDER)
    device = DeviceRef(provider, "touch-race-device", 1, "seat-0")
    seat = SeatRef("touch-race-seat", "seat-0", 1)
    assert state_owner.register_device(
        DeviceInputProfile(device, frozenset({StateModality.TOUCH})), seat,
    ).status is StateStatus.APPLIED
    baseline = InputStateResync(
        provider, device, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
        (ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE),),
    )
    assert state_owner.apply_resync(baseline).status is StateStatus.APPLIED
    stream = InputStreamRef(device, "contact-race", 1)
    envelope = event_envelope(
        provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("contact-race", 20, 20),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    state_owner=state_owner, )
    state_receipt = state_owner.apply_event(envelope)
    assert state_receipt.status is StateStatus.APPLIED
    hit = scene_owner.hit_test(
        scene, mapping.ref, 20, 20, SpatialModality.TOUCH,
        CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    descriptor = scene_owner.surface_descriptor(scene, hit.target)
    target_owner = OwnerRevisionStamp(
        hit.target.owner_id, descriptor.target_owner_generation,
        descriptor.target_owner_revision,
    )
    decision = InputRoutingDecisionV2(
        envelope.event.event_id, envelope.event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        envelope.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
        "touch binding race target",
    )
    point = SpatialPointEvidence(
        provider, device, seat.seat_id, envelope.event.event_id,
        envelope.event.sequence, envelope.event.stamp, mapping.ref,
        envelope.event.coordinate_space.value, 20, 20,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    projection = InputRouterCompatibilityProjection(
        envelope, decision, InputRouteSemantic.TOUCH_HIT,
        shell, target_owner, hit, point,
    )
    shell2, _ = commit_shell(
        coordinator, mapping, records=(window_record(mapping.ref),),
        wm_revision=2, sequence=2,
    )
    catalog2 = make_catalog(shell2, mapping)

    class RacingRouter(InputRouter):
        def accept(self, event, legacy_decision):
            publication = scene_owner.publish_scene(shell2, mapping, catalog2)
            assert publication.status.value == "applied", publication.reason
            return super().accept(event, legacy_decision)

    router = RacingRouter("touch-binding-race-router")
    router.register_provider(provider)
    router.connect_device(device)
    adapter = SyntheticInputAdapter(
        "touch-binding-race-adapter", 1, seat_state=state_owner,
        scene=scene_owner, router=router,
    )
    result = adapter.route(projection, state_receipt)
    assert result.status is AdapterStatus.CANCEL_PENDING
    assert result.cancellation.stream == stream
    assert scene_owner.touch_bindings == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().live_streams == 0
    assert router.cancellation_v2(stream) == result.cancellation
    assert adapter.pending_cancellations == (result.cancellation,)


def test_device_and_seat_generation_replacement_rejects_old_projection_before_router():
    (adapter, router, scene_owner, projection, old_receipt, state_owner,
     provider, device, seat, _, _, _, _) = pointer_begin_pipeline()
    new_seat = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    new_device = DeviceRef(provider, device.device_id, device.generation + 1, device.seat_id)
    replacement = state_owner.register_device(
        DeviceInputProfile(new_device, frozenset({StateModality.POINTER}), "pointer-0"),
        new_seat,
    )
    assert replacement.status is StateStatus.APPLIED
    assert len(state_owner.fences) == 1
    before_router = router.stats()
    before_scene_revision = scene_owner.revision

    result = adapter.route(projection, old_receipt)
    assert result.status is AdapterStatus.STALE
    assert router.stats() == before_router
    assert scene_owner.capture_grants == ()
    assert scene_owner.revision == before_scene_revision
    assert state_owner.receipt(device, projection.envelope.event.event_id) is None
from dataclasses import replace

def test_provider_generation_replacement_invalidates_old_projection_across_real_owners():
    (adapter, router, scene_owner, old_projection, old_receipt,
     state_owner, provider1, device1, seat, shell, mapping, scene, _) = pointer_begin_pipeline()

    provider2 = ProviderRef(
        provider1.owner_id, provider1.provider_id, provider1.generation + 1,
        InputTrustClass.TEST_PROVIDER,
    )
    device2 = DeviceRef(provider2, device1.device_id, 1, device1.seat_id)
    replacement = state_owner.register_device(
        DeviceInputProfile(device2, frozenset({StateModality.POINTER}), "pointer-0"),
        seat,
    )
    assert replacement.status is StateStatus.APPLIED
    assert state_owner.fences
    assert state_owner.receipt(device1, old_projection.envelope.event.event_id) is None
    assert tuple(item[0] for item in state_owner.snapshot(seat).device_validity) == (device2,)

    before_router = router.stats()
    before_scene_revision = scene_owner.revision
    result = adapter.route(old_projection, old_receipt)
    assert result.status is AdapterStatus.STALE
    assert router.stats() == before_router
    assert scene_owner.revision == before_scene_revision
    assert scene_owner.capture_grants == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0

def test_stream_generation_replacement_rejects_old_projection_after_real_end_and_new_begin():
    (adapter, router, scene_owner, old_projection, old_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(old_projection, old_receipt).status is AdapterStatus.ROUTED

    def make_projection(envelope, receipt, route):
        event = envelope.event
        if event.phase is InputPhase.BEGIN:
            hit = scene_owner.hit_test(
                scene, mapping.ref, event.payload.x, event.payload.y,
                SpatialModality.POINTER, CoordinateSpace.DISPLAY_LOGICAL.value,
            )
        else:
            hit = scene_owner.preview_pointer_capture(envelope, receipt)
        descriptor = scene_owner.surface_descriptor(scene, hit.target)
        target_owner = OwnerRevisionStamp(
            hit.target.owner_id, descriptor.target_owner_generation,
            descriptor.target_owner_revision,
        )
        decision = InputRoutingDecisionV2(
            event.event_id, event.sequence, provider.provider_id, device.device_id,
            provider.generation, device.generation, seat, envelope.provenance,
            RoutingOutcomeV2.ACCEPTED, hit.target, "stream generation integration",
        )
        point = SpatialPointEvidence(
            provider, device, seat.seat_id, event.event_id, event.sequence,
            event.stamp, mapping.ref, event.coordinate_space.value,
            event.payload.x, event.payload.y,
            OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
        state_owner_instance_id=state_owner.identity.instance_id, )
        return InputRouterCompatibilityProjection(
            envelope, decision, route, shell, target_owner, hit, point,
        )

    stream1 = old_projection.envelope.event.stream
    end = event_envelope(
        provider, device, seat, 3, InputKind.POINTER, InputPhase.END,
        PointerPayload("pointer-0", 20, 20, ()),
        shell=shell, mapping=mapping, scene=scene, stream=stream1,
    state_owner=state_owner, )
    end_receipt = state_owner.apply_event(end)
    assert end_receipt.status is StateStatus.APPLIED
    end_projection = make_projection(end, end_receipt, InputRouteSemantic.CAPTURED_POINTER)
    assert adapter.route(end_projection, end_receipt).status is AdapterStatus.ROUTED
    assert scene_owner.capture_grants == ()
    assert router.stats().captures == 0

    stream2 = InputStreamRef(device, stream1.stream_id, stream1.generation + 1)
    begin2 = event_envelope(
        provider, device, seat, 4, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("pointer-0", 22, 22, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream2,
    state_owner=state_owner, )
    receipt2 = state_owner.apply_event(begin2)
    assert receipt2.status is StateStatus.APPLIED
    projection2 = make_projection(begin2, receipt2, InputRouteSemantic.POINTER_HIT)
    assert adapter.route(projection2, receipt2).status is AdapterStatus.ROUTED
    assert scene_owner.capture_grants[0].stream == stream2
    assert router.stats().captures == 1

    # A fresh adapter has no replay cache; typed Owner inspection must stop
    # the retained old receipt before Router admission.
    fresh_adapter = SyntheticInputAdapter(
        "stream-generation-replay-adapter", 1, seat_state=state_owner,
        scene=scene_owner, router=router,
    )
    before_router = router.stats()
    before_scene = scene_owner.revision
    stale = fresh_adapter.route(old_projection, old_receipt)
    assert stale.status is AdapterStatus.STALE
    assert stale.cancellation is None
    assert "superseded" in stale.reason
    assert router.stats() == before_router
    assert scene_owner.revision == before_scene
    assert scene_owner.capture_grants[0].stream == stream2
    assert fresh_adapter.pending_cancellations == ()

def test_pending_cancellation_capacity_backpressures_second_real_stream_before_router_or_scene_mutation():
    from test_interaction_scene import commit_shell, make_catalog, window_record

    (_, _, scene_owner, first_projection, first_receipt, state_owner,
     provider, device, seat, shell, mapping, scene, coordinator) = pointer_begin_pipeline()
    shell2, _ = commit_shell(
        coordinator, mapping, records=(window_record(mapping.ref),),
        wm_revision=2, sequence=2,
    )
    catalog2 = make_catalog(shell2, mapping)

    class OneRaceRouter(InputRouter):
        raced = False
        def accept(self, event, decision):
            if not self.raced:
                self.raced = True
                published = scene_owner.publish_scene(shell2, mapping, catalog2)
                assert published.status.value == "applied", published.reason
            return super().accept(event, decision)

    router = OneRaceRouter("pending-capacity-router")
    router.register_provider(provider)
    router.connect_device(device)
    adapter = SyntheticInputAdapter(
        "pending-capacity-adapter", 1, seat_state=state_owner,
        scene=scene_owner, router=router, pending_cancellation_limit=1,
    )

    first = adapter.route(first_projection, first_receipt)
    assert first.status is AdapterStatus.CANCEL_PENDING
    assert first.cancellation is not None
    assert adapter.pending_cancellations == (first.cancellation,)
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert scene_owner.capture_grants == ()

    current_scene = scene_owner.snapshot()
    assert current_scene is not None
    stream2 = InputStreamRef(device, "second-capacity-stream", 1)
    envelope2 = event_envelope(
        provider, device, seat, 3, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("pointer-0", 25, 25, ("primary",)),
        shell=shell2, mapping=mapping, scene=current_scene, stream=stream2,
    state_owner=state_owner, )
    receipt2 = state_owner.apply_event(envelope2)
    assert receipt2.status is StateStatus.BACKPRESSURE
    hit2 = scene_owner.hit_test(
        current_scene, mapping.ref, 25, 25, SpatialModality.POINTER,
        CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert hit2.outcome is HitTestOutcome.HIT
    descriptor2 = scene_owner.surface_descriptor(current_scene, hit2.target)
    target_owner2 = OwnerRevisionStamp(
        hit2.target.owner_id, descriptor2.target_owner_generation,
        descriptor2.target_owner_revision,
    )
    decision2 = InputRoutingDecisionV2(
        envelope2.event.event_id, envelope2.event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        envelope2.provenance, RoutingOutcomeV2.ACCEPTED, hit2.target,
        "second stream must stop at adapter cancellation capacity",
    )
    point2 = SpatialPointEvidence(
        provider, device, seat.seat_id, envelope2.event.event_id,
        envelope2.event.sequence, envelope2.event.stamp, mapping.ref,
        envelope2.event.coordinate_space.value, 25, 25,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    projection2 = InputRouterCompatibilityProjection(
        envelope2, decision2, InputRouteSemantic.POINTER_HIT,
        shell2, target_owner2, hit2, point2,
    )

    before_router = router.stats()
    before_scene_revision = scene_owner.revision
    before_grants = scene_owner.capture_grants
    second = adapter.route(projection2, receipt2)
    assert second.status is AdapterStatus.STALE
    assert router.stats() == before_router
    assert scene_owner.revision == before_scene_revision
    assert scene_owner.capture_grants == before_grants == ()
    assert adapter.pending_cancellations == (first.cancellation,)

def test_touch_binding_commit_failure_after_router_admission_cancels_exact_stream(monkeypatch):
    from runtime.interaction_scene import TouchBindingReceipt, TouchBindingStatus

    scene_owner, _, shell, mapping, _, _, scene = scene_bundle()
    state_owner = SeatInputStateOwner(owner_id="touch-commit-failure-seat", generation=1)
    provider = ProviderRef("touch-commit-failure-provider", "provider", 1, InputTrustClass.TEST_PROVIDER)
    device = DeviceRef(provider, "touch-commit-failure-device", 1, "seat-0")
    seat = SeatRef("touch-commit-failure-seat", "seat-0", 1)
    assert state_owner.register_device(
        DeviceInputProfile(device, frozenset({StateModality.TOUCH})), seat,
    ).status is StateStatus.APPLIED
    baseline = InputStateResync(
        provider, device, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
        (ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE),),
    )
    assert state_owner.apply_resync(baseline).status is StateStatus.APPLIED
    stream = InputStreamRef(device, "touch-commit-failure", 1)
    envelope = event_envelope(
        provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("touch-commit-failure", 20, 20),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    state_owner=state_owner, )
    receipt = state_owner.apply_event(envelope)
    assert receipt.status is StateStatus.APPLIED
    hit = scene_owner.hit_test(
        scene, mapping.ref, 20, 20, SpatialModality.TOUCH,
        CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    descriptor = scene_owner.surface_descriptor(scene, hit.target)
    target_owner = OwnerRevisionStamp(
        hit.target.owner_id, descriptor.target_owner_generation,
        descriptor.target_owner_revision,
    )
    decision = InputRoutingDecisionV2(
        envelope.event.event_id, envelope.event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        envelope.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
        "touch commit failure injection",
    )
    point = SpatialPointEvidence(
        provider, device, seat.seat_id, envelope.event.event_id,
        envelope.event.sequence, envelope.event.stamp, mapping.ref,
        envelope.event.coordinate_space.value, 20, 20,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    projection = InputRouterCompatibilityProjection(
        envelope, decision, InputRouteSemantic.TOUCH_HIT,
        shell, target_owner, hit, point,
    )
    before_revision = scene_owner.revision

    def fail_commit(*args, **kwargs):
        return TouchBindingReceipt(
            TouchBindingStatus.STALE, None, before_revision,
            "injected commit failure after Router admission",
        )

    monkeypatch.setattr(scene_owner, "commit_touch_binding", fail_commit)
    router = InputRouter("touch-commit-failure-router")
    router.register_provider(provider)
    router.connect_device(device)
    adapter = SyntheticInputAdapter(
        "touch-commit-failure-adapter", 1, seat_state=state_owner,
        scene=scene_owner, router=router,
    )
    result = adapter.route(projection, receipt)
    assert result.status is AdapterStatus.CANCEL_PENDING
    assert result.cancellation is not None
    assert result.cancellation.stream == stream
    assert router.stats().queued_deliveries == 0
    assert router.stats().live_streams == 0
    assert router.stats().captures == 0
    assert router.cancellation_v2(stream) == result.cancellation
    assert scene_owner.touch_bindings == ()
    assert scene_owner.revision == before_revision
    assert adapter.pending_cancellations == (result.cancellation,)
from dataclasses import replace

def test_real_owner_neutral_projection_does_not_admit_router_or_mutate_scene():
    (adapter, router, scene_owner, projection, receipt, state_owner,
     provider, device, seat, shell, mapping, scene, coordinator) = pointer_begin_pipeline()
    neutral_decision = replace(
        projection.decision, outcome=RoutingOutcomeV2.NEUTRAL,
        target=None, reason="full-owner neutral route",
    )
    neutral_projection = replace(
        projection, decision=neutral_decision, target_owner=None,
        hit_test=None, spatial_point=None,
    )
    before_router = router.stats()
    before_scene = scene_owner.revision
    result = adapter.route(neutral_projection, receipt)
    assert result.status is AdapterStatus.NEUTRAL
    assert router.stats() == before_router
    assert scene_owner.revision == before_scene
    assert scene_owner.capture_grants == ()


def test_full_owner_no_capture_surface_routes_without_publishing_capture():
    from dataclasses import replace
    def no_capture_catalog(shell, mapping, catalog):
        return replace(catalog, descriptors=tuple(
            replace(item, capture_allowed=False) for item in catalog.descriptors
        ))
    (adapter, router, scene_owner, projection, receipt, state_owner,
     provider, device, seat, shell, mapping, scene, coordinator) = pointer_begin_pipeline(
        catalog_transform=no_capture_catalog,
    )
    assert projection.hit_test.outcome is HitTestOutcome.HIT
    assert scene_owner.surface_descriptor(scene, projection.decision.target).capture_allowed is False
    before_revision = scene_owner.revision
    result = adapter.route(projection, receipt)
    assert result.status is AdapterStatus.ROUTED
    assert router.stats().queued_deliveries == 1
    assert router.stats().captures == 0
    assert router.stats().live_streams == 1
    assert scene_owner.capture_grants == ()
    assert scene_owner.revision == before_revision


def test_full_owner_modal_surface_routes_inside_modal_without_pointer_capture():
    from dataclasses import replace
    def modal_catalog(shell, mapping, catalog):
        modal = shell_surface_descriptor(
            shell, mapping, "integration-modal", x=0, y=0, width=100, height=100,
            band=SurfaceBand.OS_MODAL, stack_order=50,
        )
        scope = InteractionInputScope(
            SHELL, 1, "integration-modal-scope", 2, 2, True,
            ((SpatialModality.POINTER, (modal.target,)),
             (SpatialModality.WHEEL, (modal.target,)),
             (SpatialModality.TOUCH, (modal.target,))),
            modal.target,
        )
        return replace(catalog, descriptors=catalog.descriptors + (modal,), input_scope=scope)
    (adapter, router, scene_owner, projection, receipt, state_owner,
     provider, device, seat, shell, mapping, scene, coordinator) = pointer_begin_pipeline(
        catalog_transform=modal_catalog,
    )
    assert projection.hit_test.outcome is HitTestOutcome.HIT
    assert projection.hit_test.target.kind.value == "shell_surface"
    before_revision = scene_owner.revision
    result = adapter.route(projection, receipt)
    assert result.status is AdapterStatus.ROUTED
    assert router.stats().queued_deliveries == 1
    assert router.stats().captures == 0
    assert scene_owner.capture_grants == ()
    assert scene_owner.revision == before_revision


def test_seat_state_stream_identity_capacity_fails_before_cross_owner_mutation():
    (adapter, router, scene_owner, first_projection, first_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline(
        max_stream_identities=1,
    )
    assert adapter.route(first_projection, first_receipt).status is AdapterStatus.ROUTED
    assert router.stats().queued_deliveries == 1
    assert router.stats().captures == 1
    assert len(scene_owner.capture_grants) == 1

    second_stream = InputStreamRef(device, "second-pointer-stream", 1)
    second = event_envelope(
        provider, device, seat, 3, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("pointer-0", 25, 25, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=second_stream,
    state_owner=state_owner, )
    before_owner_revision = state_owner.revision
    before_router = router.stats()
    before_scene_revision = scene_owner.revision
    rejected = state_owner.apply_event(second)

    assert rejected.status is StateStatus.BACKPRESSURE
    assert state_owner.revision == before_owner_revision
    assert router.stats() == before_router
    assert scene_owner.revision == before_scene_revision
    assert tuple(grant.stream for grant in scene_owner.capture_grants) == (
        first_projection.envelope.event.stream,
    )
    assert router.stats().queued_deliveries == 1
    assert router.stats().captures == 1
    assert state_owner.receipt(device, second.event.event_id) == rejected


def test_real_fence_and_router_cancellation_replay_are_idempotent():
    from runtime.seat_input_state import FenceReason
    from runtime.input_contracts import ReceiptStatus
    from runtime.interaction_scene import SceneStatus

    (adapter, router, scene_owner, projection, receipt,
     state_owner, provider, device, seat, shell, mapping, scene, coordinator) = pointer_begin_pipeline()
    assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
    stream = projection.envelope.event.stream

    disconnected = state_owner.disconnect_device(device, FenceReason.DEVICE_DISCONNECTED)
    assert disconnected.status is StateStatus.APPLIED
    fence, = state_owner.read_fences()

    first_scene_delivery = scene_owner.apply_upstream_state_fence(fence)
    assert first_scene_delivery.status is SceneStatus.APPLIED
    scene_revision = scene_owner.revision
    replay_scene_delivery = scene_owner.apply_upstream_state_fence(fence)
    assert replay_scene_delivery.status is SceneStatus.DUPLICATE
    assert scene_owner.revision == scene_revision
    assert scene_owner.capture_grants == ()

    first_router_cancel = router.cancel_stream_v2(fence.cancellation)
    assert first_router_cancel is ReceiptStatus.ACCEPTED
    replay_router_cancel = router.cancel_stream_v2(fence.cancellation)
    assert replay_router_cancel is ReceiptStatus.DUPLICATE
    assert router.acknowledge_cancellation_v2(stream) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(stream) is ReceiptStatus.DUPLICATE

    first_state_ack = state_owner.acknowledge_fences(fence.fence_generation)
    assert first_state_ack.status is StateStatus.APPLIED
    replay_state_ack = state_owner.acknowledge_fences(fence.fence_generation)
    assert replay_state_ack.status is StateStatus.DUPLICATE
    assert state_owner.fences == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0


def test_wrong_but_valid_owner_receipt_cannot_substitute_for_projection_receipt():
    (adapter, router, scene_owner, projection, exact_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    stream = projection.envelope.event.stream
    later = event_envelope(
        provider, device, seat, 3, InputKind.POINTER, InputPhase.UPDATE,
        PointerPayload("pointer-0", 24, 26, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    state_owner=state_owner, )
    substituted_receipt = state_owner.apply_event(later)
    assert substituted_receipt.status is StateStatus.APPLIED
    assert substituted_receipt.event_id != exact_receipt.event_id

    before_router = router.stats()
    before_scene_revision = scene_owner.revision
    result = adapter.route(projection, substituted_receipt)
    assert result.status is AdapterStatus.STALE
    assert router.stats() == before_router
    assert scene_owner.revision == before_scene_revision
    assert scene_owner.capture_grants == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0


def test_invalid_upstream_fence_is_rejected_without_cross_owner_ack_or_partial_clear():
    from dataclasses import replace
    from runtime.seat_input_state import FenceReason
    from runtime.interaction_scene import SceneStatus
    from runtime.input_contracts import ReceiptStatus

    (adapter, router, scene_owner, projection, receipt,
     state_owner, provider, device, seat, shell, mapping, scene, coordinator) = pointer_begin_pipeline()
    assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
    stream = projection.envelope.event.stream
    initial_scene_revision = scene_owner.revision
    initial_router_stats = router.stats()

    disconnected = state_owner.disconnect_device(device, FenceReason.DEVICE_DISCONNECTED)
    assert disconnected.status is StateStatus.APPLIED
    fence, = state_owner.read_fences()

    # A malformed cancellation sequence must not clear the real spatial grant.
    invalid_fence = replace(
        fence,
        cancellation=replace(
            fence.cancellation,
            ingress_sequence=projection.envelope.event.sequence,
        ),
    )
    rejected = scene_owner.apply_upstream_state_fence(invalid_fence)
    assert rejected.status is SceneStatus.STALE
    assert scene_owner.revision == initial_scene_revision
    assert len(scene_owner.capture_grants) == 1
    assert scene_owner.capture_grants[0].stream == stream
    assert router.stats() == initial_router_stats
    assert router.cancellation_v2(stream) is None
    assert state_owner.fences == (fence,)
    assert state_owner.acknowledged_fence_generation == 0

    # Only the exact upstream fence may clear the binding and proceed downstream.
    applied = scene_owner.apply_upstream_state_fence(fence)
    assert applied.status is SceneStatus.APPLIED
    assert scene_owner.capture_grants == ()
    assert router.cancel_stream_v2(fence.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(stream) is ReceiptStatus.ACCEPTED
    state_ack = state_owner.acknowledge_fences(fence.fence_generation)
    assert state_ack.status is StateStatus.APPLIED
    assert state_owner.fences == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0


def test_reclaimed_fence_replay_remains_duplicate_across_real_owner_highwaters():
    from runtime.seat_input_state import FenceReason
    from runtime.input_contracts import ReceiptStatus
    from runtime.interaction_scene import SceneStatus

    (adapter, router, scene_owner, projection, receipt,
     state_owner, provider, device, seat, shell, mapping, scene, coordinator) = pointer_begin_pipeline()
    assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
    stream = projection.envelope.event.stream

    disconnected = state_owner.disconnect_device(device, FenceReason.DEVICE_DISCONNECTED)
    assert disconnected.status is StateStatus.APPLIED
    fence, = state_owner.read_fences()

    # Complete the full downstream sequence and reclaim both ledgers.
    assert scene_owner.apply_upstream_state_fence(fence).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(fence.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(fence.fence_generation).status is StateStatus.APPLIED
    assert state_owner.fences == ()
    assert router.cancellation_v2(stream) is None
    assert scene_owner.capture_grants == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0

    scene_revision = scene_owner.revision
    router_stats = router.stats()
    state_ack_generation = state_owner.acknowledged_fence_generation

    # Replay the exact old fence after payload reclamation. Compact anti-replay
    # highwaters/tombstones must preserve duplicate semantics without mutation.
    assert scene_owner.apply_upstream_state_fence(fence).status is SceneStatus.DUPLICATE
    assert router.cancel_stream_v2(fence.cancellation) is ReceiptStatus.DUPLICATE
    assert router.acknowledge_cancellation_v2(stream) is ReceiptStatus.DUPLICATE
    assert state_owner.acknowledge_fences(fence.fence_generation).status is StateStatus.DUPLICATE

    assert scene_owner.revision == scene_revision
    assert router.stats() == router_stats
    assert state_owner.acknowledged_fence_generation == state_ack_generation
    assert state_owner.fences == ()
    assert router.cancellation_v2(stream) is None
    assert scene_owner.capture_grants == ()



def test_multiple_stream_fences_require_ordered_downstream_prefix_before_state_ack():
    from runtime.seat_input_state import FenceReason
    from runtime.input_contracts import ReceiptStatus
    from runtime.interaction_scene import SceneStatus

    (adapter, router, scene_owner, projection, receipt,
     state_owner, provider, device, seat, shell, mapping, scene, coordinator) = pointer_begin_pipeline(include_touch=True)
    assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
    pointer_stream = projection.envelope.event.stream

    touch_stream = InputStreamRef(device, "contact-0", 1)
    touch_begin = event_envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("contact-0", 30, 30),
        shell=shell, mapping=mapping, scene=scene, stream=touch_stream,
    state_owner=state_owner, )
    assert state_owner.apply_event(touch_begin).status is StateStatus.APPLIED

    assert state_owner.disconnect_device(device, FenceReason.DEVICE_DISCONNECTED).status is StateStatus.APPLIED
    fences = state_owner.read_fences(limit=1)
    assert len(fences) == 1
    first = fences[0]
    assert first.stream == touch_stream
    second_unread, = state_owner.fences[1:]
    assert second_unread.stream == pointer_stream
    assert state_owner.acknowledge_fences(second_unread.fence_generation).status is StateStatus.REJECTED

    # The first fence is delivered and reconciled, but the upstream prefix may
    # advance only to this exact emitted fence; the second remains outstanding.
    assert scene_owner.apply_upstream_state_fence(first).status is SceneStatus.DUPLICATE
    assert router.cancel_stream_v2(first.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(touch_stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(first.fence_generation).status is StateStatus.APPLIED
    assert state_owner.fences and state_owner.fences[0].stream == pointer_stream
    assert state_owner.acknowledged_fence_generation == first.fence_generation

    second, = state_owner.read_fences(after_generation=first.fence_generation, limit=1)
    assert second.stream == pointer_stream
    assert scene_owner.apply_upstream_state_fence(second).status in (SceneStatus.APPLIED, SceneStatus.DUPLICATE)
    assert router.cancel_stream_v2(second.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(pointer_stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(second.fence_generation).status is StateStatus.APPLIED

    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == second.fence_generation
    assert scene_owner.capture_grants == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0



def test_real_owner_scene_fence_capacity_backpressure_is_atomic_across_live_bindings():
    (adapter, router, scene_owner, projection, receipt,
     state_owner, provider, device, seat, shell, mapping, scene, coordinator) = pointer_begin_pipeline(
        include_touch=True, scene_limits=SceneLimits(max_fences=1, max_active_bindings=4),
    )
    assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
    pointer_stream = projection.envelope.event.stream

    touch_stream = InputStreamRef(device, "contact-0", 1)
    touch_begin = event_envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("contact-0", 30, 30),
        shell=shell, mapping=mapping, scene=scene, stream=touch_stream,
    state_owner=state_owner, )
    touch_receipt = state_owner.apply_event(touch_begin)
    assert touch_receipt.status is StateStatus.APPLIED
    touch_hit = scene_owner.hit_test(
        scene, mapping.ref, 30, 30, SpatialModality.TOUCH,
        CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert touch_hit.outcome is HitTestOutcome.HIT
    assert scene_owner.bind_touch_begin(touch_begin, touch_receipt, touch_hit).status.value == "bound"
    assert len(scene_owner.capture_grants) == 1
    assert len(scene_owner.touch_bindings) == 1

    before_revision = scene_owner.revision
    before_snapshot = scene_owner.snapshot()
    before_capture = scene_owner.capture_grants
    before_touch = scene_owner.touch_bindings
    before_router = router.stats()

    # Publishing a replacement scene must fence both live streams, but the
    # one-entry scene fence ledger cannot hold both. No partial invalidation is
    # allowed: neither binding, scene snapshot, revision nor Router state moves.
    result = scene_owner.shutdown()
    assert result.status is SceneStatus.BACKPRESSURE
    assert scene_owner.revision == before_revision
    assert scene_owner.snapshot() == before_snapshot
    assert scene_owner.capture_grants == before_capture
    assert scene_owner.touch_bindings == before_touch
    assert scene_owner.read_fences() == ()
    assert scene_owner.snapshot() == before_snapshot  # failed shutdown must not retire the owner
    assert router.stats() == before_router
    assert pointer_stream in {grant.stream for grant in scene_owner.capture_grants}
    assert touch_stream in {binding.stream for binding in scene_owner.touch_bindings}



def test_real_seat_state_disconnect_fence_capacity_backpressure_preserves_all_owners():
    from runtime.seat_input_state import FenceReason

    (adapter, router, scene_owner, projection, pointer_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline(
        include_touch=True, state_max_fences=1,
    )
    assert adapter.route(projection, pointer_receipt).status is AdapterStatus.ROUTED
    pointer_stream = projection.envelope.event.stream

    touch_stream = InputStreamRef(device, "contact-seat-capacity", 1)
    touch_begin = event_envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("contact-seat-capacity", 30, 30),
        shell=shell, mapping=mapping, scene=scene, stream=touch_stream,
    state_owner=state_owner, )
    touch_receipt = state_owner.apply_event(touch_begin)
    assert touch_receipt.status is StateStatus.APPLIED
    touch_hit = scene_owner.hit_test(
        scene, mapping.ref, 30, 30, SpatialModality.TOUCH,
        CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert touch_hit.outcome is HitTestOutcome.HIT
    assert scene_owner.bind_touch_begin(touch_begin, touch_receipt, touch_hit).status.value == "bound"

    before_state_revision = state_owner.revision
    before_fence_generation = state_owner.fence_generation
    before_ack_generation = state_owner.acknowledged_fence_generation
    before_scene_revision = scene_owner.revision
    before_scene_snapshot = scene_owner.snapshot()
    before_capture = scene_owner.capture_grants
    before_touch = scene_owner.touch_bindings
    before_router = router.stats()
    before_state_snapshot = state_owner.snapshot(seat)

    # Device disconnect must emit one exact fence per active stream. The
    # one-record upstream ledger cannot retain both obligations, so disconnect
    # must fail before revoking the device or mutating any downstream owner.
    result = state_owner.disconnect_device(device, FenceReason.DEVICE_DISCONNECTED)
    assert result.status is StateStatus.BACKPRESSURE
    assert state_owner.revision == before_state_revision
    assert state_owner.fences == ()
    assert state_owner.fence_generation == before_fence_generation
    assert state_owner.acknowledged_fence_generation == before_ack_generation
    assert state_owner.snapshot(seat) == before_state_snapshot
    assert scene_owner.revision == before_scene_revision
    assert scene_owner.snapshot() == before_scene_snapshot
    assert scene_owner.capture_grants == before_capture
    assert scene_owner.touch_bindings == before_touch
    assert pointer_stream in {grant.stream for grant in scene_owner.capture_grants}
    assert touch_stream in {binding.stream for binding in scene_owner.touch_bindings}
    assert router.stats() == before_router


def test_router_cancellation_ack_backpressure_retains_exact_fact_for_ack_only_retry():
    from test_interaction_scene import commit_shell, make_catalog, window_record
    from runtime.input_contracts import ReceiptStatus

    (_, _, scene_owner, projection, state_receipt, state_owner, provider,
     device, _, _, mapping, _, coordinator) = pointer_begin_pipeline()
    shell2, _ = commit_shell(
        coordinator, mapping, records=(window_record(mapping.ref),),
        wm_revision=2, sequence=2,
    )
    catalog2 = make_catalog(shell2, mapping)

    class AckBackpressureOnceRouter(InputRouter):
        ack_blocked = False
        def accept(self, event, decision):
            publication = scene_owner.publish_scene(shell2, mapping, catalog2)
            assert publication.status.value == "applied", publication.reason
            return super().accept(event, decision)
        def acknowledge_cancellation_v2(self, stream, **kwargs):
            if not self.ack_blocked:
                self.ack_blocked = True
                return ReceiptStatus.BACKPRESSURE
            return super().acknowledge_cancellation_v2(stream, **kwargs)

    router = AckBackpressureOnceRouter("cancel-ack-retry-router")
    router.register_provider(provider)
    router.connect_device(device)
    adapter = SyntheticInputAdapter(
        "cancel-ack-retry-adapter", 1, seat_state=state_owner,
        scene=scene_owner, router=router,
    )
    routed = adapter.route(projection, state_receipt)
    assert routed.status is AdapterStatus.CANCEL_PENDING
    exact_fact = routed.cancellation
    assert exact_fact is not None
    assert router.cancellation_v2(exact_fact.stream) == exact_fact
    assert router.stats().queued_deliveries == 0
    assert router.stats().live_streams == 0
    assert adapter.pending_cancellations == (exact_fact,)

    # Downstream scene reconciliation has already occurred, but Router's
    # acknowledgement endpoint backpressures once. The Adapter must retain
    # both the exact fact and its accepted-state marker for an ack-only retry.
    assert adapter.acknowledge_cancellation(
        exact_fact.stream, downstream_reconciled=True,
    ) is False
    assert router.cancellation_v2(exact_fact.stream) == exact_fact
    assert adapter.pending_cancellations == (exact_fact,)

    assert adapter.acknowledge_cancellation(
        exact_fact.stream, downstream_reconciled=True,
    ) is True
    assert router.cancellation_v2(exact_fact.stream) is None
    assert adapter.pending_cancellations == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().live_streams == 0


def test_upstream_fence_ack_backpressure_retries_after_downstream_reconciliation(monkeypatch):
    """Upstream fence payload remains retryable if final prefix reclamation fails."""
    from runtime.seat_input_state import FenceAckReceipt, FenceReason
    from runtime.input_contracts import ReceiptStatus
    from runtime.interaction_scene import SceneStatus

    (adapter, router, scene_owner, projection, receipt,
     state_owner, provider, device, seat, shell, mapping, scene, coordinator) = pointer_begin_pipeline()
    assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
    stream = projection.envelope.event.stream

    disconnected = state_owner.disconnect_device(device, FenceReason.DEVICE_DISCONNECTED)
    assert disconnected.status is StateStatus.APPLIED
    fence, = state_owner.read_fences()

    # Reconcile downstream first. SeatInputStateOwner does not inspect these
    # owners; this test represents the orchestrator enforcing the ordering.
    assert scene_owner.apply_upstream_state_fence(fence).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(fence.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(stream) is ReceiptStatus.ACCEPTED

    original_ack = state_owner.acknowledge_fences
    attempts = []

    def fail_once(through_generation):
        attempts.append(through_generation)
        if len(attempts) == 1:
            return FenceAckReceipt(
                state_owner.owner_id, state_owner.generation, StateStatus.BACKPRESSURE,
                state_owner.revision, state_owner.fence_generation,
                state_owner.read_fence_generation,
                state_owner.acknowledged_fence_generation,
                "injected transient upstream acknowledgement backpressure",
            )
        return original_ack(through_generation)

    monkeypatch.setattr(state_owner, "acknowledge_fences", fail_once)
    failed_ack = state_owner.acknowledge_fences(fence.fence_generation)
    assert failed_ack.status is StateStatus.BACKPRESSURE
    assert state_owner.fences == (fence,)
    assert state_owner.acknowledged_fence_generation == 0
    assert scene_owner.capture_grants == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.cancellation_v2(stream) is None

    # Retry the same exact fence through the downstream owners. All are
    # idempotent duplicates; no second cancellation or scene mutation occurs.
    scene_revision = scene_owner.revision
    router_stats = router.stats()
    assert scene_owner.apply_upstream_state_fence(fence).status is SceneStatus.DUPLICATE
    assert router.cancel_stream_v2(fence.cancellation) is ReceiptStatus.DUPLICATE
    assert router.acknowledge_cancellation_v2(stream) is ReceiptStatus.DUPLICATE
    assert state_owner.acknowledge_fences(fence.fence_generation).status is StateStatus.APPLIED

    assert attempts == [fence.fence_generation, fence.fence_generation]
    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == fence.fence_generation
    assert scene_owner.revision == scene_revision
    assert router.stats() == router_stats
    assert router.cancellation_v2(stream) is None
    assert scene_owner.capture_grants == ()


def test_router_fence_cancellation_backpressure_retains_upstream_fence_for_retry(monkeypatch):
    """A Router control failure after SceneOwner cleanup must not reclaim upstream fence."""
    from runtime.seat_input_state import FenceReason
    from runtime.input_contracts import ReceiptStatus
    from runtime.interaction_scene import SceneStatus

    (adapter, router, scene_owner, projection, receipt,
     state_owner, provider, device, seat, shell, mapping, scene, coordinator) = pointer_begin_pipeline()
    assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
    stream = projection.envelope.event.stream

    disconnected = state_owner.disconnect_device(device, FenceReason.DEVICE_DISCONNECTED)
    assert disconnected.status is StateStatus.APPLIED
    fence, = state_owner.read_fences()

    # Scene cleanup succeeds, but Router cannot yet retain the cancellation.
    assert scene_owner.apply_upstream_state_fence(fence).status is SceneStatus.APPLIED
    original_cancel = router.cancel_stream_v2
    attempts = []

    def fail_once(cancellation):
        attempts.append(cancellation)
        if len(attempts) == 1:
            return ReceiptStatus.BACKPRESSURE
        return original_cancel(cancellation)

    monkeypatch.setattr(router, "cancel_stream_v2", fail_once)
    assert router.cancel_stream_v2(fence.cancellation) is ReceiptStatus.BACKPRESSURE
    assert scene_owner.capture_grants == ()
    assert router.stats().queued_deliveries == 1
    assert router.stats().captures == 1
    assert router.cancellation_v2(stream) is None
    assert state_owner.fences == (fence,)
    assert state_owner.acknowledged_fence_generation == 0

    # Retry exact downstream facts. SceneOwner is already clean (DUPLICATE),
    # Router now accepts and acknowledges cancellation, then upstream may ack.
    assert scene_owner.apply_upstream_state_fence(fence).status is SceneStatus.DUPLICATE
    assert router.cancel_stream_v2(fence.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(fence.fence_generation).status is StateStatus.APPLIED

    assert attempts == [fence.cancellation, fence.cancellation]
    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == fence.fence_generation
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.cancellation_v2(stream) is None
    assert scene_owner.capture_grants == ()


def test_second_stream_fence_router_backpressure_preserves_ordered_upstream_prefix(monkeypatch):
    """A later stream failure cannot reclaim past an earlier acknowledged fence."""
    from runtime.seat_input_state import FenceReason
    from runtime.input_contracts import ReceiptStatus
    from runtime.interaction_scene import SceneStatus

    (adapter, router, scene_owner, projection, receipt,
     state_owner, provider, device, seat, shell, mapping, scene, coordinator) = pointer_begin_pipeline(include_touch=True)
    assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
    pointer_stream = projection.envelope.event.stream

    touch_stream = InputStreamRef(device, "contact-prefix-retry", 1)
    touch_begin = event_envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("contact-prefix-retry", 30, 30),
        shell=shell, mapping=mapping, scene=scene, stream=touch_stream,
    state_owner=state_owner, )
    assert state_owner.apply_event(touch_begin).status is StateStatus.APPLIED

    assert state_owner.disconnect_device(device, FenceReason.DEVICE_DISCONNECTED).status is StateStatus.APPLIED
    first, = state_owner.read_fences(limit=1)
    assert first.stream == touch_stream
    assert scene_owner.apply_upstream_state_fence(first).status is SceneStatus.DUPLICATE
    assert router.cancel_stream_v2(first.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(touch_stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(first.fence_generation).status is StateStatus.APPLIED

    second, = state_owner.read_fences(
        after_generation=first.fence_generation, limit=1,
    )
    assert second.stream == pointer_stream
    assert scene_owner.apply_upstream_state_fence(second).status is SceneStatus.APPLIED
    assert scene_owner.capture_grants == ()

    original_cancel = router.cancel_stream_v2
    attempts = []

    def fail_once(cancellation):
        attempts.append(cancellation)
        if len(attempts) == 1:
            return ReceiptStatus.BACKPRESSURE
        return original_cancel(cancellation)

    monkeypatch.setattr(router, "cancel_stream_v2", fail_once)
    assert router.cancel_stream_v2(second.cancellation) is ReceiptStatus.BACKPRESSURE

    # The first fence is reclaimed, but the second exact obligation remains.
    # SceneOwner has already cleared the pointer binding; Router still owns the
    # admitted stream, so the upstream prefix cannot advance over this failure.
    assert state_owner.acknowledged_fence_generation == first.fence_generation
    assert state_owner.fences == (second,)
    assert router.stats().queued_deliveries == 1
    assert router.stats().captures == 1
    assert router.cancellation_v2(pointer_stream) is None
    assert scene_owner.capture_grants == ()

    # Retry exact facts. SceneOwner is already reconciled; Router accepts and
    # acknowledges the same cancellation, after which the upstream prefix moves.
    assert scene_owner.apply_upstream_state_fence(second).status is SceneStatus.DUPLICATE
    assert router.cancel_stream_v2(second.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(pointer_stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(second.fence_generation).status is StateStatus.APPLIED

    assert attempts == [second.cancellation, second.cancellation]
    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == second.fence_generation
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.cancellation_v2(pointer_stream) is None
    assert scene_owner.capture_grants == ()



def test_fence_batch_reads_are_replayable_and_cannot_skip_undelivered_prefix():
    from runtime.seat_input_state import FenceReason, StateOwnerError

    (adapter, router, scene_owner, projection, pointer_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline(
        include_touch=True,
    )
    assert adapter.route(projection, pointer_receipt).status is AdapterStatus.ROUTED
    pointer_stream = projection.envelope.event.stream

    touch_stream = InputStreamRef(device, "contact-read-cursor", 1)
    touch_begin = event_envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("contact-read-cursor", 30, 30),
        shell=shell, mapping=mapping, scene=scene, stream=touch_stream,
    state_owner=state_owner, )
    assert state_owner.apply_event(touch_begin).status is StateStatus.APPLIED
    assert state_owner.disconnect_device(device, FenceReason.DEVICE_DISCONNECTED).status is StateStatus.APPLIED

    revision = state_owner.revision
    ack_highwater = state_owner.acknowledged_fence_generation
    first, = state_owner.read_fences(limit=1)
    assert first.stream == touch_stream
    assert state_owner.read_fence_generation == first.fence_generation

    # Reads are at-least-once: replaying the same cursor returns the exact
    # same immutable obligation and does not mutate owner state.
    replay, = state_owner.read_fences(after_generation=ack_highwater, limit=1)
    assert replay == first
    assert state_owner.revision == revision
    assert state_owner.acknowledged_fence_generation == ack_highwater
    assert state_owner.fences[0] == first

    # A caller cannot claim a generation that has not actually been delivered.
    with pytest.raises(StateOwnerError):
        state_owner.read_fences(after_generation=first.fence_generation + 1, limit=1)

    second, = state_owner.read_fences(
        after_generation=first.fence_generation, limit=1,
    )
    assert second.stream == pointer_stream
    assert second.fence_generation > first.fence_generation
    assert state_owner.read_fence_generation == second.fence_generation

    # Even after a later batch has been read, an earlier cursor remains
    # replayable until the exact prefix is acknowledged and reclaimed.
    replay_first, = state_owner.read_fences(after_generation=ack_highwater, limit=1)
    assert replay_first == first
    assert state_owner.fences == (first, second)
    assert state_owner.acknowledged_fence_generation == ack_highwater
    assert state_owner.revision == revision
    assert router.stats().queued_deliveries == 1
    assert scene_owner.capture_grants



def test_provider_generation_replacement_fences_every_active_device_stream_in_order():
    from runtime.input_contracts import ReceiptStatus
    from runtime.interaction_scene import SceneStatus

    (adapter, router, scene_owner, projection1, receipt1,
     state_owner, provider1, device1, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(projection1, receipt1).status is AdapterStatus.ROUTED

    device2 = DeviceRef(provider1, "device-2", 1, device1.seat_id)
    assert state_owner.register_device(
        DeviceInputProfile(device2, frozenset({StateModality.POINTER}), "pointer-0"),
        seat,
    ).status is StateStatus.APPLIED
    baseline2 = InputStateResync(
        provider1, device2, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
        (ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),),
    )
    assert state_owner.apply_resync(baseline2).status is StateStatus.APPLIED
    stream2 = InputStreamRef(device2, "second-device-pointer", 1)
    envelope2 = event_envelope(
        provider1, device2, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("pointer-0", 20, 20, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream2,
    state_owner=state_owner, )
    receipt2 = state_owner.apply_event(envelope2)
    assert receipt2.status is StateStatus.APPLIED
    event2 = envelope2.event
    hit2 = scene_owner.hit_test(
        scene, mapping.ref, event2.payload.x, event2.payload.y,
        SpatialModality.POINTER, CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert hit2.outcome is HitTestOutcome.HIT
    descriptor2 = scene_owner.surface_descriptor(scene, hit2.target)
    target_owner2 = OwnerRevisionStamp(
        hit2.target.owner_id, descriptor2.target_owner_generation,
        descriptor2.target_owner_revision,
    )
    decision2 = InputRoutingDecisionV2(
        event2.event_id, event2.sequence, provider1.provider_id, device2.device_id,
        provider1.generation, device2.generation, seat, envelope2.provenance,
        RoutingOutcomeV2.ACCEPTED, hit2.target, "second provider-owned device",
    )
    point2 = SpatialPointEvidence(
        provider1, device2, seat.seat_id, event2.event_id, event2.sequence,
        event2.stamp, mapping.ref, event2.coordinate_space.value,
        event2.payload.x, event2.payload.y,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    projection2 = InputRouterCompatibilityProjection(
        envelope2, decision2, InputRouteSemantic.POINTER_HIT,
        shell, target_owner2, hit2, point2,
    )
    router.connect_device(device2)
    assert adapter.route(projection2, receipt2).status is AdapterStatus.ROUTED
    assert router.stats().captures == 2
    assert len(scene_owner.capture_grants) == 2

    provider2 = ProviderRef(
        provider1.owner_id, provider1.provider_id, provider1.generation + 1,
        InputTrustClass.TEST_PROVIDER,
    )
    replacement_device = DeviceRef(provider2, device1.device_id, 1, device1.seat_id)
    replacement = state_owner.register_device(
        DeviceInputProfile(replacement_device, frozenset({StateModality.POINTER}), "pointer-0"),
        seat,
    )
    assert replacement.status is StateStatus.APPLIED
    fences = state_owner.read_fences(limit=8)
    assert len(fences) == 2
    assert {fence.stream for fence in fences} == {
        projection1.envelope.event.stream, projection2.envelope.event.stream,
    }
    assert tuple(item[0] for item in state_owner.snapshot(seat).device_validity) == (replacement_device,)
    assert state_owner.receipt(device1, projection1.envelope.event.event_id) is None
    assert state_owner.receipt(device2, projection2.envelope.event.event_id) is None

    # Provider replacement removes every old device contribution, but the
    # downstream owners retain their exact obligations until each fence is
    # reconciled and Router cancellation is acknowledged in prefix order.
    for fence in fences:
        assert scene_owner.apply_upstream_state_fence(fence).status in (
            SceneStatus.APPLIED, SceneStatus.DUPLICATE,
        )
        assert router.cancel_stream_v2(fence.cancellation) is ReceiptStatus.ACCEPTED
        assert router.acknowledge_cancellation_v2(fence.stream) is ReceiptStatus.ACCEPTED
        assert state_owner.acknowledge_fences(fence.fence_generation).status is StateStatus.APPLIED

    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == fences[-1].fence_generation
    assert scene_owner.capture_grants == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0



def test_provider_generation_replacement_fence_capacity_failure_is_atomic():
    (adapter, router, scene_owner, pointer_projection, pointer_receipt,
     state_owner, provider1, device1, seat, shell, mapping, scene, _) = pointer_begin_pipeline(
        include_touch=True, state_max_fences=1,
    )
    assert adapter.route(pointer_projection, pointer_receipt).status is AdapterStatus.ROUTED

    touch_stream = InputStreamRef(device1, "provider-replace-capacity-touch", 1)
    touch_envelope = event_envelope(
        provider1, device1, seat, 3, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("provider-replace-capacity-touch", 30, 30),
        shell=shell, mapping=mapping, scene=scene, stream=touch_stream,
    state_owner=state_owner, )
    touch_receipt = state_owner.apply_event(touch_envelope)
    assert touch_receipt.status is StateStatus.APPLIED

    before_revision = state_owner.revision
    before_snapshot = state_owner.snapshot(seat)
    before_pointer_receipt = state_owner.receipt(device1, pointer_projection.envelope.event.event_id)
    before_touch_receipt = state_owner.receipt(device1, touch_envelope.event.event_id)
    before_fence_generation = state_owner.fence_generation
    before_read_highwater = state_owner.read_fence_generation
    before_ack_highwater = state_owner.acknowledged_fence_generation
    before_scene_revision = scene_owner.revision
    before_scene_snapshot = scene_owner.snapshot()
    before_capture = scene_owner.capture_grants
    before_router = router.stats()

    provider2 = ProviderRef(
        provider1.owner_id, provider1.provider_id, provider1.generation + 1,
        InputTrustClass.TEST_PROVIDER,
    )
    replacement_device = DeviceRef(provider2, device1.device_id, 1, device1.seat_id)
    result = state_owner.register_device(
        DeviceInputProfile(replacement_device, frozenset({StateModality.POINTER}), "pointer-0"),
        seat,
    )
    assert result.status is StateStatus.BACKPRESSURE
    assert state_owner.revision == before_revision
    assert state_owner.snapshot(seat) == before_snapshot
    assert state_owner.receipt(device1, pointer_projection.envelope.event.event_id) == before_pointer_receipt
    assert state_owner.receipt(device1, touch_envelope.event.event_id) == before_touch_receipt
    assert state_owner.fences == ()
    assert state_owner.fence_generation == before_fence_generation
    assert state_owner.read_fence_generation == before_read_highwater
    assert state_owner.acknowledged_fence_generation == before_ack_highwater
    assert scene_owner.revision == before_scene_revision
    assert scene_owner.snapshot() == before_scene_snapshot
    assert scene_owner.capture_grants == before_capture
    assert router.stats() == before_router
    assert router.stats().queued_deliveries == 1
    assert router.stats().captures == 1


def test_seat_generation_replacement_fences_all_active_device_streams_in_order():
    (adapter, router, scene_owner, projection1, receipt1,
     state_owner, provider, device1, seat1, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(projection1, receipt1).status is AdapterStatus.ROUTED

    device2 = DeviceRef(provider, "seat-generation-device-2", 1, device1.seat_id)
    assert state_owner.register_device(
        DeviceInputProfile(device2, frozenset({StateModality.POINTER}), "pointer-0"),
        seat1,
    ).status is StateStatus.APPLIED
    baseline2 = InputStateResync(
        provider, device2, seat1, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
        (ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),),
    )
    assert state_owner.apply_resync(baseline2).status is StateStatus.APPLIED
    stream2 = InputStreamRef(device2, "seat-generation-pointer", 1)
    envelope2 = event_envelope(
        provider, device2, seat1, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("pointer-0", 20, 20, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream2,
    state_owner=state_owner, )
    receipt2 = state_owner.apply_event(envelope2)
    assert receipt2.status is StateStatus.APPLIED
    event2 = envelope2.event
    hit2 = scene_owner.hit_test(
        scene, mapping.ref, event2.payload.x, event2.payload.y,
        SpatialModality.POINTER, CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert hit2.outcome is HitTestOutcome.HIT
    descriptor2 = scene_owner.surface_descriptor(scene, hit2.target)
    target_owner2 = OwnerRevisionStamp(
        hit2.target.owner_id, descriptor2.target_owner_generation,
        descriptor2.target_owner_revision,
    )
    decision2 = InputRoutingDecisionV2(
        event2.event_id, event2.sequence, provider.provider_id, device2.device_id,
        provider.generation, device2.generation, seat1, envelope2.provenance,
        RoutingOutcomeV2.ACCEPTED, hit2.target, "second device on replaced seat",
    )
    point2 = SpatialPointEvidence(
        provider, device2, seat1.seat_id, event2.event_id, event2.sequence,
        event2.stamp, mapping.ref, event2.coordinate_space.value,
        event2.payload.x, event2.payload.y,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    projection2 = InputRouterCompatibilityProjection(
        envelope2, decision2, InputRouteSemantic.POINTER_HIT,
        shell, target_owner2, hit2, point2,
    )
    router.connect_device(device2)
    assert adapter.route(projection2, receipt2).status is AdapterStatus.ROUTED
    assert router.stats().captures == 2
    assert len(scene_owner.capture_grants) == 2

    seat2 = SeatRef(seat1.owner_id, seat1.seat_id, seat1.generation + 1)
    replaced = state_owner.replace_seat(seat2)
    assert replaced.status is StateStatus.APPLIED
    before_stale_router = router.stats()
    before_stale_scene_revision = scene_owner.revision
    replay_adapter = SyntheticInputAdapter(
        "seat-replacement-replay", 1, seat_state=state_owner,
        scene=scene_owner, router=router,
    )
    assert replay_adapter.route(projection1, receipt1).status is AdapterStatus.STALE
    assert replay_adapter.route(projection2, receipt2).status is AdapterStatus.STALE
    assert router.stats() == before_stale_router
    assert scene_owner.revision == before_stale_scene_revision

    fences = state_owner.read_fences(limit=8)
    assert len(fences) == 2
    assert tuple(f.stream for f in fences) == (
        projection1.envelope.event.stream, projection2.envelope.event.stream,
    )
    assert all(f.seat == seat1 for f in fences)
    assert state_owner.snapshot(seat2).device_validity == ()
    assert state_owner.receipt(device1, projection1.envelope.event.event_id) is None
    assert state_owner.receipt(device2, projection2.envelope.event.event_id) is None

    for fence in fences:
        assert scene_owner.apply_upstream_state_fence(fence).status in (
            SceneStatus.APPLIED, SceneStatus.DUPLICATE,
        )
        assert router.cancel_stream_v2(fence.cancellation).value == "accepted"
        assert router.acknowledge_cancellation_v2(fence.stream).value == "accepted"
        assert state_owner.acknowledge_fences(fence.fence_generation).status is StateStatus.APPLIED

    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == fences[-1].fence_generation
    assert scene_owner.capture_grants == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0


def test_seat_generation_replacement_fence_capacity_failure_is_atomic():
    (adapter, router, scene_owner, projection1, receipt1,
     state_owner, provider, device1, seat1, shell, mapping, scene, _) = pointer_begin_pipeline(
        state_max_fences=1,
    )
    assert adapter.route(projection1, receipt1).status is AdapterStatus.ROUTED

    device2 = DeviceRef(provider, "seat-capacity-device-2", 1, device1.seat_id)
    assert state_owner.register_device(
        DeviceInputProfile(device2, frozenset({StateModality.POINTER}), "pointer-0"),
        seat1,
    ).status is StateStatus.APPLIED
    baseline2 = InputStateResync(
        provider, device2, seat1, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
        (ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),),
    )
    assert state_owner.apply_resync(baseline2).status is StateStatus.APPLIED
    stream2 = InputStreamRef(device2, "seat-capacity-pointer", 1)
    envelope2 = event_envelope(
        provider, device2, seat1, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("pointer-0", 20, 20, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream2,
    state_owner=state_owner, )
    receipt2 = state_owner.apply_event(envelope2)
    assert receipt2.status is StateStatus.APPLIED
    event2 = envelope2.event
    hit2 = scene_owner.hit_test(
        scene, mapping.ref, event2.payload.x, event2.payload.y,
        SpatialModality.POINTER, CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert hit2.outcome is HitTestOutcome.HIT
    descriptor2 = scene_owner.surface_descriptor(scene, hit2.target)
    target_owner2 = OwnerRevisionStamp(
        hit2.target.owner_id, descriptor2.target_owner_generation,
        descriptor2.target_owner_revision,
    )
    decision2 = InputRoutingDecisionV2(
        event2.event_id, event2.sequence, provider.provider_id, device2.device_id,
        provider.generation, device2.generation, seat1, envelope2.provenance,
        RoutingOutcomeV2.ACCEPTED, hit2.target, "second device on capacity-limited seat",
    )
    point2 = SpatialPointEvidence(
        provider, device2, seat1.seat_id, event2.event_id, event2.sequence,
        event2.stamp, mapping.ref, event2.coordinate_space.value,
        event2.payload.x, event2.payload.y,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    projection2 = InputRouterCompatibilityProjection(
        envelope2, decision2, InputRouteSemantic.POINTER_HIT,
        shell, target_owner2, hit2, point2,
    )
    router.connect_device(device2)
    assert adapter.route(projection2, receipt2).status is AdapterStatus.ROUTED

    before_revision = state_owner.revision
    before_snapshot = state_owner.snapshot(seat1)
    before_receipt1 = state_owner.receipt(device1, projection1.envelope.event.event_id)
    before_receipt2 = state_owner.receipt(device2, envelope2.event.event_id)
    before_fence_generation = state_owner.fence_generation
    before_read = state_owner.read_fence_generation
    before_ack = state_owner.acknowledged_fence_generation
    before_scene_revision = scene_owner.revision
    before_scene_snapshot = scene_owner.snapshot()
    before_grants = scene_owner.capture_grants
    before_router = router.stats()

    seat2 = SeatRef(seat1.owner_id, seat1.seat_id, seat1.generation + 1)
    result = state_owner.replace_seat(seat2)
    assert result.status is StateStatus.BACKPRESSURE
    assert state_owner.revision == before_revision
    assert state_owner.snapshot(seat1) == before_snapshot
    assert state_owner.receipt(device1, projection1.envelope.event.event_id) == before_receipt1
    assert state_owner.receipt(device2, envelope2.event.event_id) == before_receipt2
    assert state_owner.fences == ()
    assert state_owner.fence_generation == before_fence_generation
    assert state_owner.read_fence_generation == before_read
    assert state_owner.acknowledged_fence_generation == before_ack
    assert scene_owner.revision == before_scene_revision
    assert scene_owner.snapshot() == before_scene_snapshot
    assert scene_owner.capture_grants == before_grants
    assert router.stats() == before_router
    assert router.stats().captures == 2


def test_device_generation_replacement_fences_pointer_and_touch_streams_together():
    (adapter, router, scene_owner, pointer_projection, pointer_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline(
        include_touch=True,
    )
    assert adapter.route(pointer_projection, pointer_receipt).status is AdapterStatus.ROUTED

    touch_stream = InputStreamRef(device, "replacement-touch", 1)
    touch_envelope = event_envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("replacement-touch", 25, 25),
        shell=shell, mapping=mapping, scene=scene, stream=touch_stream,
    state_owner=state_owner, )
    touch_receipt = state_owner.apply_event(touch_envelope)
    assert touch_receipt.status is StateStatus.APPLIED
    touch_hit = scene_owner.hit_test(
        scene, mapping.ref, 25, 25, SpatialModality.TOUCH,
        CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert touch_hit.outcome is HitTestOutcome.HIT
    touch_descriptor = scene_owner.surface_descriptor(scene, touch_hit.target)
    touch_target_owner = OwnerRevisionStamp(
        touch_hit.target.owner_id, touch_descriptor.target_owner_generation,
        touch_descriptor.target_owner_revision,
    )
    touch_event = touch_envelope.event
    touch_decision = InputRoutingDecisionV2(
        touch_event.event_id, touch_event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        touch_envelope.provenance, RoutingOutcomeV2.ACCEPTED, touch_hit.target,
        "device replacement touch stream",
    )
    touch_point = SpatialPointEvidence(
        provider, device, seat.seat_id, touch_event.event_id, touch_event.sequence,
        touch_event.stamp, mapping.ref, touch_event.coordinate_space.value,
        touch_event.payload.x, touch_event.payload.y,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    touch_projection = InputRouterCompatibilityProjection(
        touch_envelope, touch_decision, InputRouteSemantic.TOUCH_HIT,
        shell, touch_target_owner, touch_hit, touch_point,
    )
    assert adapter.route(touch_projection, touch_receipt).status is AdapterStatus.ROUTED
    assert router.stats().captures == 1
    assert len(scene_owner.capture_grants) == 1
    assert len(scene_owner.touch_bindings) == 1

    replacement_device = DeviceRef(provider, device.device_id, device.generation + 1, device.seat_id)
    replacement = state_owner.register_device(
        DeviceInputProfile(
            replacement_device, frozenset({StateModality.POINTER, StateModality.TOUCH}),
            "pointer-0",
        ),
        seat,
    )
    assert replacement.status is StateStatus.APPLIED
    fences = state_owner.read_fences(limit=8)
    assert len(fences) == 2
    assert {f.stream for f in fences} == {
        pointer_projection.envelope.event.stream, touch_stream,
    }
    assert {f.reason for f in fences} == {FenceReason.DEVICE_REPLACED}
    assert state_owner.receipt(device, pointer_projection.envelope.event.event_id) is None
    assert state_owner.receipt(device, touch_event.event_id) is None

    before_router = router.stats()
    before_scene_revision = scene_owner.revision
    replay_adapter = SyntheticInputAdapter(
        "device-generation-replay", 1, seat_state=state_owner,
        scene=scene_owner, router=router,
    )
    assert replay_adapter.route(pointer_projection, pointer_receipt).status is AdapterStatus.STALE
    assert replay_adapter.route(touch_projection, touch_receipt).status is AdapterStatus.STALE
    assert router.stats() == before_router
    assert scene_owner.revision == before_scene_revision

    for fence in fences:
        assert scene_owner.apply_upstream_state_fence(fence).status in (
            SceneStatus.APPLIED, SceneStatus.DUPLICATE,
        )
        assert router.cancel_stream_v2(fence.cancellation).value == "accepted"
        assert router.acknowledge_cancellation_v2(fence.stream).value == "accepted"
        assert state_owner.acknowledge_fences(fence.fence_generation).status is StateStatus.APPLIED

    assert state_owner.fences == ()
    assert scene_owner.capture_grants == ()
    assert scene_owner.touch_bindings == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0


def test_device_generation_replacement_capacity_failure_preserves_pointer_and_touch():
    (adapter, router, scene_owner, pointer_projection, pointer_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline(
        include_touch=True, state_max_fences=1,
    )
    assert adapter.route(pointer_projection, pointer_receipt).status is AdapterStatus.ROUTED

    touch_stream = InputStreamRef(device, "device-capacity-touch", 1)
    touch_envelope = event_envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("device-capacity-touch", 25, 25),
        shell=shell, mapping=mapping, scene=scene, stream=touch_stream,
    state_owner=state_owner, )
    touch_receipt = state_owner.apply_event(touch_envelope)
    assert touch_receipt.status is StateStatus.APPLIED
    touch_hit = scene_owner.hit_test(
        scene, mapping.ref, 25, 25, SpatialModality.TOUCH,
        CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert touch_hit.outcome is HitTestOutcome.HIT
    touch_descriptor = scene_owner.surface_descriptor(scene, touch_hit.target)
    touch_target_owner = OwnerRevisionStamp(
        touch_hit.target.owner_id, touch_descriptor.target_owner_generation,
        touch_descriptor.target_owner_revision,
    )
    touch_event = touch_envelope.event
    touch_decision = InputRoutingDecisionV2(
        touch_event.event_id, touch_event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        touch_envelope.provenance, RoutingOutcomeV2.ACCEPTED, touch_hit.target,
        "device replacement capacity touch stream",
    )
    touch_point = SpatialPointEvidence(
        provider, device, seat.seat_id, touch_event.event_id, touch_event.sequence,
        touch_event.stamp, mapping.ref, touch_event.coordinate_space.value,
        touch_event.payload.x, touch_event.payload.y,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    touch_projection = InputRouterCompatibilityProjection(
        touch_envelope, touch_decision, InputRouteSemantic.TOUCH_HIT,
        shell, touch_target_owner, touch_hit, touch_point,
    )
    assert adapter.route(touch_projection, touch_receipt).status is AdapterStatus.ROUTED

    before_revision = state_owner.revision
    before_snapshot = state_owner.snapshot(seat)
    before_pointer_receipt = state_owner.receipt(device, pointer_projection.envelope.event.event_id)
    before_touch_receipt = state_owner.receipt(device, touch_event.event_id)
    before_fence_generation = state_owner.fence_generation
    before_read = state_owner.read_fence_generation
    before_ack = state_owner.acknowledged_fence_generation
    before_scene_revision = scene_owner.revision
    before_scene_snapshot = scene_owner.snapshot()
    before_grants = scene_owner.capture_grants
    before_touch_bindings = scene_owner.touch_bindings
    before_router = router.stats()

    replacement_device = DeviceRef(provider, device.device_id, device.generation + 1, device.seat_id)
    result = state_owner.register_device(
        DeviceInputProfile(
            replacement_device, frozenset({StateModality.POINTER, StateModality.TOUCH}),
            "pointer-0",
        ),
        seat,
    )
    assert result.status is StateStatus.BACKPRESSURE
    assert state_owner.revision == before_revision
    assert state_owner.snapshot(seat) == before_snapshot
    assert state_owner.receipt(device, pointer_projection.envelope.event.event_id) == before_pointer_receipt
    assert state_owner.receipt(device, touch_event.event_id) == before_touch_receipt
    assert state_owner.fences == ()
    assert state_owner.fence_generation == before_fence_generation
    assert state_owner.read_fence_generation == before_read
    assert state_owner.acknowledged_fence_generation == before_ack
    assert scene_owner.revision == before_scene_revision
    assert scene_owner.snapshot() == before_scene_snapshot
    assert scene_owner.capture_grants == before_grants
    assert scene_owner.touch_bindings == before_touch_bindings
    assert router.stats() == before_router
    assert router.stats().live_streams == 2


def test_repeated_device_disconnect_does_not_duplicate_or_mutate_outstanding_fences():
    from runtime.seat_input_state import FenceReason

    (adapter, router, scene_owner, projection, receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
    assert state_owner.disconnect_device(
        device, FenceReason.DEVICE_DISCONNECTED,
    ).status is StateStatus.APPLIED

    fences_before = state_owner.fences
    revision_before = state_owner.revision
    fence_generation_before = state_owner.fence_generation
    read_before = state_owner.read_fence_generation
    ack_before = state_owner.acknowledged_fence_generation
    router_before = router.stats()
    scene_revision_before = scene_owner.revision
    scene_snapshot_before = scene_owner.snapshot()

    repeated = state_owner.disconnect_device(
        device, FenceReason.DEVICE_DISCONNECTED,
    )
    assert repeated.status is StateStatus.STALE
    assert state_owner.revision == revision_before
    assert state_owner.fences == fences_before
    assert state_owner.fence_generation == fence_generation_before
    assert state_owner.read_fence_generation == read_before
    assert state_owner.acknowledged_fence_generation == ack_before
    assert router.stats() == router_before
    assert scene_owner.revision == scene_revision_before
    assert scene_owner.snapshot() == scene_snapshot_before

    replay, = state_owner.read_fences(after_generation=ack_before, limit=1)
    assert replay == fences_before[0]
    assert state_owner.fences == fences_before




def test_provider_replacement_upstream_fences_bypass_scene_local_capacity_and_retry_router_ack(monkeypatch):
    """Upstream replacement fences clear bindings directly; Router ack failure retains the exact prefix."""
    from runtime.input_contracts import ReceiptStatus
    from runtime.interaction_scene import SceneStatus

    (adapter, router, scene_owner, pointer_projection, pointer_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline(
        include_touch=True, scene_limits=SceneLimits(max_fences=1),
    )
    assert adapter.route(pointer_projection, pointer_receipt).status is AdapterStatus.ROUTED
    pointer_stream = pointer_projection.envelope.event.stream

    touch_stream = InputStreamRef(device, "provider-capacity-touch", 1)
    touch_begin = event_envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("provider-capacity-touch", 30, 30),
        shell=shell, mapping=mapping, scene=scene, stream=touch_stream,
    state_owner=state_owner, )
    touch_receipt = state_owner.apply_event(touch_begin)
    assert touch_receipt.status is StateStatus.APPLIED
    touch_hit = scene_owner.hit_test(
        scene, mapping.ref, 30, 30, SpatialModality.TOUCH,
        CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert touch_hit.outcome is HitTestOutcome.HIT
    assert scene_owner.bind_touch_begin(touch_begin, touch_receipt, touch_hit).status.value == "bound"
    assert len(scene_owner.capture_grants) == 1
    assert len(scene_owner.touch_bindings) == 1

    next_provider = ProviderRef(
        provider.owner_id, provider.provider_id, provider.generation + 1,
        InputTrustClass.TEST_PROVIDER,
    )
    replacement_device = DeviceRef(next_provider, device.device_id, 1, device.seat_id)
    replaced = state_owner.register_device(
        DeviceInputProfile(
            replacement_device,
            frozenset({StateModality.POINTER, StateModality.TOUCH}),
            "pointer-0",
        ),
        seat,
    )
    assert replaced.status is StateStatus.APPLIED
    fences = state_owner.read_fences(limit=2)
    assert len(fences) == 2
    assert {fence.stream for fence in fences} == {pointer_stream, touch_stream}
    assert fences[0].fence_generation < fences[1].fence_generation
    assert scene_owner.read_fences() == ()
    assert scene_owner.limits.max_fences == 1

    # Reconcile the first upstream fence. apply_upstream_state_fence removes
    # its exact live binding directly; it does not allocate a SceneOwner-local
    # retirement fence, even though that local ledger is deliberately tiny.
    first, second = fences
    assert scene_owner.apply_upstream_state_fence(first).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(first.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(first.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(first.fence_generation).status is StateStatus.APPLIED
    assert scene_owner.read_fences() == ()

    # Reconcile the second SceneOwner binding and accept its exact Router
    # cancellation, then force only the Router acknowledgement to backpressure.
    assert scene_owner.apply_upstream_state_fence(second).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(second.cancellation) is ReceiptStatus.ACCEPTED
    original_ack = router.acknowledge_cancellation_v2
    attempts = []

    def fail_ack_once(stream):
        attempts.append(stream)
        if len(attempts) == 1:
            return ReceiptStatus.BACKPRESSURE
        return original_ack(stream)

    monkeypatch.setattr(router, "acknowledge_cancellation_v2", fail_ack_once)
    assert router.acknowledge_cancellation_v2(second.stream) is ReceiptStatus.BACKPRESSURE
    assert state_owner.acknowledged_fence_generation == first.fence_generation
    assert state_owner.fences == (second,)
    assert router.cancellation_v2(second.stream) == second.cancellation
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert scene_owner.capture_grants == ()
    assert scene_owner.touch_bindings == ()
    assert scene_owner.read_fences() == ()

    # Retry acknowledgement only, with no changed cancellation or duplicate
    # upstream reclamation. The exact second prefix advances only after ack.
    assert router.acknowledge_cancellation_v2(second.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(second.fence_generation).status is StateStatus.APPLIED
    assert attempts == [second.stream, second.stream]
    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == second.fence_generation
    assert router.cancellation_v2(second.stream) is None
    assert router.stats().live_streams == 0
    assert scene_owner.read_fences() == ()

def test_device_replacement_second_stream_router_backpressure_preserves_fence_prefix(monkeypatch):
    """A DeviceRef replacement's later stream fence cannot pass Router BACKPRESSURE."""
    from runtime.input_contracts import ReceiptStatus

    (adapter, router, scene_owner, pointer_projection, pointer_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline(
        include_touch=True,
    )
    assert adapter.route(pointer_projection, pointer_receipt).status is AdapterStatus.ROUTED

    touch_stream = InputStreamRef(device, "a-replacement-prefix-touch", 1)
    touch_envelope = event_envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("a-replacement-prefix-touch", 25, 25),
        shell=shell, mapping=mapping, scene=scene, stream=touch_stream,
    state_owner=state_owner, )
    touch_receipt = state_owner.apply_event(touch_envelope)
    assert touch_receipt.status is StateStatus.APPLIED
    touch_hit = scene_owner.hit_test(
        scene, mapping.ref, 25, 25, SpatialModality.TOUCH,
        CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert touch_hit.outcome is HitTestOutcome.HIT
    touch_descriptor = scene_owner.surface_descriptor(scene, touch_hit.target)
    touch_target_owner = OwnerRevisionStamp(
        touch_hit.target.owner_id, touch_descriptor.target_owner_generation,
        touch_descriptor.target_owner_revision,
    )
    touch_event = touch_envelope.event
    touch_decision = InputRoutingDecisionV2(
        touch_event.event_id, touch_event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        touch_envelope.provenance, RoutingOutcomeV2.ACCEPTED, touch_hit.target,
        "device replacement prefix touch stream",
    )
    touch_point = SpatialPointEvidence(
        provider, device, seat.seat_id, touch_event.event_id, touch_event.sequence,
        touch_event.stamp, mapping.ref, touch_event.coordinate_space.value,
        touch_event.payload.x, touch_event.payload.y,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    touch_projection = InputRouterCompatibilityProjection(
        touch_envelope, touch_decision, InputRouteSemantic.TOUCH_HIT,
        shell, touch_target_owner, touch_hit, touch_point,
    )
    assert adapter.route(touch_projection, touch_receipt).status is AdapterStatus.ROUTED

    replacement_device = DeviceRef(provider, device.device_id, device.generation + 1, device.seat_id)
    replaced = state_owner.register_device(
        DeviceInputProfile(
            replacement_device, frozenset({StateModality.POINTER, StateModality.TOUCH}),
            "pointer-0",
        ),
        seat,
    )
    assert replaced.status is StateStatus.APPLIED
    first, second = state_owner.read_fences(limit=2)
    assert {first.stream, second.stream} == {
        pointer_projection.envelope.event.stream, touch_stream,
    }
    assert first.fence_generation < second.fence_generation
    assert first.reason.value == FenceReason.DEVICE_REPLACED.value
    assert second.reason.value == FenceReason.DEVICE_REPLACED.value

    # Fully reconcile and reclaim the first exact fence.
    assert scene_owner.apply_upstream_state_fence(first).status in (
        SceneStatus.APPLIED, SceneStatus.DUPLICATE,
    )
    assert router.cancel_stream_v2(first.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(first.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(first.fence_generation).status is StateStatus.APPLIED

    # SceneOwner cleanup for the second fence succeeds, but Router cannot
    # accept its cancellation yet. The first prefix stays reclaimed; the
    # second exact obligation remains upstream and Router still owns its stream.
    assert scene_owner.apply_upstream_state_fence(second).status in (
        SceneStatus.APPLIED, SceneStatus.DUPLICATE,
    )
    original_cancel = router.cancel_stream_v2
    attempts = []

    def fail_once(cancellation):
        attempts.append(cancellation)
        if len(attempts) == 1:
            return ReceiptStatus.BACKPRESSURE
        return original_cancel(cancellation)

    monkeypatch.setattr(router, "cancel_stream_v2", fail_once)
    assert router.cancel_stream_v2(second.cancellation) is ReceiptStatus.BACKPRESSURE
    assert state_owner.acknowledged_fence_generation == first.fence_generation
    assert state_owner.fences == (second,)
    assert router.stats().queued_deliveries == 1
    assert router.stats().captures == 1
    assert router.cancellation_v2(second.stream) is None
    assert scene_owner.capture_grants == ()
    assert scene_owner.touch_bindings == ()

    # Retry the same immutable facts; no resubmission or prefix skipping.
    assert scene_owner.apply_upstream_state_fence(second).status is SceneStatus.DUPLICATE
    assert router.cancel_stream_v2(second.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(second.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(second.fence_generation).status is StateStatus.APPLIED

    assert attempts == [second.cancellation, second.cancellation]
    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == second.fence_generation
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0
    assert router.cancellation_v2(second.stream) is None
    assert scene_owner.capture_grants == ()
    assert scene_owner.touch_bindings == ()

def test_seat_generation_replacement_fences_pointer_and_touch_on_one_device():
    (adapter, router, scene_owner, pointer_projection, pointer_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline(
        include_touch=True,
    )
    assert adapter.route(pointer_projection, pointer_receipt).status is AdapterStatus.ROUTED

    touch_stream = InputStreamRef(device, "seat-replacement-touch", 1)
    touch_envelope = event_envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("seat-replacement-touch", 25, 25),
        shell=shell, mapping=mapping, scene=scene, stream=touch_stream,
    state_owner=state_owner, )
    touch_receipt = state_owner.apply_event(touch_envelope)
    assert touch_receipt.status is StateStatus.APPLIED
    touch_hit = scene_owner.hit_test(
        scene, mapping.ref, 25, 25, SpatialModality.TOUCH,
        CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert touch_hit.outcome is HitTestOutcome.HIT
    touch_descriptor = scene_owner.surface_descriptor(scene, touch_hit.target)
    touch_target_owner = OwnerRevisionStamp(
        touch_hit.target.owner_id, touch_descriptor.target_owner_generation,
        touch_descriptor.target_owner_revision,
    )
    touch_event = touch_envelope.event
    touch_decision = InputRoutingDecisionV2(
        touch_event.event_id, touch_event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        touch_envelope.provenance, RoutingOutcomeV2.ACCEPTED, touch_hit.target,
        "seat replacement touch stream",
    )
    touch_point = SpatialPointEvidence(
        provider, device, seat.seat_id, touch_event.event_id, touch_event.sequence,
        touch_event.stamp, mapping.ref, touch_event.coordinate_space.value,
        touch_event.payload.x, touch_event.payload.y,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    touch_projection = InputRouterCompatibilityProjection(
        touch_envelope, touch_decision, InputRouteSemantic.TOUCH_HIT,
        shell, touch_target_owner, touch_hit, touch_point,
    )
    assert adapter.route(touch_projection, touch_receipt).status is AdapterStatus.ROUTED
    assert router.stats().captures == 1
    assert len(scene_owner.capture_grants) == 1
    assert len(scene_owner.touch_bindings) == 1

    replacement_seat = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    replaced = state_owner.replace_seat(replacement_seat)
    assert replaced.status is StateStatus.APPLIED
    fences = state_owner.read_fences(limit=8)
    assert len(fences) == 2
    assert {f.stream for f in fences} == {
        pointer_projection.envelope.event.stream, touch_stream,
    }
    assert {f.reason for f in fences} == {FenceReason.DEVICE_REPLACED}
    assert all(f.seat == seat for f in fences)
    assert state_owner.snapshot(replacement_seat).device_validity == ()
    assert state_owner.receipt(device, pointer_projection.envelope.event.event_id) is None
    assert state_owner.receipt(device, touch_event.event_id) is None

    before_router = router.stats()
    before_scene_revision = scene_owner.revision
    replay_adapter = SyntheticInputAdapter(
        "seat-generation-mixed-replay", 1, seat_state=state_owner,
        scene=scene_owner, router=router,
    )
    assert replay_adapter.route(pointer_projection, pointer_receipt).status is AdapterStatus.STALE
    assert replay_adapter.route(touch_projection, touch_receipt).status is AdapterStatus.STALE
    assert router.stats() == before_router
    assert scene_owner.revision == before_scene_revision

    for fence in fences:
        assert scene_owner.apply_upstream_state_fence(fence).status in (
            SceneStatus.APPLIED, SceneStatus.DUPLICATE,
        )
        assert router.cancel_stream_v2(fence.cancellation).value == "accepted"
        assert router.acknowledge_cancellation_v2(fence.stream).value == "accepted"
        assert state_owner.acknowledge_fences(fence.fence_generation).status is StateStatus.APPLIED

    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == fences[-1].fence_generation
    assert scene_owner.capture_grants == ()
    assert scene_owner.touch_bindings == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0


def test_device_generation_retry_after_fence_capacity_recovers_same_generation():
    (adapter, router, scene_owner, pointer_projection, pointer_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline(
        include_touch=True, state_max_fences=1,
    )
    assert adapter.route(pointer_projection, pointer_receipt).status is AdapterStatus.ROUTED

    touch_stream = InputStreamRef(device, "capacity-retry-touch", 1)
    touch_begin = event_envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("capacity-retry-touch", 25, 25),
        shell=shell, mapping=mapping, scene=scene, stream=touch_stream,
    state_owner=state_owner, )
    touch_begin_receipt = state_owner.apply_event(touch_begin)
    assert touch_begin_receipt.status is StateStatus.APPLIED
    touch_hit = scene_owner.hit_test(
        scene, mapping.ref, 25, 25, SpatialModality.TOUCH,
        CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    touch_descriptor = scene_owner.surface_descriptor(scene, touch_hit.target)
    touch_owner_stamp = OwnerRevisionStamp(
        touch_hit.target.owner_id, touch_descriptor.target_owner_generation,
        touch_descriptor.target_owner_revision,
    )
    touch_event = touch_begin.event
    touch_decision = InputRoutingDecisionV2(
        touch_event.event_id, touch_event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        touch_begin.provenance, RoutingOutcomeV2.ACCEPTED, touch_hit.target,
        "capacity retry touch begin",
    )
    touch_point = SpatialPointEvidence(
        provider, device, seat.seat_id, touch_event.event_id, touch_event.sequence,
        touch_event.stamp, mapping.ref, touch_event.coordinate_space.value,
        25, 25, OwnerRevisionStamp(
            state_owner.owner_id, state_owner.generation, state_owner.revision,
        ),
    state_owner_instance_id=state_owner.identity.instance_id, )
    touch_projection = InputRouterCompatibilityProjection(
        touch_begin, touch_decision, InputRouteSemantic.TOUCH_HIT,
        shell, touch_owner_stamp, touch_hit, touch_point,
    )
    assert adapter.route(touch_projection, touch_begin_receipt).status is AdapterStatus.ROUTED
    assert len(scene_owner.capture_grants) == 1
    assert len(scene_owner.touch_bindings) == 1

    replacement_device = DeviceRef(
        provider, device.device_id, device.generation + 1, device.seat_id,
    )
    replacement_profile = DeviceInputProfile(
        replacement_device,
        frozenset({StateModality.POINTER, StateModality.TOUCH}),
        "pointer-0",
    )
    before_revision = state_owner.revision
    before_snapshot = state_owner.snapshot(seat)
    before_fences = state_owner.fences
    before_router = router.stats()
    before_scene_revision = scene_owner.revision
    before_scene_snapshot = scene_owner.snapshot()

    blocked = state_owner.register_device(replacement_profile, seat)
    assert blocked.status is StateStatus.BACKPRESSURE
    assert state_owner.revision == before_revision
    assert state_owner.snapshot(seat) == before_snapshot
    assert state_owner.fences == before_fences == ()
    assert router.stats() == before_router
    assert scene_owner.revision == before_scene_revision
    assert scene_owner.snapshot() == before_scene_snapshot
    assert len(scene_owner.capture_grants) == 1
    assert len(scene_owner.touch_bindings) == 1

    touch_end = event_envelope(
        provider, device, seat, 4, InputKind.TOUCH, InputPhase.END,
        TouchPayload("capacity-retry-touch", 25, 25),
        shell=shell, mapping=mapping, scene=scene, stream=touch_stream,
    state_owner=state_owner, )
    touch_end_receipt = state_owner.apply_event(touch_end)
    assert touch_end_receipt.status is StateStatus.APPLIED
    end_hit = scene_owner.preview_touch_binding(touch_end, touch_end_receipt)
    end_descriptor = scene_owner.surface_descriptor(scene, end_hit.target)
    end_owner_stamp = OwnerRevisionStamp(
        end_hit.target.owner_id, end_descriptor.target_owner_generation,
        end_descriptor.target_owner_revision,
    )
    end_event = touch_end.event
    end_decision = InputRoutingDecisionV2(
        end_event.event_id, end_event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        touch_end.provenance, RoutingOutcomeV2.ACCEPTED, end_hit.target,
        "capacity retry touch end",
    )
    end_point = SpatialPointEvidence(
        provider, device, seat.seat_id, end_event.event_id, end_event.sequence,
        end_event.stamp, mapping.ref, end_event.coordinate_space.value,
        25, 25, OwnerRevisionStamp(
            state_owner.owner_id, state_owner.generation, state_owner.revision,
        ),
    state_owner_instance_id=state_owner.identity.instance_id, )
    end_projection = InputRouterCompatibilityProjection(
        touch_end, end_decision, InputRouteSemantic.TOUCH_HIT,
        shell, end_owner_stamp, end_hit, end_point,
    )
    assert adapter.route(end_projection, touch_end_receipt).status is AdapterStatus.ROUTED
    assert scene_owner.touch_bindings == ()
    assert router.stats().live_streams == 1

    retried = state_owner.register_device(replacement_profile, seat)
    assert retried.status is StateStatus.APPLIED
    fences = state_owner.read_fences(limit=1)
    assert len(fences) == 1
    assert fences[0].stream == pointer_projection.envelope.event.stream
    assert fences[0].seat == seat
    assert fences[0].reason.value == "device_replaced"
    replacement_snapshot = state_owner.snapshot(seat)
    assert {entry[0] for entry in replacement_snapshot.device_validity} == {replacement_device}
    assert all(entry[2].value == "unknown" for entry in replacement_snapshot.device_validity)
    assert state_owner.receipt(device, pointer_projection.envelope.event.event_id) is None
    assert router.stats().live_streams == 1

    fence = fences[0]
    before_fence_router = router.stats()
    assert scene_owner.apply_upstream_state_fence(fence).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(fence.cancellation).value == "accepted"
    assert router.acknowledge_cancellation_v2(fence.stream).value == "accepted"
    assert state_owner.acknowledge_fences(fence.fence_generation).status is StateStatus.APPLIED
    assert state_owner.fences == ()
    assert scene_owner.capture_grants == ()
    assert router.stats().queued_deliveries == before_fence_router.queued_deliveries - 1
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0


def test_seat_generation_retry_after_fence_capacity_recovers_same_generation():
    (adapter, router, scene_owner, pointer_projection, pointer_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline(
        include_touch=True, state_max_fences=1,
    )
    assert adapter.route(pointer_projection, pointer_receipt).status is AdapterStatus.ROUTED

    touch_stream = InputStreamRef(device, "seat-capacity-retry-touch", 1)
    touch_begin = event_envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("seat-capacity-retry-touch", 25, 25),
        shell=shell, mapping=mapping, scene=scene, stream=touch_stream,
    state_owner=state_owner, )
    touch_begin_receipt = state_owner.apply_event(touch_begin)
    assert touch_begin_receipt.status is StateStatus.APPLIED
    touch_hit = scene_owner.hit_test(
        scene, mapping.ref, 25, 25, SpatialModality.TOUCH,
        CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    touch_descriptor = scene_owner.surface_descriptor(scene, touch_hit.target)
    touch_owner_stamp = OwnerRevisionStamp(
        touch_hit.target.owner_id, touch_descriptor.target_owner_generation,
        touch_descriptor.target_owner_revision,
    )
    touch_event = touch_begin.event
    touch_decision = InputRoutingDecisionV2(
        touch_event.event_id, touch_event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        touch_begin.provenance, RoutingOutcomeV2.ACCEPTED, touch_hit.target,
        "seat generation retry touch begin",
    )
    touch_point = SpatialPointEvidence(
        provider, device, seat.seat_id, touch_event.event_id, touch_event.sequence,
        touch_event.stamp, mapping.ref, touch_event.coordinate_space.value,
        25, 25, OwnerRevisionStamp(
            state_owner.owner_id, state_owner.generation, state_owner.revision,
        ),
    state_owner_instance_id=state_owner.identity.instance_id, )
    touch_projection = InputRouterCompatibilityProjection(
        touch_begin, touch_decision, InputRouteSemantic.TOUCH_HIT,
        shell, touch_owner_stamp, touch_hit, touch_point,
    )
    assert adapter.route(touch_projection, touch_begin_receipt).status is AdapterStatus.ROUTED

    replacement_seat = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    before_revision = state_owner.revision
    before_snapshot = state_owner.snapshot(seat)
    before_router = router.stats()
    before_scene = scene_owner.snapshot()
    before_scene_revision = scene_owner.revision
    blocked = state_owner.replace_seat(replacement_seat)
    assert blocked.status is StateStatus.BACKPRESSURE
    assert state_owner.revision == before_revision
    assert state_owner.snapshot(seat) == before_snapshot
    assert state_owner.fences == ()
    assert router.stats() == before_router
    assert scene_owner.snapshot() == before_scene
    assert scene_owner.revision == before_scene_revision
    assert len(scene_owner.capture_grants) == 1
    assert len(scene_owner.touch_bindings) == 1

    touch_end = event_envelope(
        provider, device, seat, 4, InputKind.TOUCH, InputPhase.END,
        TouchPayload("seat-capacity-retry-touch", 25, 25),
        shell=shell, mapping=mapping, scene=scene, stream=touch_stream,
    state_owner=state_owner, )
    touch_end_receipt = state_owner.apply_event(touch_end)
    assert touch_end_receipt.status is StateStatus.APPLIED
    end_hit = scene_owner.preview_touch_binding(touch_end, touch_end_receipt)
    end_descriptor = scene_owner.surface_descriptor(scene, end_hit.target)
    end_owner_stamp = OwnerRevisionStamp(
        end_hit.target.owner_id, end_descriptor.target_owner_generation,
        end_descriptor.target_owner_revision,
    )
    end_event = touch_end.event
    end_decision = InputRoutingDecisionV2(
        end_event.event_id, end_event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        touch_end.provenance, RoutingOutcomeV2.ACCEPTED, end_hit.target,
        "seat generation retry touch end",
    )
    end_point = SpatialPointEvidence(
        provider, device, seat.seat_id, end_event.event_id, end_event.sequence,
        end_event.stamp, mapping.ref, end_event.coordinate_space.value,
        25, 25, OwnerRevisionStamp(
            state_owner.owner_id, state_owner.generation, state_owner.revision,
        ),
    state_owner_instance_id=state_owner.identity.instance_id, )
    end_projection = InputRouterCompatibilityProjection(
        touch_end, end_decision, InputRouteSemantic.TOUCH_HIT,
        shell, end_owner_stamp, end_hit, end_point,
    )
    assert adapter.route(end_projection, touch_end_receipt).status is AdapterStatus.ROUTED
    assert scene_owner.touch_bindings == ()
    assert router.stats().live_streams == 1

    retried = state_owner.replace_seat(replacement_seat)
    assert retried.status is StateStatus.APPLIED
    fences = state_owner.read_fences(limit=1)
    assert len(fences) == 1
    fence = fences[0]
    assert fence.seat == seat
    assert fence.stream == pointer_projection.envelope.event.stream
    assert fence.reason.value == "device_replaced"
    assert state_owner.snapshot(replacement_seat).device_validity == ()
    assert state_owner.receipt(device, pointer_projection.envelope.event.event_id) is None

    before_fence_queue = router.stats().queued_deliveries
    assert scene_owner.apply_upstream_state_fence(fence).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(fence.cancellation).value == "accepted"
    assert router.acknowledge_cancellation_v2(fence.stream).value == "accepted"
    assert state_owner.acknowledge_fences(fence.fence_generation).status is StateStatus.APPLIED
    assert state_owner.fences == ()
    assert scene_owner.capture_grants == ()
    assert router.stats().queued_deliveries == before_fence_queue - 1
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0


def test_provider_generation_retry_after_fence_capacity_recovers_same_generation():
    (adapter, router, scene_owner, pointer_projection, pointer_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline(
        include_touch=True, state_max_fences=1,
    )
    assert adapter.route(pointer_projection, pointer_receipt).status is AdapterStatus.ROUTED

    touch_stream = InputStreamRef(device, "capacity-retry-touch", 1)
    touch_begin = event_envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("capacity-retry-touch", 25, 25),
        shell=shell, mapping=mapping, scene=scene, stream=touch_stream,
    state_owner=state_owner, )
    touch_begin_receipt = state_owner.apply_event(touch_begin)
    assert touch_begin_receipt.status is StateStatus.APPLIED
    touch_hit = scene_owner.hit_test(
        scene, mapping.ref, 25, 25, SpatialModality.TOUCH,
        CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    touch_descriptor = scene_owner.surface_descriptor(scene, touch_hit.target)
    touch_owner_stamp = OwnerRevisionStamp(
        touch_hit.target.owner_id, touch_descriptor.target_owner_generation,
        touch_descriptor.target_owner_revision,
    )
    touch_event = touch_begin.event
    touch_decision = InputRoutingDecisionV2(
        touch_event.event_id, touch_event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        touch_begin.provenance, RoutingOutcomeV2.ACCEPTED, touch_hit.target,
        "capacity retry touch begin",
    )
    touch_point = SpatialPointEvidence(
        provider, device, seat.seat_id, touch_event.event_id, touch_event.sequence,
        touch_event.stamp, mapping.ref, touch_event.coordinate_space.value,
        25, 25, OwnerRevisionStamp(
            state_owner.owner_id, state_owner.generation, state_owner.revision,
        ),
    state_owner_instance_id=state_owner.identity.instance_id, )
    touch_projection = InputRouterCompatibilityProjection(
        touch_begin, touch_decision, InputRouteSemantic.TOUCH_HIT,
        shell, touch_owner_stamp, touch_hit, touch_point,
    )
    assert adapter.route(touch_projection, touch_begin_receipt).status is AdapterStatus.ROUTED
    assert len(scene_owner.capture_grants) == 1
    assert len(scene_owner.touch_bindings) == 1

    replacement_provider = ProviderRef(
        provider.owner_id, provider.provider_id, provider.generation + 1,
        InputTrustClass.TEST_PROVIDER,
    )
    replacement_device = DeviceRef(
        replacement_provider, device.device_id, 1, device.seat_id,
    )
    replacement_profile = DeviceInputProfile(
        replacement_device,
        frozenset({StateModality.POINTER, StateModality.TOUCH}),
        "pointer-0",
    )
    before_revision = state_owner.revision
    before_snapshot = state_owner.snapshot(seat)
    before_fences = state_owner.fences
    before_router = router.stats()
    before_scene_revision = scene_owner.revision
    before_scene_snapshot = scene_owner.snapshot()

    blocked = state_owner.register_device(replacement_profile, seat)
    assert blocked.status is StateStatus.BACKPRESSURE
    assert state_owner.revision == before_revision
    assert state_owner.snapshot(seat) == before_snapshot
    assert state_owner.fences == before_fences == ()
    assert router.stats() == before_router
    assert scene_owner.revision == before_scene_revision
    assert scene_owner.snapshot() == before_scene_snapshot
    assert len(scene_owner.capture_grants) == 1
    assert len(scene_owner.touch_bindings) == 1

    touch_end = event_envelope(
        provider, device, seat, 4, InputKind.TOUCH, InputPhase.END,
        TouchPayload("capacity-retry-touch", 25, 25),
        shell=shell, mapping=mapping, scene=scene, stream=touch_stream,
    state_owner=state_owner, )
    touch_end_receipt = state_owner.apply_event(touch_end)
    assert touch_end_receipt.status is StateStatus.APPLIED
    end_hit = scene_owner.preview_touch_binding(touch_end, touch_end_receipt)
    end_descriptor = scene_owner.surface_descriptor(scene, end_hit.target)
    end_owner_stamp = OwnerRevisionStamp(
        end_hit.target.owner_id, end_descriptor.target_owner_generation,
        end_descriptor.target_owner_revision,
    )
    end_event = touch_end.event
    end_decision = InputRoutingDecisionV2(
        end_event.event_id, end_event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        touch_end.provenance, RoutingOutcomeV2.ACCEPTED, end_hit.target,
        "capacity retry touch end",
    )
    end_point = SpatialPointEvidence(
        provider, device, seat.seat_id, end_event.event_id, end_event.sequence,
        end_event.stamp, mapping.ref, end_event.coordinate_space.value,
        25, 25, OwnerRevisionStamp(
            state_owner.owner_id, state_owner.generation, state_owner.revision,
        ),
    state_owner_instance_id=state_owner.identity.instance_id, )
    end_projection = InputRouterCompatibilityProjection(
        touch_end, end_decision, InputRouteSemantic.TOUCH_HIT,
        shell, end_owner_stamp, end_hit, end_point,
    )
    assert adapter.route(end_projection, touch_end_receipt).status is AdapterStatus.ROUTED
    assert scene_owner.touch_bindings == ()
    assert router.stats().live_streams == 1

    retried = state_owner.register_device(replacement_profile, seat)
    assert retried.status is StateStatus.APPLIED
    fences = state_owner.read_fences(limit=1)
    assert len(fences) == 1
    assert fences[0].stream == pointer_projection.envelope.event.stream
    assert fences[0].seat == seat
    assert fences[0].reason.value == "device_replaced"
    replacement_snapshot = state_owner.snapshot(seat)
    assert {entry[0] for entry in replacement_snapshot.device_validity} == {replacement_device}
    assert all(entry[2].value == "unknown" for entry in replacement_snapshot.device_validity)
    assert state_owner.receipt(device, pointer_projection.envelope.event.event_id) is None
    assert router.stats().live_streams == 1

    fence = fences[0]
    before_fence_router = router.stats()
    assert scene_owner.apply_upstream_state_fence(fence).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(fence.cancellation).value == "accepted"
    assert router.acknowledge_cancellation_v2(fence.stream).value == "accepted"
    assert state_owner.acknowledge_fences(fence.fence_generation).status is StateStatus.APPLIED
    assert state_owner.fences == ()
    assert scene_owner.capture_grants == ()
    assert router.stats().queued_deliveries == before_fence_router.queued_deliveries - 1
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0


def test_provider_generation_replacement_preserves_other_provider_on_same_seat():
    from runtime.input_contracts import ReceiptStatus
    from runtime.interaction_scene import SceneStatus

    (adapter, router, scene_owner, projection1, receipt1,
     state_owner, provider1, device1, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(projection1, receipt1).status is AdapterStatus.ROUTED

    # A second, independent provider contributes another live pointer stream
    # to the same SeatRef. Replacing provider1 must not revoke provider2.
    provider2 = ProviderRef(
        "provider-owner", "independent-provider", 1, InputTrustClass.TEST_PROVIDER,
    )
    device2 = DeviceRef(provider2, "independent-device", 1, device1.seat_id)
    assert state_owner.register_device(
        DeviceInputProfile(device2, frozenset({StateModality.POINTER}), "pointer-0"),
        seat,
    ).status is StateStatus.APPLIED
    baseline2 = InputStateResync(
        provider2, device2, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
        (ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),),
    )
    assert state_owner.apply_resync(baseline2).status is StateStatus.APPLIED
    stream2 = InputStreamRef(device2, "independent-provider-pointer", 1)
    envelope2 = event_envelope(
        provider2, device2, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("pointer-0", 30, 30, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream2,
    state_owner=state_owner, )
    receipt2 = state_owner.apply_event(envelope2)
    assert receipt2.status is StateStatus.APPLIED
    event2 = envelope2.event
    hit2 = scene_owner.hit_test(
        scene, mapping.ref, event2.payload.x, event2.payload.y,
        SpatialModality.POINTER, CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert hit2.outcome is HitTestOutcome.HIT
    descriptor2 = scene_owner.surface_descriptor(scene, hit2.target)
    target_owner2 = OwnerRevisionStamp(
        hit2.target.owner_id, descriptor2.target_owner_generation,
        descriptor2.target_owner_revision,
    )
    decision2 = InputRoutingDecisionV2(
        event2.event_id, event2.sequence, provider2.provider_id, device2.device_id,
        provider2.generation, device2.generation, seat, envelope2.provenance,
        RoutingOutcomeV2.ACCEPTED, hit2.target, "independent provider stream",
    )
    point2 = SpatialPointEvidence(
        provider2, device2, seat.seat_id, event2.event_id, event2.sequence,
        event2.stamp, mapping.ref, event2.coordinate_space.value,
        event2.payload.x, event2.payload.y,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    projection2 = InputRouterCompatibilityProjection(
        envelope2, decision2, InputRouteSemantic.POINTER_HIT,
        shell, target_owner2, hit2, point2,
    )
    router.register_provider(provider2)
    router.connect_device(device2)
    assert adapter.route(projection2, receipt2).status is AdapterStatus.ROUTED
    assert router.stats().captures == 2
    assert len(scene_owner.capture_grants) == 2

    replacement_provider = ProviderRef(
        provider1.owner_id, provider1.provider_id, provider1.generation + 1,
        InputTrustClass.TEST_PROVIDER,
    )
    replacement_device = DeviceRef(
        replacement_provider, device1.device_id, 1, device1.seat_id,
    )
    assert state_owner.register_device(
        DeviceInputProfile(
            replacement_device, frozenset({StateModality.POINTER}), "pointer-0",
        ),
        seat,
    ).status is StateStatus.APPLIED

    fences = state_owner.read_fences(limit=8)
    assert len(fences) == 1
    assert fences[0].stream == projection1.envelope.event.stream
    snapshot = state_owner.snapshot(seat)
    active_devices = {item[0] for item in snapshot.device_validity}
    assert active_devices == {replacement_device, device2}
    assert state_owner.receipt(device1, projection1.envelope.event.event_id) is None
    assert state_owner.receipt(device2, envelope2.event.event_id) == receipt2

    # Only provider1's old stream is fenced. Provider2's receipt, capture,
    # queued delivery and live Router stream remain untouched.
    assert scene_owner.apply_upstream_state_fence(fences[0]).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(fences[0].cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(fences[0].stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(fences[0].fence_generation).status is StateStatus.APPLIED
    assert scene_owner.capture_grants == (
        next(grant for grant in scene_owner.capture_grants if grant.stream == stream2),
    )
    assert router.stats().queued_deliveries == 1
    assert router.stats().captures == 1
    assert router.stats().live_streams == 1
    assert router.cancellation_v2(stream2) is None
    assert state_owner.fences == ()


def test_seat_generation_replacement_preserves_other_seat_on_same_owner():
    from runtime.input_contracts import ReceiptStatus
    from runtime.interaction_scene import SceneStatus

    (adapter, router, scene_owner, projection1, receipt1,
     state_owner, provider, device1, seat1, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(projection1, receipt1).status is AdapterStatus.ROUTED

    # The same SeatInputStateOwner can host another SeatRef identity. A
    # generation advance for seat-0 must not revoke seat-1's live stream.
    seat2 = SeatRef(seat1.owner_id, "seat-1", 1)
    device2 = DeviceRef(provider, "device-on-seat-1", 1, seat2.seat_id)
    assert state_owner.register_device(
        DeviceInputProfile(device2, frozenset({StateModality.POINTER}), "pointer-0"),
        seat2,
    ).status is StateStatus.APPLIED
    baseline2 = InputStateResync(
        provider, device2, seat2, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
        (ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),),
    )
    assert state_owner.apply_resync(baseline2).status is StateStatus.APPLIED
    stream2 = InputStreamRef(device2, "second-seat-pointer", 1)
    envelope2 = event_envelope(
        provider, device2, seat2, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("pointer-0", 30, 30, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream2,
    state_owner=state_owner, )
    receipt2 = state_owner.apply_event(envelope2)
    assert receipt2.status is StateStatus.APPLIED
    event2 = envelope2.event
    hit2 = scene_owner.hit_test(
        scene, mapping.ref, event2.payload.x, event2.payload.y,
        SpatialModality.POINTER, CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert hit2.outcome is HitTestOutcome.HIT
    descriptor2 = scene_owner.surface_descriptor(scene, hit2.target)
    target_owner2 = OwnerRevisionStamp(
        hit2.target.owner_id, descriptor2.target_owner_generation,
        descriptor2.target_owner_revision,
    )
    decision2 = InputRoutingDecisionV2(
        event2.event_id, event2.sequence, provider.provider_id, device2.device_id,
        provider.generation, device2.generation, seat2, envelope2.provenance,
        RoutingOutcomeV2.ACCEPTED, hit2.target, "second seat pointer stream",
    )
    point2 = SpatialPointEvidence(
        provider, device2, seat2.seat_id, event2.event_id, event2.sequence,
        event2.stamp, mapping.ref, event2.coordinate_space.value,
        event2.payload.x, event2.payload.y,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    projection2 = InputRouterCompatibilityProjection(
        envelope2, decision2, InputRouteSemantic.POINTER_HIT,
        shell, target_owner2, hit2, point2,
    )
    router.connect_device(device2)
    assert adapter.route(projection2, receipt2).status is AdapterStatus.ROUTED
    assert router.stats().captures == 2

    replacement_seat = SeatRef(seat1.owner_id, seat1.seat_id, seat1.generation + 1)
    assert state_owner.replace_seat(replacement_seat).status is StateStatus.APPLIED
    fences = state_owner.read_fences(limit=8)
    assert len(fences) == 1
    assert fences[0].stream == projection1.envelope.event.stream
    assert state_owner.snapshot(replacement_seat).device_validity == ()
    assert state_owner.snapshot(seat2).device_validity[0][0] == device2
    assert state_owner.receipt(device1, projection1.envelope.event.event_id) is None
    assert state_owner.receipt(device2, envelope2.event.event_id) == receipt2

    assert scene_owner.apply_upstream_state_fence(fences[0]).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(fences[0].cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(fences[0].stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(fences[0].fence_generation).status is StateStatus.APPLIED
    assert tuple(grant.stream for grant in scene_owner.capture_grants) == (stream2,)
    assert router.stats().queued_deliveries == 1
    assert router.stats().captures == 1
    assert router.stats().live_streams == 1
    assert router.cancellation_v2(stream2) is None


def test_device_generation_replacement_preserves_sibling_device_on_same_provider():
    from runtime.input_contracts import ReceiptStatus
    from runtime.interaction_scene import SceneStatus

    (adapter, router, scene_owner, projection1, receipt1,
     state_owner, provider, device1, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(projection1, receipt1).status is AdapterStatus.ROUTED

    device2 = DeviceRef(provider, "sibling-device", 1, device1.seat_id)
    assert state_owner.register_device(
        DeviceInputProfile(device2, frozenset({StateModality.POINTER}), "pointer-0"),
        seat,
    ).status is StateStatus.APPLIED
    baseline2 = InputStateResync(
        provider, device2, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
        (ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),),
    )
    assert state_owner.apply_resync(baseline2).status is StateStatus.APPLIED
    stream2 = InputStreamRef(device2, "sibling-device-pointer", 1)
    envelope2 = event_envelope(
        provider, device2, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("pointer-0", 30, 30, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream2,
    state_owner=state_owner, )
    receipt2 = state_owner.apply_event(envelope2)
    assert receipt2.status is StateStatus.APPLIED
    event2 = envelope2.event
    hit2 = scene_owner.hit_test(
        scene, mapping.ref, event2.payload.x, event2.payload.y,
        SpatialModality.POINTER, CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert hit2.outcome is HitTestOutcome.HIT
    descriptor2 = scene_owner.surface_descriptor(scene, hit2.target)
    target_owner2 = OwnerRevisionStamp(
        hit2.target.owner_id, descriptor2.target_owner_generation,
        descriptor2.target_owner_revision,
    )
    decision2 = InputRoutingDecisionV2(
        event2.event_id, event2.sequence, provider.provider_id, device2.device_id,
        provider.generation, device2.generation, seat, envelope2.provenance,
        RoutingOutcomeV2.ACCEPTED, hit2.target, "sibling device pointer stream",
    )
    point2 = SpatialPointEvidence(
        provider, device2, seat.seat_id, event2.event_id, event2.sequence,
        event2.stamp, mapping.ref, event2.coordinate_space.value,
        event2.payload.x, event2.payload.y,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    projection2 = InputRouterCompatibilityProjection(
        envelope2, decision2, InputRouteSemantic.POINTER_HIT,
        shell, target_owner2, hit2, point2,
    )
    router.connect_device(device2)
    assert adapter.route(projection2, receipt2).status is AdapterStatus.ROUTED
    assert router.stats().captures == 2

    replacement_device = DeviceRef(
        provider, device1.device_id, device1.generation + 1, device1.seat_id,
    )
    assert state_owner.register_device(
        DeviceInputProfile(
            replacement_device, frozenset({StateModality.POINTER}), "pointer-0",
        ),
        seat,
    ).status is StateStatus.APPLIED
    fences = state_owner.read_fences(limit=8)
    assert len(fences) == 1
    assert fences[0].stream == projection1.envelope.event.stream
    active_devices = {item[0] for item in state_owner.snapshot(seat).device_validity}
    assert active_devices == {replacement_device, device2}
    assert state_owner.receipt(device1, projection1.envelope.event.event_id) is None
    assert state_owner.receipt(device2, envelope2.event.event_id) == receipt2

    assert scene_owner.apply_upstream_state_fence(fences[0]).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(fences[0].cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(fences[0].stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(fences[0].fence_generation).status is StateStatus.APPLIED
    assert tuple(grant.stream for grant in scene_owner.capture_grants) == (stream2,)
    assert router.stats().queued_deliveries == 1
    assert router.stats().captures == 1
    assert router.stats().live_streams == 1
    assert router.cancellation_v2(stream2) is None


def test_seat_revocation_between_adapter_receipt_check_and_router_admission_is_blocked_by_reservation(monkeypatch):
    from runtime.input_contracts import ReceiptStatus
    from runtime.interaction_scene import SceneStatus

    (adapter, router, scene_owner, projection, receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    original_accept = router.accept
    replacement = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    replacement_results = []

    def revoke_then_accept(event, decision):
        replacement_results.append(state_owner.replace_seat(replacement))
        return original_accept(event, decision)

    monkeypatch.setattr(router, "accept", revoke_then_accept)
    result = adapter.route(projection, receipt)

    # Seat replacement is rejected while the exact event transaction owns
    # its reservation; the already-validated event commits without revocation.
    assert replacement_results[0].status is StateStatus.BACKPRESSURE
    assert state_owner.receipt(device, projection.envelope.event.event_id) == receipt
    assert result.status is AdapterStatus.ROUTED
    assert state_owner.replace_seat(replacement).status is StateStatus.APPLIED
    assert state_owner.receipt(device, projection.envelope.event.event_id) is None
    assert router.stats().queued_deliveries == 1
    assert router.stats().captures == 1
    assert len(scene_owner.capture_grants) == 1

    fences = state_owner.read_fences(limit=4)
    assert len(fences) == 1
    assert fences[0].stream == projection.envelope.event.stream
    assert scene_owner.apply_upstream_state_fence(fences[0]).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(fences[0].cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(fences[0].stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(fences[0].fence_generation).status is StateStatus.APPLIED
    assert scene_owner.capture_grants == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0



def test_device_generation_revocation_between_adapter_receipt_check_and_router_admission_is_blocked_by_reservation():
    (adapter, router, scene_owner, projection, receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    replacement = DeviceRef(provider, device.device_id, device.generation + 1, device.seat_id)
    outcomes = []
    original_accept = router.accept
    def attempt_replacement(event, decision):
        outcomes.append(state_owner.register_device(
            DeviceInputProfile(replacement, frozenset({StateModality.POINTER}), "pointer-0"), seat))
        return original_accept(event, decision)
    router.accept = attempt_replacement
    result = adapter.route(projection, receipt)
    assert outcomes[0].status is StateStatus.BACKPRESSURE
    assert state_owner.receipt(device, projection.envelope.event.event_id) == receipt
    assert result.status is AdapterStatus.ROUTED
    assert router.stats().queued_deliveries == 1
    assert state_owner.register_device(
        DeviceInputProfile(replacement, frozenset({StateModality.POINTER}), "pointer-0"), seat,
    ).status is StateStatus.APPLIED
    assert len(state_owner.read_fences(limit=4)) == 1


def test_provider_generation_revocation_between_adapter_receipt_check_and_router_admission_is_blocked_by_reservation():
    (adapter, router, scene_owner, projection, receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    replacement_provider = ProviderRef(
        provider.owner_id, provider.provider_id, provider.generation + 1, provider.trust)
    replacement_device = DeviceRef(replacement_provider, device.device_id, 1, device.seat_id)
    outcomes = []
    original_accept = router.accept
    def attempt_replacement(event, decision):
        outcomes.append(state_owner.register_device(
            DeviceInputProfile(replacement_device, frozenset({StateModality.POINTER}), "pointer-0"), seat))
        return original_accept(event, decision)
    router.accept = attempt_replacement
    result = adapter.route(projection, receipt)
    assert outcomes[0].status is StateStatus.BACKPRESSURE
    assert state_owner.receipt(device, projection.envelope.event.event_id) == receipt
    assert result.status is AdapterStatus.ROUTED
    assert router.stats().queued_deliveries == 1
    assert state_owner.register_device(
        DeviceInputProfile(replacement_device, frozenset({StateModality.POINTER}), "pointer-0"), seat,
    ).status is StateStatus.APPLIED
    assert len(state_owner.read_fences(limit=4)) == 1


def test_stream_generation_replacement_between_adapter_receipt_check_and_router_admission_is_blocked_by_reservation():
    (adapter, router, scene_owner, old_projection, old_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    old_stream = old_projection.envelope.event.stream
    end = event_envelope(
        provider, device, seat, 3, InputKind.POINTER, InputPhase.END,
        PointerPayload("pointer-0", 20, 20, ()),
        shell=shell, mapping=mapping, scene=scene, stream=old_stream, state_owner=state_owner)
    new_stream = InputStreamRef(device, old_stream.stream_id, old_stream.generation + 1)
    begin_new = event_envelope(
        provider, device, seat, 4, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("pointer-0", 22, 22, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=new_stream, state_owner=state_owner)
    outcomes = []
    original_accept = router.accept
    def attempt_transition(event, decision):
        outcomes.extend((state_owner.apply_event(end), state_owner.apply_event(begin_new)))
        return original_accept(event, decision)
    router.accept = attempt_transition
    result = adapter.route(old_projection, old_receipt)
    assert tuple(item.status for item in outcomes) == (
        StateStatus.BACKPRESSURE, StateStatus.BACKPRESSURE)
    assert state_owner.receipt(device, old_projection.envelope.event.event_id) == old_receipt
    assert result.status is AdapterStatus.ROUTED
    assert state_owner.apply_event(end).status is StateStatus.APPLIED
    assert state_owner.apply_event(begin_new).status is StateStatus.APPLIED
    assert state_owner.inspect_stream_generation(
        device, old_stream.stream_id, new_stream.generation).status.value == "current_active"

def test_seat_replacement_second_fence_ack_backpressure_preserves_exact_read_prefix(monkeypatch):
    from runtime.input_contracts import ReceiptStatus
    from runtime.interaction_scene import SceneStatus

    (adapter, router, scene_owner, pointer_projection, pointer_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(pointer_projection, pointer_receipt).status is AdapterStatus.ROUTED

    device2 = DeviceRef(provider, "seat-prefix-device-2", 1, device.seat_id)
    assert state_owner.register_device(
        DeviceInputProfile(device2, frozenset({StateModality.POINTER}), "pointer-0"),
        seat,
    ).status is StateStatus.APPLIED
    assert state_owner.apply_resync(InputStateResync(
        provider, device2, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
        (ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),),
    )).status is StateStatus.APPLIED
    second_stream = InputStreamRef(device2, "seat-prefix-pointer-2", 1)
    second_envelope = event_envelope(
        provider, device2, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("pointer-0", 24, 24, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=second_stream,
    state_owner=state_owner, )
    second_receipt = state_owner.apply_event(second_envelope)
    assert second_receipt.status is StateStatus.APPLIED
    second_event = second_envelope.event
    second_hit = scene_owner.hit_test(
        scene, mapping.ref, second_event.payload.x, second_event.payload.y,
        SpatialModality.POINTER, CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert second_hit.outcome is HitTestOutcome.HIT
    second_descriptor = scene_owner.surface_descriptor(scene, second_hit.target)
    second_target_owner = OwnerRevisionStamp(
        second_hit.target.owner_id, second_descriptor.target_owner_generation,
        second_descriptor.target_owner_revision,
    )
    second_decision = InputRoutingDecisionV2(
        second_event.event_id, second_event.sequence, provider.provider_id,
        device2.device_id, provider.generation, device2.generation, seat,
        second_envelope.provenance, RoutingOutcomeV2.ACCEPTED, second_hit.target,
        "second seat replacement pointer stream",
    )
    second_point = SpatialPointEvidence(
        provider, device2, seat.seat_id, second_event.event_id, second_event.sequence,
        second_event.stamp, mapping.ref, second_event.coordinate_space.value,
        second_event.payload.x, second_event.payload.y,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    second_projection = InputRouterCompatibilityProjection(
        second_envelope, second_decision, InputRouteSemantic.POINTER_HIT,
        shell, second_target_owner, second_hit, second_point,
    )
    router.connect_device(device2)
    assert adapter.route(second_projection, second_receipt).status is AdapterStatus.ROUTED

    replacement_seat = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    assert state_owner.replace_seat(replacement_seat).status is StateStatus.APPLIED
    first, second = state_owner.read_fences(limit=1)[0], state_owner.read_fences(
        after_generation=state_owner.read_fence_generation, limit=1
    )[0]
    assert first.fence_generation < second.fence_generation
    assert {first.stream, second.stream} == {
        pointer_projection.envelope.event.stream, second_stream,
    }

    assert scene_owner.apply_upstream_state_fence(first).status in (
        SceneStatus.APPLIED, SceneStatus.DUPLICATE,
    )
    assert router.cancel_stream_v2(first.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(first.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(first.fence_generation).status is StateStatus.APPLIED

    assert scene_owner.apply_upstream_state_fence(second).status in (
        SceneStatus.APPLIED, SceneStatus.DUPLICATE,
    )
    assert router.cancel_stream_v2(second.cancellation) is ReceiptStatus.ACCEPTED
    original_ack = router.acknowledge_cancellation_v2
    ack_attempts = []

    def backpressure_once(stream):
        ack_attempts.append(stream)
        if len(ack_attempts) == 1:
            return ReceiptStatus.BACKPRESSURE
        return original_ack(stream)

    monkeypatch.setattr(router, "acknowledge_cancellation_v2", backpressure_once)
    assert router.acknowledge_cancellation_v2(second.stream) is ReceiptStatus.BACKPRESSURE
    assert state_owner.acknowledged_fence_generation == first.fence_generation
    assert state_owner.fences == (second,)
    assert router.cancellation_v2(second.stream) == second.cancellation
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0
    assert scene_owner.capture_grants == ()
    assert scene_owner.touch_bindings == ()

    # Re-reading from the acknowledged prefix returns the same immutable
    # second fence; the failed Router ack does not move either cursor.
    repeated, = state_owner.read_fences(
        after_generation=first.fence_generation, limit=1,
    )
    assert repeated == second
    assert state_owner.read_fence_generation == second.fence_generation
    assert state_owner.acknowledged_fence_generation == first.fence_generation
    assert router.cancellation_v2(second.stream) == second.cancellation

    # Ack-only retry: do not resubmit or alter the accepted cancellation.
    assert router.acknowledge_cancellation_v2(second.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(second.fence_generation).status is StateStatus.APPLIED
    assert ack_attempts == [second.stream, second.stream]
    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == second.fence_generation
    assert router.cancellation_v2(second.stream) is None
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0
    assert scene_owner.capture_grants == ()
    assert scene_owner.touch_bindings == ()


def test_seat_replacement_second_upstream_prefix_ack_backpressure_preserves_exact_read_prefix(monkeypatch):
    from runtime.input_contracts import ReceiptStatus
    from runtime.seat_input_state import FenceAckReceipt
    from runtime.interaction_scene import SceneStatus

    (adapter, router, scene_owner, pointer_projection, pointer_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(pointer_projection, pointer_receipt).status is AdapterStatus.ROUTED

    device2 = DeviceRef(provider, "seat-prefix-device-2", 1, device.seat_id)
    assert state_owner.register_device(
        DeviceInputProfile(device2, frozenset({StateModality.POINTER}), "pointer-0"),
        seat,
    ).status is StateStatus.APPLIED
    assert state_owner.apply_resync(InputStateResync(
        provider, device2, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
        (ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),),
    )).status is StateStatus.APPLIED
    second_stream = InputStreamRef(device2, "seat-prefix-pointer-2", 1)
    second_envelope = event_envelope(
        provider, device2, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("pointer-0", 24, 24, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=second_stream,
    state_owner=state_owner, )
    second_receipt = state_owner.apply_event(second_envelope)
    assert second_receipt.status is StateStatus.APPLIED
    second_event = second_envelope.event
    second_hit = scene_owner.hit_test(
        scene, mapping.ref, second_event.payload.x, second_event.payload.y,
        SpatialModality.POINTER, CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert second_hit.outcome is HitTestOutcome.HIT
    second_descriptor = scene_owner.surface_descriptor(scene, second_hit.target)
    second_target_owner = OwnerRevisionStamp(
        second_hit.target.owner_id, second_descriptor.target_owner_generation,
        second_descriptor.target_owner_revision,
    )
    second_decision = InputRoutingDecisionV2(
        second_event.event_id, second_event.sequence, provider.provider_id,
        device2.device_id, provider.generation, device2.generation, seat,
        second_envelope.provenance, RoutingOutcomeV2.ACCEPTED, second_hit.target,
        "second seat replacement pointer stream",
    )
    second_point = SpatialPointEvidence(
        provider, device2, seat.seat_id, second_event.event_id, second_event.sequence,
        second_event.stamp, mapping.ref, second_event.coordinate_space.value,
        second_event.payload.x, second_event.payload.y,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    second_projection = InputRouterCompatibilityProjection(
        second_envelope, second_decision, InputRouteSemantic.POINTER_HIT,
        shell, second_target_owner, second_hit, second_point,
    )
    router.connect_device(device2)
    assert adapter.route(second_projection, second_receipt).status is AdapterStatus.ROUTED

    replacement_seat = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    assert state_owner.replace_seat(replacement_seat).status is StateStatus.APPLIED
    first, second = state_owner.read_fences(limit=1)[0], state_owner.read_fences(
        after_generation=state_owner.read_fence_generation, limit=1
    )[0]
    assert first.fence_generation < second.fence_generation
    assert {first.stream, second.stream} == {
        pointer_projection.envelope.event.stream, second_stream,
    }

    assert scene_owner.apply_upstream_state_fence(first).status in (
        SceneStatus.APPLIED, SceneStatus.DUPLICATE,
    )
    assert router.cancel_stream_v2(first.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(first.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(first.fence_generation).status is StateStatus.APPLIED

    assert scene_owner.apply_upstream_state_fence(second).status in (
        SceneStatus.APPLIED, SceneStatus.DUPLICATE,
    )
    assert router.cancel_stream_v2(second.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(second.stream) is ReceiptStatus.ACCEPTED
    assert router.cancellation_v2(second.stream) is None

    original_ack = state_owner.acknowledge_fences
    ack_attempts = []

    def backpressure_once(through_generation):
        ack_attempts.append(through_generation)
        if len(ack_attempts) == 1:
            return FenceAckReceipt(
                state_owner.owner_id, state_owner.generation, StateStatus.BACKPRESSURE,
                state_owner.revision, state_owner.fence_generation,
                state_owner.read_fence_generation,
                state_owner.acknowledged_fence_generation,
                "injected transient upstream prefix acknowledgement backpressure",
            )
        return original_ack(through_generation)

    monkeypatch.setattr(state_owner, "acknowledge_fences", backpressure_once)
    assert state_owner.acknowledge_fences(second.fence_generation).status is StateStatus.BACKPRESSURE
    assert state_owner.acknowledged_fence_generation == first.fence_generation
    assert state_owner.fences == (second,)
    assert router.cancellation_v2(second.stream) is None
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0
    assert scene_owner.capture_grants == ()
    assert scene_owner.touch_bindings == ()

    # Re-read the exact second fence while downstream reconciliation is
    # complete but upstream prefix reclamation remains backpressured.
    repeated, = state_owner.read_fences(
        after_generation=first.fence_generation, limit=1,
    )
    assert repeated == second
    assert state_owner.read_fence_generation == second.fence_generation
    assert state_owner.acknowledged_fence_generation == first.fence_generation

    # All downstream work is replayed as an idempotent duplicate; only the
    # upstream prefix acknowledgement is retried.
    scene_revision = scene_owner.revision
    router_stats = router.stats()
    assert scene_owner.apply_upstream_state_fence(second).status is SceneStatus.DUPLICATE
    assert router.cancel_stream_v2(second.cancellation) is ReceiptStatus.DUPLICATE
    assert router.acknowledge_cancellation_v2(second.stream) is ReceiptStatus.DUPLICATE
    assert state_owner.acknowledge_fences(second.fence_generation).status is StateStatus.APPLIED

    assert ack_attempts == [second.fence_generation, second.fence_generation]
    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == second.fence_generation
    assert scene_owner.revision == scene_revision
    assert router.stats() == router_stats
    assert router.cancellation_v2(second.stream) is None
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0
    assert scene_owner.capture_grants == ()
    assert scene_owner.touch_bindings == ()


def test_three_fence_middle_router_ack_backpressure_blocks_unread_tail(monkeypatch):
    from runtime.input_contracts import ReceiptStatus
    from runtime.interaction_scene import SceneStatus

    (adapter, router, scene_owner, first_projection, first_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(first_projection, first_receipt).status is AdapterStatus.ROUTED

    streams = [first_projection.envelope.event.stream]
    for index in (2, 3):
        next_device = DeviceRef(provider, f"seat-batch-device-{index}", 1, device.seat_id)
        assert state_owner.register_device(
            DeviceInputProfile(next_device, frozenset({StateModality.POINTER}), "pointer-0"),
            seat,
        ).status is StateStatus.APPLIED
        assert state_owner.apply_resync(InputStateResync(
            provider, next_device, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
            (ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),),
        )).status is StateStatus.APPLIED
        stream = InputStreamRef(next_device, f"seat-batch-pointer-{index}", 1)
        envelope = event_envelope(
            provider, next_device, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
            PointerPayload("pointer-0", 20 + index, 20 + index, ("primary",)),
            shell=shell, mapping=mapping, scene=scene, stream=stream,
        state_owner=state_owner, )
        receipt = state_owner.apply_event(envelope)
        assert receipt.status is StateStatus.APPLIED
        event = envelope.event
        hit = scene_owner.hit_test(
            scene, mapping.ref, event.payload.x, event.payload.y,
            SpatialModality.POINTER, CoordinateSpace.DISPLAY_LOGICAL.value,
        )
        assert hit.outcome is HitTestOutcome.HIT
        descriptor = scene_owner.surface_descriptor(scene, hit.target)
        target_owner = OwnerRevisionStamp(
            hit.target.owner_id, descriptor.target_owner_generation,
            descriptor.target_owner_revision,
        )
        decision = InputRoutingDecisionV2(
            event.event_id, event.sequence, provider.provider_id,
            next_device.device_id, provider.generation, next_device.generation,
            seat, envelope.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
            f"three-fence batch stream {index}",
        )
        point = SpatialPointEvidence(
            provider, next_device, seat.seat_id, event.event_id, event.sequence,
            event.stamp, mapping.ref, event.coordinate_space.value,
            event.payload.x, event.payload.y,
            OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
        state_owner_instance_id=state_owner.identity.instance_id, )
        projection = InputRouterCompatibilityProjection(
            envelope, decision, InputRouteSemantic.POINTER_HIT,
            shell, target_owner, hit, point,
        )
        router.connect_device(next_device)
        assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
        streams.append(stream)

    assert state_owner.replace_seat(
        SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1),
    ).status is StateStatus.APPLIED

    first, = state_owner.read_fences(limit=1)
    second, = state_owner.read_fences(
        after_generation=first.fence_generation, limit=1,
    )
    assert first.stream == streams[0]
    assert second.stream == streams[1]
    assert state_owner.read_fence_generation == second.fence_generation
    third_unread, = state_owner.fences[2:]
    assert third_unread.stream == streams[2]

    # First exact prefix is reconciled and reclaimed normally.
    assert scene_owner.apply_upstream_state_fence(first).status in (
        SceneStatus.APPLIED, SceneStatus.DUPLICATE,
    )
    assert router.cancel_stream_v2(first.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(first.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(first.fence_generation).status is StateStatus.APPLIED
    assert state_owner.acknowledged_fence_generation == first.fence_generation

    # Middle fence is reconciled in SceneOwner and accepted by Router, but
    # cancellation acknowledgement is backpressured. The third fact stays unread.
    assert scene_owner.apply_upstream_state_fence(second).status in (
        SceneStatus.APPLIED, SceneStatus.DUPLICATE,
    )
    assert router.cancel_stream_v2(second.cancellation) is ReceiptStatus.ACCEPTED
    original_ack = router.acknowledge_cancellation_v2
    attempts = []

    def backpressure_middle_once(stream):
        attempts.append(stream)
        if len(attempts) == 1:
            return ReceiptStatus.BACKPRESSURE
        return original_ack(stream)

    monkeypatch.setattr(router, "acknowledge_cancellation_v2", backpressure_middle_once)
    assert router.acknowledge_cancellation_v2(second.stream) is ReceiptStatus.BACKPRESSURE
    assert router.cancellation_v2(second.stream) == second.cancellation
    assert state_owner.acknowledged_fence_generation == first.fence_generation
    assert state_owner.read_fence_generation == second.fence_generation
    assert state_owner.fences == (second, third_unread)
    assert router.cancellation_v2(first.stream) is None

    # The third fence has not been delivered; neither direct acknowledgement
    # nor a cursor jump may skip the pending middle cancellation.
    assert state_owner.acknowledge_fences(third_unread.fence_generation).status is StateStatus.REJECTED
    with pytest.raises(ValueError):
        state_owner.read_fences(
            after_generation=third_unread.fence_generation, limit=1,
        )
    assert state_owner.fences == (second, third_unread)
    assert state_owner.acknowledged_fence_generation == first.fence_generation

    # The exact middle fact remains replayable from the acknowledged prefix.
    repeated, = state_owner.read_fences(
        after_generation=first.fence_generation, limit=1,
    )
    assert repeated == second
    assert state_owner.read_fence_generation == second.fence_generation
    assert router.cancellation_v2(second.stream) == second.cancellation

    # Ack-only retry releases the prefix; only then may the third fence be read.
    assert router.acknowledge_cancellation_v2(second.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(second.fence_generation).status is StateStatus.APPLIED
    third, = state_owner.read_fences(
        after_generation=second.fence_generation, limit=1,
    )
    assert third == third_unread
    assert state_owner.read_fence_generation == third.fence_generation
    assert state_owner.acknowledged_fence_generation == second.fence_generation

    assert scene_owner.apply_upstream_state_fence(third).status in (
        SceneStatus.APPLIED, SceneStatus.DUPLICATE,
    )
    assert router.cancel_stream_v2(third.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(third.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(third.fence_generation).status is StateStatus.APPLIED

    assert attempts == [second.stream, second.stream, third.stream]
    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == third.fence_generation
    assert scene_owner.capture_grants == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0
    assert all(router.cancellation_v2(stream) is None for stream in streams)


def test_three_fence_middle_router_submission_backpressure_blocks_unread_tail(monkeypatch):
    from runtime.input_contracts import ReceiptStatus
    from runtime.interaction_scene import SceneStatus

    (adapter, router, scene_owner, first_projection, first_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(first_projection, first_receipt).status is AdapterStatus.ROUTED

    streams = [first_projection.envelope.event.stream]
    for index in (2, 3):
        next_device = DeviceRef(provider, f"seat-batch-device-{index}", 1, device.seat_id)
        assert state_owner.register_device(
            DeviceInputProfile(next_device, frozenset({StateModality.POINTER}), "pointer-0"),
            seat,
        ).status is StateStatus.APPLIED
        assert state_owner.apply_resync(InputStateResync(
            provider, next_device, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
            (ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),),
        )).status is StateStatus.APPLIED
        stream = InputStreamRef(next_device, f"seat-batch-pointer-{index}", 1)
        envelope = event_envelope(
            provider, next_device, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
            PointerPayload("pointer-0", 20 + index, 20 + index, ("primary",)),
            shell=shell, mapping=mapping, scene=scene, stream=stream,
        state_owner=state_owner, )
        receipt = state_owner.apply_event(envelope)
        assert receipt.status is StateStatus.APPLIED
        event = envelope.event
        hit = scene_owner.hit_test(
            scene, mapping.ref, event.payload.x, event.payload.y,
            SpatialModality.POINTER, CoordinateSpace.DISPLAY_LOGICAL.value,
        )
        assert hit.outcome is HitTestOutcome.HIT
        descriptor = scene_owner.surface_descriptor(scene, hit.target)
        target_owner = OwnerRevisionStamp(
            hit.target.owner_id, descriptor.target_owner_generation,
            descriptor.target_owner_revision,
        )
        decision = InputRoutingDecisionV2(
            event.event_id, event.sequence, provider.provider_id,
            next_device.device_id, provider.generation, next_device.generation,
            seat, envelope.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
            f"three-fence batch stream {index}",
        )
        point = SpatialPointEvidence(
            provider, next_device, seat.seat_id, event.event_id, event.sequence,
            event.stamp, mapping.ref, event.coordinate_space.value,
            event.payload.x, event.payload.y,
            OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
        state_owner_instance_id=state_owner.identity.instance_id, )
        projection = InputRouterCompatibilityProjection(
            envelope, decision, InputRouteSemantic.POINTER_HIT,
            shell, target_owner, hit, point,
        )
        router.connect_device(next_device)
        assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
        streams.append(stream)

    assert state_owner.replace_seat(
        SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1),
    ).status is StateStatus.APPLIED

    first, = state_owner.read_fences(limit=1)
    second, = state_owner.read_fences(
        after_generation=first.fence_generation, limit=1,
    )
    assert first.stream == streams[0]
    assert second.stream == streams[1]
    assert state_owner.read_fence_generation == second.fence_generation
    third_unread, = state_owner.fences[2:]
    assert third_unread.stream == streams[2]

    # First exact prefix is reconciled and reclaimed normally.
    assert scene_owner.apply_upstream_state_fence(first).status in (
        SceneStatus.APPLIED, SceneStatus.DUPLICATE,
    )
    assert router.cancel_stream_v2(first.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(first.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(first.fence_generation).status is StateStatus.APPLIED
    assert state_owner.acknowledged_fence_generation == first.fence_generation

    # Middle fence is reconciled in SceneOwner and accepted by Router, but
    # cancellation submission is backpressured. The third fact stays unread.
    assert scene_owner.apply_upstream_state_fence(second).status in (
        SceneStatus.APPLIED, SceneStatus.DUPLICATE,
    )
    original_cancel = router.cancel_stream_v2
    attempts = []

    def backpressure_middle_once(cancellation):
        attempts.append(cancellation)
        if len(attempts) == 1:
            return ReceiptStatus.BACKPRESSURE
        return original_cancel(cancellation)

    monkeypatch.setattr(router, "cancel_stream_v2", backpressure_middle_once)
    assert router.cancel_stream_v2(second.cancellation) is ReceiptStatus.BACKPRESSURE
    assert router.cancellation_v2(second.stream) is None
    # Submission BACKPRESSURE leaves the live Router stream untouched.
    assert router.stats().queued_deliveries == 2
    assert router.stats().captures == 2
    assert router.stats().live_streams == 2
    assert state_owner.acknowledged_fence_generation == first.fence_generation
    assert state_owner.read_fence_generation == second.fence_generation
    assert state_owner.fences == (second, third_unread)
    assert router.cancellation_v2(first.stream) is None

    # The third fence has not been delivered; neither direct acknowledgement
    # nor a cursor jump may skip the pending middle cancellation.
    assert state_owner.acknowledge_fences(third_unread.fence_generation).status is StateStatus.REJECTED
    with pytest.raises(ValueError):
        state_owner.read_fences(
            after_generation=third_unread.fence_generation, limit=1,
        )
    assert state_owner.fences == (second, third_unread)
    assert state_owner.acknowledged_fence_generation == first.fence_generation

    # The exact middle fact remains replayable from the acknowledged prefix.
    repeated, = state_owner.read_fences(
        after_generation=first.fence_generation, limit=1,
    )
    assert repeated == second
    assert state_owner.read_fence_generation == second.fence_generation
    assert router.cancellation_v2(second.stream) is None

    # Submission-only retry accepts the exact cancellation; then acknowledge it.
    assert router.cancel_stream_v2(second.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(second.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(second.fence_generation).status is StateStatus.APPLIED
    third, = state_owner.read_fences(
        after_generation=second.fence_generation, limit=1,
    )
    assert third == third_unread
    assert state_owner.read_fence_generation == third.fence_generation
    assert state_owner.acknowledged_fence_generation == second.fence_generation

    assert scene_owner.apply_upstream_state_fence(third).status in (
        SceneStatus.APPLIED, SceneStatus.DUPLICATE,
    )
    assert router.cancel_stream_v2(third.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(third.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(third.fence_generation).status is StateStatus.APPLIED

    assert attempts == [second.cancellation, second.cancellation, third.cancellation]
    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == third.fence_generation
    assert scene_owner.capture_grants == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0
    assert all(router.cancellation_v2(stream) is None for stream in streams)


def test_three_fence_middle_upstream_ack_backpressure_blocks_unread_tail(monkeypatch):
    from runtime.input_contracts import ReceiptStatus
    from runtime.interaction_scene import SceneStatus
    from runtime.seat_input_state import FenceAckReceipt

    (adapter, router, scene_owner, first_projection, first_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(first_projection, first_receipt).status is AdapterStatus.ROUTED

    streams = [first_projection.envelope.event.stream]
    for index in (2, 3):
        next_device = DeviceRef(provider, f"seat-batch-device-{index}", 1, device.seat_id)
        assert state_owner.register_device(
            DeviceInputProfile(next_device, frozenset({StateModality.POINTER}), "pointer-0"),
            seat,
        ).status is StateStatus.APPLIED
        assert state_owner.apply_resync(InputStateResync(
            provider, next_device, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
            (ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),),
        )).status is StateStatus.APPLIED
        stream = InputStreamRef(next_device, f"seat-batch-pointer-{index}", 1)
        envelope = event_envelope(
            provider, next_device, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
            PointerPayload("pointer-0", 20 + index, 20 + index, ("primary",)),
            shell=shell, mapping=mapping, scene=scene, stream=stream,
        state_owner=state_owner, )
        receipt = state_owner.apply_event(envelope)
        assert receipt.status is StateStatus.APPLIED
        event = envelope.event
        hit = scene_owner.hit_test(
            scene, mapping.ref, event.payload.x, event.payload.y,
            SpatialModality.POINTER, CoordinateSpace.DISPLAY_LOGICAL.value,
        )
        assert hit.outcome is HitTestOutcome.HIT
        descriptor = scene_owner.surface_descriptor(scene, hit.target)
        target_owner = OwnerRevisionStamp(
            hit.target.owner_id, descriptor.target_owner_generation,
            descriptor.target_owner_revision,
        )
        decision = InputRoutingDecisionV2(
            event.event_id, event.sequence, provider.provider_id,
            next_device.device_id, provider.generation, next_device.generation,
            seat, envelope.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
            f"three-fence batch stream {index}",
        )
        point = SpatialPointEvidence(
            provider, next_device, seat.seat_id, event.event_id, event.sequence,
            event.stamp, mapping.ref, event.coordinate_space.value,
            event.payload.x, event.payload.y,
            OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
        state_owner_instance_id=state_owner.identity.instance_id, )
        projection = InputRouterCompatibilityProjection(
            envelope, decision, InputRouteSemantic.POINTER_HIT,
            shell, target_owner, hit, point,
        )
        router.connect_device(next_device)
        assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
        streams.append(stream)

    assert state_owner.replace_seat(
        SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1),
    ).status is StateStatus.APPLIED

    first, = state_owner.read_fences(limit=1)
    second, = state_owner.read_fences(
        after_generation=first.fence_generation, limit=1,
    )
    assert first.stream == streams[0]
    assert second.stream == streams[1]
    assert state_owner.read_fence_generation == second.fence_generation
    third_unread, = state_owner.fences[2:]
    assert third_unread.stream == streams[2]

    # First exact prefix is reconciled and reclaimed normally.
    assert scene_owner.apply_upstream_state_fence(first).status in (
        SceneStatus.APPLIED, SceneStatus.DUPLICATE,
    )
    assert router.cancel_stream_v2(first.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(first.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(first.fence_generation).status is StateStatus.APPLIED
    assert state_owner.acknowledged_fence_generation == first.fence_generation

    # Middle fence is fully reconciled downstream, but upstream prefix
    # reclamation is backpressured. The third fact stays unread.
    assert scene_owner.apply_upstream_state_fence(second).status in (
        SceneStatus.APPLIED, SceneStatus.DUPLICATE,
    )
    assert router.cancel_stream_v2(second.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(second.stream) is ReceiptStatus.ACCEPTED
    original_ack = state_owner.acknowledge_fences
    attempts = []

    def backpressure_middle_once(through_generation):
        attempts.append(through_generation)
        if len(attempts) == 1:
            return FenceAckReceipt(
                state_owner.owner_id, state_owner.generation, StateStatus.BACKPRESSURE,
                state_owner.revision, state_owner.fence_generation,
                state_owner.read_fence_generation,
                state_owner.acknowledged_fence_generation,
                "injected middle upstream ack backpressure",
            )
        return original_ack(through_generation)

    monkeypatch.setattr(state_owner, "acknowledge_fences", backpressure_middle_once)
    assert state_owner.acknowledge_fences(second.fence_generation).status is StateStatus.BACKPRESSURE
    assert router.cancellation_v2(second.stream) is None
    assert state_owner.acknowledged_fence_generation == first.fence_generation
    assert state_owner.read_fence_generation == second.fence_generation
    assert state_owner.fences == (second, third_unread)
    assert router.cancellation_v2(first.stream) is None

    # The third fence has not been delivered; neither direct acknowledgement
    # nor a cursor jump may skip the pending middle cancellation.
    assert state_owner.acknowledge_fences(third_unread.fence_generation).status is StateStatus.REJECTED
    with pytest.raises(ValueError):
        state_owner.read_fences(
            after_generation=third_unread.fence_generation, limit=1,
        )
    assert state_owner.fences == (second, third_unread)
    assert state_owner.acknowledged_fence_generation == first.fence_generation

    # The exact middle fact remains replayable from the acknowledged prefix.
    repeated, = state_owner.read_fences(
        after_generation=first.fence_generation, limit=1,
    )
    assert repeated == second
    assert state_owner.read_fence_generation == second.fence_generation
    assert router.cancellation_v2(second.stream) is None

    # Downstream replay is idempotent; only upstream prefix acknowledgement retries.
    scene_revision = scene_owner.revision
    router_stats = router.stats()
    assert scene_owner.apply_upstream_state_fence(second).status is SceneStatus.DUPLICATE
    assert router.cancel_stream_v2(second.cancellation) is ReceiptStatus.DUPLICATE
    assert router.acknowledge_cancellation_v2(second.stream) is ReceiptStatus.DUPLICATE
    assert scene_owner.revision == scene_revision
    assert router.stats() == router_stats
    assert state_owner.acknowledge_fences(second.fence_generation).status is StateStatus.APPLIED
    third, = state_owner.read_fences(
        after_generation=second.fence_generation, limit=1,
    )
    assert third == third_unread
    assert state_owner.read_fence_generation == third.fence_generation
    assert state_owner.acknowledged_fence_generation == second.fence_generation

    assert scene_owner.apply_upstream_state_fence(third).status in (
        SceneStatus.APPLIED, SceneStatus.DUPLICATE,
    )
    assert router.cancel_stream_v2(third.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(third.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(third.fence_generation).status is StateStatus.APPLIED

    assert attempts == [second.fence_generation, third_unread.fence_generation, second.fence_generation, third.fence_generation]
    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == third.fence_generation
    assert scene_owner.capture_grants == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0
    assert all(router.cancellation_v2(stream) is None for stream in streams)


def test_seat_replacement_capacity_retry_after_real_stream_end_preserves_generation_and_order(monkeypatch):
    """A failed multi-device Seat replacement consumes no generation or fence capacity."""
    from runtime.input_contracts import ReceiptStatus
    from runtime.interaction_scene import SceneStatus

    (adapter, router, scene_owner, first_projection, first_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline(
        state_max_fences=1,
    )
    assert adapter.route(first_projection, first_receipt).status is AdapterStatus.ROUTED

    # A second DeviceRef starts at a distinct generation value and contributes
    # an independent live POINTER stream to the same SeatRef.
    device2 = DeviceRef(provider, "seat-capacity-device-2", 2, device.seat_id)
    assert state_owner.register_device(
        DeviceInputProfile(device2, frozenset({StateModality.POINTER}), "pointer-0"),
        seat,
    ).status is StateStatus.APPLIED
    assert state_owner.apply_resync(InputStateResync(
        provider, device2, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
        (ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),),
    )).status is StateStatus.APPLIED
    stream2 = InputStreamRef(device2, "seat-capacity-pointer-2", 1)
    envelope2 = event_envelope(
        provider, device2, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("pointer-0", 24, 24, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream2,
    state_owner=state_owner, )
    receipt2 = state_owner.apply_event(envelope2)
    assert receipt2.status is StateStatus.APPLIED
    event2 = envelope2.event
    hit2 = scene_owner.hit_test(
        scene, mapping.ref, event2.payload.x, event2.payload.y,
        SpatialModality.POINTER, CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert hit2.outcome is HitTestOutcome.HIT
    descriptor2 = scene_owner.surface_descriptor(scene, hit2.target)
    target_owner2 = OwnerRevisionStamp(
        hit2.target.owner_id, descriptor2.target_owner_generation,
        descriptor2.target_owner_revision,
    )
    decision2 = InputRoutingDecisionV2(
        event2.event_id, event2.sequence, provider.provider_id,
        device2.device_id, provider.generation, device2.generation, seat,
        envelope2.provenance, RoutingOutcomeV2.ACCEPTED, hit2.target,
        "second device capacity-retry stream",
    )
    point2 = SpatialPointEvidence(
        provider, device2, seat.seat_id, event2.event_id, event2.sequence,
        event2.stamp, mapping.ref, event2.coordinate_space.value,
        event2.payload.x, event2.payload.y,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    projection2 = InputRouterCompatibilityProjection(
        envelope2, decision2, InputRouteSemantic.POINTER_HIT,
        shell, target_owner2, hit2, point2,
    )
    router.connect_device(device2)
    assert adapter.route(projection2, receipt2).status is AdapterStatus.ROUTED

    replacement_seat = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    before_snapshot = state_owner.snapshot(seat)
    before_revision = state_owner.revision
    before_fence_generation = state_owner.fence_generation
    before_read = state_owner.read_fence_generation
    before_ack = state_owner.acknowledged_fence_generation
    before_router = router.stats()
    before_scene_revision = scene_owner.revision
    assert state_owner.replace_seat(replacement_seat).status is StateStatus.BACKPRESSURE
    assert state_owner.snapshot(seat) == before_snapshot
    assert state_owner.revision == before_revision
    assert state_owner.fence_generation == before_fence_generation
    assert state_owner.read_fence_generation == before_read
    assert state_owner.acknowledged_fence_generation == before_ack
    assert state_owner.fences == ()
    assert router.stats() == before_router
    assert scene_owner.revision == before_scene_revision
    assert len(scene_owner.capture_grants) == 2

    # End one real stream through the complete adapter path to release exactly
    # one upstream fence obligation; the failed Seat generation is retried
    # unchanged, proving preflight did not consume its generation high-water.
    stream1 = first_projection.envelope.event.stream
    end = event_envelope(
        provider, device, seat, 3, InputKind.POINTER, InputPhase.END,
        PointerPayload("pointer-0", 20, 20, ()),
        shell=shell, mapping=mapping, scene=scene, stream=stream1,
    state_owner=state_owner, )
    end_receipt = state_owner.apply_event(end)
    assert end_receipt.status is StateStatus.APPLIED
    end_hit = scene_owner.preview_pointer_capture(end, end_receipt)
    end_descriptor = scene_owner.surface_descriptor(scene, end_hit.target)
    end_owner = OwnerRevisionStamp(
        end_hit.target.owner_id, end_descriptor.target_owner_generation,
        end_descriptor.target_owner_revision,
    )
    end_decision = InputRoutingDecisionV2(
        end.event.event_id, end.event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        end.provenance, RoutingOutcomeV2.ACCEPTED, end_hit.target,
        "capacity recovery pointer end",
    )
    end_point = SpatialPointEvidence(
        provider, device, seat.seat_id, end.event.event_id, end.event.sequence,
        end.event.stamp, mapping.ref, end.event.coordinate_space.value,
        end.event.payload.x, end.event.payload.y,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    end_projection = InputRouterCompatibilityProjection(
        end, end_decision, InputRouteSemantic.CAPTURED_POINTER,
        shell, end_owner, end_hit, end_point,
    )
    assert adapter.route(end_projection, end_receipt).status is AdapterStatus.ROUTED
    assert scene_owner.capture_grants == (next(
        grant for grant in scene_owner.capture_grants if grant.stream == stream2
    ),)
    assert router.stats().captures == 1

    before_retry_generation = state_owner.fence_generation
    assert state_owner.replace_seat(replacement_seat).status is StateStatus.APPLIED
    assert state_owner.fence_generation > before_retry_generation
    (fence,) = state_owner.read_fences(limit=1)
    assert fence.stream == stream2
    assert fence.seat == seat
    assert fence.reason.value == FenceReason.DEVICE_REPLACED.value

    # Scene reconciliation succeeds, but Router submission is backpressured.
    # The exact upstream fact remains retained and cannot be skipped.
    assert scene_owner.apply_upstream_state_fence(fence).status in (
        SceneStatus.APPLIED, SceneStatus.DUPLICATE,
    )
    original_cancel = router.cancel_stream_v2
    attempts = []

    def backpressure_once(cancellation):
        attempts.append(cancellation)
        if len(attempts) == 1:
            return ReceiptStatus.BACKPRESSURE
        return original_cancel(cancellation)

    monkeypatch.setattr(router, "cancel_stream_v2", backpressure_once)
    assert router.cancel_stream_v2(fence.cancellation) is ReceiptStatus.BACKPRESSURE
    assert state_owner.fences == (fence,)
    assert state_owner.acknowledged_fence_generation == 0
    assert router.stats().queued_deliveries == 3
    assert router.stats().captures == 1
    assert router.cancellation_v2(stream2) is None
    repeated, = state_owner.read_fences(after_generation=0, limit=1)
    assert repeated == fence

    assert scene_owner.apply_upstream_state_fence(fence).status is SceneStatus.DUPLICATE
    assert router.cancel_stream_v2(fence.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(stream2) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(fence.fence_generation).status is StateStatus.APPLIED

    assert attempts == [fence.cancellation, fence.cancellation]
    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == fence.fence_generation
    assert scene_owner.capture_grants == ()
    assert router.stats().queued_deliveries == 2
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0


def test_seat_replacement_capacity_retry_mixed_modalities_across_devices():
    """Seat replacement preflight spans POINTER and TOUCH streams on sibling devices."""
    (adapter, router, scene_owner, pointer_projection, pointer_receipt,
     state_owner, provider, device1, seat, shell, mapping, scene, _) = pointer_begin_pipeline(
        include_touch=True, state_max_fences=1,
    )
    assert adapter.route(pointer_projection, pointer_receipt).status is AdapterStatus.ROUTED

    device2 = DeviceRef(provider, "seat-mixed-device-2", 2, device1.seat_id)
    assert state_owner.register_device(
        DeviceInputProfile(device2, frozenset({StateModality.TOUCH}), None),
        seat,
    ).status is StateStatus.APPLIED
    assert state_owner.apply_resync(InputStateResync(
        provider, device2, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
        (ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE),),
    )).status is StateStatus.APPLIED

    touch_stream = InputStreamRef(device2, "seat-mixed-touch", 1)
    touch_begin = event_envelope(
        provider, device2, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("seat-mixed-touch", 25, 25),
        shell=shell, mapping=mapping, scene=scene, stream=touch_stream,
    state_owner=state_owner, )
    touch_receipt = state_owner.apply_event(touch_begin)
    assert touch_receipt.status is StateStatus.APPLIED
    touch_hit = scene_owner.hit_test(
        scene, mapping.ref, 25, 25, SpatialModality.TOUCH,
        CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert touch_hit.outcome is HitTestOutcome.HIT
    touch_descriptor = scene_owner.surface_descriptor(scene, touch_hit.target)
    touch_owner = OwnerRevisionStamp(
        touch_hit.target.owner_id, touch_descriptor.target_owner_generation,
        touch_descriptor.target_owner_revision,
    )
    touch_event = touch_begin.event
    touch_decision = InputRoutingDecisionV2(
        touch_event.event_id, touch_event.sequence, provider.provider_id,
        device2.device_id, provider.generation, device2.generation, seat,
        touch_begin.provenance, RoutingOutcomeV2.ACCEPTED, touch_hit.target,
        "sibling device touch stream in seat replacement",
    )
    touch_point = SpatialPointEvidence(
        provider, device2, seat.seat_id, touch_event.event_id, touch_event.sequence,
        touch_event.stamp, mapping.ref, touch_event.coordinate_space.value,
        25, 25, OwnerRevisionStamp(
            state_owner.owner_id, state_owner.generation, state_owner.revision,
        ),
    state_owner_instance_id=state_owner.identity.instance_id, )
    touch_projection = InputRouterCompatibilityProjection(
        touch_begin, touch_decision, InputRouteSemantic.TOUCH_HIT,
        shell, touch_owner, touch_hit, touch_point,
    )
    router.connect_device(device2)
    assert adapter.route(touch_projection, touch_receipt).status is AdapterStatus.ROUTED
    assert len(scene_owner.capture_grants) == 1
    assert len(scene_owner.touch_bindings) == 1

    replacement_seat = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    before_snapshot = state_owner.snapshot(seat)
    before_revision = state_owner.revision
    before_router = router.stats()
    before_scene_revision = scene_owner.revision
    assert state_owner.replace_seat(replacement_seat).status is StateStatus.BACKPRESSURE
    assert state_owner.snapshot(seat) == before_snapshot
    assert state_owner.revision == before_revision
    assert state_owner.fences == ()
    assert router.stats() == before_router
    assert scene_owner.revision == before_scene_revision
    assert len(scene_owner.capture_grants) == 1
    assert len(scene_owner.touch_bindings) == 1

    # Close the TOUCH stream on DeviceRef generation 2 through the full path.
    touch_end = event_envelope(
        provider, device2, seat, 3, InputKind.TOUCH, InputPhase.END,
        TouchPayload("seat-mixed-touch", 25, 25),
        shell=shell, mapping=mapping, scene=scene, stream=touch_stream,
    state_owner=state_owner, )
    touch_end_receipt = state_owner.apply_event(touch_end)
    assert touch_end_receipt.status is StateStatus.APPLIED
    end_hit = scene_owner.preview_touch_binding(touch_end, touch_end_receipt)
    end_descriptor = scene_owner.surface_descriptor(scene, end_hit.target)
    end_owner = OwnerRevisionStamp(
        end_hit.target.owner_id, end_descriptor.target_owner_generation,
        end_descriptor.target_owner_revision,
    )
    end_event = touch_end.event
    end_decision = InputRoutingDecisionV2(
        end_event.event_id, end_event.sequence, provider.provider_id,
        device2.device_id, provider.generation, device2.generation, seat,
        touch_end.provenance, RoutingOutcomeV2.ACCEPTED, end_hit.target,
        "sibling device touch end releases seat fence capacity",
    )
    end_point = SpatialPointEvidence(
        provider, device2, seat.seat_id, end_event.event_id, end_event.sequence,
        end_event.stamp, mapping.ref, end_event.coordinate_space.value,
        25, 25, OwnerRevisionStamp(
            state_owner.owner_id, state_owner.generation, state_owner.revision,
        ),
    state_owner_instance_id=state_owner.identity.instance_id, )
    end_projection = InputRouterCompatibilityProjection(
        touch_end, end_decision, InputRouteSemantic.TOUCH_HIT,
        shell, end_owner, end_hit, end_point,
    )
    assert adapter.route(end_projection, touch_end_receipt).status is AdapterStatus.ROUTED
    assert scene_owner.touch_bindings == ()
    assert router.stats().live_streams == 1

    # The exact same SeatRef candidate now fits; only the still-active POINTER
    # stream requires a fence. The ended TOUCH stream is not fenced.
    assert state_owner.replace_seat(replacement_seat).status is StateStatus.APPLIED
    (fence,) = state_owner.read_fences(limit=1)
    assert fence.stream == pointer_projection.envelope.event.stream
    assert fence.seat == seat
    assert state_owner.snapshot(replacement_seat).device_validity == ()
    assert state_owner.receipt(device1, pointer_projection.envelope.event.event_id) is None
    assert state_owner.receipt(device2, touch_event.event_id) is None

    assert scene_owner.apply_upstream_state_fence(fence).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(fence.cancellation).value == "accepted"
    assert router.acknowledge_cancellation_v2(fence.stream).value == "accepted"
    assert state_owner.acknowledge_fences(fence.fence_generation).status is StateStatus.APPLIED

    assert state_owner.fences == ()
    assert scene_owner.capture_grants == ()
    assert scene_owner.touch_bindings == ()
    assert router.stats().queued_deliveries == 2
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0


def test_seat_replacement_orders_three_fences_across_devices_and_modalities():
    """One Seat replacement fences mixed live streams in deterministic device order."""
    from runtime.interaction_scene import SceneStatus
    from runtime.input_contracts import ReceiptStatus

    (adapter, router, scene_owner, first_projection, first_receipt,
     state_owner, provider, first_device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(first_projection, first_receipt).status is AdapterStatus.ROUTED
    streams = [first_projection.envelope.event.stream]

    def add_stream(index, modality):
        device = DeviceRef(provider, f"seat-mixed-batch-device-{index}", 1, first_device.seat_id)
        state_modality = StateModality.POINTER if modality is InputKind.POINTER else StateModality.TOUCH
        input_modality = InputModality.POINTER if modality is InputKind.POINTER else InputModality.TOUCH
        assert state_owner.register_device(
            DeviceInputProfile(
                device, frozenset({state_modality}),
                "pointer-0" if modality is InputKind.POINTER else None,
            ), seat,
        ).status is StateStatus.APPLIED
        assert state_owner.apply_resync(InputStateResync(
            provider, device, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
            (ModalityBaseline(input_modality, BaselineValidity.COMPLETE),),
        )).status is StateStatus.APPLIED
        stream = InputStreamRef(device, f"seat-mixed-batch-{index}", 1)
        x, y = 20 + index, 20 + index
        payload = (
            PointerPayload("pointer-0", x, y, ("primary",))
            if modality is InputKind.POINTER else TouchPayload(stream.stream_id, x, y)
        )
        envelope = event_envelope(
            provider, device, seat, 2, modality, InputPhase.BEGIN, payload,
            shell=shell, mapping=mapping, scene=scene, stream=stream,
        state_owner=state_owner, )
        receipt = state_owner.apply_event(envelope)
        assert receipt.status is StateStatus.APPLIED
        spatial_modality = SpatialModality.POINTER if modality is InputKind.POINTER else SpatialModality.TOUCH
        hit = scene_owner.hit_test(
            scene, mapping.ref, x, y, spatial_modality,
            CoordinateSpace.DISPLAY_LOGICAL.value,
        )
        assert hit.outcome is HitTestOutcome.HIT
        descriptor = scene_owner.surface_descriptor(scene, hit.target)
        target_owner = OwnerRevisionStamp(
            hit.target.owner_id, descriptor.target_owner_generation,
            descriptor.target_owner_revision,
        )
        event = envelope.event
        decision = InputRoutingDecisionV2(
            event.event_id, event.sequence, provider.provider_id,
            device.device_id, provider.generation, device.generation, seat,
            envelope.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
            f"mixed modality three-fence stream {index}",
        )
        point = SpatialPointEvidence(
            provider, device, seat.seat_id, event.event_id, event.sequence,
            event.stamp, mapping.ref, event.coordinate_space.value, x, y,
            OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
        state_owner_instance_id=state_owner.identity.instance_id, )
        projection = InputRouterCompatibilityProjection(
            envelope, decision,
            InputRouteSemantic.POINTER_HIT if modality is InputKind.POINTER else InputRouteSemantic.TOUCH_HIT,
            shell, target_owner, hit, point,
        )
        router.connect_device(device)
        assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
        streams.append(stream)

    add_stream(2, InputKind.POINTER)
    add_stream(3, InputKind.TOUCH)
    assert len(scene_owner.capture_grants) == 2
    assert len(scene_owner.touch_bindings) == 1
    assert router.stats().live_streams == 3

    replacement = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    assert state_owner.replace_seat(replacement).status is StateStatus.APPLIED
    fences = state_owner.read_fences(limit=3)
    assert tuple(fence.stream for fence in fences) == tuple(streams)
    assert all(fence.seat == seat for fence in fences)
    assert tuple(fence.fence_generation for fence in fences) == tuple(
        sorted(fence.fence_generation for fence in fences)
    )

    # Reconcile and reclaim each exact prefix in order across POINTER and TOUCH.
    for fence in fences:
        assert scene_owner.apply_upstream_state_fence(fence).status in (
            SceneStatus.APPLIED, SceneStatus.DUPLICATE,
        )
        assert router.cancel_stream_v2(fence.cancellation) is ReceiptStatus.ACCEPTED
        assert router.acknowledge_cancellation_v2(fence.stream) is ReceiptStatus.ACCEPTED
        assert state_owner.acknowledge_fences(fence.fence_generation).status is StateStatus.APPLIED

    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == fences[-1].fence_generation
    assert scene_owner.capture_grants == ()
    assert scene_owner.touch_bindings == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0
    assert all(router.cancellation_v2(stream) is None for stream in streams)


def test_three_device_mixed_modality_middle_router_ack_backpressure(monkeypatch):
    """One Seat replacement fences mixed live streams in deterministic device order."""
    from runtime.interaction_scene import SceneStatus
    from runtime.input_contracts import ReceiptStatus

    (adapter, router, scene_owner, first_projection, first_receipt,
     state_owner, provider, first_device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(first_projection, first_receipt).status is AdapterStatus.ROUTED
    streams = [first_projection.envelope.event.stream]

    def add_stream(index, modality):
        device = DeviceRef(provider, f"seat-mixed-batch-device-{index}", 1, first_device.seat_id)
        state_modality = StateModality.POINTER if modality is InputKind.POINTER else StateModality.TOUCH
        input_modality = InputModality.POINTER if modality is InputKind.POINTER else InputModality.TOUCH
        assert state_owner.register_device(
            DeviceInputProfile(
                device, frozenset({state_modality}),
                "pointer-0" if modality is InputKind.POINTER else None,
            ), seat,
        ).status is StateStatus.APPLIED
        assert state_owner.apply_resync(InputStateResync(
            provider, device, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
            (ModalityBaseline(input_modality, BaselineValidity.COMPLETE),),
        )).status is StateStatus.APPLIED
        stream = InputStreamRef(device, f"seat-mixed-batch-{index}", 1)
        x, y = 20 + index, 20 + index
        payload = (
            PointerPayload("pointer-0", x, y, ("primary",))
            if modality is InputKind.POINTER else TouchPayload(stream.stream_id, x, y)
        )
        envelope = event_envelope(
            provider, device, seat, 2, modality, InputPhase.BEGIN, payload,
            shell=shell, mapping=mapping, scene=scene, stream=stream,
        state_owner=state_owner, )
        receipt = state_owner.apply_event(envelope)
        assert receipt.status is StateStatus.APPLIED
        spatial_modality = SpatialModality.POINTER if modality is InputKind.POINTER else SpatialModality.TOUCH
        hit = scene_owner.hit_test(
            scene, mapping.ref, x, y, spatial_modality,
            CoordinateSpace.DISPLAY_LOGICAL.value,
        )
        assert hit.outcome is HitTestOutcome.HIT
        descriptor = scene_owner.surface_descriptor(scene, hit.target)
        target_owner = OwnerRevisionStamp(
            hit.target.owner_id, descriptor.target_owner_generation,
            descriptor.target_owner_revision,
        )
        event = envelope.event
        decision = InputRoutingDecisionV2(
            event.event_id, event.sequence, provider.provider_id,
            device.device_id, provider.generation, device.generation, seat,
            envelope.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
            f"mixed modality three-fence stream {index}",
        )
        point = SpatialPointEvidence(
            provider, device, seat.seat_id, event.event_id, event.sequence,
            event.stamp, mapping.ref, event.coordinate_space.value, x, y,
            OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
        state_owner_instance_id=state_owner.identity.instance_id, )
        projection = InputRouterCompatibilityProjection(
            envelope, decision,
            InputRouteSemantic.POINTER_HIT if modality is InputKind.POINTER else InputRouteSemantic.TOUCH_HIT,
            shell, target_owner, hit, point,
        )
        router.connect_device(device)
        assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
        streams.append(stream)

    add_stream(2, InputKind.POINTER)
    add_stream(3, InputKind.TOUCH)
    assert len(scene_owner.capture_grants) == 2
    assert len(scene_owner.touch_bindings) == 1
    assert router.stats().live_streams == 3

    replacement = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    assert state_owner.replace_seat(replacement).status is StateStatus.APPLIED
    fences = state_owner.read_fences(limit=2)
    assert tuple(fence.stream for fence in fences) == tuple(streams[:2])
    assert all(fence.seat == seat for fence in fences)
    assert tuple(fence.fence_generation for fence in fences) == tuple(
        sorted(fence.fence_generation for fence in fences)
    )

    # Reclaim the first prefix, then force acknowledgement BACKPRESSURE on
    # the middle TOUCH fence while the final POINTER fence remains unread.
    first, middle = fences
    assert scene_owner.apply_upstream_state_fence(first).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(first.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(first.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(first.fence_generation).status is StateStatus.APPLIED

    assert scene_owner.apply_upstream_state_fence(middle).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(middle.cancellation) is ReceiptStatus.ACCEPTED
    original_ack = router.acknowledge_cancellation_v2
    def blocked_ack(stream):
        if stream == middle.stream:
            return ReceiptStatus.BACKPRESSURE
        return original_ack(stream)
    monkeypatch.setattr(router, "acknowledge_cancellation_v2", blocked_ack)
    assert router.acknowledge_cancellation_v2(middle.stream) is ReceiptStatus.BACKPRESSURE
    assert len(state_owner.fences) == 2
    assert state_owner.acknowledged_fence_generation == first.fence_generation
    assert state_owner.read_fences(after_generation=first.fence_generation, limit=1) == (middle,)
    last_generation = max(fence.fence_generation for fence in state_owner.fences)
    assert state_owner.acknowledge_fences(last_generation).status is StateStatus.REJECTED
    with pytest.raises(ValueError):
        state_owner.read_fences(after_generation=last_generation, limit=1)

    monkeypatch.setattr(router, "acknowledge_cancellation_v2", original_ack)
    assert router.acknowledge_cancellation_v2(middle.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(middle.fence_generation).status is StateStatus.APPLIED

    (last,) = state_owner.read_fences(after_generation=middle.fence_generation, limit=1)
    assert last.stream == streams[2]
    assert scene_owner.apply_upstream_state_fence(last).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(last.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(last.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(last.fence_generation).status is StateStatus.APPLIED

    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == last.fence_generation
    assert scene_owner.capture_grants == ()
    assert scene_owner.touch_bindings == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0
    assert all(router.cancellation_v2(stream) is None for stream in streams)


def test_three_device_mixed_modality_middle_router_submission_backpressure(monkeypatch):
    """One Seat replacement fences mixed live streams in deterministic device order."""
    from runtime.interaction_scene import SceneStatus
    from runtime.input_contracts import ReceiptStatus

    (adapter, router, scene_owner, first_projection, first_receipt,
     state_owner, provider, first_device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(first_projection, first_receipt).status is AdapterStatus.ROUTED
    streams = [first_projection.envelope.event.stream]

    def add_stream(index, modality):
        device = DeviceRef(provider, f"seat-mixed-batch-device-{index}", 1, first_device.seat_id)
        state_modality = StateModality.POINTER if modality is InputKind.POINTER else StateModality.TOUCH
        input_modality = InputModality.POINTER if modality is InputKind.POINTER else InputModality.TOUCH
        assert state_owner.register_device(
            DeviceInputProfile(
                device, frozenset({state_modality}),
                "pointer-0" if modality is InputKind.POINTER else None,
            ), seat,
        ).status is StateStatus.APPLIED
        assert state_owner.apply_resync(InputStateResync(
            provider, device, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
            (ModalityBaseline(input_modality, BaselineValidity.COMPLETE),),
        )).status is StateStatus.APPLIED
        stream = InputStreamRef(device, f"seat-mixed-batch-{index}", 1)
        x, y = 20 + index, 20 + index
        payload = (
            PointerPayload("pointer-0", x, y, ("primary",))
            if modality is InputKind.POINTER else TouchPayload(stream.stream_id, x, y)
        )
        envelope = event_envelope(
            provider, device, seat, 2, modality, InputPhase.BEGIN, payload,
            shell=shell, mapping=mapping, scene=scene, stream=stream,
        state_owner=state_owner, )
        receipt = state_owner.apply_event(envelope)
        assert receipt.status is StateStatus.APPLIED
        spatial_modality = SpatialModality.POINTER if modality is InputKind.POINTER else SpatialModality.TOUCH
        hit = scene_owner.hit_test(
            scene, mapping.ref, x, y, spatial_modality,
            CoordinateSpace.DISPLAY_LOGICAL.value,
        )
        assert hit.outcome is HitTestOutcome.HIT
        descriptor = scene_owner.surface_descriptor(scene, hit.target)
        target_owner = OwnerRevisionStamp(
            hit.target.owner_id, descriptor.target_owner_generation,
            descriptor.target_owner_revision,
        )
        event = envelope.event
        decision = InputRoutingDecisionV2(
            event.event_id, event.sequence, provider.provider_id,
            device.device_id, provider.generation, device.generation, seat,
            envelope.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
            f"mixed modality three-fence stream {index}",
        )
        point = SpatialPointEvidence(
            provider, device, seat.seat_id, event.event_id, event.sequence,
            event.stamp, mapping.ref, event.coordinate_space.value, x, y,
            OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
        state_owner_instance_id=state_owner.identity.instance_id, )
        projection = InputRouterCompatibilityProjection(
            envelope, decision,
            InputRouteSemantic.POINTER_HIT if modality is InputKind.POINTER else InputRouteSemantic.TOUCH_HIT,
            shell, target_owner, hit, point,
        )
        router.connect_device(device)
        assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
        streams.append(stream)

    add_stream(2, InputKind.POINTER)
    add_stream(3, InputKind.TOUCH)
    assert len(scene_owner.capture_grants) == 2
    assert len(scene_owner.touch_bindings) == 1
    assert router.stats().live_streams == 3

    replacement = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    assert state_owner.replace_seat(replacement).status is StateStatus.APPLIED
    fences = state_owner.read_fences(limit=2)
    assert tuple(fence.stream for fence in fences) == tuple(streams[:2])
    assert all(fence.seat == seat for fence in fences)
    assert tuple(fence.fence_generation for fence in fences) == tuple(
        sorted(fence.fence_generation for fence in fences)
    )

    # Middle cancellation submission is backpressured; final fence unread.
    first, middle = fences
    assert scene_owner.apply_upstream_state_fence(first).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(first.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(first.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(first.fence_generation).status is StateStatus.APPLIED
    assert scene_owner.apply_upstream_state_fence(middle).status is SceneStatus.APPLIED
    original_cancel = router.cancel_stream_v2
    def blocked_cancel(cancellation):
        if cancellation == middle.cancellation:
            return ReceiptStatus.BACKPRESSURE
        return original_cancel(cancellation)
    monkeypatch.setattr(router, "cancel_stream_v2", blocked_cancel)
    assert router.cancel_stream_v2(middle.cancellation) is ReceiptStatus.BACKPRESSURE
    assert router.cancellation_v2(middle.stream) is None
    assert router.stats().live_streams == 2
    assert state_owner.fences[0] == middle
    assert state_owner.acknowledged_fence_generation == first.fence_generation
    last_generation = max(fence.fence_generation for fence in state_owner.fences)
    assert state_owner.acknowledge_fences(last_generation).status is StateStatus.REJECTED
    with pytest.raises(ValueError):
        state_owner.read_fences(after_generation=last_generation, limit=1)
    repeated, = state_owner.read_fences(after_generation=first.fence_generation, limit=1)
    assert repeated == middle
    monkeypatch.setattr(router, "cancel_stream_v2", original_cancel)
    assert router.cancel_stream_v2(middle.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(middle.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(middle.fence_generation).status is StateStatus.APPLIED
    (last,) = state_owner.read_fences(after_generation=middle.fence_generation, limit=1)
    assert last.stream == streams[2]
    assert scene_owner.apply_upstream_state_fence(last).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(last.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(last.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(last.fence_generation).status is StateStatus.APPLIED

    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == last.fence_generation
    assert scene_owner.capture_grants == ()
    assert scene_owner.touch_bindings == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0
    assert all(router.cancellation_v2(stream) is None for stream in streams)


def test_three_device_mixed_modality_middle_upstream_ack_backpressure(monkeypatch):
    """One Seat replacement fences mixed live streams in deterministic device order."""
    from runtime.interaction_scene import SceneStatus
    from runtime.input_contracts import ReceiptStatus

    (adapter, router, scene_owner, first_projection, first_receipt,
     state_owner, provider, first_device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(first_projection, first_receipt).status is AdapterStatus.ROUTED
    streams = [first_projection.envelope.event.stream]

    def add_stream(index, modality):
        device = DeviceRef(provider, f"seat-mixed-batch-device-{index}", 1, first_device.seat_id)
        state_modality = StateModality.POINTER if modality is InputKind.POINTER else StateModality.TOUCH
        input_modality = InputModality.POINTER if modality is InputKind.POINTER else InputModality.TOUCH
        assert state_owner.register_device(
            DeviceInputProfile(
                device, frozenset({state_modality}),
                "pointer-0" if modality is InputKind.POINTER else None,
            ), seat,
        ).status is StateStatus.APPLIED
        assert state_owner.apply_resync(InputStateResync(
            provider, device, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
            (ModalityBaseline(input_modality, BaselineValidity.COMPLETE),),
        )).status is StateStatus.APPLIED
        stream = InputStreamRef(device, f"seat-mixed-batch-{index}", 1)
        x, y = 20 + index, 20 + index
        payload = (
            PointerPayload("pointer-0", x, y, ("primary",))
            if modality is InputKind.POINTER else TouchPayload(stream.stream_id, x, y)
        )
        envelope = event_envelope(
            provider, device, seat, 2, modality, InputPhase.BEGIN, payload,
            shell=shell, mapping=mapping, scene=scene, stream=stream,
        state_owner=state_owner, )
        receipt = state_owner.apply_event(envelope)
        assert receipt.status is StateStatus.APPLIED
        spatial_modality = SpatialModality.POINTER if modality is InputKind.POINTER else SpatialModality.TOUCH
        hit = scene_owner.hit_test(
            scene, mapping.ref, x, y, spatial_modality,
            CoordinateSpace.DISPLAY_LOGICAL.value,
        )
        assert hit.outcome is HitTestOutcome.HIT
        descriptor = scene_owner.surface_descriptor(scene, hit.target)
        target_owner = OwnerRevisionStamp(
            hit.target.owner_id, descriptor.target_owner_generation,
            descriptor.target_owner_revision,
        )
        event = envelope.event
        decision = InputRoutingDecisionV2(
            event.event_id, event.sequence, provider.provider_id,
            device.device_id, provider.generation, device.generation, seat,
            envelope.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
            f"mixed modality three-fence stream {index}",
        )
        point = SpatialPointEvidence(
            provider, device, seat.seat_id, event.event_id, event.sequence,
            event.stamp, mapping.ref, event.coordinate_space.value, x, y,
            OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
        state_owner_instance_id=state_owner.identity.instance_id, )
        projection = InputRouterCompatibilityProjection(
            envelope, decision,
            InputRouteSemantic.POINTER_HIT if modality is InputKind.POINTER else InputRouteSemantic.TOUCH_HIT,
            shell, target_owner, hit, point,
        )
        router.connect_device(device)
        assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
        streams.append(stream)

    add_stream(2, InputKind.POINTER)
    add_stream(3, InputKind.TOUCH)
    assert len(scene_owner.capture_grants) == 2
    assert len(scene_owner.touch_bindings) == 1
    assert router.stats().live_streams == 3

    replacement = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    assert state_owner.replace_seat(replacement).status is StateStatus.APPLIED
    fences = state_owner.read_fences(limit=2)
    assert tuple(fence.stream for fence in fences) == tuple(streams[:2])
    assert all(fence.seat == seat for fence in fences)
    assert tuple(fence.fence_generation for fence in fences) == tuple(
        sorted(fence.fence_generation for fence in fences)
    )

    # Downstream reconciliation succeeds; upstream prefix acknowledgement stalls.
    first, middle = fences
    assert scene_owner.apply_upstream_state_fence(first).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(first.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(first.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(first.fence_generation).status is StateStatus.APPLIED
    assert scene_owner.apply_upstream_state_fence(middle).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(middle.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(middle.stream) is ReceiptStatus.ACCEPTED
    original_ack = state_owner.acknowledge_fences
    def blocked_ack(generation):
        if generation == middle.fence_generation:
            from runtime.seat_input_state import FenceAckReceipt
            return FenceAckReceipt(
                state_owner.owner_id, state_owner.generation, StateStatus.BACKPRESSURE,
                state_owner.revision, state_owner.fence_generation,
                state_owner.read_fence_generation,
                state_owner.acknowledged_fence_generation,
                "injected middle upstream acknowledgement backpressure",
            )
        return original_ack(generation)
    monkeypatch.setattr(state_owner, "acknowledge_fences", blocked_ack)
    assert state_owner.acknowledge_fences(middle.fence_generation).status is StateStatus.BACKPRESSURE
    assert state_owner.fences[0] == middle
    assert state_owner.acknowledged_fence_generation == first.fence_generation
    assert router.cancellation_v2(middle.stream) is None
    last_generation = max(fence.fence_generation for fence in state_owner.fences)
    assert state_owner.acknowledge_fences(last_generation).status is StateStatus.REJECTED
    with pytest.raises(ValueError):
        state_owner.read_fences(after_generation=last_generation, limit=1)
    repeated, = state_owner.read_fences(after_generation=first.fence_generation, limit=1)
    assert repeated == middle
    scene_revision = scene_owner.revision
    router_stats = router.stats()
    assert scene_owner.apply_upstream_state_fence(middle).status is SceneStatus.DUPLICATE
    assert router.cancel_stream_v2(middle.cancellation) is ReceiptStatus.DUPLICATE
    assert router.acknowledge_cancellation_v2(middle.stream) is ReceiptStatus.DUPLICATE
    assert scene_owner.revision == scene_revision
    assert router.stats() == router_stats
    monkeypatch.setattr(state_owner, "acknowledge_fences", original_ack)
    assert state_owner.acknowledge_fences(middle.fence_generation).status is StateStatus.APPLIED
    (last,) = state_owner.read_fences(after_generation=middle.fence_generation, limit=1)
    assert last.stream == streams[2]
    assert scene_owner.apply_upstream_state_fence(last).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(last.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(last.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(last.fence_generation).status is StateStatus.APPLIED

    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == last.fence_generation
    assert scene_owner.capture_grants == ()
    assert scene_owner.touch_bindings == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0
    assert all(router.cancellation_v2(stream) is None for stream in streams)


def test_three_device_mixed_modality_head_router_submission_backpressure_blocks_two_tail_fences(monkeypatch):
    """One Seat replacement fences mixed live streams in deterministic device order."""
    from runtime.interaction_scene import SceneStatus
    from runtime.input_contracts import ReceiptStatus

    (adapter, router, scene_owner, first_projection, first_receipt,
     state_owner, provider, first_device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(first_projection, first_receipt).status is AdapterStatus.ROUTED
    streams = [first_projection.envelope.event.stream]

    def add_stream(index, modality):
        device = DeviceRef(provider, f"seat-mixed-batch-device-{index}", 1, first_device.seat_id)
        state_modality = StateModality.POINTER if modality is InputKind.POINTER else StateModality.TOUCH
        input_modality = InputModality.POINTER if modality is InputKind.POINTER else InputModality.TOUCH
        assert state_owner.register_device(
            DeviceInputProfile(
                device, frozenset({state_modality}),
                "pointer-0" if modality is InputKind.POINTER else None,
            ), seat,
        ).status is StateStatus.APPLIED
        assert state_owner.apply_resync(InputStateResync(
            provider, device, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
            (ModalityBaseline(input_modality, BaselineValidity.COMPLETE),),
        )).status is StateStatus.APPLIED
        stream = InputStreamRef(device, f"seat-mixed-batch-{index}", 1)
        x, y = 20 + index, 20 + index
        payload = (
            PointerPayload("pointer-0", x, y, ("primary",))
            if modality is InputKind.POINTER else TouchPayload(stream.stream_id, x, y)
        )
        envelope = event_envelope(
            provider, device, seat, 2, modality, InputPhase.BEGIN, payload,
            shell=shell, mapping=mapping, scene=scene, stream=stream,
        state_owner=state_owner, )
        receipt = state_owner.apply_event(envelope)
        assert receipt.status is StateStatus.APPLIED
        spatial_modality = SpatialModality.POINTER if modality is InputKind.POINTER else SpatialModality.TOUCH
        hit = scene_owner.hit_test(
            scene, mapping.ref, x, y, spatial_modality,
            CoordinateSpace.DISPLAY_LOGICAL.value,
        )
        assert hit.outcome is HitTestOutcome.HIT
        descriptor = scene_owner.surface_descriptor(scene, hit.target)
        target_owner = OwnerRevisionStamp(
            hit.target.owner_id, descriptor.target_owner_generation,
            descriptor.target_owner_revision,
        )
        event = envelope.event
        decision = InputRoutingDecisionV2(
            event.event_id, event.sequence, provider.provider_id,
            device.device_id, provider.generation, device.generation, seat,
            envelope.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
            f"mixed modality three-fence stream {index}",
        )
        point = SpatialPointEvidence(
            provider, device, seat.seat_id, event.event_id, event.sequence,
            event.stamp, mapping.ref, event.coordinate_space.value, x, y,
            OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
        state_owner_instance_id=state_owner.identity.instance_id, )
        projection = InputRouterCompatibilityProjection(
            envelope, decision,
            InputRouteSemantic.POINTER_HIT if modality is InputKind.POINTER else InputRouteSemantic.TOUCH_HIT,
            shell, target_owner, hit, point,
        )
        router.connect_device(device)
        assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
        streams.append(stream)

    add_stream(2, InputKind.POINTER)
    add_stream(3, InputKind.TOUCH)
    assert len(scene_owner.capture_grants) == 2
    assert len(scene_owner.touch_bindings) == 1
    assert router.stats().live_streams == 3

    replacement = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    assert state_owner.replace_seat(replacement).status is StateStatus.APPLIED
    fences = state_owner.read_fences(limit=2)
    assert tuple(fence.stream for fence in fences) == tuple(streams[:2])
    assert all(fence.seat == seat for fence in fences)
    assert tuple(fence.fence_generation for fence in fences) == tuple(
        sorted(fence.fence_generation for fence in fences)
    )

    # The head fence is backpressured before any upstream prefix is reclaimed.
    first, second = fences
    third_unread, = state_owner.fences[2:]
    assert third_unread.stream == streams[2]
    assert scene_owner.apply_upstream_state_fence(first).status is SceneStatus.APPLIED
    original_cancel = router.cancel_stream_v2
    def blocked_cancel(cancellation):
        if cancellation == first.cancellation:
            return ReceiptStatus.BACKPRESSURE
        return original_cancel(cancellation)
    monkeypatch.setattr(router, "cancel_stream_v2", blocked_cancel)
    assert router.cancel_stream_v2(first.cancellation) is ReceiptStatus.BACKPRESSURE
    assert router.cancellation_v2(first.stream) is None
    assert router.stats().live_streams == 3
    assert state_owner.acknowledged_fence_generation < first.fence_generation
    assert state_owner.fences == (first, second, third_unread)
    # The owner enforces delivery high-water, not downstream completion: the
    # delivered second fence is technically acknowledgeable, so orchestration
    # must not request it while the head fence is unresolved. Only the unread
    # third fence is rejected by the owner itself.
    assert state_owner.acknowledge_fences(third_unread.fence_generation).status is StateStatus.REJECTED
    with pytest.raises(ValueError):
        state_owner.read_fences(after_generation=third_unread.fence_generation, limit=1)
    repeated, = state_owner.read_fences(after_generation=state_owner.acknowledged_fence_generation, limit=1)
    assert repeated == first

    monkeypatch.setattr(router, "cancel_stream_v2", original_cancel)
    assert router.cancel_stream_v2(first.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(first.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(first.fence_generation).status is StateStatus.APPLIED
    assert scene_owner.apply_upstream_state_fence(second).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(second.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(second.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(second.fence_generation).status is StateStatus.APPLIED
    (last,) = state_owner.read_fences(after_generation=second.fence_generation, limit=1)
    assert last == third_unread
    assert scene_owner.apply_upstream_state_fence(last).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(last.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(last.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(last.fence_generation).status is StateStatus.APPLIED

    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == last.fence_generation
    assert scene_owner.capture_grants == ()
    assert scene_owner.touch_bindings == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0
    assert all(router.cancellation_v2(stream) is None for stream in streams)


def test_three_device_mixed_modality_head_router_ack_backpressure_blocks_two_tail_fences(monkeypatch):
    """One Seat replacement fences mixed live streams in deterministic device order."""
    from runtime.interaction_scene import SceneStatus
    from runtime.input_contracts import ReceiptStatus

    (adapter, router, scene_owner, first_projection, first_receipt,
     state_owner, provider, first_device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(first_projection, first_receipt).status is AdapterStatus.ROUTED
    streams = [first_projection.envelope.event.stream]

    def add_stream(index, modality):
        device = DeviceRef(provider, f"seat-mixed-batch-device-{index}", 1, first_device.seat_id)
        state_modality = StateModality.POINTER if modality is InputKind.POINTER else StateModality.TOUCH
        input_modality = InputModality.POINTER if modality is InputKind.POINTER else InputModality.TOUCH
        assert state_owner.register_device(
            DeviceInputProfile(
                device, frozenset({state_modality}),
                "pointer-0" if modality is InputKind.POINTER else None,
            ), seat,
        ).status is StateStatus.APPLIED
        assert state_owner.apply_resync(InputStateResync(
            provider, device, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
            (ModalityBaseline(input_modality, BaselineValidity.COMPLETE),),
        )).status is StateStatus.APPLIED
        stream = InputStreamRef(device, f"seat-mixed-batch-{index}", 1)
        x, y = 20 + index, 20 + index
        payload = (
            PointerPayload("pointer-0", x, y, ("primary",))
            if modality is InputKind.POINTER else TouchPayload(stream.stream_id, x, y)
        )
        envelope = event_envelope(
            provider, device, seat, 2, modality, InputPhase.BEGIN, payload,
            shell=shell, mapping=mapping, scene=scene, stream=stream,
        state_owner=state_owner, )
        receipt = state_owner.apply_event(envelope)
        assert receipt.status is StateStatus.APPLIED
        spatial_modality = SpatialModality.POINTER if modality is InputKind.POINTER else SpatialModality.TOUCH
        hit = scene_owner.hit_test(
            scene, mapping.ref, x, y, spatial_modality,
            CoordinateSpace.DISPLAY_LOGICAL.value,
        )
        assert hit.outcome is HitTestOutcome.HIT
        descriptor = scene_owner.surface_descriptor(scene, hit.target)
        target_owner = OwnerRevisionStamp(
            hit.target.owner_id, descriptor.target_owner_generation,
            descriptor.target_owner_revision,
        )
        event = envelope.event
        decision = InputRoutingDecisionV2(
            event.event_id, event.sequence, provider.provider_id,
            device.device_id, provider.generation, device.generation, seat,
            envelope.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
            f"mixed modality three-fence stream {index}",
        )
        point = SpatialPointEvidence(
            provider, device, seat.seat_id, event.event_id, event.sequence,
            event.stamp, mapping.ref, event.coordinate_space.value, x, y,
            OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
        state_owner_instance_id=state_owner.identity.instance_id, )
        projection = InputRouterCompatibilityProjection(
            envelope, decision,
            InputRouteSemantic.POINTER_HIT if modality is InputKind.POINTER else InputRouteSemantic.TOUCH_HIT,
            shell, target_owner, hit, point,
        )
        router.connect_device(device)
        assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
        streams.append(stream)

    add_stream(2, InputKind.POINTER)
    add_stream(3, InputKind.TOUCH)
    assert len(scene_owner.capture_grants) == 2
    assert len(scene_owner.touch_bindings) == 1
    assert router.stats().live_streams == 3

    replacement = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    assert state_owner.replace_seat(replacement).status is StateStatus.APPLIED
    fences = state_owner.read_fences(limit=2)
    assert tuple(fence.stream for fence in fences) == tuple(streams[:2])
    assert all(fence.seat == seat for fence in fences)
    assert tuple(fence.fence_generation for fence in fences) == tuple(
        sorted(fence.fence_generation for fence in fences)
    )

    # Scene reconciliation and cancellation submission succeed, but Router
    # acknowledgement of the head cancellation is backpressured.
    first, second = fences
    third_unread, = state_owner.fences[2:]
    assert scene_owner.apply_upstream_state_fence(first).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(first.cancellation) is ReceiptStatus.ACCEPTED
    original_ack = router.acknowledge_cancellation_v2
    def blocked_ack(stream):
        if stream == first.stream:
            return ReceiptStatus.BACKPRESSURE
        return original_ack(stream)
    monkeypatch.setattr(router, "acknowledge_cancellation_v2", blocked_ack)
    assert router.acknowledge_cancellation_v2(first.stream) is ReceiptStatus.BACKPRESSURE
    assert router.cancellation_v2(first.stream) is not None
    # Cancellation submission already closed the live stream; acknowledgement
    # backpressure retains the cancellation receipt and its queued work.
    assert router.stats().live_streams == 2
    assert state_owner.acknowledged_fence_generation == 0
    assert state_owner.fences == (first, second, third_unread)
    assert state_owner.acknowledge_fences(third_unread.fence_generation).status is StateStatus.REJECTED
    with pytest.raises(ValueError):
        state_owner.read_fences(after_generation=third_unread.fence_generation, limit=1)
    repeated, = state_owner.read_fences(after_generation=0, limit=1)
    assert repeated == first

    monkeypatch.setattr(router, "acknowledge_cancellation_v2", original_ack)
    assert router.acknowledge_cancellation_v2(first.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(first.fence_generation).status is StateStatus.APPLIED
    assert scene_owner.apply_upstream_state_fence(second).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(second.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(second.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(second.fence_generation).status is StateStatus.APPLIED
    (last,) = state_owner.read_fences(after_generation=second.fence_generation, limit=1)
    assert last == third_unread
    assert scene_owner.apply_upstream_state_fence(last).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(last.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(last.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(last.fence_generation).status is StateStatus.APPLIED
    assert state_owner.fences == ()
    assert scene_owner.capture_grants == ()
    assert scene_owner.touch_bindings == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0



def test_three_device_mixed_modality_head_upstream_ack_backpressure_blocks_two_tail_fences(monkeypatch):
    """One Seat replacement fences mixed live streams in deterministic device order."""
    from runtime.interaction_scene import SceneStatus
    from runtime.input_contracts import ReceiptStatus

    (adapter, router, scene_owner, first_projection, first_receipt,
     state_owner, provider, first_device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(first_projection, first_receipt).status is AdapterStatus.ROUTED
    streams = [first_projection.envelope.event.stream]

    def add_stream(index, modality):
        device = DeviceRef(provider, f"seat-mixed-batch-device-{index}", 1, first_device.seat_id)
        state_modality = StateModality.POINTER if modality is InputKind.POINTER else StateModality.TOUCH
        input_modality = InputModality.POINTER if modality is InputKind.POINTER else InputModality.TOUCH
        assert state_owner.register_device(
            DeviceInputProfile(
                device, frozenset({state_modality}),
                "pointer-0" if modality is InputKind.POINTER else None,
            ), seat,
        ).status is StateStatus.APPLIED
        assert state_owner.apply_resync(InputStateResync(
            provider, device, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
            (ModalityBaseline(input_modality, BaselineValidity.COMPLETE),),
        )).status is StateStatus.APPLIED
        stream = InputStreamRef(device, f"seat-mixed-batch-{index}", 1)
        x, y = 20 + index, 20 + index
        payload = (
            PointerPayload("pointer-0", x, y, ("primary",))
            if modality is InputKind.POINTER else TouchPayload(stream.stream_id, x, y)
        )
        envelope = event_envelope(
            provider, device, seat, 2, modality, InputPhase.BEGIN, payload,
            shell=shell, mapping=mapping, scene=scene, stream=stream,
        state_owner=state_owner, )
        receipt = state_owner.apply_event(envelope)
        assert receipt.status is StateStatus.APPLIED
        spatial_modality = SpatialModality.POINTER if modality is InputKind.POINTER else SpatialModality.TOUCH
        hit = scene_owner.hit_test(
            scene, mapping.ref, x, y, spatial_modality,
            CoordinateSpace.DISPLAY_LOGICAL.value,
        )
        assert hit.outcome is HitTestOutcome.HIT
        descriptor = scene_owner.surface_descriptor(scene, hit.target)
        target_owner = OwnerRevisionStamp(
            hit.target.owner_id, descriptor.target_owner_generation,
            descriptor.target_owner_revision,
        )
        event = envelope.event
        decision = InputRoutingDecisionV2(
            event.event_id, event.sequence, provider.provider_id,
            device.device_id, provider.generation, device.generation, seat,
            envelope.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
            f"mixed modality three-fence stream {index}",
        )
        point = SpatialPointEvidence(
            provider, device, seat.seat_id, event.event_id, event.sequence,
            event.stamp, mapping.ref, event.coordinate_space.value, x, y,
            OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
        state_owner_instance_id=state_owner.identity.instance_id, )
        projection = InputRouterCompatibilityProjection(
            envelope, decision,
            InputRouteSemantic.POINTER_HIT if modality is InputKind.POINTER else InputRouteSemantic.TOUCH_HIT,
            shell, target_owner, hit, point,
        )
        router.connect_device(device)
        assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
        streams.append(stream)

    add_stream(2, InputKind.POINTER)
    add_stream(3, InputKind.TOUCH)
    assert len(scene_owner.capture_grants) == 2
    assert len(scene_owner.touch_bindings) == 1
    assert router.stats().live_streams == 3

    replacement = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    assert state_owner.replace_seat(replacement).status is StateStatus.APPLIED
    fences = state_owner.read_fences(limit=2)
    assert tuple(fence.stream for fence in fences) == tuple(streams[:2])
    assert all(fence.seat == seat for fence in fences)
    assert tuple(fence.fence_generation for fence in fences) == tuple(
        sorted(fence.fence_generation for fence in fences)
    )

    # Downstream head reconciliation is complete, but the first upstream
    # prefix acknowledgement is backpressured while two later facts remain.
    first, second = fences
    third_unread, = state_owner.fences[2:]
    assert scene_owner.apply_upstream_state_fence(first).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(first.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(first.stream) is ReceiptStatus.ACCEPTED
    original_ack = state_owner.acknowledge_fences
    def blocked_ack(generation):
        if generation == first.fence_generation:
            from runtime.seat_input_state import FenceAckReceipt
            return FenceAckReceipt(
                state_owner.owner_id, state_owner.generation, StateStatus.BACKPRESSURE,
                state_owner.revision, state_owner.fence_generation,
                state_owner.read_fence_generation,
                state_owner.acknowledged_fence_generation,
                "injected head upstream acknowledgement backpressure",
            )
        return original_ack(generation)
    monkeypatch.setattr(state_owner, "acknowledge_fences", blocked_ack)
    assert state_owner.acknowledge_fences(first.fence_generation).status is StateStatus.BACKPRESSURE
    assert state_owner.acknowledged_fence_generation == 0
    assert state_owner.fences == (first, second, third_unread)
    assert router.cancellation_v2(first.stream) is None
    assert state_owner.acknowledge_fences(third_unread.fence_generation).status is StateStatus.REJECTED
    with pytest.raises(ValueError):
        state_owner.read_fences(after_generation=third_unread.fence_generation, limit=1)
    repeated, = state_owner.read_fences(after_generation=0, limit=1)
    assert repeated == first

    scene_revision = scene_owner.revision
    router_stats = router.stats()
    assert scene_owner.apply_upstream_state_fence(first).status is SceneStatus.DUPLICATE
    assert router.cancel_stream_v2(first.cancellation) is ReceiptStatus.DUPLICATE
    assert router.acknowledge_cancellation_v2(first.stream) is ReceiptStatus.DUPLICATE
    assert scene_owner.revision == scene_revision
    assert router.stats() == router_stats
    monkeypatch.setattr(state_owner, "acknowledge_fences", original_ack)
    assert state_owner.acknowledge_fences(first.fence_generation).status is StateStatus.APPLIED

    assert scene_owner.apply_upstream_state_fence(second).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(second.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(second.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(second.fence_generation).status is StateStatus.APPLIED
    (last,) = state_owner.read_fences(after_generation=second.fence_generation, limit=1)
    assert last == third_unread
    assert scene_owner.apply_upstream_state_fence(last).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(last.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(last.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(last.fence_generation).status is StateStatus.APPLIED
    assert state_owner.fences == ()
    assert scene_owner.capture_grants == ()
    assert scene_owner.touch_bindings == ()
    assert router.stats().queued_deliveries == 0
    assert router.stats().captures == 0
    assert router.stats().live_streams == 0


def test_three_device_mixed_modality_tail_router_submission_backpressure(monkeypatch):
    """One Seat replacement fences mixed live streams in deterministic device order."""
    from runtime.interaction_scene import SceneStatus
    from runtime.input_contracts import ReceiptStatus

    (adapter, router, scene_owner, first_projection, first_receipt,
     state_owner, provider, first_device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(first_projection, first_receipt).status is AdapterStatus.ROUTED
    streams = [first_projection.envelope.event.stream]

    def add_stream(index, modality):
        device = DeviceRef(provider, f"seat-mixed-batch-device-{index}", 1, first_device.seat_id)
        state_modality = StateModality.POINTER if modality is InputKind.POINTER else StateModality.TOUCH
        input_modality = InputModality.POINTER if modality is InputKind.POINTER else InputModality.TOUCH
        assert state_owner.register_device(
            DeviceInputProfile(
                device, frozenset({state_modality}),
                "pointer-0" if modality is InputKind.POINTER else None,
            ), seat,
        ).status is StateStatus.APPLIED
        assert state_owner.apply_resync(InputStateResync(
            provider, device, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
            (ModalityBaseline(input_modality, BaselineValidity.COMPLETE),),
        )).status is StateStatus.APPLIED
        stream = InputStreamRef(device, f"seat-mixed-batch-{index}", 1)
        x, y = 20 + index, 20 + index
        payload = (
            PointerPayload("pointer-0", x, y, ("primary",))
            if modality is InputKind.POINTER else TouchPayload(stream.stream_id, x, y)
        )
        envelope = event_envelope(
            provider, device, seat, 2, modality, InputPhase.BEGIN, payload,
            shell=shell, mapping=mapping, scene=scene, stream=stream,
        state_owner=state_owner, )
        receipt = state_owner.apply_event(envelope)
        assert receipt.status is StateStatus.APPLIED
        spatial_modality = SpatialModality.POINTER if modality is InputKind.POINTER else SpatialModality.TOUCH
        hit = scene_owner.hit_test(
            scene, mapping.ref, x, y, spatial_modality,
            CoordinateSpace.DISPLAY_LOGICAL.value,
        )
        assert hit.outcome is HitTestOutcome.HIT
        descriptor = scene_owner.surface_descriptor(scene, hit.target)
        target_owner = OwnerRevisionStamp(
            hit.target.owner_id, descriptor.target_owner_generation,
            descriptor.target_owner_revision,
        )
        event = envelope.event
        decision = InputRoutingDecisionV2(
            event.event_id, event.sequence, provider.provider_id,
            device.device_id, provider.generation, device.generation, seat,
            envelope.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
            f"mixed modality three-fence stream {index}",
        )
        point = SpatialPointEvidence(
            provider, device, seat.seat_id, event.event_id, event.sequence,
            event.stamp, mapping.ref, event.coordinate_space.value, x, y,
            OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
        state_owner_instance_id=state_owner.identity.instance_id, )
        projection = InputRouterCompatibilityProjection(
            envelope, decision,
            InputRouteSemantic.POINTER_HIT if modality is InputKind.POINTER else InputRouteSemantic.TOUCH_HIT,
            shell, target_owner, hit, point,
        )
        router.connect_device(device)
        assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
        streams.append(stream)

    add_stream(2, InputKind.POINTER)
    add_stream(3, InputKind.TOUCH)
    assert len(scene_owner.capture_grants) == 2
    assert len(scene_owner.touch_bindings) == 1
    assert router.stats().live_streams == 3

    replacement = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    assert state_owner.replace_seat(replacement).status is StateStatus.APPLIED
    fences = state_owner.read_fences(limit=2)
    assert tuple(fence.stream for fence in fences) == tuple(streams[:2])
    assert all(fence.seat == seat for fence in fences)
    assert tuple(fence.fence_generation for fence in fences) == tuple(
        sorted(fence.fence_generation for fence in fences)
    )

    first, second = fences
    third_unread, = state_owner.fences[2:]
    for fence in (first, second):
        assert scene_owner.apply_upstream_state_fence(fence).status is SceneStatus.APPLIED
        assert router.cancel_stream_v2(fence.cancellation) is ReceiptStatus.ACCEPTED
        assert router.acknowledge_cancellation_v2(fence.stream) is ReceiptStatus.ACCEPTED
        assert state_owner.acknowledge_fences(fence.fence_generation).status is StateStatus.APPLIED
    third, = state_owner.read_fences(after_generation=second.fence_generation, limit=1)
    assert third == third_unread
    assert state_owner.acknowledged_fence_generation == second.fence_generation

    assert scene_owner.apply_upstream_state_fence(third).status is SceneStatus.APPLIED
    original_cancel = router.cancel_stream_v2
    def blocked_cancel(cancellation):
        if cancellation == third.cancellation:
            return ReceiptStatus.BACKPRESSURE
        return original_cancel(cancellation)
    monkeypatch.setattr(router, "cancel_stream_v2", blocked_cancel)
    assert router.cancel_stream_v2(third.cancellation) is ReceiptStatus.BACKPRESSURE
    assert router.cancellation_v2(third.stream) is None
    assert state_owner.fences == (third,)
    assert state_owner.acknowledged_fence_generation == second.fence_generation
    # This fence is delivered, so Owner-level acknowledgement is permitted;
    # the orchestrator must not request it until Router acknowledgement succeeds.
    repeated, = state_owner.read_fences(after_generation=second.fence_generation, limit=1)
    assert repeated == third
    monkeypatch.setattr(router, "cancel_stream_v2", original_cancel)
    assert router.cancel_stream_v2(third.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(third.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(third.fence_generation).status is StateStatus.APPLIED
    assert state_owner.fences == ()
    assert scene_owner.capture_grants == ()
    assert scene_owner.touch_bindings == ()
    assert router.stats().live_streams == 0
    assert router.stats().queued_deliveries == 0



def test_three_device_mixed_modality_tail_router_ack_backpressure(monkeypatch):
    """One Seat replacement fences mixed live streams in deterministic device order."""
    from runtime.interaction_scene import SceneStatus
    from runtime.input_contracts import ReceiptStatus

    (adapter, router, scene_owner, first_projection, first_receipt,
     state_owner, provider, first_device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(first_projection, first_receipt).status is AdapterStatus.ROUTED
    streams = [first_projection.envelope.event.stream]

    def add_stream(index, modality):
        device = DeviceRef(provider, f"seat-mixed-batch-device-{index}", 1, first_device.seat_id)
        state_modality = StateModality.POINTER if modality is InputKind.POINTER else StateModality.TOUCH
        input_modality = InputModality.POINTER if modality is InputKind.POINTER else InputModality.TOUCH
        assert state_owner.register_device(
            DeviceInputProfile(
                device, frozenset({state_modality}),
                "pointer-0" if modality is InputKind.POINTER else None,
            ), seat,
        ).status is StateStatus.APPLIED
        assert state_owner.apply_resync(InputStateResync(
            provider, device, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
            (ModalityBaseline(input_modality, BaselineValidity.COMPLETE),),
        )).status is StateStatus.APPLIED
        stream = InputStreamRef(device, f"seat-mixed-batch-{index}", 1)
        x, y = 20 + index, 20 + index
        payload = (
            PointerPayload("pointer-0", x, y, ("primary",))
            if modality is InputKind.POINTER else TouchPayload(stream.stream_id, x, y)
        )
        envelope = event_envelope(
            provider, device, seat, 2, modality, InputPhase.BEGIN, payload,
            shell=shell, mapping=mapping, scene=scene, stream=stream,
        state_owner=state_owner, )
        receipt = state_owner.apply_event(envelope)
        assert receipt.status is StateStatus.APPLIED
        spatial_modality = SpatialModality.POINTER if modality is InputKind.POINTER else SpatialModality.TOUCH
        hit = scene_owner.hit_test(
            scene, mapping.ref, x, y, spatial_modality,
            CoordinateSpace.DISPLAY_LOGICAL.value,
        )
        assert hit.outcome is HitTestOutcome.HIT
        descriptor = scene_owner.surface_descriptor(scene, hit.target)
        target_owner = OwnerRevisionStamp(
            hit.target.owner_id, descriptor.target_owner_generation,
            descriptor.target_owner_revision,
        )
        event = envelope.event
        decision = InputRoutingDecisionV2(
            event.event_id, event.sequence, provider.provider_id,
            device.device_id, provider.generation, device.generation, seat,
            envelope.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
            f"mixed modality three-fence stream {index}",
        )
        point = SpatialPointEvidence(
            provider, device, seat.seat_id, event.event_id, event.sequence,
            event.stamp, mapping.ref, event.coordinate_space.value, x, y,
            OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
        state_owner_instance_id=state_owner.identity.instance_id, )
        projection = InputRouterCompatibilityProjection(
            envelope, decision,
            InputRouteSemantic.POINTER_HIT if modality is InputKind.POINTER else InputRouteSemantic.TOUCH_HIT,
            shell, target_owner, hit, point,
        )
        router.connect_device(device)
        assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
        streams.append(stream)

    add_stream(2, InputKind.POINTER)
    add_stream(3, InputKind.TOUCH)
    assert len(scene_owner.capture_grants) == 2
    assert len(scene_owner.touch_bindings) == 1
    assert router.stats().live_streams == 3

    replacement = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    assert state_owner.replace_seat(replacement).status is StateStatus.APPLIED
    fences = state_owner.read_fences(limit=2)
    assert tuple(fence.stream for fence in fences) == tuple(streams[:2])
    assert all(fence.seat == seat for fence in fences)
    assert tuple(fence.fence_generation for fence in fences) == tuple(
        sorted(fence.fence_generation for fence in fences)
    )

    first, second = fences
    third_unread, = state_owner.fences[2:]
    for fence in (first, second):
        assert scene_owner.apply_upstream_state_fence(fence).status is SceneStatus.APPLIED
        assert router.cancel_stream_v2(fence.cancellation) is ReceiptStatus.ACCEPTED
        assert router.acknowledge_cancellation_v2(fence.stream) is ReceiptStatus.ACCEPTED
        assert state_owner.acknowledge_fences(fence.fence_generation).status is StateStatus.APPLIED
    third, = state_owner.read_fences(after_generation=second.fence_generation, limit=1)
    assert third == third_unread
    assert scene_owner.apply_upstream_state_fence(third).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(third.cancellation) is ReceiptStatus.ACCEPTED
    original_ack = router.acknowledge_cancellation_v2
    def blocked_ack(stream):
        if stream == third.stream:
            return ReceiptStatus.BACKPRESSURE
        return original_ack(stream)
    monkeypatch.setattr(router, "acknowledge_cancellation_v2", blocked_ack)
    assert router.acknowledge_cancellation_v2(third.stream) is ReceiptStatus.BACKPRESSURE
    assert router.cancellation_v2(third.stream) is not None
    assert state_owner.fences == (third,)
    assert state_owner.acknowledged_fence_generation == second.fence_generation
    # This fence is delivered, so Owner-level acknowledgement is permitted;
    # the orchestrator must not request it until Router acknowledgement succeeds.
    repeated, = state_owner.read_fences(after_generation=second.fence_generation, limit=1)
    assert repeated == third
    monkeypatch.setattr(router, "acknowledge_cancellation_v2", original_ack)
    assert router.acknowledge_cancellation_v2(third.stream) is ReceiptStatus.ACCEPTED
    assert state_owner.acknowledge_fences(third.fence_generation).status is StateStatus.APPLIED
    assert state_owner.fences == ()
    assert scene_owner.capture_grants == ()
    assert scene_owner.touch_bindings == ()
    assert router.stats().live_streams == 0
    assert router.stats().queued_deliveries == 0



def test_three_device_mixed_modality_tail_upstream_ack_backpressure(monkeypatch):
    """One Seat replacement fences mixed live streams in deterministic device order."""
    from runtime.interaction_scene import SceneStatus
    from runtime.input_contracts import ReceiptStatus

    (adapter, router, scene_owner, first_projection, first_receipt,
     state_owner, provider, first_device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(first_projection, first_receipt).status is AdapterStatus.ROUTED
    streams = [first_projection.envelope.event.stream]

    def add_stream(index, modality):
        device = DeviceRef(provider, f"seat-mixed-batch-device-{index}", 1, first_device.seat_id)
        state_modality = StateModality.POINTER if modality is InputKind.POINTER else StateModality.TOUCH
        input_modality = InputModality.POINTER if modality is InputKind.POINTER else InputModality.TOUCH
        assert state_owner.register_device(
            DeviceInputProfile(
                device, frozenset({state_modality}),
                "pointer-0" if modality is InputKind.POINTER else None,
            ), seat,
        ).status is StateStatus.APPLIED
        assert state_owner.apply_resync(InputStateResync(
            provider, device, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
            (ModalityBaseline(input_modality, BaselineValidity.COMPLETE),),
        )).status is StateStatus.APPLIED
        stream = InputStreamRef(device, f"seat-mixed-batch-{index}", 1)
        x, y = 20 + index, 20 + index
        payload = (
            PointerPayload("pointer-0", x, y, ("primary",))
            if modality is InputKind.POINTER else TouchPayload(stream.stream_id, x, y)
        )
        envelope = event_envelope(
            provider, device, seat, 2, modality, InputPhase.BEGIN, payload,
            shell=shell, mapping=mapping, scene=scene, stream=stream,
        state_owner=state_owner, )
        receipt = state_owner.apply_event(envelope)
        assert receipt.status is StateStatus.APPLIED
        spatial_modality = SpatialModality.POINTER if modality is InputKind.POINTER else SpatialModality.TOUCH
        hit = scene_owner.hit_test(
            scene, mapping.ref, x, y, spatial_modality,
            CoordinateSpace.DISPLAY_LOGICAL.value,
        )
        assert hit.outcome is HitTestOutcome.HIT
        descriptor = scene_owner.surface_descriptor(scene, hit.target)
        target_owner = OwnerRevisionStamp(
            hit.target.owner_id, descriptor.target_owner_generation,
            descriptor.target_owner_revision,
        )
        event = envelope.event
        decision = InputRoutingDecisionV2(
            event.event_id, event.sequence, provider.provider_id,
            device.device_id, provider.generation, device.generation, seat,
            envelope.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
            f"mixed modality three-fence stream {index}",
        )
        point = SpatialPointEvidence(
            provider, device, seat.seat_id, event.event_id, event.sequence,
            event.stamp, mapping.ref, event.coordinate_space.value, x, y,
            OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
        state_owner_instance_id=state_owner.identity.instance_id, )
        projection = InputRouterCompatibilityProjection(
            envelope, decision,
            InputRouteSemantic.POINTER_HIT if modality is InputKind.POINTER else InputRouteSemantic.TOUCH_HIT,
            shell, target_owner, hit, point,
        )
        router.connect_device(device)
        assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
        streams.append(stream)

    add_stream(2, InputKind.POINTER)
    add_stream(3, InputKind.TOUCH)
    assert len(scene_owner.capture_grants) == 2
    assert len(scene_owner.touch_bindings) == 1
    assert router.stats().live_streams == 3

    replacement = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    assert state_owner.replace_seat(replacement).status is StateStatus.APPLIED
    fences = state_owner.read_fences(limit=2)
    assert tuple(fence.stream for fence in fences) == tuple(streams[:2])
    assert all(fence.seat == seat for fence in fences)
    assert tuple(fence.fence_generation for fence in fences) == tuple(
        sorted(fence.fence_generation for fence in fences)
    )

    first, second = fences
    third_unread, = state_owner.fences[2:]
    for fence in (first, second):
        assert scene_owner.apply_upstream_state_fence(fence).status is SceneStatus.APPLIED
        assert router.cancel_stream_v2(fence.cancellation) is ReceiptStatus.ACCEPTED
        assert router.acknowledge_cancellation_v2(fence.stream) is ReceiptStatus.ACCEPTED
        assert state_owner.acknowledge_fences(fence.fence_generation).status is StateStatus.APPLIED
    third, = state_owner.read_fences(after_generation=second.fence_generation, limit=1)
    assert third == third_unread
    assert scene_owner.apply_upstream_state_fence(third).status is SceneStatus.APPLIED
    assert router.cancel_stream_v2(third.cancellation) is ReceiptStatus.ACCEPTED
    assert router.acknowledge_cancellation_v2(third.stream) is ReceiptStatus.ACCEPTED
    original_ack = state_owner.acknowledge_fences
    def blocked_ack(generation):
        if generation == third.fence_generation:
            from runtime.seat_input_state import FenceAckReceipt
            return FenceAckReceipt(
                state_owner.owner_id, state_owner.generation, StateStatus.BACKPRESSURE,
                state_owner.revision, state_owner.fence_generation,
                state_owner.read_fence_generation,
                state_owner.acknowledged_fence_generation,
                "injected tail upstream acknowledgement backpressure",
            )
        return original_ack(generation)
    monkeypatch.setattr(state_owner, "acknowledge_fences", blocked_ack)
    assert state_owner.acknowledge_fences(third.fence_generation).status is StateStatus.BACKPRESSURE
    assert state_owner.fences == (third,)
    assert state_owner.acknowledged_fence_generation == second.fence_generation
    assert router.cancellation_v2(third.stream) is None
    repeated, = state_owner.read_fences(after_generation=second.fence_generation, limit=1)
    assert repeated == third
    scene_revision = scene_owner.revision
    router_stats = router.stats()
    assert scene_owner.apply_upstream_state_fence(third).status is SceneStatus.DUPLICATE
    assert router.cancel_stream_v2(third.cancellation) is ReceiptStatus.DUPLICATE
    assert router.acknowledge_cancellation_v2(third.stream) is ReceiptStatus.DUPLICATE
    assert scene_owner.revision == scene_revision
    assert router.stats() == router_stats
    monkeypatch.setattr(state_owner, "acknowledge_fences", original_ack)
    assert state_owner.acknowledge_fences(third.fence_generation).status is StateStatus.APPLIED
    assert state_owner.fences == ()
    assert scene_owner.capture_grants == ()
    assert scene_owner.touch_bindings == ()
    assert router.stats().live_streams == 0
    assert router.stats().queued_deliveries == 0


def test_seat_ref_generation_two_routes_with_state_owner_generation_one_and_rejects_foreign_instance():
    from dataclasses import replace
    (adapter, router, scene_owner, old_projection, old_receipt,
     state_owner, provider, old_device, old_seat, shell, mapping, scene, _) = pointer_begin_pipeline()

    new_seat = SeatRef(old_seat.owner_id, old_seat.seat_id, 2)
    new_device = DeviceRef(provider, old_device.device_id, 2, old_device.seat_id)
    assert state_owner.register_device(
        DeviceInputProfile(new_device, frozenset({StateModality.POINTER}), "pointer-0"),
        new_seat,
    ).status is StateStatus.APPLIED
    baseline = InputStateResync(
        provider, new_device, new_seat, "clock", 1, 1, 1, ResyncReason.DEVICE_RECOVERY,
        (ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),),
    )
    assert state_owner.apply_resync(baseline).status is StateStatus.APPLIED
    stream = InputStreamRef(new_device, "replacement-seat-pointer", 1)
    envelope = event_envelope(
        provider, new_device, new_seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("pointer-0", 24, 24, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
        state_owner=state_owner,
    )
    receipt = state_owner.apply_event(envelope)
    assert receipt.status is StateStatus.APPLIED
    assert receipt.state_owner == state_owner.identity
    assert envelope.seat.generation == 2
    assert envelope.provenance.seat_state_owner.generation == 1

    hit = scene_owner.hit_test(
        scene, mapping.ref, 24, 24, SpatialModality.POINTER,
        CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    descriptor = scene_owner.surface_descriptor(scene, hit.target)
    target_owner = OwnerRevisionStamp(
        hit.target.owner_id, descriptor.target_owner_generation,
        descriptor.target_owner_revision,
    )
    decision = InputRoutingDecisionV2(
        envelope.event.event_id, envelope.event.sequence, provider.provider_id,
        new_device.device_id, provider.generation, new_device.generation,
        new_seat, envelope.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
        "replacement SeatRef generation with unchanged state-owner lifecycle",
    )
    point = SpatialPointEvidence(
        provider, new_device, new_seat.seat_id, envelope.event.event_id,
        envelope.event.sequence, envelope.event.stamp, mapping.ref,
        envelope.event.coordinate_space.value, 24, 24,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
        state_owner.identity.instance_id,
    )
    projection = InputRouterCompatibilityProjection(
        envelope, decision, InputRouteSemantic.POINTER_HIT,
        shell, target_owner, hit, point,
    )
    router.connect_device(new_device)
    before_scene = scene_owner.revision

    # Old SeatRef evidence cannot be rebound to the replacement SeatRef.
    old_bound_envelope = replace(
        envelope,
        seat=old_seat,
        provenance=replace(
            envelope.provenance,
            seat=OwnerRevisionStamp(old_seat.owner_id, old_seat.generation, 0),
        ),
    )
    old_bound_decision = replace(decision, seat=old_seat, provenance=old_bound_envelope.provenance)
    old_bound_projection = replace(
        projection, envelope=old_bound_envelope, decision=old_bound_decision,
    )
    assert adapter.route(old_bound_projection, receipt).status is AdapterStatus.STALE
    assert router.stats().queued_deliveries == 0
    assert scene_owner.revision == before_scene

    # A different instance with identical owner_id/generation cannot substitute.
    peer = SeatInputStateOwner(owner_id=state_owner.owner_id, generation=state_owner.generation)
    foreign_receipt = replace(receipt, state_owner=peer.identity)
    assert peer.identity.owner_id == state_owner.identity.owner_id
    assert peer.identity.generation == state_owner.identity.generation
    assert peer.identity.instance_id != state_owner.identity.instance_id
    assert adapter.route(projection, foreign_receipt).status is AdapterStatus.STALE
    assert router.stats().queued_deliveries == 0
    assert scene_owner.revision == before_scene

    assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED
    assert router.stats().queued_deliveries == 1


def test_retained_terminal_receipt_is_fenced_by_later_device_resync_before_router_admission():
    (adapter, router, scene_owner, begin_projection, begin_receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(begin_projection, begin_receipt).status is AdapterStatus.ROUTED
    stream = begin_projection.envelope.event.stream
    end = event_envelope(
        provider, device, seat, 3, InputKind.POINTER, InputPhase.END,
        PointerPayload("pointer-0", 21, 22, ()),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    state_owner=state_owner, )
    end_receipt = state_owner.apply_event(end)
    assert end_receipt.status is StateStatus.APPLIED
    hit = scene_owner.preview_pointer_capture(end, end_receipt)
    descriptor = scene_owner.surface_descriptor(scene, hit.target)
    target_owner = OwnerRevisionStamp(
        hit.target.owner_id, descriptor.target_owner_generation,
        descriptor.target_owner_revision,
    )
    decision = InputRoutingDecisionV2(
        end.event.event_id, end.event.sequence, provider.provider_id,
        device.device_id, provider.generation, device.generation, seat,
        end.provenance, RoutingOutcomeV2.ACCEPTED, hit.target,
        "terminal receipt retained before resync",
    )
    point = SpatialPointEvidence(
        provider, device, seat.seat_id, end.event.event_id,
        end.event.sequence, end.event.stamp, mapping.ref,
        end.event.coordinate_space.value, end.event.payload.x,
        end.event.payload.y,
        OwnerRevisionStamp(state_owner.owner_id, state_owner.generation, state_owner.revision),
    state_owner_instance_id=state_owner.identity.instance_id, )
    end_projection = InputRouterCompatibilityProjection(
        end, decision, InputRouteSemantic.CAPTURED_POINTER,
        shell, target_owner, hit, point,
    )
    assert state_owner.inspect_stream_generation(
        device, stream.stream_id, stream.generation).status.value == "current_ended"

    # The END was applied upstream, but a later device-wide resync fences all
    # retained generations before this receipt reaches the Adapter.
    resync = InputStateResync(
        provider, device, seat, "clock", 4, 4, 2, ResyncReason.SYN_DROPPED,
        (ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),),
    )
    assert state_owner.apply_resync(resync).status is StateStatus.APPLIED
    assert state_owner.inspect_stream_generation(
        device, stream.stream_id, stream.generation).status.value == "current_fenced"
    before_router = router.stats()
    before_scene = scene_owner.revision
    stale = adapter.route(end_projection, end_receipt)
    assert stale.status is AdapterStatus.STALE
    assert "current_fenced" in stale.reason
    assert router.stats() == before_router
    assert scene_owner.revision == before_scene



def test_unacknowledged_mapping_fence_holds_same_device_but_not_sibling_device():
    from runtime.input_contracts import (
        BaselineValidity, InputModality, InputStateResync, ModalityBaseline, ResyncReason,
    )

    (adapter, router, scene_owner, projection, receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline()
    assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED

    state_owner.invalidate_mapping(mapping.ref)
    (fence,) = state_owner.read_fences(limit=1)
    assert fence.stream == projection.envelope.event.stream

    blocked_envelope = event_envelope(
        provider, device, seat, 3, InputKind.POINTER, InputPhase.UPDATE,
        PointerPayload("pointer-0", 30, 30, ("primary",)),
        shell=shell, mapping=mapping, scene=scene,
        stream=projection.envelope.event.stream, state_owner=state_owner,
        event_id="blocked-after-fence",
    )
    blocked = state_owner.apply_event(blocked_envelope)
    assert blocked.status is StateStatus.BACKPRESSURE

    blocked_resync = InputStateResync(
        provider, device, seat, "clock", 1, 3, 3, ResyncReason.SYN_DROPPED,
        (ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),),
    )
    assert state_owner.apply_resync(blocked_resync).status is StateStatus.BACKPRESSURE

    sibling = DeviceRef(provider, "independent-sibling", 1, device.seat_id)
    assert state_owner.register_device(
        DeviceInputProfile(sibling, frozenset({StateModality.POINTER}), "pointer-sibling"),
        seat,
    ).status is StateStatus.APPLIED
    sibling_baseline = InputStateResync(
        provider, sibling, seat, "clock", 1, 1, 1, ResyncReason.DEVICE_RECOVERY,
        (ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),),
    )
    assert state_owner.apply_resync(sibling_baseline).status is StateStatus.APPLIED

    coordinator = __import__(
        "runtime.input_fence_coordinator", fromlist=["InputFenceReconciliationCoordinator"]
    ).InputFenceReconciliationCoordinator(state_owner, scene_owner, router)
    result = coordinator.process_next()
    assert result.status.value == "applied"
    assert state_owner.fences == ()



def test_coordinator_reconciles_same_device_fences_head_only_and_holds_device_until_tail():
    from runtime.input_fence_coordinator import (
        FenceCoordinatorStatus, InputFenceReconciliationCoordinator,
    )

    (adapter, router, scene_owner, projection, receipt,
     state_owner, provider, device, seat, shell, mapping, scene, _) = pointer_begin_pipeline(include_touch=True)
    assert adapter.route(projection, receipt).status is AdapterStatus.ROUTED

    touch_stream = InputStreamRef(device, "coordinated-touch", 1)
    touch_begin = event_envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("coordinated-touch", 24, 24),
        shell=shell, mapping=mapping, scene=scene,
        stream=touch_stream, state_owner=state_owner,
    )
    assert state_owner.apply_event(touch_begin).status is StateStatus.APPLIED

    replacement_seat = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    assert state_owner.replace_seat(replacement_seat).status is StateStatus.APPLIED
    first, second = state_owner.fences
    assert first.fence_generation < second.fence_generation

    coordinator = InputFenceReconciliationCoordinator(state_owner, scene_owner, router)
    first_result = coordinator.process_next()
    assert first_result.status is FenceCoordinatorStatus.APPLIED
    assert first_result.fence_generation == first.fence_generation
    assert state_owner.fences == (second,)
    assert state_owner.acknowledged_fence_generation == first.fence_generation

    # The tail fence still blocks replacement of this DeviceRef after head reclamation.
    replacement_device = DeviceRef(provider, device.device_id, device.generation + 1, device.seat_id)
    replacement_profile = DeviceInputProfile(
        replacement_device,
        frozenset({StateModality.POINTER, StateModality.TOUCH}),
        "pointer-0",
    )
    assert state_owner.register_device(replacement_profile, replacement_seat).status is StateStatus.BACKPRESSURE

    second_result = coordinator.process_next()
    assert second_result.status is FenceCoordinatorStatus.APPLIED
    assert second_result.fence_generation == second.fence_generation
    assert state_owner.fences == ()
    assert state_owner.acknowledged_fence_generation == second.fence_generation
    assert state_owner.register_device(replacement_profile, replacement_seat).status is StateStatus.APPLIED
