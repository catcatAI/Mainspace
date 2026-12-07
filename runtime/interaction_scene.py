"""Bounded synthetic InteractionSceneOwner for exact Shell/display hit testing.

This module is a pure in-process reference. It does not call InputRouter,
SeatInputStateOwner, WindowManager, Shell, DisplayMappingProvider or the OS.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, replace
from enum import Enum
from hashlib import sha256
import math
from threading import RLock
from types import MappingProxyType
from typing import Mapping

from runtime.display_mapping import DisplayMappingSnapshot
from runtime.input_contracts import (
    CoordinateSpace,
    InputCancellationReasonV2,
    InputEventEnvelopeV2,
    InputKind,
    InputPhase,
    InputStreamCancellationV2,
    InputStreamRef,
    OwnerRevisionStamp,
    SeatRef,
)
from runtime.seat_input_state import SeatInputStateReceipt, SeatStateFence, StateStatus
from runtime.shell_composition import ShellCompositionSnapshot
from runtime.spatial_contracts import (
    AppRuntimeState,
    DisplayMappingRef,
    HitTestOutcome,
    HitTestResult,
    InteractionSceneSnapshot,
    InteractionTargetKind,
    InteractionTargetRef,
    LogicalRect,
    ShellCompositionTransactionRef,
    WindowLifecycle,
    WindowProjection,
    WindowVisibility,
)


class InteractionSceneError(ValueError):
    """Invalid synthetic interaction-scene value or transition."""


def _required(value: object, label: str) -> None:
    if not isinstance(value, str) or not value.strip() or len(value.encode("utf-8")) > 256:
        raise InteractionSceneError(f"{label} must be non-empty and within 256 bytes")


def _positive(value: int, label: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise InteractionSceneError(f"{label} must be a positive integer")


def _non_negative(value: int, label: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise InteractionSceneError(f"{label} must be a non-negative integer")


class SpatialModality(str, Enum):
    POINTER = "pointer"
    WHEEL = "wheel"
    TOUCH = "touch"


class SurfaceBand(str, Enum):
    APP_CONTENT = "app_content"
    SHELL_CHROME = "shell_chrome"
    SHELL_OVERLAY = "shell_overlay"
    OS_MODAL = "os_modal"
    OS_CRITICAL = "os_critical"


class InputDisposition(str, Enum):
    TARGET = "target"
    BLOCK = "block"
    PASSTHROUGH = "passthrough"


class SceneStatus(str, Enum):
    APPLIED = "applied"
    DUPLICATE = "duplicate"
    STALE = "stale"
    REJECTED = "rejected"
    BACKPRESSURE = "backpressure"


class CaptureGrantStatus(str, Enum):
    ISSUED = "issued"
    NOT_ELIGIBLE = "not_eligible"
    DUPLICATE = "duplicate"
    STALE = "stale"
    REJECTED = "rejected"
    BACKPRESSURE = "backpressure"


class TouchBindingStatus(str, Enum):
    BOUND = "bound"
    DUPLICATE = "duplicate"
    STALE = "stale"
    REJECTED = "rejected"
    BACKPRESSURE = "backpressure"


@dataclass(frozen=True, slots=True)
class SceneLimits:
    max_surfaces: int = 256
    max_windows_per_display: int = 64
    max_regions_per_surface: int = 16
    max_clips_per_surface: int = 16
    max_parent_refs: int = 32
    max_active_bindings: int = 256
    max_fences: int = 256
    max_target_identities: int = 256
    max_owner_identities: int = 32

    def __post_init__(self) -> None:
        caps = (
            ("max_surfaces", self.max_surfaces, 256),
            ("max_windows_per_display", self.max_windows_per_display, 64),
            ("max_regions_per_surface", self.max_regions_per_surface, 16),
            ("max_clips_per_surface", self.max_clips_per_surface, 16),
            ("max_parent_refs", self.max_parent_refs, 32),
            ("max_active_bindings", self.max_active_bindings, 256),
            ("max_fences", self.max_fences, 256),
            ("max_target_identities", self.max_target_identities, 256),
            ("max_owner_identities", self.max_owner_identities, 32),
        )
        for name, value, maximum in caps:
            _positive(value, name)
            if value > maximum:
                raise InteractionSceneError(f"{name} exceeds frozen hard capacity {maximum}")


@dataclass(frozen=True, slots=True)
class InteractionSurfaceDescriptor:
    target: InteractionTargetRef
    target_owner_generation: int
    target_owner_revision: int
    bounds: LogicalRect
    input_regions: tuple[LogicalRect, ...]
    clip_regions: tuple[LogicalRect, ...]
    band: SurfaceBand
    stack_order: int
    modalities: frozenset[SpatialModality]
    disposition: InputDisposition
    visible: bool = True
    parent: InteractionTargetRef | None = None
    capture_allowed: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.target, InteractionTargetRef):
            raise InteractionSceneError("surface target must be InteractionTargetRef")
        _positive(self.target_owner_generation, "target owner generation")
        _non_negative(self.target_owner_revision, "target owner revision")
        if not isinstance(self.bounds, LogicalRect):
            raise InteractionSceneError("surface bounds must be LogicalRect")
        if not isinstance(self.input_regions, tuple) or not self.input_regions:
            raise InteractionSceneError("surface requires a non-empty tuple of input regions")
        if len(self.input_regions) > 16 or any(not isinstance(r, LogicalRect) for r in self.input_regions):
            raise InteractionSceneError("surface input regions exceed capacity or contain invalid values")
        if not isinstance(self.clip_regions, tuple) or len(self.clip_regions) > 16:
            raise InteractionSceneError("surface clip regions exceed capacity")
        if any(not isinstance(r, LogicalRect) for r in self.clip_regions):
            raise InteractionSceneError("surface clip regions must be LogicalRect values")
        if not isinstance(self.band, SurfaceBand) or not isinstance(self.disposition, InputDisposition):
            raise InteractionSceneError("surface band and disposition must be typed")
        if isinstance(self.stack_order, bool) or not isinstance(self.stack_order, int) or not 0 <= self.stack_order <= 2**31 - 1:
            raise InteractionSceneError("stack order must be a bounded non-negative integer")
        if not isinstance(self.modalities, frozenset) or not self.modalities:
            raise InteractionSceneError("surface modalities must be a non-empty frozenset")
        if any(not isinstance(m, SpatialModality) for m in self.modalities):
            raise InteractionSceneError("surface contains unsupported modality")
        if not isinstance(self.visible, bool) or not isinstance(self.capture_allowed, bool):
            raise InteractionSceneError("surface visibility/capture flags must be boolean")
        if self.parent is not None and not isinstance(self.parent, InteractionTargetRef):
            raise InteractionSceneError("surface parent must be InteractionTargetRef")
        if self.target.kind is InteractionTargetKind.WINDOW:
            if self.band is not SurfaceBand.APP_CONTENT or self.parent is not None:
                raise InteractionSceneError("window surfaces must be top-level APP_CONTENT")
        elif self.target.kind is InteractionTargetKind.SHELL_SURFACE:
            if self.band is SurfaceBand.APP_CONTENT or self.parent is not None:
                raise InteractionSceneError("Shell surfaces require an OS/Shell band and no parent")
        elif self.target.kind is InteractionTargetKind.COMPOSER_REGION:
            if self.parent is None:
                raise InteractionSceneError("Composer regions require an exact parent")
        else:
            raise InteractionSceneError("unsupported interaction target kind")
        if self.capture_allowed and (
            self.disposition is not InputDisposition.TARGET
            or SpatialModality.POINTER not in self.modalities
        ):
            raise InteractionSceneError("capture eligibility requires a pointer TARGET surface")
        if self.band is SurfaceBand.OS_CRITICAL and self.disposition is InputDisposition.PASSTHROUGH:
            raise InteractionSceneError("OS_CRITICAL surfaces cannot pass input through to lower surfaces")


@dataclass(frozen=True, slots=True)
class InteractionInputScope:
    owner_id: str
    owner_generation: int
    scope_id: str
    scope_generation: int
    revision: int
    blocks_background: bool
    allowed_targets_by_modality: tuple[
        tuple[SpatialModality, tuple[InteractionTargetRef, ...]], ...
    ] = ()
    preempt_target: InteractionTargetRef | None = None

    def __post_init__(self) -> None:
        _required(self.owner_id, "input-scope owner")
        _positive(self.owner_generation, "input-scope owner generation")
        _required(self.scope_id, "input-scope id")
        _positive(self.scope_generation, "input-scope generation")
        _positive(self.revision, "input-scope revision")
        if not isinstance(self.blocks_background, bool):
            raise InteractionSceneError("blocks_background must be boolean")
        if not isinstance(self.allowed_targets_by_modality, tuple):
            raise InteractionSceneError("allowed targets must be an immutable tuple")
        seen: set[SpatialModality] = set()
        for item in self.allowed_targets_by_modality:
            if not isinstance(item, tuple) or len(item) != 2:
                raise InteractionSceneError("invalid modality allowlist entry")
            modality, targets = item
            if not isinstance(modality, SpatialModality) or modality in seen:
                raise InteractionSceneError("duplicate or invalid modality allowlist")
            if not isinstance(targets, tuple) or any(not isinstance(t, InteractionTargetRef) for t in targets):
                raise InteractionSceneError("modality allowlist targets must be immutable typed tuples")
            if len(set(targets)) != len(targets):
                raise InteractionSceneError("duplicate target in modality allowlist")
            seen.add(modality)
        modality_order = {
            SpatialModality.POINTER: 0,
            SpatialModality.WHEEL: 1,
            SpatialModality.TOUCH: 2,
        }
        canonical_allowlists = tuple(
            (modality, tuple(sorted(targets, key=_canonical_target_key)))
            for modality, targets in sorted(
                self.allowed_targets_by_modality,
                key=lambda item: modality_order[item[0]],
            )
        )
        object.__setattr__(self, "allowed_targets_by_modality", canonical_allowlists)
        if self.preempt_target is not None and not isinstance(self.preempt_target, InteractionTargetRef):
            raise InteractionSceneError("preemption target must be InteractionTargetRef")
        if sum(len(targets) for _, targets in self.allowed_targets_by_modality) > 256 * 3:
            raise InteractionSceneError("spatial modal target allowlist capacity exceeded")
        if self.blocks_background:
            if seen != set(SpatialModality):
                raise InteractionSceneError("blocking modal scope requires explicit allowlists for POINTER/WHEEL/TOUCH")
            if self.preempt_target is None:
                raise InteractionSceneError("blocking modal scope requires a preemption target")
            for _, targets in self.allowed_targets_by_modality:
                if not targets or self.preempt_target not in targets:
                    raise InteractionSceneError("modal preemption target must be allowed for every spatial modality")
        elif self.preempt_target is not None:
            raise InteractionSceneError("preemption target requires blocks_background")

    def allowed_for(self, modality: SpatialModality) -> tuple[InteractionTargetRef, ...] | None:
        for item_modality, targets in self.allowed_targets_by_modality:
            if item_modality is modality:
                return targets
        return None

    def allows(self, target: InteractionTargetRef, modality: SpatialModality) -> bool:
        allowed = self.allowed_for(modality)
        if allowed is None:
            return not self.blocks_background
        return target in allowed


@dataclass(frozen=True, slots=True)
class InteractionSurfaceCatalogSnapshot:
    owner_id: str
    owner_generation: int
    shell_transaction: ShellCompositionTransactionRef
    surface_catalog_revision: int
    composition_policy_revision: int
    descriptors: tuple[InteractionSurfaceDescriptor, ...]
    input_scope: InteractionInputScope

    def __post_init__(self) -> None:
        _required(self.owner_id, "surface catalog owner")
        _positive(self.owner_generation, "surface catalog owner generation")
        _positive(self.surface_catalog_revision, "surface catalog revision")
        _positive(self.composition_policy_revision, "composition policy revision")
        if not isinstance(self.shell_transaction, ShellCompositionTransactionRef):
            raise InteractionSceneError("surface catalog requires exact ShellCompositionTransactionRef")
        if (self.shell_transaction.shell_owner, self.shell_transaction.shell_owner_generation) != (
            self.owner_id, self.owner_generation
        ):
            raise InteractionSceneError("surface catalog transaction owner mismatch")
        if (self.shell_transaction.surface_catalog_revision, self.shell_transaction.composition_policy_revision) != (
            self.surface_catalog_revision, self.composition_policy_revision
        ):
            raise InteractionSceneError("surface catalog revisions differ from transaction")
        if not isinstance(self.descriptors, tuple) or any(
            not isinstance(d, InteractionSurfaceDescriptor) for d in self.descriptors
        ):
            raise InteractionSceneError("surface catalog descriptors must be an immutable typed tuple")
        if not isinstance(self.input_scope, InteractionInputScope):
            raise InteractionSceneError("surface catalog requires InteractionInputScope")
        if (self.input_scope.owner_id, self.input_scope.owner_generation) != (
            self.owner_id, self.owner_generation
        ):
            raise InteractionSceneError("input scope owner differs from surface catalog owner")


@dataclass(frozen=True, slots=True)
class InteractionSceneReceipt:
    status: SceneStatus
    revision: int
    fence_generation: int
    reason: str


@dataclass(frozen=True, slots=True)
class InteractionCaptureGrant:
    grant_id: str
    stream: InputStreamRef
    pointer_id: str
    seat: SeatRef
    target: InteractionTargetRef
    target_owner_generation: int
    target_owner_revision: int
    display_mapping: DisplayMappingRef
    shell_scope_id: str
    shell_scope_generation: int
    scene: InteractionSceneSnapshot
    last_sequence: int

    def __post_init__(self) -> None:
        if not isinstance(self.stream, InputStreamRef) or not isinstance(self.seat, SeatRef):
            raise InteractionSceneError("capture grant requires exact stream and seat")
        _required(self.pointer_id, "capture pointer id")
        if self.stream.device.seat_id != self.seat.seat_id:
            raise InteractionSceneError("capture grant stream belongs to another seat")
        if not isinstance(self.target, InteractionTargetRef) or not isinstance(self.scene, InteractionSceneSnapshot):
            raise InteractionSceneError("capture grant target/scene must be typed")
        _positive(self.target_owner_generation, "capture target owner generation")
        _non_negative(self.target_owner_revision, "capture target owner revision")
        _positive(self.shell_scope_generation, "capture Shell scope generation")
        _positive(self.last_sequence, "capture last sequence")


@dataclass(frozen=True, slots=True)
class CaptureGrantReceipt:
    status: CaptureGrantStatus
    grant: InteractionCaptureGrant | None
    revision: int
    reason: str


@dataclass(frozen=True, slots=True)
class InteractionContactBinding:
    stream: InputStreamRef
    seat: SeatRef
    target: InteractionTargetRef
    target_owner_generation: int
    target_owner_revision: int
    display_mapping: DisplayMappingRef
    shell_scope_id: str
    shell_scope_generation: int
    scene: InteractionSceneSnapshot
    last_sequence: int

    def __post_init__(self) -> None:
        if not isinstance(self.stream, InputStreamRef) or not isinstance(self.seat, SeatRef):
            raise InteractionSceneError("touch binding requires exact stream and seat")
        if self.stream.device.seat_id != self.seat.seat_id:
            raise InteractionSceneError("touch stream belongs to another seat")
        if not isinstance(self.target, InteractionTargetRef) or not isinstance(self.scene, InteractionSceneSnapshot):
            raise InteractionSceneError("touch binding target/scene must be typed")
        _positive(self.target_owner_generation, "touch target owner generation")
        _non_negative(self.target_owner_revision, "touch target owner revision")
        _positive(self.shell_scope_generation, "touch Shell scope generation")
        _positive(self.last_sequence, "touch last sequence")


@dataclass(frozen=True, slots=True)
class TouchBindingReceipt:
    status: TouchBindingStatus
    binding: InteractionContactBinding | None
    revision: int
    reason: str


@dataclass(frozen=True, slots=True)
class PointerCaptureGrantCandidate:
    """Immutable, non-authoritative proposal; commit always revalidates it."""
    owner_id: str
    owner_generation: int
    scene_revision: int
    envelope: InputEventEnvelopeV2
    state_receipt: SeatInputStateReceipt
    hit_result: HitTestResult
    grant: InteractionCaptureGrant


@dataclass(frozen=True, slots=True)
class TouchBindingCandidate:
    """Immutable, non-authoritative proposal; commit always revalidates it."""
    owner_id: str
    owner_generation: int
    scene_revision: int
    envelope: InputEventEnvelopeV2
    state_receipt: SeatInputStateReceipt
    hit_result: HitTestResult
    binding: InteractionContactBinding


@dataclass(frozen=True, slots=True)
class InteractionSceneFence:
    fence_generation: int
    target: InteractionTargetRef
    cancellation: InputStreamCancellationV2
    scene_revision: int

    def __post_init__(self) -> None:
        _positive(self.fence_generation, "scene fence generation")
        if not isinstance(self.target, InteractionTargetRef) or not isinstance(self.cancellation, InputStreamCancellationV2):
            raise InteractionSceneError("scene fence requires typed target/cancellation")
        _non_negative(self.scene_revision, "scene fence scene revision")
        if self.cancellation.ingress_sequence < 1:
            raise InteractionSceneError("scene fence ingress sequence must be positive")


@dataclass(frozen=True, slots=True)
class _SceneCandidate:
    shell: ShellCompositionSnapshot
    mapping: DisplayMappingSnapshot
    catalog: InteractionSurfaceCatalogSnapshot
    descriptors: tuple[InteractionSurfaceDescriptor, ...]
    by_identity: Mapping[tuple[str, str, InteractionTargetKind], InteractionSurfaceDescriptor]
    fingerprint: str
    display_id: str


def _target_identity(target: InteractionTargetRef) -> tuple[str, str, InteractionTargetKind]:
    return target.owner_id, target.target_id, target.kind


def _rect_contains(outer: LogicalRect, inner: LogicalRect) -> bool:
    return (
        outer.mapping == inner.mapping
        and outer.space_id == inner.space_id
        and inner.x >= outer.x
        and inner.y >= outer.y
        and inner.x + inner.width <= outer.x + outer.width
        and inner.y + inner.height <= outer.y + outer.height
    )


def _point_in_rect(rect: LogicalRect, x: float, y: float) -> bool:
    return rect.x <= x < rect.x + rect.width and rect.y <= y < rect.y + rect.height


def _canonical_target_key(target: InteractionTargetRef) -> tuple[str, str, str, int]:
    return target.owner_id, target.target_id, target.kind.value, target.generation


def _stream_order_key(stream: InputStreamRef) -> tuple[str, str, int, str, int, str, str, int]:
    device = stream.device
    provider = device.provider
    return (
        provider.owner_id, provider.provider_id, provider.generation,
        device.device_id, device.generation, device.seat_id,
        stream.stream_id, stream.generation,
    )


def _canonical_descriptor_key(d: InteractionSurfaceDescriptor) -> tuple[str, str, str, int]:
    return _canonical_target_key(d.target)


def _build_candidate(
    shell: ShellCompositionSnapshot,
    mapping: DisplayMappingSnapshot,
    catalog: InteractionSurfaceCatalogSnapshot,
    limits: SceneLimits,
) -> _SceneCandidate:
    if not isinstance(shell, ShellCompositionSnapshot):
        raise InteractionSceneError("exact ShellCompositionSnapshot required")
    if not isinstance(mapping, DisplayMappingSnapshot):
        raise InteractionSceneError("exact DisplayMappingSnapshot required")
    if not isinstance(catalog, InteractionSurfaceCatalogSnapshot):
        raise InteractionSceneError("trusted InteractionSurfaceCatalogSnapshot required")
    tx = shell.latest_transaction
    if tx.shell_owner == tx.window_owner:
        raise InteractionSceneError("Shell and WindowManager must have distinct owner identities")
    if not mapping.available:
        raise InteractionSceneError("display mapping is unavailable")
    if tx.display_mapping != mapping.ref:
        raise InteractionSceneError("Shell transaction and DisplayMappingRef differ")
    if (tx.display_mapping_owner_generation, tx.display_mapping_revision) != (
        mapping.owner_generation, mapping.revision
    ):
        raise InteractionSceneError("Shell transaction and DisplayMapping owner stamp differ")
    if (catalog.owner_id, catalog.owner_generation) != (tx.shell_owner, tx.shell_owner_generation):
        raise InteractionSceneError("surface catalog is not owned by the exact Shell generation")
    if catalog.shell_transaction != tx:
        raise InteractionSceneError("surface catalog is bound to another Shell transaction")
    if (catalog.surface_catalog_revision, catalog.composition_policy_revision) != (
        tx.surface_catalog_revision, tx.composition_policy_revision
    ):
        raise InteractionSceneError("surface catalog/policy revision differs from Shell transaction")
    if (shell.focus_scope.owner_id, shell.focus_scope.owner_generation) != (
        tx.shell_owner, tx.shell_owner_generation
    ):
        raise InteractionSceneError("Shell FocusScope owner differs from transaction")
    if mapping.viewport.mapping != mapping.ref or mapping.viewport.space_id != mapping.descriptor.space_id:
        raise InteractionSceneError("DisplayMapping viewport/space binding is inconsistent")

    displays = [d for d in shell.displays if d.mapping == mapping.ref]
    if len(displays) != 1:
        raise InteractionSceneError("Shell snapshot must contain exactly one matching display projection")
    display = displays[0]
    if (
        display.mapping_owner_generation != mapping.owner_generation
        or display.mapping_revision != mapping.revision
        or display.window_owner != tx.window_owner
        or display.window_owner_generation != tx.window_owner_generation
        or display.source_revision != tx.source_revision
        or display.surface_catalog_revision != tx.surface_catalog_revision
        or display.composition_policy_revision != tx.composition_policy_revision
    ):
        raise InteractionSceneError("Shell display projection provenance differs from transaction")
    if len(display.projections) > limits.max_windows_per_display:
        raise InteractionSceneError("window projection capacity exceeded")
    if len(catalog.descriptors) > limits.max_surfaces:
        raise InteractionSceneError("interaction surface capacity exceeded")
    if sum(len(targets) for _, targets in catalog.input_scope.allowed_targets_by_modality) > limits.max_surfaces * 3:
        raise InteractionSceneError("spatial modal allowlist capacity exceeded")
    _positive(shell.composition_revision, "Shell composition revision")

    projections: dict[tuple[str, str, InteractionTargetKind], WindowProjection] = {}
    eligible: set[tuple[str, str, InteractionTargetKind]] = set()
    for projection in display.projections:
        if not isinstance(projection, WindowProjection):
            raise InteractionSceneError("Shell display contains an invalid WindowProjection")
        if (
            projection.shell_owner != tx.shell_owner
            or projection.target.owner_id != tx.window_owner
            or projection.window_owner != tx.window_owner
            or projection.window_owner_generation != tx.window_owner_generation
            or projection.source_revision != tx.source_revision
            or projection.geometry.mapping != mapping.ref
            or projection.geometry.space_id != mapping.descriptor.space_id
        ):
            raise InteractionSceneError("WindowProjection provenance/geometry differs from transaction")
        identity = (projection.target.owner_id, projection.target.window_id, InteractionTargetKind.WINDOW)
        if identity in projections:
            raise InteractionSceneError("duplicate WindowProjection identity")
        projections[identity] = projection
        should_be_eligible = bool(
            projection.lifecycle is WindowLifecycle.READY
            and projection.visibility is WindowVisibility.VISIBLE
            and projection.app_runtime_state is AppRuntimeState.RUNNING
            and tx.active_workspace is not None
            and projection.workspace == tx.active_workspace
        )
        if projection.composition_eligible != should_be_eligible:
            raise InteractionSceneError("WindowProjection composition eligibility disagrees with source facts")
        if should_be_eligible:
            eligible.add(identity)

    by_identity: Mapping[tuple[str, str, InteractionTargetKind], InteractionSurfaceDescriptor] = {}
    descriptors = tuple(sorted(catalog.descriptors, key=_canonical_descriptor_key))
    for descriptor in descriptors:
        if len(descriptor.input_regions) > limits.max_regions_per_surface:
            raise InteractionSceneError("surface input-region capacity exceeded")
        if len(descriptor.clip_regions) > limits.max_clips_per_surface:
            raise InteractionSceneError("surface clip-region capacity exceeded")
        identity = _target_identity(descriptor.target)
        if identity in by_identity:
            raise InteractionSceneError("duplicate interaction target identity")
        by_identity[identity] = descriptor
        if descriptor.bounds.mapping != mapping.ref or descriptor.bounds.space_id != mapping.descriptor.space_id:
            raise InteractionSceneError("surface bounds use another mapping/coordinate space")
        if any(
            r.mapping != mapping.ref or r.space_id != mapping.descriptor.space_id
            for r in (*descriptor.input_regions, *descriptor.clip_regions)
        ):
            raise InteractionSceneError("input/clip region uses another mapping/coordinate space")
        if any(not _rect_contains(descriptor.bounds, region) for region in descriptor.input_regions):
            raise InteractionSceneError("input region must be contained by surface bounds")
        if descriptor.target.generation < 1:
            raise InteractionSceneError("target object generation must be positive")

        if descriptor.target.kind is InteractionTargetKind.WINDOW:
            projection = projections.get(identity)
            if projection is None or identity not in eligible:
                raise InteractionSceneError("window descriptor has no eligible exact WindowProjection")
            if (
                descriptor.target.generation != projection.target.generation
                or descriptor.target.owner_id != projection.target.owner_id
                or descriptor.target.target_id != projection.target.window_id
                or descriptor.target_owner_generation != projection.window_owner_generation
                or descriptor.target_owner_revision != projection.source_revision
                or descriptor.bounds != projection.geometry
                or descriptor.band is not SurfaceBand.APP_CONTENT
                or descriptor.parent is not None
            ):
                raise InteractionSceneError("window descriptor differs from exact WindowProjection")
        elif descriptor.target.kind is InteractionTargetKind.SHELL_SURFACE:
            if (
                descriptor.target.owner_id != tx.shell_owner
                or descriptor.target_owner_generation != tx.shell_owner_generation
                or descriptor.target_owner_revision != shell.composition_revision
                or descriptor.band is SurfaceBand.APP_CONTENT
                or descriptor.parent is not None
            ):
                raise InteractionSceneError("Shell surface descriptor owner/band/revision mismatch")
        elif descriptor.target.kind is InteractionTargetKind.COMPOSER_REGION:
            if (
                descriptor.target.owner_id != tx.shell_owner
                or descriptor.target_owner_generation != tx.shell_owner_generation
                or descriptor.target_owner_revision != shell.composition_revision
                or descriptor.parent is None
            ):
                raise InteractionSceneError("Composer region must be owned by exact Shell generation")
        else:
            raise InteractionSceneError("unsupported interaction target kind")

    for identity in eligible:
        if identity not in by_identity:
            raise InteractionSceneError("eligible WindowProjection has no trusted interaction descriptor")
    for identity in by_identity:
        if identity[2] is InteractionTargetKind.WINDOW and identity not in eligible:
            raise InteractionSceneError("ineligible WindowProjection has an active interaction descriptor")

    parent_count = 0
    for descriptor in descriptors:
        if descriptor.parent is None:
            continue
        parent_count += 1
        if parent_count > limits.max_parent_refs:
            raise InteractionSceneError("Composer parent-reference capacity exceeded")
        parent = by_identity.get(_target_identity(descriptor.parent))
        if (
            descriptor.target.kind is not InteractionTargetKind.COMPOSER_REGION
            or parent is None
            or parent.target != descriptor.parent
            or parent.target.kind not in {InteractionTargetKind.WINDOW, InteractionTargetKind.SHELL_SURFACE}
            or descriptor.band is not parent.band
            or not _rect_contains(parent.bounds, descriptor.bounds)
            or (descriptor.visible and not parent.visible)
        ):
            raise InteractionSceneError("Composer region parent/clip relationship is invalid")

    scope = catalog.input_scope
    for modality, allowed in scope.allowed_targets_by_modality:
        for target in allowed:
            descriptor = by_identity.get(_target_identity(target))
            if descriptor is None or descriptor.target != target:
                raise InteractionSceneError("spatial modal allowlist references a missing/stale target")
    if scope.blocks_background:
        for modality in SpatialModality:
            allowed = set(scope.allowed_for(modality) or ())
            for descriptor in descriptors:
                if (
                    descriptor.visible
                    and descriptor.band in {SurfaceBand.OS_MODAL, SurfaceBand.OS_CRITICAL}
                    and modality in descriptor.modalities
                    and descriptor.target not in allowed
                ):
                    raise InteractionSceneError(
                        "blocking modal scope must retain every visible OS_MODAL/OS_CRITICAL surface"
                    )
    if scope.preempt_target is not None:
        preempt = by_identity.get(_target_identity(scope.preempt_target))
        if (
            preempt is None
            or preempt.target != scope.preempt_target
            or preempt.target.kind is not InteractionTargetKind.SHELL_SURFACE
            or preempt.band not in {SurfaceBand.OS_MODAL, SurfaceBand.OS_CRITICAL}
            or not preempt.visible
            or preempt.disposition is not InputDisposition.TARGET
        ):
            raise InteractionSceneError("spatial preemption target is not an eligible OS modal Shell surface")

    fingerprint = sha256(repr((
        shell, mapping, catalog.owner_id, catalog.owner_generation,
        catalog.shell_transaction, catalog.surface_catalog_revision,
        catalog.composition_policy_revision, descriptors, catalog.input_scope,
    )).encode("utf-8")).hexdigest()
    return _SceneCandidate(shell, mapping, catalog, descriptors, MappingProxyType(by_identity),
                            fingerprint, mapping.descriptor.display_id)


class InteractionSceneOwner:
    """Single-display, bounded, immutable-snapshot interaction scene reference owner."""

    def __init__(
        self,
        *,
        owner_id: str,
        generation: int,
        limits: SceneLimits = SceneLimits(),
    ):
        _required(owner_id, "interaction scene owner")
        _positive(generation, "interaction scene generation")
        if not isinstance(limits, SceneLimits):
            raise InteractionSceneError("limits must be SceneLimits")
        self.owner_id = owner_id
        self.generation = generation
        self.limits = limits
        self._lock = RLock()
        self._closed = False
        self._revision = 0
        self._policy_revision = 1
        self._scene: InteractionSceneSnapshot | None = None
        self._candidate: _SceneCandidate | None = None
        self._pointer_grants: dict[InputStreamRef, InteractionCaptureGrant] = {}
        self._touch_bindings: dict[InputStreamRef, InteractionContactBinding] = {}
        self._fences: OrderedDict[int, InteractionSceneFence] = OrderedDict()
        self._fence_generation = 0
        self._read_fence_highwater = 0
        self._acked_fence_generation = 0
        self._target_generation_highwater: dict[tuple[str, int, str, InteractionTargetKind], int] = {}
        self._target_owner_generation_highwater: dict[str, int] = {}
        self._target_owner_revision_highwater: dict[tuple[str, int], int] = {}

    @property
    def revision(self) -> int:
        with self._lock:
            return self._revision

    @property
    def fence_generation(self) -> int:
        with self._lock:
            return self._fence_generation

    @property
    def acknowledged_fence_generation(self) -> int:
        with self._lock:
            return self._acked_fence_generation

    @property
    def fences(self) -> tuple[InteractionSceneFence, ...]:
        with self._lock:
            return tuple(self._fences.values())

    @property
    def capture_grants(self) -> tuple[InteractionCaptureGrant, ...]:
        with self._lock:
            return tuple(sorted(
                self._pointer_grants.values(), key=lambda grant: _stream_order_key(grant.stream)
            ))

    @property
    def touch_bindings(self) -> tuple[InteractionContactBinding, ...]:
        with self._lock:
            return tuple(sorted(
                self._touch_bindings.values(), key=lambda binding: _stream_order_key(binding.stream)
            ))

    def snapshot(self) -> InteractionSceneSnapshot | None:
        with self._lock:
            return self._scene

    def publish_scene(
        self,
        shell: ShellCompositionSnapshot,
        mapping: DisplayMappingSnapshot,
        catalog: InteractionSurfaceCatalogSnapshot,
    ) -> InteractionSceneReceipt:
        try:
            candidate = _build_candidate(shell, mapping, catalog, self.limits)
        except (InteractionSceneError, ValueError, TypeError) as exc:
            return self._receipt(SceneStatus.REJECTED, str(exc))
        with self._lock:
            if self._closed:
                return self._receipt(SceneStatus.REJECTED, "owner is shut down")
            old = self._candidate
            if old is not None:
                old_tx = old.shell.latest_transaction
                new_tx = candidate.shell.latest_transaction
                if candidate.fingerprint == old.fingerprint:
                    return self._receipt(SceneStatus.DUPLICATE, "exact scene publication replay")
                if new_tx.shell_owner != old_tx.shell_owner:
                    return self._receipt(SceneStatus.REJECTED, "Shell owner identity changed")
                if new_tx.shell_owner_generation < old_tx.shell_owner_generation:
                    return self._receipt(SceneStatus.STALE, "stale Shell owner generation")
                same_shell_generation = new_tx.shell_owner_generation == old_tx.shell_owner_generation
                if same_shell_generation and (
                    new_tx.transaction_sequence <= old_tx.transaction_sequence
                    or candidate.shell.composition_revision <= old.shell.composition_revision
                ):
                    return self._receipt(SceneStatus.STALE, "Shell transaction/composition revision did not advance")
                if candidate.display_id != old.display_id:
                    return self._receipt(SceneStatus.REJECTED, "owner instance is bound to one display identity")
                if candidate.mapping.ref.owner_id != old.mapping.ref.owner_id:
                    return self._receipt(SceneStatus.REJECTED, "DisplayMapping provider identity changed")
                if candidate.mapping.owner_generation < old.mapping.owner_generation:
                    return self._receipt(SceneStatus.STALE, "stale DisplayMapping owner generation")
                if (
                    candidate.mapping.owner_generation == old.mapping.owner_generation
                    and candidate.mapping.revision < old.mapping.revision
                ):
                    return self._receipt(SceneStatus.STALE, "stale DisplayMapping revision")
                if (
                    candidate.mapping.owner_generation == old.mapping.owner_generation
                    and candidate.mapping.revision == old.mapping.revision
                    and candidate.mapping != old.mapping
                ):
                    return self._receipt(SceneStatus.REJECTED, "DisplayMapping snapshot changed without a revision")
                old_scope = old.catalog.input_scope
                new_scope = candidate.catalog.input_scope
                if same_shell_generation and (
                    new_scope.scope_generation < old_scope.scope_generation
                    or new_scope.revision < old_scope.revision
                    or (new_scope.scope_id != old_scope.scope_id
                        and new_scope.scope_generation <= old_scope.scope_generation)
                ):
                    return self._receipt(SceneStatus.STALE, "spatial input-scope generation/revision regressed")
                if same_shell_generation and new_scope != old_scope and new_scope.revision == old_scope.revision:
                    return self._receipt(SceneStatus.REJECTED, "spatial input-scope content changed without a revision")
                old_focus = old.shell.focus_scope
                new_focus = candidate.shell.focus_scope
                if same_shell_generation and (
                    new_focus.scope_generation < old_focus.scope_generation
                    or new_focus.revision < old_focus.revision
                    or (new_focus.scope_id != old_focus.scope_id
                        and new_focus.scope_generation <= old_focus.scope_generation)
                ):
                    return self._receipt(SceneStatus.STALE, "Shell FocusScope generation/revision regressed")
                if same_shell_generation and new_focus != old_focus and new_focus.revision == old_focus.revision:
                    return self._receipt(SceneStatus.REJECTED, "Shell FocusScope content changed without a revision")
                if same_shell_generation and (
                    candidate.catalog.surface_catalog_revision < old.catalog.surface_catalog_revision
                    or candidate.catalog.composition_policy_revision < old.catalog.composition_policy_revision
                ):
                    return self._receipt(SceneStatus.STALE, "stale Shell catalog/policy revision")
                if (
                    candidate.mapping.owner_generation == old.mapping.owner_generation
                    and candidate.mapping.ref.generation < old.mapping.ref.generation
                ):
                    return self._receipt(SceneStatus.STALE, "DisplayMapping generation regressed")

            highwater_status = self._validate_highwaters_locked(candidate)
            if highwater_status is not None:
                return self._receipt(highwater_status[0], highwater_status[1])

            next_revision = self._revision + 1
            new_scene = InteractionSceneSnapshot(
                self.owner_id, self.generation, next_revision, self._policy_revision,
                candidate.shell.latest_transaction, candidate.mapping.ref,
            )
            invalid_pointer: list[tuple[InputStreamRef, InputCancellationReasonV2]] = []
            invalid_touch: list[tuple[InputStreamRef, InputCancellationReasonV2]] = []
            if old is not None:
                mapping_changed = (
                    candidate.mapping.ref != old.mapping.ref
                    or candidate.mapping.owner_generation != old.mapping.owner_generation
                    or candidate.mapping.revision != old.mapping.revision
                )
                shell_generation_changed = (
                    candidate.shell.latest_transaction.shell_owner_generation
                    != old.shell.latest_transaction.shell_owner_generation
                )
                focus_scope_changed = (
                    candidate.shell.focus_scope.scope_id != old.shell.focus_scope.scope_id
                    or candidate.shell.focus_scope.scope_generation != old.shell.focus_scope.scope_generation
                )
                for stream, binding in sorted(
                    self._touch_bindings.items(), key=lambda item: _stream_order_key(item[0])
                ):
                    reason = (
                        InputCancellationReasonV2.MAPPING_CHANGED if mapping_changed
                        else InputCancellationReasonV2.OWNER_LOST if shell_generation_changed
                        else InputCancellationReasonV2.EXPLICIT
                    )
                    invalid_touch.append((stream, reason))
                for stream, grant in sorted(
                    self._pointer_grants.items(), key=lambda item: _stream_order_key(item[0])
                ):
                    new_descriptor = candidate.by_identity.get(_target_identity(grant.target))
                    modal_allowed = candidate.catalog.input_scope.allows(grant.target, SpatialModality.POINTER)
                    invalid_reason = None
                    if mapping_changed:
                        invalid_reason = InputCancellationReasonV2.MAPPING_CHANGED
                    elif shell_generation_changed:
                        invalid_reason = InputCancellationReasonV2.OWNER_LOST
                    elif focus_scope_changed:
                        invalid_reason = InputCancellationReasonV2.MODAL_PREEMPTION
                    elif new_descriptor is None or new_descriptor.target != grant.target:
                        invalid_reason = InputCancellationReasonV2.EXPLICIT
                    elif new_descriptor.target_owner_generation != grant.target_owner_generation:
                        invalid_reason = InputCancellationReasonV2.OWNER_LOST
                    elif not modal_allowed:
                        invalid_reason = InputCancellationReasonV2.MODAL_PREEMPTION
                    elif (
                        not new_descriptor.visible
                        or new_descriptor.disposition is not InputDisposition.TARGET
                        or not new_descriptor.capture_allowed
                    ):
                        invalid_reason = InputCancellationReasonV2.EXPLICIT
                    if invalid_reason is not None:
                        invalid_pointer.append((stream, invalid_reason))

            required_fences = len(invalid_pointer) + len(invalid_touch)
            if required_fences > self.limits.max_fences - len(self._fences):
                return self._receipt(SceneStatus.BACKPRESSURE, "fence ledger capacity")

            for stream, reason in invalid_pointer:
                grant = self._pointer_grants.pop(stream)
                self._append_fence_locked(grant.seat, stream, grant.target, reason,
                                          grant.last_sequence + 1, next_revision)
            for stream, reason in invalid_touch:
                binding = self._touch_bindings.pop(stream)
                self._append_fence_locked(binding.seat, stream, binding.target, reason,
                                          binding.last_sequence + 1, next_revision)

            self._record_highwaters_locked(candidate)
            self._scene = new_scene
            self._candidate = candidate
            self._revision = next_revision
            if old is not None:
                for stream, grant in tuple(self._pointer_grants.items()):
                    self._pointer_grants[stream] = replace(grant, scene=new_scene)
            return self._receipt(SceneStatus.APPLIED, "scene publication committed")

    def snapshot_for_display(self, display_id: str) -> InteractionSceneSnapshot | None:
        with self._lock:
            if self._candidate is None or self._candidate.display_id != display_id:
                return None
            return self._scene

    def surface_descriptor(
        self, scene: InteractionSceneSnapshot, target: InteractionTargetRef
    ) -> InteractionSurfaceDescriptor | None:
        if not isinstance(scene, InteractionSceneSnapshot) or not isinstance(target, InteractionTargetRef):
            raise InteractionSceneError("surface_descriptor requires exact scene and target references")
        with self._lock:
            if self._closed or self._candidate is None or self._scene != scene:
                return None
            descriptor = self._candidate.by_identity.get(_target_identity(target))
            if descriptor is None or descriptor.target != target:
                return None
            return descriptor

    def hit_test(
        self,
        scene: InteractionSceneSnapshot,
        mapping: DisplayMappingRef,
        x: float,
        y: float,
        modality: SpatialModality,
        coordinate_space: str,
    ) -> HitTestResult:
        if not isinstance(scene, InteractionSceneSnapshot):
            raise InteractionSceneError("hit_test requires exact InteractionSceneSnapshot")
        if not isinstance(mapping, DisplayMappingRef):
            raise InteractionSceneError("hit_test requires exact DisplayMappingRef")
        if not isinstance(modality, SpatialModality):
            raise InteractionSceneError("hit_test modality must be POINTER, WHEEL or TOUCH")
        with self._lock:
            candidate = self._candidate
            current = self._scene
            if self._closed or candidate is None or current != scene:
                return self._hit_result(scene, HitTestOutcome.STALE, None, scene.display_mapping,
                                        coordinate_space, x, y, modality.value, "stale_scene")
            if mapping != candidate.mapping.ref or mapping != scene.display_mapping:
                return self._hit_result(scene, HitTestOutcome.STALE, None, scene.display_mapping,
                                        coordinate_space, x, y, modality.value, "stale_display_mapping")
            if coordinate_space != CoordinateSpace.DISPLAY_LOGICAL.value:
                return self._hit_result(scene, HitTestOutcome.DEFERRED, None, scene.display_mapping,
                                        coordinate_space, x, y, modality.value,
                                        "normalized_coordinate_transform_undefined")
            if (
                isinstance(x, bool) or not isinstance(x, (int, float))
                or isinstance(y, bool) or not isinstance(y, (int, float))
                or not math.isfinite(x) or not math.isfinite(y)
                or abs(x) > 1_000_000_000 or abs(y) > 1_000_000_000
            ):
                return self._hit_result(scene, HitTestOutcome.DEFERRED, None, scene.display_mapping,
                                        coordinate_space, x if isinstance(x, (int, float)) else 0,
                                        y if isinstance(y, (int, float)) else 0,
                                        modality.value, "invalid_point")
            viewport = candidate.mapping.viewport
            if not _point_in_rect(viewport, x, y):
                return self._hit_result(scene, HitTestOutcome.NO_TARGET, None, scene.display_mapping,
                                        coordinate_space, x, y, modality.value, "outside_display_viewport")

            scope = candidate.catalog.input_scope
            eligible = [
                d for d in candidate.descriptors
                if d.visible
                and modality in d.modalities
                and (not scope.blocks_background and scope.allowed_for(modality) is None
                     or scope.allows(d.target, modality))
                and self._point_in_descriptor_locked(candidate, d, x, y)
            ]
            if not eligible:
                reason = "modal_background_blocked" if scope.blocks_background else "outside_input_regions"
                return self._hit_result(scene, HitTestOutcome.NO_TARGET, None, scene.display_mapping,
                                        coordinate_space, x, y, modality.value, reason)

            def root_for(descriptor: InteractionSurfaceDescriptor) -> InteractionSurfaceDescriptor:
                return candidate.by_identity.get(_target_identity(descriptor.parent)) if descriptor.parent else descriptor

            best_band = max(self._band_priority(d.band) for d in eligible)
            band_candidates = [d for d in eligible if self._band_priority(d.band) == best_band]
            best_stack = max(root_for(d).stack_order for d in band_candidates if root_for(d) is not None)
            top_candidates = [d for d in band_candidates
                              if root_for(d) is not None and root_for(d).stack_order == best_stack]
            top_roots = {_target_identity(root_for(d).target) for d in top_candidates}
            if len(top_roots) > 1:
                return self._hit_result(scene, HitTestOutcome.NO_TARGET, None, scene.display_mapping,
                                        coordinate_space, x, y, modality.value, "ambiguous_overlap")
            top_children = [d for d in top_candidates if d.parent is not None]
            if top_children:
                highest_child_order = max(d.stack_order for d in top_children)
                peers = [d for d in top_children if d.stack_order == highest_child_order]
                if len({_target_identity(d.target) for d in peers}) > 1:
                    return self._hit_result(scene, HitTestOutcome.NO_TARGET, None, scene.display_mapping,
                                            coordinate_space, x, y, modality.value, "ambiguous_composer_overlap")

            def sort_key(d: InteractionSurfaceDescriptor) -> tuple[int, int, int, int]:
                root = root_for(d)
                return (
                    self._band_priority(d.band),
                    root.stack_order if root else -1,
                    1 if d.parent is not None else 0,
                    d.stack_order if d.parent is not None else -1,
                )
            ordered = sorted(eligible, key=sort_key, reverse=True)
            for descriptor in ordered:
                if descriptor.disposition is InputDisposition.PASSTHROUGH:
                    continue
                if descriptor.disposition is InputDisposition.BLOCK:
                    return self._hit_result(scene, HitTestOutcome.NO_TARGET, None, scene.display_mapping,
                                            coordinate_space, x, y, modality.value, "blocked_by_surface")
                return self._hit_result(scene, HitTestOutcome.HIT, descriptor.target, scene.display_mapping,
                                        coordinate_space, x, y, modality.value, "surface_hit")
            return self._hit_result(scene, HitTestOutcome.NO_TARGET, None, scene.display_mapping,
                                    coordinate_space, x, y, modality.value, "all_surfaces_passthrough")

    def prepare_pointer_capture_grant(
        self,
        envelope: InputEventEnvelopeV2,
        state_receipt: SeatInputStateReceipt,
        hit_result: HitTestResult,
    ) -> PointerCaptureGrantCandidate | CaptureGrantReceipt:
        """Build a grant proposal without leaving a grant in owner state."""
        with self._lock:
            before = dict(self._pointer_grants)
            try:
                receipt = self.issue_pointer_capture_grant(envelope, state_receipt, hit_result)
            finally:
                self._pointer_grants.clear()
                self._pointer_grants.update(before)
            if receipt.status not in {CaptureGrantStatus.ISSUED, CaptureGrantStatus.DUPLICATE} or receipt.grant is None:
                return receipt
            if self._scene is None:
                return self._capture_receipt(CaptureGrantStatus.STALE, None, "no active scene")
            return PointerCaptureGrantCandidate(
                self.owner_id, self.generation, self._scene.revision,
                envelope, state_receipt, hit_result, receipt.grant,
            )

    def commit_pointer_capture_grant(
        self,
        envelope: InputEventEnvelopeV2,
        state_receipt: SeatInputStateReceipt,
        candidate: PointerCaptureGrantCandidate,
    ) -> CaptureGrantReceipt:
        """Revalidate and atomically publish an earlier prepared grant."""
        with self._lock:
            if not isinstance(candidate, PointerCaptureGrantCandidate):
                return self._capture_receipt(CaptureGrantStatus.REJECTED, None, "invalid grant candidate")
            if (candidate.owner_id, candidate.owner_generation, candidate.scene_revision) != (
                self.owner_id, self.generation, self._scene.revision if self._scene else -1
            ) or candidate.envelope != envelope or candidate.state_receipt != state_receipt:
                return self._capture_receipt(CaptureGrantStatus.STALE, None, "prepared grant context changed")
            receipt = self.issue_pointer_capture_grant(envelope, state_receipt, candidate.hit_result)
            if receipt.status is CaptureGrantStatus.ISSUED and receipt.grant != candidate.grant:
                self._pointer_grants.pop(candidate.grant.stream, None)
                return self._capture_receipt(CaptureGrantStatus.STALE, None, "prepared grant no longer matches current scene")
            return receipt

    def issue_pointer_capture_grant(
        self,
        envelope: InputEventEnvelopeV2,
        state_receipt: SeatInputStateReceipt,
        hit_result: HitTestResult,
    ) -> CaptureGrantReceipt:
        with self._lock:
            if self._closed or self._candidate is None or self._scene is None:
                return self._capture_receipt(CaptureGrantStatus.STALE, None, "no active scene")
            event = envelope.event if isinstance(envelope, InputEventEnvelopeV2) else None
            if event is None or event.kind is not InputKind.POINTER or event.phase is not InputPhase.BEGIN or event.stream is None:
                return self._capture_receipt(CaptureGrantStatus.REJECTED, None, "capture requires streamed POINTER BEGIN")
            if not self._envelope_matches_scene(envelope, self._scene, self._candidate.shell, self._candidate.mapping):
                return self._capture_receipt(CaptureGrantStatus.STALE, None, "event provenance does not match exact current scene")
            if not self._receipt_matches(envelope, state_receipt):
                return self._capture_receipt(CaptureGrantStatus.STALE, None, "SeatInputStateReceipt does not match exact event")
            expected_hit = self.hit_test(
                self._scene, self._candidate.mapping.ref, event.payload.x, event.payload.y,
                SpatialModality.POINTER, event.coordinate_space.value,
            )
            if (
                not self._hit_matches_event(self._scene, self._candidate.mapping.ref, event, hit_result, SpatialModality.POINTER)
                or expected_hit.outcome is not HitTestOutcome.HIT
                or expected_hit.target != hit_result.target
            ):
                return self._capture_receipt(CaptureGrantStatus.STALE, None, "hit result does not match exact pointer BEGIN")
            descriptor = self._candidate.by_identity.get(_target_identity(hit_result.target))
            if descriptor is None or not descriptor.capture_allowed:
                return self._capture_receipt(CaptureGrantStatus.NOT_ELIGIBLE, None, "surface does not permit pointer capture")
            if not self._candidate.catalog.input_scope.allows(descriptor.target, SpatialModality.POINTER):
                return self._capture_receipt(CaptureGrantStatus.NOT_ELIGIBLE, None, "spatial modal scope blocks target")
            stream = event.stream
            prior = self._pointer_grants.get(stream)
            if prior is not None:
                if prior.target == descriptor.target and prior.seat == envelope.seat:
                    return self._capture_receipt(CaptureGrantStatus.DUPLICATE, prior, "capture grant already issued")
                return self._capture_receipt(CaptureGrantStatus.REJECTED, None, "stream already bound to another target")
            if len(self._pointer_grants) + len(self._touch_bindings) >= self.limits.max_active_bindings:
                return self._capture_receipt(CaptureGrantStatus.BACKPRESSURE, None, "active binding capacity")
            focus = self._candidate.shell.focus_scope
            grant_id = sha256(repr((
                self.owner_id, self.generation, self._scene.revision, stream,
                descriptor.target, event.event_id, event.sequence,
            )).encode("utf-8")).hexdigest()
            grant = InteractionCaptureGrant(
                grant_id, stream, event.payload.pointer_id, envelope.seat, descriptor.target,
                descriptor.target_owner_generation, descriptor.target_owner_revision,
                self._candidate.mapping.ref, focus.scope_id, focus.scope_generation,
                self._scene, event.sequence,
            )
            self._pointer_grants[stream] = grant
            return self._capture_receipt(CaptureGrantStatus.ISSUED, grant, "pointer capture grant issued")

    def resolve_pointer_capture(
        self,
        envelope: InputEventEnvelopeV2,
        state_receipt: SeatInputStateReceipt,
    ) -> HitTestResult:
        with self._lock:
            if self._closed or self._candidate is None or self._scene is None:
                raise InteractionSceneError("no active scene for captured pointer")
            event = envelope.event if isinstance(envelope, InputEventEnvelopeV2) else None
            if event is None or event.kind is not InputKind.POINTER or event.phase not in {
                InputPhase.UPDATE, InputPhase.END, InputPhase.CANCEL
            } or event.stream is None:
                raise InteractionSceneError("captured pointer resolution requires exact streamed UPDATE/END/CANCEL")
            grant = self._pointer_grants.get(event.stream)
            if grant is None or grant.seat != envelope.seat:
                return self._hit_result(self._scene, HitTestOutcome.STALE, None,
                                        self._candidate.mapping.ref, event.coordinate_space.value,
                                        event.payload.x, event.payload.y, SpatialModality.POINTER.value,
                                        "missing_pointer_capture_grant")
            if event.coordinate_space is not CoordinateSpace.DISPLAY_LOGICAL:
                return self._hit_result(self._scene, HitTestOutcome.DEFERRED, None,
                                        self._candidate.mapping.ref, event.coordinate_space.value,
                                        event.payload.x, event.payload.y, SpatialModality.POINTER.value,
                                        "normalized_coordinate_transform_undefined")
            if not self._envelope_matches_scene(envelope, self._scene, self._candidate.shell, self._candidate.mapping):
                return self._hit_result(self._scene, HitTestOutcome.STALE, None,
                                        self._candidate.mapping.ref, event.coordinate_space.value,
                                        event.payload.x, event.payload.y, SpatialModality.POINTER.value,
                                        "event_provenance_scene_mismatch")
            if not self._receipt_matches(envelope, state_receipt) or event.sequence <= grant.last_sequence:
                return self._hit_result(self._scene, HitTestOutcome.STALE, None,
                                        self._candidate.mapping.ref, event.coordinate_space.value,
                                        event.payload.x, event.payload.y, SpatialModality.POINTER.value,
                                        "stale_pointer_capture_event")
            if event.payload.pointer_id != grant.pointer_id:
                return self._hit_result(self._scene, HitTestOutcome.STALE, None,
                                        self._candidate.mapping.ref, event.coordinate_space.value,
                                        event.payload.x, event.payload.y, SpatialModality.POINTER.value,
                                        "pointer_id_changed_within_capture")
            if event.mapping != grant.display_mapping or event.mapping != self._candidate.mapping.ref:
                return self._hit_result(self._scene, HitTestOutcome.STALE, None,
                                        self._candidate.mapping.ref, event.coordinate_space.value,
                                        event.payload.x, event.payload.y, SpatialModality.POINTER.value,
                                        "pointer_capture_mapping_changed")
            descriptor = self._candidate.by_identity.get(_target_identity(grant.target))
            if (
                descriptor is None or descriptor.target != grant.target
                or descriptor.target_owner_generation != grant.target_owner_generation
                or not descriptor.visible or not descriptor.capture_allowed
                or descriptor.disposition is not InputDisposition.TARGET
                or not self._candidate.catalog.input_scope.allows(grant.target, SpatialModality.POINTER)
            ):
                return self._hit_result(self._scene, HitTestOutcome.STALE, None,
                                        self._candidate.mapping.ref, event.coordinate_space.value,
                                        event.payload.x, event.payload.y, SpatialModality.POINTER.value,
                                        "pointer_capture_target_invalidated")
            result = self._hit_result(self._scene, HitTestOutcome.HIT, grant.target,
                                      self._candidate.mapping.ref, event.coordinate_space.value,
                                      event.payload.x, event.payload.y, SpatialModality.POINTER.value,
                                      "captured_stream_binding")
            if event.phase in {InputPhase.END, InputPhase.CANCEL}:
                self._pointer_grants.pop(event.stream, None)
            else:
                self._pointer_grants[event.stream] = replace(grant, scene=self._scene,
                                                              last_sequence=event.sequence)
            return result

    def preview_pointer_capture(
        self, envelope: InputEventEnvelopeV2, state_receipt: SeatInputStateReceipt
    ) -> HitTestResult:
        """Read-only preview. The legacy resolver runs under the same lock and its mutation is rolled back."""
        with self._lock:
            before = dict(self._pointer_grants)
            try:
                return self.resolve_pointer_capture(envelope, state_receipt)
            finally:
                self._pointer_grants.clear()
                self._pointer_grants.update(before)

    def commit_pointer_capture(
        self,
        envelope: InputEventEnvelopeV2,
        state_receipt: SeatInputStateReceipt,
        expected_grant: InteractionCaptureGrant,
    ) -> InteractionSceneReceipt:
        with self._lock:
            event = envelope.event if isinstance(envelope, InputEventEnvelopeV2) else None
            current = self._pointer_grants.get(event.stream) if event is not None and event.stream else None
            if current is None or current != expected_grant:
                return self._receipt(SceneStatus.STALE, "pointer capture changed after preview")
            preview = self.preview_pointer_capture(envelope, state_receipt)
            if preview.outcome is not HitTestOutcome.HIT or preview.target != expected_grant.target:
                return self._receipt(SceneStatus.STALE, "pointer capture preview is no longer valid")
            committed = self.resolve_pointer_capture(envelope, state_receipt)
            if committed != preview:
                return self._receipt(SceneStatus.STALE, "pointer capture changed during commit")
            return self._receipt(SceneStatus.APPLIED, "pointer capture event committed")

    def bind_touch_begin(
        self,
        envelope: InputEventEnvelopeV2,
        state_receipt: SeatInputStateReceipt,
        hit_result: HitTestResult,
    ) -> TouchBindingReceipt:
        with self._lock:
            if self._closed or self._candidate is None or self._scene is None:
                return self._touch_receipt(TouchBindingStatus.STALE, None, "no active scene")
            event = envelope.event if isinstance(envelope, InputEventEnvelopeV2) else None
            if event is None or event.kind is not InputKind.TOUCH or event.phase is not InputPhase.BEGIN or event.stream is None:
                return self._touch_receipt(TouchBindingStatus.REJECTED, None, "touch binding requires exact TOUCH BEGIN")
            if event.stream.stream_id != event.payload.contact_id:
                return self._touch_receipt(TouchBindingStatus.REJECTED, None, "contact ID and stream ID differ")
            if not self._envelope_matches_scene(envelope, self._scene, self._candidate.shell, self._candidate.mapping):
                return self._touch_receipt(TouchBindingStatus.STALE, None, "event provenance does not match exact current scene")
            if not self._receipt_matches(envelope, state_receipt):
                return self._touch_receipt(TouchBindingStatus.STALE, None, "SeatInputStateReceipt does not match exact touch BEGIN")
            expected_hit = self.hit_test(
                self._scene, self._candidate.mapping.ref, event.payload.x, event.payload.y,
                SpatialModality.TOUCH, event.coordinate_space.value,
            )
            if (
                not self._hit_matches_event(self._scene, self._candidate.mapping.ref, event, hit_result, SpatialModality.TOUCH)
                or expected_hit.outcome is not HitTestOutcome.HIT
                or expected_hit.target != hit_result.target
            ):
                return self._touch_receipt(TouchBindingStatus.STALE, None, "hit result does not match exact touch BEGIN")
            if event.stream in self._touch_bindings or event.stream in self._pointer_grants:
                return self._touch_receipt(TouchBindingStatus.DUPLICATE, None, "stream already has a spatial binding")
            descriptor = self._candidate.by_identity.get(_target_identity(hit_result.target))
            if descriptor is None or SpatialModality.TOUCH not in descriptor.modalities:
                return self._touch_receipt(TouchBindingStatus.REJECTED, None, "target does not accept touch")
            if len(self._pointer_grants) + len(self._touch_bindings) >= self.limits.max_active_bindings:
                return self._touch_receipt(TouchBindingStatus.BACKPRESSURE, None, "active binding capacity")
            focus = self._candidate.shell.focus_scope
            binding = InteractionContactBinding(
                event.stream, envelope.seat, descriptor.target,
                descriptor.target_owner_generation, descriptor.target_owner_revision,
                self._candidate.mapping.ref, focus.scope_id, focus.scope_generation,
                self._scene, event.sequence,
            )
            self._touch_bindings[event.stream] = binding
            return self._touch_receipt(TouchBindingStatus.BOUND, binding, "touch target bound")

    def prepare_touch_binding(
        self,
        envelope: InputEventEnvelopeV2,
        state_receipt: SeatInputStateReceipt,
        hit_result: HitTestResult,
    ) -> TouchBindingCandidate | TouchBindingReceipt:
        """Build a touch binding proposal without retaining it."""
        with self._lock:
            before = dict(self._touch_bindings)
            try:
                receipt = self.bind_touch_begin(envelope, state_receipt, hit_result)
            finally:
                self._touch_bindings.clear()
                self._touch_bindings.update(before)
            if receipt.status not in {TouchBindingStatus.BOUND, TouchBindingStatus.DUPLICATE} or receipt.binding is None:
                return receipt
            if self._scene is None:
                return self._touch_receipt(TouchBindingStatus.STALE, None, "no active scene")
            return TouchBindingCandidate(
                self.owner_id, self.generation, self._scene.revision,
                envelope, state_receipt, hit_result, receipt.binding,
            )

    def commit_touch_binding(
        self,
        envelope: InputEventEnvelopeV2,
        state_receipt: SeatInputStateReceipt,
        candidate: TouchBindingCandidate,
    ) -> TouchBindingReceipt:
        with self._lock:
            if not isinstance(candidate, TouchBindingCandidate):
                return self._touch_receipt(TouchBindingStatus.REJECTED, None, "invalid touch candidate")
            if (candidate.owner_id, candidate.owner_generation, candidate.scene_revision) != (
                self.owner_id, self.generation, self._scene.revision if self._scene else -1
            ) or candidate.envelope != envelope or candidate.state_receipt != state_receipt:
                return self._touch_receipt(TouchBindingStatus.STALE, None, "prepared touch context changed")
            receipt = self.bind_touch_begin(envelope, state_receipt, candidate.hit_result)
            if receipt.status is TouchBindingStatus.BOUND and receipt.binding != candidate.binding:
                self._touch_bindings.pop(candidate.binding.stream, None)
                return self._touch_receipt(TouchBindingStatus.STALE, None, "prepared touch binding no longer matches current scene")
            return receipt

    def preview_touch_binding(
        self, envelope: InputEventEnvelopeV2, state_receipt: SeatInputStateReceipt
    ) -> HitTestResult:
        """Read-only preview; sequence advancement and removal are rolled back."""
        with self._lock:
            before = dict(self._touch_bindings)
            try:
                return self.resolve_touch_binding(envelope, state_receipt)
            finally:
                self._touch_bindings.clear()
                self._touch_bindings.update(before)

    def commit_touch_binding_event(
        self,
        envelope: InputEventEnvelopeV2,
        state_receipt: SeatInputStateReceipt,
        expected_binding: InteractionContactBinding,
    ) -> InteractionSceneReceipt:
        with self._lock:
            event = envelope.event if isinstance(envelope, InputEventEnvelopeV2) else None
            current = self._touch_bindings.get(event.stream) if event is not None and event.stream else None
            if current is None or current != expected_binding:
                return self._receipt(SceneStatus.STALE, "touch binding changed after preview")
            preview = self.preview_touch_binding(envelope, state_receipt)
            if preview.outcome is not HitTestOutcome.HIT or preview.target != expected_binding.target:
                return self._receipt(SceneStatus.STALE, "touch binding preview is no longer valid")
            committed = self.resolve_touch_binding(envelope, state_receipt)
            if committed != preview:
                return self._receipt(SceneStatus.STALE, "touch binding changed during commit")
            return self._receipt(SceneStatus.APPLIED, "touch binding event committed")

    def resolve_touch_binding(
        self,
        envelope: InputEventEnvelopeV2,
        state_receipt: SeatInputStateReceipt,
    ) -> HitTestResult:
        with self._lock:
            if self._closed or self._candidate is None or self._scene is None:
                raise InteractionSceneError("no active scene for touch binding")
            event = envelope.event if isinstance(envelope, InputEventEnvelopeV2) else None
            if event is None or event.kind is not InputKind.TOUCH or event.phase not in {
                InputPhase.UPDATE, InputPhase.END, InputPhase.CANCEL
            } or event.stream is None:
                raise InteractionSceneError("touch resolution requires exact streamed UPDATE/END/CANCEL")
            if event.payload.contact_id != event.stream.stream_id:
                return self._hit_result(self._scene, HitTestOutcome.STALE, None,
                                        self._candidate.mapping.ref, event.coordinate_space.value,
                                        event.payload.x, event.payload.y, SpatialModality.TOUCH.value,
                                        "touch_contact_stream_mismatch")
            binding = self._touch_bindings.get(event.stream)
            if binding is None or binding.seat != envelope.seat:
                return self._hit_result(self._scene, HitTestOutcome.STALE, None,
                                        self._candidate.mapping.ref, event.coordinate_space.value,
                                        event.payload.x, event.payload.y, SpatialModality.TOUCH.value,
                                        "missing_touch_target_binding")
            if event.coordinate_space is not CoordinateSpace.DISPLAY_LOGICAL:
                return self._hit_result(self._scene, HitTestOutcome.DEFERRED, None,
                                        self._candidate.mapping.ref, event.coordinate_space.value,
                                        event.payload.x, event.payload.y, SpatialModality.TOUCH.value,
                                        "normalized_coordinate_transform_undefined")
            if not self._envelope_matches_scene(envelope, self._scene, self._candidate.shell, self._candidate.mapping):
                return self._hit_result(self._scene, HitTestOutcome.STALE, None,
                                        self._candidate.mapping.ref, event.coordinate_space.value,
                                        event.payload.x, event.payload.y, SpatialModality.TOUCH.value,
                                        "event_provenance_scene_mismatch")
            if not self._receipt_matches(envelope, state_receipt) or event.sequence <= binding.last_sequence:
                return self._hit_result(self._scene, HitTestOutcome.STALE, None,
                                        self._candidate.mapping.ref, event.coordinate_space.value,
                                        event.payload.x, event.payload.y, SpatialModality.TOUCH.value,
                                        "stale_touch_binding_event")
            if (
                binding.scene.shell_transaction != self._scene.shell_transaction
                or binding.display_mapping != self._candidate.mapping.ref
                or event.mapping != self._candidate.mapping.ref
            ):
                return self._hit_result(self._scene, HitTestOutcome.STALE, None,
                                        self._candidate.mapping.ref, event.coordinate_space.value,
                                        event.payload.x, event.payload.y, SpatialModality.TOUCH.value,
                                        "touch_scene_or_mapping_invalidated")
            descriptor = self._candidate.by_identity.get(_target_identity(binding.target))
            if descriptor is None or descriptor.target != binding.target:
                return self._hit_result(self._scene, HitTestOutcome.STALE, None,
                                        self._candidate.mapping.ref, event.coordinate_space.value,
                                        event.payload.x, event.payload.y, SpatialModality.TOUCH.value,
                                        "touch_target_invalidated")
            result = self._hit_result(self._scene, HitTestOutcome.HIT, binding.target,
                                      self._candidate.mapping.ref, event.coordinate_space.value,
                                      event.payload.x, event.payload.y, SpatialModality.TOUCH.value,
                                      "touch_contact_binding")
            if event.phase in {InputPhase.END, InputPhase.CANCEL}:
                self._touch_bindings.pop(event.stream, None)
            else:
                self._touch_bindings[event.stream] = replace(binding, scene=self._scene,
                                                              last_sequence=event.sequence)
            return result

    def apply_upstream_state_fence(self, fence: SeatStateFence) -> InteractionSceneReceipt:
        if not isinstance(fence, SeatStateFence):
            raise InteractionSceneError("upstream state fence must be SeatStateFence")
        with self._lock:
            if self._closed:
                return self._receipt(SceneStatus.REJECTED, "owner is shut down")
            stream = fence.stream
            grant = self._pointer_grants.get(stream)
            binding = self._touch_bindings.get(stream)
            if grant is None and binding is None:
                return self._receipt(SceneStatus.DUPLICATE, "no matching spatial binding")
            seat = grant.seat if grant is not None else binding.seat
            last_sequence = grant.last_sequence if grant is not None else binding.last_sequence
            if seat != fence.seat or fence.cancellation.stream != stream:
                return self._receipt(SceneStatus.STALE, "upstream fence identity mismatch")
            if fence.cancellation.ingress_sequence <= last_sequence:
                return self._receipt(SceneStatus.STALE, "upstream fence does not advance stream")
            self._pointer_grants.pop(stream, None)
            self._touch_bindings.pop(stream, None)
            return self._receipt(SceneStatus.APPLIED, "upstream state fence cleared exact spatial binding")

    def read_fences(
        self, *, after_generation: int = 0, limit: int | None = None
    ) -> tuple[InteractionSceneFence, ...]:
        _non_negative(after_generation, "fence cursor")
        if limit is None:
            limit = min(64, self.limits.max_fences)
        _positive(limit, "fence read limit")
        if limit > self.limits.max_fences:
            raise InteractionSceneError("fence read limit exceeds hard capacity")
        with self._lock:
            if after_generation < self._acked_fence_generation:
                raise InteractionSceneError("fence cursor precedes acknowledged high-water")
            if after_generation > self._read_fence_highwater:
                raise InteractionSceneError("fence cursor skips entries not yet delivered")
            batch = tuple(f for generation, f in self._fences.items()
                          if generation > after_generation)[:limit]
            if batch:
                self._read_fence_highwater = max(
                    self._read_fence_highwater, batch[-1].fence_generation
                )
            return batch

    def acknowledge_fences(self, through_generation: int) -> InteractionSceneReceipt:
        _non_negative(through_generation, "fence acknowledgement")
        with self._lock:
            if through_generation == self._acked_fence_generation:
                return self._receipt(SceneStatus.DUPLICATE, "fence acknowledgement already applied")
            if through_generation < self._acked_fence_generation:
                return self._receipt(SceneStatus.STALE, "fence acknowledgement regressed")
            if through_generation > self._read_fence_highwater:
                return self._receipt(SceneStatus.REJECTED, "fence acknowledgement exceeds delivered high-water")
            expected = list(range(self._acked_fence_generation + 1, through_generation + 1))
            if any(g not in self._fences for g in expected):
                return self._receipt(SceneStatus.REJECTED, "fence acknowledgement skips an unretained generation")
            for generation in expected:
                self._fences.pop(generation, None)
            self._acked_fence_generation = through_generation
            return self._receipt(SceneStatus.APPLIED, "contiguous fence prefix acknowledged")

    def invalidate_mapping(self, mapping: DisplayMappingRef) -> InteractionSceneReceipt:
        if not isinstance(mapping, DisplayMappingRef):
            raise InteractionSceneError("mapping invalidation requires exact DisplayMappingRef")
        with self._lock:
            if self._closed:
                return self._receipt(SceneStatus.DUPLICATE, "owner already retired")
            if self._candidate is None or self._candidate.mapping.ref != mapping:
                return self._receipt(SceneStatus.STALE, "mapping invalidation does not match current exact mapping")
            return self._retire_locked(
                InputCancellationReasonV2.MAPPING_CHANGED,
                "display mapping invalidated; owner retired with typed fences",
            )

    def shutdown(self) -> InteractionSceneReceipt:
        with self._lock:
            if self._closed:
                return self._receipt(SceneStatus.DUPLICATE, "owner already shut down")
            return self._retire_locked(
                InputCancellationReasonV2.SHUTDOWN,
                "owner shut down with typed stream fences",
            )

    def _retire_locked(
        self, reason: InputCancellationReasonV2, success_reason: str
    ) -> InteractionSceneReceipt:
        required = len(self._pointer_grants) + len(self._touch_bindings)
        if required > self.limits.max_fences - len(self._fences):
            return self._receipt(SceneStatus.BACKPRESSURE, "fence ledger capacity")
        next_revision = self._revision + 1
        for stream, grant in sorted(
            self._pointer_grants.items(), key=lambda item: _stream_order_key(item[0])
        ):
            self._append_fence_locked(grant.seat, stream, grant.target, reason,
                                      grant.last_sequence + 1, next_revision)
        for stream, binding in sorted(
            self._touch_bindings.items(), key=lambda item: _stream_order_key(item[0])
        ):
            self._append_fence_locked(binding.seat, stream, binding.target, reason,
                                      binding.last_sequence + 1, next_revision)
        self._pointer_grants.clear()
        self._touch_bindings.clear()
        self._scene = None
        self._candidate = None
        self._revision = next_revision
        self._closed = True
        return self._receipt(SceneStatus.APPLIED, success_reason)

    def _validate_highwaters_locked(
        self, candidate: _SceneCandidate
    ) -> tuple[SceneStatus, str] | None:
        owner_generations = dict(self._target_owner_generation_highwater)
        owner_revisions = dict(self._target_owner_revision_highwater)
        target_generations = dict(self._target_generation_highwater)
        owner_stamps = (
            (
                candidate.shell.latest_transaction.shell_owner,
                candidate.shell.latest_transaction.shell_owner_generation,
                candidate.shell.composition_revision,
            ),
            (
                candidate.shell.latest_transaction.window_owner,
                candidate.shell.latest_transaction.window_owner_generation,
                candidate.shell.latest_transaction.source_revision,
            ),
        )
        for owner_id, owner_generation, owner_revision in owner_stamps:
            high_owner = owner_generations.get(owner_id)
            if high_owner is not None and owner_generation < high_owner:
                return SceneStatus.STALE, "target owner generation regressed"
            if high_owner is None and len(owner_generations) >= self.limits.max_owner_identities:
                return SceneStatus.BACKPRESSURE, "target owner generation ledger capacity"
            owner_generations[owner_id] = max(owner_generation, high_owner or 0)
            owner_key = (owner_id, owner_generation)
            high_revision = owner_revisions.get(owner_key)
            if high_revision is not None and owner_revision < high_revision:
                return SceneStatus.STALE, "target owner revision regressed"
            if high_revision is None and len(owner_revisions) >= self.limits.max_owner_identities:
                return SceneStatus.BACKPRESSURE, "target owner revision ledger capacity"
            owner_revisions[owner_key] = max(owner_revision, high_revision or 0)

        for descriptor in candidate.descriptors:
            target_key = (
                descriptor.target.owner_id,
                descriptor.target_owner_generation,
                descriptor.target.target_id,
                descriptor.target.kind,
            )
            high_target = target_generations.get(target_key)
            active = None
            if self._candidate is not None:
                active = self._candidate.by_identity.get(_target_identity(descriptor.target))
            if high_target is not None:
                if descriptor.target.generation < high_target:
                    return SceneStatus.STALE, "target object generation regressed"
                if descriptor.target.generation == high_target and (
                    active is None or active.target != descriptor.target
                ):
                    return SceneStatus.STALE, "retired target object generation cannot be resurrected"
            elif len(target_generations) >= self.limits.max_target_identities:
                return SceneStatus.BACKPRESSURE, "target object generation ledger capacity"
            target_generations[target_key] = max(descriptor.target.generation, high_target or 0)
        return None

    def _record_highwaters_locked(self, candidate: _SceneCandidate) -> None:
        owner_stamps = (
            (
                candidate.shell.latest_transaction.shell_owner,
                candidate.shell.latest_transaction.shell_owner_generation,
                candidate.shell.composition_revision,
            ),
            (
                candidate.shell.latest_transaction.window_owner,
                candidate.shell.latest_transaction.window_owner_generation,
                candidate.shell.latest_transaction.source_revision,
            ),
        )
        for owner_id, owner_generation, owner_revision in owner_stamps:
            self._target_owner_generation_highwater[owner_id] = max(
                owner_generation, self._target_owner_generation_highwater.get(owner_id, 0)
            )
            owner_key = (owner_id, owner_generation)
            self._target_owner_revision_highwater[owner_key] = max(
                owner_revision, self._target_owner_revision_highwater.get(owner_key, 0)
            )
        for descriptor in candidate.descriptors:
            target_key = (
                descriptor.target.owner_id,
                descriptor.target_owner_generation,
                descriptor.target.target_id,
                descriptor.target.kind,
            )
            self._target_generation_highwater[target_key] = max(
                descriptor.target.generation, self._target_generation_highwater.get(target_key, 0)
            )

    def _point_in_descriptor_locked(
        self, candidate: _SceneCandidate, descriptor: InteractionSurfaceDescriptor, x: float, y: float
    ) -> bool:
        if not any(_point_in_rect(region, x, y) for region in descriptor.input_regions):
            return False
        if any(not _point_in_rect(clip, x, y) for clip in descriptor.clip_regions):
            return False
        if not _point_in_rect(candidate.mapping.viewport, x, y):
            return False
        if descriptor.parent is not None:
            parent = candidate.by_identity.get(_target_identity(descriptor.parent))
            if parent is None or not parent.visible or not _point_in_rect(parent.bounds, x, y):
                return False
            if any(not _point_in_rect(clip, x, y) for clip in parent.clip_regions):
                return False
        return True

    @staticmethod
    def _band_priority(band: SurfaceBand) -> int:
        return {
            SurfaceBand.APP_CONTENT: 1,
            SurfaceBand.SHELL_CHROME: 2,
            SurfaceBand.SHELL_OVERLAY: 3,
            SurfaceBand.OS_MODAL: 4,
            SurfaceBand.OS_CRITICAL: 5,
        }[band]

    def _append_fence_locked(
        self,
        seat,
        stream: InputStreamRef,
        target: InteractionTargetRef,
        reason: InputCancellationReasonV2,
        ingress_sequence: int,
        scene_revision: int,
    ) -> None:
        self._fence_generation += 1
        cancellation = InputStreamCancellationV2(
            stream, seat, reason, max(1, ingress_sequence)
        )
        self._fences[self._fence_generation] = InteractionSceneFence(
            self._fence_generation, target, cancellation, scene_revision
        )

    def _receipt(self, status: SceneStatus, reason: str) -> InteractionSceneReceipt:
        return InteractionSceneReceipt(status, self._revision, self._fence_generation, reason)

    def _capture_receipt(
        self, status: CaptureGrantStatus, grant: InteractionCaptureGrant | None, reason: str
    ) -> CaptureGrantReceipt:
        return CaptureGrantReceipt(status, grant, self._revision, reason)

    def _touch_receipt(
        self, status: TouchBindingStatus, binding: InteractionContactBinding | None, reason: str
    ) -> TouchBindingReceipt:
        return TouchBindingReceipt(status, binding, self._revision, reason)

    @staticmethod
    def _envelope_matches_scene(
        envelope: InputEventEnvelopeV2,
        scene: InteractionSceneSnapshot,
        shell: ShellCompositionSnapshot,
        mapping: DisplayMappingSnapshot,
    ) -> bool:
        if not isinstance(envelope, InputEventEnvelopeV2):
            return False
        provenance = envelope.provenance
        tx = scene.shell_transaction
        focus = shell.focus_scope
        return (
            provenance.shell_transaction == tx
            and provenance.shell_owner_id == tx.shell_owner
            and provenance.shell_generation == tx.shell_owner_generation
            and provenance.window_manager == OwnerRevisionStamp(
                tx.window_owner, tx.window_owner_generation, tx.source_revision
            )
            and provenance.focus_window_manager == provenance.window_manager
            and provenance.focus_scope == OwnerRevisionStamp(
                focus.owner_id, focus.owner_generation, focus.revision
            )
            and provenance.display_mapping == scene.display_mapping
            and provenance.display_owner_generation == tx.display_mapping_owner_generation
            and provenance.display_revision == tx.display_mapping_revision
            and provenance.display_source == OwnerRevisionStamp(
                mapping.source_owner, mapping.source_generation, mapping.source_revision
            )
            and provenance.interaction_scene == OwnerRevisionStamp(
                scene.owner_id, scene.owner_generation, scene.revision
            )
            and provenance.interaction_scene_transaction_sequence == tx.transaction_sequence
            and provenance.hit_test_policy_revision == scene.policy_revision
            and envelope.event.mapping == scene.display_mapping
        )

    @staticmethod
    def _receipt_matches(
        envelope: InputEventEnvelopeV2, receipt: SeatInputStateReceipt
    ) -> bool:
        if not isinstance(envelope, InputEventEnvelopeV2) or not isinstance(receipt, SeatInputStateReceipt):
            return False
        event = envelope.event
        return (
            receipt.status is StateStatus.APPLIED
            and receipt.device == event.device
            and receipt.seat == envelope.seat
            and receipt.event_id == event.event_id
            and receipt.sequence == event.sequence
        )

    @staticmethod
    def _hit_matches_event(
        scene: InteractionSceneSnapshot,
        mapping: DisplayMappingRef,
        event,
        hit: HitTestResult,
        modality: SpatialModality,
    ) -> bool:
        return (
            isinstance(hit, HitTestResult)
            and hit.outcome is HitTestOutcome.HIT
            and hit.scene == scene
            and hit.display_mapping == mapping
            and hit.coordinate_space == event.coordinate_space.value
            and hit.x == event.payload.x
            and hit.y == event.payload.y
            and hit.modality == modality.value
            and hit.target is not None
            and event.mapping == mapping
        )

    @staticmethod
    def _hit_result(
        scene: InteractionSceneSnapshot,
        outcome: HitTestOutcome,
        target: InteractionTargetRef | None,
        mapping: DisplayMappingRef,
        coordinate_space: str,
        x: float,
        y: float,
        modality: str,
        reason: str,
    ) -> HitTestResult:
        safe_x = x if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else 0.0
        safe_y = y if isinstance(y, (int, float)) and not isinstance(y, bool) and math.isfinite(y) else 0.0
        safe_space = coordinate_space if isinstance(coordinate_space, str) and coordinate_space else "none"
        return HitTestResult(scene, outcome, target, mapping, safe_space, safe_x, safe_y, modality, reason)
