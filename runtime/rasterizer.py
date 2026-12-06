"""Bounded CPU-only RGBA rasterizer for simple geometric scene commands.

This is an in-memory software reference. It does not decode assets, shape text,
open display devices, invoke a GPU, or write files.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math

from runtime.presentation import Rect
from runtime.color_management import AlphaMode, ColorBuffer, ColorSpaceId
from runtime.scene import DrawCommand, SceneFrame
from runtime.glyph_masks import PreparedGlyphMasks


class RasterError(ValueError):
    pass


class PixelFormat(str, Enum):
    RGBA8_PREMULTIPLIED = "rgba8_premultiplied"


@dataclass(frozen=True)
class Transform2D:
    """Affine transform: x'=a*x+c*y+tx; y'=b*x+d*y+ty."""

    a: float = 1.0
    b: float = 0.0
    c: float = 0.0
    d: float = 1.0
    tx: float = 0.0
    ty: float = 0.0

    def __post_init__(self) -> None:
        values = (self.a, self.b, self.c, self.d, self.tx, self.ty)
        if any(isinstance(value, bool) or not isinstance(value, (int, float))
               or not math.isfinite(value) for value in values):
            raise RasterError("transform values must be finite numbers")
        if abs(self.a * self.d - self.b * self.c) < 1e-12:
            raise RasterError("transform must be invertible")

    def apply(self, x: float, y: float) -> tuple[float, float]:
        return (
            self.a * x + self.c * y + self.tx,
            self.b * x + self.d * y + self.ty,
        )

    def inverse(self, x: float, y: float) -> tuple[float, float]:
        determinant = self.a * self.d - self.b * self.c
        dx, dy = x - self.tx, y - self.ty
        return (
            (self.d * dx - self.c * dy) / determinant,
            (-self.b * dx + self.a * dy) / determinant,
        )


@dataclass(frozen=True)
class RasterCommand:
    command_id: str
    bounds: Rect
    color: tuple[int, int, int, int]
    z_index: int = 0
    opacity: float = 1.0
    transform: Transform2D = Transform2D()
    clip: Rect | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.command_id, str) or not self.command_id.strip():
            raise RasterError("command_id is required")
        if not isinstance(self.bounds, Rect):
            raise RasterError("bounds must be Rect")
        if (not isinstance(self.color, tuple) or len(self.color) != 4
                or any(isinstance(value, bool) or not isinstance(value, int)
                       or not 0 <= value <= 255 for value in self.color)):
            raise RasterError("color must be an RGBA tuple of bytes")
        if isinstance(self.z_index, bool) or not isinstance(self.z_index, int):
            raise RasterError("z_index must be an integer")
        if (isinstance(self.opacity, bool) or not isinstance(self.opacity, (int, float))
                or not math.isfinite(self.opacity) or not 0 <= self.opacity <= 1):
            raise RasterError("opacity must be finite and between 0 and 1")
        if not isinstance(self.transform, Transform2D):
            raise RasterError("transform must be Transform2D")
        if self.clip is not None and not isinstance(self.clip, Rect):
            raise RasterError("clip must be Rect or None")


@dataclass(frozen=True)
class RasterImageCommand:
    command_id: str
    bounds: Rect
    pixels: ColorBuffer
    z_index: int = 0
    opacity: float = 1.0
    clip: Rect | None = None
    source_rect: tuple[int, int, int, int] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.command_id, str) or not self.command_id.strip():
            raise RasterError("command_id is required")
        if not isinstance(self.bounds, Rect) or not isinstance(self.pixels, ColorBuffer):
            raise RasterError("image command requires Rect bounds and ColorBuffer pixels")
        if (self.pixels.color_space is not ColorSpaceId.LINEAR_SRGB
                or self.pixels.alpha_mode is not AlphaMode.PREMULTIPLIED):
            raise RasterError("image pixels must be linear-sRGB premultiplied RGBA8")
        if isinstance(self.z_index, bool) or not isinstance(self.z_index, int):
            raise RasterError("z_index must be an integer")
        if (isinstance(self.opacity, bool) or not isinstance(self.opacity, (int, float))
                or not math.isfinite(self.opacity) or not 0 <= self.opacity <= 1):
            raise RasterError("opacity must be finite and between 0 and 1")
        if self.clip is not None and not isinstance(self.clip, Rect):
            raise RasterError("clip must be Rect or None")
        rect = self.source_rect or (0, 0, self.pixels.width, self.pixels.height)
        if (not isinstance(rect, tuple) or len(rect) != 4
                or any(isinstance(v, bool) or not isinstance(v, int) for v in rect)):
            raise RasterError("source_rect must be four integers")
        x, y, width, height = rect
        if x < 0 or y < 0 or width < 1 or height < 1 or x + width > self.pixels.width or y + height > self.pixels.height:
            raise RasterError("source_rect is outside image pixels")


@dataclass(frozen=True)
class RasterGlyphCommand:
    command_id: str
    x: float
    y: float
    coverage: bytes
    mask_width: int
    mask_height: int
    color: tuple[int, int, int, int]
    z_index: int = 0
    opacity: float = 1.0
    clip: Rect | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.command_id, str) or not self.command_id.strip():
            raise RasterError("glyph command_id is required")
        for name in ("x", "y"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise RasterError(f"glyph {name} must be finite")
        if (isinstance(self.mask_width, bool) or not isinstance(self.mask_width, int) or self.mask_width < 1
                or isinstance(self.mask_height, bool) or not isinstance(self.mask_height, int) or self.mask_height < 1
                or not isinstance(self.coverage, bytes) or len(self.coverage) != self.mask_width * self.mask_height):
            raise RasterError("glyph mask dimensions and coverage do not match")
        RasterCommand(self.command_id, Rect(self.x, self.y, self.mask_width, self.mask_height),
                      self.color, self.z_index, self.opacity, clip=self.clip)


@dataclass(frozen=True)
class RasterLimits:
    max_width: int = 4096
    max_height: int = 4096
    max_pixels: int = 4 * 1024 * 1024
    max_bytes: int = 16 * 1024 * 1024
    max_working_bytes: int = 32 * 1024 * 1024
    max_commands: int = 4096
    max_pixel_operations: int = 16 * 1024 * 1024

    def __post_init__(self) -> None:
        for name in ("max_width", "max_height", "max_pixels", "max_bytes",
                     "max_working_bytes", "max_commands", "max_pixel_operations"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise RasterError(f"{name} must be a positive integer")


@dataclass(frozen=True)
class PixelSurface:
    width: int
    height: int
    pixels: bytes
    pixel_format: PixelFormat = PixelFormat.RGBA8_PREMULTIPLIED
    color_space: ColorSpaceId = ColorSpaceId.LINEAR_SRGB
    alpha_mode: AlphaMode = AlphaMode.PREMULTIPLIED

    def __post_init__(self) -> None:
        if (isinstance(self.width, bool) or not isinstance(self.width, int) or self.width < 1
                or isinstance(self.height, bool) or not isinstance(self.height, int)
                or self.height < 1):
            raise RasterError("surface dimensions must be positive integers")
        if not isinstance(self.pixels, bytes) or len(self.pixels) != self.width * self.height * 4:
            raise RasterError("pixel payload size does not match surface dimensions")
        if self.pixel_format is not PixelFormat.RGBA8_PREMULTIPLIED:
            raise RasterError("unsupported pixel format")
        if self.color_space is not ColorSpaceId.LINEAR_SRGB:
            raise RasterError("PixelSurface requires linear-sRGB working space")
        if self.alpha_mode is not AlphaMode.PREMULTIPLIED:
            raise RasterError("PixelSurface requires linear-premultiplied alpha")

    def pixel_at(self, x: int, y: int) -> tuple[int, int, int, int]:
        if (isinstance(x, bool) or not isinstance(x, int)
                or isinstance(y, bool) or not isinstance(y, int)
                or not 0 <= x < self.width or not 0 <= y < self.height):
            raise RasterError("pixel coordinate is outside the surface")
        offset = (y * self.width + x) * 4
        return tuple(self.pixels[offset:offset + 4])


def _srgb_to_linear_byte(value: int) -> int:
    encoded = value / 255.0
    linear = encoded / 12.92 if encoded <= 0.04045 else ((encoded + 0.055) / 1.055) ** 2.4
    return min(255, max(0, math.floor(linear * 255.0 + 0.5)))


def _premultiply(color: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    red, green, blue, alpha = color
    linear = (_srgb_to_linear_byte(red), _srgb_to_linear_byte(green),
              _srgb_to_linear_byte(blue))
    return tuple((channel * alpha + 127) // 255 for channel in linear) + (alpha,)


def _blend(buffer: bytearray, offset: int,
           source: tuple[int, int, int, int]) -> None:
    red, green, blue, alpha = source
    if alpha == 0:
        return
    inverse_alpha = 255 - alpha
    buffer[offset] = min(255, red + (buffer[offset] * inverse_alpha + 127) // 255)
    buffer[offset + 1] = min(255, green + (buffer[offset + 1] * inverse_alpha + 127) // 255)
    buffer[offset + 2] = min(255, blue + (buffer[offset + 2] * inverse_alpha + 127) // 255)
    buffer[offset + 3] = min(255, alpha + (buffer[offset + 3] * inverse_alpha + 127) // 255)


class SoftwareRasterizer:
    """Rasterize bounded solid-color rectangles using pixel-center coverage."""

    def __init__(self, *, limits: RasterLimits | None = None):
        if limits is not None and not isinstance(limits, RasterLimits):
            raise RasterError("limits must be RasterLimits")
        self.limits = limits or RasterLimits()

    @staticmethod
    def _pixel_bounds(width: int, height: int,
                      command: RasterCommand | RasterImageCommand | RasterGlyphCommand) -> tuple[int, int, int, int]:
        if isinstance(command, RasterGlyphCommand):
            left, top = max(0, math.floor(command.x)), max(0, math.floor(command.y))
            right = min(width, math.ceil(command.x + command.mask_width))
            bottom = min(height, math.ceil(command.y + command.mask_height))
            if command.clip is not None:
                left = max(left, math.floor(command.clip.x)); top = max(top, math.floor(command.clip.y))
                right = min(right, math.ceil(command.clip.x + command.clip.width))
                bottom = min(bottom, math.ceil(command.clip.y + command.clip.height))
            return left, top, right, bottom
        if isinstance(command, RasterImageCommand):
            left = max(0, math.floor(command.bounds.x))
            top = max(0, math.floor(command.bounds.y))
            right = min(width, math.ceil(command.bounds.x + command.bounds.width))
            bottom = min(height, math.ceil(command.bounds.y + command.bounds.height))
            if command.clip is not None:
                left = max(left, math.floor(command.clip.x))
                top = max(top, math.floor(command.clip.y))
                right = min(right, math.ceil(command.clip.x + command.clip.width))
                bottom = min(bottom, math.ceil(command.clip.y + command.clip.height))
            return left, top, right, bottom
        bounds = command.bounds
        transform = command.transform
        corners = (
            transform.apply(bounds.x, bounds.y),
            transform.apply(bounds.x + bounds.width, bounds.y),
            transform.apply(bounds.x, bounds.y + bounds.height),
            transform.apply(bounds.x + bounds.width, bounds.y + bounds.height),
        )
        if any(not math.isfinite(value) for point in corners for value in point):
            raise RasterError("transformed geometry exceeds finite coordinate range")
        left = max(0, math.floor(min(point[0] for point in corners)))
        top = max(0, math.floor(min(point[1] for point in corners)))
        right = min(width, math.ceil(max(point[0] for point in corners)))
        bottom = min(height, math.ceil(max(point[1] for point in corners)))
        clip = command.clip
        if clip is not None:
            left = max(left, math.floor(clip.x))
            top = max(top, math.floor(clip.y))
            right = min(right, math.ceil(clip.x + clip.width))
            bottom = min(bottom, math.ceil(clip.y + clip.height))
        return left, top, right, bottom

    @staticmethod
    def _validate_color(color: tuple[int, int, int, int]) -> None:
        if (not isinstance(color, tuple) or len(color) != 4
                or any(isinstance(value, bool) or not isinstance(value, int)
                       or not 0 <= value <= 255 for value in color)):
            raise RasterError("background must be an RGBA tuple of bytes")

    def render_scene(self, width: int, height: int, frame: SceneFrame, *,
                     background: tuple[int, int, int, int] = (0, 0, 0, 0),
                     prepared_assets=None, prepared_glyph_masks=None) -> PixelSurface:
        if not isinstance(frame, SceneFrame):
            raise RasterError("frame must be SceneFrame")
        if (not isinstance(frame.commands, tuple)
                or len(frame.commands) > self.limits.max_commands
                or any(not isinstance(command, DrawCommand) for command in frame.commands)):
            raise RasterError("scene frame commands must be a bounded DrawCommand tuple")
        if prepared_assets is None and any(command.asset is not None for command in frame.commands):
            raise RasterError("asset-backed scene commands require an asset decoder and prepared assets")
        prepared_assets = prepared_assets or {}
        prepared_glyph_masks = prepared_glyph_masks or {}
        commands_list = []
        for command in frame.commands:
            if command.fill_color is not None:
                commands_list.append(RasterCommand(
                    command.node_id, command.bounds, command.fill_color,
                    command.z_index, command.opacity, clip=command.clip,
                ))
            if command.shaped_text is not None:
                prepared = prepared_glyph_masks.get(command.node_id)
                if prepared is None or not isinstance(prepared, PreparedGlyphMasks):
                    raise RasterError(f"prepared glyph masks missing for node {command.node_id}")
                for index, glyph in enumerate(prepared.glyphs):
                    commands_list.append(RasterGlyphCommand(
                        f"{command.node_id}:glyph:{index}", glyph.x, glyph.y,
                        glyph.mask.coverage, glyph.mask.width, glyph.mask.height,
                        command.text_color, command.z_index, command.opacity, command.clip,
                    ))
            if command.asset is not None:
                asset = prepared_assets.get(command.node_id)
                if asset is None:
                    raise RasterError(f"prepared asset missing for node {command.node_id}")
                commands_list.append(RasterImageCommand(
                    command.node_id, asset.bounds, asset.pixels, asset.z_index,
                    asset.opacity, asset.clip,
                ))
        commands = tuple(commands_list)
        return self.render(width, height, commands, background=background)

    def render(self, width: int, height: int,
               commands: tuple[RasterCommand, ...], *,
               background: tuple[int, int, int, int] = (0, 0, 0, 0)) -> PixelSurface:
        if (isinstance(width, bool) or not isinstance(width, int)
                or isinstance(height, bool) or not isinstance(height, int)
                or width < 1 or height < 1):
            raise RasterError("width and height must be positive integers")
        if width > self.limits.max_width or height > self.limits.max_height:
            raise RasterError("surface dimension budget exceeded")
        pixel_count = width * height
        byte_count = pixel_count * 4
        if (pixel_count > self.limits.max_pixels or byte_count > self.limits.max_bytes
                or byte_count * 2 > self.limits.max_working_bytes):
            raise RasterError("surface memory budget exceeded")
        if not isinstance(commands, tuple) or len(commands) > self.limits.max_commands:
            raise RasterError("commands must be a bounded tuple")
        if any(not isinstance(command, (RasterCommand, RasterImageCommand, RasterGlyphCommand)) for command in commands):
            raise RasterError("invalid raster command")
        if len({command.command_id for command in commands}) != len(commands):
            raise RasterError("duplicate command_id")
        self._validate_color(background)
        estimated_operations = 0
        for command in commands:
            left, top, right, bottom = self._pixel_bounds(width, height, command)
            estimated_operations += max(0, right - left) * max(0, bottom - top)
            if estimated_operations > self.limits.max_pixel_operations:
                raise RasterError("raster work budget exceeded")

        base = _premultiply(background)
        byte_count = pixel_count * 4
        buffer = bytearray(byte_count)
        if base != (0, 0, 0, 0):
            pixel = bytes(base)
            for offset in range(0, byte_count, 4):
                buffer[offset:offset + 4] = pixel
        ordered = sorted(enumerate(commands), key=lambda item: (item[1].z_index, item[0]))

        for _, command in ordered:
            if isinstance(command, RasterImageCommand):
                self._draw_image(buffer, width, height, command)
            elif isinstance(command, RasterGlyphCommand):
                self._draw_glyph(buffer, width, height, command)
            else:
                self._draw_command(buffer, width, height, command)
        return PixelSurface(width, height, bytes(buffer))

    @staticmethod
    def _draw_command(buffer: bytearray, width: int, height: int,
                      command: RasterCommand) -> None:
        bounds = command.bounds
        transform = command.transform
        left, top, right, bottom = SoftwareRasterizer._pixel_bounds(
            width, height, command)
        clip = command.clip
        if left >= right or top >= bottom:
            return

        alpha = (command.color[3] * round(command.opacity * 255) + 127) // 255
        source = _premultiply((command.color[0], command.color[1],
                               command.color[2], alpha))
        if alpha == 0:
            return
        for y in range(top, bottom):
            for x in range(left, right):
                center_x, center_y = x + 0.5, y + 0.5
                if clip is not None and not (
                    clip.x <= center_x < clip.x + clip.width
                    and clip.y <= center_y < clip.y + clip.height
                ):
                    continue
                local_x, local_y = transform.inverse(center_x, center_y)
                if not (bounds.x <= local_x < bounds.x + bounds.width
                        and bounds.y <= local_y < bounds.y + bounds.height):
                    continue
                offset = (y * width + x) * 4
                _blend(buffer, offset, source)

    @staticmethod
    def _draw_glyph(buffer: bytearray, width: int, height: int,
                    command: RasterGlyphCommand) -> None:
        left, top, right, bottom = SoftwareRasterizer._pixel_bounds(width, height, command)
        if left >= right or top >= bottom or command.opacity <= 0 or command.color[3] == 0:
            return
        base_alpha = (command.color[3] * round(command.opacity * 255) + 127) // 255
        linear = tuple(_srgb_to_linear_byte(v) for v in command.color[:3])
        for y in range(top, bottom):
            cy = y + 0.5
            source_y = math.floor(cy - command.y)
            if not 0 <= source_y < command.mask_height:
                continue
            for x in range(left, right):
                cx = x + 0.5
                source_x = math.floor(cx - command.x)
                if not 0 <= source_x < command.mask_width:
                    continue
                if command.clip is not None and not (command.clip.x <= cx < command.clip.x + command.clip.width and command.clip.y <= cy < command.clip.y + command.clip.height):
                    continue
                coverage = command.coverage[source_y * command.mask_width + source_x]
                alpha = (base_alpha * coverage + 127) // 255
                if alpha == 0:
                    continue
                source = tuple((channel * alpha + 127) // 255 for channel in linear) + (alpha,)
                _blend(buffer, (y * width + x) * 4, source)

    @staticmethod
    def _draw_image(buffer: bytearray, width: int, height: int,
                    command: RasterImageCommand) -> None:
        left = max(0, math.floor(command.bounds.x))
        top = max(0, math.floor(command.bounds.y))
        right = min(width, math.ceil(command.bounds.x + command.bounds.width))
        bottom = min(height, math.ceil(command.bounds.y + command.bounds.height))
        if command.clip is not None:
            left = max(left, math.floor(command.clip.x))
            top = max(top, math.floor(command.clip.y))
            right = min(right, math.ceil(command.clip.x + command.clip.width))
            bottom = min(bottom, math.ceil(command.clip.y + command.clip.height))
        if left >= right or top >= bottom or command.opacity <= 0:
            return
        sx, sy, sw, sh = command.source_rect or (0, 0, command.pixels.width, command.pixels.height)
        for y in range(top, bottom):
            cy = y + 0.5
            if not (command.bounds.y <= cy < command.bounds.y + command.bounds.height):
                continue
            source_y = sy + min(sh - 1, int((cy - command.bounds.y) * sh / command.bounds.height))
            for x in range(left, right):
                cx = x + 0.5
                if not (command.bounds.x <= cx < command.bounds.x + command.bounds.width):
                    continue
                if command.clip is not None and not (command.clip.x <= cx < command.clip.x + command.clip.width and command.clip.y <= cy < command.clip.y + command.clip.height):
                    continue
                source_x = sx + min(sw - 1, int((cx - command.bounds.x) * sw / command.bounds.width))
                src_off = (source_y * command.pixels.width + source_x) * 4
                rgba = command.pixels.rgba8[src_off:src_off + 4]
                alpha = (rgba[3] * round(command.opacity * 255) + 127) // 255
                if alpha == 0:
                    continue
                factor = round(command.opacity * 255)
                source = tuple((rgba[i] * factor + 127) // 255 for i in range(3)) + (alpha,)
                _blend(buffer, (y * width + x) * 4, source)


__all__ = [
    "RasterError", "PixelFormat", "Transform2D", "RasterCommand",
    "RasterImageCommand", "RasterGlyphCommand", "RasterLimits", "PixelSurface", "SoftwareRasterizer",
]
