"""Bounded in-process owner for per-device input state contributions.

This reference owner is deliberately separate from InputRouter. It consumes
unchanged input/2 envelopes and publishes detached immutable seat snapshots.
It performs no routing, focus, hit testing, provider authentication or I/O.
Non-evictable provider/device/stream generation high-water ledgers prevent
retired DeviceRef and InputStreamRef identities from being resurrected.
"""
from __future__ import annotations

from collections import OrderedDict
from hashlib import sha256
from uuid import uuid4
from dataclasses import dataclass, field
from enum import Enum
from threading import RLock

from runtime.input_contracts import (
    BaselineValidity, DeviceRef, InputCancellationReasonV2, InputEventEnvelopeV2,
    InputKind, InputModality, InputPhase, InputStateResync, InputStreamCancellationV2,
    InputStreamRef, KeyPayload, ModalityBaseline, MonotonicStamp, PointerPayload,
    ProviderRef, SeatRef, TouchPayload, InputTrustClass, OwnerIdentityStamp, event_fingerprint,
)
from runtime.spatial_contracts import DisplayMappingRef


MAX_SEATS = 16
MAX_DEVICES = 128
MAX_DEVICES_PER_SEAT = 32
MAX_PROVIDER_GENERATIONS = 32
MAX_DEVICE_IDENTITIES = 128
MAX_STREAM_IDENTITIES = 256
MAX_KEYS_PER_DEVICE = 256
MAX_BUTTONS_PER_DEVICE = 32
MAX_TOUCH_PER_DEVICE = 16
MAX_POINTER_SAMPLES_PER_SEAT = 32
MAX_EVENT_RECEIPTS_PER_DEVICE = 256
MAX_RESYNC_RECEIPTS_PER_DEVICE = 64
MAX_FENCES = 256
MAX_WHEEL_SAMPLE_AGE_NS = 100_000_000


class StateOwnerError(ValueError):
    pass


class StateStatus(str, Enum):
    APPLIED = "applied"
    DUPLICATE = "duplicate"
    STALE = "stale"
    REJECTED = "rejected"
    RESYNC_REQUIRED = "resync_required"
    BACKPRESSURE = "backpressure"


class StateValidity(str, Enum):
    UNKNOWN = "unknown"
    COMPLETE = "complete"


class StreamGenerationStatus(str, Enum):
    OWNER_CLOSED = "owner_closed"
    DEVICE_INACTIVE = "device_inactive"
    STREAM_UNSEEN = "stream_unseen"
    SUPERSEDED = "superseded"
    NEWER_CANDIDATE = "newer_candidate"
    CURRENT_ACTIVE = "current_active"
    CURRENT_ENDED = "current_ended"
    CURRENT_FENCED = "current_fenced"
    CURRENT_RETIRED_UNCLASSIFIED = "current_retired_unclassified"


@dataclass(frozen=True, slots=True)
class SeatAdmissionReservation:
    token_id: str
    state_owner: OwnerIdentityStamp
    seat: SeatRef
    device: DeviceRef
    event_id: str
    sequence: int
    stream_id: str | None
    stream_generation: int | None
    pointer_mapping: DisplayMappingRef | None


@dataclass(frozen=True, slots=True)
class SeatAdmissionResult:
    status: StateStatus
    reservation: SeatAdmissionReservation | None
    reason: str


class StateModality(str, Enum):
    KEYBOARD = "keyboard"
    POINTER = "pointer"
    TOUCH = "touch"


class FenceReason(str, Enum):
    UPSTREAM_STATE_LOSS = "upstream_state_loss"
    DEVICE_DISCONNECTED = "device_disconnected"
    DEVICE_REPLACED = "device_replaced"
    OWNER_LOST = "owner_lost"
    MAPPING_CHANGED = "mapping_changed"
    SHUTDOWN = "shutdown"


_V2_REASON = {
    FenceReason.UPSTREAM_STATE_LOSS: InputCancellationReasonV2.UPSTREAM_STATE_LOSS,
    FenceReason.DEVICE_DISCONNECTED: InputCancellationReasonV2.DEVICE_DISCONNECTED,
    FenceReason.DEVICE_REPLACED: InputCancellationReasonV2.DEVICE_REPLACED,
    FenceReason.OWNER_LOST: InputCancellationReasonV2.OWNER_LOST,
    FenceReason.MAPPING_CHANGED: InputCancellationReasonV2.MAPPING_CHANGED,
    FenceReason.SHUTDOWN: InputCancellationReasonV2.SHUTDOWN,
}
_TO_INPUT = {
    InputModality.KEYBOARD: StateModality.KEYBOARD,
    InputModality.POINTER: StateModality.POINTER,
    InputModality.TOUCH: StateModality.TOUCH,
}
_KIND_MODALITY = {
    InputKind.KEY: StateModality.KEYBOARD,
    InputKind.POINTER: StateModality.POINTER,
    InputKind.TOUCH: StateModality.TOUCH,
}


def _id(value: object, name: str) -> None:
    if not isinstance(value, str) or not value.strip() or len(value.encode("utf-8")) > 256:
        raise StateOwnerError(f"{name} must be a non-empty bounded string")


def _non_negative(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise StateOwnerError(f"{name} must be a non-negative integer")
    return value


def _positive(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise StateOwnerError(f"{name} must be a positive integer")
    return value


def _limit(value: int, maximum: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= maximum:
        raise StateOwnerError(f"{name} must be in [1, {maximum}]")
    return value


@dataclass(frozen=True, slots=True)
class DeviceInputProfile:
    device: DeviceRef
    modalities: frozenset[StateModality]
    pointer_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.device, DeviceRef):
            raise StateOwnerError("profile requires exact DeviceRef")
        if not isinstance(self.modalities, frozenset) or not self.modalities:
            raise StateOwnerError("profile modalities must be a non-empty frozenset")
        if any(not isinstance(x, StateModality) for x in self.modalities):
            raise StateOwnerError("profile contains unsupported state modality")
        if (StateModality.POINTER in self.modalities) != (self.pointer_id is not None):
            raise StateOwnerError("exactly one pointer_id is required for POINTER profiles")
        if self.pointer_id is not None:
            _id(self.pointer_id, "pointer id")


@dataclass(frozen=True, slots=True)
class PointerStateSample:
    device: DeviceRef
    pointer_id: str
    mapping: DisplayMappingRef
    coordinate_space: str
    x: float
    y: float
    event_id: str
    sequence: int
    stamp: MonotonicStamp


@dataclass(frozen=True, slots=True)
class TouchContact:
    device: DeviceRef
    contact_id: str
    stream: InputStreamRef


@dataclass(frozen=True, slots=True)
class SeatInputStateSnapshot:
    seat: SeatRef
    owner_id: str
    owner_generation: int
    revision: int
    validity: tuple[tuple[StateModality, StateValidity], ...]
    pressed_keys: tuple[str, ...]
    pressed_buttons: tuple[str, ...]
    active_contacts: tuple[TouchContact, ...]
    pointer_samples: tuple[PointerStateSample, ...]
    device_validity: tuple[tuple[DeviceRef, StateModality, StateValidity], ...]
    device_contributions: tuple[tuple[DeviceRef, StateModality, tuple[str, ...] | tuple[InputStreamRef, ...]], ...]
    state_fence_generation: int


@dataclass(frozen=True, slots=True)
class SeatInputStateReceipt:
    status: StateStatus
    device: DeviceRef
    event_id: str
    sequence: int
    revision: int
    fence_generation: int
    reason: str
    seat: SeatRef | None = None
    state_owner: OwnerIdentityStamp | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.status, StateStatus) or not isinstance(self.device, DeviceRef):
            raise StateOwnerError("receipt requires typed status and DeviceRef")
        if self.seat is not None and (not isinstance(self.seat, SeatRef) or self.seat.seat_id != self.device.seat_id):
            raise StateOwnerError("receipt SeatRef must match exact device seat identity")
        if self.state_owner is not None and not isinstance(self.state_owner, OwnerIdentityStamp):
            raise StateOwnerError("receipt state_owner must be OwnerIdentityStamp")
        _id(self.event_id, "receipt event id")
        for name, value in (("sequence", self.sequence), ("revision", self.revision),
                            ("fence generation", self.fence_generation)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise StateOwnerError(f"receipt {name} must be non-negative")
        _id(self.reason, "receipt reason")


@dataclass(frozen=True, slots=True)
class StreamGenerationInspection:
    """Detached read-only view of one exact DeviceRef/stream-id generation."""

    state_owner: OwnerIdentityStamp
    device: DeviceRef
    stream_id: str
    requested_generation: int
    highwater: int
    active_stream: InputStreamRef | None
    status: StreamGenerationStatus
    terminal_event_id: str | None
    terminal_sequence: int | None
    terminal_phase: InputPhase | None
    owner_revision: int

    def __post_init__(self) -> None:
        if not isinstance(self.state_owner, OwnerIdentityStamp) or not isinstance(self.device, DeviceRef):
            raise StateOwnerError("stream inspection requires exact owner and device identities")
        _id(self.stream_id, "stream inspection id")
        for name, value in (("requested generation", self.requested_generation),
                            ("highwater", self.highwater), ("owner revision", self.owner_revision)):
            _non_negative(value, name)
        if self.requested_generation < 1 or not isinstance(self.status, StreamGenerationStatus):
            raise StateOwnerError("stream inspection generation/status is invalid")
        if self.active_stream is not None and (not isinstance(self.active_stream, InputStreamRef)
                or self.active_stream.device != self.device or self.active_stream.stream_id != self.stream_id):
            raise StateOwnerError("active stream does not match exact inspection key")
        terminal = (self.terminal_event_id, self.terminal_sequence, self.terminal_phase)
        if any(value is not None for value in terminal):
            if (not isinstance(self.terminal_event_id, str) or not self.terminal_event_id.strip()
                    or isinstance(self.terminal_sequence, bool) or not isinstance(self.terminal_sequence, int)
                    or self.terminal_sequence < 0 or self.terminal_phase not in {InputPhase.END, InputPhase.CANCEL}):
                raise StateOwnerError("terminal stream evidence is incomplete or invalid")


@dataclass(frozen=True, slots=True)
class SeatStateFence:
    seat: SeatRef
    stream: InputStreamRef
    reason: InputCancellationReasonV2
    fence_generation: int
    cancellation: InputStreamCancellationV2

    def __post_init__(self) -> None:
        if not isinstance(self.seat, SeatRef) or not isinstance(self.stream, InputStreamRef):
            raise StateOwnerError("state fence requires exact seat and stream identities")
        if self.stream.device.seat_id != self.seat.seat_id:
            raise StateOwnerError("state fence stream belongs to another seat")
        if not isinstance(self.reason, InputCancellationReasonV2) or not isinstance(self.cancellation, InputStreamCancellationV2):
            raise StateOwnerError("state fence requires typed cancellation")
        if (self.cancellation.seat, self.cancellation.stream, self.cancellation.reason) != (self.seat, self.stream, self.reason):
            raise StateOwnerError("state fence and cancellation facts disagree")
        if isinstance(self.fence_generation, bool) or not isinstance(self.fence_generation, int) or self.fence_generation < 1:
            raise StateOwnerError("fence generation must be positive")


@dataclass(frozen=True, slots=True)
class SeatControlReceipt:
    seat: SeatRef
    status: StateStatus
    revision: int
    fence_generation: int
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.seat, SeatRef) or not isinstance(self.status, StateStatus):
            raise StateOwnerError("seat control receipt requires typed identity and status")
        if min(self.revision, self.fence_generation) < 0:
            raise StateOwnerError("seat control receipt revisions must be non-negative")
        _id(self.reason, "seat control receipt reason")


@dataclass(frozen=True, slots=True)
class FenceAckReceipt:
    """Immutable result of acknowledging an emitted fence-fact prefix."""

    owner_id: str
    owner_generation: int
    status: StateStatus
    revision: int
    fence_generation: int
    read_fence_generation: int
    acknowledged_fence_generation: int
    reason: str

    def __post_init__(self) -> None:
        _id(self.owner_id, "fence acknowledgement owner id")
        if isinstance(self.owner_generation, bool) or not isinstance(self.owner_generation, int) or self.owner_generation < 1:
            raise StateOwnerError("fence acknowledgement owner generation must be positive")
        if not isinstance(self.status, StateStatus):
            raise StateOwnerError("fence acknowledgement status must be typed")
        values = (
            self.revision, self.fence_generation,
            self.read_fence_generation, self.acknowledged_fence_generation,
        )
        if any(isinstance(value, bool) or not isinstance(value, int) or value < 0 for value in values):
            raise StateOwnerError("fence acknowledgement generations/revision must be non-negative")
        if not (
            self.acknowledged_fence_generation
            <= self.read_fence_generation
            <= self.fence_generation
        ):
            raise StateOwnerError("fence acknowledgement high-water ordering is invalid")
        _id(self.reason, "fence acknowledgement reason")


@dataclass(frozen=True, slots=True)
class ResyncStateReceipt:
    device: DeviceRef
    seat: SeatRef
    snapshot_revision: int
    status: StateStatus
    revision: int
    fence_generation: int
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.device, DeviceRef) or not isinstance(self.seat, SeatRef):
            raise StateOwnerError("resync receipt requires exact device and seat")
        if self.device.seat_id != self.seat.seat_id or not isinstance(self.status, StateStatus):
            raise StateOwnerError("resync receipt identity/status mismatch")
        if min(self.snapshot_revision, self.revision, self.fence_generation) < 0:
            raise StateOwnerError("resync receipt revisions must be non-negative")
        _id(self.reason, "resync receipt reason")


@dataclass(slots=True)
class _DeviceState:
    profile: DeviceInputProfile
    seat: SeatRef
    validity: dict[StateModality, StateValidity]
    keys: set[str] = field(default_factory=set)
    buttons: set[str] = field(default_factory=set)
    contacts: dict[str, InputStreamRef] = field(default_factory=dict)
    pointer_streams: dict[str, tuple[InputStreamRef, DisplayMappingRef]] = field(default_factory=dict)
    pointer: PointerStateSample | None = None
    sequence: int = 0
    pending_lost_end: int | None = None
    last_stamp: MonotonicStamp | None = None
    clock_domain_id: str | None = None
    resync_revision: int = -1
    receipts: OrderedDict[str, tuple[str, SeatInputStateReceipt]] = field(default_factory=OrderedDict)
    resync_receipts: OrderedDict[int, tuple[str, ResyncStateReceipt]] = field(default_factory=OrderedDict)


class SeatInputStateOwner:
    """Single-lock, bounded state contribution owner with immutable publication."""

    def __init__(self, owner_id: str = "seat-input-state", generation: int = 1, *,
                 max_seats: int = MAX_SEATS, max_devices: int = MAX_DEVICES,
                 max_devices_per_seat: int = MAX_DEVICES_PER_SEAT,
                 max_provider_generations: int = MAX_PROVIDER_GENERATIONS,
                 max_event_receipts: int = MAX_EVENT_RECEIPTS_PER_DEVICE,
                 max_resync_receipts: int = MAX_RESYNC_RECEIPTS_PER_DEVICE,
                 max_fences: int = MAX_FENCES,
                 max_device_identities: int = MAX_DEVICE_IDENTITIES,
                 max_stream_identities: int = MAX_STREAM_IDENTITIES):
        _id(owner_id, "owner id")
        if isinstance(generation, bool) or not isinstance(generation, int) or generation < 1:
            raise StateOwnerError("owner generation must be positive")
        self.owner_id, self.generation = owner_id, generation
        self._identity = OwnerIdentityStamp(owner_id, generation, uuid4().hex)
        self._limits = {
            "seats": _limit(max_seats, MAX_SEATS, "max_seats"),
            "devices": _limit(max_devices, MAX_DEVICES, "max_devices"),
            "per_seat": _limit(max_devices_per_seat, MAX_DEVICES_PER_SEAT, "max_devices_per_seat"),
            "providers": _limit(max_provider_generations, MAX_PROVIDER_GENERATIONS, "max_provider_generations"),
            "events": _limit(max_event_receipts, MAX_EVENT_RECEIPTS_PER_DEVICE, "max_event_receipts"),
            "resync": _limit(max_resync_receipts, MAX_RESYNC_RECEIPTS_PER_DEVICE, "max_resync_receipts"),
            "fences": _limit(max_fences, MAX_FENCES, "max_fences"),
            "device_identities": _limit(max_device_identities, MAX_DEVICE_IDENTITIES, "max_device_identities"),
            "stream_identities": _limit(max_stream_identities, MAX_STREAM_IDENTITIES, "max_stream_identities"),
        }
        self._lock = RLock()
        self._revision = 0
        self._fence_generation = 0
        self._read_fence_highwater = 0
        self._acked_fence_highwater = 0
        self._seats: dict[tuple[str, str], SeatRef] = {}
        self._devices: dict[DeviceRef, _DeviceState] = {}
        # Identity high-water ledgers are lifetime-bounded and never evicted.
        # ProviderRef equality includes its trust classification; changing that
        # classification requires a new provider generation, not authentication.
        self._provider_high: dict[tuple[str, str], int] = {}
        self._provider_ref_high: dict[tuple[str, str], ProviderRef] = {}
        self._device_generation_high: dict[tuple[ProviderRef, str], int] = {}
        self._stream_generation_high: dict[tuple[DeviceRef, str], int] = {}
        # Retirement metadata shares the same lifetime-bounded identity keys;
        # it is never independently evicted while its generation high-water lives.
        self._stream_retirement: dict[tuple[DeviceRef, str], tuple[StreamGenerationStatus, str | None, int | None, InputPhase | None]] = {}
        self._fences: list[SeatStateFence] = []
        self._closed = False
        self._admission_reservations: dict[str, SeatAdmissionReservation] = {}

    @property
    def identity(self) -> OwnerIdentityStamp:
        """Stable identity of this exact in-process owner instance."""
        return self._identity

    @property
    def revision(self) -> int:
        with self._lock:
            return self._revision

    @property
    def fences(self) -> tuple[SeatStateFence, ...]:
        with self._lock:
            return tuple(self._fences)

    @property
    def fence_generation(self) -> int:
        with self._lock:
            return self._fence_generation

    @property
    def read_fence_generation(self) -> int:
        with self._lock:
            return self._read_fence_highwater

    @property
    def acknowledged_fence_generation(self) -> int:
        with self._lock:
            return self._acked_fence_highwater

    def read_fences(
        self, *, after_generation: int | None = None, limit: int | None = None
    ) -> tuple[SeatStateFence, ...]:
        """Read ordered unacknowledged facts at-least-once; reading never acknowledges."""
        if after_generation is not None:
            _non_negative(after_generation, "fence read cursor")
        if limit is None:
            limit = min(64, self._limits["fences"])
        _positive(limit, "fence read limit")
        if limit > self._limits["fences"]:
            raise StateOwnerError("fence read limit exceeds configured hard capacity")
        with self._lock:
            cursor = self._acked_fence_highwater if after_generation is None else after_generation
            if cursor < self._acked_fence_highwater:
                raise StateOwnerError("fence read cursor precedes acknowledged high-water")
            if cursor > self._read_fence_highwater:
                raise StateOwnerError("fence read cursor skips entries not yet delivered")
            batch = tuple(
                fence for fence in self._fences
                if fence.fence_generation > cursor
            )[:limit]
            if batch:
                self._read_fence_highwater = max(
                    self._read_fence_highwater, batch[-1].fence_generation
                )
            return batch

    def acknowledge_fences(self, through_generation: int) -> FenceAckReceipt:
        """Reclaim only an exact, already-delivered prefix after downstream work succeeds."""
        _non_negative(through_generation, "fence acknowledgement generation")
        with self._lock:
            if through_generation < self._acked_fence_highwater:
                status, reason = StateStatus.STALE, "acknowledgement precedes acknowledged high-water"
            elif through_generation == self._acked_fence_highwater:
                status, reason = StateStatus.DUPLICATE, "fence prefix already acknowledged"
            elif through_generation > self._read_fence_highwater:
                status, reason = StateStatus.REJECTED, "acknowledgement exceeds delivered fence high-water"
            else:
                prefix = [
                    fence for fence in self._fences
                    if fence.fence_generation <= through_generation
                ]
                if not prefix or prefix[-1].fence_generation != through_generation:
                    status, reason = StateStatus.REJECTED, "acknowledgement must end on an emitted fence fact"
                else:
                    self._fences = [
                        fence for fence in self._fences
                        if fence.fence_generation > through_generation
                    ]
                    self._acked_fence_highwater = through_generation
                    status, reason = StateStatus.APPLIED, "contiguous delivered fence prefix acknowledged and reclaimed"
            return FenceAckReceipt(
                self.owner_id, self.generation, status, self._revision,
                self._fence_generation, self._read_fence_highwater,
                self._acked_fence_highwater, reason,
            )

    def register_device(self, profile: DeviceInputProfile, seat: SeatRef) -> SeatInputStateReceipt:
        if not isinstance(profile, DeviceInputProfile) or not isinstance(seat, SeatRef):
            raise StateOwnerError("register_device requires typed profile and SeatRef")
        device = profile.device
        if device.seat_id != seat.seat_id:
            raise StateOwnerError("profile device and exact seat identity disagree")
        with self._lock:
            if any(
                (
                    fence.stream.device.provider.owner_id == device.provider.owner_id
                    and fence.stream.device.provider.provider_id == device.provider.provider_id
                    and (
                        (fence.stream.device.device_id == device.device_id
                         and device.generation > fence.stream.device.generation)
                        or device.provider.generation > fence.stream.device.provider.generation
                    )
                )
                or (
                    fence.seat.owner_id == seat.owner_id
                    and fence.seat.seat_id == seat.seat_id
                    and seat.generation > fence.seat.generation
                )
                for fence in self._fences
            ):
                return self._receipt(StateStatus.BACKPRESSURE, device, "device/provider/seat lifecycle is held by an unacknowledged fence", seat=seat)
            if any(
                ((r.device.provider.owner_id, r.device.provider.provider_id) ==
                 (device.provider.owner_id, device.provider.provider_id)
                 and device.provider.generation > r.device.provider.generation)
                or (r.device.provider == device.provider and r.device.device_id == device.device_id
                    and device.generation > r.device.generation)
                or (r.seat.owner_id == seat.owner_id and r.seat.seat_id == seat.seat_id
                    and seat.generation > r.seat.generation)
                for r in self._admission_reservations.values()
            ):
                return self._receipt(StateStatus.BACKPRESSURE, device, "provider/device replacement conflicts with admission reservation", seat=seat)
            if self._closed:
                return self._receipt(StateStatus.REJECTED, device, "owner is shut down", seat=seat)
            old = self._devices.get(device)
            if old:
                status = StateStatus.DUPLICATE if old.profile == profile and old.seat == seat else StateStatus.REJECTED
                return self._receipt(status, device, "idempotent registration" if status is StateStatus.DUPLICATE else "same generation profile conflict", seat=seat)
            seat_key = (seat.owner_id, seat.seat_id)
            current_seat = self._seats.get(seat_key)
            if current_seat and seat.generation < current_seat.generation:
                return self._receipt(StateStatus.STALE, device, "stale seat generation", seat=seat)
            if current_seat is None and len(self._seats) >= self._limits["seats"]:
                return self._receipt(StateStatus.BACKPRESSURE, device, "seat capacity", seat=seat)
            provider_key = (device.provider.owner_id, device.provider.provider_id)
            high = self._provider_high.get(provider_key, 0)
            known_provider = self._provider_ref_high.get(provider_key)
            if device.provider.generation < high:
                return self._receipt(StateStatus.STALE, device, "stale provider generation", seat=seat)
            if known_provider is not None and device.provider.generation == high and device.provider != known_provider:
                return self._receipt(StateStatus.REJECTED, device, "ProviderRef fields changed without provider-generation advance", seat=seat)
            provider_victims = [d for d in self._devices if
                device.provider.generation > high and
                d.provider.owner_id == device.provider.owner_id and
                d.provider.provider_id == device.provider.provider_id and
                d.provider.generation < device.provider.generation]
            if provider_key not in self._provider_high and len(self._provider_high) >= self._limits["providers"]:
                return self._receipt(StateStatus.BACKPRESSURE, device, "provider generation ledger capacity", seat=seat)
            device_identity = (device.provider, device.device_id)
            device_high = self._device_generation_high.get(device_identity, 0)
            if device.generation <= device_high:
                return self._receipt(StateStatus.STALE, device, "device generation did not advance beyond retained identity high-water", seat=seat)
            if device_identity not in self._device_generation_high and len(self._device_generation_high) >= self._limits["device_identities"]:
                return self._receipt(StateStatus.BACKPRESSURE, device, "device identity high-water capacity", seat=seat)
            prior = [d for d in self._devices if d.provider == device.provider and d.device_id == device.device_id]
            if prior and any(d.generation >= device.generation for d in prior):
                return self._receipt(StateStatus.STALE, device, "device generation is not newer", seat=seat)
            seat_victims = [d for d, st in self._devices.items() if current_seat and seat.generation > current_seat.generation and st.seat == current_seat]
            victims = set(provider_victims + prior + seat_victims)
            if len(self._fences) + sum(len(self._devices[d].contacts) + len(self._devices[d].pointer_streams) for d in victims) > self._limits["fences"]:
                return self._receipt(StateStatus.BACKPRESSURE, device, "replacement stream fence capacity", seat=seat)
            if len(self._devices) - len(victims) >= self._limits["devices"]:
                return self._receipt(StateStatus.BACKPRESSURE, device, "device capacity", seat=seat)
            remaining_on_seat = sum(1 for d, st in self._devices.items() if st.seat == seat and d not in victims)
            if remaining_on_seat >= self._limits["per_seat"]:
                return self._receipt(StateStatus.BACKPRESSURE, device, "per-seat device capacity", seat=seat)
            # All capacity and generation checks precede the first mutation.
            for victim in sorted(victims, key=lambda d: (d.provider.owner_id, d.provider.provider_id,
                    d.provider.generation, d.device_id, d.generation)):
                self._remove_device_locked(victim, FenceReason.DEVICE_REPLACED)
            if current_seat and seat.generation > current_seat.generation:
                self._seats[seat_key] = seat
            if device.provider.generation > high:
                self._provider_high[provider_key] = device.provider.generation
                self._provider_ref_high[provider_key] = device.provider
            elif known_provider is None:
                self._provider_high[provider_key] = device.provider.generation
                self._provider_ref_high[provider_key] = device.provider
            self._device_generation_high[device_identity] = device.generation
            self._seats[seat_key] = seat
            self._devices[device] = _DeviceState(
                profile, seat, {m: StateValidity.UNKNOWN for m in profile.modalities})
            self._revision += 1
            return self._receipt(StateStatus.APPLIED, device, "registered with UNKNOWN modality baselines", seat=seat)

    def apply_event(self, envelope: InputEventEnvelopeV2) -> SeatInputStateReceipt:
        if not isinstance(envelope, InputEventEnvelopeV2):
            raise StateOwnerError("apply_event requires exact InputEventEnvelopeV2")
        event, device, seat = envelope.event, envelope.event.device, envelope.seat
        fp = event_fingerprint(event).digest_hex
        with self._lock:
            state = self._devices.get(device)
            if self._closed or state is None or state.seat != seat:
                return self._receipt(StateStatus.STALE, device, "unknown or stale exact device/seat generation", event.event_id, event.sequence, seat)
            if any(r.device == device for r in self._admission_reservations.values()):
                return self._receipt(StateStatus.BACKPRESSURE, device, "device admission transaction is reserved", event.event_id, event.sequence, seat)
            if any(fence.stream.device == device for fence in self._fences):
                return self._receipt(StateStatus.BACKPRESSURE, device, "device has an unacknowledged upstream state fence", event.event_id, event.sequence, seat)
            prior = state.receipts.get(event.event_id)
            if prior:
                status = StateStatus.DUPLICATE if prior[0] == fp else StateStatus.REJECTED
                return self._receipt(status, device, "exact replay" if status is StateStatus.DUPLICATE else "event id reused with changed content", event.event_id, event.sequence, seat)
            if event.sequence <= state.sequence:
                return self._remember_rejected(state, event, fp, StateStatus.STALE, "sequence is not newer")
            if event.sequence != state.sequence + 1:
                if len(self._fences) + len(state.contacts) + len(state.pointer_streams) > self._limits["fences"]:
                    return self._receipt(StateStatus.BACKPRESSURE, device, "stream fence ledger capacity", event.event_id, event.sequence, seat)
                self._fence_device_locked(device, state, FenceReason.UPSTREAM_STATE_LOSS, event.sequence)
                state.pending_lost_end = max(state.pending_lost_end or 0, event.sequence)
                state.last_stamp = None
                self._revision += 1
                return self._remember_rejected(state, event, fp, StateStatus.RESYNC_REQUIRED, "sequence gap fenced all declared modalities")
            modality = _KIND_MODALITY.get(event.kind)
            if modality is None or modality not in state.profile.modalities:
                return self._remember_rejected(state, event, fp, StateStatus.REJECTED, "event kind is unsupported by device profile")
            if state.validity[modality] is StateValidity.UNKNOWN:
                state.pending_lost_end = max(state.pending_lost_end or 0, event.sequence)
                return self._remember_rejected(state, event, fp, StateStatus.RESYNC_REQUIRED, "complete baseline required before incremental state transition")
            if state.clock_domain_id and event.stamp.clock_domain_id != state.clock_domain_id:
                return self._remember_rejected(state, event, fp, StateStatus.REJECTED, "event clock domain changed")
            if state.last_stamp and event.stamp.monotonic_ns < state.last_stamp.monotonic_ns:
                return self._remember_rejected(state, event, fp, StateStatus.REJECTED, "event timestamp clock/order invalid")
            candidate = self._candidate_event(state, envelope)
            if isinstance(candidate, str):
                return self._remember_rejected(state, event, fp, StateStatus.REJECTED, candidate)
            stream_identity = None
            if event.phase is InputPhase.BEGIN and event.stream is not None:
                stream_identity = (device, event.stream.stream_id)
                stream_high = self._stream_generation_high.get(stream_identity, 0)
                if event.stream.generation <= stream_high:
                    return self._remember_rejected(
                        state, event, fp, StateStatus.STALE,
                        "stream generation did not advance beyond retained DeviceRef/stream-id high-water",
                    )
                if stream_identity not in self._stream_generation_high and len(self._stream_generation_high) >= self._limits["stream_identities"]:
                    return self._remember_rejected(
                        state, event, fp, StateStatus.BACKPRESSURE,
                        "stream identity high-water capacity",
                    )
            keys, buttons, contacts, pointer_streams, pointer = candidate
            if (keys, buttons, contacts, pointer_streams, pointer) == (state.keys, state.buttons, state.contacts, state.pointer_streams, state.pointer):
                receipt = self._receipt(StateStatus.APPLIED, device, "valid no-op; state revision unchanged", event.event_id, event.sequence, state.seat)
                state.sequence, state.last_stamp, state.clock_domain_id = event.sequence, event.stamp, event.stamp.clock_domain_id
                self._remember(state, event.event_id, fp, receipt)
                return receipt
            if len(keys) > MAX_KEYS_PER_DEVICE or len(buttons) > MAX_BUTTONS_PER_DEVICE or len(contacts) > MAX_TOUCH_PER_DEVICE or len(pointer_streams) > MAX_TOUCH_PER_DEVICE:
                return self._remember_rejected(state, event, fp, StateStatus.BACKPRESSURE, "per-device modality capacity")
            if stream_identity is not None:
                self._stream_generation_high[stream_identity] = event.stream.generation
                self._stream_retirement.pop(stream_identity, None)
            if event.stream is not None and event.phase in {InputPhase.END, InputPhase.CANCEL}:
                self._stream_retirement[(device, event.stream.stream_id)] = (
                    StreamGenerationStatus.CURRENT_ENDED, event.event_id, event.sequence, event.phase)
            state.keys, state.buttons, state.contacts, state.pointer_streams, state.pointer = keys, buttons, contacts, pointer_streams, pointer
            state.sequence, state.last_stamp, state.clock_domain_id = event.sequence, event.stamp, event.stamp.clock_domain_id
            self._revision += 1
            receipt = self._receipt(StateStatus.APPLIED, device, "state contribution applied", event.event_id, event.sequence, state.seat)
            self._remember(state, event.event_id, fp, receipt)
            return receipt

    def _candidate_event(self, state: _DeviceState, envelope):
        event, payload = envelope.event, envelope.event.payload
        keys, buttons, contacts, pointer_streams, pointer = set(state.keys), set(state.buttons), dict(state.contacts), dict(state.pointer_streams), state.pointer
        if (
            event.phase is InputPhase.BEGIN
            and event.stream is not None
            and (
                event.stream.stream_id in contacts
                or event.stream.stream_id in pointer_streams
            )
        ):
            return "BEGIN stream ID is already active in another or the same modality for this DeviceRef"
        if event.kind is InputKind.KEY and isinstance(payload, KeyPayload):
            if event.stream is not None:
                return "keyboard state events do not carry pointer/touch streams"
            if event.phase is InputPhase.REPEAT:
                if not payload.pressed:
                    return "REPEAT must retain pressed=true"
            elif event.phase is InputPhase.BEGIN and payload.pressed:
                keys.add(payload.key_code)
            elif event.phase in {InputPhase.END, InputPhase.CANCEL} and not payload.pressed:
                keys.discard(payload.key_code)
            else:
                return "invalid KEY phase/payload combination"
        elif event.kind is InputKind.POINTER and isinstance(payload, PointerPayload):
            if payload.pointer_id != state.profile.pointer_id:
                return "pointer id differs from immutable device profile"
            if event.stream is not None:
                active_stream = pointer_streams.get(event.stream.stream_id)
                if event.phase is InputPhase.BEGIN:
                    if active_stream is not None:
                        return "POINTER BEGIN conflicts with active stream"
                    pointer_streams[event.stream.stream_id] = (event.stream, event.mapping)
                elif event.phase is InputPhase.UPDATE:
                    if active_stream is None or active_stream[0] != event.stream or active_stream[1] != event.mapping:
                        return "POINTER UPDATE does not match active stream and mapping"
                elif event.phase in {InputPhase.END, InputPhase.CANCEL}:
                    if active_stream is None or active_stream[0] != event.stream or active_stream[1] != event.mapping:
                        return "POINTER END/CANCEL does not match active stream"
                    del pointer_streams[event.stream.stream_id]
            elif event.phase in {InputPhase.END, InputPhase.CANCEL}:
                return "POINTER END/CANCEL requires exact active stream"
            if event.phase not in {InputPhase.BEGIN, InputPhase.UPDATE, InputPhase.END, InputPhase.CANCEL}:
                return "invalid POINTER phase"
            if len(set(payload.buttons)) != len(payload.buttons):
                return "duplicate pointer button"
            buttons = set(payload.buttons)
            pointer = PointerStateSample(event.device, payload.pointer_id, event.mapping,
                                         event.coordinate_space.value, payload.x, payload.y,
                                         event.event_id, event.sequence, event.stamp)
        elif event.kind is InputKind.TOUCH and isinstance(payload, TouchPayload):
            stream = event.stream
            if stream is None or stream.stream_id != payload.contact_id:
                return "TOUCH requires exact stream whose ID equals contact ID"
            active = contacts.get(payload.contact_id)
            if event.phase is InputPhase.BEGIN:
                if active is not None:
                    return "TOUCH BEGIN conflicts with active contact"
                contacts[payload.contact_id] = stream
            elif event.phase is InputPhase.UPDATE:
                if active != stream:
                    return "TOUCH UPDATE does not match active stream generation"
            elif event.phase in {InputPhase.END, InputPhase.CANCEL}:
                if active != stream:
                    return "TOUCH END/CANCEL does not match active stream generation"
                del contacts[payload.contact_id]
            else:
                return "invalid TOUCH phase"
        else:
            return "unsupported event kind/payload"
        return keys, buttons, contacts, pointer_streams, pointer

    def apply_resync(self, control: InputStateResync) -> ResyncStateReceipt:
        if not isinstance(control, InputStateResync):
            raise StateOwnerError("apply_resync requires InputStateResync")
        control_fingerprint = sha256(repr(control).encode("utf-8")).hexdigest()
        with self._lock:
            state = self._devices.get(control.device)
            if (self._closed or state is None or state.seat != control.seat
                    or control.provider != control.device.provider):
                return self._resync_receipt(control, StateStatus.STALE, "unknown or stale exact identity")
            if any(r.device == control.device for r in self._admission_reservations.values()):
                return self._resync_receipt(control, StateStatus.BACKPRESSURE, "device admission transaction is reserved")
            if any(fence.stream.device == control.device for fence in self._fences):
                return self._resync_receipt(control, StateStatus.BACKPRESSURE, "device has an unacknowledged upstream state fence")
            prior = state.resync_receipts.get(control.snapshot_revision)
            if prior:
                if prior[0] == control_fingerprint:
                    return self._resync_receipt(control, StateStatus.DUPLICATE, "exact resync replay")
                return self._resync_receipt(control, StateStatus.REJECTED, "snapshot revision reused with changed control content")
            if control.snapshot_revision <= state.resync_revision:
                return self._resync_receipt(control, StateStatus.STALE, "snapshot revision did not advance")
            if state.clock_domain_id and control.clock_domain_id != state.clock_domain_id:
                return self._resync_receipt(control, StateStatus.REJECTED, "resync clock domain mismatch")
            if control.lost_sequence_start != state.sequence + 1 or control.lost_sequence_end < control.lost_sequence_start:
                return self._resync_receipt(control, StateStatus.REJECTED, "lost interval must begin exactly after accepted sequence high-water")
            if state.pending_lost_end is not None and control.lost_sequence_end < state.pending_lost_end:
                return self._resync_receipt(control, StateStatus.REJECTED, "lost interval does not cover every fenced/unapplied sequence")
            baselines = { _TO_INPUT[b.modality]: b for b in control.baselines }
            if any(m not in state.profile.modalities for m in baselines):
                return self._resync_receipt(control, StateStatus.REJECTED, "baseline modality is not declared by device")
            touch = baselines.get(StateModality.TOUCH)
            if touch and touch.validity is BaselineValidity.COMPLETE and touch.active_items:
                return self._resync_receipt(control, StateStatus.REJECTED, "non-empty COMPLETE touch baseline cannot restore exact stream generations")
            new_keys, new_buttons = set(), set()
            new_contacts, new_pointer_streams, new_pointer = {}, {}, None
            new_validity = {m: StateValidity.UNKNOWN for m in state.profile.modalities}
            for modality, baseline in baselines.items():
                if baseline.validity is BaselineValidity.COMPLETE:
                    new_validity[modality] = StateValidity.COMPLETE
                    if modality is StateModality.KEYBOARD:
                        new_keys = set(baseline.active_items)
                    elif modality is StateModality.POINTER:
                        new_buttons = set(baseline.active_items)
                    elif modality is StateModality.TOUCH:
                        new_contacts = {}
            if len(new_keys) > MAX_KEYS_PER_DEVICE or len(new_buttons) > MAX_BUTTONS_PER_DEVICE:
                return self._resync_receipt(control, StateStatus.BACKPRESSURE, "baseline exceeds per-device capacity")
            # Validate fence capacity before mutating; active touch streams need one fence each.
            active_streams = tuple(state.contacts.values()) + tuple(x[0] for x in state.pointer_streams.values())
            if len(self._fences) + len(active_streams) > self._limits["fences"]:
                return self._resync_receipt(control, StateStatus.BACKPRESSURE, "stream fence ledger capacity")
            self._fence_device_locked(control.device, state, FenceReason.UPSTREAM_STATE_LOSS, control.lost_sequence_end + 1)
            state.keys, state.buttons, state.contacts, state.pointer_streams, state.pointer = new_keys, new_buttons, new_contacts, new_pointer_streams, new_pointer
            state.validity = new_validity
            state.sequence = control.lost_sequence_end
            state.pending_lost_end = None
            state.last_stamp = None
            state.clock_domain_id = control.clock_domain_id
            state.resync_revision = control.snapshot_revision
            self._revision += 1
            result = self._resync_receipt(control, StateStatus.APPLIED, "all declared modalities fenced; supplied complete baselines replaced contributions")
            state.resync_receipts[control.snapshot_revision] = (control_fingerprint, result)
            while len(state.resync_receipts) > self._limits["resync"]:
                state.resync_receipts.popitem(last=False)
            return result

    def disconnect_device(self, device: DeviceRef, reason: FenceReason = FenceReason.DEVICE_DISCONNECTED) -> SeatInputStateReceipt:
        if not isinstance(device, DeviceRef) or not isinstance(reason, FenceReason):
            raise StateOwnerError("disconnect requires exact DeviceRef and typed reason")
        with self._lock:
            state = self._devices.get(device)
            if state is None:
                return self._receipt(StateStatus.STALE, device, "device generation is not active")
            if any(r.device == device for r in self._admission_reservations.values()):
                return self._receipt(StateStatus.BACKPRESSURE, device, "device admission transaction is reserved")
            if any(fence.stream.device == device for fence in self._fences):
                return self._receipt(StateStatus.BACKPRESSURE, device, "device lifecycle is held by an unacknowledged fence")
            if len(self._fences) + len(state.contacts) + len(state.pointer_streams) > self._limits["fences"]:
                return self._receipt(StateStatus.BACKPRESSURE, device, "stream fence ledger capacity")
            self._remove_device_locked(device, reason)
            self._revision += 1
            return self._receipt(StateStatus.APPLIED, device, "exact device contribution revoked", seat=state.seat)

    def replace_seat(self, seat: SeatRef) -> SeatControlReceipt:
        if not isinstance(seat, SeatRef):
            raise StateOwnerError("replace_seat requires SeatRef")
        with self._lock:
            if any(fence.seat.owner_id == seat.owner_id and fence.seat.seat_id == seat.seat_id
                   for fence in self._fences):
                return SeatControlReceipt(seat, StateStatus.BACKPRESSURE, self._revision, self._fence_generation, "seat replacement is held by unacknowledged fences")
            if any(r.seat.owner_id == seat.owner_id and r.seat.seat_id == seat.seat_id
                   for r in self._admission_reservations.values()):
                return SeatControlReceipt(seat, StateStatus.BACKPRESSURE, self._revision, self._fence_generation, "seat admission transaction is reserved")
            key = (seat.owner_id, seat.seat_id)
            old = self._seats.get(key)
            if old is None or seat.generation <= old.generation:
                return SeatControlReceipt(seat, StateStatus.STALE, self._revision, self._fence_generation, "seat generation must strictly advance")
            devices = [d for d, s in self._devices.items() if s.seat == old]
            needed = sum(len(self._devices[d].contacts) + len(self._devices[d].pointer_streams) for d in devices)
            if len(self._fences) + needed > self._limits["fences"]:
                return SeatControlReceipt(seat, StateStatus.BACKPRESSURE, self._revision, self._fence_generation, "stream fence ledger capacity")
            for device in devices:
                self._remove_device_locked(device, FenceReason.DEVICE_REPLACED)
            self._seats[key] = seat
            self._revision += 1
            return SeatControlReceipt(seat, StateStatus.APPLIED, self._revision, self._fence_generation, "seat generation replaced")

    def invalidate_mapping(self, mapping: DisplayMappingRef) -> int:
        if not isinstance(mapping, DisplayMappingRef):
            raise StateOwnerError("invalidate_mapping requires DisplayMappingRef")
        with self._lock:
            if any(r.device in self._devices and
                   ((self._devices[r.device].pointer and self._devices[r.device].pointer.mapping == mapping) or
                    any(m == mapping for _, m in self._devices[r.device].pointer_streams.values()))
                   for r in self._admission_reservations.values()):
                raise StateOwnerError("mapping invalidation conflicts with admission reservation")
            affected = [s for s in self._devices.values() if
                        (s.pointer and s.pointer.mapping == mapping) or
                        any(sample_mapping == mapping for _, sample_mapping in s.pointer_streams.values())]
            needed = sum(sum(1 for _, sample_mapping in s.pointer_streams.values() if sample_mapping == mapping) for s in affected)
            if len(self._fences) + needed > self._limits["fences"]:
                raise StateOwnerError("mapping invalidation would exceed stream fence capacity")
            if affected:
                self._fence_generation += 1
            for state in affected:
                for stream_id, (stream, sample_mapping) in tuple(state.pointer_streams.items()):
                    if sample_mapping == mapping:
                        self._fence_generation += 1
                        cancel = InputStreamCancellationV2(stream, state.seat, InputCancellationReasonV2.MAPPING_CHANGED, max(1, state.sequence + 1))
                        self._fences.append(SeatStateFence(state.seat, stream, InputCancellationReasonV2.MAPPING_CHANGED, self._fence_generation, cancel))
                        self._stream_retirement[(stream.device, stream.stream_id)] = (
                            StreamGenerationStatus.CURRENT_FENCED, None, None, None)
                        del state.pointer_streams[stream_id]
                if state.pointer and state.pointer.mapping == mapping:
                    state.pointer = None
                state.validity[StateModality.POINTER] = StateValidity.UNKNOWN
            if affected:
                self._revision += 1
            return self._revision

    def shutdown(self) -> tuple[SeatStateFence, ...]:
        with self._lock:
            if self._admission_reservations:
                raise StateOwnerError("cannot shutdown while admission reservations are outstanding")
            if self._fences:
                raise StateOwnerError("cannot shutdown while upstream state fences remain unacknowledged")
            if self._closed:
                return tuple(self._fences)
            needed = sum(len(s.contacts) + len(s.pointer_streams) for s in self._devices.values())
            if len(self._fences) + needed > self._limits["fences"]:
                raise StateOwnerError("cannot safely shutdown: stream fence ledger capacity exhausted")
            for device, state in tuple(self._devices.items()):
                self._remove_device_locked(device, FenceReason.SHUTDOWN)
            self._closed = True
            self._revision += 1
            return tuple(self._fences)

    def snapshot(self, seat: SeatRef) -> SeatInputStateSnapshot:
        if not isinstance(seat, SeatRef):
            raise StateOwnerError("snapshot requires exact SeatRef")
        with self._lock:
            if self._seats.get((seat.owner_id, seat.seat_id)) != seat:
                raise StateOwnerError("unknown or stale exact SeatRef")
            states = [(d, s) for d, s in self._devices.items() if s.seat == seat]
            validity = []
            for modality in StateModality:
                participants = [s.validity[modality] for _, s in states if modality in s.profile.modalities]
                validity.append((modality, StateValidity.COMPLETE if participants and all(x is StateValidity.COMPLETE for x in participants) else StateValidity.UNKNOWN))
            keys_complete = dict(validity)[StateModality.KEYBOARD] is StateValidity.COMPLETE
            buttons_complete = dict(validity)[StateModality.POINTER] is StateValidity.COMPLETE
            keys = sorted({k for _, s in states if s.validity.get(StateModality.KEYBOARD) is StateValidity.COMPLETE for k in s.keys}) if keys_complete else []
            buttons = sorted({b for _, s in states if s.validity.get(StateModality.POINTER) is StateValidity.COMPLETE for b in s.buttons}) if buttons_complete else []
            contacts = tuple(sorted((TouchContact(d, cid, stream) for d, s in states for cid, stream in s.contacts.items()), key=lambda x: (x.device.provider.owner_id, x.device.provider.provider_id, x.device.provider.generation, x.device.device_id, x.device.generation, x.contact_id, x.stream.generation)))
            if dict(validity)[StateModality.TOUCH] is not StateValidity.COMPLETE:
                contacts = ()
            pointers = tuple(sorted((s.pointer for _, s in states if s.pointer is not None), key=lambda x: (x.device.provider.owner_id, x.device.provider.provider_id, x.device.provider.generation, x.device.device_id, x.device.generation, x.pointer_id)))
            per_device = tuple(sorted(((d, m, s.validity[m]) for d, s in states for m in s.profile.modalities), key=lambda x: (x[0].provider.owner_id, x[0].provider.provider_id, x[0].provider.generation, x[0].device_id, x[0].generation, x[1].value)))
            contributions = tuple(sorted(((d, m, tuple(sorted(s.keys if m is StateModality.KEYBOARD else s.buttons if m is StateModality.POINTER else s.contacts.values(), key=repr))) for d, s in states for m in s.profile.modalities), key=lambda x: (x[0].provider.owner_id, x[0].provider.provider_id, x[0].provider.generation, x[0].device_id, x[0].generation, x[1].value)))
            return SeatInputStateSnapshot(seat, self.owner_id, self.generation, self._revision,
                                          tuple(validity), tuple(keys), tuple(buttons), contacts,
                                          pointers, per_device, contributions, self._fence_generation)

    def latest_pointer_for_wheel(self, seat: SeatRef, mapping: DisplayMappingRef,
                                 stamp: MonotonicStamp, event_id: str) -> PointerStateSample | None:
        if not isinstance(seat, SeatRef) or not isinstance(mapping, DisplayMappingRef) or not isinstance(stamp, MonotonicStamp):
            raise StateOwnerError("wheel sample query requires exact typed seat, mapping and stamp")
        _id(event_id, "wheel event id")
        with self._lock:
            if self._seats.get((seat.owner_id, seat.seat_id)) != seat:
                return None
            candidates = []
            for device, state in self._devices.items():
                sample = state.pointer
                if (sample is None or state.seat != seat or sample.mapping != mapping
                        or sample.event_id == event_id
                        or sample.stamp.clock_domain_id != stamp.clock_domain_id
                        or sample.stamp.monotonic_ns >= stamp.monotonic_ns
                        or stamp.monotonic_ns - sample.stamp.monotonic_ns > MAX_WHEEL_SAMPLE_AGE_NS):
                    continue
                candidates.append(sample)
            return min(candidates, key=lambda p: (-p.stamp.monotonic_ns,
                p.device.provider.owner_id, p.device.provider.provider_id, p.device.provider.generation,
                p.device.device_id, p.device.generation, p.pointer_id, p.sequence), default=None)

    def inspect_stream_generation(self, device: DeviceRef, stream_id: str,
                                   generation: int) -> StreamGenerationInspection:
        """Inspect one exact stream generation without changing owner state."""
        if not isinstance(device, DeviceRef):
            raise StateOwnerError("stream inspection requires exact DeviceRef")
        _id(stream_id, "stream id")
        _positive(generation, "stream generation")
        key = (device, stream_id)
        with self._lock:
            high = self._stream_generation_high.get(key, 0)
            state = self._devices.get(device)
            active = None
            if state is not None:
                touch = state.contacts.get(stream_id)
                pointer = state.pointer_streams.get(stream_id)
                active = touch if touch is not None else (pointer[0] if pointer is not None else None)
            terminal_id = terminal_sequence = terminal_phase = None
            if self._closed:
                status = StreamGenerationStatus.OWNER_CLOSED
            elif state is None:
                status = StreamGenerationStatus.DEVICE_INACTIVE
            elif high == 0:
                status = StreamGenerationStatus.STREAM_UNSEEN
            elif generation < high:
                status = StreamGenerationStatus.SUPERSEDED
            elif generation > high:
                status = StreamGenerationStatus.NEWER_CANDIDATE
            elif active is not None and active.generation == generation:
                status = StreamGenerationStatus.CURRENT_ACTIVE
            else:
                retirement = self._stream_retirement.get(key)
                if retirement is None:
                    status = StreamGenerationStatus.CURRENT_RETIRED_UNCLASSIFIED
                else:
                    status, terminal_id, terminal_sequence, terminal_phase = retirement
            return StreamGenerationInspection(
                self._identity, device, stream_id, generation, high, active, status,
                terminal_id, terminal_sequence, terminal_phase, self._revision)

    def reserve_admission(self, receipt: SeatInputStateReceipt, seat: SeatRef,
                          stream: InputStreamRef | None = None, *,
                          prior_pointer_sample: bool = False,
                          pointer_mapping: DisplayMappingRef | None = None) -> SeatAdmissionResult:
        """Reserve one exact applied event against conflicting owner mutations."""
        if not isinstance(receipt, SeatInputStateReceipt) or not isinstance(seat, SeatRef):
            raise StateOwnerError("admission reservation requires exact receipt and SeatRef")
        if stream is not None and (not isinstance(stream, InputStreamRef) or stream.device != receipt.device):
            raise StateOwnerError("reservation stream must belong to exact receipt device")
        if not isinstance(prior_pointer_sample, bool):
            raise StateOwnerError("prior_pointer_sample must be boolean")
        if pointer_mapping is not None and not isinstance(pointer_mapping, DisplayMappingRef):
            raise StateOwnerError("pointer mapping must be DisplayMappingRef")
        if prior_pointer_sample and (stream is not None or pointer_mapping is None):
            raise StateOwnerError("prior pointer sample reservation requires mapping and no stream")
        with self._lock:
            state = self._devices.get(receipt.device)
            retained = None if state is None else state.receipts.get(receipt.event_id)
            pointer_sample = None if state is None else state.pointer
            sequence_current = (
                pointer_sample is not None and pointer_sample.event_id == receipt.event_id
                and pointer_sample.sequence == receipt.sequence
                and pointer_sample.mapping == pointer_mapping
            ) if prior_pointer_sample else (state is not None and state.sequence == receipt.sequence)
            if (self._closed or state is None or state.seat != seat or receipt.seat != seat
                    or receipt.status is not StateStatus.APPLIED or receipt.state_owner != self._identity
                    or retained is None or retained[1] != receipt or not sequence_current):
                return SeatAdmissionResult(StateStatus.STALE, None, "exact applied receipt is no longer current")
            if stream is not None:
                key = (receipt.device, stream.stream_id)
                high = self._stream_generation_high.get(key, 0)
                active = state.contacts.get(stream.stream_id)
                pointer = state.pointer_streams.get(stream.stream_id)
                active_stream = active if active is not None else (pointer[0] if pointer else None)
                if high != stream.generation or (active_stream is not None and active_stream != stream):
                    return SeatAdmissionResult(StateStatus.STALE, None, "stream generation changed before reservation")
            if any(r.device == receipt.device for r in self._admission_reservations.values()):
                return SeatAdmissionResult(StateStatus.BACKPRESSURE, None, "device already has an admission reservation")
            reservation = SeatAdmissionReservation(uuid4().hex, self._identity, seat, receipt.device,
                receipt.event_id, receipt.sequence, None if stream is None else stream.stream_id,
                None if stream is None else stream.generation, pointer_mapping)
            self._admission_reservations[reservation.token_id] = reservation
            return SeatAdmissionResult(StateStatus.APPLIED, reservation, "exact device event reserved")

    def release_admission(self, reservation: SeatAdmissionReservation) -> bool:
        if not isinstance(reservation, SeatAdmissionReservation):
            return False
        with self._lock:
            if reservation.state_owner != self._identity or self._admission_reservations.get(reservation.token_id) != reservation:
                return False
            del self._admission_reservations[reservation.token_id]
            return True

    def receipt(self, device: DeviceRef, event_id: str) -> SeatInputStateReceipt | None:
        _id(event_id, "event id")
        with self._lock:
            state = self._devices.get(device)
            if state is None:
                return None
            item = state.receipts.get(event_id)
            return item[1] if item else None

    def _fence_device_locked(self, device, state, reason, sequence):
        self._fence_generation += 1
        # A device-wide fence invalidates every retained generation for this
        # DeviceRef, including streams whose exact END/CANCEL receipt has not
        # yet crossed the Adapter boundary.
        for stream_identity in tuple(self._stream_generation_high):
            if stream_identity[0] == device:
                self._stream_retirement[stream_identity] = (
                    StreamGenerationStatus.CURRENT_FENCED, None, None, None)
        streams = list(state.contacts.values()) + [value[0] for value in state.pointer_streams.values()]
        for stream in sorted(streams, key=lambda x: (x.stream_id, x.generation)):
            self._stream_retirement[(stream.device, stream.stream_id)] = (
                StreamGenerationStatus.CURRENT_FENCED, None, None, None)
            self._fence_generation += 1
            cancel = InputStreamCancellationV2(stream, state.seat, _V2_REASON[reason], max(1, sequence))
            self._fences.append(SeatStateFence(state.seat, stream, _V2_REASON[reason], self._fence_generation, cancel))
        state.contacts.clear()
        state.pointer_streams.clear()
        state.keys.clear()
        state.buttons.clear()
        state.pointer = None
        for modality in state.validity:
            state.validity[modality] = StateValidity.UNKNOWN

    def _remove_device_locked(self, device, reason):
        state = self._devices[device]
        self._fence_device_locked(device, state, reason, max(1, state.sequence + 1))
        del self._devices[device]

    def _remember(self, state, event_id, fingerprint, receipt):
        state.receipts[event_id] = (fingerprint, receipt)
        while len(state.receipts) > self._limits["events"]:
            state.receipts.popitem(last=False)

    def _remember_rejected(self, state, event, fingerprint, status, reason):
        result = self._receipt(status, event.device, reason, event.event_id, event.sequence, state.seat)
        self._remember(state, event.event_id, fingerprint, result)
        return result

    def _receipt(self, status, device, reason, event_id="-", sequence=0, seat=None):
        return SeatInputStateReceipt(status, device, event_id, sequence, self._revision,
                                     self._fence_generation, reason, seat, self._identity)

    def _resync_receipt(self, control, status, reason):
        return ResyncStateReceipt(control.device, control.seat, control.snapshot_revision, status,
                                  self._revision, self._fence_generation, reason)
