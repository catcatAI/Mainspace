"""Neutral immutable visual-surface contracts (W4.15-A3.12.14).

This module owns no catalog state, revision allocation, lifecycle, I/O,
resource leases, callbacks, rendering, or hardware access.
"""
from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass
from enum import Enum
import hashlib
import json
import math
import unicodedata
from typing import TypeAlias

from runtime.accessibility_semantic_tree import SemanticSourceRef
from runtime.spatial_contracts import (
    AppInstanceRef,
    DisplayMappingRef,
    FocusScopeSnapshot,
    InteractionTargetKind,
    InteractionTargetRef,
    LogicalRect,
    ShellCompositionTransactionRef,
    WindowRef,
)


VISUAL_SURFACE_CONTRACT_VERSION = "visual-surface/1"
VISUAL_BAND_REGISTRY_VERSION = "visual-bands-v1"
_UINT32_MAX = (1 << 32) - 1
_UINT64_MAX = (1 << 64) - 1
_SHA256_HEX_LENGTH = 64


class VisualSurfaceContractError(ValueError):
    """Invalid immutable visual-surface contract value."""


def _identifier(value: object, label: str, max_bytes: int = 256) -> None:
    if not isinstance(value, str) or not value.strip():
        raise VisualSurfaceContractError(f"{label} must be a non-empty string")
    try:
        encoded = value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise VisualSurfaceContractError(f"{label} must be valid UTF-8") from exc
    if len(encoded) > max_bytes:
        raise VisualSurfaceContractError(f"{label} exceeds {max_bytes} UTF-8 bytes")
    if value != unicodedata.normalize("NFC", value):
        raise VisualSurfaceContractError(f"{label} must already be NFC-normalized")


def _uint(value: object, label: str, *, positive: bool = False, bits: int = 64) -> None:
    maximum = (1 << bits) - 1
    minimum = 1 if positive else 0
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        qualifier = "positive" if positive else "non-negative"
        raise VisualSurfaceContractError(f"{label} must be a {qualifier} uint{bits}")


def _sha256(value: object, label: str) -> None:
    if not isinstance(value, str) or len(value) != _SHA256_HEX_LENGTH:
        raise VisualSurfaceContractError(f"{label} must be a lowercase SHA-256 hex digest")
    if any(ch not in "0123456789abcdef" for ch in value):
        raise VisualSurfaceContractError(f"{label} must be a lowercase SHA-256 hex digest")


def _finite_positive(value: object, label: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise VisualSurfaceContractError(f"{label} must be finite and positive")


def _validate_rect(rect: LogicalRect, mapping: DisplayMappingRef, space_id: str, label: str) -> None:
    if not isinstance(rect, LogicalRect):
        raise VisualSurfaceContractError(f"{label} must be LogicalRect")
    if rect.mapping != mapping or rect.space_id != space_id:
        raise VisualSurfaceContractError(f"{label} mapping/coordinate-space mismatch")
    for name, value in (("x", rect.x), ("y", rect.y), ("width", rect.width), ("height", rect.height)):
        if value == 0 and math.copysign(1.0, float(value)) < 0:
            raise VisualSurfaceContractError(f"{label}.{name} cannot be negative zero")


def _canonical_value(value):
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return {
            item.name: _canonical_value(getattr(value, item.name))
            for item in fields(value)
        }
    if isinstance(value, tuple):
        return [_canonical_value(item) for item in value]
    if isinstance(value, (str, int, bool)) or value is None:
        return value
    if isinstance(value, float):
        if not math.isfinite(value) or (value == 0 and math.copysign(1.0, value) < 0):
            raise VisualSurfaceContractError("canonical floats must be finite and not negative zero")
        return {"$float_hex": value.hex()}
    raise VisualSurfaceContractError(f"unsupported canonical value type: {type(value).__name__}")


def canonical_fingerprint(value: object) -> str:
    """Return deterministic SHA-256 over typed field names and canonical values."""
    payload = {
        "contract": VISUAL_SURFACE_CONTRACT_VERSION,
        "value": _canonical_value(value),
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class VisualOwnerDomain(str, Enum):
    APP = "APP"
    SHELL = "SHELL"


class VisualSurfaceKind(str, Enum):
    BACKDROP = "BACKDROP"
    APP_WINDOW = "APP_WINDOW"
    APP_NONWINDOW = "APP_NONWINDOW"
    APP_POPUP = "APP_POPUP"
    SYSTEM_CHROME = "SYSTEM_CHROME"
    SYSTEM_STATUS = "SYSTEM_STATUS"
    SYSTEM_MODAL = "SYSTEM_MODAL"
    SYSTEM_RECOVERY = "SYSTEM_RECOVERY"
    SYSTEM_SECURITY = "SYSTEM_SECURITY"


class VisualBand(str, Enum):
    BACKDROP = "BACKDROP"
    APP_CONTENT = "APP_CONTENT"
    APP_FLOATING = "APP_FLOATING"
    SYSTEM_CHROME = "SYSTEM_CHROME"
    SYSTEM_MODAL = "SYSTEM_MODAL"
    SYSTEM_RECOVERY = "SYSTEM_RECOVERY"
    SYSTEM_SECURITY = "SYSTEM_SECURITY"


VISUAL_BAND_RANKS = {
    VisualBand.BACKDROP: 0,
    VisualBand.APP_CONTENT: 100,
    VisualBand.APP_FLOATING: 200,
    VisualBand.SYSTEM_CHROME: 300,
    VisualBand.SYSTEM_MODAL: 400,
    VisualBand.SYSTEM_RECOVERY: 500,
    VisualBand.SYSTEM_SECURITY: 600,
}


class VisualCriticality(str, Enum):
    OPTIONAL = "OPTIONAL"
    REQUIRED_WHEN_ACTIVE = "REQUIRED_WHEN_ACTIVE"
    ALWAYS_REQUIRED = "ALWAYS_REQUIRED"


class VisualFailureAction(str, Enum):
    REJECT_CANDIDATE = "REJECT_CANDIDATE"
    INVALIDATE_OUTPUT = "INVALIDATE_OUTPUT"
    SHELL_FAILSAFE = "SHELL_FAILSAFE"


class VisualVisibility(str, Enum):
    VISIBLE = "VISIBLE"
    HIDDEN = "HIDDEN"
    MINIMIZED = "MINIMIZED"


class VisualBlendMode(str, Enum):
    SOURCE_OVER = "SOURCE_OVER"
    SOURCE = "SOURCE"
    MULTIPLY = "MULTIPLY"
    SCREEN = "SCREEN"


class RequiredSurfaceState(str, Enum):
    ALWAYS = "ALWAYS"
    WHEN_ACTIVE = "WHEN_ACTIVE"


class VisualCatalogStatus(str, Enum):
    VALID = "VALID"
    UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True, slots=True)
class VisualSurfaceRef:
    owner_id: str
    owner_generation: int
    surface_id: str
    generation: int

    def __post_init__(self) -> None:
        _identifier(self.owner_id, "visual surface owner")
        _uint(self.owner_generation, "visual surface owner generation", positive=True)
        _identifier(self.surface_id, "visual surface ID")
        _uint(self.generation, "visual surface generation", positive=True)


@dataclass(frozen=True, slots=True)
class AppFrameContentRef:
    app_instance: AppInstanceRef
    frame_source_revision: int
    frame_id: str
    content_fingerprint: str
    extent_width: float
    extent_height: float
    coordinate_space_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.app_instance, AppInstanceRef):
            raise VisualSurfaceContractError("AppFrameContentRef requires exact AppInstanceRef")
        _uint(self.frame_source_revision, "frame_source_revision", positive=True)
        _identifier(self.frame_id, "frame ID")
        _sha256(self.content_fingerprint, "frame content fingerprint")
        _finite_positive(self.extent_width, "frame extent width")
        _finite_positive(self.extent_height, "frame extent height")
        _identifier(self.coordinate_space_id, "frame coordinate space")


@dataclass(frozen=True, slots=True)
class SystemVisualModelRef:
    owner_id: str
    owner_generation: int
    model_id: str
    revision: int
    content_fingerprint: str
    resource_bundle_id: str
    resource_bundle_generation: int
    measured_bytes: int
    semantic_model_version: str

    def __post_init__(self) -> None:
        _identifier(self.owner_id, "system visual model owner")
        _uint(self.owner_generation, "system visual model owner generation", positive=True)
        _identifier(self.model_id, "system visual model ID")
        _uint(self.revision, "system visual model revision", positive=True)
        _sha256(self.content_fingerprint, "system visual content fingerprint")
        _identifier(self.resource_bundle_id, "resource bundle ID")
        _uint(self.resource_bundle_generation, "resource bundle generation", positive=True)
        _uint(self.measured_bytes, "system visual measured bytes")
        _identifier(self.semantic_model_version, "semantic model version")


SurfaceContentRef: TypeAlias = AppFrameContentRef | SystemVisualModelRef


@dataclass(frozen=True, slots=True)
class DisplayMappingStamp:
    ref: DisplayMappingRef
    owner_generation: int
    revision: int

    def __post_init__(self) -> None:
        if not isinstance(self.ref, DisplayMappingRef):
            raise VisualSurfaceContractError("mapping stamp requires DisplayMappingRef")
        _uint(self.owner_generation, "mapping owner generation", positive=True)
        _uint(self.revision, "mapping revision", positive=True)



@dataclass(frozen=True, slots=True)
class VisualSurfaceDescriptor:
    ref: VisualSurfaceRef
    owner_domain: VisualOwnerDomain
    app_instance: AppInstanceRef | None
    window: WindowRef | None
    kind: VisualSurfaceKind
    source_owner_revision: int
    display_mapping: DisplayMappingRef
    display_mapping_owner_generation: int
    display_mapping_revision: int
    coordinate_space_id: str
    bounds: LogicalRect
    parent: VisualSurfaceRef | None
    clips: tuple[LogicalRect, ...]
    visibility: VisualVisibility
    active: bool
    composition_eligible: bool
    band: VisualBand
    stack_sequence: int
    opacity_q16: int
    blend_mode: VisualBlendMode
    content: SurfaceContentRef
    semantic_source: SemanticSourceRef | None
    interaction_target: InteractionTargetRef | None
    criticality: VisualCriticality
    activation_revision: int
    failure_action: VisualFailureAction

    def __post_init__(self) -> None:
        if not isinstance(self.ref, VisualSurfaceRef):
            raise VisualSurfaceContractError("descriptor requires VisualSurfaceRef")
        if not isinstance(self.owner_domain, VisualOwnerDomain):
            raise VisualSurfaceContractError("owner_domain must be typed")
        if self.app_instance is not None and not isinstance(self.app_instance, AppInstanceRef):
            raise VisualSurfaceContractError("app_instance must be AppInstanceRef or None")
        if self.window is not None and not isinstance(self.window, WindowRef):
            raise VisualSurfaceContractError("window must be WindowRef or None")
        if not isinstance(self.kind, VisualSurfaceKind) or not isinstance(self.band, VisualBand):
            raise VisualSurfaceContractError("kind/band must be typed")
        _uint(self.source_owner_revision, "source owner revision")
        if not isinstance(self.display_mapping, DisplayMappingRef):
            raise VisualSurfaceContractError("display_mapping must be DisplayMappingRef")
        _uint(self.display_mapping_owner_generation, "mapping owner generation", positive=True)
        _uint(self.display_mapping_revision, "mapping revision", positive=True)
        _identifier(self.coordinate_space_id, "coordinate space")
        _validate_rect(self.bounds, self.display_mapping, self.coordinate_space_id, "bounds")
        if self.parent is not None and not isinstance(self.parent, VisualSurfaceRef):
            raise VisualSurfaceContractError("parent must be VisualSurfaceRef or None")
        if not isinstance(self.clips, tuple) or any(not isinstance(x, LogicalRect) for x in self.clips):
            raise VisualSurfaceContractError("clips must be an immutable tuple of LogicalRect")
        for index, clip in enumerate(self.clips):
            _validate_rect(clip, self.display_mapping, self.coordinate_space_id, f"clip[{index}]")
            if (clip.x < self.bounds.x or clip.y < self.bounds.y
                    or clip.x + clip.width > self.bounds.x + self.bounds.width
                    or clip.y + clip.height > self.bounds.y + self.bounds.height):
                raise VisualSurfaceContractError("clip must be contained within surface bounds")
        if not isinstance(self.visibility, VisualVisibility):
            raise VisualSurfaceContractError("visibility must be typed")
        if not isinstance(self.active, bool) or not isinstance(self.composition_eligible, bool):
            raise VisualSurfaceContractError("active/composition_eligible must be boolean")
        if self.visibility is not VisualVisibility.VISIBLE and self.composition_eligible:
            raise VisualSurfaceContractError("hidden/minimized surface cannot be composition eligible")
        if not self.active and self.composition_eligible:
            raise VisualSurfaceContractError("inactive surface cannot be composition eligible")
        _uint(self.stack_sequence, "stack_sequence", positive=True)
        if isinstance(self.opacity_q16, bool) or not isinstance(self.opacity_q16, int) or not 0 <= self.opacity_q16 <= 65535:
            raise VisualSurfaceContractError("opacity_q16 must be an integer in [0, 65535]")
        if not isinstance(self.blend_mode, VisualBlendMode):
            raise VisualSurfaceContractError("blend_mode must be typed")
        if not isinstance(self.content, (AppFrameContentRef, SystemVisualModelRef)):
            raise VisualSurfaceContractError("content must be an immutable typed frame/system-model ref")
        if self.semantic_source is not None and not isinstance(self.semantic_source, SemanticSourceRef):
            raise VisualSurfaceContractError("semantic_source must be SemanticSourceRef or None")
        if self.interaction_target is not None and not isinstance(self.interaction_target, InteractionTargetRef):
            raise VisualSurfaceContractError("interaction_target must be InteractionTargetRef or None")
        if not isinstance(self.criticality, VisualCriticality) or not isinstance(self.failure_action, VisualFailureAction):
            raise VisualSurfaceContractError("criticality/failure_action must be typed")
        _uint(self.activation_revision, "activation revision", positive=True)

        app_kinds = {VisualSurfaceKind.APP_WINDOW, VisualSurfaceKind.APP_NONWINDOW, VisualSurfaceKind.APP_POPUP}
        app_bands = {VisualBand.APP_CONTENT, VisualBand.APP_FLOATING}
        system_bands = {
            VisualSurfaceKind.BACKDROP: VisualBand.BACKDROP,
            VisualSurfaceKind.SYSTEM_CHROME: VisualBand.SYSTEM_CHROME,
            VisualSurfaceKind.SYSTEM_STATUS: VisualBand.SYSTEM_CHROME,
            VisualSurfaceKind.SYSTEM_MODAL: VisualBand.SYSTEM_MODAL,
            VisualSurfaceKind.SYSTEM_RECOVERY: VisualBand.SYSTEM_RECOVERY,
            VisualSurfaceKind.SYSTEM_SECURITY: VisualBand.SYSTEM_SECURITY,
        }
        if self.owner_domain is VisualOwnerDomain.APP:
            if self.kind not in app_kinds or self.band not in app_bands:
                raise VisualSurfaceContractError("APP owner may use only APP kinds and bands")
            if self.app_instance is None:
                raise VisualSurfaceContractError("APP surface requires exact AppInstanceRef")
            if (self.ref.owner_id, self.ref.owner_generation) != (
                self.app_instance.owner_id, self.app_instance.generation
            ):
                raise VisualSurfaceContractError("APP surface ref differs from AppInstanceRef owner")
            if not isinstance(self.content, AppFrameContentRef) or self.content.app_instance != self.app_instance:
                raise VisualSurfaceContractError("APP surface content must bind the exact AppInstanceRef")
            if self.criticality is not VisualCriticality.OPTIONAL or self.failure_action is not VisualFailureAction.REJECT_CANDIDATE:
                raise VisualSurfaceContractError("APP surfaces cannot claim Shell criticality/failsafe authority")
            expected_band = VisualBand.APP_FLOATING if self.kind is VisualSurfaceKind.APP_POPUP else VisualBand.APP_CONTENT
            if self.band is not expected_band:
                raise VisualSurfaceContractError("APP surface kind/band mismatch")
            if self.content.frame_source_revision != self.source_owner_revision:
                raise VisualSurfaceContractError("APP source revision differs from exact frame publication")
            if self.content.coordinate_space_id != self.coordinate_space_id:
                raise VisualSurfaceContractError("APP frame coordinate space differs from surface")
            if (self.content.extent_width, self.content.extent_height) != (self.bounds.width, self.bounds.height):
                raise VisualSurfaceContractError("APP frame logical extent differs from surface bounds")
            if self.window is not None and self.kind is not VisualSurfaceKind.APP_WINDOW:
                raise VisualSurfaceContractError("only APP_WINDOW may bind WindowRef")
            if self.kind is VisualSurfaceKind.APP_WINDOW and self.window is None:
                raise VisualSurfaceContractError("APP_WINDOW requires exact WindowRef")
            if self.window is not None:
                if self.interaction_target is not None and (
                    self.interaction_target.owner_id != self.window.owner_id
                    or self.interaction_target.target_id != self.window.window_id
                    or self.interaction_target.generation != self.window.generation
                    or self.interaction_target.kind is not InteractionTargetKind.WINDOW
                ):
                    raise VisualSurfaceContractError("APP interaction target differs from exact WindowRef")
        else:
            if self.kind in app_kinds or self.kind not in system_bands:
                raise VisualSurfaceContractError("SHELL owner may use only Shell-owned visual kinds")
            if self.app_instance is not None or self.window is not None:
                raise VisualSurfaceContractError("Shell-owned surface cannot bind app/window identity")
            if not isinstance(self.content, SystemVisualModelRef):
                raise VisualSurfaceContractError("Shell surface requires SystemVisualModelRef")
            if (self.ref.owner_id, self.ref.owner_generation) != (
                self.content.owner_id, self.content.owner_generation
            ):
                raise VisualSurfaceContractError("Shell surface content must bind exact Shell owner")
            if self.band is not system_bands[self.kind]:
                raise VisualSurfaceContractError("Shell surface kind/band mismatch")
            if self.semantic_source is not None and self.semantic_source.owner_id != self.ref.owner_id:
                raise VisualSurfaceContractError("Shell semantic source owner differs from surface owner")
            if self.interaction_target is not None and (
                self.interaction_target.owner_id != self.ref.owner_id
                or self.interaction_target.kind is not InteractionTargetKind.SHELL_SURFACE
            ):
                raise VisualSurfaceContractError("Shell interaction target owner/kind mismatch")
            if self.criticality is VisualCriticality.OPTIONAL and self.failure_action is not VisualFailureAction.REJECT_CANDIDATE:
                raise VisualSurfaceContractError("optional Shell surfaces must reject only their candidate on failure")
            if self.criticality is not VisualCriticality.OPTIONAL and self.failure_action is VisualFailureAction.REJECT_CANDIDATE:
                raise VisualSurfaceContractError("critical Shell surfaces require an explicit output/failsafe failure action")


@dataclass(frozen=True, slots=True)
class RequiredSurfaceEntry:
    entry_id: str
    surface_ref: VisualSurfaceRef
    kind: VisualSurfaceKind
    required_state: RequiredSurfaceState
    active: bool
    semantic_required: bool
    interaction_target_required: bool
    criticality: VisualCriticality
    failure_action: VisualFailureAction

    def __post_init__(self) -> None:
        _identifier(self.entry_id, "manifest entry ID")
        if not isinstance(self.surface_ref, VisualSurfaceRef):
            raise VisualSurfaceContractError("manifest entry requires VisualSurfaceRef")
        if not isinstance(self.kind, VisualSurfaceKind) or not isinstance(self.required_state, RequiredSurfaceState):
            raise VisualSurfaceContractError("manifest kind/required_state must be typed")
        for name in ("active", "semantic_required", "interaction_target_required"):
            if not isinstance(getattr(self, name), bool):
                raise VisualSurfaceContractError(f"{name} must be boolean")
        if not isinstance(self.criticality, VisualCriticality) or not isinstance(self.failure_action, VisualFailureAction):
            raise VisualSurfaceContractError("manifest criticality/failure action must be typed")
        if self.required_state is RequiredSurfaceState.ALWAYS and not self.active:
            raise VisualSurfaceContractError("ALWAYS manifest entries must be active")


@dataclass(frozen=True, slots=True)
class ShellRequiredSurfaceManifest:
    shell_mode_id: str
    version: str
    entries: tuple[RequiredSurfaceEntry, ...]

    def __post_init__(self) -> None:
        _identifier(self.shell_mode_id, "Shell mode ID")
        _identifier(self.version, "manifest version")
        if not isinstance(self.entries, tuple) or any(not isinstance(x, RequiredSurfaceEntry) for x in self.entries):
            raise VisualSurfaceContractError("manifest entries must be an immutable typed tuple")
        ids = [x.entry_id for x in self.entries]
        if len(ids) != len(set(ids)):
            raise VisualSurfaceContractError("duplicate manifest entry ID")
        refs = [x.surface_ref for x in self.entries]
        if len(refs) != len(set(refs)):
            raise VisualSurfaceContractError("duplicate manifest surface identity")
        if self.entries != tuple(sorted(self.entries, key=lambda x: x.entry_id)):
            raise VisualSurfaceContractError("manifest entries must be sorted by entry_id")


@dataclass(frozen=True, slots=True)
class ShellVisualPolicyValue:
    shell_mode_id: str
    profile_id: str
    profile_version: str
    manifest_version: str
    band_registry_version: str
    safe_area_layout_policy_id: str
    safe_area_layout_policy_version: str
    accessibility_policy_id: str
    accessibility_policy_version: str
    input_reachability_policy_id: str
    input_reachability_policy_version: str
    critical_failure_policy_id: str
    critical_failure_policy_version: str
    failsafe_policy_id: str
    failsafe_policy_version: str
    capacity_profile_id: str
    capacity_profile_version: str

    def __post_init__(self) -> None:
        for name in self.__dataclass_fields__:
            _identifier(getattr(self, name), name)
        if self.band_registry_version != VISUAL_BAND_REGISTRY_VERSION:
            raise VisualSurfaceContractError("unsupported visual band registry version")


@dataclass(frozen=True, slots=True)
class ActiveCriticalSurface:
    surface_ref: VisualSurfaceRef
    activation_revision: int

    def __post_init__(self) -> None:
        if not isinstance(self.surface_ref, VisualSurfaceRef):
            raise VisualSurfaceContractError("active critical surface requires VisualSurfaceRef")
        _uint(self.activation_revision, "critical activation revision", positive=True)


@dataclass(frozen=True, slots=True)
class ShellFailsafeModelRef:
    shell_owner_id: str
    shell_owner_generation: int
    trigger_surface: VisualSurfaceRef
    activation_revision: int
    surface_catalog_revision: int
    composition_policy_revision: int
    mapping: DisplayMappingStamp
    model: SystemVisualModelRef
    semantic_source: SemanticSourceRef | None = None
    interaction_target: InteractionTargetRef | None = None

    def __post_init__(self) -> None:
        _identifier(self.shell_owner_id, "failsafe Shell owner")
        _uint(self.shell_owner_generation, "failsafe Shell generation", positive=True)
        if not isinstance(self.trigger_surface, VisualSurfaceRef):
            raise VisualSurfaceContractError("failsafe requires exact trigger surface")
        if (self.trigger_surface.owner_id, self.trigger_surface.owner_generation) != (self.shell_owner_id, self.shell_owner_generation):
            raise VisualSurfaceContractError("failsafe trigger owner mismatch")
        _uint(self.activation_revision, "failsafe activation revision", positive=True)
        _uint(self.surface_catalog_revision, "failsafe catalog revision", positive=True)
        _uint(self.composition_policy_revision, "failsafe policy revision", positive=True)
        if not isinstance(self.mapping, DisplayMappingStamp) or not isinstance(self.model, SystemVisualModelRef):
            raise VisualSurfaceContractError("failsafe mapping/model must be typed")
        if (self.model.owner_id, self.model.owner_generation) != (self.shell_owner_id, self.shell_owner_generation):
            raise VisualSurfaceContractError("failsafe model owner mismatch")
        if self.semantic_source is not None and not isinstance(self.semantic_source, SemanticSourceRef):
            raise VisualSurfaceContractError("failsafe semantic source must be SemanticSourceRef")
        if self.interaction_target is not None and not isinstance(self.interaction_target, InteractionTargetRef):
            raise VisualSurfaceContractError("failsafe target must be InteractionTargetRef")


@dataclass(frozen=True, slots=True)
class VisualCatalogLimits:
    profile_id: str
    profile_version: str
    max_descriptors: int
    max_manifest_entries: int
    max_parent_depth: int
    max_clips_per_surface: int
    max_total_clip_regions: int
    max_canonical_fingerprint_input_bytes: int
    max_identifier_bytes: int = 256

    def __post_init__(self) -> None:
        _identifier(self.profile_id, "capacity profile ID")
        _identifier(self.profile_version, "capacity profile version")
        for name in (
            "max_descriptors", "max_manifest_entries", "max_parent_depth",
            "max_clips_per_surface", "max_total_clip_regions",
            "max_canonical_fingerprint_input_bytes", "max_identifier_bytes",
        ):
            _uint(getattr(self, name), name, positive=True, bits=32)
        if self.max_identifier_bytes > 256:
            raise VisualSurfaceContractError("identifier limit exceeds shared 256-byte bound")


@dataclass(frozen=True, slots=True)
class PreparedVisualCatalogCandidate:
    shell_owner_id: str
    shell_owner_generation: int
    transaction: ShellCompositionTransactionRef
    policy: ShellVisualPolicyValue
    surface_catalog_revision: int
    composition_policy_revision: int
    focus_scope: FocusScopeSnapshot
    mapping_stamps: tuple[DisplayMappingStamp, ...]
    descriptors: tuple[VisualSurfaceDescriptor, ...]
    manifest: ShellRequiredSurfaceManifest
    failsafe: ShellFailsafeModelRef | None
    limits: VisualCatalogLimits
    candidate_fingerprint: str = ""

    def __post_init__(self) -> None:
        _identifier(self.shell_owner_id, "candidate Shell owner")
        _uint(self.shell_owner_generation, "candidate Shell generation", positive=True)
        if not isinstance(self.transaction, ShellCompositionTransactionRef):
            raise VisualSurfaceContractError("candidate requires ShellCompositionTransactionRef")
        if (self.transaction.shell_owner, self.transaction.shell_owner_generation) != (self.shell_owner_id, self.shell_owner_generation):
            raise VisualSurfaceContractError("candidate Shell identity differs from transaction")
        if not isinstance(self.policy, ShellVisualPolicyValue) or not isinstance(self.focus_scope, FocusScopeSnapshot):
            raise VisualSurfaceContractError("candidate requires typed policy and FocusScope")
        _uint(self.surface_catalog_revision, "surface catalog revision", positive=True)
        _uint(self.composition_policy_revision, "composition policy revision", positive=True)
        if (self.transaction.surface_catalog_revision, self.transaction.composition_policy_revision) != (self.surface_catalog_revision, self.composition_policy_revision):
            raise VisualSurfaceContractError("candidate revisions differ from Shell transaction")
        if not isinstance(self.manifest, ShellRequiredSurfaceManifest):
            raise VisualSurfaceContractError("candidate requires ShellRequiredSurfaceManifest")
        if self.policy.manifest_version != self.manifest.version or self.policy.shell_mode_id != self.manifest.shell_mode_id:
            raise VisualSurfaceContractError("policy/manifest mode or version mismatch")
        if (self.focus_scope.owner_id, self.focus_scope.owner_generation) != (self.shell_owner_id, self.shell_owner_generation):
            raise VisualSurfaceContractError("candidate FocusScope owner mismatch")
        if not isinstance(self.mapping_stamps, tuple) or any(not isinstance(x, DisplayMappingStamp) for x in self.mapping_stamps):
            raise VisualSurfaceContractError("mapping_stamps must be an immutable typed tuple")
        if not isinstance(self.descriptors, tuple) or any(not isinstance(x, VisualSurfaceDescriptor) for x in self.descriptors):
            raise VisualSurfaceContractError("descriptors must be an immutable typed tuple")
        if self.failsafe is not None and not isinstance(self.failsafe, ShellFailsafeModelRef):
            raise VisualSurfaceContractError("failsafe must be ShellFailsafeModelRef or None")
        if not isinstance(self.limits, VisualCatalogLimits):
            raise VisualSurfaceContractError("candidate requires explicit VisualCatalogLimits")
        _validate_candidate(self)
        expected = _candidate_fingerprint(self)
        if self.candidate_fingerprint:
            _sha256(self.candidate_fingerprint, "candidate fingerprint")
            if self.candidate_fingerprint != expected:
                raise VisualSurfaceContractError("candidate fingerprint does not match canonical content")
        else:
            object.__setattr__(self, "candidate_fingerprint", expected)



def _all_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, Enum):
        return
    elif is_dataclass(value):
        for item in fields(value):
            yield from _all_strings(getattr(value, item.name))
    elif isinstance(value, tuple):
        for item in value:
            yield from _all_strings(item)


def _validate_candidate(candidate: PreparedVisualCatalogCandidate) -> None:
    limits = candidate.limits
    if len(candidate.descriptors) > limits.max_descriptors:
        raise VisualSurfaceContractError("visual descriptor capacity exceeded")
    if (candidate.policy.capacity_profile_id, candidate.policy.capacity_profile_version) != (
        limits.profile_id, limits.profile_version
    ):
        raise VisualSurfaceContractError("policy and validated capacity profile identity differ")
    for value in _all_strings((
        candidate.shell_owner_id, candidate.transaction, candidate.policy, candidate.focus_scope,
        candidate.mapping_stamps, candidate.manifest, candidate.descriptors, candidate.failsafe,
    )):
        if value != unicodedata.normalize("NFC", value):
            raise VisualSurfaceContractError("candidate contains a non-NFC identifier")
        if len(value.encode("utf-8")) > limits.max_identifier_bytes and len(value) != _SHA256_HEX_LENGTH:
            raise VisualSurfaceContractError("identifier capacity exceeded")
    if len(candidate.manifest.entries) > limits.max_manifest_entries:
        raise VisualSurfaceContractError("manifest capacity exceeded")
    if sum(len(d.clips) for d in candidate.descriptors) > limits.max_total_clip_regions:
        raise VisualSurfaceContractError("total clip region capacity exceeded")
    if any(len(d.clips) > limits.max_clips_per_surface for d in candidate.descriptors):
        raise VisualSurfaceContractError("per-surface clip capacity exceeded")

    descriptor_by_ref = {d.ref: d for d in candidate.descriptors}
    if len(descriptor_by_ref) != len(candidate.descriptors):
        raise VisualSurfaceContractError("duplicate VisualSurfaceRef")
    stack_sequences = [d.stack_sequence for d in candidate.descriptors]
    if len(stack_sequences) != len(set(stack_sequences)):
        raise VisualSurfaceContractError("stack_sequence must be unique across the complete catalog")
    order_keys = [(VISUAL_BAND_RANKS[d.band], d.stack_sequence) for d in candidate.descriptors]
    if len(order_keys) != len(set(order_keys)):
        raise VisualSurfaceContractError("duplicate visual total-order key")
    expected_order = tuple(sorted(candidate.descriptors, key=lambda d: (VISUAL_BAND_RANKS[d.band], d.stack_sequence)))
    if candidate.descriptors != expected_order:
        raise VisualSurfaceContractError("descriptors must be in canonical back-to-front order")

    mapping_by_ref = {x.ref: x for x in candidate.mapping_stamps}
    if len(mapping_by_ref) != len(candidate.mapping_stamps):
        raise VisualSurfaceContractError("duplicate DisplayMappingStamp ref")
    if candidate.mapping_stamps != tuple(sorted(candidate.mapping_stamps, key=lambda x: (
        x.ref.owner_id, x.ref.display_id, x.ref.generation, x.owner_generation, x.revision
    ))):
        raise VisualSurfaceContractError("mapping stamps must be canonically sorted")
    if set(mapping_by_ref) != {d.display_mapping for d in candidate.descriptors} | (
        {candidate.failsafe.mapping.ref} if candidate.failsafe is not None else set()
    ):
        raise VisualSurfaceContractError("mapping stamp set must exactly match catalog references")
    for descriptor in candidate.descriptors:
        if descriptor.owner_domain is VisualOwnerDomain.SHELL and (
            descriptor.ref.owner_id, descriptor.ref.owner_generation
        ) != (candidate.shell_owner_id, candidate.shell_owner_generation):
            raise VisualSurfaceContractError("Shell descriptor owner differs from candidate Shell generation")
        stamp = mapping_by_ref.get(descriptor.display_mapping)
        if stamp is None or (stamp.owner_generation, stamp.revision) != (
            descriptor.display_mapping_owner_generation, descriptor.display_mapping_revision
        ):
            raise VisualSurfaceContractError("descriptor mapping stamp is absent or mismatched")
        if descriptor.parent is not None and descriptor.parent not in descriptor_by_ref:
            raise VisualSurfaceContractError("descriptor parent is absent from catalog")
        if descriptor.parent is not None:
            parent = descriptor_by_ref[descriptor.parent]
            if parent.display_mapping != descriptor.display_mapping:
                raise VisualSurfaceContractError("parent and child use different DisplayMappingRef")

    depths: dict[VisualSurfaceRef, int] = {}
    for start_ref in descriptor_by_ref:
        current = start_ref
        chain: list[VisualSurfaceRef] = []
        seen: set[VisualSurfaceRef] = set()
        while current not in depths:
            if current in seen:
                raise VisualSurfaceContractError("visual parent graph contains a cycle")
            seen.add(current)
            chain.append(current)
            parent = descriptor_by_ref[current].parent
            if parent is None:
                base_depth = 0
                break
            current = parent
        else:
            base_depth = depths[current]
        for ref in reversed(chain):
            base_depth += 1
            if base_depth > limits.max_parent_depth:
                raise VisualSurfaceContractError("visual parent depth exceeded")
            depths[ref] = base_depth

    manifest_by_ref = {entry.surface_ref: entry for entry in candidate.manifest.entries}
    for descriptor in candidate.descriptors:
        if descriptor.owner_domain is VisualOwnerDomain.SHELL and descriptor.criticality is not VisualCriticality.OPTIONAL:
            if descriptor.ref not in manifest_by_ref:
                raise VisualSurfaceContractError("critical Shell surface is absent from required manifest")
            if descriptor.active != manifest_by_ref[descriptor.ref].active:
                raise VisualSurfaceContractError("critical Shell surface active state differs from manifest")
            if descriptor.criticality is VisualCriticality.ALWAYS_REQUIRED and not manifest_by_ref[descriptor.ref].active:
                raise VisualSurfaceContractError("ALWAYS_REQUIRED Shell surface cannot be inactive")
    for entry in candidate.manifest.entries:
        descriptor = descriptor_by_ref.get(entry.surface_ref)
        if descriptor is not None and descriptor.active != entry.active:
            raise VisualSurfaceContractError("manifest active state differs from descriptor")
        if entry.active:
            if descriptor is None:
                raise VisualSurfaceContractError("active required manifest surface is missing")
            if descriptor.kind is not entry.kind:
                raise VisualSurfaceContractError("manifest kind differs from descriptor")
            if descriptor.visibility is not VisualVisibility.VISIBLE or not descriptor.composition_eligible:
                raise VisualSurfaceContractError("active required surface must be visible and composition eligible")
            if descriptor.criticality is not entry.criticality or descriptor.failure_action is not entry.failure_action:
                raise VisualSurfaceContractError("manifest criticality/failure action differs from descriptor")
            if entry.semantic_required and descriptor.semantic_source is None:
                raise VisualSurfaceContractError("required semantic source is missing")
            if entry.interaction_target_required and descriptor.interaction_target is None:
                raise VisualSurfaceContractError("required interaction target is missing")

    needs_failsafe = any(
        d.owner_domain is VisualOwnerDomain.SHELL and d.active
        and d.failure_action is VisualFailureAction.SHELL_FAILSAFE
        for d in candidate.descriptors
    )
    if needs_failsafe and candidate.failsafe is None:
        raise VisualSurfaceContractError("active SHELL_FAILSAFE surface requires exact failsafe model reference")

    if candidate.failsafe is not None:
        if (candidate.failsafe.trigger_surface not in descriptor_by_ref
                or descriptor_by_ref[candidate.failsafe.trigger_surface].activation_revision != candidate.failsafe.activation_revision
                or descriptor_by_ref[candidate.failsafe.trigger_surface].criticality is VisualCriticality.OPTIONAL
                or not descriptor_by_ref[candidate.failsafe.trigger_surface].active):
            raise VisualSurfaceContractError("failsafe trigger is absent, inactive, noncritical or has a different activation revision")
        trigger = descriptor_by_ref[candidate.failsafe.trigger_surface]
        if trigger.failure_action is not VisualFailureAction.SHELL_FAILSAFE:
            raise VisualSurfaceContractError("failsafe trigger does not declare SHELL_FAILSAFE action")
        if (candidate.failsafe.shell_owner_id, candidate.failsafe.shell_owner_generation) != (
            candidate.shell_owner_id, candidate.shell_owner_generation
        ):
            raise VisualSurfaceContractError("failsafe Shell identity mismatch")
        if (candidate.failsafe.surface_catalog_revision, candidate.failsafe.composition_policy_revision) != (
            candidate.surface_catalog_revision, candidate.composition_policy_revision
        ):
            raise VisualSurfaceContractError("failsafe revision mismatch")
        stamp = mapping_by_ref.get(candidate.failsafe.mapping.ref)
        if stamp != candidate.failsafe.mapping:
            raise VisualSurfaceContractError("failsafe mapping stamp absent from candidate")


def _candidate_fingerprint(candidate: PreparedVisualCatalogCandidate) -> str:
    hasher = hashlib.sha256()
    header = VISUAL_SURFACE_CONTRACT_VERSION.encode("ascii")
    hasher.update(len(header).to_bytes(4, "big"))
    hasher.update(header)
    total_bytes = len(header) + 4

    fields_to_encode = (
        ("shell_owner_id", candidate.shell_owner_id),
        ("shell_owner_generation", candidate.shell_owner_generation),
        ("transaction", candidate.transaction),
        ("policy", candidate.policy),
        ("surface_catalog_revision", candidate.surface_catalog_revision),
        ("composition_policy_revision", candidate.composition_policy_revision),
        ("focus_scope", candidate.focus_scope),
        ("mapping_stamps", candidate.mapping_stamps),
        ("descriptors", candidate.descriptors),
        ("manifest", candidate.manifest),
        ("failsafe", candidate.failsafe),
        ("limits", candidate.limits),
    )
    for field_name, value in fields_to_encode:
        values = value if isinstance(value, tuple) else (value,)
        for index, item in enumerate(values):
            chunk = json.dumps(
                {"field": field_name, "index": index, "value": _canonical_value(item)},
                ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            ).encode("utf-8")
            total_bytes += 8 + len(chunk)
            if total_bytes > candidate.limits.max_canonical_fingerprint_input_bytes:
                raise VisualSurfaceContractError("canonical fingerprint input capacity exceeded")
            hasher.update(len(chunk).to_bytes(8, "big"))
            hasher.update(chunk)
    return hasher.hexdigest()


@dataclass(frozen=True, slots=True)
class VisualSurfaceCatalogSnapshot:
    candidate: PreparedVisualCatalogCandidate
    composition_revision: int
    fingerprint: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.candidate, PreparedVisualCatalogCandidate):
            raise VisualSurfaceContractError("committed catalog requires PreparedVisualCatalogCandidate")
        _uint(self.composition_revision, "committed composition revision", positive=True)
        expected = canonical_fingerprint((self.candidate.candidate_fingerprint, self.composition_revision))
        if self.fingerprint:
            _sha256(self.fingerprint, "committed catalog fingerprint")
            if self.fingerprint != expected:
                raise VisualSurfaceContractError("committed catalog fingerprint mismatch")
        else:
            object.__setattr__(self, "fingerprint", expected)

    @property
    def shell_owner_id(self) -> str:
        return self.candidate.shell_owner_id

    @property
    def shell_owner_generation(self) -> int:
        return self.candidate.shell_owner_generation

    @property
    def transaction(self) -> ShellCompositionTransactionRef:
        return self.candidate.transaction

    @property
    def surface_catalog_revision(self) -> int:
        return self.candidate.surface_catalog_revision

    @property
    def composition_policy_revision(self) -> int:
        return self.candidate.composition_policy_revision

    @property
    def policy(self) -> ShellVisualPolicyValue:
        return self.candidate.policy

    @property
    def focus_scope(self) -> FocusScopeSnapshot:
        return self.candidate.focus_scope

    @property
    def mapping_stamps(self) -> tuple[DisplayMappingStamp, ...]:
        return self.candidate.mapping_stamps

    @property
    def candidate_fingerprint(self) -> str:
        return self.candidate.candidate_fingerprint

    @property
    def descriptors(self) -> tuple[VisualSurfaceDescriptor, ...]:
        return self.candidate.descriptors

    @property
    def manifest(self) -> ShellRequiredSurfaceManifest:
        return self.candidate.manifest

    @property
    def failsafe(self) -> ShellFailsafeModelRef | None:
        return self.candidate.failsafe


@dataclass(frozen=True, slots=True)
class ShellCriticalSurfaceSnapshot:
    shell_owner_id: str
    shell_owner_generation: int
    composition_revision: int
    surface_catalog_revision: int
    parent_catalog_fingerprint: str
    manifest: ShellRequiredSurfaceManifest
    active_surfaces: tuple[ActiveCriticalSurface, ...]
    failsafe: ShellFailsafeModelRef | None
    status: VisualCatalogStatus
    reason: str

    def __post_init__(self) -> None:
        _identifier(self.shell_owner_id, "critical snapshot Shell owner")
        _uint(self.shell_owner_generation, "critical snapshot Shell generation", positive=True)
        _uint(self.composition_revision, "critical snapshot composition revision", positive=True)
        _uint(self.surface_catalog_revision, "critical snapshot catalog revision", positive=True)
        _sha256(self.parent_catalog_fingerprint, "parent catalog fingerprint")
        if not isinstance(self.manifest, ShellRequiredSurfaceManifest):
            raise VisualSurfaceContractError("critical snapshot requires exact manifest")
        if not isinstance(self.active_surfaces, tuple) or any(not isinstance(x, ActiveCriticalSurface) for x in self.active_surfaces):
            raise VisualSurfaceContractError("active critical surfaces must be immutable typed tuple")
        if self.active_surfaces != tuple(sorted(self.active_surfaces, key=lambda x: (
            x.surface_ref.owner_id, x.surface_ref.owner_generation, x.surface_ref.surface_id, x.surface_ref.generation
        ))):
            raise VisualSurfaceContractError("active critical surfaces must be canonically sorted")
        if len({x.surface_ref for x in self.active_surfaces}) != len(self.active_surfaces):
            raise VisualSurfaceContractError("duplicate active critical surface identity")
        active_manifest_refs = {
            entry.surface_ref for entry in self.manifest.entries
            if entry.active and entry.criticality is not VisualCriticality.OPTIONAL
        }
        active_projection_refs = {item.surface_ref for item in self.active_surfaces}
        if active_manifest_refs != active_projection_refs:
            raise VisualSurfaceContractError("critical projection differs from active critical manifest membership")
        if self.failsafe is not None and not isinstance(self.failsafe, ShellFailsafeModelRef):
            raise VisualSurfaceContractError("critical failsafe must be typed")
        if not isinstance(self.status, VisualCatalogStatus):
            raise VisualSurfaceContractError("critical status must be typed")
        _identifier(self.reason, "critical snapshot reason")

    @classmethod
    def from_catalog(cls, catalog: VisualSurfaceCatalogSnapshot) -> "ShellCriticalSurfaceSnapshot":
        if not isinstance(catalog, VisualSurfaceCatalogSnapshot):
            raise VisualSurfaceContractError("exact committed VisualSurfaceCatalogSnapshot required")
        active = tuple(sorted((
            ActiveCriticalSurface(d.ref, d.activation_revision)
            for d in catalog.descriptors
            if d.owner_domain is VisualOwnerDomain.SHELL and d.active
            and d.criticality is not VisualCriticality.OPTIONAL
        ), key=lambda x: (
            x.surface_ref.owner_id, x.surface_ref.owner_generation, x.surface_ref.surface_id, x.surface_ref.generation
        )))
        return cls(
            catalog.shell_owner_id, catalog.shell_owner_generation, catalog.composition_revision,
            catalog.surface_catalog_revision, catalog.fingerprint, catalog.manifest, active,
            catalog.failsafe, VisualCatalogStatus.VALID, "derived from committed Shell catalog",
        )


__all__ = [
    "ActiveCriticalSurface", "AppFrameContentRef", "DisplayMappingStamp",
    "PreparedVisualCatalogCandidate", "RequiredSurfaceEntry", "RequiredSurfaceState",
    "ShellCriticalSurfaceSnapshot", "ShellFailsafeModelRef", "ShellRequiredSurfaceManifest",
    "ShellVisualPolicyValue", "SurfaceContentRef", "SystemVisualModelRef",
    "VISUAL_BAND_REGISTRY_VERSION", "VISUAL_BAND_RANKS", "VISUAL_SURFACE_CONTRACT_VERSION",
    "VisualBand", "VisualBlendMode", "VisualCatalogLimits", "VisualCatalogStatus",
    "VisualCriticality", "VisualFailureAction", "VisualOwnerDomain", "VisualSurfaceContractError",
    "VisualSurfaceDescriptor", "VisualSurfaceKind", "VisualSurfaceRef", "VisualSurfaceCatalogSnapshot",
    "VisualVisibility", "canonical_fingerprint",
]
