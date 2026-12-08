from dataclasses import FrozenInstanceError, replace

import pytest

from runtime.input_adapter_contracts import (
    INPUT_ROUTER_PROJECTION_VERSION, InputProjectionError,
    InputRouteSemantic, InputRouterCompatibilityProjection,
    ProjectionCancellation, ProjectionCancellationReason, SpatialPointEvidence,
)
from runtime.input_contracts import (
    DeviceRef, InputEvent, InputEventEnvelopeV2, InputKind, InputPhase,
    InputRoutingDecisionV2, InputStreamRef, InputTrustClass, KeyPayload, MonotonicStamp,
    OwnerIdentityStamp, OwnerRevisionStamp, PointerPayload, ProviderRef, RoutingOutcomeV2, TouchPayload,
    SeatRef, WheelPayload,
)
from runtime.input_router import DecisionOutcome, RouteClass
from runtime.shell_composition import ShellCompositionSnapshot, ShellDisplayComposition
from runtime.spatial_contracts import (
    DisplayMappingRef, FocusScopeKind, FocusScopeSnapshot, FocusTargetKind,
    FocusTargetRef, HitTestOutcome, HitTestResult, InteractionSceneSnapshot,
    InteractionTargetKind, InteractionTargetRef, ShellCompositionTransactionRef,
)


def bundle(kind=InputKind.POINTER, *, phase=InputPhase.BEGIN, outcome=RoutingOutcomeV2.ACCEPTED):
    mapping = DisplayMappingRef("display", "d0", 1)
    tx = ShellCompositionTransactionRef(
        "shell-composition/1", "tx-1", 1, "idem-1", "a" * 64,
        "shell", 2, "wm", 3, 8, mapping, 4, 5, None, 6, 7,
    )
    safe = FocusTargetRef("shell", "safe", 1, FocusTargetKind.SHELL_SURFACE)
    window = FocusTargetRef("wm", "window-1", 7, FocusTargetKind.WINDOW)
    scope = FocusScopeSnapshot(
        "shell", 2, 9, "scope-1", 4, FocusScopeKind.ROOT, False,
        (safe,), (safe, window), None, safe,
    )
    shell = ShellCompositionSnapshot(
        1, tx, (ShellDisplayComposition(mapping, 4, 5, "wm", 3, 8, 6, 7, ()),), scope,
    )
    provider = ProviderRef("provider-owner", "provider", 1, InputTrustClass.TEST_PROVIDER)
    device = DeviceRef(provider, "mouse", 2, "seat-0")
    seat = SeatRef("seat-owner", "seat-0", 5)
    event = InputEvent(
        provider, device, 7, "event-7", MonotonicStamp("clock", 1_000_000_000),
        kind, phase,
        PointerPayload("pointer-0", 10.0, 20.0) if kind is InputKind.POINTER else
        TouchPayload("contact-0", 10.0, 20.0) if kind is InputKind.TOUCH else
        WheelPayload(0.0, 1.0) if kind is InputKind.WHEEL else
        KeyPayload("KeyA", True),
        stream=InputStreamRef(device, "contact-0", 1) if kind is InputKind.TOUCH or (kind is InputKind.POINTER and phase is not InputPhase.BEGIN) else None,
        mapping=mapping if kind in {InputKind.POINTER, InputKind.WHEEL, InputKind.TOUCH} else None,
        coordinate_space=__import__("runtime.input_contracts", fromlist=["CoordinateSpace"]).CoordinateSpace.DISPLAY_LOGICAL
        if kind in {InputKind.POINTER, InputKind.WHEEL, InputKind.TOUCH} else
        __import__("runtime.input_contracts", fromlist=["CoordinateSpace"]).CoordinateSpace.NONE,
    )
    from runtime.input_contracts import InputDecisionProvenance
    wm = OwnerRevisionStamp("wm", 3, 8)
    provenance = InputDecisionProvenance(
        OwnerRevisionStamp("decision-authority", 8, 77), wm, "shell", 2, tx,
        OwnerRevisionStamp("focus", 1, 3), wm, OwnerRevisionStamp("shell", 2, 9),
        mapping, 4, 5, OwnerRevisionStamp("display-source", 1, 6),
        OwnerRevisionStamp("scene", 2, 11), OwnerRevisionStamp("provider-owner", 1, 0),
        OwnerRevisionStamp("mouse", 2, 0), OwnerRevisionStamp("seat-owner", 5, 0),
        "provider", "mouse", "seat-0", 7, 1, 7,
        OwnerIdentityStamp("seat-owner", 1, "seat-instance-test"),
    )
    envelope = InputEventEnvelopeV2(event, seat, provenance)
    target = InteractionTargetRef("shell", "region-1", 17, InteractionTargetKind.COMPOSER_REGION)
    decision = InputRoutingDecisionV2(
        event.event_id, event.sequence, "provider", "mouse", 1, 2, seat,
        provenance, outcome, target if outcome is RoutingOutcomeV2.ACCEPTED else None,
        "resolved synthetic route",
    )
    scene = InteractionSceneSnapshot("scene", 2, 11, 7, tx, mapping)
    hit = HitTestResult(scene, HitTestOutcome.HIT, target, mapping,
                        "display_logical", 10.0, 20.0, "wheel" if kind is InputKind.WHEEL else "touch" if kind is InputKind.TOUCH else "pointer", "topmost target")
    point = SpatialPointEvidence(
        provider, device, "seat-0", "pointer-event-6" if kind is InputKind.WHEEL else event.event_id,
        6 if kind is InputKind.WHEEL else 7,
        MonotonicStamp("clock", 950_000_000) if kind is InputKind.WHEEL else event.stamp,
        mapping, "display_logical", 10.0, 20.0, OwnerRevisionStamp("seat-owner", 1, 12),
        "seat-instance-test",
    )
    return mapping, tx, scope, shell, event, seat, provenance, envelope, decision, target, hit, point


def test_projection_preserves_v2_evidence_and_uses_target_owner_revision_not_decision_revision():
    values = bundle()
    _, _, _, shell, _, _, _, envelope, decision, _, hit, point = values
    projection = InputRouterCompatibilityProjection(
        envelope, decision, InputRouteSemantic.POINTER_HIT, shell,
        OwnerRevisionStamp("shell", 2, 1), hit, point,
    )
    legacy = projection.to_legacy_decision()
    assert projection.projection_version == INPUT_ROUTER_PROJECTION_VERSION
    assert projection.decision.provenance.decision.revision == 77
    assert projection.decision.target.kind is InteractionTargetKind.COMPOSER_REGION
    assert legacy.source_revision == 1
    assert projection.decision.target.generation == 17
    assert legacy.route_class is RouteClass.POINTER_HIT
    assert legacy.outcome is DecisionOutcome.ACCEPT
    assert (legacy.target.owner_id, legacy.target.target_id, legacy.target.owner_generation) == (
        "shell", "region-1", 2,
    )
    with pytest.raises(FrozenInstanceError):
        projection.route = InputRouteSemantic.WHEEL_HIT


def test_keyboard_focus_requires_exact_shell_scope_target_and_no_spatial_hit():
    values = bundle(InputKind.KEY)
    _, _, _, shell, _, _, _, envelope, decision, _, _, _ = values
    focus_target = InteractionTargetRef("wm", "window-1", 7, InteractionTargetKind.WINDOW)
    decision = InputRoutingDecisionV2(
        decision.event_id, decision.event_sequence, decision.provider_id, decision.device_id,
        decision.provider_generation, decision.device_generation, decision.seat,
        decision.provenance, RoutingOutcomeV2.ACCEPTED, focus_target, "focused window",
    )
    projection = InputRouterCompatibilityProjection(
        envelope, decision, InputRouteSemantic.KEYBOARD_FOCUS, shell,
        OwnerRevisionStamp("wm", 3, 8),
    )
    legacy = projection.to_legacy_decision()
    assert legacy.route_class is RouteClass.KEYBOARD_FOCUS
    assert projection.decision.target.generation == 7
    assert legacy.target.owner_generation == 3
    assert legacy.source_revision == 8
    with pytest.raises(InputProjectionError):
        InputRouterCompatibilityProjection(
            envelope, decision, InputRouteSemantic.POINTER_HIT, shell,
            OwnerRevisionStamp("wm", 3, 8),
        )


def test_rejects_decision_event_or_provenance_mismatch_and_wrong_target_revision():
    values = bundle()
    _, _, _, shell, _, _, provenance, envelope, decision, _, hit, point = values
    with pytest.raises(InputProjectionError):
        bad = InputRoutingDecisionV2(
            "other-event", decision.event_sequence, decision.provider_id, decision.device_id,
            decision.provider_generation, decision.device_generation, decision.seat,
            provenance, RoutingOutcomeV2.ACCEPTED, decision.target, "wrong event",
        )
        InputRouterCompatibilityProjection(
            envelope, bad, InputRouteSemantic.POINTER_HIT, shell,
            OwnerRevisionStamp("shell", 2, 1), hit, point,
        )
    with pytest.raises(InputProjectionError):
        InputRouterCompatibilityProjection(
            envelope, decision, InputRouteSemantic.POINTER_HIT, shell,
            OwnerRevisionStamp("another-owner", 3, 19), hit, point,
        )
    with pytest.raises(InputProjectionError):
        InputRouterCompatibilityProjection(
            envelope, decision, InputRouteSemantic.POINTER_HIT, shell,
            OwnerRevisionStamp("shell", 17, 1), hit, point,
        )
    with pytest.raises(InputProjectionError):
        InputRouterCompatibilityProjection(
            envelope, decision, InputRouteSemantic.POINTER_HIT, shell,
            OwnerRevisionStamp("shell", 2, 77), hit, point,
        )


def test_rejects_inner_focus_scope_revision_drift_even_when_shell_owner_generation_matches():
    values = bundle()
    _, _, scope, shell, _, _, _, envelope, decision, _, hit, point = values
    from dataclasses import replace
    wrong_scope = replace(scope, revision=10)
    wrong_shell = replace(shell, focus_scope=wrong_scope)
    with pytest.raises(InputProjectionError):
        InputRouterCompatibilityProjection(
            envelope, decision, InputRouteSemantic.POINTER_HIT, wrong_shell,
            OwnerRevisionStamp("shell", 2, 1), hit, point,
        )


def test_rejects_wrong_mapping_scene_revision_and_hit_target():
    values = bundle()
    mapping, tx, _, shell, _, _, _, envelope, decision, target, hit, point = values
    from dataclasses import replace
    wrong_scene = replace(hit.scene, revision=12)
    wrong_hit = replace(hit, scene=wrong_scene)
    with pytest.raises(InputProjectionError):
        InputRouterCompatibilityProjection(
            envelope, decision, InputRouteSemantic.POINTER_HIT, shell,
            OwnerRevisionStamp("shell", 2, 1), wrong_hit, point,
        )
    wrong_point = replace(point, x=11.0)
    with pytest.raises(InputProjectionError):
        InputRouterCompatibilityProjection(
            envelope, decision, InputRouteSemantic.POINTER_HIT, shell,
            OwnerRevisionStamp("shell", 2, 1), hit, wrong_point,
        )


def test_rejects_deferred_modalities_and_incompatible_route_class():
    values = bundle(InputKind.KEY)
    _, _, _, shell, _, _, _, envelope, decision, _, _, _ = values
    with pytest.raises(InputProjectionError):
        InputRouterCompatibilityProjection(
            envelope, decision, InputRouteSemantic.TOUCH_HIT, shell,
            OwnerRevisionStamp("shell", 2, 1),
        )


def test_wheel_requires_recent_seat_pointer_sample_and_exact_hit_result():
    values = bundle(InputKind.WHEEL)
    _, _, _, shell, event, _, _, envelope, decision, _, hit, point = values
    projection = InputRouterCompatibilityProjection(
        envelope, decision, InputRouteSemantic.WHEEL_HIT, shell,
        OwnerRevisionStamp("shell", 2, 1), hit, point,
    )
    assert projection.to_legacy_decision().route_class is RouteClass.WHEEL_HIT
    from dataclasses import replace
    stale = replace(point, stamp=MonotonicStamp("clock", 800_000_000))
    with pytest.raises(InputProjectionError):
        InputRouterCompatibilityProjection(
            envelope, decision, InputRouteSemantic.WHEEL_HIT, shell,
            OwnerRevisionStamp("shell", 2, 1), hit, stale,
        )


def test_nonaccepted_decision_projects_without_inventing_target_or_revision():
    values = bundle(outcome=RoutingOutcomeV2.DEFERRED)
    _, _, _, shell, _, _, _, envelope, decision, _, _, _ = values
    projection = InputRouterCompatibilityProjection(
        envelope, decision, InputRouteSemantic.POINTER_HIT, shell, None,
    )
    legacy = projection.to_legacy_decision()
    assert legacy.target is None
    assert legacy.source_revision == 0
    assert legacy.outcome is DecisionOutcome.DEFER


def test_upstream_state_loss_has_no_lossy_input1_cancellation_mapping():
    # Input/1 has no UPSTREAM_STATE_LOSS value; callers must retain the typed
    # v2 reason and use the later explicitly reviewed cancellation handoff.
    cancellation = ProjectionCancellation(ProjectionCancellationReason.UPSTREAM_STATE_LOSS)
    assert cancellation.to_input1_reason() is None
    assert ProjectionCancellation(ProjectionCancellationReason.DEVICE_DISCONNECTED).to_input1_reason().value == "device_disconnected"


def test_projected_decision_is_accepted_by_unchanged_a21_router():
    from runtime.input_contracts import ReceiptStatus
    from runtime.input_router import InputRouter
    values = bundle()
    _, _, _, shell, event, _, _, envelope, decision, _, hit, point = values
    projection = InputRouterCompatibilityProjection(
        envelope, decision, InputRouteSemantic.POINTER_HIT, shell,
        OwnerRevisionStamp("shell", 2, 1), hit, point,
    )
    router = InputRouter("router-test")
    router.register_provider(event.provider)
    router.connect_device(event.device)
    assert router.accept(event, projection.to_legacy_decision()) is ReceiptStatus.ACCEPTED
    assert router.drain(projection.to_legacy_decision().target)[0].decision_revision == 1


def test_basic_touch_requires_exact_contact_stream_and_contact_hit():
    values = bundle(InputKind.TOUCH)
    _, _, _, shell, _, _, _, envelope, decision, _, hit, point = values
    projection = InputRouterCompatibilityProjection(
        envelope, decision, InputRouteSemantic.TOUCH_HIT, shell,
        OwnerRevisionStamp("shell", 2, 1), hit, point,
    )
    assert projection.to_legacy_decision().route_class is RouteClass.TOUCH_HIT
    with pytest.raises(InputProjectionError):
        InputRouterCompatibilityProjection(
            envelope, decision, InputRouteSemantic.POINTER_HIT, shell,
            OwnerRevisionStamp("shell", 2, 1), hit, point,
        )


def test_captured_pointer_requires_exact_live_stream_phase():
    values = bundle(InputKind.POINTER, phase=InputPhase.UPDATE)
    _, _, _, shell, _, _, _, envelope, decision, _, hit, point = values
    projection = InputRouterCompatibilityProjection(
        envelope, decision, InputRouteSemantic.CAPTURED_POINTER, shell,
        OwnerRevisionStamp("shell", 2, 1), hit, point,
    )
    assert projection.to_legacy_decision().route_class is RouteClass.CAPTURED_POINTER


def test_shell_surface_projection_uses_shell_owner_generation_not_surface_generation():
    values = bundle()
    _, _, _, shell, _, _, _, envelope, decision, _, hit, point = values
    surface = InteractionTargetRef("shell", "system-rail", 23, InteractionTargetKind.SHELL_SURFACE)
    decision = InputRoutingDecisionV2(
        decision.event_id, decision.event_sequence, decision.provider_id, decision.device_id,
        decision.provider_generation, decision.device_generation, decision.seat,
        decision.provenance, RoutingOutcomeV2.ACCEPTED, surface, "Shell surface hit",
    )
    hit = replace(hit, target=surface)
    projection = InputRouterCompatibilityProjection(
        envelope, decision, InputRouteSemantic.POINTER_HIT, shell,
        OwnerRevisionStamp("shell", 2, shell.composition_revision), hit, point,
    )
    legacy = projection.to_legacy_decision()
    assert projection.decision.target.generation == 23
    assert legacy.target.owner_generation == 2
    assert legacy.source_revision == shell.composition_revision


def test_accepted_spatial_projection_requires_exact_state_owner_instance_binding():
    values = bundle()
    _, _, _, shell, _, _, _, envelope, decision, _, hit, point = values
    good = InputRouterCompatibilityProjection(
        envelope, decision, InputRouteSemantic.POINTER_HIT, shell,
        OwnerRevisionStamp("shell", 2, 1), hit, point,
    )
    assert good.spatial_point.state_owner_instance_id == "seat-instance-test"
    with pytest.raises(InputProjectionError):
        InputRouterCompatibilityProjection(
            envelope, decision, InputRouteSemantic.POINTER_HIT, shell,
            OwnerRevisionStamp("shell", 2, 1), hit,
            replace(point, state_owner_instance_id="foreign-instance"),
        )
    with pytest.raises(InputProjectionError):
        InputRouterCompatibilityProjection(
            envelope, decision, InputRouteSemantic.POINTER_HIT, shell,
            OwnerRevisionStamp("shell", 2, 1), hit,
            replace(point, state_owner_instance_id=None),
        )
