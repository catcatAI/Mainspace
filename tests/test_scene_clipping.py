import pytest

from runtime.presentation import Rect
from runtime.rasterizer import SoftwareRasterizer
from runtime.scene import SceneError, SceneGraph, SceneNode


def test_parent_clip_is_propagated_to_child_and_applied_by_scene_rasterizer():
    graph = SceneGraph("clip-parent")
    graph.add(SceneNode("parent", Rect(0, 0, 4, 4), fill_color=(255, 0, 0, 255),
                        clip_children=True))
    graph.add(SceneNode("child", Rect(2, 2, 4, 4), parent_id="parent",
                        fill_color=(0, 255, 0, 255)))
    frame = graph.compile()
    parent, child = frame.commands
    assert parent.clip is None
    assert child.clip == Rect(0, 0, 4, 4)

    surface = SoftwareRasterizer().render_scene(8, 8, frame)
    assert surface.pixel_at(1, 1) == (255, 0, 0, 255)
    assert surface.pixel_at(3, 3) == (0, 255, 0, 255)
    assert surface.pixel_at(5, 5) == (0, 0, 0, 0)


def test_nested_clip_intersects_all_clipping_ancestors():
    graph = SceneGraph("nested-clip")
    graph.add(SceneNode("root", Rect(0, 0, 8, 8), clip_children=True))
    graph.add(SceneNode("middle", Rect(2, 2, 4, 4), parent_id="root",
                        clip_children=True))
    graph.add(SceneNode("leaf", Rect(2, 2, 4, 4), parent_id="middle",
                        fill_color=(12, 34, 56, 255)))
    leaf = graph.compile().commands[-1]
    assert leaf.bounds == Rect(4, 4, 4, 4)
    assert leaf.clip == Rect(2, 2, 4, 4)
    surface = SoftwareRasterizer().render_scene(10, 10, graph.compile())
    assert surface.pixel_at(4, 4) == (12, 34, 56, 255)
    assert surface.pixel_at(6, 6) == (0, 0, 0, 0)


def test_clipping_is_opt_in_and_preserves_legacy_overflow_by_default():
    graph = SceneGraph("legacy-overflow")
    graph.add(SceneNode("parent", Rect(0, 0, 2, 2)))
    graph.add(SceneNode("child", Rect(1, 1, 4, 4), parent_id="parent",
                        fill_color=(1, 2, 3, 255)))
    child = graph.compile().commands[-1]
    assert child.clip is None
    surface = SoftwareRasterizer().render_scene(8, 8, graph.compile())
    assert surface.pixel_at(4, 4) == (1, 2, 3, 255)


def test_intermediate_non_clipping_node_preserves_ancestor_clip():
    graph = SceneGraph("inherited-through-node")
    graph.add(SceneNode("root", Rect(0, 0, 3, 3), clip_children=True))
    graph.add(SceneNode("middle", Rect(1, 1, 6, 6), parent_id="root"))
    graph.add(SceneNode("leaf", Rect(1, 1, 4, 4), parent_id="middle",
                        fill_color=(20, 40, 60, 255)))
    leaf = graph.compile().commands[-1]
    assert leaf.clip == Rect(0, 0, 3, 3)
    surface = SoftwareRasterizer().render_scene(8, 8, graph.compile())
    assert surface.pixel_at(2, 2) == (20, 40, 60, 255)
    assert surface.pixel_at(4, 4) == (0, 0, 0, 0)


def test_empty_nested_clip_prunes_descendant_subtree():
    graph = SceneGraph("empty-clip")
    graph.add(SceneNode("root", Rect(0, 0, 2, 2), clip_children=True))
    graph.add(SceneNode("outside", Rect(5, 5, 2, 2), parent_id="root",
                        clip_children=True))
    graph.add(SceneNode("descendant", Rect(0, 0, 8, 8), parent_id="outside",
                        fill_color=(255, 0, 255, 255)))
    frame = graph.compile()
    assert [command.node_id for command in frame.commands] == ["root", "outside"]
    surface = SoftwareRasterizer().render_scene(8, 8, frame)
    assert all(surface.pixel_at(x, y) == (0, 0, 0, 0)
               for y in range(8) for x in range(8))


def test_sibling_clip_state_is_independent():
    graph = SceneGraph("sibling-clip")
    graph.add(SceneNode("clipped-parent", Rect(0, 0, 2, 2), clip_children=True))
    graph.add(SceneNode("clipped-child", Rect(0, 0, 4, 4),
                        parent_id="clipped-parent", fill_color=(255, 0, 0, 255)))
    graph.add(SceneNode("free-parent", Rect(4, 0, 2, 2)))
    graph.add(SceneNode("free-child", Rect(0, 0, 4, 4), parent_id="free-parent",
                        fill_color=(0, 0, 255, 255)))
    commands = {command.node_id: command for command in graph.compile().commands}
    assert commands["clipped-child"].clip == Rect(0, 0, 2, 2)
    assert commands["free-child"].clip is None


def test_clip_children_requires_boolean():
    with pytest.raises(SceneError, match="clip_children"):
        SceneNode("invalid", Rect(0, 0, 1, 1), clip_children=1)
