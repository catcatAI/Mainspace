"""Bounded pure in-memory InputRouter reference owner (W4.13-A2.1).

This module consumes pre-resolved immutable decisions. It performs no hit testing,
focus selection, owner callbacks, platform I/O, persistence, or authentication.
"""
from __future__ import annotations

from collections import OrderedDict, deque
from dataclasses import dataclass
from enum import Enum
from threading import RLock
from typing import Deque

from runtime.input_contracts import (
    CancellationReason, DeviceRef, InputEvent, InputKind, InputPhase,
    InputStreamCancellationV2, InputStreamRef, ProviderRef, ReceiptStatus,
    StreamCancellation, event_fingerprint,
)
from runtime.spatial_contracts import DisplayMappingRef


class RouterError(ValueError):
    """Invalid owner configuration or transition request."""


class RouteClass(str, Enum):
    KEYBOARD_FOCUS = "keyboard_focus"
    POINTER_HIT = "pointer_hit"
    CAPTURED_POINTER = "captured_pointer"
    WHEEL_HIT = "wheel_hit"
    TOUCH_HIT = "touch_hit"
    GESTURE_OWNER = "gesture_owner"
    TEXT_FOCUS = "text_focus"
    ASSISTIVE_REQUEST = "assistive_request"


class DecisionOutcome(str, Enum):
    ACCEPT = "accept"
    DEFER = "defer"
    NEUTRAL = "neutral"
    REJECT = "reject"


@dataclass(frozen=True, slots=True)
class InteractionTargetRef:
    owner_id: str
    target_id: str
    owner_generation: int

    def __post_init__(self) -> None:
        if (not isinstance(self.owner_id, str) or not self.owner_id.strip()
                or not isinstance(self.target_id, str) or not self.target_id.strip()
                or isinstance(self.owner_generation, bool) or not isinstance(self.owner_generation, int)
                or self.owner_generation < 1):
            raise RouterError("target identity and positive owner generation are required")


@dataclass(frozen=True, slots=True)
class InputRoutingDecision:
    device: DeviceRef
    event_id: str
    sequence: int
    route_class: RouteClass
    outcome: DecisionOutcome
    target: InteractionTargetRef | None
    mapping: DisplayMappingRef | None
    mapping_revision: int
    shell_scope_id: str
    shell_scope_generation: int
    source_revision: int
    reason: str = "resolved"

    def __post_init__(self) -> None:
        if not isinstance(self.device, DeviceRef) or not isinstance(self.route_class, RouteClass) or not isinstance(self.outcome, DecisionOutcome):
            raise RouterError("decision identity, route class and outcome must be typed")
        if self.target is not None and not isinstance(self.target, InteractionTargetRef):
            raise RouterError("decision target must be InteractionTargetRef")
        if self.mapping is not None and not isinstance(self.mapping, DisplayMappingRef):
            raise RouterError("decision mapping must be DisplayMappingRef")
        if not isinstance(self.event_id, str) or not self.event_id.strip() or isinstance(self.sequence, bool) or not isinstance(self.sequence, int) or self.sequence < 1:
            raise RouterError("decision must bind exact event identity")
        if (isinstance(self.mapping_revision, bool) or not isinstance(self.mapping_revision, int) or self.mapping_revision < 0
                or isinstance(self.source_revision, bool) or not isinstance(self.source_revision, int) or self.source_revision < 0
                or isinstance(self.shell_scope_generation, bool) or not isinstance(self.shell_scope_generation, int) or self.shell_scope_generation < 1):
            raise RouterError("decision revisions/generations are invalid")
        if not isinstance(self.shell_scope_id, str) or not self.shell_scope_id.strip() or not isinstance(self.reason, str) or not self.reason.strip():
            raise RouterError("decision scope and reason are required")
        if self.outcome is DecisionOutcome.ACCEPT and self.target is None:
            raise RouterError("accepted route requires an exact target")


@dataclass(frozen=True, slots=True)
class CaptureGrant:
    grant_id: str
    stream: InputStreamRef
    target: InteractionTargetRef
    mapping: DisplayMappingRef
    shell_scope_id: str
    shell_scope_generation: int
    source_revision: int

    def __post_init__(self) -> None:
        if (not isinstance(self.stream, InputStreamRef) or not isinstance(self.target, InteractionTargetRef)
                or not isinstance(self.mapping, DisplayMappingRef)):
            raise RouterError("capture grant stream, target and mapping must be typed")
        if not isinstance(self.grant_id, str) or not self.grant_id.strip() or not isinstance(self.shell_scope_id, str) or not self.shell_scope_id.strip():
            raise RouterError("capture grant identity is required")
        if (isinstance(self.shell_scope_generation, bool) or not isinstance(self.shell_scope_generation, int)
                or self.shell_scope_generation < 1 or isinstance(self.source_revision, bool)
                or not isinstance(self.source_revision, int) or self.source_revision < 0):
            raise RouterError("capture grant revision is invalid")


@dataclass(frozen=True, slots=True)
class CaptureLease:
    grant_id: str
    stream: InputStreamRef
    target: InteractionTargetRef
    mapping: DisplayMappingRef
    shell_scope_id: str
    shell_scope_generation: int
    source_revision: int


@dataclass(frozen=True, slots=True)
class DeliveryIntent:
    event: InputEvent
    target: InteractionTargetRef
    route_class: RouteClass
    decision_revision: int
    mapping_revision: int
    sequence_gap: bool = False
    shell_scope_id: str = ""
    shell_scope_generation: int = 0


@dataclass(frozen=True, slots=True)
class ReceiptView:
    event_id: str
    sequence: int
    status: ReceiptStatus
    reason: str


@dataclass(frozen=True, slots=True)
class RouterStats:
    providers: int
    devices: int
    live_streams: int
    captures: int
    queued_deliveries: int
    receipts: int


@dataclass(frozen=True, slots=True)
class RouterAdmissionReservation:
    token_id: str
    device: DeviceRef
    event_id: str
    sequence: int
    event_fingerprint: str
    decision: InputRoutingDecision
    stream: InputStreamRef | None
    target: InteractionTargetRef
    mapping: DisplayMappingRef | None
    shell_scope_id: str
    shell_scope_generation: int


@dataclass(frozen=True, slots=True)
class RouterFenceReservation:
    token_id: str
    router_owner_id: str
    router_generation: int
    router_instance_id: object
    cancellation: InputStreamCancellationV2

    @property
    def stream(self) -> InputStreamRef:
        return self.cancellation.stream

    @property
    def device(self) -> DeviceRef:
        return self.cancellation.stream.device


@dataclass(frozen=True, slots=True)
class RouterFenceReservationResult:
    status: ReceiptStatus
    reservation: RouterFenceReservation | None
    reason: str


@dataclass(frozen=True, slots=True)
class _DeviceState:
    ref: DeviceRef
    last_sequence: int
    last_clock: str | None
    last_stamp: int


class InputRouter:
    """Serialized, bounded owner over synthetic normalized events only."""
    HARD_LIMITS = {
        "providers": 32, "devices": 128, "streams": 256,
        "targets": 128, "queue_per_target": 128, "receipts_per_device": 256,
        "captures": 128,
    }

    def __init__(self, owner_id: str, generation: int = 1, *,
                 provider_limit: int = 16, device_limit: int = 64,
                 stream_limit: int = 128, target_limit: int = 64,
                 queue_per_target: int = 64, receipts_per_device: int = 128,
                 capture_limit: int = 64) -> None:
        if (not isinstance(owner_id, str) or not owner_id.strip() or isinstance(generation, bool)
                or not isinstance(generation, int) or generation < 1):
            raise RouterError("router identity/generation is invalid")
        requested = {"providers": provider_limit, "devices": device_limit,
                     "streams": stream_limit, "targets": target_limit,
                     "queue_per_target": queue_per_target,
                     "receipts_per_device": receipts_per_device,
                     "captures": capture_limit}
        if any(isinstance(v, bool) or not isinstance(v, int) or v < 1 or v > self.HARD_LIMITS[k] for k, v in requested.items()):
            raise RouterError("capacity must be positive and within hard limits")
        self.owner_id, self.generation = owner_id, generation
        self._instance_id = object()
        self._limits = requested
        self._lock = RLock()
        self._providers: dict[tuple[str, str], ProviderRef] = {}
        self._devices: dict[tuple[str, str, int, str, str], _DeviceState] = {}
        self._streams: dict[InputStreamRef, tuple[InputKind, DisplayMappingRef | None]] = {}
        self._queues: OrderedDict[InteractionTargetRef, Deque[DeliveryIntent]] = OrderedDict()
        self._receipts: dict[DeviceRef, OrderedDict[str, tuple[str, ReceiptStatus, int]]] = {}
        self._captures: dict[InputStreamRef, CaptureLease] = {}
        self._cancelled: OrderedDict[InputStreamRef, StreamCancellation] = OrderedDict()
        # input/2 control facts are retained separately; never down-convert to input/1.
        self._cancelled_v2: OrderedDict[InputStreamRef, InputStreamCancellationV2] = OrderedDict()
        self._cancelled_v2_highwater: dict[tuple[DeviceRef, str], tuple[int, str]] = {}
        self._stream_highwater: dict[tuple[DeviceRef, str], int] = {}
        self._owner_revisions: dict[str, tuple[int, int]] = {}
        self._mapping_revisions: dict[DisplayMappingRef, int] = {}
        self._mapping_generations: dict[tuple[str, str], int] = {}
        self._scope_generations: dict[str, int] = {}
        self._admission_reservations: dict[str, RouterAdmissionReservation] = {}
        self._admission_sequence = 0
        self._active_admission_reservation: RouterAdmissionReservation | None = None
        self._fence_reservations: dict[str, RouterFenceReservation] = {}
        self._fence_reservation_acknowledged: set[str] = set()
        self._fence_reservation_sequence = 0

    @staticmethod
    def _device_key(device: DeviceRef) -> tuple[str, str, int, str, str]:
        p = device.provider
        return (p.owner_id, p.provider_id, p.generation, device.seat_id, device.device_id)

    def reserve_fence_reconciliation(
        self, cancellation: InputStreamCancellationV2
    ) -> RouterFenceReservationResult:
        """Reserve one exact active-device fence through upstream prefix acknowledgement."""
        if not isinstance(cancellation, InputStreamCancellationV2):
            return RouterFenceReservationResult(ReceiptStatus.REJECTED, None, "exact V2 cancellation is required")
        with self._lock:
            device, stream = cancellation.stream.device, cancellation.stream
            state = self._devices.get(self._device_key(device))
            if state is None or state.ref != device:
                return RouterFenceReservationResult(ReceiptStatus.STALE, None, "exact Router DeviceRef is inactive")
            if cancellation.seat.seat_id != device.seat_id:
                return RouterFenceReservationResult(ReceiptStatus.REJECTED, None, "cancellation SeatRef does not match DeviceRef seat")
            if cancellation.ingress_sequence < state.last_sequence:
                return RouterFenceReservationResult(ReceiptStatus.STALE, None, "fence cancellation sequence was overtaken")
            if any(r.device == device for r in self._admission_reservations.values()):
                return RouterFenceReservationResult(ReceiptStatus.BACKPRESSURE, None, "device has an active admission reservation")
            if any(r.device == device or r.stream == stream
                   for r in self._fence_reservations.values()):
                return RouterFenceReservationResult(ReceiptStatus.BACKPRESSURE, None, "device or stream already has a fence reservation")
            self._fence_reservation_sequence += 1
            token = RouterFenceReservation(
                f"{self.owner_id}:{self.generation}:fence:{self._fence_reservation_sequence}",
                self.owner_id, self.generation, self._instance_id, cancellation,
            )
            self._fence_reservations[token.token_id] = token
            return RouterFenceReservationResult(ReceiptStatus.ACCEPTED, token, "exact fence reservation acquired")

    def release_fence_reconciliation(self, reservation: RouterFenceReservation) -> bool:
        if not isinstance(reservation, RouterFenceReservation):
            return False
        with self._lock:
            if (self._fence_reservations.get(reservation.token_id) != reservation
                    or reservation.token_id not in self._fence_reservation_acknowledged):
                return False
            del self._fence_reservations[reservation.token_id]
            self._fence_reservation_acknowledged.discard(reservation.token_id)
            return True

    def _valid_fence_reservation_locked(
        self, reservation: RouterFenceReservation | None,
        cancellation: InputStreamCancellationV2 | None = None,
        stream: InputStreamRef | None = None,
    ) -> bool:
        if not isinstance(reservation, RouterFenceReservation):
            return False
        if self._fence_reservations.get(reservation.token_id) != reservation:
            return False
        if (reservation.router_owner_id, reservation.router_generation, reservation.router_instance_id) != (
            self.owner_id, self.generation, self._instance_id
        ):
            return False
        if cancellation is not None and reservation.cancellation != cancellation:
            return False
        if stream is not None and reservation.stream != stream:
            return False
        return True

    def register_provider(self, provider: ProviderRef) -> None:
        if not isinstance(provider, ProviderRef):
            raise RouterError("provider must be ProviderRef")
        with self._lock:
            if any(r.device.provider.owner_id == provider.owner_id and r.device.provider.provider_id == provider.provider_id
                   for r in self._admission_reservations.values()) or any(
                r.device.provider.owner_id == provider.owner_id and r.device.provider.provider_id == provider.provider_id
                for r in self._fence_reservations.values()
            ):
                raise RouterError("provider replacement conflicts with an outstanding reservation")
            key = (provider.owner_id, provider.provider_id)
            current = self._providers.get(key)
            if current is not None and provider.generation <= current.generation:
                raise RouterError("provider generation must strictly increase")
            if current is None and len(self._providers) >= self._limits["providers"]:
                raise RouterError("provider capacity reached")
            if current is not None:
                self._revoke_provider_locked(current)
            self._providers[key] = provider

    def _revoke_provider_locked(self, provider: ProviderRef) -> None:
        for ref in tuple(self._devices.values()):
            if ref.ref.provider == provider:
                self._disconnect_locked(ref.ref, CancellationReason.OWNER_LOST)

    def connect_device(self, device: DeviceRef) -> None:
        if not isinstance(device, DeviceRef):
            raise RouterError("device must be DeviceRef")
        with self._lock:
            if any(r.device.provider == device.provider and r.device.device_id == device.device_id
                   for r in self._admission_reservations.values()) or any(
                r.device.provider == device.provider and r.device.device_id == device.device_id
                for r in self._fence_reservations.values()
            ):
                raise RouterError("device replacement conflicts with an outstanding reservation")
            key = (device.provider.owner_id, device.provider.provider_id)
            if self._providers.get(key) != device.provider:
                raise RouterError("provider is not registered at this generation")
            dkey = self._device_key(device)
            prior = self._devices.get(dkey)
            if prior is not None and device.generation <= prior.ref.generation:
                raise RouterError("device generation must strictly increase")
            if prior is None and len(self._devices) >= self._limits["devices"]:
                raise RouterError("device capacity reached")
            if prior is not None:
                self._disconnect_locked(prior.ref, CancellationReason.DEVICE_REPLACED)
            self._devices[dkey] = _DeviceState(device, 0, None, 0)
            self._receipts[device] = OrderedDict()

    def disconnect_device(self, device: DeviceRef) -> None:
        if not isinstance(device, DeviceRef):
            raise RouterError("device must be DeviceRef")
        with self._lock:
            if any(r.device == device for r in self._admission_reservations.values()) or any(
                r.device == device for r in self._fence_reservations.values()
            ):
                raise RouterError("device disconnect conflicts with an outstanding reservation")
            self._disconnect_locked(device, CancellationReason.DEVICE_DISCONNECTED)

    def _disconnect_locked(self, device: DeviceRef, reason: CancellationReason) -> None:
        key = self._device_key(device)
        state = self._devices.get(key)
        if state is None or state.ref != device:
            return
        for stream in tuple(self._streams):
            if stream.device == device:
                self._cancel_stream_locked(stream, reason, max(1, state.last_sequence + 1))
        for target, queue in tuple(self._queues.items()):
            kept = deque(intent for intent in queue if intent.event.device != device)
            if kept:
                self._queues[target] = kept
            else:
                del self._queues[target]
        self._stream_highwater = {k: v for k, v in self._stream_highwater.items() if k[0] != device}
        for stream in tuple(self._cancelled):
            if stream.device == device:
                del self._cancelled[stream]
        for stream in tuple(self._cancelled_v2):
            if stream.device == device:
                del self._cancelled_v2[stream]
        self._cancelled_v2_highwater = {
            identity: value for identity, value in self._cancelled_v2_highwater.items()
            if identity[0] != device
        }
        del self._devices[key]
        self._receipts.pop(device, None)

    def reserve_admission(self, event: InputEvent, decision: InputRoutingDecision) -> RouterAdmissionReservation | None:
        """Serialize exact Router admission against conflicting owner mutations."""
        if not isinstance(event, InputEvent) or not isinstance(decision, InputRoutingDecision):
            return None
        with self._lock:
            state = self._devices.get(self._device_key(event.device))
            if (state is None or state.ref != event.device or event.provider != event.device.provider
                    or decision.device != event.device or decision.event_id != event.event_id
                    or decision.sequence != event.sequence or event.sequence <= state.last_sequence
                    or not self._validate_decision(event, decision) or not self._decision_is_fresh(decision)
                    or not self._decision_capacity_available(decision)):
                return None
            if (any(r.device == event.device or (event.stream is not None and r.stream == event.stream)
                    for r in self._admission_reservations.values())
                    or any(r.device == event.device for r in self._fence_reservations.values())):
                return None
            if event.stream is not None and not self._stream_transition_valid(event):
                return None
            self._admission_sequence += 1
            token = RouterAdmissionReservation(f"{self.owner_id}:{self.generation}:{self._admission_sequence}", event.device, event.event_id,
                event.sequence, event_fingerprint(event).digest_hex, decision, event.stream, decision.target, decision.mapping,
                decision.shell_scope_id, decision.shell_scope_generation)
            self._admission_reservations[token.token_id] = token
            return token

    def release_admission(self, reservation: RouterAdmissionReservation) -> bool:
        if not isinstance(reservation, RouterAdmissionReservation):
            return False
        with self._lock:
            if self._admission_reservations.get(reservation.token_id) != reservation:
                return False
            del self._admission_reservations[reservation.token_id]
            return True

    def accept_reserved(self, event: InputEvent, decision: InputRoutingDecision,
                        reservation: RouterAdmissionReservation) -> ReceiptStatus:
        if not isinstance(reservation, RouterAdmissionReservation):
            return ReceiptStatus.REJECTED
        with self._lock:
            if self._admission_reservations.get(reservation.token_id) != reservation:
                return ReceiptStatus.REJECTED
            if (reservation.device != event.device or reservation.event_id != event.event_id
                    or reservation.sequence != event.sequence
                    or reservation.event_fingerprint != event_fingerprint(event).digest_hex
                    or reservation.decision != decision or reservation.stream != event.stream
                    or reservation.target != decision.target or reservation.mapping != decision.mapping
                    or reservation.shell_scope_id != decision.shell_scope_id
                    or reservation.shell_scope_generation != decision.shell_scope_generation):
                return ReceiptStatus.REJECTED
            self._active_admission_reservation = reservation
            try:
                return self.accept(event, decision)
            finally:
                self._active_admission_reservation = None

    def accept(self, event: InputEvent, decision: InputRoutingDecision) -> ReceiptStatus:
        if not isinstance(event, InputEvent) or not isinstance(decision, InputRoutingDecision):
            return ReceiptStatus.REJECTED
        with self._lock:
            if any(r.device == event.device for r in self._fence_reservations.values()):
                return ReceiptStatus.BACKPRESSURE
            outstanding = [r for r in self._admission_reservations.values() if r.device == event.device]
            active_token = self._active_admission_reservation
            if outstanding and (len(outstanding) != 1 or outstanding[0] != active_token):
                return ReceiptStatus.BACKPRESSURE
            state = self._devices.get(self._device_key(event.device))
            fp = event_fingerprint(event)
            if state is None or state.ref != event.device or event.provider != event.device.provider:
                return ReceiptStatus.REJECTED
            prior = self._receipts[event.device].get(event.event_id)
            if prior is not None:
                if prior[0] == fp.digest_hex:
                    return ReceiptStatus.DUPLICATE
                return ReceiptStatus.REJECTED
            if decision.device != event.device or decision.event_id != event.event_id or decision.sequence != event.sequence:
                return ReceiptStatus.REJECTED
            if event.sequence <= state.last_sequence:
                return ReceiptStatus.STALE
            if state.last_clock == event.stamp.clock_domain_id and event.stamp.monotonic_ns < state.last_stamp:
                return ReceiptStatus.STALE
            if state.last_clock is not None and state.last_clock != event.stamp.clock_domain_id:
                return ReceiptStatus.REJECTED
            if event.stream is not None and (event.stream.device != event.device
                    or event.kind not in {InputKind.POINTER, InputKind.TOUCH, InputKind.GESTURE}):
                return ReceiptStatus.REJECTED
            if not self._validate_decision(event, decision) or not self._decision_is_fresh(decision):
                return ReceiptStatus.REJECTED
            if not self._decision_capacity_available(decision):
                return ReceiptStatus.BACKPRESSURE
            if decision.outcome is DecisionOutcome.DEFER:
                return ReceiptStatus.DEFERRED
            if decision.outcome in {DecisionOutcome.NEUTRAL, DecisionOutcome.REJECT}:
                self._advance(event, state, fp.digest_hex, ReceiptStatus.REJECTED)
                return ReceiptStatus.REJECTED
            if event.stream is not None and event.phase is InputPhase.BEGIN:
                skey = (event.stream.device, event.stream.stream_id)
                if skey not in self._stream_highwater and len(self._stream_highwater) >= self._limits["streams"]:
                    return ReceiptStatus.BACKPRESSURE
                if len(self._streams) >= self._limits["streams"]:
                    return ReceiptStatus.BACKPRESSURE
            if event.stream is not None and not self._stream_transition_valid(event):
                return ReceiptStatus.REJECTED
            target = decision.target
            assert target is not None
            queue = self._queues.get(target)
            if queue is None and len(self._queues) >= self._limits["targets"]:
                return ReceiptStatus.BACKPRESSURE
            if queue is not None and len(queue) >= self._limits["queue_per_target"]:
                if not self._can_coalesce(event, decision, queue):
                    return ReceiptStatus.BACKPRESSURE
                queue.pop()
            gap = event.sequence > state.last_sequence + 1
            intent = DeliveryIntent(event, target, decision.route_class, decision.source_revision,
                                    decision.mapping_revision, gap, decision.shell_scope_id,
                                    decision.shell_scope_generation)
            if queue is None:
                queue = deque()
                self._queues[target] = queue
            queue.append(intent)
            self._apply_stream_transition(event)
            self._record_decision_revision(decision)
            self._advance(event, state, fp.digest_hex, ReceiptStatus.ACCEPTED)
            return ReceiptStatus.ACCEPTED

    def _decision_capacity_available(self, d: InputRoutingDecision) -> bool:
        if d.target is not None and d.target.owner_id not in self._owner_revisions and len(self._owner_revisions) >= self._limits["targets"]:
            return False
        if d.mapping is not None and d.mapping not in self._mapping_revisions and len(self._mapping_revisions) >= self._limits["devices"]:
            return False
        if d.shell_scope_id not in self._scope_generations and len(self._scope_generations) >= self._limits["providers"]:
            return False
        return True

    def _decision_is_fresh(self, d: InputRoutingDecision) -> bool:
        if d.target is not None:
            prior = self._owner_revisions.get(d.target.owner_id)
            if prior is not None and (d.target.owner_generation < prior[0] or
                                      (d.target.owner_generation == prior[0] and d.source_revision < prior[1])):
                return False
        if d.mapping is not None:
            key = (d.mapping.owner_id, d.mapping.display_id)
            if d.mapping.generation < self._mapping_generations.get(key, 0):
                return False
            if d.mapping_revision < self._mapping_revisions.get(d.mapping, -1):
                return False
        if d.shell_scope_generation < self._scope_generations.get(d.shell_scope_id, 0):
            return False
        return True

    def _record_decision_revision(self, d: InputRoutingDecision) -> None:
        if d.target is not None:
            prior = self._owner_revisions.get(d.target.owner_id)
            if prior is None or d.target.owner_generation > prior[0]:
                self._owner_revisions[d.target.owner_id] = (d.target.owner_generation, d.source_revision)
            else:
                self._owner_revisions[d.target.owner_id] = (prior[0], max(prior[1], d.source_revision))
        if d.mapping is not None:
            self._mapping_revisions[d.mapping] = max(d.mapping_revision, self._mapping_revisions.get(d.mapping, -1))
            key = (d.mapping.owner_id, d.mapping.display_id)
            self._mapping_generations[key] = max(d.mapping.generation, self._mapping_generations.get(key, 0))
        self._scope_generations[d.shell_scope_id] = max(d.shell_scope_generation, self._scope_generations.get(d.shell_scope_id, 0))

    def _validate_decision(self, event: InputEvent, d: InputRoutingDecision) -> bool:
        spatial = event.kind in {InputKind.POINTER, InputKind.WHEEL, InputKind.TOUCH, InputKind.GESTURE}
        if spatial and d.mapping != event.mapping:
            return False
        if not spatial and d.mapping is not None:
            return False
        expected = {
            InputKind.KEY: {RouteClass.KEYBOARD_FOCUS},
            InputKind.TEXT_COMPOSITION: {RouteClass.TEXT_FOCUS},
            InputKind.POINTER: {RouteClass.POINTER_HIT, RouteClass.CAPTURED_POINTER},
            InputKind.WHEEL: {RouteClass.WHEEL_HIT},
            InputKind.TOUCH: {RouteClass.TOUCH_HIT},
            InputKind.GESTURE: {RouteClass.GESTURE_OWNER},
            InputKind.ASSISTIVE: {RouteClass.ASSISTIVE_REQUEST},
        }
        if d.route_class not in expected[event.kind]:
            return False
        if d.route_class is RouteClass.CAPTURED_POINTER:
            lease = self._captures.get(event.stream) if event.stream else None
            if lease is None or d.target != lease.target or d.mapping != lease.mapping:
                return False
            if (d.shell_scope_id, d.shell_scope_generation) != (lease.shell_scope_id, lease.shell_scope_generation):
                return False
            if event.phase not in {InputPhase.UPDATE, InputPhase.END, InputPhase.CANCEL}:
                return False
        return True

    def _stream_transition_valid(self, event: InputEvent) -> bool:
        stream = event.stream
        assert stream is not None
        current = self._streams.get(stream)
        if event.phase is InputPhase.BEGIN:
            highwater = self._stream_highwater.get((stream.device, stream.stream_id), 0)
            return (current is None and stream not in self._cancelled
                    and stream not in self._cancelled_v2
                    and stream.generation > highwater
                    and len(self._streams) < self._limits["streams"]
                    and ((stream.device, stream.stream_id) in self._stream_highwater
                         or len(self._stream_highwater) < self._limits["streams"]))
        if current != (event.kind, event.mapping):
            return False
        return event.phase in {InputPhase.UPDATE, InputPhase.END, InputPhase.CANCEL}

    def _apply_stream_transition(self, event: InputEvent) -> None:
        if event.stream is None:
            return
        if event.phase is InputPhase.BEGIN:
            self._streams[event.stream] = (event.kind, event.mapping)
            self._stream_highwater[(event.stream.device, event.stream.stream_id)] = event.stream.generation
        elif event.phase in {InputPhase.END, InputPhase.CANCEL}:
            self._streams.pop(event.stream, None)
            self._captures.pop(event.stream, None)

    def _advance(self, event: InputEvent, state: _DeviceState, digest: str, status: ReceiptStatus) -> None:
        self._devices[self._device_key(event.device)] = _DeviceState(
            event.device, event.sequence, event.stamp.clock_domain_id,
            event.stamp.monotonic_ns)
        receipts = self._receipts[event.device]
        receipts[event.event_id] = (digest, status, event.sequence)
        while len(receipts) > self._limits["receipts_per_device"]:
            receipts.popitem(last=False)

    @staticmethod
    def _can_coalesce(event: InputEvent, d: InputRoutingDecision, queue: Deque[DeliveryIntent]) -> bool:
        if event.kind is not InputKind.POINTER or event.phase is not InputPhase.UPDATE or event.stream is None:
            return False
        payload = event.payload
        if getattr(payload, "buttons", ()):
            return False
        if not queue:
            return False
        prior = queue[-1]
        return (prior.event.kind is InputKind.POINTER and prior.event.phase is InputPhase.UPDATE
                and prior.event.stream == event.stream and not getattr(prior.event.payload, "buttons", ())
                and prior.target == d.target and prior.event.mapping == event.mapping
                and prior.mapping_revision == d.mapping_revision
                and prior.shell_scope_id == d.shell_scope_id
                and prior.shell_scope_generation == d.shell_scope_generation
                and prior.event.coordinate_space == event.coordinate_space)

    def grant_capture(self, grant: CaptureGrant,
                      _reservation: RouterAdmissionReservation | None = None) -> bool:
        with self._lock:
            held = [r for r in self._admission_reservations.values() if r.device == grant.stream.device]
            if held and (len(held) != 1 or held[0] != _reservation or held[0].stream != grant.stream):
                return False
            if any(r.device == grant.stream.device for r in self._fence_reservations.values()):
                return False
            if self._streams.get(grant.stream) != (InputKind.POINTER, grant.mapping) or grant.stream in self._captures:
                return False
            owner = self._owner_revisions.get(grant.target.owner_id)
            if owner is not None and (grant.target.owner_generation < owner[0] or
                                      grant.source_revision < owner[1]):
                return False
            mapping_key = (grant.mapping.owner_id, grant.mapping.display_id)
            if grant.mapping.generation < self._mapping_generations.get(mapping_key, 0):
                return False
            if grant.shell_scope_generation < self._scope_generations.get(grant.shell_scope_id, 0):
                return False
            if len(self._captures) >= self._limits["captures"] or not self._decision_capacity_available(
                    InputRoutingDecision(grant.stream.device, grant.grant_id, 1, RouteClass.CAPTURED_POINTER,
                                         DecisionOutcome.ACCEPT, grant.target, grant.mapping,
                                         self._mapping_revisions.get(grant.mapping, 0), grant.shell_scope_id,
                                         grant.shell_scope_generation, grant.source_revision)):
                return False
            self._captures[grant.stream] = CaptureLease(
                grant.grant_id, grant.stream, grant.target, grant.mapping,
                grant.shell_scope_id, grant.shell_scope_generation, grant.source_revision)
            self._record_decision_revision(InputRoutingDecision(
                grant.stream.device, grant.grant_id, 1, RouteClass.CAPTURED_POINTER,
                DecisionOutcome.ACCEPT, grant.target, grant.mapping,
                self._mapping_revisions.get(grant.mapping, 0), grant.shell_scope_id,
                grant.shell_scope_generation, grant.source_revision))
            return True

    def invalidate_capture(self, stream: InputStreamRef, reason: CancellationReason) -> bool:
        if not isinstance(stream, InputStreamRef) or not isinstance(reason, CancellationReason):
            raise RouterError("capture invalidation requires typed stream and reason")
        with self._lock:
            if (any(r.stream == stream for r in self._admission_reservations.values())
                    or any(r.device == stream.device for r in self._fence_reservations.values())):
                return False
            lease = self._captures.pop(stream, None)
            if lease is None:
                return False
            self._cancel_stream_locked(stream, reason, self._next_cancellation_sequence(stream))
            return True

    def invalidate_mapping(self, mapping: DisplayMappingRef, reason: CancellationReason) -> int:
        """Fence captures and queued intents bound to one replaced mapping identity."""
        if not isinstance(mapping, DisplayMappingRef) or not isinstance(reason, CancellationReason):
            raise RouterError("mapping invalidation requires typed identity and reason")
        with self._lock:
            if (any(r.mapping == mapping for r in self._admission_reservations.values())
                    or any(
                        (r.stream in self._streams and self._streams[r.stream][1] == mapping)
                        or any(
                            intent.event.device == r.device and intent.event.mapping == mapping
                            for queue in self._queues.values() for intent in queue
                        )
                        for r in self._fence_reservations.values()
                    )):
                raise RouterError("mapping invalidation conflicts with an outstanding reservation")
            affected = [stream for stream, binding in self._streams.items() if binding[1] == mapping]
            for stream in affected:
                self._cancel_stream_locked(stream, reason, self._next_cancellation_sequence(stream))
            removed = 0
            for target, queue in tuple(self._queues.items()):
                kept = deque(intent for intent in queue if intent.event.mapping != mapping)
                removed += len(queue) - len(kept)
                if kept:
                    self._queues[target] = kept
                else:
                    del self._queues[target]
            return removed

    def invalidate_target(self, target: InteractionTargetRef, reason: CancellationReason) -> int:
        """Fence captures and pending delivery when a target owner is lost/replaced."""
        if not isinstance(target, InteractionTargetRef) or not isinstance(reason, CancellationReason):
            raise RouterError("target invalidation requires typed identity and reason")
        with self._lock:
            if (any(r.target == target for r in self._admission_reservations.values())
                    or any(
                        (self._captures.get(r.stream) is not None
                         and self._captures[r.stream].target == target)
                        or any(intent.event.device == r.device
                               for intent in self._queues.get(target, ()))
                        for r in self._fence_reservations.values()
                    )):
                raise RouterError("target invalidation conflicts with an outstanding reservation")
            affected = [stream for stream, lease in self._captures.items() if lease.target == target]
            for stream in affected:
                self._cancel_stream_locked(stream, reason, self._next_cancellation_sequence(stream))
            queue = self._queues.pop(target, deque())
            return len(queue)

    def invalidate_shell_scope(self, scope_id: str, current_generation: int,
                                reason: CancellationReason) -> int:
        """Preempt stale modal-scope deliveries and capture leases before drain."""
        if (not isinstance(scope_id, str) or not scope_id.strip() or isinstance(current_generation, bool)
                or not isinstance(current_generation, int) or current_generation < 1
                or not isinstance(reason, CancellationReason)):
            raise RouterError("scope identity/generation/reason is invalid")
        with self._lock:
            if (any(r.shell_scope_id == scope_id and r.shell_scope_generation < current_generation
                    for r in self._admission_reservations.values())
                    or any(
                        (lease := self._captures.get(r.stream)) is not None
                        and lease.shell_scope_id == scope_id
                        and lease.shell_scope_generation < current_generation
                        or any(
                            intent.event.device == r.device
                            and intent.shell_scope_id == scope_id
                            and intent.shell_scope_generation < current_generation
                            for queue in self._queues.values() for intent in queue
                        )
                        for r in self._fence_reservations.values()
                    )):
                raise RouterError("scope invalidation conflicts with an outstanding reservation")
            if scope_id not in self._scope_generations and len(self._scope_generations) >= self._limits["providers"]:
                raise RouterError("Shell scope revision capacity reached")
            affected = [stream for stream, lease in self._captures.items()
                        if lease.shell_scope_id == scope_id and lease.shell_scope_generation < current_generation]
            for stream in affected:
                self._cancel_stream_locked(stream, reason, self._next_cancellation_sequence(stream))
            removed = 0
            for target, queue in tuple(self._queues.items()):
                kept = deque(intent for intent in queue if not (
                    intent.shell_scope_id == scope_id and intent.shell_scope_generation < current_generation))
                removed += len(queue) - len(kept)
                if kept:
                    self._queues[target] = kept
                else:
                    del self._queues[target]
            self._scope_generations[scope_id] = max(current_generation, self._scope_generations.get(scope_id, 0))
            return removed

    def cancel_stream(self, stream: InputStreamRef, reason: CancellationReason, ingress_sequence: int) -> bool:
        if not isinstance(stream, InputStreamRef) or not isinstance(reason, CancellationReason) or isinstance(ingress_sequence, bool) or not isinstance(ingress_sequence, int) or ingress_sequence < 1:
            raise RouterError("stream cancellation requires typed identity, reason and positive sequence")
        with self._lock:
            if (any(r.stream == stream for r in self._admission_reservations.values())
                    or any(r.device == stream.device for r in self._fence_reservations.values())):
                return False
            return self._cancel_stream_locked(stream, reason, ingress_sequence)

    def _next_cancellation_sequence(self, stream: InputStreamRef) -> int:
        state = self._devices.get(self._device_key(stream.device))
        return max(1, state.last_sequence + 1) if state is not None else 1

    def _cancel_stream_locked(self, stream: InputStreamRef, reason: CancellationReason, ingress_sequence: int) -> bool:
        if stream in self._cancelled:
            return False
        existed = self._streams.pop(stream, None) is not None
        self._captures.pop(stream, None)
        if existed:
            self._cancelled[stream] = StreamCancellation(stream, reason, max(1, ingress_sequence))
            while len(self._cancelled) > self._limits["streams"]:
                self._cancelled.popitem(last=False)
        return existed

    def cancellation(self, stream: InputStreamRef) -> StreamCancellation | None:
        """Return retained typed cancellation metadata without synthesizing transitions."""
        if not isinstance(stream, InputStreamRef):
            raise RouterError("stream must be InputStreamRef")
        with self._lock:
            return self._cancelled.get(stream)

    def cancel_stream_v2(self, cancellation: InputStreamCancellationV2,
                         _reservation: RouterAdmissionReservation | RouterFenceReservation | None = None) -> ReceiptStatus:
        """Apply an exact input/2 stream fence without fabricating an input/1 event."""
        if not isinstance(cancellation, InputStreamCancellationV2):
            raise RouterError("v2 cancellation requires exact InputStreamCancellationV2")
        stream = cancellation.stream
        with self._lock:
            held = [r for r in self._admission_reservations.values() if r.device == stream.device]
            if held and (len(held) != 1 or held[0] != _reservation or held[0].stream != stream):
                return ReceiptStatus.BACKPRESSURE
            fence_held = [r for r in self._fence_reservations.values() if r.device == stream.device]
            if fence_held and (
                len(fence_held) != 1
                or not self._valid_fence_reservation_locked(_reservation, cancellation=cancellation)
            ):
                return ReceiptStatus.BACKPRESSURE
            identity = (stream.device, stream.stream_id)
            digest = repr(cancellation)
            prior = self._cancelled_v2.get(stream)
            if prior is not None:
                return ReceiptStatus.DUPLICATE if prior == cancellation else ReceiptStatus.REJECTED
            cancelled_high = self._cancelled_v2_highwater.get(identity)
            if cancelled_high is not None:
                if stream.generation < cancelled_high[0]:
                    return ReceiptStatus.STALE
                if stream.generation == cancelled_high[0]:
                    return ReceiptStatus.DUPLICATE if digest == cancelled_high[1] else ReceiptStatus.REJECTED

            state = self._devices.get(self._device_key(stream.device))
            if state is None or state.ref != stream.device:
                return ReceiptStatus.STALE
            if cancellation.seat.seat_id != stream.device.seat_id:
                return ReceiptStatus.REJECTED
            if cancellation.ingress_sequence < state.last_sequence:
                return ReceiptStatus.STALE

            highwater = self._stream_highwater.get(identity, 0)
            if stream.generation < highwater:
                return ReceiptStatus.STALE

            # A later-generation control fact cannot silently retire an older live stream.
            # Likewise, a late old-generation fact must never cancel a newer active stream.
            active = [
                item for item in self._streams
                if item.device == stream.device and item.stream_id == stream.stream_id
            ]
            if any(item.generation > stream.generation for item in active):
                return ReceiptStatus.STALE
            if any(item.generation < stream.generation for item in active):
                return ReceiptStatus.REJECTED

            if identity not in self._stream_highwater and len(self._stream_highwater) >= self._limits["streams"]:
                return ReceiptStatus.BACKPRESSURE
            if len(self._cancelled_v2) >= self._limits["streams"]:
                return ReceiptStatus.BACKPRESSURE
            if cancelled_high is None and len(self._cancelled_v2_highwater) >= self._limits["streams"]:
                return ReceiptStatus.BACKPRESSURE

            # All validation and capacity checks precede mutation.
            self._streams.pop(stream, None)
            self._captures.pop(stream, None)
            for target, queue in tuple(self._queues.items()):
                kept = deque(intent for intent in queue if intent.event.stream != stream)
                if kept:
                    self._queues[target] = kept
                else:
                    del self._queues[target]
            self._stream_highwater[identity] = max(highwater, stream.generation)
            self._cancelled_v2[stream] = cancellation
            self._cancelled_v2_highwater[identity] = (stream.generation, digest)
            return ReceiptStatus.ACCEPTED

    def acknowledge_cancellation_v2(self, stream: InputStreamRef,
                                    _reservation: RouterAdmissionReservation | RouterFenceReservation | None = None) -> ReceiptStatus:
        """Reclaim an applied V2 control fact after all downstream fence work succeeds."""
        if not isinstance(stream, InputStreamRef):
            raise RouterError("v2 cancellation acknowledgement requires InputStreamRef")
        with self._lock:
            held = [r for r in self._admission_reservations.values() if r.device == stream.device]
            if held and (len(held) != 1 or held[0] != _reservation or held[0].stream != stream):
                return ReceiptStatus.BACKPRESSURE
            fence_held = [r for r in self._fence_reservations.values() if r.device == stream.device]
            if fence_held and (
                len(fence_held) != 1
                or not self._valid_fence_reservation_locked(_reservation, stream=stream)
            ):
                return ReceiptStatus.BACKPRESSURE
            retained = self._cancelled_v2.pop(stream, None)
            if retained is not None:
                if fence_held:
                    self._fence_reservation_acknowledged.add(_reservation.token_id)
                return ReceiptStatus.ACCEPTED
            high = self._cancelled_v2_highwater.get((stream.device, stream.stream_id))
            if high is not None and stream.generation == high[0]:
                if fence_held:
                    self._fence_reservation_acknowledged.add(_reservation.token_id)
                return ReceiptStatus.DUPLICATE
            return ReceiptStatus.STALE

    def cancellation_v2(self, stream: InputStreamRef) -> InputStreamCancellationV2 | None:
        """Return the exact retained input/2 control fact, never a projected input/1 reason."""
        if not isinstance(stream, InputStreamRef):
            raise RouterError("stream must be InputStreamRef")
        with self._lock:
            return self._cancelled_v2.get(stream)

    def drain(self, target: InteractionTargetRef, limit: int = 1) -> tuple[DeliveryIntent, ...]:
        if isinstance(limit, bool) or limit < 1:
            raise RouterError("drain limit must be positive")
        with self._lock:
            queue = self._queues.get(target)
            if queue is None:
                return ()
            count = min(limit, len(queue))
            reserved_devices = {r.device for r in self._admission_reservations.values()}
            reserved_devices.update(r.device for r in self._fence_reservations.values())
            if any(intent.event.device in reserved_devices for intent in tuple(queue)[:count]):
                return ()
            result = tuple(queue.popleft() for _ in range(count))
            if not queue:
                del self._queues[target]
            return result

    def receipt(self, device: DeviceRef, event_id: str) -> ReceiptView | None:
        """Return bounded receipt metadata without exposing payload or fingerprint."""
        with self._lock:
            stored = self._receipts.get(device, {}).get(event_id)
            if stored is None:
                return None
            return ReceiptView(event_id, stored[2], stored[1], "bounded_router_receipt")

    def stats(self) -> RouterStats:
        with self._lock:
            return RouterStats(len(self._providers), len(self._devices), len(self._streams),
                               len(self._captures), sum(map(len, self._queues.values())),
                               sum(map(len, self._receipts.values())))
