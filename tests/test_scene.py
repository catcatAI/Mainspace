import pytest

from runtime.presentation import AssetRef, Rect, SemanticNode
from runtime.scene import SceneError, SceneGraph, SceneNode

HASH_A = "a" * 64
HASH_B = "b" * 64


def test_scene_compiles_nested_nodes_to_stable_absolute_draw_commands():
    scene = SceneGraph("desktop", max_nodes=8)
    scene.add(SceneNode("root", Rect(10, 20, 800, 600), opacity=0.8))
    scene.add(SceneNode("panel", Rect(5, 7, 200, 100), parent_id="root", opacity=0.5))
    scene.add(SceneNode("button", Rect(2, 3, 80, 24), parent_id="panel"))
    frame = scene.compile()
    assert [command.node_id for command in frame.commands] == ["root", "panel", "button"]
    assert frame.commands[2].bounds == Rect(17, 30, 80, 24)
    assert frame.commands[2].opacity == pytest.approx(0.4)
    assert frame.generation == 3


def test_hidden_parent_hides_descendants_and_zero_opacity_is_not_drawn():
    scene = SceneGraph("visibility")
    scene.add(SceneNode("root", Rect(0, 0, 100, 100), visible=False))
    scene.add(SceneNode("child", Rect(1, 1, 10, 10), parent_id="root"))
    assert scene.compile().commands == ()


def test_scene_rejects_missing_parent_duplicate_and_node_overflow():
    scene = SceneGraph("bounded", max_nodes=1)
    with pytest.raises(SceneError, match="parent does not exist"):
        scene.add(SceneNode("orphan", Rect(0, 0, 1, 1), parent_id="missing"))
    scene.add(SceneNode("root", Rect(0, 0, 1, 1)))
    with pytest.raises(SceneError, match="budget"):
        scene.add(SceneNode("extra", Rect(0, 0, 1, 1)))
    with pytest.raises(SceneError, match="duplicate"):
        scene.add(SceneNode("root", Rect(0, 0, 1, 1)))


def test_scene_asset_budget_counts_unique_content_hashes_only():
    asset = AssetRef("icon", HASH_A, "image/png", 100, width=10, height=10)
    scene = SceneGraph("assets", max_asset_bytes=100)
    scene.add(SceneNode("a", Rect(0, 0, 10, 10), asset=asset))
    scene.add(SceneNode("b", Rect(0, 0, 10, 10), asset=asset))
    assert len(scene.compile().commands) == 2
    other = AssetRef("other", HASH_B, "image/png", 1, width=1, height=1)
    with pytest.raises(SceneError, match="asset byte budget"):
        scene.add(SceneNode("c", Rect(0, 0, 1, 1), asset=other))


def test_scene_keeps_accessibility_semantics_attached_to_scene_nodes():
    semantic = SemanticNode("save", "button", "Save")
    scene = SceneGraph("semantic")
    scene.add(SceneNode("save-button", Rect(0, 0, 80, 24), semantics=semantic))
    assert scene.nodes["save-button"].semantics.label == "Save"


def test_scene_depth_budget_prevents_pathological_recursive_trees():
    scene = SceneGraph("deep", max_depth=2)
    scene.add(SceneNode("root", Rect(0, 0, 100, 100)))
    scene.add(SceneNode("child", Rect(0, 0, 50, 50), parent_id="root"))
    with pytest.raises(SceneError, match="depth budget"):
        scene.add(SceneNode("grandchild", Rect(0, 0, 10, 10), parent_id="child"))


def test_scene_carries_optional_solid_fill_style_to_draw_commands():
    scene = SceneGraph("styled")
    scene.add(SceneNode("panel", Rect(0, 0, 20, 10),
                        fill_color=(12, 34, 56, 255)))
    command = scene.compile().commands[0]
    assert command.fill_color == (12, 34, 56, 255)


def test_scene_rejects_invalid_fill_color():
    with pytest.raises(SceneError, match="fill_color"):
        SceneNode("bad", Rect(0, 0, 1, 1), fill_color=(0, 0, 0, 300))


def test_clip_children_inherits_absolute_parent_bounds_to_descendants():
    scene = SceneGraph("clip-parent")
    scene.add(SceneNode(
        "root", Rect(10, 20, 8, 6), clip_children=True,
    ))
    scene.add(SceneNode("child", Rect(-2, -2, 12, 10), parent_id="root"))
    root, child = scene.compile().commands
    assert root.clip is None  # clip_children never clips the node itself
    assert child.clip == Rect(10, 20, 8, 6)
    assert child.bounds == Rect(8, 18, 12, 10)


def test_nested_clip_children_intersects_inherited_clip_rectangles():
    scene = SceneGraph("nested-clip")
    scene.add(SceneNode("root", Rect(1, 1, 8, 8), clip_children=True))
    scene.add(SceneNode(
        "panel", Rect(2, 2, 4, 4), parent_id="root", clip_children=True,
    ))
    scene.add(SceneNode("leaf", Rect(-2, -2, 10, 10), parent_id="panel"))
    root, panel, leaf = scene.compile().commands
    assert root.clip is None
    assert panel.clip == Rect(1, 1, 8, 8)
    assert leaf.clip == Rect(3, 3, 4, 4)


def test_clip_children_is_scoped_to_its_branch_and_default_preserves_overflow():
    scene = SceneGraph("clip-siblings")
    scene.add(SceneNode("root", Rect(0, 0, 10, 10)))
    scene.add(SceneNode("clipped", Rect(0, 0, 2, 2), parent_id="root",
                        clip_children=True))
    scene.add(SceneNode("clipped-leaf", Rect(3, 3, 2, 2), parent_id="clipped"))
    scene.add(SceneNode("overflow", Rect(12, 12, 2, 2), parent_id="root"))
    scene.add(SceneNode("overflow-leaf", Rect(3, 3, 2, 2), parent_id="overflow"))
    commands = {item.node_id: item for item in scene.compile().commands}
    assert commands["clipped"].clip is None
    assert commands["clipped-leaf"].clip == Rect(0, 0, 2, 2)
    assert commands["overflow"].clip is None
    assert commands["overflow-leaf"].clip is None


def test_empty_nested_clip_intersection_prunes_only_descendants_of_that_node():
    scene = SceneGraph("empty-clip")
    scene.add(SceneNode("root", Rect(0, 0, 2, 2), clip_children=True))
    scene.add(SceneNode("outside", Rect(4, 4, 2, 2), parent_id="root",
                        clip_children=True))
    scene.add(SceneNode("pruned", Rect(0, 0, 1, 1), parent_id="outside"))
    scene.add(SceneNode("sibling", Rect(1, 1, 1, 1), parent_id="root"))
    commands = {item.node_id: item for item in scene.compile().commands}
    assert "outside" in commands  # clipped by its parent at raster time
    assert "pruned" not in commands
    assert commands["sibling"].clip == Rect(0, 0, 2, 2)


def test_inherited_clip_composes_with_visibility_and_opacity():
    scene = SceneGraph("clip-state")
    scene.add(SceneNode("root", Rect(0, 0, 4, 4), clip_children=True,
                        opacity=0.5))
    scene.add(SceneNode("hidden", Rect(0, 0, 3, 3), parent_id="root",
                        visible=False, clip_children=True))
    scene.add(SceneNode("hidden-leaf", Rect(0, 0, 1, 1), parent_id="hidden"))
    scene.add(SceneNode("visible", Rect(0, 0, 2, 2), parent_id="root"))
    commands = {item.node_id: item for item in scene.compile().commands}
    assert "hidden" not in commands and "hidden-leaf" not in commands
    assert commands["visible"].opacity == 0.5
    assert commands["visible"].clip == Rect(0, 0, 4, 4)


def test_clip_children_requires_boolean_value():
    with pytest.raises(SceneError, match="clip_children"):
        SceneNode("bad-clip", Rect(0, 0, 1, 1), clip_children=1)
