"""Pure, hardware-independent presentation contracts for Mainspace.

No display/audio device access, rendering, playback, subprocess, or model imports.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import re
from types import MappingProxyType
from typing import Mapping


_HASH = re.compile(r"^[0-9a-f]{64}$")
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$")
_ROLES = frozenset({
    "application", "window", "group", "button", "checkbox", "radio",
    "textbox", "slider", "image", "text", "heading", "list", "list_item",
    "menu", "menu_item", "dialog", "progress", "status", "alert",
})


class PresentationContractError(ValueError):
    pass


@dataclass(frozen=True)
class AssetRef:
    asset_id: str
    content_hash: str
    media_type: str
    byte_length: int
    alt_text: str = ""
    width: int | None = None
    height: int | None = None
    duration_ms: int | None = None
    color_space: str | None = None
    license_id: str | None = None
    version: str | None = None

    def __post_init__(self) -> None:
        if (not isinstance(self.asset_id, str) or not self.asset_id.strip()
                or not isinstance(self.media_type, str) or not self.media_type.strip()):
            raise PresentationContractError("asset identity and media type are required")
        if self.version is not None and (
            not isinstance(self.version, str) or not self.version.strip()
        ):
            raise PresentationContractError("asset version must be non-empty when provided")
        if not isinstance(self.content_hash, str) or not _HASH.fullmatch(self.content_hash):
            raise PresentationContractError("asset content_hash must be SHA-256")
        if isinstance(self.byte_length, bool) or not isinstance(self.byte_length, int) or self.byte_length < 0:
            raise PresentationContractError("asset byte_length must be a non-negative integer")
        for name in ("width", "height", "duration_ms"):
            value = getattr(self, name)
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int) or value <= 0
            ):
                raise PresentationContractError(f"{name} must be a positive integer when provided")
        if (self.width is None) != (self.height is None):
            raise PresentationContractError("asset width and height must be provided together")
        if not isinstance(self.alt_text, str) or len(self.alt_text) > 4096:
            raise PresentationContractError("asset alt_text must be a string of at most 4096 characters")
        for name in ("color_space", "license_id"):
            value = getattr(self, name)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise PresentationContractError(f"asset {name} must be non-empty when provided")


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    width: float
    height: float

    def __post_init__(self) -> None:
        values = (self.x, self.y, self.width, self.height)
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in values):
            raise PresentationContractError("rectangle values must be finite numbers")
        if self.width <= 0 or self.height <= 0:
            raise PresentationContractError("rectangle dimensions must be positive")


@dataclass(frozen=True)
class WindowSpec:
    window_id: str
    application_id: str
    title: str
    bounds: Rect
    workspace_id: str = "default"
    z_index: int = 0
    opacity: float = 1.0
    visible: bool = True
    resizable: bool = True

    def __post_init__(self) -> None:
        if not self.window_id.strip() or not self.application_id.strip():
            raise PresentationContractError("window and application IDs are required")
        if isinstance(self.z_index, bool) or not isinstance(self.z_index, int):
            raise PresentationContractError("z_index must be an integer")
        if isinstance(self.opacity, bool) or not isinstance(self.opacity, (int, float)) or not math.isfinite(self.opacity) or not 0.0 <= self.opacity <= 1.0:
            raise PresentationContractError("opacity must be a finite number between 0 and 1")


@dataclass(frozen=True)
class ThemeTokens:
    theme_id: str
    version: str
    colors: Mapping[str, str]
    typography: Mapping[str, str]
    spacing: Mapping[str, float]
    reduced_motion_default: bool = False
    high_contrast: bool = False

    def __post_init__(self) -> None:
        if not self.theme_id.strip() or not self.version.strip():
            raise PresentationContractError("theme identity and version are required")
        colors = dict(self.colors)
        typography = dict(self.typography)
        spacing = dict(self.spacing)
        if not colors or any(not _COLOR.fullmatch(value) for value in colors.values()):
            raise PresentationContractError("theme colors must be #RRGGBB or #RRGGBBAA")
        if any(not key.strip() or not value.strip() for key, value in typography.items()):
            raise PresentationContractError("typography tokens must be non-empty")
        if any(not key.strip() or isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0 for key, value in spacing.items()):
            raise PresentationContractError("spacing tokens must be finite and non-negative")
        object.__setattr__(self, "colors", MappingProxyType(colors))
        object.__setattr__(self, "typography", MappingProxyType(typography))
        object.__setattr__(self, "spacing", MappingProxyType(spacing))


@dataclass(frozen=True)
class SemanticNode:
    node_id: str
    role: str
    label: str
    description: str = ""
    value: str | None = None
    actions: tuple[str, ...] = ()
    children: tuple["SemanticNode", ...] = ()

    def __post_init__(self) -> None:
        if not self.node_id.strip() or self.role not in _ROLES:
            raise PresentationContractError("semantic node requires an ID and supported role")
        if self.role in {"button", "checkbox", "radio", "textbox", "slider", "menu_item"} and not self.label.strip():
            raise PresentationContractError("interactive semantic nodes require an accessible label")
        actions = tuple(self.actions)
        children = tuple(self.children)
        if any(not isinstance(action, str) or not action.strip() for action in actions):
            raise PresentationContractError("semantic actions must be non-empty strings")
        if any(not isinstance(child, SemanticNode) for child in children):
            raise PresentationContractError("semantic children must be SemanticNode values")
        if len({child.node_id for child in children}) != len(children):
            raise PresentationContractError("semantic child IDs must be unique")
        object.__setattr__(self, "actions", actions)
        object.__setattr__(self, "children", children)


@dataclass(frozen=True)
class AnimationSpec:
    animation_id: str
    duration_ms: int
    delay_ms: int = 0
    easing: str = "ease"
    repeat_count: int = 1
    reduced_motion_fallback: str = "instant"

    def __post_init__(self) -> None:
        if not self.animation_id.strip():
            raise PresentationContractError("animation_id is required")
        if isinstance(self.duration_ms, bool) or self.duration_ms < 0:
            raise PresentationContractError("duration_ms must be non-negative")
        if isinstance(self.delay_ms, bool) or self.delay_ms < 0:
            raise PresentationContractError("delay_ms must be non-negative")
        if isinstance(self.repeat_count, bool) or self.repeat_count < 1:
            raise PresentationContractError("repeat_count must be at least one")
        if self.repeat_count > 1000:
            raise PresentationContractError("repeat_count exceeds contract limit")
        if self.easing not in {"linear", "ease", "ease_in", "ease_out", "ease_in_out", "step"}:
            raise PresentationContractError("unsupported easing function")
        if self.reduced_motion_fallback not in {"instant", "fade", "none"}:
            raise PresentationContractError("unsupported reduced-motion fallback")


@dataclass(frozen=True)
class AudioCue:
    cue_id: str
    asset: AssetRef
    category: str
    priority: int = 0
    gain: float = 1.0
    group: str = "ui"
    spatial_position: tuple[float, float, float] | None = None

    def __post_init__(self) -> None:
        if not self.cue_id.strip() or not self.group.strip() or not self.category.strip():
            raise PresentationContractError("audio cue identity, category and group are required")
        if self.asset.media_type.split("/", 1)[0] != "audio":
            raise PresentationContractError("AudioCue requires an audio asset")
        if isinstance(self.gain, bool) or not isinstance(self.gain, (int, float)) or not math.isfinite(self.gain) or not 0.0 <= self.gain <= 1.0:
            raise PresentationContractError("audio gain must be a finite number between 0 and 1")
        if isinstance(self.priority, bool) or not isinstance(self.priority, int):
            raise PresentationContractError("audio priority must be an integer")
        if self.spatial_position is not None:
            pos = tuple(self.spatial_position)
            if len(pos) != 3 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in pos):
                raise PresentationContractError("spatial position must contain 3 finite values")
            object.__setattr__(self, "spatial_position", pos)


@dataclass(frozen=True)
class AudioPolicy:
    muted: bool = False
    master_gain: float = 1.0
    max_voices: int = 32
    ducking_enabled: bool = True
    captions_enabled: bool = True
    spatial_audio_enabled: bool = False

    def __post_init__(self) -> None:
        if isinstance(self.master_gain, bool) or not isinstance(self.master_gain, (int, float)) or not math.isfinite(self.master_gain) or not 0.0 <= self.master_gain <= 1.0:
            raise PresentationContractError("master_gain must be between 0 and 1")
        if isinstance(self.max_voices, bool) or not isinstance(self.max_voices, int) or not 1 <= self.max_voices <= 256:
            raise PresentationContractError("max_voices must be between 1 and 256")


@dataclass(frozen=True)
class AccessibilityProfile:
    high_contrast: bool = False
    reduced_motion: bool = False
    captions: bool = True
    screen_reader: bool = False
    mono_audio: bool = False
    text_scale: float = 1.0

    def __post_init__(self) -> None:
        if isinstance(self.text_scale, bool) or not isinstance(self.text_scale, (int, float)) or not math.isfinite(self.text_scale) or not 0.5 <= self.text_scale <= 3.0:
            raise PresentationContractError("text_scale must be between 0.5 and 3.0")


__all__ = [
    "PresentationContractError", "AssetRef", "Rect", "WindowSpec",
    "ThemeTokens", "SemanticNode", "AnimationSpec", "AudioCue",
    "AudioPolicy", "AccessibilityProfile",
]
