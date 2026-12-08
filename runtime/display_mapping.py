"""Bounded in-memory logical DisplayMapping provider (W4.11-D3C1).

This owner publishes caller-supplied logical mapping capability data. It does
not enumerate, probe, configure or otherwise access physical display devices.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from hashlib import sha256
import json
import math
from threading import RLock
from runtime.composition_freshness import freshness_serialized

from runtime.spatial_contracts import (
    DisplayMappingRef, LogicalRect, SpatialContractError,
)


class DisplayMappingError(SpatialContractError):
    """Invalid DisplayMapping provider state, request or descriptor."""


class DisplayMappingOperation(str, Enum):
    PUBLISH = "publish"
    INVALIDATE = "invalidate"


class DisplayMappingStatus(str, Enum):
    ACCEPTED = "accepted"
    DUPLICATE = "duplicate"
    REJECTED = "rejected"


def _required(value: object, name: str, *, max_bytes: int = 256) -> None:
    if not isinstance(value, str) or not value.strip():
        raise DisplayMappingError(f"{name} must be a non-empty string")
    if len(value.encode("utf-8")) > max_bytes:
        raise DisplayMappingError(f"{name} exceeds the {max_bytes}-byte limit")


def _positive(value: int, name: str, *, maximum: int | None = None) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise DisplayMappingError(f"{name} must be a positive integer")
    if maximum is not None and value > maximum:
        raise DisplayMappingError(f"{name} exceeds the bounded model limit")


def _finite_nonnegative(value: float, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise DisplayMappingError(f"{name} must be a finite non-negative logical-unit value")


@dataclass(frozen=True, slots=True)
class DisplayMappingLimits:
    max_displays: int = 16
    max_receipts: int = 256
    max_sources: int = 8
    max_identifier_bytes: int = 256
    max_scale_component: int = 65536

    def __post_init__(self) -> None:
        for name, value in (
            ("max_displays", self.max_displays),
            ("max_receipts", self.max_receipts),
            ("max_sources", self.max_sources),
            ("max_identifier_bytes", self.max_identifier_bytes),
            ("max_scale_component", self.max_scale_component),
        ):
            _positive(value, name)
        if self.max_displays > 16 or self.max_receipts > 256 or self.max_sources > 8:
            raise DisplayMappingError("limits exceed the frozen D3C1 capacity contract")
        if self.max_identifier_bytes > 256 or self.max_scale_component > 65536:
            raise DisplayMappingError("identifier or scale limit exceeds the frozen D3C1 contract")


@dataclass(frozen=True, slots=True)
class DisplaySafeInsets:
    top: float = 0.0
    right: float = 0.0
    bottom: float = 0.0
    left: float = 0.0

    def __post_init__(self) -> None:
        for name, value in (("top", self.top), ("right", self.right),
                            ("bottom", self.bottom), ("left", self.left)):
            _finite_nonnegative(value, f"safe inset {name}")


@dataclass(frozen=True, slots=True)
class DisplayMappingDescriptor:
    display_id: str
    space_id: str
    viewport_width: float
    viewport_height: float
    scale_numerator: int
    scale_denominator: int
    rotation: int
    safe_insets: DisplaySafeInsets = DisplaySafeInsets()

    def __post_init__(self) -> None:
        _required(self.display_id, "display id")
        _required(self.space_id, "logical space id")
        for name, value in (("viewport width", self.viewport_width),
                            ("viewport height", self.viewport_height)):
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or value <= 0
                    or value > 1_000_000_000):
                raise DisplayMappingError(f"{name} must be finite, positive and within logical geometry range")
        _positive(self.scale_numerator, "scale numerator", maximum=65536)
        _positive(self.scale_denominator, "scale denominator", maximum=65536)
        if isinstance(self.rotation, bool) or self.rotation not in (0, 90, 180, 270):
            raise DisplayMappingError("rotation must be exactly 0, 90, 180 or 270")
        if not isinstance(self.safe_insets, DisplaySafeInsets):
            raise DisplayMappingError("safe_insets must be DisplaySafeInsets")
        if (self.safe_insets.left + self.safe_insets.right >= self.viewport_width
                or self.safe_insets.top + self.safe_insets.bottom >= self.viewport_height):
            raise DisplayMappingError("safe insets must leave positive available logical width and height")


@dataclass(frozen=True, slots=True)
class DisplayMappingRequestRef:
    request_id: str
    source_owner: str
    source_generation: int
    source_revision: int
    target_owner: str
    target_generation: int
    request_sequence: int
    idempotency_key: str
    fingerprint: str
    operation: DisplayMappingOperation
    display_id: str
    contract_version: str = "display-mapping/1"

    def __post_init__(self) -> None:
        for name, value in (
            ("request id", self.request_id), ("source owner", self.source_owner),
            ("target owner", self.target_owner), ("idempotency key", self.idempotency_key),
            ("fingerprint", self.fingerprint), ("display id", self.display_id),
            ("contract version", self.contract_version),
        ):
            _required(value, name)
        for name, value in (("source generation", self.source_generation),
                            ("source revision", self.source_revision),
                            ("target generation", self.target_generation),
                            ("request sequence", self.request_sequence)):
            _positive(value, name)
        if not isinstance(self.operation, DisplayMappingOperation):
            raise DisplayMappingError("operation must be a DisplayMappingOperation")


@dataclass(frozen=True, slots=True)
class DisplayMappingSnapshot:
    ref: DisplayMappingRef
    owner_generation: int
    revision: int
    descriptor: DisplayMappingDescriptor
    available: bool
    viewport: LogicalRect
    safe_area: LogicalRect
    source_owner: str
    source_generation: int
    source_revision: int

    def __post_init__(self) -> None:
        if not isinstance(self.ref, DisplayMappingRef):
            raise DisplayMappingError("snapshot ref must be the shared DisplayMappingRef")
        _positive(self.owner_generation, "snapshot owner generation")
        _positive(self.revision, "snapshot revision")
        if not isinstance(self.descriptor, DisplayMappingDescriptor):
            raise DisplayMappingError("snapshot descriptor must be typed")
        if not isinstance(self.available, bool):
            raise DisplayMappingError("snapshot availability must be boolean")
        if not isinstance(self.viewport, LogicalRect) or not isinstance(self.safe_area, LogicalRect):
            raise DisplayMappingError("snapshot geometry must use shared LogicalRect")
        if self.viewport.mapping != self.ref or self.safe_area.mapping != self.ref:
            raise DisplayMappingError("snapshot geometry must use its exact mapping identity")
        if self.viewport.space_id != self.descriptor.space_id or self.safe_area.space_id != self.descriptor.space_id:
            raise DisplayMappingError("snapshot geometry must use descriptor logical space")
        _required(self.source_owner, "snapshot source owner")
        _positive(self.source_generation, "snapshot source generation")
        _positive(self.source_revision, "snapshot source revision")
        if self.ref.display_id != self.descriptor.display_id:
            raise DisplayMappingError("snapshot ref and descriptor display IDs differ")


@dataclass(frozen=True, slots=True)
class DisplayMappingRequestCursor:
    source_owner: str
    source_generation: int
    highest_sequence: int
    highest_source_revision: int

    def __post_init__(self) -> None:
        _required(self.source_owner, "cursor source owner")
        _positive(self.source_generation, "cursor source generation")
        _positive(self.highest_sequence, "cursor sequence")
        _positive(self.highest_source_revision, "cursor source revision")


@dataclass(frozen=True, slots=True)
class DisplayMappingRequestReceipt:
    idempotency_key: str
    request_id: str
    source_owner: str
    source_generation: int
    request_sequence: int
    fingerprint: str
    status: DisplayMappingStatus
    reason: str
    snapshot: DisplayMappingSnapshot | None


@dataclass(frozen=True, slots=True)
class DisplayMappingProviderState:
    owner_id: str
    owner_generation: int
    trusted_source_owner: str
    trusted_source_generation: int
    revision: int
    snapshots: tuple[DisplayMappingSnapshot, ...]
    receipts: tuple[DisplayMappingRequestReceipt, ...]
    request_cursors: tuple[DisplayMappingRequestCursor, ...]
    limits: DisplayMappingLimits

    def snapshot(self, display_id: str) -> DisplayMappingSnapshot | None:
        return next((item for item in self.snapshots if item.ref.display_id == display_id), None)


@dataclass(frozen=True, slots=True)
class DisplayMappingUpdateResult:
    status: DisplayMappingStatus
    reason: str
    snapshot: DisplayMappingSnapshot | None
    provider_revision: int


def display_mapping_fingerprint(
    operation: DisplayMappingOperation,
    display_id: str,
    descriptor: DisplayMappingDescriptor | None,
) -> str:
    """Canonical request fingerprint; no caller-controlled payload is trusted."""
    if not isinstance(operation, DisplayMappingOperation):
        raise DisplayMappingError("operation must be typed")
    _required(display_id, "display id")
    if operation == DisplayMappingOperation.PUBLISH:
        if not isinstance(descriptor, DisplayMappingDescriptor) or descriptor.display_id != display_id:
            raise DisplayMappingError("publish fingerprint requires a matching descriptor")
        payload = {
            "operation": operation.value, "display_id": display_id,
            "space_id": descriptor.space_id,
            "viewport_width": descriptor.viewport_width, "viewport_height": descriptor.viewport_height,
            "scale_numerator": descriptor.scale_numerator, "scale_denominator": descriptor.scale_denominator,
            "rotation": descriptor.rotation,
            "safe_insets": [descriptor.safe_insets.top, descriptor.safe_insets.right,
                            descriptor.safe_insets.bottom, descriptor.safe_insets.left],
        }
    else:
        if descriptor is not None:
            raise DisplayMappingError("invalidate fingerprint must not include a descriptor")
        payload = {"operation": operation.value, "display_id": display_id}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return sha256(encoded.encode("utf-8")).hexdigest()


class DisplayMappingProvider:
    """Synchronous, bounded, in-memory owner of logical display mappings."""

    def __init__(self, *, owner_id: str, trusted_source_owner: str,
                 owner_generation: int = 1, trusted_source_generation: int = 1,
                 limits: DisplayMappingLimits = DisplayMappingLimits(),
                 freshness_gate=None):
        _required(owner_id, "DisplayMapping provider owner")
        _required(trusted_source_owner, "trusted DisplayCapabilitySource owner")
        _positive(owner_generation, "provider owner generation")
        _positive(trusted_source_generation, "trusted source generation")
        if not isinstance(limits, DisplayMappingLimits):
            raise DisplayMappingError("limits must be DisplayMappingLimits")
        self._freshness_gate = freshness_gate
        self._state = DisplayMappingProviderState(
            owner_id, owner_generation, trusted_source_owner, trusted_source_generation,
            0, (), (), (), limits,
        )
        self._lock = RLock()

    def snapshot(self) -> DisplayMappingProviderState:
        with self._lock:
            return self._state

    def get_mapping(self, display_id: str) -> DisplayMappingSnapshot | None:
        _required(display_id, "display id")
        with self._lock:
            return self._state.snapshot(display_id)

    @freshness_serialized
    def publish(self, request: DisplayMappingRequestRef,
                descriptor: DisplayMappingDescriptor) -> DisplayMappingUpdateResult:
        with self._lock:
            if not isinstance(descriptor, DisplayMappingDescriptor):
                return self._reject("descriptor must be a DisplayMappingDescriptor")
            if not isinstance(request, DisplayMappingRequestRef):
                return self._reject("request must be a DisplayMappingRequestRef")
            if request.display_id != descriptor.display_id:
                return self._reject("request and descriptor display IDs differ")
            if (len(descriptor.display_id.encode("utf-8")) > self._state.limits.max_identifier_bytes
                    or len(descriptor.space_id.encode("utf-8")) > self._state.limits.max_identifier_bytes):
                return self._reject("display or logical-space identifier exceeds provider limit")
            guard = self._guard(request, DisplayMappingOperation.PUBLISH, descriptor)
            if guard is not None:
                return guard
            current = self._state.snapshot(descriptor.display_id)
            if current is not None and current.available and current.descriptor == descriptor:
                return self._commit(request, current, "identical mapping already published",
                                    DisplayMappingStatus.DUPLICATE, advance_revision=False)
            if current is None and len(self._state.snapshots) >= self._state.limits.max_displays:
                return self._reject("known display ID capacity backpressure")
            generation = 1 if current is None else current.ref.generation + 1
            next_revision = self._state.revision + 1
            ref = DisplayMappingRef(self._state.owner_id, descriptor.display_id, generation)
            viewport = LogicalRect(descriptor.space_id, 0.0, 0.0,
                                   float(descriptor.viewport_width), float(descriptor.viewport_height), ref)
            safe = LogicalRect(
                descriptor.space_id, float(descriptor.safe_insets.left),
                float(descriptor.safe_insets.top),
                float(descriptor.viewport_width - descriptor.safe_insets.left - descriptor.safe_insets.right),
                float(descriptor.viewport_height - descriptor.safe_insets.top - descriptor.safe_insets.bottom),
                ref,
            )
            published = DisplayMappingSnapshot(
                ref, self._state.owner_generation, next_revision, descriptor, True,
                viewport, safe, request.source_owner, request.source_generation, request.source_revision,
            )
            return self._commit(request, published, "logical mapping published",
                                DisplayMappingStatus.ACCEPTED, advance_revision=True)

    @freshness_serialized
    def invalidate(self, request: DisplayMappingRequestRef) -> DisplayMappingUpdateResult:
        with self._lock:
            if not isinstance(request, DisplayMappingRequestRef):
                return self._reject("request must be a DisplayMappingRequestRef")
            if len(request.display_id.encode("utf-8")) > self._state.limits.max_identifier_bytes:
                return self._reject("display identifier exceeds provider limit")
            guard = self._guard(request, DisplayMappingOperation.INVALIDATE, None)
            if guard is not None:
                return guard
            current = self._state.snapshot(request.display_id)
            if current is None:
                return self._reject("cannot invalidate an unknown display ID")
            if not current.available:
                return self._commit(request, current, "mapping already unavailable",
                                    DisplayMappingStatus.DUPLICATE, advance_revision=False)
            generation = current.ref.generation + 1
            next_revision = self._state.revision + 1
            ref = DisplayMappingRef(self._state.owner_id, request.display_id, generation)
            descriptor = current.descriptor
            viewport = LogicalRect(descriptor.space_id, 0.0, 0.0,
                                   float(descriptor.viewport_width), float(descriptor.viewport_height), ref)
            safe = LogicalRect(
                descriptor.space_id, float(descriptor.safe_insets.left),
                float(descriptor.safe_insets.top),
                float(descriptor.viewport_width - descriptor.safe_insets.left - descriptor.safe_insets.right),
                float(descriptor.viewport_height - descriptor.safe_insets.top - descriptor.safe_insets.bottom),
                ref,
            )
            unavailable = DisplayMappingSnapshot(
                ref, self._state.owner_generation, next_revision, descriptor, False,
                viewport, safe, request.source_owner, request.source_generation, request.source_revision,
            )
            return self._commit(request, unavailable, "logical mapping invalidated",
                                DisplayMappingStatus.ACCEPTED, advance_revision=True)

    @freshness_serialized
    def update_owner_generation(self, *, source_owner: str, generation: int) -> DisplayMappingProviderState:
        with self._lock:
            if source_owner != self._state.owner_id:
                raise DisplayMappingError("provider generation update has a foreign source")
            _positive(generation, "provider owner generation")
            if generation <= self._state.owner_generation:
                raise DisplayMappingError("provider owner generation must advance monotonically")
            revision = self._state.revision + 1
            snapshots = tuple(replace(item, owner_generation=generation, revision=revision)
                              for item in self._state.snapshots)
            self._state = replace(self._state, owner_generation=generation,
                                  revision=revision, snapshots=snapshots)
            return self._state

    @freshness_serialized
    def update_trusted_source_generation(self, *, source_owner: str, generation: int) -> DisplayMappingProviderState:
        with self._lock:
            if source_owner != self._state.trusted_source_owner:
                raise DisplayMappingError("trusted source generation update has a foreign source")
            _positive(generation, "trusted source generation")
            if generation <= self._state.trusted_source_generation:
                raise DisplayMappingError("trusted source generation must advance monotonically")
            self._state = replace(self._state, trusted_source_generation=generation,
                                  revision=self._state.revision + 1)
            return self._state

    def _guard(self, request: DisplayMappingRequestRef,
               operation: DisplayMappingOperation,
               descriptor: DisplayMappingDescriptor | None) -> DisplayMappingUpdateResult | None:
        state = self._state
        if not isinstance(request, DisplayMappingRequestRef):
            return self._reject("request must be a DisplayMappingRequestRef")
        if request.operation != operation:
            return self._reject("request operation does not match provider operation")
        if request.target_owner != state.owner_id or request.target_generation != state.owner_generation:
            return self._reject("request targets a foreign or stale provider generation")
        if request.contract_version != "display-mapping/1":
            return self._reject("unsupported DisplayMapping request contract version")
        if request.source_owner != state.trusted_source_owner:
            return self._reject("request source is not the configured DisplayCapabilitySource")
        if request.source_generation != state.trusted_source_generation:
            return self._reject("request source generation is stale")
        expected = display_mapping_fingerprint(operation, request.display_id, descriptor)
        if request.fingerprint != expected:
            return self._reject("request fingerprint does not match exact operation payload")
        for receipt in state.receipts:
            if receipt.idempotency_key == request.idempotency_key:
                if (receipt.request_id != request.request_id or receipt.fingerprint != request.fingerprint
                        or receipt.source_owner != request.source_owner
                        or receipt.source_generation != request.source_generation):
                    return self._reject("idempotency key reused with different request identity")
                return DisplayMappingUpdateResult(
                    DisplayMappingStatus.DUPLICATE, receipt.reason, receipt.snapshot, state.revision,
                )
        cursors = [item for item in state.request_cursors if item.source_owner == request.source_owner]
        if cursors:
            latest = max(cursors, key=lambda item: item.source_generation)
            if request.source_generation < latest.source_generation:
                return self._reject("request source generation is stale")
            if request.source_generation == latest.source_generation:
                if request.request_sequence <= latest.highest_sequence:
                    return self._reject("request sequence is stale or already consumed")
                if request.source_revision < latest.highest_source_revision:
                    return self._reject("source snapshot revision is stale")
        elif len(state.request_cursors) >= state.limits.max_sources:
            return self._reject("trusted source cursor capacity backpressure")
        return None

    def _commit(self, request: DisplayMappingRequestRef, mapping: DisplayMappingSnapshot,
                reason: str, status: DisplayMappingStatus,
                *, advance_revision: bool) -> DisplayMappingUpdateResult:
        revision = self._state.revision + 1 if advance_revision else self._state.revision
        if mapping.revision != revision:
            mapping = replace(mapping, revision=revision)
        snapshots = tuple(item for item in self._state.snapshots
                          if item.ref.display_id != mapping.ref.display_id) + (mapping,)
        receipt = DisplayMappingRequestReceipt(
            request.idempotency_key, request.request_id, request.source_owner,
            request.source_generation, request.request_sequence, request.fingerprint,
            status, reason, mapping,
        )
        receipts = (self._state.receipts + (receipt,))[-self._state.limits.max_receipts:]
        cursors = tuple(item for item in self._state.request_cursors
                        if item.source_owner != request.source_owner)
        cursors += (DisplayMappingRequestCursor(request.source_owner, request.source_generation,
                                                request.request_sequence, request.source_revision),)
        self._state = replace(self._state, revision=revision, snapshots=snapshots,
                              receipts=receipts, request_cursors=cursors)
        return DisplayMappingUpdateResult(status, reason, mapping, revision)

    def _reject(self, reason: str) -> DisplayMappingUpdateResult:
        return DisplayMappingUpdateResult(DisplayMappingStatus.REJECTED, reason, None,
                                          self._state.revision)


__all__ = [
    "DisplayMappingDescriptor", "DisplayMappingError", "DisplayMappingLimits",
    "DisplayMappingOperation", "DisplayMappingProvider", "DisplayMappingProviderState",
    "DisplayMappingRequestCursor", "DisplayMappingRequestReceipt", "DisplayMappingRequestRef",
    "DisplayMappingSnapshot", "DisplayMappingStatus", "DisplayMappingUpdateResult",
    "DisplaySafeInsets", "display_mapping_fingerprint",
]
