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

# input/2: additive versioned envelopes. The input/1 values above remain frozen.
INPUT_CONTRACT_VERSION_V2 = "input/2"
MAX_BASELINE_ITEMS = 256


@dataclass(frozen=True, slots=True)
class SeatRef:
    owner_id: str
    seat_id: str
    generation: int

    def __post_init__(self) -> None:
        _text(self.owner_id, "seat owner")
        _text(self.seat_id, "seat id")
        _positive(self.generation, "seat generation")


@dataclass(frozen=True, slots=True)
class OwnerIdentityStamp:
    """Immutable lifecycle and instance identity for one in-process owner."""
    owner_id: str
    generation: int
    instance_id: str

    def __post_init__(self) -> None:
        _text(self.owner_id, "state owner id")
        _positive(self.generation, "state owner generation")
        _text(self.instance_id, "state owner instance id")


@dataclass(frozen=True, slots=True)
class OwnerRevisionStamp:
    owner_id: str
    generation: int
    revision: int

    def __post_init__(self) -> None:
        _text(self.owner_id, "provenance owner")
        _positive(self.generation, "provenance generation")
        _nonnegative(self.revision, "provenance revision")


@dataclass(frozen=True, slots=True)
class InputDecisionProvenance:
    decision: OwnerRevisionStamp
    window_manager: OwnerRevisionStamp
    shell_owner_id: str
    shell_generation: int
    shell_transaction: object
    focus_policy: OwnerRevisionStamp
    focus_window_manager: OwnerRevisionStamp
    focus_scope: OwnerRevisionStamp
    display_mapping: DisplayMappingRef
    display_owner_generation: int
    display_revision: int
    display_source: OwnerRevisionStamp
    interaction_scene: OwnerRevisionStamp
    provider: OwnerRevisionStamp
    device: OwnerRevisionStamp
    seat: OwnerRevisionStamp
    provider_id: str
    device_id: str
    seat_id: str
    source_sequence: int
    interaction_scene_transaction_sequence: int
    hit_test_policy_revision: int
    seat_state_owner: OwnerIdentityStamp | None = None

    def __post_init__(self) -> None:
        from runtime.spatial_contracts import ShellCompositionTransactionRef
        for name, value in (("decision", self.decision), ("WindowManager", self.window_manager),
                            ("FocusPolicy", self.focus_policy),
                            ("FocusPolicy consumed WindowManager", self.focus_window_manager),
                            ("Focus scope", self.focus_scope), ("Display source", self.display_source),
                            ("Interaction scene", self.interaction_scene), ("Provider", self.provider),
                            ("Device", self.device), ("Seat", self.seat)):
            if not isinstance(value, OwnerRevisionStamp):
                raise InputContractError(f"{name} provenance must be OwnerRevisionStamp")
        _text(self.shell_owner_id, "Shell owner")
        _positive(self.shell_generation, "Shell generation")
        if not isinstance(self.shell_transaction, ShellCompositionTransactionRef):
            raise InputContractError("shell_transaction must be an exact ShellCompositionTransactionRef")
        tx = self.shell_transaction
        if (tx.shell_owner != self.shell_owner_id or tx.shell_owner_generation != self.shell_generation
                or (tx.window_owner, tx.window_owner_generation, tx.source_revision) !=
                   (self.window_manager.owner_id, self.window_manager.generation, self.window_manager.revision)):
            raise InputContractError("Shell transaction and WindowManager provenance disagree")
        if self.focus_window_manager != self.window_manager:
            raise InputContractError("FocusPolicy consumed WindowManager provenance is incoherent")
        if (self.focus_scope.owner_id != self.shell_owner_id or
                self.focus_scope.generation != self.shell_generation):
            raise InputContractError("FocusPolicy scope provenance must bind the Shell owner generation")
        if (not isinstance(self.display_mapping, DisplayMappingRef) or
                self.display_mapping != tx.display_mapping or
                self.display_owner_generation != tx.display_mapping_owner_generation or
                self.display_revision != tx.display_mapping_revision):
            raise InputContractError("DisplayMapping provenance disagrees with Shell transaction")
        _positive(self.display_owner_generation, "DisplayMapping owner generation")
        _nonnegative(self.display_revision, "DisplayMapping revision")
        _text(self.provider_id, "provenance provider id")
        _text(self.device_id, "provenance device id")
        _text(self.seat_id, "provenance seat id")
        _positive(self.source_sequence, "provenance source sequence")
        _positive(self.interaction_scene_transaction_sequence, "interaction scene Shell transaction sequence")
        if self.interaction_scene_transaction_sequence != tx.transaction_sequence:
            raise InputContractError("interaction scene was not built from the exact Shell transaction")
        if self.seat_state_owner is not None and not isinstance(self.seat_state_owner, OwnerIdentityStamp):
            raise InputContractError("seat_state_owner provenance must be OwnerIdentityStamp")
        _positive(self.hit_test_policy_revision, "hit-test policy revision")
        if self.interaction_scene.revision < 0:
            raise InputContractError("interaction scene revision must be non-negative")


@dataclass(frozen=True, slots=True)
class InputEventEnvelopeV2:
    event: InputEvent
    seat: SeatRef
    provenance: InputDecisionProvenance

    def __post_init__(self) -> None:
        if not isinstance(self.event, InputEvent):
            raise InputContractError("v2 envelope wraps an unchanged input/1 InputEvent")
        if not isinstance(self.seat, SeatRef) or not isinstance(self.provenance, InputDecisionProvenance):
            raise InputContractError("v2 envelope requires typed SeatRef and provenance")
        if self.event.device.seat_id != self.seat.seat_id:
            raise InputContractError("DeviceRef seat_id does not match exact SeatRef")
        p, d, seat = self.provenance.provider, self.provenance.device, self.provenance.seat
        if (p.owner_id, p.generation) != (self.event.provider.owner_id, self.event.provider.generation):
            raise InputContractError("provider generation differs from event provenance")
        if (d.owner_id, d.generation) != (self.event.device.device_id, self.event.device.generation):
            raise InputContractError("device generation differs from event provenance")
        if (seat.owner_id, seat.generation) != (self.seat.owner_id, self.seat.generation):
            raise InputContractError("seat generation differs from event provenance")
        if (self.provenance.provider_id, self.provenance.device_id, self.provenance.seat_id, self.provenance.source_sequence) != (
                self.event.provider.provider_id, self.event.device.device_id, self.seat.seat_id, self.event.sequence):
            raise InputContractError("provider/device/seat identity or event sequence differs from provenance")
        if (self.provenance.interaction_scene.owner_id == "" or
                self.provenance.display_mapping != self.event.mapping and self.event.mapping is not None):
            raise InputContractError("event mapping and decision provenance disagree")


class RoutingOutcomeV2(str, Enum):
    ACCEPTED = "accepted"
    NEUTRAL = "neutral"
    DEFERRED = "deferred"
    STALE = "stale"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class InputRoutingDecisionV2:
    event_id: str
    event_sequence: int
    provider_id: str
    device_id: str
    provider_generation: int
    device_generation: int
    seat: SeatRef
    provenance: InputDecisionProvenance
    outcome: RoutingOutcomeV2
    target: object | None
    reason: str

    def __post_init__(self) -> None:
        _text(self.event_id, "decision event id")
        _positive(self.event_sequence, "decision event sequence")
        _text(self.provider_id, "decision provider id")
        _text(self.device_id, "decision device id")
        _positive(self.provider_generation, "decision provider generation")
        _positive(self.device_generation, "decision device generation")
        if not isinstance(self.seat, SeatRef) or not isinstance(self.provenance, InputDecisionProvenance):
            raise InputContractError("decision requires typed seat and provenance")
        if (self.provenance.seat.owner_id, self.provenance.seat.generation) != (self.seat.owner_id, self.seat.generation):
            raise InputContractError("decision seat generation differs from provenance")
        if (self.provenance.provider_id, self.provenance.device_id, self.provenance.seat_id,
                self.provenance.source_sequence, self.provenance.provider.generation,
                self.provenance.device.generation) != (self.provider_id, self.device_id, self.seat.seat_id,
                self.event_sequence, self.provider_generation, self.device_generation):
            raise InputContractError("decision event identity/generations differ from provenance")
        if not isinstance(self.outcome, RoutingOutcomeV2):
            raise InputContractError("decision outcome must be typed")
        _text(self.reason, "decision reason")
        if self.outcome != RoutingOutcomeV2.ACCEPTED and self.target is not None:
            raise InputContractError("non-accepted decisions must not carry a target")
        if self.target is not None:
            from runtime.spatial_contracts import InteractionTargetRef
            if not isinstance(self.target, InteractionTargetRef):
                raise InputContractError("accepted target must be InteractionTargetRef")


class ResyncReason(str, Enum):
    SYN_DROPPED = "syn_dropped"
    PROVIDER_PAUSE = "provider_pause"
    PROVIDER_REVOKE = "provider_revoke"
    TRANSPORT_GAP = "transport_gap"
    DEVICE_RECOVERY = "device_recovery"


class BaselineValidity(str, Enum):
    COMPLETE = "complete"
    UNKNOWN = "unknown"


class InputCancellationReasonV2(str, Enum):
    UPSTREAM_STATE_LOSS = "upstream_state_loss"
    DEVICE_DISCONNECTED = "device_disconnected"
    DEVICE_REPLACED = "device_replaced"
    OWNER_LOST = "owner_lost"
    MAPPING_CHANGED = "mapping_changed"
    MODAL_PREEMPTION = "modal_preemption"
    OS_CRITICAL = "os_critical"
    EXPLICIT = "explicit"
    SHUTDOWN = "shutdown"


@dataclass(frozen=True, slots=True)
class ModalityBaseline:
    modality: InputModality
    validity: BaselineValidity
    active_items: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.modality, InputModality) or not isinstance(self.validity, BaselineValidity):
            raise InputContractError("baseline modality and validity must be typed")
        if not isinstance(self.active_items, tuple) or len(self.active_items) > MAX_BASELINE_ITEMS:
            raise InputContractError("baseline active_items must be a bounded immutable tuple")
        for item in self.active_items:
            _text(item, "baseline item", 128)
        if len(set(self.active_items)) != len(self.active_items):
            raise InputContractError("baseline active_items contains duplicates")
        if self.validity == BaselineValidity.UNKNOWN and self.active_items:
            raise InputContractError("UNKNOWN baseline cannot claim active items")


@dataclass(frozen=True, slots=True)
class InputStateResync:
    provider: ProviderRef
    device: DeviceRef
    seat: SeatRef
    clock_domain_id: str
    lost_sequence_start: int
    lost_sequence_end: int
    snapshot_revision: int
    reason: ResyncReason
    baselines: tuple[ModalityBaseline, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.provider, ProviderRef) or not isinstance(self.device, DeviceRef):
            raise InputContractError("resync requires typed provider and device")
        if self.provider != self.device.provider:
            raise InputContractError("resync provider does not match device provider")
        if not isinstance(self.seat, SeatRef) or self.device.seat_id != self.seat.seat_id:
            raise InputContractError("resync seat does not match device seat identity")
        _text(self.clock_domain_id, "resync clock domain id")
        _positive(self.lost_sequence_start, "lost sequence start")
        _positive(self.lost_sequence_end, "lost sequence end")
        if self.lost_sequence_end < self.lost_sequence_start:
            raise InputContractError("lost sequence interval is reversed")
        _nonnegative(self.snapshot_revision, "resync snapshot revision")
        if not isinstance(self.reason, ResyncReason):
            raise InputContractError("resync reason must be typed")
        if not isinstance(self.baselines, tuple) or len(self.baselines) > len(InputModality):
            raise InputContractError("resync baselines must be a bounded immutable tuple")
        if any(not isinstance(x, ModalityBaseline) for x in self.baselines):
            raise InputContractError("resync baselines must contain ModalityBaseline")
        if len({x.modality for x in self.baselines}) != len(self.baselines):
            raise InputContractError("resync baselines contain duplicate modalities")
        if any(x.modality not in {InputModality.KEYBOARD, InputModality.POINTER, InputModality.TOUCH}
               for x in self.baselines):
            raise InputContractError("resync baseline supports only keyboard, pointer buttons and touch contacts")


class ResyncReceiptStatus(str, Enum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    STALE = "stale"
    DEFERRED = "deferred"


@dataclass(frozen=True, slots=True)
class InputStateResyncReceipt:
    provider_generation: int
    device_generation: int
    seat_generation: int
    snapshot_revision: int
    status: ResyncReceiptStatus
    stream_fence_generation: int
    reason: str

    def __post_init__(self) -> None:
        for name, value in (("provider generation", self.provider_generation),
                            ("device generation", self.device_generation),
                            ("seat generation", self.seat_generation),
                            ("stream fence generation", self.stream_fence_generation)):
            _positive(value, name)
        _nonnegative(self.snapshot_revision, "resync receipt snapshot revision")
        if not isinstance(self.status, ResyncReceiptStatus):
            raise InputContractError("resync receipt status must be typed")
        _text(self.reason, "resync receipt reason")


@dataclass(frozen=True, slots=True)
class InputStreamCancellationV2:
    stream: InputStreamRef
    seat: SeatRef
    reason: InputCancellationReasonV2
    ingress_sequence: int

    def __post_init__(self) -> None:
        if not isinstance(self.stream, InputStreamRef) or not isinstance(self.seat, SeatRef):
            raise InputContractError("v2 cancellation requires typed stream and seat")
        if self.stream.device.seat_id != self.seat.seat_id:
            raise InputContractError("cancellation seat does not match stream device")
        if not isinstance(self.reason, InputCancellationReasonV2):
            raise InputContractError("v2 cancellation reason must be typed")
        _positive(self.ingress_sequence, "v2 cancellation ingress sequence")
