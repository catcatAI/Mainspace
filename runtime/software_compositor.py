"""Single-window, in-process CPU software composition behind a shared freshness gate.

This is a bounded reference output, not a physical display backend.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from threading import RLock

from runtime.composition_freshness import CompositionFreshnessBusy
from runtime.compositor_domain import CompositorDomain
from runtime.presentation import Rect
from runtime.presentation_supervisor import AppPresentationState, AppVisualStatus
from runtime.rasterizer import PixelSurface, RasterCommand, RasterError, SoftwareRasterizer, Transform2D
from runtime.scene import DrawCommand, SceneFrame
from runtime.spatial_contracts import AppRuntimeState, WindowLifecycle, WindowVisibility
from runtime.shell_composition import ShellDisplayComposition, WindowProjection


class SoftwareCompositionStatus(str, Enum):
    PUBLISHED = "published"
    UNAVAILABLE = "unavailable"
    REJECTED_MULTI_WINDOW = "rejected_multi_window"
    REJECTED = "rejected"
    BUSY = "busy"


@dataclass(frozen=True)
class SoftwareOutput:
    transaction_id: str
    shell_revision: int
    mapping_revision: int
    presentation_generation: int
    application_id: str
    window_ref: object
    frame_scene_id: str
    frame_generation: int
    surface: PixelSurface


@dataclass(frozen=True)
class SoftwareCompositionResult:
    status: SoftwareCompositionStatus
    reason: str
    output: SoftwareOutput | None


class SoftwareCompositor:
    """Synchronous single-window compositor with one retained Software Output LKG."""

    def __init__(self, domain: CompositorDomain, *, rasterizer: SoftwareRasterizer | None = None):
        if not isinstance(domain, CompositorDomain):
            raise ValueError("domain must be a validated CompositorDomain")
        if rasterizer is not None and not isinstance(rasterizer, SoftwareRasterizer):
            raise ValueError("rasterizer must be SoftwareRasterizer")
        self.domain = domain
        self.rasterizer = rasterizer or SoftwareRasterizer()
        self._lock = RLock()
        self._last_known_good: SoftwareOutput | None = None
        self._sequence = 0

    @property
    def last_known_good(self) -> SoftwareOutput | None:
        with self._lock:
            return self._last_known_good

    @staticmethod
    def _transform_point(x, y, mapping, projection):
        d = mapping.descriptor
        scale = d.scale_numerator / d.scale_denominator
        u = (projection.geometry.x + x - mapping.viewport.x) * scale
        v = (projection.geometry.y + y - mapping.viewport.y) * scale
        sw, sh = d.viewport_width * scale, d.viewport_height * scale
        if d.rotation == 0:
            return u, v
        if d.rotation == 90:
            return sh - v, u
        if d.rotation == 180:
            return sw - u, sh - v
        return v, sw - u

    @staticmethod
    def _display_point(x, y, mapping):
        d = mapping.descriptor
        scale = d.scale_numerator / d.scale_denominator
        u = (x - mapping.viewport.x) * scale
        v = (y - mapping.viewport.y) * scale
        sw, sh = d.viewport_width * scale, d.viewport_height * scale
        if d.rotation == 0:
            return u, v
        if d.rotation == 90:
            return sh - v, u
        if d.rotation == 180:
            return sw - u, sh - v
        return v, sw - u

    @classmethod
    def _transform_rect(cls, rect, mapping, projection):
        corners = (
            cls._transform_point(rect.x, rect.y, mapping, projection),
            cls._transform_point(rect.x + rect.width, rect.y, mapping, projection),
            cls._transform_point(rect.x, rect.y + rect.height, mapping, projection),
            cls._transform_point(rect.x + rect.width, rect.y + rect.height, mapping, projection),
        )
        xs, ys = [p[0] for p in corners], [p[1] for p in corners]
        return Rect(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))

    @classmethod
    def _affine(cls, mapping, projection):
        p0 = cls._transform_point(0, 0, mapping, projection)
        px = cls._transform_point(1, 0, mapping, projection)
        py = cls._transform_point(0, 1, mapping, projection)
        return Transform2D(px[0] - p0[0], px[1] - p0[1],
                           py[0] - p0[0], py[1] - p0[1], p0[0], p0[1])

    @staticmethod
    def _intersect(a: Rect, b: Rect) -> Rect | None:
        left, top = max(a.x, b.x), max(a.y, b.y)
        right = min(a.x + a.width, b.x + b.width)
        bottom = min(a.y + a.height, b.y + b.height)
        if right <= left or bottom <= top:
            return None
        return Rect(left, top, right - left, bottom - top)

    def compose(self, display_id: str, *, scene_extent: Rect,
                raster_width: int, raster_height: int) -> SoftwareCompositionResult:
        if not isinstance(scene_extent, Rect) or scene_extent.x != 0 or scene_extent.y != 0:
            return SoftwareCompositionResult(SoftwareCompositionStatus.REJECTED,
                                             "scene extent must start at (0,0)", None)
        if (isinstance(raster_width, bool) or not isinstance(raster_width, int)
                or isinstance(raster_height, bool) or not isinstance(raster_height, int)
                or raster_width < 1 or raster_height < 1):
            return SoftwareCompositionResult(SoftwareCompositionStatus.REJECTED,
                                             "raster dimensions must be positive integers", None)
        gate = self.domain.gate
        try:
            with gate.hold():
                wm_state = self.domain.window_manager.snapshot()
                shell = self.domain.shell_composition.snapshot()
                mapping_state = self.domain.display_mapping.snapshot()
                presentation = self.domain.presentation.snapshot()
                if shell is None:
                    return SoftwareCompositionResult(SoftwareCompositionStatus.UNAVAILABLE,
                                                     "no accepted Shell composition", None)
                mapping = mapping_state.snapshot(display_id)
                if mapping is None or not mapping.available:
                    return SoftwareCompositionResult(SoftwareCompositionStatus.UNAVAILABLE,
                                                     "display mapping is unavailable", None)
                matching_displays = tuple(d for d in shell.displays
                    if isinstance(d, ShellDisplayComposition)
                    and d.mapping == mapping.ref
                    and d.mapping_owner_generation == mapping.owner_generation
                    and d.mapping_revision == mapping.revision)
                if not matching_displays:
                    return SoftwareCompositionResult(SoftwareCompositionStatus.UNAVAILABLE,
                                                     "Shell display does not bind exact mapping snapshot", None)
                if len(matching_displays) != 1:
                    return SoftwareCompositionResult(SoftwareCompositionStatus.REJECTED,
                                                     "Shell snapshot contains duplicate exact display bindings", None)
                display = matching_displays[0]
                if (display.window_owner != wm_state.window_owner
                        or display.window_owner_generation != wm_state.window_owner_generation
                        or display.source_revision != wm_state.revision):
                    return SoftwareCompositionResult(SoftwareCompositionStatus.REJECTED,
                                                     "Shell composition is stale against WindowManager", None)
                if (not isinstance(display.projections, tuple)
                        or any(not isinstance(p, WindowProjection)
                               or not isinstance(p.composition_eligible, bool)
                               or not isinstance(p.visibility, WindowVisibility)
                               or not isinstance(p.app_runtime_state, AppRuntimeState)
                               or not isinstance(p.lifecycle, WindowLifecycle)
                               for p in display.projections)):
                    return SoftwareCompositionResult(SoftwareCompositionStatus.REJECTED,
                                                     "Shell projections contain malformed eligibility state", None)
                eligible = tuple(p for p in display.projections if
                    p.composition_eligible is True
                    and p.visibility is WindowVisibility.VISIBLE
                    and p.app_runtime_state is AppRuntimeState.RUNNING
                    and p.lifecycle is WindowLifecycle.READY)
                if not eligible:
                    return SoftwareCompositionResult(SoftwareCompositionStatus.UNAVAILABLE,
                                                     "no eligible application window", None)
                if len(eligible) != 1:
                    return SoftwareCompositionResult(SoftwareCompositionStatus.REJECTED_MULTI_WINDOW,
                                                     "first slice accepts exactly one eligible window", None)
                projection = eligible[0]
                if (projection.window_owner != display.window_owner
                        or projection.window_owner_generation != display.window_owner_generation
                        or projection.source_revision != display.source_revision):
                    return SoftwareCompositionResult(SoftwareCompositionStatus.REJECTED,
                                                     "WindowProjection source binding differs from Shell display", None)
                if (projection.geometry.mapping != mapping.ref
                        or projection.geometry.space_id != mapping.descriptor.space_id
                        or projection.geometry.space_id != mapping.viewport.space_id):
                    return SoftwareCompositionResult(SoftwareCompositionStatus.REJECTED,
                                                     "window geometry does not match mapping space", None)
                state = presentation.applications.get(projection.app_instance.application_id)
                if (state is None or not isinstance(state, AppPresentationState)
                        or state.status is not AppVisualStatus.RUNNING
                        or state.fallback is not None or state.last_known_good is None):
                    return SoftwareCompositionResult(SoftwareCompositionStatus.UNAVAILABLE,
                                                     "no healthy retained application frame", None)
                if presentation.shell.visible and any(
                    item.fallback is not None for item in presentation.applications.values()
                ):
                    return SoftwareCompositionResult(SoftwareCompositionStatus.REJECTED,
                                                     "system fallback surface requires a separate compositor layer", None)
                frame = state.last_known_good
                if not isinstance(frame, SceneFrame):
                    return SoftwareCompositionResult(SoftwareCompositionStatus.REJECTED,
                                                     "retained presentation value is not a SceneFrame", None)
                if scene_extent.width != projection.geometry.width or scene_extent.height != projection.geometry.height:
                    return SoftwareCompositionResult(SoftwareCompositionStatus.REJECTED,
                                                     "scene extent must exactly match projected window size", None)
                commands = []
                transform = self._affine(mapping, projection)
                safe_points = (
                    self._display_point(mapping.safe_area.x, mapping.safe_area.y, mapping),
                    self._display_point(mapping.safe_area.x + mapping.safe_area.width, mapping.safe_area.y, mapping),
                    self._display_point(mapping.safe_area.x, mapping.safe_area.y + mapping.safe_area.height, mapping),
                    self._display_point(mapping.safe_area.x + mapping.safe_area.width,
                                        mapping.safe_area.y + mapping.safe_area.height, mapping),
                )
                safe = Rect(min(p[0] for p in safe_points), min(p[1] for p in safe_points),
                            max(p[0] for p in safe_points) - min(p[0] for p in safe_points),
                            max(p[1] for p in safe_points) - min(p[1] for p in safe_points))
                window = self._transform_rect(Rect(0, 0, projection.geometry.width,
                                                    projection.geometry.height), mapping, projection)
                safe_clip = self._intersect(safe, window)
                target_clip = self._intersect(safe_clip, Rect(0, 0, raster_width, raster_height)) if safe_clip else None
                for item in frame.commands:
                    if (not isinstance(item, DrawCommand) or item.asset is not None
                            or item.shaped_text is not None or item.fill_color is None):
                        return SoftwareCompositionResult(SoftwareCompositionStatus.REJECTED,
                                                         "only solid-color rectangle commands are supported", None)
                    b = item.bounds
                    if (b.x < 0 or b.y < 0 or b.x + b.width > scene_extent.width
                            or b.y + b.height > scene_extent.height):
                        return SoftwareCompositionResult(SoftwareCompositionStatus.REJECTED,
                                                         "command bounds exceed explicit scene extent", None)
                    if item.clip is not None and (
                            item.clip.x < 0 or item.clip.y < 0
                            or item.clip.x + item.clip.width > scene_extent.width
                            or item.clip.y + item.clip.height > scene_extent.height):
                        return SoftwareCompositionResult(SoftwareCompositionStatus.REJECTED,
                                                         "command clip exceeds explicit scene extent", None)
                    if target_clip is None:
                        continue
                    clip = target_clip
                    if item.clip is not None:
                        clip = self._intersect(clip, self._transform_rect(item.clip, mapping, projection))
                        if clip is None:
                            continue
                    commands.append(RasterCommand(item.node_id, b, item.fill_color,
                                                  item.z_index, item.opacity, transform, clip))
                scale = mapping.descriptor.scale_numerator / mapping.descriptor.scale_denominator
                logical_w = mapping.descriptor.viewport_width * scale
                logical_h = mapping.descriptor.viewport_height * scale
                expected_w, expected_h = ((math.ceil(logical_w), math.ceil(logical_h))
                    if mapping.descriptor.rotation in (0, 180)
                    else (math.ceil(logical_h), math.ceil(logical_w)))
                if (raster_width, raster_height) != (expected_w, expected_h):
                    return SoftwareCompositionResult(SoftwareCompositionStatus.REJECTED,
                                                     "raster dimensions do not match DisplayMapping-derived target", None)
                pixels = self.rasterizer.render(raster_width, raster_height, tuple(commands))
                if gate.deadline_exceeded():
                    return SoftwareCompositionResult(
                        SoftwareCompositionStatus.BUSY,
                        "composition freshness hold deadline exceeded before publication", None)
                self._sequence += 1
                output = SoftwareOutput(
                    f"software-output-{self._sequence}", shell.composition_revision,
                    mapping.revision, presentation.generation,
                    projection.app_instance.application_id, projection.target,
                    frame.scene_id, frame.generation, pixels)
                with self._lock:
                    self._last_known_good = output
                return SoftwareCompositionResult(SoftwareCompositionStatus.PUBLISHED,
                                                 "single-window CPU Software Output published", output)
        except CompositionFreshnessBusy as exc:
            return SoftwareCompositionResult(SoftwareCompositionStatus.BUSY, str(exc), None)
        except RasterError as exc:
            return SoftwareCompositionResult(SoftwareCompositionStatus.REJECTED, str(exc), None)


__all__ = ["SoftwareCompositionStatus", "SoftwareOutput",
           "SoftwareCompositionResult", "SoftwareCompositor"]
