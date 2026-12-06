"""Bounded logical-text to glyph-run contract; no font parser or raster backend."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
import re
from typing import Protocol

from runtime.assets import AssetLicensePolicy, AssetManifest


_HASH = re.compile(r"^[0-9a-f]{64}$")
_FONT_MEDIA_TYPES = frozenset({"font/ttf", "font/otf", "font/woff2"})
_FEATURE_TAG = re.compile(r"^[A-Za-z0-9]{4}$")
_LANGUAGE_TAG = re.compile(r"^[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*$")
_SCRIPT_TAG = re.compile(r"^[A-Za-z]{4}$")


class TextShapeError(ValueError):
    pass


class TextShapeBudgetExceeded(TextShapeError):
    pass


@dataclass(frozen=True)
class FontFaceRef:
    manifest: AssetManifest
    family: str
    weight: int = 400
    style: str = "normal"

    def __post_init__(self) -> None:
        if not isinstance(self.manifest, AssetManifest):
            raise TextShapeError("font manifest must be AssetManifest")
        if self.manifest.media_type not in _FONT_MEDIA_TYPES:
            raise TextShapeError("font asset media type must be TTF, OTF or WOFF2")
        if self.manifest.byte_length < 1:
            raise TextShapeError("font asset byte length must be positive")
        if not isinstance(self.family, str) or not self.family.strip():
            raise TextShapeError("font family is required")
        if (isinstance(self.weight, bool) or not isinstance(self.weight, int)
                or not 1 <= self.weight <= 1000):
            raise TextShapeError("font weight must be an integer from 1 to 1000")
        if not isinstance(self.style, str) or self.style not in {"normal", "italic", "oblique"}:
            raise TextShapeError("unsupported font style")


@dataclass(frozen=True)
class TextRun:
    text: str
    font: FontFaceRef
    font_size_px: float = 16.0
    language: str = "und"
    script: str = "Zyyy"
    direction: str = "ltr"
    features: tuple[tuple[str, int], ...] = ()
    fallback_fonts: tuple[FontFaceRef, ...] = ()
    letter_spacing_px: float = 0.0
    line_height_px: float | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.text, str):
            raise TextShapeError("text must be str")
        if not isinstance(self.font, FontFaceRef):
            raise TextShapeError("font must be FontFaceRef")
        if not isinstance(self.fallback_fonts, tuple):
            raise TextShapeError("fallback_fonts must be an immutable tuple")
        if any(not isinstance(font, FontFaceRef) for font in self.fallback_fonts):
            raise TextShapeError("fallback_fonts must contain FontFaceRef values")
        if not isinstance(self.features, tuple):
            raise TextShapeError("features must be an immutable tuple")
        if any(not isinstance(item, tuple) or len(item) != 2 for item in self.features):
            raise TextShapeError("features must contain (tag, value) pairs")
        if (isinstance(self.font_size_px, bool)
                or not isinstance(self.font_size_px, (int, float))
                or not math.isfinite(self.font_size_px) or self.font_size_px <= 0):
            raise TextShapeError("font_size_px must be finite and positive")
        if (isinstance(self.letter_spacing_px, bool)
                or not isinstance(self.letter_spacing_px, (int, float))
                or not math.isfinite(self.letter_spacing_px)):
            raise TextShapeError("letter_spacing_px must be finite")
        if self.line_height_px is not None and (
            isinstance(self.line_height_px, bool)
            or not isinstance(self.line_height_px, (int, float))
            or not math.isfinite(self.line_height_px) or self.line_height_px <= 0
        ):
            raise TextShapeError("line_height_px must be finite and positive")

    @property
    def source_text_hash(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8", errors="strict")).hexdigest()


@dataclass(frozen=True)
class ShapedGlyph:
    glyph_id: int
    cluster_start: int
    cluster_end: int
    advance_x: float
    advance_y: float = 0.0
    offset_x: float = 0.0
    offset_y: float = 0.0

    def __post_init__(self) -> None:
        if (isinstance(self.glyph_id, bool) or not isinstance(self.glyph_id, int)
                or not 0 <= self.glyph_id <= 0xFFFFFFFF):
            raise TextShapeError("glyph_id must be a uint32")
        for name in ("cluster_start", "cluster_end"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise TextShapeError(f"{name} must be a non-negative integer")
        if self.cluster_start >= self.cluster_end:
            raise TextShapeError("glyph cluster range must be non-empty and half-open")
        for name in ("advance_x", "advance_y", "offset_x", "offset_y"):
            value = getattr(self, name)
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value)):
                raise TextShapeError(f"{name} must be finite")


@dataclass(frozen=True)
class GlyphRun:
    font_asset_id: str
    font_version: str
    font_content_hash: str
    source_text_hash: str
    source_cluster_start: int
    source_cluster_end: int
    glyphs: tuple[ShapedGlyph, ...]
    ascent: float
    descent: float
    line_gap: float
    advance_x: float
    advance_y: float
    language: str
    script: str
    direction: str
    features: tuple[tuple[str, int], ...]
    work_units: int

    def __post_init__(self) -> None:
        for name in ("font_asset_id", "font_version", "language", "script", "direction"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value:
                raise TextShapeError(f"glyph run {name} is required")
        if (not isinstance(self.font_content_hash, str)
                or not _HASH.fullmatch(self.font_content_hash)):
            raise TextShapeError("glyph run font hash must be SHA-256")
        if (not isinstance(self.source_text_hash, str)
                or not _HASH.fullmatch(self.source_text_hash)):
            raise TextShapeError("glyph run source hash must be SHA-256")
        for name in ("source_cluster_start", "source_cluster_end"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise TextShapeError(f"{name} must be a non-negative integer")
        if self.source_cluster_start >= self.source_cluster_end:
            raise TextShapeError("glyph run source range must be non-empty and half-open")
        if not isinstance(self.glyphs, tuple):
            raise TextShapeError("glyphs must be an immutable tuple")
        if any(not isinstance(glyph, ShapedGlyph) for glyph in self.glyphs):
            raise TextShapeError("glyphs must contain ShapedGlyph values")
        if not isinstance(self.features, tuple):
            raise TextShapeError("glyph run features must be an immutable tuple")
        if any(not isinstance(item, tuple) or len(item) != 2 for item in self.features):
            raise TextShapeError("glyph run features must contain pairs")
        for name in ("ascent", "descent", "line_gap", "advance_x", "advance_y"):
            value = getattr(self, name)
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value)):
                raise TextShapeError(f"glyph run {name} must be finite")
        if self.ascent < 0 or self.descent > 0 or self.line_gap < 0:
            raise TextShapeError("glyph run vertical metrics have invalid signs")
        if isinstance(self.work_units, bool) or not isinstance(self.work_units, int) or self.work_units < 0:
            raise TextShapeError("work_units must be a non-negative integer")

    @property
    def estimated_output_bytes(self) -> int:
        """Fixed-width wire-accounting estimate, not Python heap-size measurement."""
        try:
            metadata = (
                self.font_asset_id.encode("utf-8") + self.font_version.encode("utf-8")
                + self.font_content_hash.encode("ascii") + self.source_text_hash.encode("ascii")
                + self.language.encode("ascii") + self.script.encode("ascii")
                + self.direction.encode("ascii")
            )
            feature_bytes = sum(len(tag.encode("ascii")) + 2 for tag, _ in self.features)
        except UnicodeEncodeError as exc:
            raise TextShapeError("glyph run metadata must use the declared ASCII identifiers") from exc
        return 64 + len(self.glyphs) * 48 + len(metadata) + feature_bytes


@dataclass(frozen=True)
class ShapedText:
    source_text_hash: str
    glyph_runs: tuple[GlyphRun, ...]

    def __post_init__(self) -> None:
        if (not isinstance(self.source_text_hash, str)
                or not _HASH.fullmatch(self.source_text_hash)):
            raise TextShapeError("shaped text source hash must be SHA-256")
        if not isinstance(self.glyph_runs, tuple):
            raise TextShapeError("glyph_runs must be an immutable tuple")
        if any(not isinstance(run, GlyphRun) for run in self.glyph_runs):
            raise TextShapeError("glyph_runs must contain GlyphRun values")

    @property
    def glyph_count(self) -> int:
        return sum(len(run.glyphs) for run in self.glyph_runs)

    @property
    def work_units(self) -> int:
        return sum(run.work_units for run in self.glyph_runs)

    @property
    def estimated_output_bytes(self) -> int:
        return 32 + sum(run.estimated_output_bytes for run in self.glyph_runs)


@dataclass(frozen=True)
class TextShapeLimits:
    max_input_utf8_bytes: int = 16 * 1024
    max_unicode_scalars: int = 4096
    max_glyphs: int = 8192
    max_runs: int = 32
    max_fallback_fonts: int = 8
    max_output_bytes: int = 512 * 1024
    max_work_units: int = 32768
    max_features: int = 32
    max_font_size_px: int = 512
    max_font_id_chars: int = 256
    max_font_version_chars: int = 128
    max_font_asset_bytes: int = 16 * 1024 * 1024
    max_font_family_chars: int = 128
    max_language_chars: int = 35
    max_letter_spacing_px: int = 256
    max_line_height_px: int = 1024

    def __post_init__(self) -> None:
        for name in (
            "max_input_utf8_bytes", "max_unicode_scalars", "max_glyphs", "max_runs",
            "max_fallback_fonts", "max_output_bytes", "max_work_units",
            "max_features", "max_font_size_px", "max_font_id_chars",
            "max_font_version_chars", "max_font_asset_bytes",
            "max_font_family_chars", "max_language_chars",
            "max_letter_spacing_px", "max_line_height_px",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise TextShapeError(f"{name} must be a positive integer")


class TextShaper(Protocol):
    def shape(self, run: TextRun, limits: TextShapeLimits) -> ShapedText:
        """Shape logical text into font-segmented glyph runs; no rasterization."""
        ...


class TextShapeService:
    def __init__(self, shaper: TextShaper, *,
                 limits: TextShapeLimits | None = None,
                 license_policy: AssetLicensePolicy | None = None) -> None:
        if not callable(getattr(shaper, "shape", None)):
            raise TextShapeError("shaper must provide shape(run, limits)")
        if limits is not None and not isinstance(limits, TextShapeLimits):
            raise TextShapeError("limits must be TextShapeLimits")
        if license_policy is not None and not isinstance(license_policy, AssetLicensePolicy):
            raise TextShapeError("license_policy must be AssetLicensePolicy")
        self.shaper = shaper
        self.limits = limits or TextShapeLimits()
        self.license_policy = license_policy or AssetLicensePolicy()

    def shape(self, run: TextRun) -> ShapedText:
        self._validate_input(run)
        try:
            result = self.shaper.shape(run, self.limits)
        except TextShapeError:
            raise
        except Exception as exc:
            raise TextShapeError("injected text shaper failed") from exc
        return self._validate_output(run, result)

    def _validate_input(self, run: TextRun) -> None:
        if not isinstance(run, TextRun):
            raise TextShapeError("shape requires TextRun")
        scalar_count = len(run.text)
        if scalar_count > self.limits.max_unicode_scalars:
            raise TextShapeBudgetExceeded("text exceeds Unicode scalar budget")
        try:
            encoded = run.text.encode("utf-8", errors="strict")
        except UnicodeEncodeError as exc:
            raise TextShapeError("text contains invalid Unicode scalar values") from exc
        if len(encoded) > self.limits.max_input_utf8_bytes:
            raise TextShapeBudgetExceeded("UTF-8 text input exceeds byte budget")
        if len(run.fallback_fonts) > self.limits.max_fallback_fonts:
            raise TextShapeBudgetExceeded("font fallback candidate count exceeds budget")
        fonts = (run.font,) + run.fallback_fonts
        for font in fonts:
            self.license_policy.check(font.manifest.license)
            if font.manifest.byte_length > self.limits.max_font_asset_bytes:
                raise TextShapeBudgetExceeded("font asset byte length exceeds budget")
        font_ids = [font.manifest.asset_id for font in fonts]
        if len(set(font_ids)) != len(font_ids):
            raise TextShapeError("font fallback candidates contain duplicate asset IDs")
        for font in fonts:
            if (len(font.manifest.asset_id) > self.limits.max_font_id_chars
                    or len(font.manifest.version) > self.limits.max_font_version_chars
                    or len(font.family) > self.limits.max_font_family_chars):
                raise TextShapeBudgetExceeded("font identity metadata exceeds budget")
        if run.font_size_px > self.limits.max_font_size_px:
            raise TextShapeBudgetExceeded("font size exceeds shaping budget")
        if abs(run.letter_spacing_px) > self.limits.max_letter_spacing_px:
            raise TextShapeBudgetExceeded("letter spacing exceeds shaping budget")
        if run.line_height_px is not None and run.line_height_px > self.limits.max_line_height_px:
            raise TextShapeBudgetExceeded("line height exceeds shaping budget")
        if (not isinstance(run.language, str) or len(run.language) > self.limits.max_language_chars
                or not _LANGUAGE_TAG.fullmatch(run.language)):
            raise TextShapeError("language must be a bounded BCP-47-like tag")
        if not isinstance(run.script, str) or not _SCRIPT_TAG.fullmatch(run.script):
            raise TextShapeError("script must be a four-letter ISO 15924-like tag")
        if not isinstance(run.direction, str) or run.direction not in {"ltr", "rtl", "ttb"}:
            raise TextShapeError("direction must be ltr, rtl or ttb")
        if len(run.features) > self.limits.max_features:
            raise TextShapeBudgetExceeded("OpenType feature count exceeds budget")
        tags: set[str] = set()
        for item in run.features:
            tag, value = item
            if not isinstance(tag, str) or not _FEATURE_TAG.fullmatch(tag):
                raise TextShapeError("OpenType feature tags must be four ASCII alphanumeric characters")
            if tag in tags:
                raise TextShapeError("OpenType feature tags must be unique")
            tags.add(tag)
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 65535:
                raise TextShapeError("OpenType feature values must be uint16")

    def _validate_output(self, run: TextRun, result: ShapedText) -> ShapedText:
        if not isinstance(result, ShapedText):
            raise TextShapeError("text shaper must return ShapedText")
        if result.source_text_hash != run.source_text_hash:
            raise TextShapeError("shaped text source hash mismatch")
        scalar_count = len(run.text)
        if scalar_count == 0:
            if result.glyph_runs:
                raise TextShapeError("empty source text cannot produce glyph runs")
        else:
            if not result.glyph_runs:
                raise TextShapeError("non-empty source text requires glyph runs")
            if len(result.glyph_runs) > self.limits.max_runs:
                raise TextShapeBudgetExceeded("glyph run count exceeds budget")

        allowed_fonts = (run.font,) + run.fallback_fonts
        expected_start = 0
        for glyph_run in result.glyph_runs:
            selected = next((font for font in allowed_fonts
                             if font.manifest.asset_id == glyph_run.font_asset_id), None)
            if selected is None:
                raise TextShapeError("glyph run selected a font outside the fallback chain")
            if (selected.manifest.version != glyph_run.font_version
                    or selected.manifest.content_hash != glyph_run.font_content_hash):
                raise TextShapeError("glyph run font identity mismatch")
            if (glyph_run.source_text_hash != run.source_text_hash
                    or glyph_run.language != run.language
                    or glyph_run.script != run.script
                    or glyph_run.direction != run.direction
                    or glyph_run.features != run.features):
                raise TextShapeError("glyph run shaping context does not match TextRun")
            if glyph_run.source_cluster_start != expected_start:
                raise TextShapeError("glyph run source ranges must form an ordered contiguous partition")
            if glyph_run.source_cluster_end > scalar_count:
                raise TextShapeError("glyph run source range exceeds source text")
            for glyph in glyph_run.glyphs:
                if (glyph.cluster_start < glyph_run.source_cluster_start
                        or glyph.cluster_end > glyph_run.source_cluster_end):
                    raise TextShapeError("glyph cluster mapping is outside its source segment")
            expected_start = glyph_run.source_cluster_end
        if expected_start != scalar_count:
            raise TextShapeError("glyph runs do not cover the complete source text")
        if result.glyph_count > self.limits.max_glyphs:
            raise TextShapeBudgetExceeded("glyph count exceeds shaping budget")
        if result.work_units > self.limits.max_work_units:
            raise TextShapeBudgetExceeded("shaping work units exceed budget")
        if result.estimated_output_bytes > self.limits.max_output_bytes:
            raise TextShapeBudgetExceeded("glyph run output bytes exceed budget")
        return result


__all__ = [
    "TextShapeError", "TextShapeBudgetExceeded", "FontFaceRef", "TextRun",
    "ShapedGlyph", "GlyphRun", "ShapedText", "TextShapeLimits", "TextShaper",
    "TextShapeService",
]
