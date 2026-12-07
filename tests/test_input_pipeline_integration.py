"""A3.3 real-owner synthetic input pipeline composition (test-only)."""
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
from runtime.seat_input_state import (DeviceInputProfile, SeatInputStateOwner, StateModality, StateStatus)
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
    )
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
    )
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
    )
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
    )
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
    )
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
    )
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
    )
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
    )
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
    )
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
    )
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
    )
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
    )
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

    projection, _ = key_projection()
    event, seat = projection.envelope.event, projection.envelope.seat
    state_owner = SeatInputStateOwner(owner_id=seat.owner_id, generation=seat.generation)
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
    )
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
    )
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
    )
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
    )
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
    )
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
    )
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
        )
        return InputRouterCompatibilityProjection(
            envelope, decision, InputRouteSemantic.TOUCH_HIT,
            shell, target_owner, hit, point,
        )

    begin = event_envelope(
        provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("contact-cancel", 20, 20),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    begin_receipt = state_owner.apply_event(begin)
    assert adapter.route(project(begin, begin_receipt), begin_receipt).status is AdapterStatus.ROUTED
    assert len(scene_owner.touch_bindings) == 1

    cancel = event_envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.CANCEL,
        TouchPayload("contact-cancel", 20, 20),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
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
    )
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
        def cancel_stream_v2(self, cancellation):
            if not self.blocked:
                self.blocked = True
                return ReceiptStatus.BACKPRESSURE
            return super().cancel_stream_v2(cancellation)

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
    )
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
    )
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
        )
        return InputRouterCompatibilityProjection(
            envelope, decision, route, shell, target_owner, hit, point,
        )

    stream1 = old_projection.envelope.event.stream
    end = event_envelope(
        provider, device, seat, 3, InputKind.POINTER, InputPhase.END,
        PointerPayload("pointer-0", 20, 20, ()),
        shell=shell, mapping=mapping, scene=scene, stream=stream1,
    )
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
    )
    receipt2 = state_owner.apply_event(begin2)
    assert receipt2.status is StateStatus.APPLIED
    projection2 = make_projection(begin2, receipt2, InputRouteSemantic.POINTER_HIT)
    assert adapter.route(projection2, receipt2).status is AdapterStatus.ROUTED
    assert scene_owner.capture_grants[0].stream == stream2
    assert router.stats().captures == 1

    # A fresh adapter has no replay cache; the old exact receipt is still
    # presented to the whole chain and must be stopped by Router high-water.
    fresh_adapter = SyntheticInputAdapter(
        "stream-generation-replay-adapter", 1, seat_state=state_owner,
        scene=scene_owner, router=router,
    )
    before_router = router.stats()
    before_scene = scene_owner.revision
    stale = fresh_adapter.route(old_projection, old_receipt)
    assert stale.status is AdapterStatus.CANCEL_PENDING
    assert stale.cancellation is not None
    assert stale.cancellation.stream == stream1
    assert router.stats() == before_router
    assert scene_owner.revision == before_scene
    assert scene_owner.capture_grants[0].stream == stream2
    assert fresh_adapter.pending_cancellations == (stale.cancellation,)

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
    )
    receipt2 = state_owner.apply_event(envelope2)
    assert receipt2.status is StateStatus.APPLIED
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
    )
    projection2 = InputRouterCompatibilityProjection(
        envelope2, decision2, InputRouteSemantic.POINTER_HIT,
        shell2, target_owner2, hit2, point2,
    )

    before_router = router.stats()
    before_scene_revision = scene_owner.revision
    before_grants = scene_owner.capture_grants
    second = adapter.route(projection2, receipt2)
    assert second.status is AdapterStatus.BACKPRESSURE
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
    )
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
    )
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
    )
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
    )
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
    )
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
    )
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
    )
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
        def acknowledge_cancellation_v2(self, stream):
            if not self.ack_blocked:
                self.ack_blocked = True
                return ReceiptStatus.BACKPRESSURE
            return super().acknowledge_cancellation_v2(stream)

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
