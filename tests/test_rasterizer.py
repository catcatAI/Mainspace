import pytest

from runtime.presentation import Rect
from runtime.scene import SceneGraph, SceneNode
from runtime.rasterizer import (
    PixelFormat, RasterCommand, RasterImageCommand, RasterError, RasterLimits,
    SoftwareRasterizer, Transform2D,
)


def command(name, bounds, color, **kwargs):
    return RasterCommand(name, bounds, color, **kwargs)


def test_solid_rectangle_rasterizes_with_rgba8_premultiplied_output():
    surface = SoftwareRasterizer().render(
        4, 3, (command("red", Rect(1, 1, 2, 1), (255, 0, 0, 255)),))
    assert surface.pixel_format is PixelFormat.RGBA8_PREMULTIPLIED
    assert surface.pixel_at(0, 0) == (0, 0, 0, 0)
    assert surface.pixel_at(1, 1) == (255, 0, 0, 255)
    assert surface.pixel_at(2, 1) == (255, 0, 0, 255)
    assert surface.pixel_at(3, 1) == (0, 0, 0, 0)


def test_z_order_is_stable_and_later_higher_layer_overlays():
    surface = SoftwareRasterizer().render(
        1, 1,
        (
            command("blue", Rect(0, 0, 1, 1), (0, 0, 255, 255), z_index=2),
            command("red", Rect(0, 0, 1, 1), (255, 0, 0, 255), z_index=1),
        ),
    )
    assert surface.pixel_at(0, 0) == (0, 0, 255, 255)


def test_alpha_blending_uses_premultiplied_channels():
    surface = SoftwareRasterizer().render(
        1, 1, (command("half-red", Rect(0, 0, 1, 1), (255, 0, 0, 128)),))
    assert surface.pixel_at(0, 0) == (128, 0, 0, 128)


def test_opacity_multiplies_source_alpha():
    surface = SoftwareRasterizer().render(
        1, 1,
        (command("half-opacity", Rect(0, 0, 1, 1), (0, 255, 0, 255),
                 opacity=0.5),),
    )
    assert surface.pixel_at(0, 0) == (0, 128, 0, 128)


def test_translation_and_scale_transform_geometry():
    transform = Transform2D(a=2, d=2, tx=1, ty=0)
    surface = SoftwareRasterizer().render(
        5, 3,
        (command("scaled", Rect(0, 0, 1, 1), (1, 2, 3, 255),
                 transform=transform),),
    )
    assert surface.pixel_at(1, 0) == (0, 0, 0, 255)
    assert surface.pixel_at(2, 1) == (0, 0, 0, 255)
    assert surface.pixel_at(3, 1) == (0, 0, 0, 0)


def test_rotation_uses_inverse_transform_for_pixel_coverage():
    transform = Transform2D(a=0, b=1, c=-1, d=0, tx=3, ty=0)
    surface = SoftwareRasterizer().render(
        4, 3,
        (command("rotated", Rect(0, 0, 2, 1), (9, 8, 7, 255),
                 transform=transform),),
    )
    assert surface.pixel_at(2, 0) == (1, 1, 1, 255)
    assert surface.pixel_at(2, 1) == (1, 1, 1, 255)
    assert surface.pixel_at(0, 0) == (0, 0, 0, 0)


def test_clip_rect_restricts_visible_pixels():
    surface = SoftwareRasterizer().render(
        4, 4,
        (command("clipped", Rect(0, 0, 4, 4), (255, 255, 0, 255),
                 clip=Rect(1, 1, 1, 2)),),
    )
    assert surface.pixel_at(1, 1) == (255, 255, 0, 255)
    assert surface.pixel_at(1, 2) == (255, 255, 0, 255)
    assert surface.pixel_at(0, 1) == (0, 0, 0, 0)
    assert surface.pixel_at(2, 1) == (0, 0, 0, 0)


def test_negative_and_offscreen_geometry_is_clipped_to_surface():
    surface = SoftwareRasterizer().render(
        2, 2, (command("overscan", Rect(-1, -1, 3, 3), (5, 6, 7, 255)),))
    assert all(surface.pixel_at(x, y) == (0, 0, 1, 255)
               for y in range(2) for x in range(2))


def test_background_color_is_converted_to_premultiplied_format():
    surface = SoftwareRasterizer().render(1, 1, (), background=(200, 100, 50, 128))
    assert surface.pixel_at(0, 0) == (74, 16, 4, 128)


def test_surface_dimensions_and_memory_limits_are_enforced():
    rasterizer = SoftwareRasterizer(limits=RasterLimits(
        max_width=4, max_height=4, max_pixels=8, max_bytes=32))
    with pytest.raises(RasterError, match="dimension"):
        rasterizer.render(5, 1, ())
    with pytest.raises(RasterError, match="memory"):
        rasterizer.render(3, 3, ())


def test_command_count_and_duplicate_ids_are_rejected():
    rasterizer = SoftwareRasterizer(limits=RasterLimits(max_commands=1))
    item = command("same", Rect(0, 0, 1, 1), (1, 2, 3, 255))
    with pytest.raises(RasterError, match="bounded"):
        rasterizer.render(1, 1, (item, item))
    with pytest.raises(RasterError, match="duplicate"):
        SoftwareRasterizer().render(
            1, 1, (item, command("same", Rect(0, 0, 1, 1), (2, 3, 4, 255))))


def test_invalid_transform_and_command_values_are_rejected():
    with pytest.raises(RasterError, match="invertible"):
        Transform2D(a=0, b=0, c=0, d=0)
    with pytest.raises(RasterError, match="color"):
        command("bad", Rect(0, 0, 1, 1), (0, 0, 0, 256))
    with pytest.raises(RasterError, match="opacity"):
        command("bad-opacity", Rect(0, 0, 1, 1), (0, 0, 0, 255), opacity=2)


def test_render_is_deterministic_and_surface_payload_is_immutable():
    commands = (
        command("a", Rect(0, 0, 2, 2), (30, 40, 50, 200)),
        command("b", Rect(1, 1, 2, 2), (10, 20, 30, 100), z_index=1),
    )
    first = SoftwareRasterizer().render(3, 3, commands)
    second = SoftwareRasterizer().render(3, 3, commands)
    assert first == second
    assert isinstance(first.pixels, bytes)
    with pytest.raises(RasterError, match="outside"):
        first.pixel_at(3, 0)


def test_raster_work_budget_rejects_excessive_pixel_operations():
    rasterizer = SoftwareRasterizer(limits=RasterLimits(max_pixel_operations=3))
    with pytest.raises(RasterError, match="work budget"):
        rasterizer.render(
            4, 4, (command("large", Rect(0, 0, 2, 2), (1, 2, 3, 255)),))


def test_non_finite_transformed_coordinates_are_rejected():
    transform = Transform2D(a=1e308, d=1e308)
    item = command("overflow", Rect(1e308, 0, 1, 1), (1, 2, 3, 255),
                   transform=transform)
    with pytest.raises(RasterError, match="finite coordinate"):
        SoftwareRasterizer().render(1, 1, (item,))


def test_scene_frame_renders_solid_fill_nodes():
    scene = SceneGraph("desktop")
    scene.add(SceneNode("panel", Rect(0, 0, 2, 2),
                        fill_color=(20, 30, 40, 255)))
    scene.add(SceneNode("button", Rect(1, 1, 1, 1), parent_id="panel",
                        fill_color=(200, 100, 50, 255), z_index=1))
    surface = SoftwareRasterizer().render_scene(2, 2, scene.compile())
    assert surface.pixel_at(0, 0) == (2, 3, 5, 255)
    assert surface.pixel_at(1, 1) == (147, 32, 8, 255)


def test_scene_frame_asset_commands_fail_explicitly_until_decoder_exists():
    from runtime.presentation import AssetRef
    from runtime.scene import SceneFrame, DrawCommand
    asset = AssetRef("icon", "a" * 64, "image/png", 10)
    frame = SceneFrame("desktop", 1, (
        DrawCommand("image", Rect(0, 0, 1, 1), 0, 1.0, asset),
    ))
    with pytest.raises(RasterError, match="asset decoder"):
        SoftwareRasterizer().render_scene(1, 1, frame)


def test_peak_working_memory_budget_accounts_for_mutable_and_immutable_buffers():
    rasterizer = SoftwareRasterizer(limits=RasterLimits(
        max_width=2, max_height=2, max_pixels=4, max_bytes=16,
        max_working_bytes=31))
    with pytest.raises(RasterError, match="memory"):
        rasterizer.render(2, 2, ())


def test_scene_inherited_clip_reaches_rasterizer_and_limits_pixels():
    scene = SceneGraph("inherited-raster-clip")
    scene.add(SceneNode("root", Rect(1, 1, 2, 2), clip_children=True))
    scene.add(SceneNode("child", Rect(-1, -1, 4, 4), parent_id="root",
                        fill_color=(200, 10, 20, 255)))
    surface = SoftwareRasterizer().render_scene(4, 4, scene.compile())
    assert surface.pixel_at(0, 0) == (0, 0, 0, 0)
    assert surface.pixel_at(1, 1) == (147, 1, 2, 255)
    assert surface.pixel_at(2, 2) == (147, 1, 2, 255)
    assert surface.pixel_at(3, 2) == (0, 0, 0, 0)


def test_inherited_clip_intersects_surface_edges_without_invalid_rectangles():
    scene = SceneGraph("clip-surface-edge")
    scene.add(SceneNode("root", Rect(-1, -1, 3, 3), clip_children=True))
    scene.add(SceneNode("child", Rect(-2, -2, 6, 6), parent_id="root",
                        fill_color=(1, 2, 3, 255)))
    surface = SoftwareRasterizer().render_scene(2, 2, scene.compile())
    assert all(surface.pixel_at(x, y) == (0, 0, 0, 255)
               for y in range(2) for x in range(2))


def test_surface_declares_linear_srgb_and_linear_premultiplied_alpha():
    from runtime.color_management import AlphaMode, ColorSpaceId
    surface = SoftwareRasterizer().render(1, 1, ())
    assert surface.color_space is ColorSpaceId.LINEAR_SRGB
    assert surface.alpha_mode is AlphaMode.PREMULTIPLIED


def test_solid_fill_is_linearized_before_premultiplied_blend():
    surface = SoftwareRasterizer().render(
        1, 1, (command("half-white", Rect(0, 0, 1, 1), (255, 255, 255, 128)),))
    assert surface.pixel_at(0, 0) == (128, 128, 128, 128)


def test_prepared_linear_premultiplied_image_blits_with_opacity_and_clip():
    from runtime.color_management import AlphaMode, ColorBuffer, ColorSpaceId
    from runtime.scene import DrawCommand, SceneFrame
    pixels = ColorBuffer(2, 1, bytes((255, 0, 0, 255, 0, 255, 0, 128)),
                         ColorSpaceId.LINEAR_SRGB, AlphaMode.PREMULTIPLIED)
    prepared = type("Prepared", (), {"bounds": Rect(0, 0, 2, 1), "pixels": pixels,
                                     "z_index": 2, "opacity": 0.5,
                                     "clip": Rect(0, 0, 1, 1)})()
    frame = SceneFrame("image", 1, (DrawCommand("img", Rect(0, 0, 2, 1), 2, 1.0,
                                                   object()),))
    surface = SoftwareRasterizer().render_scene(2, 1, frame, prepared_assets={"img": prepared})
    assert surface.pixel_at(0, 0) == (128, 0, 0, 128)
    assert surface.pixel_at(1, 0) == (0, 0, 0, 0)


def test_image_command_rejects_non_working_space_and_invalid_source_rect():
    from runtime.color_management import AlphaMode, ColorBuffer, ColorSpaceId
    pixels = ColorBuffer(1, 1, bytes((1, 1, 1, 255)), ColorSpaceId.SRGB, AlphaMode.STRAIGHT)
    with pytest.raises(RasterError, match="linear-sRGB"):
        RasterImageCommand("bad", Rect(0, 0, 1, 1), pixels)
    working = ColorBuffer(1, 1, bytes((1, 1, 1, 255)), ColorSpaceId.LINEAR_SRGB, AlphaMode.PREMULTIPLIED)
    with pytest.raises(RasterError, match="source_rect"):
        RasterImageCommand("bad-rect", Rect(0, 0, 1, 1), working, source_rect=(0, 0, 2, 1))
