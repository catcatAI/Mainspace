"""Frame-scoped async asset preparation; no rendering or display calls."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Mapping

from runtime.asset_async import (
    AssetAsyncCapacityError, AssetAsyncCoordinator, AssetAsyncError, AssetLoadStatus,
    AssetRequestHandle,
)
from runtime.asset_decode import DecodedImage, DecodedPixelFormat
from runtime.assets import AssetBudgetExceeded, AssetCatalog, AssetError
from runtime.color_management import (
    AlphaMode, ColorBuffer, ColorSpaceId, ColorTransformError,
    ColorTransformService,
)
from runtime.resource_priority import ResourceBudget
from runtime.presentation import Rect
from runtime.scene import DrawCommand, SceneFrame


class PresentationAssetPipelineError(ValueError):
    pass


class FrameAssetStatus(str, Enum):
    PENDING = "pending"
    READY = "ready"
    READY_WITH_FALLBACK = "ready_with_fallback"
    STALE = "stale"
    BACKPRESSURED = "backpressured"


@dataclass(frozen=True)
class PresentationAssetLimits:
    # The coordinator retains at most 256 jobs by default. Half is reserved
    # for the active frame and half for its replacement candidate.
    max_assets_per_frame: int = 128
    max_prepared_bytes_per_frame: int = 16 * 1024 * 1024

    def __post_init__(self) -> None:
        for name in ("max_assets_per_frame", "max_prepared_bytes_per_frame"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise PresentationAssetPipelineError(f"{name} must be a positive integer")


@dataclass(frozen=True)
class PreparedAsset:
    node_id: str
    bounds: Rect
    clip: Rect | None
    opacity: float
    z_index: int
    pixels: ColorBuffer
    alt_text: str

    def __post_init__(self) -> None:
        if not isinstance(self.node_id, str) or not self.node_id:
            raise PresentationAssetPipelineError("prepared asset node_id is required")
        if not isinstance(self.bounds, Rect) or (self.clip is not None and not isinstance(self.clip, Rect)):
            raise PresentationAssetPipelineError("prepared asset bounds/clip must be Rect values")
        if not isinstance(self.pixels, ColorBuffer):
            raise PresentationAssetPipelineError("prepared asset pixels must be ColorBuffer")


@dataclass(frozen=True)
class PreparedAssetFallback:
    node_id: str
    bounds: Rect
    clip: Rect | None
    opacity: float
    z_index: int
    alt_text: str
    reason: str
    error_code: str
    preserve_bounds: bool = True
    preserve_semantics: bool = True


@dataclass(frozen=True)
class PreparedFrameAssets:
    application_id: str
    scene_key: str
    frame: SceneFrame
    handles: Mapping[str, AssetRequestHandle]
    assets: Mapping[str, PreparedAsset]
    fallbacks: Mapping[str, PreparedAssetFallback]
    pending_nodes: tuple[str, ...]
    status: FrameAssetStatus
    prepared_byte_limit: int = 16 * 1024 * 1024

    def __post_init__(self) -> None:
        if not isinstance(self.frame, SceneFrame):
            raise PresentationAssetPipelineError("prepared frame requires SceneFrame")
        object.__setattr__(self, "handles", MappingProxyType(dict(self.handles)))
        object.__setattr__(self, "assets", MappingProxyType(dict(self.assets)))
        object.__setattr__(self, "fallbacks", MappingProxyType(dict(self.fallbacks)))
        object.__setattr__(self, "pending_nodes", tuple(self.pending_nodes))
        if not isinstance(self.status, FrameAssetStatus):
            raise PresentationAssetPipelineError("invalid prepared frame status")
        if (isinstance(self.prepared_byte_limit, bool)
                or not isinstance(self.prepared_byte_limit, int)
                or self.prepared_byte_limit < 1):
            raise PresentationAssetPipelineError("prepared_byte_limit must be positive")


class PresentationAssetPreparer:
    """Resolve frame assets, retain async leases and convert READY pixels to working space."""

    def __init__(self, catalog: AssetCatalog, coordinator: AssetAsyncCoordinator,
                 color_transform: ColorTransformService, *,
                 working_space: ColorSpaceId = ColorSpaceId.LINEAR_SRGB,
                 working_alpha_mode: AlphaMode = AlphaMode.PREMULTIPLIED,
                 limits: PresentationAssetLimits | None = None) -> None:
        if not isinstance(catalog, AssetCatalog):
            raise PresentationAssetPipelineError("catalog must be AssetCatalog")
        if not isinstance(coordinator, AssetAsyncCoordinator):
            raise PresentationAssetPipelineError("coordinator must be AssetAsyncCoordinator")
        if not isinstance(color_transform, ColorTransformService):
            raise PresentationAssetPipelineError("color_transform must be ColorTransformService")
        if not isinstance(working_space, ColorSpaceId):
            raise PresentationAssetPipelineError("working_space must be ColorSpaceId")
        if not isinstance(working_alpha_mode, AlphaMode):
            raise PresentationAssetPipelineError("working_alpha_mode must be AlphaMode")
        if limits is not None and not isinstance(limits, PresentationAssetLimits):
            raise PresentationAssetPipelineError("limits must be PresentationAssetLimits")
        self.catalog = catalog
        self.coordinator = coordinator
        self.color_transform = color_transform
        self.working_space = working_space
        self.working_alpha_mode = working_alpha_mode
        self.limits = limits or PresentationAssetLimits()

    @staticmethod
    def _scene_key(application_id: str, scene_id: str,
                   lease_scope_id: str | None = None) -> str:
        if not isinstance(application_id, str) or not application_id.strip():
            raise PresentationAssetPipelineError("application_id is required")
        if not isinstance(scene_id, str) or not scene_id.strip():
            raise PresentationAssetPipelineError("scene_id is required")
        if lease_scope_id is not None and (not isinstance(lease_scope_id, str) or not lease_scope_id.strip()):
            raise PresentationAssetPipelineError("lease_scope_id must be a non-empty string")
        key = f"{application_id}:{scene_id}" if lease_scope_id is None else f"{application_id}:{scene_id}:{lease_scope_id}"
        if len(key) > 256:
            raise PresentationAssetPipelineError("application/scene key exceeds 256 characters")
        return key

    @staticmethod
    def _fallback(command: DrawCommand, reason: str,
                  error_code: str, alt_text: str | None = None) -> PreparedAssetFallback:
        asset = command.asset
        label = alt_text if alt_text is not None else (asset.alt_text if asset is not None else "")
        return PreparedAssetFallback(
            command.node_id, command.bounds, command.clip, command.opacity,
            command.z_index, label, reason[:256], error_code[:64],
        )

    def begin_frame(self, application_id: str, frame: SceneFrame, *,
                    lease_scope_id: str | None = None) -> PreparedFrameAssets:
        if not isinstance(frame, SceneFrame):
            raise PresentationAssetPipelineError("frame must be SceneFrame")
        if not isinstance(frame.commands, tuple) or any(
            not isinstance(command, DrawCommand) for command in frame.commands
        ):
            raise PresentationAssetPipelineError("frame commands must be a tuple of DrawCommand values")
        scene_key = self._scene_key(application_id, frame.scene_id, lease_scope_id)
        unique_commands: list[DrawCommand] = []
        seen_nodes: set[str] = set()
        for command in frame.commands:
            if not isinstance(command.node_id, str) or not command.node_id.strip():
                raise PresentationAssetPipelineError("frame commands require non-empty node IDs")
            if command.node_id in seen_nodes:
                raise PresentationAssetPipelineError("frame command node IDs must be unique")
            seen_nodes.add(command.node_id)
            unique_commands.append(command)
        has_assets = any(command.asset is not None for command in unique_commands)
        if (isinstance(frame.generation, bool) or not isinstance(frame.generation, int)
                or frame.generation < 0):
            raise PresentationAssetPipelineError("frame generation must be a non-negative integer")
        if has_assets and frame.generation < 1:
            raise PresentationAssetPipelineError("asset-backed frames require a positive generation")

        asset_commands = tuple(command for command in unique_commands if command.asset is not None)
        if len(asset_commands) > self.limits.max_assets_per_frame:
            raise PresentationAssetPipelineError("frame asset count exceeds configured limit")
        handles: dict[str, AssetRequestHandle] = {}
        fallbacks: dict[str, PreparedAssetFallback] = {}
        estimated_prepared_bytes = 0
        capacity_blocked = False
        for command in asset_commands:
            manifest = None
            try:
                manifest = self.catalog.resolve_ref(command.asset)
                estimated_bytes = (
                    manifest.width * manifest.height * 4
                    if manifest.width is not None
                    else self.coordinator.decoder.limits.max_decoded_bytes
                )
                if (estimated_bytes > self.limits.max_prepared_bytes_per_frame
                        or estimated_prepared_bytes + estimated_bytes
                        > self.limits.max_prepared_bytes_per_frame):
                    raise AssetBudgetExceeded("frame prepared-pixel byte budget exhausted")
                # Separate manifest/decoder policy failures from coordinator
                # admission backpressure; only the latter blocks frame promotion.
                self.coordinator.decoder.validate_manifest(manifest)
            except AssetError as exc:
                fallbacks[command.node_id] = self._fallback(
                    command, str(exc), type(exc).__name__,
                    manifest.alt_text if manifest is not None else None,
                )
                continue

            try:
                handle = self.coordinator.submit(
                    manifest, scene_id=scene_key,
                    scene_generation=frame.generation,
                    consumer_id=command.node_id,
                )
                handles[command.node_id] = handle
                estimated_prepared_bytes += estimated_bytes
            except AssetAsyncCapacityError as exc:
                capacity_blocked = True
                fallbacks[command.node_id] = self._fallback(
                    command, str(exc), type(exc).__name__, manifest.alt_text,
                )
            except AssetError as exc:
                fallbacks[command.node_id] = self._fallback(
                    command, str(exc), type(exc).__name__, manifest.alt_text,
                )

        # Asset-free frames and permanent all-fallback frames can fence old work.
        # Pure admission backpressure cannot: keep the last-known-good generation
        # alive and let the caller retry begin_frame when capacity becomes available.
        if (not handles and frame.generation > 0 and not capacity_blocked
                and lease_scope_id is None):
            try:
                self.coordinator.advance_scene_generation(scene_key, frame.generation)
            except AssetError as exc:
                raise PresentationAssetPipelineError(str(exc)) from exc

        pending = tuple(sorted(handles))
        status = (
            FrameAssetStatus.BACKPRESSURED if capacity_blocked and not handles
            else FrameAssetStatus.PENDING if pending
            else FrameAssetStatus.READY_WITH_FALLBACK if fallbacks
            else FrameAssetStatus.READY
        )
        return PreparedFrameAssets(
            application_id, scene_key, frame, handles, {}, fallbacks, pending, status,
            self.limits.max_prepared_bytes_per_frame,
        )

    def pump(self, budget: ResourceBudget):
        """Advance cooperative asset work; never performs decode in this method."""
        return self.coordinator.pump(budget)

    def poll_frame(self, prepared: PreparedFrameAssets) -> PreparedFrameAssets:
        if not isinstance(prepared, PreparedFrameAssets):
            raise PresentationAssetPipelineError("poll_frame requires PreparedFrameAssets")
        if prepared.status in {FrameAssetStatus.STALE, FrameAssetStatus.BACKPRESSURED}:
            return prepared
        assets = dict(prepared.assets)
        fallbacks = dict(prepared.fallbacks)
        pending: list[str] = []
        stale = False
        commands = {command.node_id: command for command in prepared.frame.commands}

        for node_id, handle in prepared.handles.items():
            if node_id in assets or node_id in fallbacks:
                continue
            outcome = self.coordinator.poll(handle)
            if outcome.status is AssetLoadStatus.PENDING:
                pending.append(node_id)
                continue
            if outcome.status is AssetLoadStatus.STALE:
                stale = True
                continue
            if outcome.status in {AssetLoadStatus.FAILED, AssetLoadStatus.CANCELLED}:
                command = commands[node_id]
                fallback = outcome.fallback
                fallbacks[node_id] = self._fallback(
                    command,
                    fallback.reason if fallback is not None else "asset unavailable",
                    fallback.error_code if fallback is not None and fallback.error_code else outcome.status.value.upper(),
                    fallback.alt_text if fallback is not None else handle.alt_text,
                )
                continue
            try:
                decoded = outcome.decoded_image
                if not isinstance(decoded, DecodedImage):
                    raise PresentationAssetPipelineError("READY asset has no DecodedImage")
                if decoded.pixel_format is not DecodedPixelFormat.RGBA8_UNPREMULTIPLIED:
                    raise PresentationAssetPipelineError("decoded asset pixel format is not unpremultiplied RGBA8")
                source_space = ColorSpaceId.parse(decoded.source_color_space)
                source = ColorBuffer(
                    decoded.width, decoded.height, decoded.rgba8,
                    source_space, AlphaMode.STRAIGHT,
                )
                current_prepared_bytes = sum(
                    len(item.pixels.rgba8) for item in assets.values()
                )
                if (current_prepared_bytes + len(source.rgba8)
                        > prepared.prepared_byte_limit):
                    raise PresentationAssetPipelineError(
                        "prepared frame pixel byte budget exhausted"
                    )
                transformed = self.color_transform.transform(
                    source, self.working_space, self.working_alpha_mode,
                ).buffer
                command = commands[node_id]
                asset = command.asset
                assets[node_id] = PreparedAsset(
                    node_id, command.bounds, command.clip, command.opacity,
                    command.z_index, transformed,
                    (asset.alt_text or handle.alt_text) if asset is not None else handle.alt_text,
                )
            except (ColorTransformError, PresentationAssetPipelineError) as exc:
                fallbacks[node_id] = self._fallback(
                    commands[node_id], str(exc), type(exc).__name__, handle.alt_text,
                )

        if stale:
            status = FrameAssetStatus.STALE
            pending = []
        elif pending:
            status = FrameAssetStatus.PENDING
        elif fallbacks:
            status = FrameAssetStatus.READY_WITH_FALLBACK
        else:
            status = FrameAssetStatus.READY
        return PreparedFrameAssets(
            prepared.application_id, prepared.scene_key, prepared.frame,
            prepared.handles, assets, fallbacks, tuple(sorted(pending)), status,
            prepared.prepared_byte_limit,
        )

    def release_frame(self, prepared: PreparedFrameAssets) -> int:
        if not isinstance(prepared, PreparedFrameAssets):
            raise PresentationAssetPipelineError("release_frame requires PreparedFrameAssets")
        released = sum(1 for handle in prepared.handles.values()
                       if self.coordinator.release(handle))
        try:
            self.coordinator.forget_scene(prepared.scene_key)
        except AssetAsyncError:
            # Another generation may still own leases in the legacy shared scene scope.
            # Frame-scoped supervisor scopes never share this slot.
            pass
        return released

    def forget_scene(self, application_id: str, scene_id: str,
                     *, lease_scope_id: str | None = None) -> bool:
        return self.coordinator.forget_scene(
            self._scene_key(application_id, scene_id, lease_scope_id))


__all__ = [
    "PresentationAssetPipelineError", "FrameAssetStatus", "PresentationAssetLimits", "PreparedAsset",
    "PreparedAssetFallback", "PreparedFrameAssets", "PresentationAssetPreparer",
]
