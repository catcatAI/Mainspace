"""Bounded injected glyph-mask provider; no native font rasterizer or OS calls."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from runtime.text_shaping import GlyphRun, ShapedText


class GlyphMaskError(ValueError):
    pass


class GlyphMaskBudgetExceeded(GlyphMaskError):
    pass


@dataclass(frozen=True)
class GlyphMask:
    width: int
    height: int
    coverage: bytes
    bearing_x: float = 0.0
    bearing_y: float = 0.0

    def __post_init__(self) -> None:
        if (isinstance(self.width, bool) or not isinstance(self.width, int) or self.width < 1
                or isinstance(self.height, bool) or not isinstance(self.height, int) or self.height < 1):
            raise GlyphMaskError("glyph mask dimensions must be positive integers")
        if not isinstance(self.coverage, bytes) or len(self.coverage) != self.width * self.height:
            raise GlyphMaskError("glyph mask coverage must contain exactly width*height bytes")
        for name in ("bearing_x", "bearing_y"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise GlyphMaskError(f"{name} must be a finite number")
            import math
            if not math.isfinite(value):
                raise GlyphMaskError(f"{name} must be a finite number")


@dataclass(frozen=True)
class GlyphMaskLimits:
    max_glyphs: int = 4096
    max_dimension: int = 256
    max_total_pixels: int = 4 * 1024 * 1024
    max_total_bytes: int = 4 * 1024 * 1024

    def __post_init__(self) -> None:
        for name in ("max_glyphs", "max_dimension", "max_total_pixels", "max_total_bytes"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise GlyphMaskError(f"{name} must be a positive integer")


class GlyphMaskProvider(Protocol):
    def rasterize(self, font_asset_id: str, font_version: str,
                  font_content_hash: str, glyph_id: int,
                  pixel_size: float) -> GlyphMask:
        """Return a single-channel coverage mask for one already-shaped glyph."""
        ...


@dataclass(frozen=True)
class PositionedGlyphMask:
    mask: GlyphMask
    x: float
    y: float
    advance_x: float
    advance_y: float
    glyph_id: int
    font_asset_id: str
    source_cluster_start: int
    source_cluster_end: int


@dataclass(frozen=True)
class PreparedGlyphMasks:
    source_text_hash: str
    glyphs: tuple[PositionedGlyphMask, ...]
    total_pixels: int
    total_bytes: int
    work_units: int


class GlyphMaskService:
    def __init__(self, provider: GlyphMaskProvider, *,
                 limits: GlyphMaskLimits | None = None) -> None:
        if not callable(getattr(provider, "rasterize", None)):
            raise GlyphMaskError("provider must implement rasterize")
        if limits is not None and not isinstance(limits, GlyphMaskLimits):
            raise GlyphMaskError("limits must be GlyphMaskLimits")
        self.provider = provider
        self.limits = limits or GlyphMaskLimits()

    def prepare(self, shaped: ShapedText, *, x: float = 0.0, baseline_y: float = 0.0,
                font_size_px: float = 16.0, line_height_px: float | None = None) -> PreparedGlyphMasks:
        import math
        if not isinstance(shaped, ShapedText):
            raise GlyphMaskError("prepare requires ShapedText")
        for name, value in (("x", x), ("baseline_y", baseline_y), ("font_size_px", font_size_px)):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise GlyphMaskError(f"{name} must be finite")
        if font_size_px <= 0:
            raise GlyphMaskError("font_size_px must be positive")
        if line_height_px is not None and (isinstance(line_height_px, bool) or
                not isinstance(line_height_px, (int, float)) or not math.isfinite(line_height_px) or line_height_px <= 0):
            raise GlyphMaskError("line_height_px must be finite and positive")
        if shaped.glyph_count > self.limits.max_glyphs:
            raise GlyphMaskBudgetExceeded("glyph count exceeds mask budget")
        positioned = []
        total_pixels = total_bytes = work_units = 0
        pen_x, pen_y = float(x), float(baseline_y)
        for run in shaped.glyph_runs:
            for glyph in run.glyphs:
                try:
                    mask = self.provider.rasterize(run.font_asset_id, run.font_version,
                        run.font_content_hash, glyph.glyph_id, float(font_size_px))
                except Exception as exc:
                    raise GlyphMaskError("glyph mask provider failed") from exc
                if not isinstance(mask, GlyphMask):
                    raise GlyphMaskError("provider must return GlyphMask")
                if mask.width > self.limits.max_dimension or mask.height > self.limits.max_dimension:
                    raise GlyphMaskBudgetExceeded("glyph mask dimensions exceed budget")
                pixels = mask.width * mask.height
                total_pixels += pixels
                total_bytes += len(mask.coverage)
                work_units += pixels
                if total_pixels > self.limits.max_total_pixels or total_bytes > self.limits.max_total_bytes:
                    raise GlyphMaskBudgetExceeded("aggregate glyph mask budget exceeded")
                positioned.append(PositionedGlyphMask(mask,
                    pen_x + glyph.offset_x + mask.bearing_x,
                    pen_y - glyph.offset_y - mask.bearing_y,
                    glyph.advance_x, glyph.advance_y,
                    glyph.glyph_id, run.font_asset_id, glyph.cluster_start, glyph.cluster_end))
                pen_x += glyph.advance_x
                pen_y += glyph.advance_y
        return PreparedGlyphMasks(shaped.source_text_hash, tuple(positioned),
                                  total_pixels, total_bytes, work_units)


__all__ = ["GlyphMaskError", "GlyphMaskBudgetExceeded", "GlyphMask", "GlyphMaskLimits",
           "GlyphMaskProvider", "PositionedGlyphMask", "PreparedGlyphMasks", "GlyphMaskService"]
