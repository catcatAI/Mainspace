from dataclasses import FrozenInstanceError

import pytest

from runtime.input_contracts import (
    BaselineValidity, DeviceRef, InputContractError, InputEvent, InputEventEnvelopeV2,
    InputKind, InputModality, InputPhase, InputStateResync, InputTrustClass,
    KeyPayload, ModalityBaseline, MonotonicStamp, OwnerIdentityStamp, OwnerRevisionStamp, ProviderRef,
    ResyncReason, SeatRef, InputDecisionProvenance,
)
from runtime.spatial_contracts import (
    DisplayMappingRef, ShellCompositionTransactionRef,
)


def provenance(mapping):
    tx = ShellCompositionTransactionRef(
        "shell-composition/1", "tx-1", 1, "idem-1", "a" * 64,
        "shell", 2, "wm", 3, 8, mapping, 4, 5, None, 6, 7,
    )
    wm = OwnerRevisionStamp("wm", 3, 8)
    return InputDecisionProvenance(
        OwnerRevisionStamp("decision", 1, 2), wm, "shell", 2, tx,
        OwnerRevisionStamp("focus", 1, 4), wm,
        OwnerRevisionStamp("shell", 2, 9), mapping, 4, 5,
        OwnerRevisionStamp("display-source", 1, 6),
        OwnerRevisionStamp("interaction-scene", 1, 11),
        OwnerRevisionStamp("provider-owner", 1, 0), OwnerRevisionStamp("kbd", 2, 0),
        OwnerRevisionStamp("seat-owner", 5, 0), "provider", "kbd", "seat-0", 7, 1, 3,
    )


def test_v2_envelope_binds_device_to_seat_generation_and_provenance():
    provider = ProviderRef("provider-owner", "provider", 1, InputTrustClass.TEST_PROVIDER)
    device = DeviceRef(provider, "kbd", 2, "seat-0")
    event = InputEvent(provider, device, 7, "event-7", MonotonicStamp("clock", 90),
                       InputKind.KEY, InputPhase.BEGIN, KeyPayload("KeyA", True))
    seat = SeatRef("seat-owner", "seat-0", 5)
    value = InputEventEnvelopeV2(event, seat, provenance(DisplayMappingRef("display", "d0", 1)))
    assert value.event is event and value.seat.generation == 5
    with pytest.raises(FrozenInstanceError):
        value.seat = SeatRef("seat-owner", "seat-0", 6)
    with pytest.raises(InputContractError):
        InputEventEnvelopeV2(event, SeatRef("seat-owner", "seat-1", 5), value.provenance)


def test_resync_is_control_state_not_synthetic_input_and_unknown_is_empty():
    provider = ProviderRef("provider-owner", "provider", 1, InputTrustClass.TEST_PROVIDER)
    device = DeviceRef(provider, "kbd", 2, "seat-0")
    seat = SeatRef("seat-owner", "seat-0", 5)
    unknown = ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.UNKNOWN)
    complete = ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE, ("left",))
    value = InputStateResync(provider, device, seat, "clock", 10, 12, 4,
                             ResyncReason.SYN_DROPPED, (unknown, complete))
    assert value.lost_sequence_end == 12
    with pytest.raises(InputContractError):
        ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.UNKNOWN, ("KeyA",))
    with pytest.raises(InputContractError):
        InputStateResync(provider, device, SeatRef("seat-owner", "seat-1", 6),
                         "clock", 10, 12, 4, ResyncReason.SYN_DROPPED, ())


def test_provenance_rejects_cross_owner_window_manager_revision_mismatch():
    mapping = DisplayMappingRef("display", "d0", 1)
    good = provenance(mapping)
    with pytest.raises(InputContractError):
        InputDecisionProvenance(
            good.decision, good.window_manager, good.shell_owner_id, good.shell_generation,
            good.shell_transaction, good.focus_policy,
            OwnerRevisionStamp("wm", 3, 7), good.focus_scope, good.display_mapping,
            good.display_owner_generation, good.display_revision, good.display_source,
            good.interaction_scene, good.provider, good.device, good.seat,
            good.provider_id, good.device_id, good.seat_id, good.source_sequence,
            good.interaction_scene_transaction_sequence, good.hit_test_policy_revision,
        )


def test_v2_decision_requires_exact_event_generations_and_target_outcome():
    from runtime.input_contracts import InputRoutingDecisionV2, RoutingOutcomeV2
    from runtime.spatial_contracts import InteractionTargetKind, InteractionTargetRef
    mapping = DisplayMappingRef("display", "d0", 1)
    p = provenance(mapping)
    seat = SeatRef("seat-owner", "seat-0", 5)
    target = InteractionTargetRef("composer", "region-1", 1, InteractionTargetKind.COMPOSER_REGION)
    decision = InputRoutingDecisionV2(
        "event-7", 7, "provider", "kbd", 1, 2, seat, p,
        RoutingOutcomeV2.ACCEPTED, target, "coherent synthetic test decision",
    )
    assert decision.target is target
    with pytest.raises(InputContractError):
        InputRoutingDecisionV2(
            "event-7", 8, "provider", "kbd", 1, 2, seat, p,
            RoutingOutcomeV2.ACCEPTED, target, "sequence mismatch",
        )
    with pytest.raises(InputContractError):
        InputRoutingDecisionV2(
            "event-7", 7, "provider", "kbd", 1, 2, seat, p,
            RoutingOutcomeV2.STALE, target, "stale decisions cannot target",
        )


def test_upstream_state_loss_is_a_typed_v2_stream_cancellation():
    from runtime.input_contracts import InputCancellationReasonV2, InputStreamCancellationV2, InputStreamRef
    provider = ProviderRef("provider-owner", "provider", 1, InputTrustClass.TEST_PROVIDER)
    device = DeviceRef(provider, "kbd", 2, "seat-0")
    stream = InputStreamRef(device, "key-stream", 3)
    seat = SeatRef("seat-owner", "seat-0", 5)
    cancellation = InputStreamCancellationV2(
        stream, seat, InputCancellationReasonV2.UPSTREAM_STATE_LOSS, 20,
    )
    assert cancellation.reason.value == "upstream_state_loss"
    with pytest.raises(InputContractError):
        InputStreamCancellationV2(
            stream, seat, InputCancellationReasonV2.UPSTREAM_STATE_LOSS, 0,
        )


def test_state_owner_identity_is_an_independent_optional_v2_provenance_domain():
    from dataclasses import replace
    mapping = DisplayMappingRef("display", "d0", 1)
    legacy = provenance(mapping)
    assert legacy.seat_state_owner is None
    owner_identity = OwnerIdentityStamp("seat-owner", 1, "instance-a")
    bound = replace(legacy, seat_state_owner=owner_identity)
    assert bound.seat.generation == 5
    assert bound.seat_state_owner.generation == 1
    assert bound.seat_state_owner == owner_identity
    with pytest.raises(InputContractError):
        OwnerIdentityStamp("", 1, "instance-a")
    with pytest.raises(InputContractError):
        OwnerIdentityStamp("seat-owner", 0, "instance-a")
    with pytest.raises(InputContractError):
        replace(legacy, seat_state_owner="seat-owner/1")
