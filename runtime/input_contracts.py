"""Neutral immutable normalized-input contracts (input/1).

No device I/O, provider discovery, routing, focus mutation, or platform imports.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import hashlib
import math
from typing import TypeAlias

from runtime.spatial_contracts import DisplayMappingRef


INPUT_CONTRACT_VERSION = "input/1"
MAX_ID_BYTES = 256
MAX_TEXT_BYTES = 4096
MAX_COORDINATE = 1_000_000_000


class InputContractError(ValueError):
    """Invalid normalized input contract value."""


def _text(value: object, name: str, limit: int = MAX_ID_BYTES) -> None:
    if not isinstance(value, str) or not value.strip():
        raise InputContractError(f"{name} must be a non-empty string")
    if len(value.encode("utf-8")) > limit:
        raise InputContractError(f"{name} exceeds {limit} UTF-8 bytes")


def _positive(value: object, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise InputContractError(f"{name} must be a positive integer")


def _nonnegative(value: object, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise InputContractError(f"{name} must be a non-negative integer")


def _finite(value: object, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise InputContractError(f"{name} must be a finite number")
    if abs(value) > MAX_COORDINATE:
        raise InputContractError(f"{name} exceeds the bounded coordinate range")


class InputModality(str, Enum):
    KEYBOARD = "keyboard"
    POINTER = "pointer"
    WHEEL = "wheel"
    TOUCH = "touch"
    GESTURE = "gesture"
    TEXT_COMPOSITION = "text_composition"
    ASSISTIVE = "assistive"


class InputKind(str, Enum):
    KEY = "key"
    POINTER = "pointer"
    WHEEL = "wheel"
    TOUCH = "touch"
    GESTURE = "gesture"
    TEXT_COMPOSITION = "text_composition"
    ASSISTIVE = "assistive"


class InputPhase(str, Enum):
    BEGIN = "begin"
    UPDATE = "update"
    END = "end"
    CANCEL = "cancel"
    COMMIT = "commit"
    REPEAT = "repeat"


class InputTrustClass(str, Enum):
    OS_PROVIDER = "os_provider"
    VIRTUAL_PROVIDER = "virtual_provider"
    TEST_PROVIDER = "test_provider"


class CoordinateSpace(str, Enum):
    NONE = "none"
    DISPLAY_LOGICAL = "display_logical"
    NORMALIZED = "normalized"


@dataclass(frozen=True, slots=True)
class ProviderRef:
    owner_id: str
    provider_id: str
    generation: int
    trust: InputTrustClass

    def __post_init__(self) -> None:
        _text(self.owner_id, "provider owner")
        _text(self.provider_id, "provider id")
        _positive(self.generation, "provider generation")
        if not isinstance(self.trust, InputTrustClass):
            raise InputContractError("provider trust must be typed")


@dataclass(frozen=True, slots=True)
class DeviceRef:
    provider: ProviderRef
    device_id: str
    generation: int
    seat_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.provider, ProviderRef):
            raise InputContractError("device provider must be ProviderRef")
        _text(self.device_id, "device id")
        _positive(self.generation, "device generation")
        _text(self.seat_id, "seat id")


@dataclass(frozen=True, slots=True)
class MonotonicStamp:
    clock_domain_id: str
    monotonic_ns: int

    def __post_init__(self) -> None:
        _text(self.clock_domain_id, "clock domain id")
        _nonnegative(self.monotonic_ns, "monotonic timestamp")


@dataclass(frozen=True, slots=True)
class InputStreamRef:
    device: DeviceRef
    stream_id: str
    generation: int

    def __post_init__(self) -> None:
        if not isinstance(self.device, DeviceRef):
            raise InputContractError("stream device must be DeviceRef")
        _text(self.stream_id, "stream id")
        _positive(self.generation, "stream generation")


@dataclass(frozen=True, slots=True)
class KeyPayload:
    key_code: str
    pressed: bool
    repeat_count: int = 0

    def __post_init__(self) -> None:
        _text(self.key_code, "key code", 64)
        if not isinstance(self.pressed, bool):
            raise InputContractError("pressed must be boolean")
        _nonnegative(self.repeat_count, "repeat count")


@dataclass(frozen=True, slots=True)
class PointerPayload:
    pointer_id: str
    x: float
    y: float
    buttons: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _text(self.pointer_id, "pointer id")
        _finite(self.x, "pointer x")
        _finite(self.y, "pointer y")
        if not isinstance(self.buttons, tuple) or any(not isinstance(x, str) or not x for x in self.buttons):
            raise InputContractError("buttons must be an immutable tuple of non-empty strings")
        if len(self.buttons) > 16:
            raise InputContractError("too many pointer buttons")


@dataclass(frozen=True, slots=True)
class WheelPayload:
    delta_x: float
    delta_y: float
    unit: str = "logical"

    def __post_init__(self) -> None:
        _finite(self.delta_x, "wheel delta x")
        _finite(self.delta_y, "wheel delta y")
        if self.unit not in {"logical", "line", "page"}:
            raise InputContractError("unsupported wheel unit")


@dataclass(frozen=True, slots=True)
class TouchPayload:
    contact_id: str
    x: float
    y: float
    pressure: float | None = None

    def __post_init__(self) -> None:
        _text(self.contact_id, "touch contact id")
        _finite(self.x, "touch x")
        _finite(self.y, "touch y")
        if self.pressure is not None:
            _finite(self.pressure, "touch pressure")
            if not 0 <= self.pressure <= 1:
                raise InputContractError("touch pressure must be in [0, 1]")


@dataclass(frozen=True, slots=True)
class GesturePayload:
    gesture: str
    pointer_ids: tuple[str, ...]
    x: float
    y: float

    def __post_init__(self) -> None:
        _text(self.gesture, "gesture")
        if not isinstance(self.pointer_ids, tuple) or not self.pointer_ids:
            raise InputContractError("gesture pointer_ids must be a non-empty tuple")
        if len(self.pointer_ids) > 16 or any(not isinstance(x, str) or not x for x in self.pointer_ids):
            raise InputContractError("invalid gesture pointer_ids")
        _finite(self.x, "gesture x")
        _finite(self.y, "gesture y")


@dataclass(frozen=True, slots=True)
class TextCompositionPayload:
    composition_id: str
    revision: int
    text: str
    selection_start: int
    selection_end: int

    def __post_init__(self) -> None:
        _text(self.composition_id, "composition id")
        _nonnegative(self.revision, "composition revision")
        if not isinstance(self.text, str) or len(self.text.encode("utf-8")) > MAX_TEXT_BYTES:
            raise InputContractError("composition text exceeds the bounded text payload")
        _nonnegative(self.selection_start, "selection start")
        _nonnegative(self.selection_end, "selection end")
        if self.selection_start > len(self.text) or self.selection_end > len(self.text):
            raise InputContractError("composition selection exceeds text length")


@dataclass(frozen=True, slots=True)
class AssistivePayload:
    command: str
    semantic_target_id: str | None = None

    def __post_init__(self) -> None:
        _text(self.command, "assistive command", 64)
        if self.semantic_target_id is not None:
            _text(self.semantic_target_id, "semantic target id")


InputPayload: TypeAlias = (
    KeyPayload | PointerPayload | WheelPayload | TouchPayload |
    GesturePayload | TextCompositionPayload | AssistivePayload
)


_KIND_PAYLOAD = {
    InputKind.KEY: KeyPayload,
    InputKind.POINTER: PointerPayload,
    InputKind.WHEEL: WheelPayload,
    InputKind.TOUCH: TouchPayload,
    InputKind.GESTURE: GesturePayload,
    InputKind.TEXT_COMPOSITION: TextCompositionPayload,
    InputKind.ASSISTIVE: AssistivePayload,
}


@dataclass(frozen=True, slots=True)
class InputEvent:
    provider: ProviderRef
    device: DeviceRef
    sequence: int
    event_id: str
    stamp: MonotonicStamp
    kind: InputKind
    phase: InputPhase
    payload: InputPayload
    stream: InputStreamRef | None = None
    mapping: DisplayMappingRef | None = None
    coordinate_space: CoordinateSpace = CoordinateSpace.NONE

    def __post_init__(self) -> None:
        if not isinstance(self.provider, ProviderRef) or not isinstance(self.device, DeviceRef):
            raise InputContractError("event provider/device identity must be typed")
        if self.provider != self.device.provider:
            raise InputContractError("event provider must match device provider")
        _positive(self.sequence, "event sequence")
        _text(self.event_id, "event id")
        if not isinstance(self.stamp, MonotonicStamp):
            raise InputContractError("event stamp must be MonotonicStamp")
        if not isinstance(self.kind, InputKind) or not isinstance(self.phase, InputPhase):
            raise InputContractError("event kind and phase must be typed")
        if not isinstance(self.payload, _KIND_PAYLOAD[self.kind]):
            raise InputContractError("payload type does not match event kind")
        if self.stream is not None and self.stream.device != self.device:
            raise InputContractError("stream must belong to the event device")
        spatial = self.kind in {InputKind.POINTER, InputKind.WHEEL, InputKind.TOUCH, InputKind.GESTURE}
        if spatial:
            if not isinstance(self.mapping, DisplayMappingRef):
                raise InputContractError("spatial input requires exact DisplayMappingRef")
            if self.coordinate_space not in {CoordinateSpace.DISPLAY_LOGICAL, CoordinateSpace.NORMALIZED}:
                raise InputContractError("spatial input requires an explicit coordinate space")
        elif self.mapping is not None or self.coordinate_space is not CoordinateSpace.NONE:
            raise InputContractError("non-spatial input cannot carry display mapping")


@dataclass(frozen=True, slots=True)
class EventFingerprint:
    algorithm: str
    digest_hex: str

    def __post_init__(self) -> None:
        if self.algorithm != "sha256":
            raise InputContractError("only sha256 fingerprints are supported")
        if len(self.digest_hex) != 64 or any(c not in "0123456789abcdef" for c in self.digest_hex):
            raise InputContractError("invalid SHA-256 digest")


def event_fingerprint(event: InputEvent) -> EventFingerprint:
    """Stable fingerprint over normalized, privacy-sensitive event content.

    Callers must not persist/log this fingerprint for text-bearing events without
    a future Privacy/Consent decision; the digest is not anonymization.
    """
    from dataclasses import fields, is_dataclass

    def canonical(value: object) -> str:
        if isinstance(value, Enum):
            return value.value
        if is_dataclass(value):
            return "(" + ",".join(f"{f.name}={canonical(getattr(value, f.name))}" for f in fields(value)) + ")"
        if isinstance(value, tuple):
            return "[" + ",".join(canonical(item) for item in value) + "]"
        if value is None:
            return "null"
        return repr(value)

    digest = hashlib.sha256(canonical(event).encode("utf-8")).hexdigest()
    return EventFingerprint("sha256", digest)


class ReceiptStatus(str, Enum):
    ACCEPTED = "accepted"
    DUPLICATE = "duplicate"
    STALE = "stale"
    REJECTED = "rejected"
    BACKPRESSURE = "backpressure"
    DEFERRED = "deferred"


@dataclass(frozen=True, slots=True)
class InputReceipt:
    router_owner_id: str
    router_generation: int
    device: DeviceRef
    sequence: int
    event_id: str
    fingerprint: EventFingerprint
    status: ReceiptStatus
    reason: str

    def __post_init__(self) -> None:
        _text(self.router_owner_id, "router owner")
        _positive(self.router_generation, "router generation")
        if not isinstance(self.device, DeviceRef):
            raise InputContractError("receipt device must be DeviceRef")
        _positive(self.sequence, "receipt sequence")
        _text(self.event_id, "receipt event id")
        if not isinstance(self.fingerprint, EventFingerprint):
            raise InputContractError("receipt fingerprint must be EventFingerprint")
        if not isinstance(self.status, ReceiptStatus):
            raise InputContractError("receipt status must be typed")
        _text(self.reason, "receipt reason")


class CancellationReason(str, Enum):
    DEVICE_DISCONNECTED = "device_disconnected"
    DEVICE_REPLACED = "device_replaced"
    OWNER_LOST = "owner_lost"
    MAPPING_CHANGED = "mapping_changed"
    MODAL_PREEMPTION = "modal_preemption"
    OS_CRITICAL = "os_critical"
    EXPLICIT = "explicit"
    SHUTDOWN = "shutdown"


@dataclass(frozen=True, slots=True)
class StreamCancellation:
    stream: InputStreamRef
    reason: CancellationReason
    ingress_sequence: int

    def __post_init__(self) -> None:
        if not isinstance(self.stream, InputStreamRef):
            raise InputContractError("cancellation stream must be InputStreamRef")
        if not isinstance(self.reason, CancellationReason):
            raise InputContractError("cancellation reason must be typed")
        _positive(self.ingress_sequence, "cancellation ingress sequence")
