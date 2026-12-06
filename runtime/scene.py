"""Bounded CPU-only scene graph reference planner.

This module emits deterministic draw commands; it does not rasterize pixels,
open a display device, invoke a GPU, or spawn subprocesses.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from types import MappingProxyType
from typing import Mapping, TYPE_CHECKING

if TYPE_CHECKING:
    from runtime.text_shaping import ShapedText

from runtime.presentation import AssetRef, PresentationContractError, Rect, SemanticNode


class SceneError(ValueError):
    pass


@dataclass(frozen=True)
class SceneNode:
    node_id: str
    bounds: Rect
    parent_id: str | None = None
    z_index: int = 0
    opacity: float = 1.0
    visible: bool = True
    asset: AssetRef | None = None
    semantics: SemanticNode | None = None
    fill_color: tuple[int, int, int, int] | None = None
    clip_children: bool = False
    shaped_text: "ShapedText | None" = None
    text_color: tuple[int, int, int, int] = (0, 0, 0, 255)
    text_font_size_px: float = 16.0
    text_line_height_px: float | None = None

    def __post_init__(self) -> None:
        if not self.node_id.strip():
            raise SceneError("scene node ID is required")
        if isinstance(self.z_index, bool) or not isinstance(self.z_index, int):
            raise SceneError("scene z_index must be an integer")
        if isinstance(self.opacity, bool) or not isinstance(self.opacity, (int, float)) or not math.isfinite(self.opacity) or not 0 <= self.opacity <= 1:
            raise SceneError("scene opacity must be between 0 and 1")
        if self.asset is not None and not isinstance(self.asset, AssetRef):
            raise SceneError("scene asset must be an AssetRef")
        if self.semantics is not None and not isinstance(self.semantics, SemanticNode):
            raise SceneError("scene semantics must be a SemanticNode")
        if self.fill_color is not None and (
            not isinstance(self.fill_color, tuple) or len(self.fill_color) != 4
            or any(isinstance(value, bool) or not isinstance(value, int)
                   or not 0 <= value <= 255 for value in self.fill_color)
        ):
            raise SceneError("fill_color must be an RGBA tuple of bytes")
        if self.shaped_text is not None:
            from runtime.text_shaping import ShapedText
            if not isinstance(self.shaped_text, ShapedText):
                raise SceneError("shaped_text must be ShapedText")
        if (not isinstance(self.text_color, tuple) or len(self.text_color) != 4
                or any(isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 255 for v in self.text_color)):
            raise SceneError("text_color must be an RGBA tuple of bytes")
        if (isinstance(self.text_font_size_px, bool) or not isinstance(self.text_font_size_px, (int, float))
                or not math.isfinite(self.text_font_size_px) or self.text_font_size_px <= 0):
            raise SceneError("text_font_size_px must be finite and positive")
        if self.text_line_height_px is not None and (isinstance(self.text_line_height_px, bool)
                or not isinstance(self.text_line_height_px, (int, float))
                or not math.isfinite(self.text_line_height_px) or self.text_line_height_px <= 0):
            raise SceneError("text_line_height_px must be finite and positive")
        if not isinstance(self.clip_children, bool):
            raise SceneError("clip_children must be bool")


@dataclass(frozen=True)
class DrawCommand:
    node_id: str
    bounds: Rect
    z_index: int
    opacity: float
    asset: AssetRef | None
    fill_color: tuple[int, int, int, int] | None = None
    clip: Rect | None = None
    semantics: SemanticNode | None = None
    shaped_text: "ShapedText | None" = None
    text_color: tuple[int, int, int, int] = (0, 0, 0, 255)
    text_font_size_px: float = 16.0
    text_line_height_px: float | None = None


@dataclass(frozen=True)
class SceneFrame:
    scene_id: str
    generation: int
    commands: tuple[DrawCommand, ...]


class SceneGraph:
    """A bounded semantic scene tree that compiles to a stable draw list."""

    def __init__(self, scene_id: str, *, max_nodes: int = 2048,
                 max_asset_bytes: int = 64 * 1024 * 1024,
                 max_depth: int = 128) -> None:
        if not scene_id.strip():
            raise SceneError("scene_id is required")
        if not 1 <= max_nodes <= 100_000:
            raise SceneError("max_nodes must be between 1 and 100000")
        if max_asset_bytes < 0:
            raise SceneError("max_asset_bytes must be non-negative")
        if not 1 <= max_depth <= 512:
            raise SceneError("max_depth must be between 1 and 512")
        self.scene_id = scene_id
        self.max_nodes = max_nodes
        self.max_asset_bytes = max_asset_bytes
        self.max_depth = max_depth
        self._nodes: dict[str, SceneNode] = {}
        self._order: dict[str, int] = {}
        self._children: dict[str, list[str]] = {}
        self._asset_hashes: dict[str, int] = {}
        self._generation = 0

    @property
    def nodes(self) -> Mapping[str, SceneNode]:
        return MappingProxyType(dict(self._nodes))

    @property
    def generation(self) -> int:
        return self._generation

    def add(self, node: SceneNode) -> None:
        if not isinstance(node, SceneNode):
            raise SceneError("only SceneNode values can be added")
        if node.node_id in self._nodes:
            raise SceneError(f"duplicate scene node: {node.node_id}")
        if len(self._nodes) >= self.max_nodes:
            raise SceneError("scene node budget exceeded")
        if node.parent_id is not None and node.parent_id not in self._nodes:
            raise SceneError(f"scene parent does not exist: {node.parent_id}")
        depth = 0
        ancestor_id = node.parent_id
        while ancestor_id is not None:
            depth += 1
            ancestor_id = self._nodes[ancestor_id].parent_id
        if depth >= self.max_depth:
            raise SceneError("scene depth budget exceeded")
        new_hashes = dict(self._asset_hashes)
        if node.asset is not None:
            new_hashes[node.asset.content_hash] = node.asset.byte_length
        total_bytes = sum(new_hashes.values())
        if total_bytes > self.max_asset_bytes:
            raise SceneError("scene asset byte budget exceeded")
        self._nodes[node.node_id] = node
        self._order[node.node_id] = len(self._order)
        self._children.setdefault(node.node_id, [])
        if node.parent_id is not None:
            self._children[node.parent_id].append(node.node_id)
        self._asset_hashes = new_hashes
        self._generation += 1

    def compile(self) -> SceneFrame:
        commands: list[tuple[int, int, DrawCommand]] = []

        def intersect_clip(current: Rect | None, bounds: Rect) -> tuple[bool, Rect | None]:
            if current is None:
                return True, bounds
            left = max(current.x, bounds.x)
            top = max(current.y, bounds.y)
            right = min(current.x + current.width, bounds.x + bounds.width)
            bottom = min(current.y + current.height, bounds.y + bounds.height)
            if right <= left or bottom <= top:
                return False, None
            return True, Rect(left, top, right - left, bottom - top)

        def visit(node: SceneNode, parent_x: float, parent_y: float,
                  parent_opacity: float, ancestors_visible: bool,
                  inherited_clip: Rect | None, clip_active: bool,
                  depth: int) -> None:
            visible = ancestors_visible and node.visible
            x = parent_x + node.bounds.x
            y = parent_y + node.bounds.y
            opacity = parent_opacity * node.opacity
            absolute = Rect(x, y, node.bounds.width, node.bounds.height)
            if visible and opacity > 0:
                command = DrawCommand(
                    node.node_id, absolute, node.z_index, opacity, node.asset,
                    node.fill_color, inherited_clip if clip_active else None,
                    node.semantics, node.shaped_text, node.text_color,
                    node.text_font_size_px, node.text_line_height_px,
                )
                commands.append((depth, self._order[node.node_id], command))

            child_clip = inherited_clip
            child_clip_active = clip_active
            if node.clip_children:
                has_area, child_clip = intersect_clip(
                    inherited_clip if clip_active else None, absolute,
                )
                if not has_area:
                    return
                child_clip_active = True

            children = sorted(
                (self._nodes[child_id] for child_id in self._children[node.node_id]),
                key=lambda item: (item.z_index, self._order[item.node_id]),
            )
            for child in children:
                visit(child, x, y, opacity, visible,
                      child_clip, child_clip_active, depth + 1)

        roots = sorted(
            (node for node in self._nodes.values() if node.parent_id is None),
            key=lambda item: (item.z_index, self._order[item.node_id]),
        )
        for root in roots:
            visit(root, 0.0, 0.0, 1.0, True, None, False, 0)
        # Parent depth is preserved; siblings are ordered by insertion, with
        # z_index retained as explicit backend metadata for later compositing.
        return SceneFrame(self.scene_id, self._generation,
                          tuple(item[2] for item in commands))


__all__ = ["SceneError", "SceneNode", "DrawCommand", "SceneFrame", "SceneGraph"]
