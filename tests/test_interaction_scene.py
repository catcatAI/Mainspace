from dataclasses import replace

import pytest

from runtime.display_mapping import (
    DisplayMappingDescriptor, DisplayMappingSnapshot, DisplaySafeInsets,
)
from runtime.input_contracts import (
    BaselineValidity, CoordinateSpace, DeviceRef, InputDecisionProvenance,
    InputEvent, InputEventEnvelopeV2, InputKind, InputModality, InputPhase,
    InputStateResync, InputStreamRef, InputTrustClass, ModalityBaseline,
    MonotonicStamp, OwnerRevisionStamp, PointerPayload, ProviderRef,
    ResyncReason, SeatRef, TouchPayload,
)
from runtime.interaction_scene import (
    CaptureGrantStatus, InputDisposition, InteractionCaptureGrant,
    PointerCaptureGrantCandidate, TouchBindingCandidate,
    InteractionInputScope, InteractionSceneOwner, InteractionSceneError,
    InteractionSurfaceCatalogSnapshot,
    InteractionSurfaceDescriptor, SceneLimits, SceneStatus, SpatialModality,
    SurfaceBand, TouchBindingStatus,
)
from runtime.seat_input_state import (
    DeviceInputProfile, SeatInputStateOwner, StateModality, StateStatus,
)
from runtime.shell_composition import (
    ShellCompositionCoordinator, ShellCompositionOutcome,
    ShellCompositionPolicySnapshot,
)
from runtime.spatial_contracts import (
    AppInstanceRef, AppRuntimeState, DisplayMappingRef, FocusScopeKind,
    FocusScopeSnapshot, FocusTargetKind, FocusTargetRef, HitTestOutcome,
    InteractionTargetKind, InteractionTargetRef, LogicalRect,
    WindowLifecycle, WindowRef, WindowVisibility, WorkspaceRef,
)
from runtime.window_manager_model import ModelLimits, WindowRecord, create_state


WM = "window-manager"
APP = "app-runtime"
WS_OWNER = "workspace-service"
DISPLAY = "display-mapping"
SHELL = "os-shell"
ALL_SPATIAL = frozenset({SpatialModality.POINTER, SpatialModality.WHEEL, SpatialModality.TOUCH})


def mapping_snapshot(*, display_id="display-1", generation=1, owner_generation=1,
                     revision=1, available=True, owner=DISPLAY):
    ref = DisplayMappingRef(owner, display_id, generation)
    descriptor = DisplayMappingDescriptor(
        display_id, f"space-{display_id}", 1920, 1080, 1, 1, 0, DisplaySafeInsets()
    )
    viewport = LogicalRect(descriptor.space_id, 0, 0, 1920, 1080, ref)
    return DisplayMappingSnapshot(
        ref, owner_generation, revision, descriptor, available,
        viewport, viewport, "display-source", 1, revision,
    )


def shell_policy(*, owner_generation=1, scope_generation=1, scope_id="root",
                 scope_revision=1, catalog_revision=1, policy_revision=1):
    anchor = FocusTargetRef(SHELL, "safe-anchor", 1, FocusTargetKind.SHELL_SURFACE)
    focus_scope = FocusScopeSnapshot(
        SHELL, owner_generation, scope_revision, scope_id, scope_generation,
        FocusScopeKind.ROOT, False, (anchor,), (anchor,), None, anchor,
    )
    return ShellCompositionPolicySnapshot(
        SHELL, owner_generation, catalog_revision, policy_revision, focus_scope
    )


def wm_state(*, mapping, records=(), revision=1, owner_generation=1,
             active_workspace=True):
    workspace = WorkspaceRef(WS_OWNER, "desktop", 1)
    state = create_state(
        window_owner=WM,
        window_owner_generation=owner_generation,
        app_runtime_owner=APP,
        workspace_owner=WS_OWNER,
        display_owner=mapping.ref.owner_id,
        policy_owner="capability-policy",
        focus_owner="focus-policy",
        shell_owner=SHELL,
        presentation_owner="presentation",
        workspaces=(workspace,),
        mappings=(mapping.ref,),
        active_workspace=workspace if active_workspace else None,
        limits=ModelLimits(max_windows=128),
    )
    return replace(state, windows=tuple(records), revision=revision)


def window_record(mapping, *, window_id="window-1", generation=1, x=0,
                  lifecycle=WindowLifecycle.READY, visibility=WindowVisibility.VISIBLE,
                  app_state=AppRuntimeState.RUNNING):
    workspace = WorkspaceRef(WS_OWNER, "desktop", 1)
    app = AppInstanceRef(APP, f"app-{window_id}", 1, "test.app", "1")
    ref = WindowRef(WM, window_id, generation)
    geometry = LogicalRect(
        f"space-{mapping.display_id}", x, 0, 400, 300, mapping
    )
    return WindowRecord(
        ref, app, workspace, geometry, lifecycle, visibility, app_state, 1
    )


def commit_shell(coordinator, mapping, *, records=(), wm_revision=1,
                 wm_owner_generation=1, sequence=1, txid=None,
                 focus_scope_generation=1, focus_scope_id="root"):
    state = wm_state(
        mapping=mapping,
        records=records,
        revision=wm_revision,
        owner_generation=wm_owner_generation,
    )
    tx = coordinator.make_transaction_ref(
        transaction_id=txid or f"tx-{sequence}",
        transaction_sequence=sequence,
        idempotency_key=f"idem-{sequence}",
        wm_state=state,
        mapping_snapshot=mapping,
    )
    ack = coordinator.submit(tx, wm_state=state, mapping_snapshot=mapping)
    assert ack.outcome is ShellCompositionOutcome.COMMITTED
    snapshot = coordinator.snapshot()
    assert snapshot is not None
    return snapshot, state


def new_shell(mapping, *, owner_generation=1):
    policy = shell_policy(owner_generation=owner_generation)
    return ShellCompositionCoordinator(policy=policy)


def window_descriptor(projection, *, stack_order=10, input_regions=None,
                      modalities=ALL_SPATIAL, disposition=InputDisposition.TARGET,
                      visible=True, capture_allowed=True):
    target = InteractionTargetRef(
        projection.target.owner_id, projection.target.window_id,
        projection.target.generation, InteractionTargetKind.WINDOW,
    )
    return InteractionSurfaceDescriptor(
        target=target,
        target_owner_generation=projection.window_owner_generation,
        target_owner_revision=projection.source_revision,
        bounds=projection.geometry,
        input_regions=input_regions or (projection.geometry,),
        clip_regions=(),
        band=SurfaceBand.APP_CONTENT,
        stack_order=stack_order,
        modalities=modalities,
        disposition=disposition,
        visible=visible,
        capture_allowed=capture_allowed,
    )


def shell_surface_descriptor(shell, mapping, target_id, *, x=0, y=0, width=100,
                             height=100, generation=1, band=SurfaceBand.SHELL_CHROME,
                             stack_order=10, disposition=InputDisposition.TARGET,
                             visible=True, capture_allowed=False,
                             modalities=ALL_SPATIAL, clips=()):
    target = InteractionTargetRef(
        shell.latest_transaction.shell_owner, target_id, generation,
        InteractionTargetKind.SHELL_SURFACE,
    )
    bounds = LogicalRect(
        mapping.descriptor.space_id, x, y, width, height, mapping.ref
    )
    return InteractionSurfaceDescriptor(
        target=target,
        target_owner_generation=shell.latest_transaction.shell_owner_generation,
        target_owner_revision=shell.composition_revision,
        bounds=bounds,
        input_regions=(bounds,),
        clip_regions=tuple(clips),
        band=band,
        stack_order=stack_order,
        modalities=modalities,
        disposition=disposition,
        visible=visible,
        capture_allowed=capture_allowed,
    )


def make_catalog(shell, mapping, *, extra=(), scope=None, include_windows=True):
    tx = shell.latest_transaction
    descriptors = list(extra)
    if include_windows:
        display = next(d for d in shell.displays if d.mapping == mapping.ref)
        descriptors.extend(
            window_descriptor(projection)
            for projection in display.projections
            if projection.composition_eligible
        )
    if scope is None:
        scope = InteractionInputScope(
            tx.shell_owner, tx.shell_owner_generation,
            "spatial-root", 1, 1, False,
        )
    return InteractionSurfaceCatalogSnapshot(
        tx.shell_owner, tx.shell_owner_generation, tx,
        tx.surface_catalog_revision, tx.composition_policy_revision,
        tuple(descriptors), scope,
    )


def publish(owner, shell, mapping, catalog):
    receipt = owner.publish_scene(shell, mapping, catalog)
    assert receipt.status is SceneStatus.APPLIED, receipt
    scene = owner.snapshot()
    assert scene is not None
    return scene


def scene_bundle(*, window=True, window_generation=1, window_owner_generation=1):
    mapping = mapping_snapshot()
    records = (window_record(mapping.ref, generation=window_generation),) if window else ()
    coordinator = new_shell(mapping)
    shell, state = commit_shell(
        coordinator, mapping, records=records, wm_owner_generation=window_owner_generation
    )
    catalog = make_catalog(shell, mapping)
    owner = InteractionSceneOwner(owner_id="interaction-scene/display-1", generation=1)
    scene = publish(owner, shell, mapping, catalog)
    return owner, coordinator, shell, mapping, state, catalog, scene


def event_envelope(provider, device, seat, sequence, kind, phase, payload, *,
                   shell, mapping, scene, stream=None, event_id=None,
                   coordinate_space=CoordinateSpace.DISPLAY_LOGICAL,
                   scene_revision=None, state_owner=None):
    tx = shell.latest_transaction
    wm = OwnerRevisionStamp(tx.window_owner, tx.window_owner_generation, tx.source_revision)
    focus = shell.focus_scope
    provenance = InputDecisionProvenance(
        OwnerRevisionStamp("decision-authority", 1, sequence),
        wm,
        tx.shell_owner,
        tx.shell_owner_generation,
        tx,
        OwnerRevisionStamp("focus-policy", 1, 1),
        wm,
        OwnerRevisionStamp(focus.owner_id, focus.owner_generation, focus.revision),
        mapping.ref,
        mapping.owner_generation,
        mapping.revision,
        OwnerRevisionStamp(mapping.source_owner, mapping.source_generation, mapping.source_revision),
        OwnerRevisionStamp(scene.owner_id, scene.owner_generation,
                           scene.revision if scene_revision is None else scene_revision),
        OwnerRevisionStamp(provider.owner_id, provider.generation, 0),
        OwnerRevisionStamp(device.device_id, device.generation, 0),
        OwnerRevisionStamp(seat.owner_id, seat.generation, 0),
        provider.provider_id,
        device.device_id,
        seat.seat_id,
        sequence,
        tx.transaction_sequence,
        scene.policy_revision,
        None if state_owner is None else state_owner.identity,
    )
    event = InputEvent(
        provider, device, sequence, event_id or f"event-{sequence}",
        MonotonicStamp("clock", sequence * 10),
        kind, phase, payload, stream,
        mapping.ref if kind in {InputKind.POINTER, InputKind.TOUCH} else None,
        coordinate_space,
    )
    return InputEventEnvelopeV2(event, seat, provenance)


def state_owner_with_device(modality, *, pointer_id=None, device_id="device-1"):
    owner = SeatInputStateOwner()
    provider = ProviderRef("provider-owner", "provider", 1, InputTrustClass.TEST_PROVIDER)
    device = DeviceRef(provider, device_id, 1, "seat-0")
    seat = SeatRef("seat-owner", "seat-0", 1)
    profile = DeviceInputProfile(device, frozenset({modality}), pointer_id)
    assert owner.register_device(profile, seat).status is StateStatus.APPLIED
    input_modality = {
        StateModality.POINTER: InputModality.POINTER,
        StateModality.TOUCH: InputModality.TOUCH,
    }[modality]
    baseline = ModalityBaseline(input_modality, BaselineValidity.COMPLETE)
    control = InputStateResync(
        provider, device, seat, "clock", 1, 1, 1,
        ResyncReason.SYN_DROPPED, (baseline,),
    )
    assert owner.apply_resync(control).status.value == "applied"
    return owner, provider, device, seat


def test_window_hit_uses_exact_projection_and_half_open_edges():
    owner, _, shell, mapping, _, _, scene = scene_bundle()
    hit = owner.hit_test(
        scene, mapping.ref, 0, 0, SpatialModality.POINTER,
        CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert hit.outcome is HitTestOutcome.HIT
    assert hit.target.kind is InteractionTargetKind.WINDOW
    edge = owner.hit_test(
        scene, mapping.ref, 400, 10, SpatialModality.POINTER,
        CoordinateSpace.DISPLAY_LOGICAL.value,
    )
    assert edge.outcome is HitTestOutcome.NO_TARGET


def test_shell_chrome_band_wins_and_block_disposition_occludes():
    _, _, shell, mapping, _, _, _ = scene_bundle()
    chrome = shell_surface_descriptor(shell, mapping, "rail", width=100, height=300,
                                       band=SurfaceBand.SHELL_CHROME, stack_order=1)
    catalog = make_catalog(shell, mapping, extra=(chrome,))
    owner2 = InteractionSceneOwner(owner_id="scene-chrome", generation=1)
    scene2 = publish(owner2, shell, mapping, catalog)
    assert owner2.hit_test(scene2, mapping.ref, 50, 50, SpatialModality.POINTER,
                            CoordinateSpace.DISPLAY_LOGICAL.value).target == chrome.target
    # Reuse a coherent Shell transaction and create a fresh window projection bundle.
    coordinator = new_shell(mapping)
    shell2, _ = commit_shell(coordinator, mapping, records=(window_record(mapping.ref),))
    blocker = shell_surface_descriptor(shell2, mapping, "blocker", width=100, height=300,
                                        band=SurfaceBand.SHELL_OVERLAY, stack_order=100,
                                        disposition=InputDisposition.BLOCK)
    owner3 = InteractionSceneOwner(owner_id="scene-block", generation=1)
    scene3 = publish(owner3, shell2, mapping, make_catalog(shell2, mapping, extra=(blocker,)))
    result = owner3.hit_test(scene3, mapping.ref, 50, 50, SpatialModality.POINTER,
                             CoordinateSpace.DISPLAY_LOGICAL.value)
    assert result.outcome is HitTestOutcome.NO_TARGET
    assert result.reason == "blocked_by_surface"


def test_passthrough_surface_does_not_occlude_underlying_window():
    owner, _, shell, mapping, _, _, _ = scene_bundle()
    overlay = shell_surface_descriptor(
        shell, mapping, "overlay", width=100, height=100,
        band=SurfaceBand.SHELL_OVERLAY, stack_order=100,
        disposition=InputDisposition.PASSTHROUGH,
    )
    owner2 = InteractionSceneOwner(owner_id="scene-pass", generation=1)
    scene = publish(owner2, shell, mapping, make_catalog(shell, mapping, extra=(overlay,)))
    hit = owner2.hit_test(scene, mapping.ref, 50, 50, SpatialModality.POINTER,
                          CoordinateSpace.DISPLAY_LOGICAL.value)
    assert hit.outcome is HitTestOutcome.HIT
    assert hit.target.kind is InteractionTargetKind.WINDOW


def test_spatial_modal_scope_blocks_background_without_reusing_keyboard_focus_scope():
    owner, _, shell, mapping, _, _, _ = scene_bundle()
    modal = shell_surface_descriptor(
        shell, mapping, "modal", x=100, y=100, width=200, height=200,
        band=SurfaceBand.OS_MODAL, stack_order=1,
    )
    scope = InteractionInputScope(
        SHELL, 1, "modal-spatial", 2, 2, True,
        (
            (SpatialModality.POINTER, (modal.target,)),
            (SpatialModality.WHEEL, (modal.target,)),
            (SpatialModality.TOUCH, (modal.target,)),
        ),
        modal.target,
    )
    owner2 = InteractionSceneOwner(owner_id="scene-modal", generation=1)
    scene = publish(owner2, shell, mapping, make_catalog(shell, mapping, extra=(modal,), scope=scope))
    inside = owner2.hit_test(scene, mapping.ref, 150, 150, SpatialModality.POINTER,
                             CoordinateSpace.DISPLAY_LOGICAL.value)
    outside = owner2.hit_test(scene, mapping.ref, 50, 50, SpatialModality.POINTER,
                              CoordinateSpace.DISPLAY_LOGICAL.value)
    assert inside.target == modal.target
    assert outside.outcome is HitTestOutcome.NO_TARGET
    assert outside.reason == "modal_background_blocked"


def test_composer_region_wins_inside_parent_and_parent_remains_outside():
    owner, _, shell, mapping, _, _, scene = scene_bundle()
    window_target = next(d.target for d in make_catalog(shell, mapping).descriptors)
    bounds = LogicalRect(mapping.descriptor.space_id, 20, 20, 50, 50, mapping.ref)
    composer_target = InteractionTargetRef(SHELL, "composer-button", 1,
                                             InteractionTargetKind.COMPOSER_REGION)
    composer = InteractionSurfaceDescriptor(
        composer_target, 1, shell.composition_revision, bounds, (bounds,), (),
        SurfaceBand.APP_CONTENT, 1, ALL_SPATIAL, InputDisposition.TARGET,
        True, window_target, True,
    )
    owner2 = InteractionSceneOwner(owner_id="scene-composer", generation=1)
    scene2 = publish(owner2, shell, mapping, make_catalog(shell, mapping, extra=(composer,)))
    inside = owner2.hit_test(scene2, mapping.ref, 30, 30, SpatialModality.POINTER,
                             CoordinateSpace.DISPLAY_LOGICAL.value)
    outside = owner2.hit_test(scene2, mapping.ref, 10, 10, SpatialModality.POINTER,
                              CoordinateSpace.DISPLAY_LOGICAL.value)
    assert inside.target == composer_target
    assert outside.target == window_target


def test_composer_region_outside_exact_parent_is_rejected():
    _, _, shell, mapping, _, _, _ = scene_bundle()
    window_target = next(d.target for d in make_catalog(shell, mapping).descriptors)
    outside = LogicalRect(mapping.descriptor.space_id, 390, 290, 30, 30, mapping.ref)
    composer = InteractionSurfaceDescriptor(
        InteractionTargetRef(SHELL, "bad-child", 1, InteractionTargetKind.COMPOSER_REGION),
        1, shell.composition_revision, outside, (outside,), (), SurfaceBand.APP_CONTENT,
        1, ALL_SPATIAL, InputDisposition.TARGET, True, window_target, False,
    )
    owner = InteractionSceneOwner(owner_id="scene-bad-child", generation=1)
    receipt = owner.publish_scene(shell, mapping, make_catalog(shell, mapping, extra=(composer,)))
    assert receipt.status is SceneStatus.REJECTED
    assert owner.snapshot() is None


def test_equal_priority_overlapping_roots_are_ambiguous_not_alphabetical():
    _, _, shell, mapping, _, _, _ = scene_bundle()
    a = shell_surface_descriptor(shell, mapping, "surface-a", x=0, y=0, width=100, height=100,
                                  band=SurfaceBand.SHELL_OVERLAY, stack_order=20)
    b = shell_surface_descriptor(shell, mapping, "surface-b", x=0, y=0, width=100, height=100,
                                  band=SurfaceBand.SHELL_OVERLAY, stack_order=20)
    owner = InteractionSceneOwner(owner_id="scene-ambiguous", generation=1)
    scene = publish(owner, shell, mapping, make_catalog(shell, mapping, extra=(a, b)))
    hit = owner.hit_test(scene, mapping.ref, 50, 50, SpatialModality.POINTER,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    assert hit.outcome is HitTestOutcome.NO_TARGET
    assert hit.reason == "ambiguous_overlap"


def test_mapping_mismatch_is_stale_and_normalized_is_deferred():
    owner, _, _, mapping, _, _, scene = scene_bundle()
    wrong_mapping = DisplayMappingRef(DISPLAY, "display-1", 2)
    stale = owner.hit_test(scene, wrong_mapping, 10, 10, SpatialModality.POINTER,
                           CoordinateSpace.DISPLAY_LOGICAL.value)
    normalized = owner.hit_test(scene, mapping.ref, 10, 10, SpatialModality.POINTER,
                                CoordinateSpace.NORMALIZED.value)
    assert stale.outcome is HitTestOutcome.STALE
    assert stale.display_mapping == scene.display_mapping
    assert normalized.outcome is HitTestOutcome.DEFERRED
    assert normalized.reason == "normalized_coordinate_transform_undefined"


def test_missing_eligible_window_descriptor_rejects_whole_candidate():
    _, _, shell, mapping, _, _, _ = scene_bundle()
    catalog = make_catalog(shell, mapping, include_windows=False)
    owner = InteractionSceneOwner(owner_id="scene-missing-window", generation=1)
    receipt = owner.publish_scene(shell, mapping, catalog)
    assert receipt.status is SceneStatus.REJECTED
    assert owner.snapshot() is None


def test_target_object_generation_is_separate_from_window_manager_owner_generation():
    mapping = mapping_snapshot()
    coordinator = new_shell(mapping)
    shell, _ = commit_shell(
        coordinator, mapping, records=(window_record(mapping.ref, generation=7),),
        wm_owner_generation=2,
    )
    descriptor = window_descriptor(shell.displays[0].projections[0])
    assert descriptor.target.generation == 7
    assert descriptor.target_owner_generation == 2
    owner = InteractionSceneOwner(owner_id="scene-generation-domains", generation=1)
    scene = publish(owner, shell, mapping, make_catalog(shell, mapping, extra=()))
    assert scene.revision == 1


def test_target_object_generation_cannot_be_resurrected_after_removal():
    mapping = mapping_snapshot()
    coordinator = new_shell(mapping)
    owner = InteractionSceneOwner(owner_id="scene-target-highwater", generation=1)
    shell1, _ = commit_shell(coordinator, mapping, records=(window_record(mapping.ref),), sequence=1)
    publish(owner, shell1, mapping, make_catalog(shell1, mapping))
    shell2, _ = commit_shell(coordinator, mapping, records=(), wm_revision=2, sequence=2)
    publish(owner, shell2, mapping, make_catalog(shell2, mapping))
    shell3, _ = commit_shell(coordinator, mapping, records=(window_record(mapping.ref),),
                             wm_revision=3, sequence=3)
    stale = owner.publish_scene(shell3, mapping, make_catalog(shell3, mapping))
    assert stale.status is SceneStatus.STALE
    shell4, _ = commit_shell(coordinator, mapping, records=(window_record(mapping.ref, generation=2),),
                             wm_revision=4, sequence=4)
    assert owner.publish_scene(shell4, mapping, make_catalog(shell4, mapping)).status is SceneStatus.APPLIED


def test_scene_owner_rejects_raised_limits():
    with pytest.raises(InteractionSceneError):
        SceneLimits(max_surfaces=257)
    limits = SceneLimits(max_surfaces=2, max_active_bindings=1)
    assert limits.max_surfaces == 2
    assert limits.max_active_bindings == 1


def test_pointer_capture_is_begin_only_and_stream_updates_never_retarget():
    owner, _, shell, mapping, _, _, scene = scene_bundle()
    state_owner, provider, device, seat = state_owner_with_device(
        StateModality.POINTER, pointer_id="mouse"
    )
    stream = InputStreamRef(device, "button-press", 1)
    begin = event_envelope(
        provider, device, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("mouse", 20, 20, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    begin_receipt = state_owner.apply_event(begin)
    assert begin_receipt.status is StateStatus.APPLIED
    begin_hit = owner.hit_test(scene, mapping.ref, 20, 20, SpatialModality.POINTER,
                               CoordinateSpace.DISPLAY_LOGICAL.value)
    grant = owner.issue_pointer_capture_grant(begin, begin_receipt, begin_hit)
    assert grant.status is CaptureGrantStatus.ISSUED
    assert isinstance(grant.grant, InteractionCaptureGrant)

    update = event_envelope(
        provider, device, seat, 3, InputKind.POINTER, InputPhase.UPDATE,
        PointerPayload("mouse", 1500, 900, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    update_receipt = state_owner.apply_event(update)
    assert update_receipt.status is StateStatus.APPLIED
    captured = owner.resolve_pointer_capture(update, update_receipt)
    assert captured.outcome is HitTestOutcome.HIT
    assert captured.target == begin_hit.target
    assert captured.reason == "captured_stream_binding"

    end = event_envelope(
        provider, device, seat, 4, InputKind.POINTER, InputPhase.END,
        PointerPayload("mouse", 1500, 900, ()),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    end_receipt = state_owner.apply_event(end)
    assert end_receipt.status is StateStatus.APPLIED
    assert owner.resolve_pointer_capture(end, end_receipt).target == begin_hit.target
    assert owner.capture_grants == ()


def test_pointer_capture_rejects_stale_scene_provenance():
    owner, _, shell, mapping, _, _, scene = scene_bundle()
    state_owner, provider, device, seat = state_owner_with_device(
        StateModality.POINTER, pointer_id="mouse"
    )
    stream = InputStreamRef(device, "button-press", 1)
    event = event_envelope(
        provider, device, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("mouse", 20, 20, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream, scene_revision=0,
    )
    receipt = state_owner.apply_event(event)
    hit = owner.hit_test(scene, mapping.ref, 20, 20, SpatialModality.POINTER,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    result = owner.issue_pointer_capture_grant(event, receipt, hit)
    assert result.status is CaptureGrantStatus.STALE
    assert owner.capture_grants == ()


def test_touch_binding_is_stable_and_scene_transaction_replacement_fences_it():
    owner, coordinator, shell, mapping, state, _, scene = scene_bundle()
    state_owner, provider, device, seat = state_owner_with_device(StateModality.TOUCH)
    stream = InputStreamRef(device, "finger-1", 1)
    begin = event_envelope(
        provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("finger-1", 20, 20),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    begin_receipt = state_owner.apply_event(begin)
    hit = owner.hit_test(scene, mapping.ref, 20, 20, SpatialModality.TOUCH,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    bound = owner.bind_touch_begin(begin, begin_receipt, hit)
    assert bound.status is TouchBindingStatus.BOUND

    update = event_envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.UPDATE,
        TouchPayload("finger-1", 1500, 900),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    update_receipt = state_owner.apply_event(update)
    resolved = owner.resolve_touch_binding(update, update_receipt)
    assert resolved.outcome is HitTestOutcome.HIT
    assert resolved.target == hit.target

    shell2, _ = commit_shell(
        coordinator, mapping, records=state.windows, wm_revision=2, sequence=2
    )
    scene2 = owner.snapshot()
    catalog2 = make_catalog(shell2, mapping)
    receipt = owner.publish_scene(shell2, mapping, catalog2)
    assert receipt.status is SceneStatus.APPLIED
    assert owner.snapshot().revision == scene2.revision + 1
    assert owner.touch_bindings == ()
    assert len(owner.fences) == 1
    assert owner.fences[0].cancellation.reason.value == "explicit"
    assert len(state_owner.snapshot(seat).active_contacts) == 1

    fences = owner.read_fences(after_generation=0)
    assert len(fences) == 1
    assert owner.acknowledge_fences(fences[0].fence_generation).status is SceneStatus.APPLIED
    assert owner.fences == ()
    assert owner.acknowledged_fence_generation == 1


def test_upstream_state_loss_fence_clears_exact_touch_binding_without_fabricating_end():
    owner, _, shell, mapping, _, _, scene = scene_bundle()
    state_owner, provider, device, seat = state_owner_with_device(StateModality.TOUCH)
    stream = InputStreamRef(device, "finger-1", 1)
    begin = event_envelope(
        provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("finger-1", 20, 20),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    receipt = state_owner.apply_event(begin)
    hit = owner.hit_test(scene, mapping.ref, 20, 20, SpatialModality.TOUCH,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    assert owner.bind_touch_begin(begin, receipt, hit).status is TouchBindingStatus.BOUND
    # A resync fences the active contact; it does not synthesize an InputEvent END.
    control = InputStateResync(
        provider, device, seat, "clock", 3, 3, 2, ResyncReason.SYN_DROPPED,
        (ModalityBaseline(InputModality.TOUCH, BaselineValidity.UNKNOWN),),
    )
    assert state_owner.apply_resync(control).status.value == "applied"
    state_fence = state_owner.fences[-1]
    assert state_fence.cancellation.reason.value == "upstream_state_loss"
    assert owner.apply_upstream_state_fence(state_fence).status is SceneStatus.APPLIED
    assert owner.touch_bindings == ()
    assert owner.fences == ()


def test_scene_fence_capacity_backpressure_leaves_scene_and_bindings_unchanged():
    mapping = mapping_snapshot()
    coordinator = new_shell(mapping)
    shell, _ = commit_shell(
        coordinator, mapping,
        records=(window_record(mapping.ref),),
    )
    owner = InteractionSceneOwner(
        owner_id="scene-fence-backpressure", generation=1,
        limits=SceneLimits(max_fences=1, max_active_bindings=4),
    )
    scene = publish(owner, shell, mapping, make_catalog(shell, mapping))
    state_owner, provider, device, seat = state_owner_with_device(StateModality.TOUCH)
    streams = (InputStreamRef(device, "finger-1", 1), InputStreamRef(device, "finger-2", 1))
    for index, stream in enumerate(streams, start=2):
        event = event_envelope(
            provider, device, seat, index, InputKind.TOUCH, InputPhase.BEGIN,
            TouchPayload(stream.stream_id, 20 + index, 20),
            shell=shell, mapping=mapping, scene=scene, stream=stream,
        )
        receipt = state_owner.apply_event(event)
        hit = owner.hit_test(scene, mapping.ref, 20 + index, 20, SpatialModality.TOUCH,
                             CoordinateSpace.DISPLAY_LOGICAL.value)
        assert owner.bind_touch_begin(event, receipt, hit).status is TouchBindingStatus.BOUND

    shell2, _ = commit_shell(
        coordinator, mapping, records=(window_record(mapping.ref),),
        wm_revision=2, sequence=2,
    )
    before_revision = owner.revision
    before_scene = owner.snapshot()
    result = owner.publish_scene(shell2, mapping, make_catalog(shell2, mapping))
    assert result.status is SceneStatus.BACKPRESSURE
    assert owner.revision == before_revision
    assert owner.snapshot() == before_scene
    assert len(owner.touch_bindings) == 2
    assert owner.fences == ()


def test_scene_shutdown_emits_typed_fences_and_closes_owner():
    owner, _, shell, mapping, _, _, scene = scene_bundle()
    state_owner, provider, device, seat = state_owner_with_device(StateModality.TOUCH)
    stream = InputStreamRef(device, "finger-1", 1)
    begin = event_envelope(
        provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("finger-1", 20, 20),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    receipt = state_owner.apply_event(begin)
    hit = owner.hit_test(scene, mapping.ref, 20, 20, SpatialModality.TOUCH,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    owner.bind_touch_begin(begin, receipt, hit)
    assert owner.shutdown().status is SceneStatus.APPLIED
    assert owner.snapshot() is None
    assert owner.fences[0].cancellation.reason.value == "shutdown"
    assert owner.publish_scene(shell, mapping, make_catalog(shell, mapping)).status is SceneStatus.REJECTED


def test_exact_shell_transaction_and_mapping_stamps_are_required():
    owner, coordinator, shell, mapping, state, catalog, _ = scene_bundle()
    uncommitted = coordinator.make_transaction_ref(
        transaction_id="uncommitted", transaction_sequence=2,
        idempotency_key="uncommitted-idem", wm_state=state,
        mapping_snapshot=mapping,
    )
    mismatched_catalog = replace(catalog, shell_transaction=uncommitted)
    assert owner.publish_scene(shell, mapping, mismatched_catalog).status is SceneStatus.REJECTED
    changed_mapping = replace(mapping, revision=mapping.revision + 1)
    assert owner.publish_scene(shell, changed_mapping, catalog).status is SceneStatus.REJECTED
    assert owner.revision == 1


def test_exact_shell_rail_and_tray_remain_distinct_targets():
    mapping = mapping_snapshot()
    coordinator = new_shell(mapping)
    shell, _ = commit_shell(coordinator, mapping, records=())
    rail = shell_surface_descriptor(
        shell, mapping, "SystemRail", x=0, y=0, width=100, height=300,
        band=SurfaceBand.SHELL_CHROME, stack_order=20,
    )
    tray = shell_surface_descriptor(
        shell, mapping, "SystemTray", x=100, y=0, width=100, height=300,
        band=SurfaceBand.SHELL_CHROME, stack_order=19,
    )
    owner = InteractionSceneOwner(owner_id="scene-shell-surfaces", generation=1)
    scene = publish(owner, shell, mapping, make_catalog(shell, mapping, extra=(rail, tray)))
    rail_hit = owner.hit_test(scene, mapping.ref, 50, 50, SpatialModality.POINTER,
                              CoordinateSpace.DISPLAY_LOGICAL.value)
    tray_hit = owner.hit_test(scene, mapping.ref, 150, 50, SpatialModality.POINTER,
                              CoordinateSpace.DISPLAY_LOGICAL.value)
    assert rail_hit.target == rail.target
    assert tray_hit.target == tray.target
    assert rail_hit.target != tray_hit.target


def test_clip_rectangles_limit_hit_region_without_visual_inference():
    _, _, shell, mapping, _, _, _ = scene_bundle()
    clip = LogicalRect(mapping.descriptor.space_id, 0, 0, 50, 100, mapping.ref)
    clipped = shell_surface_descriptor(
        shell, mapping, "clipped-overlay", width=100, height=100,
        band=SurfaceBand.SHELL_OVERLAY, stack_order=100, clips=(clip,),
    )
    owner = InteractionSceneOwner(owner_id="scene-clips", generation=1)
    scene = publish(owner, shell, mapping, make_catalog(shell, mapping, extra=(clipped,)))
    inside = owner.hit_test(scene, mapping.ref, 25, 50, SpatialModality.POINTER,
                            CoordinateSpace.DISPLAY_LOGICAL.value)
    outside = owner.hit_test(scene, mapping.ref, 75, 50, SpatialModality.POINTER,
                             CoordinateSpace.DISPLAY_LOGICAL.value)
    assert inside.target == clipped.target
    assert outside.target.kind is InteractionTargetKind.WINDOW


def test_exact_duplicate_scene_publication_is_idempotent_and_old_scene_is_stale():
    owner, coordinator, shell, mapping, state, catalog, scene1 = scene_bundle()
    duplicate = owner.publish_scene(shell, mapping, catalog)
    assert duplicate.status is SceneStatus.DUPLICATE
    assert owner.revision == 1
    shell2, _ = commit_shell(
        coordinator, mapping, records=state.windows, wm_revision=2, sequence=2
    )
    scene2_receipt = owner.publish_scene(shell2, mapping, make_catalog(shell2, mapping))
    assert scene2_receipt.status is SceneStatus.APPLIED
    stale = owner.hit_test(scene1, mapping.ref, 10, 10, SpatialModality.POINTER,
                           CoordinateSpace.DISPLAY_LOGICAL.value)
    assert stale.outcome is HitTestOutcome.STALE
    assert stale.target is None


def test_pointer_capture_is_not_granted_when_surface_disallows_it():
    _, _, shell, mapping, _, _, _ = scene_bundle()
    projection = shell.displays[0].projections[0]
    no_capture = window_descriptor(projection, capture_allowed=False)
    owner = InteractionSceneOwner(owner_id="scene-no-capture", generation=1)
    catalog = make_catalog(shell, mapping, extra=(no_capture,), include_windows=False)
    scene = publish(owner, shell, mapping, catalog)
    state_owner, provider, device, seat = state_owner_with_device(
        StateModality.POINTER, pointer_id="mouse"
    )
    stream = InputStreamRef(device, "button-press", 1)
    event = event_envelope(
        provider, device, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("mouse", 20, 20, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    receipt = state_owner.apply_event(event)
    hit = owner.hit_test(scene, mapping.ref, 20, 20, SpatialModality.POINTER,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    result = owner.issue_pointer_capture_grant(event, receipt, hit)
    assert result.status is CaptureGrantStatus.NOT_ELIGIBLE
    assert owner.capture_grants == ()


def test_pointer_capture_is_fenced_when_mapping_generation_changes():
    owner, coordinator, shell, mapping, _, _, scene = scene_bundle()
    state_owner, provider, device, seat = state_owner_with_device(
        StateModality.POINTER, pointer_id="mouse"
    )
    stream = InputStreamRef(device, "button-press", 1)
    begin = event_envelope(
        provider, device, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("mouse", 20, 20, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    state_receipt = state_owner.apply_event(begin)
    hit = owner.hit_test(scene, mapping.ref, 20, 20, SpatialModality.POINTER,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    assert owner.issue_pointer_capture_grant(begin, state_receipt, hit).status is CaptureGrantStatus.ISSUED

    mapping2 = mapping_snapshot(generation=2, revision=2)
    shell2, _ = commit_shell(
        coordinator, mapping2, records=(window_record(mapping2.ref),),
        wm_revision=2, sequence=2,
    )
    result = owner.publish_scene(shell2, mapping2, make_catalog(shell2, mapping2))
    assert result.status is SceneStatus.APPLIED
    assert owner.capture_grants == ()
    assert owner.fences[-1].cancellation.reason.value == "mapping_changed"


def test_pointer_capture_is_fenced_by_spatial_modal_preemption():
    owner, coordinator, shell, mapping, state, _, scene = scene_bundle()
    state_owner, provider, device, seat = state_owner_with_device(
        StateModality.POINTER, pointer_id="mouse"
    )
    stream = InputStreamRef(device, "button-press", 1)
    begin = event_envelope(
        provider, device, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("mouse", 20, 20, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    state_receipt = state_owner.apply_event(begin)
    hit = owner.hit_test(scene, mapping.ref, 20, 20, SpatialModality.POINTER,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    assert owner.issue_pointer_capture_grant(begin, state_receipt, hit).status is CaptureGrantStatus.ISSUED

    shell2, _ = commit_shell(
        coordinator, mapping, records=state.windows, wm_revision=2, sequence=2
    )
    modal = shell_surface_descriptor(
        shell2, mapping, "modal", x=100, y=100, width=200, height=200,
        band=SurfaceBand.OS_MODAL, stack_order=100,
    )
    scope = InteractionInputScope(
        SHELL, 1, "spatial-modal", 2, 2, True,
        (
            (SpatialModality.POINTER, (modal.target,)),
            (SpatialModality.WHEEL, (modal.target,)),
            (SpatialModality.TOUCH, (modal.target,)),
        ),
        modal.target,
    )
    result = owner.publish_scene(
        shell2, mapping, make_catalog(shell2, mapping, extra=(modal,), scope=scope)
    )
    assert result.status is SceneStatus.APPLIED
    assert owner.capture_grants == ()
    assert owner.fences[-1].cancellation.reason.value == "modal_preemption"


def test_pointer_capture_survives_unrelated_scene_update_without_rehit():
    owner, coordinator, shell, mapping, state, _, scene = scene_bundle()
    state_owner, provider, device, seat = state_owner_with_device(
        StateModality.POINTER, pointer_id="mouse"
    )
    stream = InputStreamRef(device, "button-press", 1)
    begin = event_envelope(
        provider, device, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("mouse", 20, 20, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    begin_receipt = state_owner.apply_event(begin)
    hit = owner.hit_test(scene, mapping.ref, 20, 20, SpatialModality.POINTER,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    assert owner.issue_pointer_capture_grant(begin, begin_receipt, hit).status is CaptureGrantStatus.ISSUED

    shell2, _ = commit_shell(
        coordinator, mapping, records=state.windows, wm_revision=2, sequence=2
    )
    scene2 = publish(owner, shell2, mapping, make_catalog(shell2, mapping))
    assert len(owner.capture_grants) == 1
    update = event_envelope(
        provider, device, seat, 3, InputKind.POINTER, InputPhase.UPDATE,
        PointerPayload("mouse", 1500, 900, ("primary",)),
        shell=shell2, mapping=mapping, scene=scene2, stream=stream,
    )
    update_receipt = state_owner.apply_event(update)
    resolved = owner.resolve_pointer_capture(update, update_receipt)
    assert resolved.outcome is HitTestOutcome.HIT
    assert resolved.target == hit.target


def test_touch_binding_rejects_contact_id_change_even_with_forged_receipt():
    owner, _, shell, mapping, _, _, scene = scene_bundle()
    state_owner, provider, device, seat = state_owner_with_device(StateModality.TOUCH)
    stream = InputStreamRef(device, "finger-1", 1)
    begin = event_envelope(
        provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("finger-1", 20, 20),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    receipt = state_owner.apply_event(begin)
    hit = owner.hit_test(scene, mapping.ref, 20, 20, SpatialModality.TOUCH,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    assert owner.bind_touch_begin(begin, receipt, hit).status is TouchBindingStatus.BOUND
    changed = event_envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.UPDATE,
        TouchPayload("another-contact", 30, 30),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    from runtime.seat_input_state import SeatInputStateReceipt
    forged = SeatInputStateReceipt(
        StateStatus.APPLIED, device, changed.event.event_id, 3, 99, 0,
        "synthetic-test", seat, state_owner.identity,
    )
    result = owner.resolve_touch_binding(changed, forged)
    assert result.outcome is HitTestOutcome.STALE
    assert result.reason == "touch_contact_stream_mismatch"


def test_window_manager_generation_highwater_is_retained_even_without_visible_windows():
    mapping = mapping_snapshot()
    coordinator = new_shell(mapping)
    owner = InteractionSceneOwner(owner_id="scene-owner-generation-ledger", generation=1)
    shell1, _ = commit_shell(
        coordinator, mapping, records=(window_record(mapping.ref),),
        wm_owner_generation=1, wm_revision=1, sequence=1,
    )
    publish(owner, shell1, mapping, make_catalog(shell1, mapping))
    shell2, _ = commit_shell(
        coordinator, mapping, records=(), wm_owner_generation=2,
        wm_revision=1, sequence=2,
    )
    publish(owner, shell2, mapping, make_catalog(shell2, mapping))
    # The WindowManager generation 2 was observed in the transaction even though
    # it had no visible windows and therefore no Window target descriptors. Build
    # a later synthetic immutable snapshot carrying the old generation 1 stamp.
    regressed_coordinator = new_shell(mapping)
    base, _ = commit_shell(
        regressed_coordinator, mapping,
        records=(window_record(mapping.ref, generation=2),),
        wm_owner_generation=1, wm_revision=2, sequence=1,
    )
    old_generation_tx = replace(
        base.latest_transaction, transaction_id="synthetic-old-owner-generation",
        transaction_sequence=3, idempotency_key="synthetic-old-owner-generation-idem",
    )
    shell3 = replace(base, composition_revision=3, latest_transaction=old_generation_tx)
    result = owner.publish_scene(shell3, mapping, make_catalog(shell3, mapping))
    assert result.status is SceneStatus.STALE


def test_focus_scope_identity_replacement_fences_existing_pointer_capture():
    owner, coordinator, shell, mapping, state, _, scene = scene_bundle()
    state_owner, provider, device, seat = state_owner_with_device(
        StateModality.POINTER, pointer_id="mouse"
    )
    stream = InputStreamRef(device, "button-press", 1)
    begin = event_envelope(
        provider, device, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("mouse", 20, 20, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    receipt = state_owner.apply_event(begin)
    hit = owner.hit_test(scene, mapping.ref, 20, 20, SpatialModality.POINTER,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    assert owner.issue_pointer_capture_grant(begin, receipt, hit).status is CaptureGrantStatus.ISSUED

    shell2, _ = commit_shell(
        coordinator, mapping, records=state.windows, wm_revision=2, sequence=2
    )
    replacement_focus = replace(
        shell2.focus_scope, scope_id="replacement-scope",
        scope_generation=shell2.focus_scope.scope_generation + 1,
        revision=shell2.focus_scope.revision + 1,
    )
    shell2 = replace(shell2, focus_scope=replacement_focus)
    result = owner.publish_scene(shell2, mapping, make_catalog(shell2, mapping))
    assert result.status is SceneStatus.APPLIED
    assert owner.capture_grants == ()
    assert owner.fences[-1].cancellation.reason.value == "modal_preemption"


def test_os_critical_surface_cannot_be_configured_as_passthrough():
    _, _, shell, mapping, _, _, _ = scene_bundle(window=False)
    with pytest.raises(InteractionSceneError):
        shell_surface_descriptor(
            shell, mapping, "critical", band=SurfaceBand.OS_CRITICAL,
            disposition=InputDisposition.PASSTHROUGH,
        )


def test_surface_descriptor_exposes_exact_target_owner_stamp_only_for_current_scene():
    owner, coordinator, shell, mapping, state, _, scene1 = scene_bundle()
    hit = owner.hit_test(scene1, mapping.ref, 20, 20, SpatialModality.POINTER,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    descriptor = owner.surface_descriptor(scene1, hit.target)
    assert descriptor is not None
    assert descriptor.target == hit.target
    assert descriptor.target_owner_generation == 1
    assert descriptor.target_owner_revision == shell.latest_transaction.source_revision

    shell2, _ = commit_shell(
        coordinator, mapping, records=state.windows, wm_revision=2, sequence=2
    )
    scene2 = publish(owner, shell2, mapping, make_catalog(shell2, mapping))
    assert owner.surface_descriptor(scene1, hit.target) is None
    assert owner.surface_descriptor(scene2, hit.target).target_owner_revision == 2


def test_blocking_modal_must_keep_visible_os_modal_and_critical_surfaces_in_allowlist():
    mapping = mapping_snapshot()
    coordinator = new_shell(mapping)
    shell, _ = commit_shell(coordinator, mapping, records=())
    modal = shell_surface_descriptor(
        shell, mapping, "modal", x=100, y=100, width=300, height=300,
        band=SurfaceBand.OS_MODAL, stack_order=10,
    )
    critical = shell_surface_descriptor(
        shell, mapping, "critical", x=150, y=150, width=100, height=100,
        band=SurfaceBand.OS_CRITICAL, stack_order=1,
    )
    incomplete = InteractionInputScope(
        SHELL, 1, "modal", 1, 1, True,
        (
            (SpatialModality.POINTER, (modal.target,)),
            (SpatialModality.WHEEL, (modal.target,)),
            (SpatialModality.TOUCH, (modal.target,)),
        ),
        modal.target,
    )
    owner = InteractionSceneOwner(owner_id="scene-critical-modal", generation=1)
    rejected = owner.publish_scene(
        shell, mapping, make_catalog(shell, mapping, extra=(modal, critical), scope=incomplete)
    )
    assert rejected.status is SceneStatus.REJECTED

    complete = InteractionInputScope(
        SHELL, 1, "modal", 1, 1, True,
        (
            (SpatialModality.POINTER, (modal.target, critical.target)),
            (SpatialModality.WHEEL, (modal.target, critical.target)),
            (SpatialModality.TOUCH, (modal.target, critical.target)),
        ),
        modal.target,
    )
    scene = publish(owner, shell, mapping,
                    make_catalog(shell, mapping, extra=(modal, critical), scope=complete))
    hit = owner.hit_test(scene, mapping.ref, 175, 175, SpatialModality.POINTER,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    assert hit.target == critical.target


def test_window_manager_source_revision_highwater_is_retained_without_window_targets():
    mapping = mapping_snapshot()
    coordinator = new_shell(mapping)
    owner = InteractionSceneOwner(owner_id="scene-source-revision-ledger", generation=1)
    shell1, _ = commit_shell(
        coordinator, mapping, records=(window_record(mapping.ref),),
        wm_revision=2, sequence=1,
    )
    publish(owner, shell1, mapping, make_catalog(shell1, mapping))
    shell2, _ = commit_shell(
        coordinator, mapping, records=(), wm_revision=3, sequence=2,
    )
    publish(owner, shell2, mapping, make_catalog(shell2, mapping))

    regressed_coordinator = new_shell(mapping)
    base, _ = commit_shell(
        regressed_coordinator, mapping,
        records=(window_record(mapping.ref, generation=2),),
        wm_revision=2, sequence=1,
    )
    regressed_tx = replace(
        base.latest_transaction, transaction_id="synthetic-old-wm-revision",
        transaction_sequence=3, idempotency_key="synthetic-old-wm-revision-idem",
    )
    regressed_shell = replace(base, composition_revision=3, latest_transaction=regressed_tx)
    result = owner.publish_scene(
        regressed_shell, mapping, make_catalog(regressed_shell, mapping)
    )
    assert result.status is SceneStatus.STALE


def test_exact_mapping_invalidation_fences_bindings_and_retires_scene_owner():
    owner, _, shell, mapping, _, catalog, scene = scene_bundle()
    state_owner, provider, device, seat = state_owner_with_device(
        StateModality.POINTER, pointer_id="mouse"
    )
    stream = InputStreamRef(device, "button-press", 1)
    begin = event_envelope(
        provider, device, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("mouse", 20, 20, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    receipt = state_owner.apply_event(begin)
    hit = owner.hit_test(scene, mapping.ref, 20, 20, SpatialModality.POINTER,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    assert owner.issue_pointer_capture_grant(begin, receipt, hit).status is CaptureGrantStatus.ISSUED

    wrong = DisplayMappingRef(DISPLAY, "display-1", 99)
    assert owner.invalidate_mapping(wrong).status is SceneStatus.STALE
    assert owner.snapshot() == scene
    result = owner.invalidate_mapping(mapping.ref)
    assert result.status is SceneStatus.APPLIED
    assert owner.snapshot() is None
    assert owner.capture_grants == ()
    assert owner.fences[-1].cancellation.reason.value == "mapping_changed"
    assert owner.publish_scene(shell, mapping, catalog).status is SceneStatus.REJECTED


def test_hidden_window_projection_is_excluded_and_cannot_receive_a_descriptor():
    mapping = mapping_snapshot()
    coordinator = new_shell(mapping)
    hidden = window_record(mapping.ref, visibility=WindowVisibility.HIDDEN)
    shell, _ = commit_shell(coordinator, mapping, records=(hidden,))
    projection = shell.displays[0].projections[0]
    assert not projection.composition_eligible
    owner = InteractionSceneOwner(owner_id="scene-hidden-window", generation=1)
    scene = publish(owner, shell, mapping, make_catalog(shell, mapping))
    hit = owner.hit_test(scene, mapping.ref, 20, 20, SpatialModality.POINTER,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    assert hit.outcome is HitTestOutcome.NO_TARGET

    stale_descriptor = window_descriptor(projection)
    rejected = InteractionSceneOwner(owner_id="scene-hidden-window-descriptor", generation=1)
    result = rejected.publish_scene(
        shell, mapping, make_catalog(shell, mapping, extra=(stale_descriptor,), include_windows=False)
    )
    assert result.status is SceneStatus.REJECTED


def test_display_mapping_snapshot_content_cannot_change_without_revision():
    owner, coordinator, shell, mapping, state, _, _ = scene_bundle()
    shell2, _ = commit_shell(
        coordinator, mapping, records=state.windows, wm_revision=2, sequence=2
    )
    unversioned_change = replace(mapping, source_revision=mapping.source_revision + 1)
    catalog2 = make_catalog(shell2, unversioned_change)
    result = owner.publish_scene(shell2, unversioned_change, catalog2)
    assert result.status is SceneStatus.REJECTED
    assert owner.revision == 1


def test_scene_fence_acknowledgement_requires_delivered_contiguous_prefix():
    owner, coordinator, shell, mapping, state, _, scene = scene_bundle()
    state_owner, provider, device, seat = state_owner_with_device(StateModality.TOUCH)
    stream = InputStreamRef(device, "finger-1", 1)
    begin = event_envelope(
        provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("finger-1", 20, 20),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    receipt = state_owner.apply_event(begin)
    hit = owner.hit_test(scene, mapping.ref, 20, 20, SpatialModality.TOUCH,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    owner.bind_touch_begin(begin, receipt, hit)
    shell2, _ = commit_shell(
        coordinator, mapping, records=state.windows, wm_revision=2, sequence=2
    )
    owner.publish_scene(shell2, mapping, make_catalog(shell2, mapping))
    assert owner.acknowledge_fences(1).status is SceneStatus.REJECTED
    batch = owner.read_fences(after_generation=0, limit=1)
    assert len(batch) == 1
    assert owner.acknowledge_fences(1).status is SceneStatus.APPLIED
    assert owner.read_fences(after_generation=1) == ()


def test_os_critical_band_outranks_os_modal_and_lower_shell_bands():
    mapping = mapping_snapshot()
    coordinator = new_shell(mapping)
    shell, _ = commit_shell(coordinator, mapping, records=())
    modal = shell_surface_descriptor(
        shell, mapping, "modal", x=0, y=0, width=200, height=200,
        band=SurfaceBand.OS_MODAL, stack_order=100,
    )
    critical = shell_surface_descriptor(
        shell, mapping, "critical", x=50, y=50, width=100, height=100,
        band=SurfaceBand.OS_CRITICAL, stack_order=1,
    )
    owner = InteractionSceneOwner(owner_id="scene-critical-priority", generation=1)
    scene = publish(owner, shell, mapping, make_catalog(shell, mapping, extra=(modal, critical)))
    hit = owner.hit_test(scene, mapping.ref, 75, 75, SpatialModality.POINTER,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    assert hit.target == critical.target


def test_wheel_hit_test_is_fresh_and_does_not_inherit_pointer_capture():
    _, _, shell, mapping, _, _, _ = scene_bundle()
    overlay = shell_surface_descriptor(
        shell, mapping, "wheel-overlay", x=100, y=0, width=100, height=100,
        band=SurfaceBand.SHELL_OVERLAY, stack_order=100,
    )
    owner = InteractionSceneOwner(owner_id="scene-wheel-fresh", generation=1)
    scene = publish(owner, shell, mapping, make_catalog(shell, mapping, extra=(overlay,)))
    state_owner, provider, device, seat = state_owner_with_device(
        StateModality.POINTER, pointer_id="mouse"
    )
    stream = InputStreamRef(device, "button-press", 1)
    begin = event_envelope(
        provider, device, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("mouse", 20, 20, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    receipt = state_owner.apply_event(begin)
    pointer_hit = owner.hit_test(scene, mapping.ref, 20, 20, SpatialModality.POINTER,
                                 CoordinateSpace.DISPLAY_LOGICAL.value)
    assert owner.issue_pointer_capture_grant(begin, receipt, pointer_hit).status is CaptureGrantStatus.ISSUED
    wheel_hit = owner.hit_test(scene, mapping.ref, 150, 50, SpatialModality.WHEEL,
                               CoordinateSpace.DISPLAY_LOGICAL.value)
    assert pointer_hit.target.kind is InteractionTargetKind.WINDOW
    assert wheel_hit.target == overlay.target
    assert owner.capture_grants[0].target == pointer_hit.target


def test_descriptor_and_scene_snapshots_are_immutable_and_catalog_order_is_deterministic():
    from dataclasses import FrozenInstanceError

    _, _, shell, mapping, _, _, _ = scene_bundle()
    rail = shell_surface_descriptor(
        shell, mapping, "rail", x=0, y=0, width=100, height=100,
        band=SurfaceBand.SHELL_CHROME, stack_order=10,
    )
    tray = shell_surface_descriptor(
        shell, mapping, "tray", x=100, y=0, width=100, height=100,
        band=SurfaceBand.SHELL_CHROME, stack_order=9,
    )
    owner = InteractionSceneOwner(owner_id="scene-deterministic", generation=1)
    catalog = make_catalog(shell, mapping, extra=(rail, tray))
    scene = publish(owner, shell, mapping, catalog)
    with pytest.raises(FrozenInstanceError):
        rail.stack_order = 999
    with pytest.raises(FrozenInstanceError):
        scene.revision = 999

    reversed_catalog = make_catalog(shell, mapping, extra=(tray, rail))
    assert owner.publish_scene(shell, mapping, reversed_catalog).status is SceneStatus.DUPLICATE
    assert owner.hit_test(scene, mapping.ref, 25, 25, SpatialModality.POINTER,
                          CoordinateSpace.DISPLAY_LOGICAL.value).target == rail.target
    assert owner.hit_test(scene, mapping.ref, 125, 25, SpatialModality.POINTER,
                          CoordinateSpace.DISPLAY_LOGICAL.value).target == tray.target


def test_fence_generation_order_is_canonical_not_binding_insertion_order():
    owner, _, shell, mapping, _, _, scene = scene_bundle()
    state_owner, provider, device, seat = state_owner_with_device(StateModality.TOUCH)
    for sequence, contact_id in ((2, "z-finger"), (3, "a-finger")):
        stream = InputStreamRef(device, contact_id, 1)
        event = event_envelope(
            provider, device, seat, sequence, InputKind.TOUCH, InputPhase.BEGIN,
            TouchPayload(contact_id, 20 + sequence, 20),
            shell=shell, mapping=mapping, scene=scene, stream=stream,
        )
        receipt = state_owner.apply_event(event)
        hit = owner.hit_test(scene, mapping.ref, 20 + sequence, 20, SpatialModality.TOUCH,
                             CoordinateSpace.DISPLAY_LOGICAL.value)
        assert owner.bind_touch_begin(event, receipt, hit).status is TouchBindingStatus.BOUND
    assert owner.shutdown().status is SceneStatus.APPLIED
    assert [f.cancellation.stream.stream_id for f in owner.fences] == ["a-finger", "z-finger"]


def test_pointer_capture_prepare_is_non_mutating_and_commit_revalidates():
    owner, _, shell, mapping, _, _, scene = scene_bundle()
    state_owner, provider, device, seat = state_owner_with_device(
        StateModality.POINTER, pointer_id="mouse"
    )
    stream = InputStreamRef(device, "prepared-pointer", 1)
    begin = event_envelope(
        provider, device, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("mouse", 20, 20, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    receipt = state_owner.apply_event(begin)
    hit = owner.hit_test(scene, mapping.ref, 20, 20, SpatialModality.POINTER,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    before_revision = owner.revision
    prepared = owner.prepare_pointer_capture_grant(begin, receipt, hit)
    assert isinstance(prepared, PointerCaptureGrantCandidate)
    assert owner.capture_grants == ()
    assert owner.revision == before_revision
    committed = owner.commit_pointer_capture_grant(begin, receipt, prepared)
    assert committed.status is CaptureGrantStatus.ISSUED
    assert owner.capture_grants == (prepared.grant,)


def test_pointer_capture_preview_does_not_advance_sequence_until_commit():
    owner, _, shell, mapping, _, _, scene = scene_bundle()
    state_owner, provider, device, seat = state_owner_with_device(
        StateModality.POINTER, pointer_id="mouse"
    )
    stream = InputStreamRef(device, "preview-pointer", 1)
    begin = event_envelope(
        provider, device, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("mouse", 20, 20, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    begin_receipt = state_owner.apply_event(begin)
    hit = owner.hit_test(scene, mapping.ref, 20, 20, SpatialModality.POINTER,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    grant = owner.issue_pointer_capture_grant(begin, begin_receipt, hit).grant
    update = event_envelope(
        provider, device, seat, 3, InputKind.POINTER, InputPhase.UPDATE,
        PointerPayload("mouse", 30, 30, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    update_receipt = state_owner.apply_event(update)
    before = owner.capture_grants[0]
    preview = owner.preview_pointer_capture(update, update_receipt)
    assert preview.outcome is HitTestOutcome.HIT
    assert owner.capture_grants[0] == before
    committed = owner.commit_pointer_capture(update, update_receipt, before)
    assert committed.status is SceneStatus.APPLIED
    assert owner.capture_grants[0].last_sequence == 3


def test_touch_prepare_and_preview_are_non_mutating_until_commit():
    owner, _, shell, mapping, _, _, scene = scene_bundle()
    state_owner, provider, device, seat = state_owner_with_device(StateModality.TOUCH)
    stream = InputStreamRef(device, "prepared-finger", 1)
    begin = event_envelope(
        provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("prepared-finger", 20, 20),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    receipt = state_owner.apply_event(begin)
    hit = owner.hit_test(scene, mapping.ref, 20, 20, SpatialModality.TOUCH,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    prepared = owner.prepare_touch_binding(begin, receipt, hit)
    assert isinstance(prepared, TouchBindingCandidate)
    assert owner.touch_bindings == ()
    committed = owner.commit_touch_binding(begin, receipt, prepared)
    assert committed.status is TouchBindingStatus.BOUND

    update = event_envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.UPDATE,
        TouchPayload("prepared-finger", 40, 40),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    update_receipt = state_owner.apply_event(update)
    before = owner.touch_bindings[0]
    preview = owner.preview_touch_binding(update, update_receipt)
    assert preview.outcome is HitTestOutcome.HIT
    assert owner.touch_bindings[0] == before
    committed_event = owner.commit_touch_binding_event(update, update_receipt, before)
    assert committed_event.status is SceneStatus.APPLIED
    assert owner.touch_bindings[0].last_sequence == 3


def test_prepared_pointer_candidate_is_rejected_after_scene_revision_changes():
    owner, coordinator, shell, mapping, state, _, scene = scene_bundle()
    state_owner, provider, device, seat = state_owner_with_device(
        StateModality.POINTER, pointer_id="mouse"
    )
    stream = InputStreamRef(device, "stale-prepared-pointer", 1)
    begin = event_envelope(
        provider, device, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("mouse", 20, 20, ("primary",)),
        shell=shell, mapping=mapping, scene=scene, stream=stream,
    )
    receipt = state_owner.apply_event(begin)
    hit = owner.hit_test(scene, mapping.ref, 20, 20, SpatialModality.POINTER,
                         CoordinateSpace.DISPLAY_LOGICAL.value)
    candidate = owner.prepare_pointer_capture_grant(begin, receipt, hit)
    assert isinstance(candidate, PointerCaptureGrantCandidate)

    shell2, _ = commit_shell(
        coordinator, mapping, records=state.windows, wm_revision=2, sequence=2
    )
    assert owner.publish_scene(shell2, mapping, make_catalog(shell2, mapping)).status is SceneStatus.APPLIED
    committed = owner.commit_pointer_capture_grant(begin, receipt, candidate)
    assert committed.status is CaptureGrantStatus.STALE
    assert owner.capture_grants == ()
