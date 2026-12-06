import pytest

from runtime.input_contracts import (
    AssistivePayload, CancellationReason, CoordinateSpace, DeviceRef,
    GesturePayload, InputContractError, InputEvent, InputKind, InputPhase,
    InputStreamRef, InputTrustClass, KeyPayload, MonotonicStamp, PointerPayload,
    ProviderRef, ReceiptStatus, StreamCancellation, TextCompositionPayload,
    WheelPayload, event_fingerprint,
)
from runtime.spatial_contracts import DisplayMappingRef


@pytest.fixture
def provider():
    return ProviderRef("input-provider", "synthetic", 1, InputTrustClass.TEST_PROVIDER)


@pytest.fixture
def device(provider):
    return DeviceRef(provider, "device-1", 1, "seat-0")


def event(device, kind, payload, *, phase=InputPhase.UPDATE, mapping=None, space=CoordinateSpace.NONE, stream=None):
    return InputEvent(
        provider=device.provider, device=device, sequence=1, event_id="event-1",
        stamp=MonotonicStamp("test-clock", 100), kind=kind, phase=phase,
        payload=payload, stream=stream, mapping=mapping, coordinate_space=space,
    )


def test_keyboard_event_is_immutable_and_fingerprinted(device):
    value = event(device, InputKind.KEY, KeyPayload("KeyA", True))
    assert event_fingerprint(value) == event_fingerprint(value)
    with pytest.raises((AttributeError, TypeError)):
        value.sequence = 2


def test_spatial_event_requires_exact_mapping_and_coordinate_space(device):
    payload = PointerPayload("pointer-0", 12.5, 20.0)
    with pytest.raises(InputContractError):
        event(device, InputKind.POINTER, payload)
    mapping = DisplayMappingRef("display-owner", "display-0", 3)
    value = event(device, InputKind.POINTER, payload, mapping=mapping,
                  space=CoordinateSpace.DISPLAY_LOGICAL)
    assert value.mapping == mapping


def test_provider_cannot_spoof_device_owner_or_focus_target(device, provider):
    other = ProviderRef("other", "spoof", 1, InputTrustClass.TEST_PROVIDER)
    with pytest.raises(InputContractError):
        InputEvent(other, device, 1, "e", MonotonicStamp("clock", 1),
                   InputKind.KEY, InputPhase.BEGIN, KeyPayload("A", True))
    # The event schema has no caller-controlled target/focus field at all.
    with pytest.raises(TypeError):
        InputEvent(provider, device, 1, "e", MonotonicStamp("clock", 1),
                   InputKind.KEY, InputPhase.BEGIN, KeyPayload("A", True),
                   target_focus=object())


def test_payload_kind_mismatch_and_unbounded_text_rejected(device):
    with pytest.raises(InputContractError):
        event(device, InputKind.KEY, PointerPayload("p", 1, 2))
    with pytest.raises(InputContractError):
        TextCompositionPayload("composition", 0, "x" * 4097, 0, 0)


def test_monotonic_clock_and_device_generation_are_explicit(device):
    stream = InputStreamRef(device, "pointer-stream", 1)
    value = event(device, InputKind.KEY, KeyPayload("Enter", True), stream=stream)
    assert value.stamp.clock_domain_id == "test-clock"
    replacement = DeviceRef(device.provider, device.device_id, 2, device.seat_id)
    assert replacement != device


def test_wheel_and_gesture_have_typed_payloads(device):
    mapping = DisplayMappingRef("display-owner", "display-0", 1)
    wheel = event(device, InputKind.WHEEL, WheelPayload(0, -1), mapping=mapping,
                  space=CoordinateSpace.DISPLAY_LOGICAL)
    gesture = event(device, InputKind.GESTURE, GesturePayload("pinch", ("p0", "p1"), 2, 3),
                    mapping=mapping, space=CoordinateSpace.DISPLAY_LOGICAL)
    assert wheel.kind is InputKind.WHEEL
    assert gesture.payload.pointer_ids == ("p0", "p1")


def test_text_and_assistive_payloads_are_separate_families(device):
    text = event(device, InputKind.TEXT_COMPOSITION,
                 TextCompositionPayload("ime-1", 1, "hello", 0, 5))
    assistive = event(device, InputKind.ASSISTIVE, AssistivePayload("next"))
    assert text.kind is InputKind.TEXT_COMPOSITION
    assert assistive.kind is InputKind.ASSISTIVE


def test_cancellation_is_typed_and_generation_fenced(device):
    stream = InputStreamRef(device, "touch-1", 2)
    cancel = StreamCancellation(stream, CancellationReason.DEVICE_DISCONNECTED, 4)
    assert cancel.stream.generation == 2
    assert ReceiptStatus.BACKPRESSURE.value == "backpressure"
