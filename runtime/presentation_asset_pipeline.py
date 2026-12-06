"""Frame-scoped async asset preparation; no rendering or display calls."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Mapping

from runtime.asset_async import (
    AssetAsyncCoordinator, AssetAsyncStaleError, AssetLoadStatus,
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

    def __post_init__(self) -> None:
        if not isinstance(self.frame, SceneFrame):
            raise PresentationAssetPipelineError("prepared frame requires SceneFrame")
        object.__setattr__(self, "handles", MappingProxyType(dict(self.handles)))
        object.__setattr__(self, "assets", MappingProxyType(dict(self.assets)))
        object.__setattr__(self, "fallbacks", MappingProxyType(dict(self.fallbacks)))
        object.__setattr__(self, "pending_nodes", tuple(self.pending_nodes))
        if not isinstance(self.status, FrameAssetStatus):
            raise PresentationAssetPipelineError("invalid prepared frame status")


class PresentationAssetPreparer:
    """Resolve frame assets, retain async leases and convert READY pixels to working space."""

    def __init__(self, catalog: AssetCatalog, coordinator: AssetAsyncCoordinator,
                 color_transform: ColorTransformService, *,
                 working_space: ColorSpaceId = ColorSpaceId.LINEAR_SRGB,
                 working_alpha_mode: AlphaMode = AlphaMode.PREMULTIPLIED) -> None:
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
        self.catalog = catalog
        self.coordinator = coordinator
        self.color_transform = color_transform
        self.working_space = working_space
        self.working_alpha_mode = working_alpha_mode

    @staticmethod
    def _scene_key(application_id: str, scene_id: str) -> str:
        if not isinstance(application_id, str) or not application_id.strip():
            raise PresentationAssetPipelineError("application_id is required")
        if not isinstance(scene_id, str) or not scene_id.strip():
            raise PresentationAssetPipelineError("scene_id is required")
        key = f"{application_id}:{scene_id}"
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

    def begin_frame(self, application_id: str, frame: SceneFrame) -> PreparedFrameAssets:
        if not isinstance(frame, SceneFrame):
            raise PresentationAssetPipelineError("frame must be SceneFrame")
        if not isinstance(frame.commands, tuple) or any(
            not isinstance(command, DrawCommand) for command in frame.commands
        ):
            raise PresentationAssetPipelineError("frame commands must be a tuple of DrawCommand values")
        scene_key = self._scene_key(application_id, frame.scene_id)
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

        handles: dict[str, AssetRequestHandle] = {}
        fallbacks: dict[str, PreparedAssetFallback] = {}
        for command in unique_commands:
            if command.asset is None:
                continue
            manifest = None
            try:
                manifest = self.catalog.resolve_ref(command.asset)
                handle = self.coordinator.submit(
                    manifest, scene_id=scene_key,
                    scene_generation=frame.generation,
                    consumer_id=command.node_id,
                )
                handles[command.node_id] = handle
            except AssetError as exc:
                fallbacks[command.node_id] = self._fallback(
                    command, str(exc), type(exc).__name__,
                    manifest.alt_text if manifest is not None else None,
                )

        # If no request was admitted, this frame is either asset-free or consists
        # entirely of explicit fallbacks. Fence older async work only after that
        # outcome is known. Successful submit() calls publish newer generations
        # after their own admission checks, so a rejected request cannot stale the
        # previously admitted generation.
        if not handles and frame.generation > 0:
            try:
                self.coordinator.advance_scene_generation(scene_key, frame.generation)
            except AssetError as exc:
                raise PresentationAssetPipelineError(str(exc)) from exc

        pending = tuple(sorted(handles))
        status = FrameAssetStatus.PENDING if pending else (
            FrameAssetStatus.READY_WITH_FALLBACK if fallbacks else FrameAssetStatus.READY
        )
        return PreparedFrameAssets(
            application_id, scene_key, frame, handles, {}, fallbacks, pending, status,
        )

    def pump(self, budget: ResourceBudget):
        """Advance cooperative asset work; never performs decode in this method."""
        return self.coordinator.pump(budget)

    def poll_frame(self, prepared: PreparedFrameAssets) -> PreparedFrameAssets:
        if not isinstance(prepared, PreparedFrameAssets):
            raise PresentationAssetPipelineError("poll_frame requires PreparedFrameAssets")
        if prepared.status is FrameAssetStatus.STALE:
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
        )

    def release_frame(self, prepared: PreparedFrameAssets) -> int:
        if not isinstance(prepared, PreparedFrameAssets):
            raise PresentationAssetPipelineError("release_frame requires PreparedFrameAssets")
        return sum(1 for handle in prepared.handles.values()
                   if self.coordinator.release(handle))

    def forget_scene(self, application_id: str, scene_id: str) -> bool:
        return self.coordinator.forget_scene(self._scene_key(application_id, scene_id))


__all__ = [
    "PresentationAssetPipelineError", "FrameAssetStatus", "PreparedAsset",
    "PreparedAssetFallback", "PreparedFrameAssets", "PresentationAssetPreparer",
]
