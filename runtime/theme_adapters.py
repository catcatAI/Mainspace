"""Explicit Theme token adapters for color, typography and logical geometry.

Adapters consume immutable ResolvedThemeSnapshot values and preserve the
existing ColorTransformService, TextShapeService and Scene Rect contracts.
No files, CAS, display density, device, GPU or hardware are accessed here.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Callable, Mapping

from runtime.color_management import (
    AlphaMode, ColorBuffer, ColorSpaceId, ColorTransformService,
)
from runtime.presentation import Rect
from runtime.text_shaping import FontFaceRef, TextRun
from runtime.theme import ResolvedThemeSnapshot, ResolvedThemeToken, ThemeError


class ThemeAdapterError(ValueError):
    """A Theme token cannot be safely adapted to an existing subsystem."""


@dataclass(frozen=True)
class ThemeResolvedColor:
    token_id: str
    rgba8: tuple[int, int, int, int]
    color_space: ColorSpaceId
    alpha_mode: AlphaMode

    def __post_init__(self) -> None:
        if not isinstance(self.token_id, str) or not self.token_id:
            raise ThemeAdapterError("resolved color requires token identity")
        if (not isinstance(self.rgba8, tuple) or len(self.rgba8) != 4
                or any(isinstance(value, bool) or not isinstance(value, int)
                       or not 0 <= value <= 255 for value in self.rgba8)):
            raise ThemeAdapterError("resolved color must contain four RGBA8 channels")
        if self.color_space is not ColorSpaceId.SRGB:
            raise ThemeAdapterError("SceneNode compatibility color must be sRGB")
        if self.alpha_mode is not AlphaMode.STRAIGHT:
            raise ThemeAdapterError("SceneNode compatibility color must use straight alpha")

    def scene_rgba(self) -> tuple[int, int, int, int]:
        """Return the legacy SceneNode RGBA tuple without changing its meaning."""
        return self.rgba8


@dataclass(frozen=True)
class ThemeLogicalLength:
    token_id: str
    value: float
    unit: str = "logical_px"

    def __post_init__(self) -> None:
        if not isinstance(self.token_id, str) or not self.token_id:
            raise ThemeAdapterError("logical length requires token identity")
        if (isinstance(self.value, bool) or not isinstance(self.value, (int, float))
                or not math.isfinite(self.value) or self.value < 0):
            raise ThemeAdapterError("logical length must be finite and non-negative")
        if self.unit != "logical_px":
            raise ThemeAdapterError("only explicit logical_px geometry is supported")


@dataclass(frozen=True)
class ThemeTextStyle:
    token_id: str
    font: FontFaceRef
    fallback_fonts: tuple[FontFaceRef, ...]
    font_size_px: float
    weight: int
    style: str
    letter_spacing_px: float
    line_height_px: float | None

    def __post_init__(self) -> None:
        if not isinstance(self.font, FontFaceRef):
            raise ThemeAdapterError("text style requires a validated FontFaceRef")
        if any(not isinstance(item, FontFaceRef) for item in self.fallback_fonts):
            raise ThemeAdapterError("text style fallback fonts must be FontFaceRef values")
        if (not math.isfinite(self.font_size_px) or self.font_size_px <= 0
                or self.weight != self.font.weight or self.style != self.font.style):
            raise ThemeAdapterError("text style metrics do not match validated font metadata")

    def make_text_run(self, text: str, *, language: str = "und",
                      script: str = "Zyyy", direction: str = "ltr",
                      features: tuple[tuple[str, int], ...] = ()) -> TextRun:
        """Create the existing bounded TextRun input; shaping remains explicit."""
        return TextRun(
            text=text, font=self.font, font_size_px=self.font_size_px,
            language=language, script=script, direction=direction,
            features=features, fallback_fonts=self.fallback_fonts,
            letter_spacing_px=self.letter_spacing_px,
            line_height_px=self.line_height_px,
        )


class _SnapshotAdapter:
    @staticmethod
    def _token(snapshot: ResolvedThemeSnapshot, token_id: str,
               expected_type: str) -> ResolvedThemeToken:
        if not isinstance(snapshot, ResolvedThemeSnapshot):
            raise ThemeAdapterError("adapter requires ResolvedThemeSnapshot")
        if not isinstance(token_id, str) or not token_id:
            raise ThemeAdapterError("token ID is required")
        token = snapshot.tokens.get(token_id)
        if token is None:
            raise ThemeAdapterError(f"required Theme token is missing: {token_id}")
        if token.token_type != expected_type:
            raise ThemeAdapterError(
                f"Theme token {token_id} must have type {expected_type}, got {token.token_type}"
            )
        return token


class ThemeColorAdapter(_SnapshotAdapter):
    """Convert normalized authored colors to legacy SceneNode sRGB RGBA8."""

    def __init__(self, transform_service: ColorTransformService) -> None:
        if not isinstance(transform_service, ColorTransformService):
            raise ThemeAdapterError("transform_service must be ColorTransformService")
        self.transform_service = transform_service

    def resolve(self, snapshot: ResolvedThemeSnapshot,
                token_id: str) -> ThemeResolvedColor:
        token = self._token(snapshot, token_id, "color")
        value = token.value
        try:
            source_space = ColorSpaceId.parse(value["color_space"])
            rgba = value["rgba"]
            if value["alpha_mode"] != "straight" or len(rgba) != 4:
                raise ThemeAdapterError("Theme color must use four straight-alpha channels")
            channels = tuple(int(math.floor(float(channel) * 255.0 + 0.5))
                             for channel in rgba)
            source = ColorBuffer(1, 1, bytes(channels), source_space, AlphaMode.STRAIGHT)
            result = self.transform_service.transform(
                source, ColorSpaceId.SRGB, AlphaMode.STRAIGHT,
            )
        except ThemeAdapterError:
            raise
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise ThemeAdapterError(f"invalid color token {token_id}") from exc
        buffer = result.buffer
        if (buffer.width != 1 or buffer.height != 1
                or buffer.color_space is not ColorSpaceId.SRGB
                or buffer.alpha_mode is not AlphaMode.STRAIGHT):
            raise ThemeAdapterError("color transform returned incompatible pixel metadata")
        return ThemeResolvedColor(
            token_id, tuple(buffer.rgba8), buffer.color_space, buffer.alpha_mode,
        )


class ThemeTypographyAdapter(_SnapshotAdapter):
    """Resolve exact Theme font identities through an injected trusted catalog."""

    def __init__(self, font_resolver: Callable[[str, str, str], FontFaceRef]) -> None:
        if not callable(font_resolver):
            raise ThemeAdapterError("font_resolver must be callable")
        self.font_resolver = font_resolver

    def _font(self, reference: Mapping) -> FontFaceRef:
        try:
            asset_id = reference["asset_id"]
            version = reference["version"]
            content_hash = reference["content_hash"]
            font = self.font_resolver(asset_id, version, content_hash)
        except Exception as exc:
            raise ThemeAdapterError("font reference could not be resolved") from exc
        if not isinstance(font, FontFaceRef):
            raise ThemeAdapterError("font resolver must return FontFaceRef")
        manifest = font.manifest
        if (manifest.asset_id, manifest.version, manifest.content_hash) != (
            asset_id, version, content_hash
        ):
            raise ThemeAdapterError("resolved font identity does not match exact Theme asset reference")
        return font

    def resolve(self, snapshot: ResolvedThemeSnapshot,
                token_id: str) -> ThemeTextStyle:
        token = self._token(snapshot, token_id, "typography")
        value = token.value
        try:
            font = self._font(value["font_ref"])
            fallbacks = tuple(self._font(reference)
                              for reference in value["fallback_fonts"])
            if len(fallbacks) > 8:
                raise ThemeAdapterError("font fallback chain exceeds adapter limit")
            if len({item.manifest.asset_id for item in (font,) + fallbacks}) != 1 + len(fallbacks):
                raise ThemeAdapterError("font fallback chain contains duplicate asset IDs")
            if (font.weight != value["weight"] or font.style != value["style"]):
                raise ThemeAdapterError("Theme font weight/style do not match resolved FontFaceRef")
            size = value["font_size"]["value"]
            letter_spacing = value.get("letter_spacing", {"value": 0, "unit": "logical_px"})["value"]
            line_height = value.get("line_height")
            if line_height is not None:
                line_height = line_height["value"]
            return ThemeTextStyle(
                token_id, font, fallbacks, float(size), value["weight"],
                value["style"], float(letter_spacing),
                None if line_height is None else float(line_height),
            )
        except ThemeAdapterError:
            raise
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise ThemeAdapterError(f"invalid typography token {token_id}") from exc


class ThemeGeometryAdapter(_SnapshotAdapter):
    """Resolve logical-pixel dimensions without guessing physical display scale."""

    def resolve(self, snapshot: ResolvedThemeSnapshot,
                token_id: str) -> ThemeLogicalLength:
        token = self._token(snapshot, token_id, "geometry")
        value = token.value
        try:
            if value["unit"] != "logical_px":
                raise ThemeAdapterError("geometry token unit must be logical_px")
            return ThemeLogicalLength(token_id, float(value["value"]))
        except ThemeAdapterError:
            raise
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise ThemeAdapterError(f"invalid geometry token {token_id}") from exc

    def resolve_rect(self, snapshot: ResolvedThemeSnapshot, *, x: float, y: float,
                     width_token_id: str, height_token_id: str) -> Rect:
        """Build the existing logical Scene Rect; x/y are explicit logical inputs."""
        for name, coordinate in (("x", x), ("y", y)):
            if (isinstance(coordinate, bool) or not isinstance(coordinate, (int, float))
                    or not math.isfinite(coordinate)):
                raise ThemeAdapterError(f"{name} must be a finite logical coordinate")
        width = self.resolve(snapshot, width_token_id)
        height = self.resolve(snapshot, height_token_id)
        if width.value <= 0 or height.value <= 0:
            raise ThemeAdapterError("Scene Rect width and height must be positive")
        try:
            return Rect(float(x), float(y), width.value, height.value)
        except ValueError as exc:
            raise ThemeAdapterError("resolved geometry is incompatible with Scene Rect") from exc


@dataclass(frozen=True)
class ThemeMotionPlan:
    """Deterministic motion decision; it does not execute or schedule animation."""
    token_id: str
    mode: str
    duration_ms: int
    easing: str

    def __post_init__(self) -> None:
        if not isinstance(self.token_id, str) or not self.token_id:
            raise ThemeAdapterError("motion plan requires token identity")
        if self.mode not in {"animate", "instant", "static", "fade"}:
            raise ThemeAdapterError("unsupported resolved motion mode")
        if self.easing not in {"linear", "ease-in", "ease-out", "ease-in-out", "step"}:
            raise ThemeAdapterError("unsupported resolved motion easing")
        if (isinstance(self.duration_ms, bool) or not isinstance(self.duration_ms, int)
                or not 0 <= self.duration_ms <= 10000):
            raise ThemeAdapterError("resolved motion duration is outside bounds")
        if self.mode in {"instant", "static"} and self.duration_ms != 0:
            raise ThemeAdapterError("instant/static motion must have zero duration")
        if self.mode == "fade" and self.duration_ms > 1000:
            raise ThemeAdapterError("reduced fade exceeds duration limit")


@dataclass(frozen=True)
class ThemeStateSemantics:
    """Presentation/accessibility description, never input or trust authority."""
    token_id: str
    state_id: str
    label_key: str
    visual_cues: tuple[str, ...]
    severity: str
    announce: bool

    def __post_init__(self) -> None:
        if not self.label_key or not self.visual_cues:
            raise ThemeAdapterError("state semantics require label and non-color visual cues")
        if any(cue not in {"text-label", "icon", "outline", "underline", "shape", "pattern", "badge"}
               for cue in self.visual_cues):
            raise ThemeAdapterError("state semantics contain unsupported visual cue")
        if not isinstance(self.announce, bool):
            raise ThemeAdapterError("state announce flag must be boolean")
        if self.state_id == "os-owned-critical" and self.severity != "critical":
            raise ThemeAdapterError("OS-owned critical marker must remain critical")


class ThemeMotionAdapter(_SnapshotAdapter):
    """Resolve motion preferences to bounded deterministic hints, without animation runtime."""
    def resolve(self, snapshot: ResolvedThemeSnapshot, token_id: str,
                *, reduced_motion: bool) -> ThemeMotionPlan:
        if not isinstance(reduced_motion, bool):
            raise ThemeAdapterError("reduced_motion must be an explicit boolean")
        token = self._token(snapshot, token_id, "motion")
        value = token.value
        try:
            if reduced_motion:
                alternative = value["reduced_motion"]
                mode = alternative["mode"]
                duration = alternative.get("duration_ms", 0)
                return ThemeMotionPlan(token_id, mode, duration,
                                       "linear" if mode == "fade" else "step")
            return ThemeMotionPlan(token_id, "animate", value["duration_ms"], value["easing"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ThemeAdapterError(f"invalid motion token {token_id}") from exc


class ThemeStateAdapter(_SnapshotAdapter):
    """Resolve redundant state communication; never grants focus or OS authority."""
    def resolve(self, snapshot: ResolvedThemeSnapshot,
                token_id: str) -> ThemeStateSemantics:
        token = self._token(snapshot, token_id, "state")
        value = token.value
        try:
            return ThemeStateSemantics(
                token_id, value["state_id"], value["label_key"],
                tuple(value["visual_cues"]), value["severity"], value["announce"],
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ThemeAdapterError(f"invalid state token {token_id}") from exc

__all__ = [
    "ThemeAdapterError", "ThemeResolvedColor", "ThemeLogicalLength",
    "ThemeTextStyle", "ThemeColorAdapter", "ThemeTypographyAdapter",
    "ThemeGeometryAdapter", "ThemeMotionPlan", "ThemeStateSemantics",
    "ThemeMotionAdapter", "ThemeStateAdapter",
]

