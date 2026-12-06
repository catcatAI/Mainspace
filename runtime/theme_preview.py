"""Bounded CPU-only Theme preview composition over existing SceneGraph/Rasterizer.

This is a deterministic preview harness, not a Theme installation lifecycle or UI.
It consumes immutable resolved snapshots and never opens files, CAS, devices or GPU.
"""
from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

from runtime.color_management import CPUColorTransformer, ColorTransformService
from runtime.presentation import Rect
from runtime.rasterizer import PixelSurface, RasterLimits, SoftwareRasterizer
from runtime.scene import SceneFrame, SceneGraph, SceneNode
from runtime.theme import ResolvedThemeSnapshot
from runtime.theme_adapters import (
    ThemeColorAdapter, ThemeMotionAdapter, ThemeMotionPlan,
    ThemeStateAdapter, ThemeStateSemantics,
)


class ThemePreviewError(ValueError):
    pass


@dataclass(frozen=True)
class ThemeCPUPreviewResult:
    theme_id: str
    theme_version: str
    frame: SceneFrame
    surface: PixelSurface
    states: tuple[ThemeStateSemantics, ...]
    motion: ThemeMotionPlan
    resolved_colors: Mapping[str, tuple[int, int, int, int]]


class ThemeCPUPreview:
    """Compose a small, fixed semantic fixture and rasterize it in memory."""

    COLOR_TOKENS = (
        "color.surface.canvas", "color.surface.panel", "color.content.primary",
        "color.state.focus", "color.state.error",
    )
    STATE_TOKENS = ("state.focus", "state.error", "state.recovery")
    MOTION_TOKEN = "motion.transition.standard"

    def __init__(self, *, width: int = 96, height: int = 64,
                 rasterizer: SoftwareRasterizer | None = None) -> None:
        if (isinstance(width, bool) or not isinstance(width, int) or not 1 <= width <= 512
                or isinstance(height, bool) or not isinstance(height, int) or not 1 <= height <= 512):
            raise ThemePreviewError("preview dimensions must be integers within 1..512")
        self.width = width
        self.height = height
        self.rasterizer = rasterizer or SoftwareRasterizer(limits=RasterLimits(
            max_width=512, max_height=512, max_pixels=512 * 512,
            max_bytes=512 * 512 * 4, max_working_bytes=512 * 512 * 8,
            max_commands=32, max_pixel_operations=512 * 512 * 8,
        ))
        self.colors = ThemeColorAdapter(ColorTransformService(CPUColorTransformer()))
        self.states = ThemeStateAdapter()
        self.motion = ThemeMotionAdapter()

    def render(self, snapshot: ResolvedThemeSnapshot, *,
               reduced_motion: bool = False) -> ThemeCPUPreviewResult:
        if not isinstance(snapshot, ResolvedThemeSnapshot):
            raise ThemePreviewError("preview requires a resolved immutable Theme snapshot")
        try:
            colors = {token_id: self.colors.resolve(snapshot, token_id).scene_rgba()
                      for token_id in self.COLOR_TOKENS}
            states = tuple(self.states.resolve(snapshot, token_id)
                           for token_id in self.STATE_TOKENS)
            motion = self.motion.resolve(snapshot, self.MOTION_TOKEN,
                                         reduced_motion=reduced_motion)
        except Exception as exc:
            raise ThemePreviewError("Theme preview token resolution failed") from exc

        # Geometry is deliberately a fixed logical-pixel preview fixture. It does
        # not query display density or claim to validate responsive layout.
        graph = SceneGraph(f"theme-preview:{snapshot.theme_id}", max_nodes=8,
                           max_asset_bytes=0, max_depth=4)
        graph.add(SceneNode("canvas", Rect(0, 0, self.width, self.height),
                            fill_color=colors["color.surface.canvas"]))
        inset = max(2, min(8, self.width // 12, self.height // 8))
        panel_width = max(1, self.width - inset * 2)
        panel_height = max(1, self.height - inset * 2)
        graph.add(SceneNode("panel", Rect(inset, inset, panel_width, panel_height),
                            parent_id="canvas", fill_color=colors["color.surface.panel"],
                            z_index=1))
        stroke = max(1, min(3, self.width // 48))
        content_width = max(1, min(panel_width - stroke * 4, 24))
        graph.add(SceneNode("content-cue", Rect(inset + stroke * 2,
                                               inset + stroke * 3,
                                               content_width, stroke * 2),
                            parent_id="canvas", fill_color=colors["color.content.primary"],
                            z_index=2))
        graph.add(SceneNode("focus-cue", Rect(inset + stroke, inset + stroke,
                                               max(1, panel_width - stroke * 2), stroke),
                            parent_id="canvas", fill_color=colors["color.state.focus"],
                            z_index=3))
        error_y = min(self.height - 1, inset + panel_height - stroke - 1)
        graph.add(SceneNode("error-cue", Rect(inset + stroke, error_y,
                                               max(1, min(panel_width - stroke * 2, 12)), stroke),
                            parent_id="canvas", fill_color=colors["color.state.error"],
                            z_index=4))
        frame = graph.compile()
        surface = self.rasterizer.render_scene(self.width, self.height, frame)
        return ThemeCPUPreviewResult(
            snapshot.theme_id, snapshot.theme_version, frame, surface, states,
            motion, MappingProxyType(dict(colors)),
        )
