from dataclasses import FrozenInstanceError

import pytest

from runtime.input_contracts import (
    BaselineValidity, CoordinateSpace, DeviceRef, InputDecisionProvenance, InputEvent,
    InputEventEnvelopeV2, InputKind, InputModality, InputPhase,
    InputStateResync, InputStreamRef, InputTrustClass, KeyPayload,
    ModalityBaseline, MonotonicStamp, OwnerRevisionStamp, PointerPayload,
    ProviderRef, ResyncReason, SeatRef, TouchPayload,
)
from runtime.seat_input_state import (
    DeviceInputProfile, FenceReason, SeatInputStateOwner, StateModality,
    StateStatus, StateValidity, StateOwnerError, StreamGenerationStatus,
)
from runtime.spatial_contracts import DisplayMappingRef, ShellCompositionTransactionRef


def refs(device_id="kbd", generation=1, provider_generation=1, seat_generation=1):
    provider = ProviderRef("provider-owner", "provider", provider_generation, InputTrustClass.TEST_PROVIDER)
    device = DeviceRef(provider, device_id, generation, "seat-0")
    seat = SeatRef("seat-owner", "seat-0", seat_generation)
    return provider, device, seat


def provenance(provider, device, seat, sequence, mapping):
    tx = ShellCompositionTransactionRef(
        "shell-composition/1", f"tx-{sequence}", sequence, f"idem-{sequence}", "a" * 64,
        "shell", 2, "wm", 3, 8, mapping, 4, 5, None, 6, 7,
    )
    wm = OwnerRevisionStamp("wm", 3, 8)
    return InputDecisionProvenance(
        OwnerRevisionStamp("decision", 1, sequence), wm, "shell", 2, tx,
        OwnerRevisionStamp("focus", 1, 4), wm, OwnerRevisionStamp("shell", 2, 9),
        mapping, 4, 5, OwnerRevisionStamp("display-source", 1, 6),
        OwnerRevisionStamp("interaction-scene", 1, 11),
        OwnerRevisionStamp(provider.owner_id, provider.generation, 0),
        OwnerRevisionStamp(device.device_id, device.generation, 0),
        OwnerRevisionStamp(seat.owner_id, seat.generation, 0),
        provider.provider_id, device.device_id, seat.seat_id, sequence, sequence, 3,
    )


def envelope(provider, device, seat, sequence, kind, phase, payload, *, stream=None, mapping=None, stamp=None, event_id=None):
    mapping = mapping or DisplayMappingRef("display", "d0", 1)
    event = InputEvent(provider, device, sequence, event_id or f"e{sequence}", stamp or MonotonicStamp("clock", sequence * 10),
                       kind, phase, payload, stream, mapping if kind in {InputKind.POINTER, InputKind.TOUCH} else None,
                       CoordinateSpace.DISPLAY_LOGICAL
                       if kind in {InputKind.POINTER, InputKind.TOUCH} else CoordinateSpace.NONE)
    return InputEventEnvelopeV2(event, seat, provenance(provider, device, seat, sequence, mapping))


def owner_with_device(modalities=frozenset({StateModality.KEYBOARD}), device_id="kbd", pointer_id=None):
    owner = SeatInputStateOwner()
    provider, device, seat = refs(device_id)
    profile = DeviceInputProfile(device, modalities, pointer_id)
    assert owner.register_device(profile, seat).status is StateStatus.APPLIED
    return owner, provider, device, seat


def resync(owner, provider, device, seat, revision, start, end, baselines):
    return owner.apply_resync(InputStateResync(provider, device, seat, "clock", start, end,
                                               revision, ResyncReason.SYN_DROPPED, tuple(baselines)))


def test_profile_unknown_blocks_only_declared_modalities_and_snapshot_is_immutable():
    owner, p, d, seat = owner_with_device(frozenset({StateModality.KEYBOARD}))
    snap = owner.snapshot(seat)
    assert dict(snap.validity)[StateModality.KEYBOARD] is StateValidity.UNKNOWN
    assert dict(snap.validity)[StateModality.POINTER] is StateValidity.UNKNOWN
    assert snap.pressed_keys == ()
    with pytest.raises(FrozenInstanceError):
        snap.revision = 99


def test_keyboard_baseline_and_two_device_union_release_isolated():
    owner, p1, d1, seat = owner_with_device()
    p2, d2, _ = refs("kbd2")
    assert owner.register_device(DeviceInputProfile(d2, frozenset({StateModality.KEYBOARD})), seat).status is StateStatus.APPLIED
    assert resync(owner, p1, d1, seat, 1, 1, 1, [ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE)]).status is StateStatus.APPLIED
    assert resync(owner, p2, d2, seat, 1, 1, 1, [ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE)]).status is StateStatus.APPLIED
    assert owner.apply_event(envelope(p1, d1, seat, 2, InputKind.KEY, InputPhase.BEGIN, KeyPayload("KeyA", True))).status is StateStatus.APPLIED
    assert owner.apply_event(envelope(p2, d2, seat, 2, InputKind.KEY, InputPhase.BEGIN, KeyPayload("KeyA", True))).status is StateStatus.APPLIED
    assert owner.apply_event(envelope(p1, d1, seat, 3, InputKind.KEY, InputPhase.END, KeyPayload("KeyA", False))).status is StateStatus.APPLIED
    assert owner.snapshot(seat).pressed_keys == ("KeyA",)
    assert owner.apply_event(envelope(p2, d2, seat, 3, InputKind.KEY, InputPhase.END, KeyPayload("KeyA", False))).status is StateStatus.APPLIED
    assert owner.snapshot(seat).pressed_keys == ()


def test_unknown_participant_hides_partial_aggregate_and_complete_baseline_replaces():
    owner, p, d, seat = owner_with_device()
    assert resync(owner, p, d, seat, 1, 1, 1, [ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE, ("KeyA",))]).status is StateStatus.APPLIED
    p2, d2, _ = refs("kbd2")
    owner.register_device(DeviceInputProfile(d2, frozenset({StateModality.KEYBOARD})), seat)
    snap = owner.snapshot(seat)
    assert dict(snap.validity)[StateModality.KEYBOARD] is StateValidity.UNKNOWN
    assert snap.pressed_keys == ()
    assert ("KeyA",) in [contribution for _, modality, contribution in snap.device_contributions if modality is StateModality.KEYBOARD]


def test_duplicate_replay_and_sequence_gap_fence_without_applying_gap_event():
    owner, p, d, seat = owner_with_device()
    resync(owner, p, d, seat, 1, 1, 1, [ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE)])
    e2 = envelope(p, d, seat, 2, InputKind.KEY, InputPhase.BEGIN, KeyPayload("KeyA", True))
    assert owner.apply_event(e2).status is StateStatus.APPLIED
    assert owner.apply_event(e2).status is StateStatus.DUPLICATE
    gap = envelope(p, d, seat, 4, InputKind.KEY, InputPhase.BEGIN, KeyPayload("KeyB", True))
    assert owner.apply_event(gap).status is StateStatus.RESYNC_REQUIRED
    snap = owner.snapshot(seat)
    assert dict(snap.validity)[StateModality.KEYBOARD] is StateValidity.UNKNOWN
    assert snap.pressed_keys == ()


def test_changed_replay_id_and_stale_sequence_rejected():
    owner, p, d, seat = owner_with_device()
    resync(owner, p, d, seat, 1, 1, 1, [ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE)])
    original = envelope(p, d, seat, 2, InputKind.KEY, InputPhase.BEGIN, KeyPayload("KeyA", True))
    owner.apply_event(original)
    changed = envelope(p, d, seat, 2, InputKind.KEY, InputPhase.BEGIN, KeyPayload("KeyB", True))
    assert owner.apply_event(changed).status is StateStatus.REJECTED


def test_touch_stream_generation_exact_and_nonempty_touch_baseline_rejected():
    owner, p, d, seat = owner_with_device(frozenset({StateModality.TOUCH}), "touch")
    rejected = resync(owner, p, d, seat, 1, 1, 1,
                      [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE, ("finger-1",))])
    assert rejected.status is StateStatus.REJECTED
    assert resync(owner, p, d, seat, 2, 1, 1,
                  [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)]).status is StateStatus.APPLIED
    stream = InputStreamRef(d, "finger-1", 1)
    begin = envelope(p, d, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
                     TouchPayload("finger-1", 2, 3), stream=stream)
    assert owner.apply_event(begin).status is StateStatus.APPLIED
    wrong = InputStreamRef(d, "finger-1", 2)
    update = envelope(p, d, seat, 3, InputKind.TOUCH, InputPhase.UPDATE,
                      TouchPayload("finger-1", 2, 4), stream=wrong)
    assert owner.apply_event(update).status is StateStatus.REJECTED
    assert owner.snapshot(seat).active_contacts[0].stream == stream


def test_pointer_button_snapshot_and_wheel_sample_freshness_mapping_and_clock():
    owner, p, d, seat = owner_with_device(frozenset({StateModality.POINTER}), "mouse", "pointer-0")
    mapping = DisplayMappingRef("display", "d0", 1)
    assert resync(owner, p, d, seat, 1, 1, 1,
                  [ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE, ("left",))]).status is StateStatus.APPLIED
    stream = InputStreamRef(d, "pointer-capture", 1)
    event = envelope(p, d, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
                     PointerPayload("pointer-0", 10, 20, ("left", "right")), stream=stream, mapping=mapping,
                     stamp=MonotonicStamp("clock", 100))
    assert owner.apply_event(event).status is StateStatus.APPLIED
    assert owner.snapshot(seat).pressed_buttons == ("left", "right")
    sample = owner.latest_pointer_for_wheel(seat, mapping, MonotonicStamp("clock", 101), "wheel")
    assert sample is not None and sample.event_id == "e2"
    assert owner.latest_pointer_for_wheel(seat, mapping, MonotonicStamp("other", 101), "wheel") is None
    assert owner.latest_pointer_for_wheel(seat, mapping, MonotonicStamp("clock", 100), "wheel") is None
    assert owner.latest_pointer_for_wheel(seat, mapping, MonotonicStamp("clock", 100_000_101), "wheel") is None
    owner.invalidate_mapping(mapping)
    assert owner.latest_pointer_for_wheel(seat, mapping, MonotonicStamp("clock", 102), "wheel") is None
    assert owner.fences[-1].stream == stream
    assert owner.fences[-1].reason.value == "mapping_changed"


def test_disconnect_removes_only_exact_device_and_emits_touch_fence():
    owner, p, d, seat = owner_with_device(frozenset({StateModality.TOUCH}), "touch")
    resync(owner, p, d, seat, 1, 1, 1, [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)])
    stream = InputStreamRef(d, "contact", 1)
    owner.apply_event(envelope(p, d, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
                               TouchPayload("contact", 1, 1), stream=stream))
    assert owner.disconnect_device(d, FenceReason.DEVICE_DISCONNECTED).status is StateStatus.APPLIED
    assert owner.fences[-1].stream == stream
    assert owner.fences[-1].reason.value == "device_disconnected"
    assert owner.snapshot(seat).active_contacts == ()


def test_revision_only_advances_for_visible_transition_and_receipts_are_bounded():
    owner, p, d, seat = owner_with_device()
    before = owner.revision
    resync(owner, p, d, seat, 1, 1, 1, [ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE)])
    after_baseline = owner.revision
    assert after_baseline == before + 1
    noop = owner.apply_event(envelope(p, d, seat, 2, InputKind.KEY, InputPhase.REPEAT, KeyPayload("KeyA", True)))
    assert noop.status is StateStatus.APPLIED
    assert owner.revision == after_baseline
    with pytest.raises(FrozenInstanceError):
        noop.reason = "mutated"


def test_seat_generation_replacement_retires_old_ref_and_device():
    owner, p, d, seat = owner_with_device()
    newer = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    assert owner.replace_seat(newer).status is StateStatus.APPLIED
    with pytest.raises(StateOwnerError):
        owner.snapshot(seat)
    assert owner.snapshot(newer).pressed_keys == ()


def test_resync_backpressure_keeps_all_state_and_fences_unchanged():
    owner = SeatInputStateOwner(max_fences=1)
    p, d, seat = refs("touch")
    owner.register_device(DeviceInputProfile(d, frozenset({StateModality.TOUCH})), seat)
    resync(owner, p, d, seat, 1, 1, 1, [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)])
    for seq, cid in ((2, "a"), (3, "b")):
        stream = InputStreamRef(d, cid, 1)
        assert owner.apply_event(envelope(p, d, seat, seq, InputKind.TOUCH, InputPhase.BEGIN,
                                          TouchPayload(cid, seq, seq), stream=stream)).status is StateStatus.APPLIED
    before = owner.snapshot(seat)
    result = resync(owner, p, d, seat, 2, 4, 4,
                    [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)])
    assert result.status is StateStatus.BACKPRESSURE
    after = owner.snapshot(seat)
    assert after.revision == before.revision
    assert after.active_contacts == before.active_contacts
    assert after.state_fence_generation == before.state_fence_generation
    assert owner.fences == ()


def test_provider_generation_replacement_revokes_only_old_provider_devices():
    owner, p1, d1, seat = owner_with_device()
    resync(owner, p1, d1, seat, 1, 1, 1,
           [ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE)])
    p2, d2, _ = refs("kbd", generation=1, provider_generation=2)
    assert owner.register_device(DeviceInputProfile(d2, frozenset({StateModality.KEYBOARD})), seat).status is StateStatus.APPLIED
    assert owner.receipt(d1, "not-present") is None
    with pytest.raises(StateOwnerError):
        owner.snapshot(SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1))
    assert owner.snapshot(seat).device_validity == ((d2, StateModality.KEYBOARD, StateValidity.UNKNOWN),)
    stale_provider, stale_device, _ = refs("older", provider_generation=1)
    assert owner.register_device(DeviceInputProfile(stale_device, frozenset({StateModality.KEYBOARD})), seat).status is StateStatus.STALE


def test_pointer_capture_stream_is_fenced_on_resync_and_not_converted_to_input1():
    owner, p, d, seat = owner_with_device(frozenset({StateModality.POINTER}), "mouse", "pointer-0")
    mapping = DisplayMappingRef("display", "d0", 1)
    resync(owner, p, d, seat, 1, 1, 1,
           [ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE)])
    stream = InputStreamRef(d, "capture", 7)
    event = envelope(p, d, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
                     PointerPayload("pointer-0", 1, 2), stream=stream, mapping=mapping)
    assert owner.apply_event(event).status is StateStatus.APPLIED
    assert resync(owner, p, d, seat, 2, 3, 3,
                  [ModalityBaseline(InputModality.POINTER, BaselineValidity.UNKNOWN)]).status is StateStatus.APPLIED
    fence = owner.fences[-1]
    assert fence.stream == stream
    assert fence.reason.value == "upstream_state_loss"
    assert fence.cancellation.reason.value == "upstream_state_loss"


def test_resync_complete_replaces_prior_contribution_and_unknown_clears_it():
    owner, p, d, seat = owner_with_device()
    resync(owner, p, d, seat, 1, 1, 1,
           [ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE, ("KeyA",))])
    assert owner.apply_event(envelope(p, d, seat, 2, InputKind.KEY, InputPhase.BEGIN,
                                      KeyPayload("KeyB", True))).status is StateStatus.APPLIED
    resync(owner, p, d, seat, 2, 3, 3,
           [ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE, ("KeyC",))])
    assert owner.snapshot(seat).pressed_keys == ("KeyC",)
    resync(owner, p, d, seat, 3, 4, 4,
           [ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.UNKNOWN)])
    snap = owner.snapshot(seat)
    assert dict(snap.validity)[StateModality.KEYBOARD] is StateValidity.UNKNOWN
    assert snap.pressed_keys == ()


def test_touch_aggregate_is_hidden_until_every_touch_participant_is_complete():
    owner, p1, d1, seat = owner_with_device(frozenset({StateModality.TOUCH}), "touch-1")
    p2, d2, _ = refs("touch-2")
    owner.register_device(DeviceInputProfile(d2, frozenset({StateModality.TOUCH})), seat)
    resync(owner, p1, d1, seat, 1, 1, 1,
           [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)])
    stream = InputStreamRef(d1, "finger", 1)
    owner.apply_event(envelope(p1, d1, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
                               TouchPayload("finger", 1, 1), stream=stream))
    snap = owner.snapshot(seat)
    assert dict(snap.validity)[StateModality.TOUCH] is StateValidity.UNKNOWN
    assert snap.active_contacts == ()
    assert any(modality is StateModality.TOUCH and contribution == (stream,)
               for _, modality, contribution in snap.device_contributions)
    resync(owner, p2, d2, seat, 1, 1, 1,
           [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)])
    snap = owner.snapshot(seat)
    assert dict(snap.validity)[StateModality.TOUCH] is StateValidity.COMPLETE
    assert snap.active_contacts[0].stream == stream


def test_pointer_button_union_release_isolated_across_devices():
    owner, p1, d1, seat = owner_with_device(frozenset({StateModality.POINTER}), "mouse-1", "p1")
    p2, d2, _ = refs("mouse-2")
    owner.register_device(DeviceInputProfile(d2, frozenset({StateModality.POINTER}), "p2"), seat)
    for p, d in ((p1, d1), (p2, d2)):
        resync(owner, p, d, seat, 1, 1, 1,
               [ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE)])
    mapping = DisplayMappingRef("display", "d0", 1)
    for p, d, pid in ((p1, d1, "p1"), (p2, d2, "p2")):
        assert owner.apply_event(envelope(p, d, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
                                          PointerPayload(pid, 5, 6, ("left",)), mapping=mapping)).status is StateStatus.APPLIED
    assert owner.snapshot(seat).pressed_buttons == ("left",)
    owner.apply_event(envelope(p1, d1, seat, 3, InputKind.POINTER, InputPhase.UPDATE,
                               PointerPayload("p1", 7, 8, ()), mapping=mapping))
    assert owner.snapshot(seat).pressed_buttons == ("left",)


def test_wheel_pointer_sample_tie_break_uses_stable_ascending_identity_order():
    owner, p, d1, seat = owner_with_device(frozenset({StateModality.POINTER}), "mouse-a", "p")
    _, d2, _ = refs("mouse-b")
    owner.register_device(DeviceInputProfile(d2, frozenset({StateModality.POINTER}), "p"), seat)
    mapping = DisplayMappingRef("display", "d0", 1)
    for device in (d1, d2):
        resync(owner, p, device, seat, 1, 1, 1,
               [ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE)])
        assert owner.apply_event(envelope(p, device, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
                                          PointerPayload("p", 1, 1), mapping=mapping,
                                          stamp=MonotonicStamp("clock", 100))).status is StateStatus.APPLIED
    sample = owner.latest_pointer_for_wheel(seat, mapping, MonotonicStamp("clock", 101), "wheel")
    assert sample.device == d1


def test_registration_backpressure_does_not_partially_replace_seat_generation():
    owner = SeatInputStateOwner(max_fences=1)
    p, d, seat = refs("touch")
    owner.register_device(DeviceInputProfile(d, frozenset({StateModality.TOUCH})), seat)
    resync(owner, p, d, seat, 1, 1, 1,
           [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)])
    for seq, cid in ((2, "a"), (3, "b")):
        owner.apply_event(envelope(p, d, seat, seq, InputKind.TOUCH, InputPhase.BEGIN,
                                   TouchPayload(cid, seq, seq), stream=InputStreamRef(d, cid, 1)))
    newer_seat = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    p2, d2, _ = refs("new-device", seat_generation=newer_seat.generation)
    result = owner.register_device(DeviceInputProfile(d2, frozenset({StateModality.KEYBOARD})), newer_seat)
    assert result.status is StateStatus.BACKPRESSURE
    assert len(owner.snapshot(seat).active_contacts) == 2
    assert len(owner.fences) == 0
    assert owner.apply_event(envelope(p, d, seat, 4, InputKind.TOUCH, InputPhase.UPDATE,
                                      TouchPayload("a", 4, 4), stream=InputStreamRef(d, "a", 1))).status is StateStatus.APPLIED



def test_nonparticipant_modality_does_not_block_keyboard_readiness():
    owner, p1, d1, seat = owner_with_device()
    p2, d2, _ = refs("mouse")
    owner.register_device(DeviceInputProfile(d2, frozenset({StateModality.POINTER}), "pointer"), seat)
    resync(owner, p1, d1, seat, 1, 1, 1,
           [ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE)])
    snap = owner.snapshot(seat)
    assert dict(snap.validity)[StateModality.KEYBOARD] is StateValidity.COMPLETE
    assert dict(snap.validity)[StateModality.POINTER] is StateValidity.UNKNOWN


def test_old_device_envelope_cannot_mutate_after_seat_generation_replacement():
    owner, p, d, seat = owner_with_device()
    newer = SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)
    assert owner.replace_seat(newer).status is StateStatus.APPLIED
    old_event = envelope(p, d, seat, 1, InputKind.KEY, InputPhase.BEGIN, KeyPayload("KeyA", True))
    assert owner.apply_event(old_event).status is StateStatus.STALE
    assert owner.snapshot(newer).pressed_keys == ()


def test_resync_exact_replay_is_duplicate_but_revision_content_reuse_rejected():
    owner, p, d, seat = owner_with_device()
    control = InputStateResync(p, d, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
                               (ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE, ("KeyA",)),))
    first = owner.apply_resync(control)
    assert first.status is StateStatus.APPLIED
    revision = owner.revision
    assert owner.apply_resync(control).status is StateStatus.DUPLICATE
    assert owner.revision == revision
    changed = InputStateResync(p, d, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
                               (ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE, ("KeyB",)),))
    assert owner.apply_resync(changed).status is StateStatus.REJECTED
    assert owner.revision == revision
    assert owner.snapshot(seat).pressed_keys == ("KeyA",)


def test_exact_device_registration_is_duplicate_without_revision_change():
    owner, _, d, seat = owner_with_device()
    revision = owner.revision
    duplicate = owner.register_device(DeviceInputProfile(d, frozenset({StateModality.KEYBOARD})), seat)
    assert duplicate.status is StateStatus.DUPLICATE
    assert duplicate.seat == seat
    assert owner.revision == revision


def test_gap_resync_must_cover_missing_and_discarded_event_sequences():
    owner, p, d, seat = owner_with_device()
    resync(owner, p, d, seat, 1, 1, 1,
           [ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE)])
    owner.apply_event(envelope(p, d, seat, 2, InputKind.KEY, InputPhase.BEGIN, KeyPayload("KeyA", True)))
    assert owner.apply_event(envelope(p, d, seat, 4, InputKind.KEY, InputPhase.BEGIN,
                                      KeyPayload("KeyB", True))).status is StateStatus.RESYNC_REQUIRED
    underreported = resync(owner, p, d, seat, 2, 3, 3,
                           [ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE)])
    assert underreported.status is StateStatus.REJECTED
    correct = resync(owner, p, d, seat, 2, 3, 4,
                     [ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE, ("KeyC",))])
    assert correct.status is StateStatus.APPLIED
    assert owner.snapshot(seat).pressed_keys == ("KeyC",)
    assert owner.apply_event(envelope(p, d, seat, 5, InputKind.KEY, InputPhase.BEGIN,
                                      KeyPayload("KeyD", True))).status is StateStatus.APPLIED


def test_key_capacity_backpressure_preserves_snapshot_and_sequence_for_recovery():
    owner, p, d, seat = owner_with_device()
    baseline = tuple(f"Key{i}" for i in range(256))
    resync(owner, p, d, seat, 1, 1, 1,
           [ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE, baseline)])
    before = owner.snapshot(seat)
    overflow = envelope(p, d, seat, 2, InputKind.KEY, InputPhase.BEGIN, KeyPayload("Overflow", True))
    assert owner.apply_event(overflow).status is StateStatus.BACKPRESSURE
    after = owner.snapshot(seat)
    assert after.revision == before.revision
    assert after.pressed_keys == before.pressed_keys
    recovery = envelope(p, d, seat, 2, InputKind.KEY, InputPhase.END, KeyPayload("Key0", False), event_id="e2-recovery")
    assert owner.apply_event(recovery).status is StateStatus.APPLIED
    assert "Key0" not in owner.snapshot(seat).pressed_keys


def test_event_receipt_fifo_eviction_does_not_erase_sequence_high_water():
    owner = SeatInputStateOwner(max_event_receipts=1)
    p, d, seat = refs()
    owner.register_device(DeviceInputProfile(d, frozenset({StateModality.KEYBOARD})), seat)
    resync(owner, p, d, seat, 1, 1, 1,
           [ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE)])
    event2 = envelope(p, d, seat, 2, InputKind.KEY, InputPhase.BEGIN, KeyPayload("KeyA", True))
    event3 = envelope(p, d, seat, 3, InputKind.KEY, InputPhase.BEGIN, KeyPayload("KeyB", True))
    owner.apply_event(event2)
    owner.apply_event(event3)
    assert owner.receipt(d, "e2") is None
    assert owner.apply_event(event2).status is StateStatus.STALE
    assert owner.snapshot(seat).pressed_keys == ("KeyA", "KeyB")


def test_resync_receipt_fifo_eviction_keeps_resync_revision_high_water():
    owner = SeatInputStateOwner(max_resync_receipts=1)
    p, d, seat = refs()
    owner.register_device(DeviceInputProfile(d, frozenset({StateModality.KEYBOARD})), seat)
    first = InputStateResync(p, d, seat, "clock", 1, 1, 1, ResyncReason.SYN_DROPPED,
                             (ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE),))
    second = InputStateResync(p, d, seat, "clock", 2, 2, 2, ResyncReason.SYN_DROPPED,
                              (ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE, ("KeyA",)),))
    assert owner.apply_resync(first).status is StateStatus.APPLIED
    assert owner.apply_resync(second).status is StateStatus.APPLIED
    assert owner.apply_resync(first).status is StateStatus.STALE
    assert owner.snapshot(seat).pressed_keys == ("KeyA",)


def test_fence_acknowledges_only_delivered_prefix_and_reclaims_exact_prefix():
    owner, provider, device, seat = owner_with_device(
        frozenset({StateModality.TOUCH}), "touch"
    )
    assert resync(
        owner, provider, device, seat, 1, 1, 1,
        [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)],
    ).status is StateStatus.APPLIED
    for sequence, contact_id in ((2, "a-contact"), (3, "b-contact")):
        stream = InputStreamRef(device, contact_id, 1)
        assert owner.apply_event(envelope(
            provider, device, seat, sequence, InputKind.TOUCH, InputPhase.BEGIN,
            TouchPayload(contact_id, sequence, sequence), stream=stream,
        )).status is StateStatus.APPLIED
    assert owner.disconnect_device(device).status is StateStatus.APPLIED
    emitted = owner.fences
    assert len(emitted) == 2
    revision = owner.revision

    assert owner.acknowledge_fences(emitted[1].fence_generation).status is StateStatus.REJECTED
    first = owner.read_fences(after_generation=0, limit=1)
    assert first == (emitted[0],)
    assert owner.read_fence_generation == emitted[0].fence_generation
    assert owner.acknowledge_fences(emitted[1].fence_generation).status is StateStatus.REJECTED

    ack1 = owner.acknowledge_fences(emitted[0].fence_generation)
    assert ack1.status is StateStatus.APPLIED
    assert ack1.acknowledged_fence_generation == emitted[0].fence_generation
    assert owner.fences == (emitted[1],)
    second = owner.read_fences(after_generation=emitted[0].fence_generation, limit=1)
    assert second == (emitted[1],)
    ack2 = owner.acknowledge_fences(emitted[1].fence_generation)
    assert ack2.status is StateStatus.APPLIED
    assert owner.fences == ()
    assert owner.acknowledged_fence_generation == emitted[1].fence_generation
    assert owner.acknowledge_fences(emitted[1].fence_generation).status is StateStatus.DUPLICATE
    assert owner.revision == revision  # delivery/ack bookkeeping is not input-state mutation
    with pytest.raises(FrozenInstanceError):
        ack2.reason = "changed"


def test_acknowledged_fences_release_capacity_without_evicting_unacknowledged_facts():
    owner = SeatInputStateOwner(max_fences=1)
    provider, first_device, seat = refs("touch-a")
    _, second_device, _ = refs("touch-b")
    for device in (first_device, second_device):
        assert owner.register_device(
            DeviceInputProfile(device, frozenset({StateModality.TOUCH})), seat
        ).status is StateStatus.APPLIED
        assert resync(
            owner, provider, device, seat, 1, 1, 1,
            [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)],
        ).status is StateStatus.APPLIED
        stream = InputStreamRef(device, "contact", 1)
        assert owner.apply_event(envelope(
            provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
            TouchPayload("contact", 2, 2), stream=stream,
        )).status is StateStatus.APPLIED

    assert owner.disconnect_device(first_device).status is StateStatus.APPLIED
    first_fence = owner.fences[0]
    blocked = owner.disconnect_device(second_device)
    assert blocked.status is StateStatus.BACKPRESSURE
    assert owner.fences == (first_fence,)
    assert tuple(
        (contact.device, contact.contact_id, contact.stream.generation)
        for contact in owner.snapshot(seat).active_contacts
    ) == ((second_device, "contact", 1),)

    assert owner.read_fences(after_generation=0) == (first_fence,)
    assert owner.acknowledge_fences(first_fence.fence_generation).status is StateStatus.APPLIED
    assert owner.fences == ()
    assert owner.disconnect_device(second_device).status is StateStatus.APPLIED
    assert len(owner.fences) == 1


def test_fence_generation_gaps_are_not_acknowledgeable_but_emitted_prefix_is():
    owner, provider, device, seat = owner_with_device(
        frozenset({StateModality.TOUCH}), "touch"
    )
    # Resync advances the state-fence epoch even though no stream exists to cancel.
    assert resync(
        owner, provider, device, seat, 1, 1, 1,
        [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)],
    ).status is StateStatus.APPLIED
    assert owner.fences == ()
    epoch_before_stream = owner.fence_generation
    assert epoch_before_stream > 0

    stream = InputStreamRef(device, "contact", 1)
    assert owner.apply_event(envelope(
        provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("contact", 2, 2), stream=stream,
    )).status is StateStatus.APPLIED
    assert owner.disconnect_device(device).status is StateStatus.APPLIED
    fence = owner.fences[0]
    assert fence.fence_generation == epoch_before_stream + 2
    assert owner.read_fences(after_generation=0) == (fence,)
    gap = fence.fence_generation - 1
    assert owner.acknowledge_fences(gap).status is StateStatus.REJECTED
    assert owner.acknowledge_fences(fence.fence_generation).status is StateStatus.APPLIED


def test_fence_read_cursor_cannot_skip_unread_or_revisit_acknowledged_prefix():
    owner, provider, device, seat = owner_with_device(
        frozenset({StateModality.TOUCH}), "touch"
    )
    assert resync(
        owner, provider, device, seat, 1, 1, 1,
        [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)],
    ).status is StateStatus.APPLIED
    stream = InputStreamRef(device, "contact", 1)
    owner.apply_event(envelope(
        provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("contact", 2, 2), stream=stream,
    ))
    owner.disconnect_device(device)
    fence = owner.fences[0]
    with pytest.raises(StateOwnerError):
        owner.read_fences(after_generation=fence.fence_generation)
    with pytest.raises(StateOwnerError):
        owner.read_fences(limit=257)
    assert owner.read_fences(after_generation=0) == (fence,)
    assert owner.acknowledge_fences(fence.fence_generation).status is StateStatus.APPLIED
    with pytest.raises(StateOwnerError):
        owner.read_fences(after_generation=0)


def test_shutdown_fences_can_be_drained_and_acknowledged_after_owner_closes():
    owner, provider, device, seat = owner_with_device(
        frozenset({StateModality.TOUCH}), "touch"
    )
    assert resync(
        owner, provider, device, seat, 1, 1, 1,
        [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)],
    ).status is StateStatus.APPLIED
    stream = InputStreamRef(device, "contact", 1)
    owner.apply_event(envelope(
        provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("contact", 2, 2), stream=stream,
    ))
    returned = owner.shutdown()
    assert len(returned) == 1
    batch = owner.read_fences(after_generation=0)
    assert batch == returned
    assert owner.acknowledge_fences(batch[-1].fence_generation).status is StateStatus.APPLIED
    assert owner.fences == ()
    assert owner.shutdown() == ()


def test_device_generation_highwater_survives_disconnect_and_seat_replacement():
    owner, provider, device, seat = owner_with_device(
        frozenset({StateModality.TOUCH}), "touch"
    )
    profile = DeviceInputProfile(device, frozenset({StateModality.TOUCH}))
    assert owner.disconnect_device(device).status is StateStatus.APPLIED
    assert owner.register_device(profile, seat).status is StateStatus.STALE

    device2 = DeviceRef(provider, device.device_id, 2, device.seat_id)
    profile2 = DeviceInputProfile(device2, frozenset({StateModality.TOUCH}))
    assert owner.register_device(profile2, seat).status is StateStatus.APPLIED
    assert owner.replace_seat(SeatRef(seat.owner_id, seat.seat_id, 2)).status is StateStatus.APPLIED
    new_seat = SeatRef(seat.owner_id, seat.seat_id, 2)
    assert owner.register_device(profile2, new_seat).status is StateStatus.STALE

    device3 = DeviceRef(provider, device.device_id, 3, device.seat_id)
    assert owner.register_device(
        DeviceInputProfile(device3, frozenset({StateModality.TOUCH})), new_seat
    ).status is StateStatus.APPLIED



def test_device_generation_replacement_fences_old_stream_and_requires_new_generation():
    owner, provider, device1, seat = owner_with_device(
        frozenset({StateModality.TOUCH}), "touch"
    )
    assert resync(
        owner, provider, device1, seat, 1, 1, 1,
        [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)],
    ).status is StateStatus.APPLIED
    old_stream = InputStreamRef(device1, "contact", 1)
    assert owner.apply_event(envelope(
        provider, device1, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("contact", 2, 2), stream=old_stream,
    )).status is StateStatus.APPLIED

    device2 = DeviceRef(provider, device1.device_id, 2, device1.seat_id)
    assert owner.register_device(
        DeviceInputProfile(device2, frozenset({StateModality.TOUCH})), seat
    ).status is StateStatus.APPLIED
    assert len(owner.fences) == 1
    (replacement_fence,) = owner.read_fences(limit=1)
    assert owner.acknowledge_fences(replacement_fence.fence_generation).status is StateStatus.APPLIED
    assert owner.apply_event(envelope(
        provider, device1, seat, 3, InputKind.TOUCH, InputPhase.END,
        TouchPayload("contact", 3, 3), stream=old_stream,
        event_id="old-device-end-after-replacement",
    )).status is StateStatus.STALE
    assert owner.register_device(
        DeviceInputProfile(device1, frozenset({StateModality.TOUCH})), seat
    ).status is StateStatus.STALE

    assert resync(
        owner, provider, device2, seat, 1, 1, 1,
        [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)],
    ).status is StateStatus.APPLIED
    assert owner.apply_event(envelope(
        provider, device2, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("contact", 2, 2), stream=InputStreamRef(device2, "contact", 1),
    )).status is StateStatus.APPLIED

def test_device_identity_highwater_capacity_is_non_evictable_but_known_identity_can_advance():
    owner = SeatInputStateOwner(max_device_identities=1)
    provider, device, seat = refs("touch")
    profile = DeviceInputProfile(device, frozenset({StateModality.TOUCH}))
    assert owner.register_device(profile, seat).status is StateStatus.APPLIED
    assert owner.disconnect_device(device).status is StateStatus.APPLIED

    other = DeviceRef(provider, "other-device", 1, seat.seat_id)
    revision = owner.revision
    assert owner.register_device(
        DeviceInputProfile(other, frozenset({StateModality.TOUCH})), seat
    ).status is StateStatus.BACKPRESSURE
    assert owner.revision == revision
    assert owner.snapshot(seat).device_validity == ()

    provider2 = ProviderRef(
        provider.owner_id, provider.provider_id, 2, InputTrustClass.TEST_PROVIDER
    )
    replacement_key = DeviceRef(provider2, device.device_id, 1, device.seat_id)
    assert owner.register_device(
        DeviceInputProfile(replacement_key, frozenset({StateModality.TOUCH})), seat
    ).status is StateStatus.BACKPRESSURE
    assert owner.revision == revision

    newer = DeviceRef(provider, device.device_id, 2, device.seat_id)
    assert owner.register_device(
        DeviceInputProfile(newer, frozenset({StateModality.TOUCH})), seat
    ).status is StateStatus.APPLIED


def test_provider_generation_replacement_uses_a_distinct_exact_provider_key():
    owner, provider1, device1, seat = owner_with_device(
        frozenset({StateModality.TOUCH}), "touch"
    )
    assert resync(
        owner, provider1, device1, seat, 1, 1, 1,
        [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)],
    ).status is StateStatus.APPLIED
    old_stream = InputStreamRef(device1, "contact", 1)
    assert owner.apply_event(envelope(
        provider1, device1, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("contact", 2, 2), stream=old_stream,
    )).status is StateStatus.APPLIED

    provider2 = ProviderRef(
        provider1.owner_id, provider1.provider_id, 2, InputTrustClass.TEST_PROVIDER
    )
    device2 = DeviceRef(provider2, device1.device_id, 1, device1.seat_id)
    assert owner.register_device(
        DeviceInputProfile(device2, frozenset({StateModality.TOUCH})), seat
    ).status is StateStatus.APPLIED
    assert len(owner.fences) == 1
    assert tuple(item[0] for item in owner.snapshot(seat).device_validity) == (device2,)
    assert resync(
        owner, provider2, device2, seat, 1, 1, 1,
        [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)],
    ).status is StateStatus.APPLIED
    new_stream = InputStreamRef(device2, "contact", 1)
    assert owner.apply_event(envelope(
        provider2, device2, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("contact", 2, 2), stream=new_stream,
    )).status is StateStatus.APPLIED

    (provider_replacement_fence,) = owner.read_fences(limit=1)
    assert owner.acknowledge_fences(provider_replacement_fence.fence_generation).status is StateStatus.APPLIED
    old_provider_new_device = DeviceRef(provider1, device1.device_id, 2, device1.seat_id)
    assert owner.register_device(
        DeviceInputProfile(old_provider_new_device, frozenset({StateModality.TOUCH})), seat
    ).status is StateStatus.STALE


def test_provider_ref_trust_class_cannot_change_without_generation_replacement():
    owner, provider, device, seat = owner_with_device()
    changed_trust = ProviderRef(
        provider.owner_id, provider.provider_id, provider.generation,
        InputTrustClass.VIRTUAL_PROVIDER,
    )
    changed_device = DeviceRef(changed_trust, device.device_id, device.generation, device.seat_id)
    assert owner.register_device(
        DeviceInputProfile(changed_device, frozenset({StateModality.KEYBOARD})), seat
    ).status is StateStatus.REJECTED

    replacement = ProviderRef(
        provider.owner_id, provider.provider_id, provider.generation + 1,
        InputTrustClass.VIRTUAL_PROVIDER,
    )
    replacement_device = DeviceRef(replacement, device.device_id, 1, device.seat_id)
    assert owner.register_device(
        DeviceInputProfile(replacement_device, frozenset({StateModality.KEYBOARD})), seat
    ).status is StateStatus.APPLIED


def test_stream_generation_highwater_survives_end_cancel_and_resync():
    owner, provider, device, seat = owner_with_device(
        frozenset({StateModality.TOUCH}), "touch"
    )
    assert resync(
        owner, provider, device, seat, 1, 1, 1,
        [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)],
    ).status is StateStatus.APPLIED

    def touch(sequence, phase, generation, event_id):
        return envelope(
            provider, device, seat, sequence, InputKind.TOUCH, phase,
            TouchPayload("contact", sequence, sequence),
            stream=InputStreamRef(device, "contact", generation), event_id=event_id,
        )

    assert owner.apply_event(touch(2, InputPhase.BEGIN, 1, "begin-1")).status is StateStatus.APPLIED
    assert owner.apply_event(touch(3, InputPhase.END, 1, "end-1")).status is StateStatus.APPLIED
    assert owner.apply_event(touch(4, InputPhase.BEGIN, 1, "stale-begin-1")).status is StateStatus.STALE
    assert owner.apply_event(touch(4, InputPhase.BEGIN, 2, "begin-2")).status is StateStatus.APPLIED
    assert owner.apply_event(touch(5, InputPhase.CANCEL, 2, "cancel-2")).status is StateStatus.APPLIED
    assert owner.apply_event(touch(6, InputPhase.BEGIN, 2, "stale-begin-2")).status is StateStatus.STALE
    assert owner.apply_event(touch(6, InputPhase.BEGIN, 3, "begin-3")).status is StateStatus.APPLIED

    assert resync(
        owner, provider, device, seat, 2, 7, 7,
        [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)],
    ).status is StateStatus.APPLIED
    (resync_fence,) = owner.read_fences(limit=1)
    assert owner.apply_event(touch(8, InputPhase.BEGIN, 3, "stale-begin-after-resync")).status is StateStatus.BACKPRESSURE
    assert owner.acknowledge_fences(resync_fence.fence_generation).status is StateStatus.APPLIED
    assert owner.apply_event(touch(8, InputPhase.BEGIN, 3, "stale-begin-after-resync")).status is StateStatus.STALE
    assert owner.apply_event(touch(8, InputPhase.BEGIN, 4, "begin-4")).status is StateStatus.APPLIED


def test_stream_identity_highwater_capacity_is_non_evictable_and_reusable_identity_must_advance():
    owner = SeatInputStateOwner(max_stream_identities=1)
    provider, device, seat = refs("touch")
    assert owner.register_device(
        DeviceInputProfile(device, frozenset({StateModality.TOUCH})), seat
    ).status is StateStatus.APPLIED
    assert resync(
        owner, provider, device, seat, 1, 1, 1,
        [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)],
    ).status is StateStatus.APPLIED
    first = InputStreamRef(device, "first", 1)
    assert owner.apply_event(envelope(
        provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("first", 2, 2), stream=first,
    )).status is StateStatus.APPLIED
    assert owner.apply_event(envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.END,
        TouchPayload("first", 3, 3), stream=first,
    )).status is StateStatus.APPLIED

    revision = owner.revision
    blocked = owner.apply_event(envelope(
        provider, device, seat, 4, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("second", 4, 4), stream=InputStreamRef(device, "second", 1),
        event_id="new-stream-over-capacity",
    ))
    assert blocked.status is StateStatus.BACKPRESSURE
    assert owner.revision == revision
    assert owner.snapshot(seat).active_contacts == ()

    assert owner.apply_event(envelope(
        provider, device, seat, 4, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("first", 4, 4), stream=InputStreamRef(device, "first", 2),
        event_id="same-stream-new-generation",
    )).status is StateStatus.APPLIED


def test_stream_namespace_is_shared_by_pointer_and_touch_modalities():
    owner = SeatInputStateOwner()
    provider, device, seat = refs("hybrid")
    modalities = frozenset({StateModality.TOUCH, StateModality.POINTER})
    assert owner.register_device(
        DeviceInputProfile(device, modalities, pointer_id="mouse"), seat
    ).status is StateStatus.APPLIED
    assert resync(
        owner, provider, device, seat, 1, 1, 1,
        [
            ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE),
            ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),
        ],
    ).status is StateStatus.APPLIED

    touch1 = InputStreamRef(device, "shared-stream", 1)
    assert owner.apply_event(envelope(
        provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("shared-stream", 10, 10), stream=touch1,
    )).status is StateStatus.APPLIED
    pointer2 = InputStreamRef(device, "shared-stream", 2)
    collision = owner.apply_event(envelope(
        provider, device, seat, 3, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("mouse", 20, 20, ("primary",)), stream=pointer2,
    ))
    assert collision.status is StateStatus.REJECTED

    assert owner.apply_event(envelope(
        provider, device, seat, 3, InputKind.TOUCH, InputPhase.END,
        TouchPayload("shared-stream", 11, 11), stream=touch1,
        event_id="touch-end-after-collision",
    )).status is StateStatus.APPLIED
    assert owner.apply_event(envelope(
        provider, device, seat, 4, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("mouse", 20, 20, ("primary",)), stream=pointer2,
    )).status is StateStatus.APPLIED
    assert owner.apply_event(envelope(
        provider, device, seat, 5, InputKind.POINTER, InputPhase.END,
        PointerPayload("mouse", 20, 20, ()), stream=pointer2,
    )).status is StateStatus.APPLIED
    assert owner.apply_event(envelope(
        provider, device, seat, 6, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("mouse", 21, 21, ("primary",)),
        stream=pointer2, event_id="stale-pointer-generation",
    )).status is StateStatus.STALE
    assert owner.apply_event(envelope(
        provider, device, seat, 6, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("mouse", 21, 21, ("primary",)),
        stream=InputStreamRef(device, "shared-stream", 3), event_id="new-pointer-generation",
    )).status is StateStatus.APPLIED


def test_stream_generation_namespace_is_exact_device_ref_after_device_replacement():
    owner, provider, device1, seat = owner_with_device(
        frozenset({StateModality.TOUCH}), "touch"
    )
    assert resync(
        owner, provider, device1, seat, 1, 1, 1,
        [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)],
    ).status is StateStatus.APPLIED
    stream1 = InputStreamRef(device1, "contact", 1)
    assert owner.apply_event(envelope(
        provider, device1, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("contact", 2, 2), stream=stream1,
    )).status is StateStatus.APPLIED
    assert owner.disconnect_device(device1).status is StateStatus.APPLIED
    (disconnect_fence,) = owner.read_fences(limit=1)
    assert owner.acknowledge_fences(disconnect_fence.fence_generation).status is StateStatus.APPLIED

    device2 = DeviceRef(provider, device1.device_id, 2, device1.seat_id)
    assert owner.register_device(
        DeviceInputProfile(device2, frozenset({StateModality.TOUCH})), seat
    ).status is StateStatus.APPLIED
    assert resync(
        owner, provider, device2, seat, 1, 1, 1,
        [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)],
    ).status is StateStatus.APPLIED
    stream2 = InputStreamRef(device2, "contact", 1)
    assert owner.apply_event(envelope(
        provider, device2, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("contact", 2, 2), stream=stream2,
    )).status is StateStatus.APPLIED


def test_identity_highwater_limits_can_be_lowered_but_never_raised():
    with pytest.raises(StateOwnerError):
        SeatInputStateOwner(max_device_identities=129)
    with pytest.raises(StateOwnerError):
        SeatInputStateOwner(max_stream_identities=257)
    assert SeatInputStateOwner(max_device_identities=1, max_stream_identities=1)


def test_owner_identity_is_stable_per_instance_and_bound_to_generated_event_receipts():
    owner, provider, device, seat = owner_with_device(
        frozenset({StateModality.KEYBOARD}), "keyboard"
    )
    first_identity = owner.identity
    assert owner.identity is first_identity
    peer = SeatInputStateOwner(owner_id=owner.owner_id, generation=owner.generation)
    assert peer.identity.owner_id == first_identity.owner_id
    assert peer.identity.generation == first_identity.generation
    assert peer.identity.instance_id != first_identity.instance_id

    assert resync(
        owner, provider, device, seat, 1, 1, 1,
        [ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE)],
    ).status is StateStatus.APPLIED
    event = envelope(
        provider, device, seat, 2, InputKind.KEY, InputPhase.BEGIN,
        KeyPayload("KeyA", True),
    )
    applied = owner.apply_event(event)
    assert applied.status is StateStatus.APPLIED
    assert applied.state_owner == first_identity
    duplicate = owner.apply_event(event)
    assert duplicate.status is StateStatus.DUPLICATE
    assert duplicate.state_owner == first_identity
    assert peer.identity != applied.state_owner


def test_stream_inspection_reports_active_and_exact_terminal_event_without_mutation():
    owner, provider, device, seat = owner_with_device(
        frozenset({StateModality.TOUCH}), "touch-inspect"
    )
    assert resync(owner, provider, device, seat, 1, 1, 1,
                  [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)]).status is StateStatus.APPLIED
    stream = InputStreamRef(device, "finger", 1)
    begin = envelope(provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
                     TouchPayload("finger", 1, 2), stream=stream, event_id="inspect-begin")
    assert owner.apply_event(begin).status is StateStatus.APPLIED
    revision = owner.revision
    active = owner.inspect_stream_generation(device, "finger", 1)
    assert active.status is StreamGenerationStatus.CURRENT_ACTIVE
    assert active.active_stream == stream
    assert active.highwater == 1
    assert active.state_owner == owner.identity
    assert owner.revision == revision

    terminal = envelope(provider, device, seat, 3, InputKind.TOUCH, InputPhase.END,
                        TouchPayload("finger", 2, 3), stream=stream, event_id="inspect-end")
    assert owner.apply_event(terminal).status is StateStatus.APPLIED
    revision = owner.revision
    ended = owner.inspect_stream_generation(device, "finger", 1)
    assert ended.status is StreamGenerationStatus.CURRENT_ENDED
    assert ended.active_stream is None
    assert (ended.terminal_event_id, ended.terminal_sequence, ended.terminal_phase) == (
        "inspect-end", 3, InputPhase.END)
    assert owner.revision == revision


def test_stream_inspection_distinguishes_unseen_newer_superseded_and_device_scope():
    owner, provider, device, seat = owner_with_device(
        frozenset({StateModality.TOUCH}), "touch-inspect-scope"
    )
    assert resync(owner, provider, device, seat, 1, 1, 1,
                  [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)]).status is StateStatus.APPLIED
    assert owner.inspect_stream_generation(device, "unknown", 1).status is StreamGenerationStatus.STREAM_UNSEEN
    stream1 = InputStreamRef(device, "scoped", 1)
    assert owner.apply_event(envelope(provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("scoped", 1, 1), stream=stream1)).status is StateStatus.APPLIED
    assert owner.inspect_stream_generation(device, "scoped", 2).status is StreamGenerationStatus.NEWER_CANDIDATE
    end = envelope(provider, device, seat, 3, InputKind.TOUCH, InputPhase.END,
        TouchPayload("scoped", 2, 2), stream=stream1)
    assert owner.apply_event(end).status is StateStatus.APPLIED
    stream2 = InputStreamRef(device, "scoped", 2)
    assert owner.apply_event(envelope(provider, device, seat, 4, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("scoped", 3, 3), stream=stream2)).status is StateStatus.APPLIED
    assert owner.inspect_stream_generation(device, "scoped", 1).status is StreamGenerationStatus.SUPERSEDED

    other_provider, other_device, _ = refs("touch-inspect-other")
    assert owner.register_device(DeviceInputProfile(other_device, frozenset({StateModality.TOUCH})), seat).status is StateStatus.APPLIED
    assert owner.inspect_stream_generation(other_device, "scoped", 1).status is StreamGenerationStatus.STREAM_UNSEEN


def test_stream_inspection_marks_resync_fence_device_inactive_and_owner_closed():
    owner, provider, device, seat = owner_with_device(
        frozenset({StateModality.TOUCH}), "touch-inspect-fence"
    )
    assert resync(owner, provider, device, seat, 1, 1, 1,
                  [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)]).status is StateStatus.APPLIED
    stream = InputStreamRef(device, "fenced", 1)
    assert owner.apply_event(envelope(provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("fenced", 1, 1), stream=stream)).status is StateStatus.APPLIED
    assert resync(owner, provider, device, seat, 2, 3, 3,
                  [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)]).status is StateStatus.APPLIED
    assert owner.inspect_stream_generation(device, "fenced", 1).status is StreamGenerationStatus.CURRENT_FENCED
    (resync_fence,) = owner.read_fences(limit=1)
    assert owner.disconnect_device(device).status is StateStatus.BACKPRESSURE
    assert owner.acknowledge_fences(resync_fence.fence_generation).status is StateStatus.APPLIED
    assert owner.disconnect_device(device).status is StateStatus.APPLIED
    assert owner.inspect_stream_generation(device, "fenced", 1).status is StreamGenerationStatus.DEVICE_INACTIVE
    assert owner.shutdown() == owner.fences
    assert owner.inspect_stream_generation(device, "fenced", 1).status is StreamGenerationStatus.OWNER_CLOSED


def test_stream_retirement_metadata_uses_same_non_evictable_identity_capacity():
    owner = SeatInputStateOwner(max_stream_identities=1)
    provider, device, seat = refs("touch-retirement-capacity")
    assert owner.register_device(DeviceInputProfile(device, frozenset({StateModality.TOUCH})), seat).status is StateStatus.APPLIED
    assert resync(owner, provider, device, seat, 1, 1, 1,
                  [ModalityBaseline(InputModality.TOUCH, BaselineValidity.COMPLETE)]).status is StateStatus.APPLIED
    stream = InputStreamRef(device, "retained", 1)
    assert owner.apply_event(envelope(provider, device, seat, 2, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("retained", 1, 1), stream=stream)).status is StateStatus.APPLIED
    assert owner.apply_event(envelope(provider, device, seat, 3, InputKind.TOUCH, InputPhase.END,
        TouchPayload("retained", 2, 2), stream=stream)).status is StateStatus.APPLIED
    assert owner.inspect_stream_generation(device, "retained", 1).status is StreamGenerationStatus.CURRENT_ENDED
    blocked = owner.apply_event(envelope(provider, device, seat, 4, InputKind.TOUCH, InputPhase.BEGIN,
        TouchPayload("second", 3, 3), stream=InputStreamRef(device, "second", 1),
        event_id="retirement-capacity-blocked"))
    assert blocked.status is StateStatus.BACKPRESSURE
    assert owner.inspect_stream_generation(device, "retained", 1).status is StreamGenerationStatus.CURRENT_ENDED


def test_admission_reservation_serializes_same_device_mutations_and_allows_sibling_device():
    owner, provider, device, seat = owner_with_device(
        frozenset({StateModality.POINTER}), "pointer", "pointer-0")
    mapping = DisplayMappingRef("display", "d0", 1)
    assert resync(owner, provider, device, seat, 1, 1, 1, [
        ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),
    ]).status is StateStatus.APPLIED
    stream = InputStreamRef(device, "pointer-stream", 1)
    applied = owner.apply_event(envelope(
        provider, device, seat, 2, InputKind.POINTER, InputPhase.BEGIN,
        PointerPayload("pointer-0", 10, 10, ("primary",)), stream=stream, mapping=mapping))
    assert applied.status is StateStatus.APPLIED
    reserved = owner.reserve_admission(applied, seat, stream)
    assert reserved.status is StateStatus.APPLIED
    token = reserved.reservation
    assert token is not None

    later = envelope(
        provider, device, seat, 3, InputKind.POINTER, InputPhase.UPDATE,
        PointerPayload("pointer-0", 11, 11, ("primary",)), stream=stream, mapping=mapping)
    assert owner.apply_event(later).status is StateStatus.BACKPRESSURE
    assert owner.disconnect_device(device).status is StateStatus.BACKPRESSURE
    assert owner.replace_seat(SeatRef(seat.owner_id, seat.seat_id, seat.generation + 1)).status is StateStatus.BACKPRESSURE
    assert resync(owner, provider, device, seat, 2, 3, 3, [
        ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),
    ]).status is StateStatus.BACKPRESSURE
    with pytest.raises(StateOwnerError):
        owner.invalidate_mapping(mapping)
    with pytest.raises(StateOwnerError):
        owner.shutdown()

    sibling_provider, sibling, _ = refs("pointer-sibling")
    assert owner.register_device(
        DeviceInputProfile(sibling, frozenset({StateModality.POINTER}), "pointer-0"), seat,
    ).status is StateStatus.APPLIED
    assert owner.release_admission(token) is True
    assert owner.release_admission(token) is False
    foreign = SeatInputStateOwner()
    assert foreign.release_admission(token) is False
    assert owner.apply_event(later).status is StateStatus.APPLIED


def test_wheel_prior_pointer_sample_can_be_reserved_after_unrelated_device_sequence_advance():
    owner, provider, device, seat = owner_with_device(
        frozenset({StateModality.POINTER, StateModality.KEYBOARD}), "wheel-device", "pointer-0")
    mapping = DisplayMappingRef("display", "wheel-display", 1)
    assert resync(owner, provider, device, seat, 1, 1, 1, [
        ModalityBaseline(InputModality.POINTER, BaselineValidity.COMPLETE),
        ModalityBaseline(InputModality.KEYBOARD, BaselineValidity.COMPLETE),
    ]).status is StateStatus.APPLIED
    pointer_receipt = owner.apply_event(envelope(
        provider, device, seat, 2, InputKind.POINTER, InputPhase.UPDATE,
        PointerPayload("pointer-0", 10, 10, ()), mapping=mapping))
    assert pointer_receipt.status is StateStatus.APPLIED
    assert owner.apply_event(envelope(
        provider, device, seat, 3, InputKind.KEY, InputPhase.BEGIN,
        KeyPayload("KeyA", True))).status is StateStatus.APPLIED

    reserved = owner.reserve_admission(
        pointer_receipt, seat, prior_pointer_sample=True, pointer_mapping=mapping)
    assert reserved.status is StateStatus.APPLIED
    assert reserved.reservation is not None
    assert owner.apply_event(envelope(
        provider, device, seat, 4, InputKind.KEY, InputPhase.END,
        KeyPayload("KeyA", False))).status is StateStatus.BACKPRESSURE
    with pytest.raises(StateOwnerError):
        owner.invalidate_mapping(mapping)
    assert owner.release_admission(reserved.reservation) is True
    assert owner.apply_event(envelope(
        provider, device, seat, 4, InputKind.KEY, InputPhase.END,
        KeyPayload("KeyA", False))).status is StateStatus.APPLIED
