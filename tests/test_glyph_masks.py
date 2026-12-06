import hashlib

import pytest

from runtime.assets import LicenseProvenance, LicenseStatus, AssetManifest
from runtime.glyph_masks import (
    GlyphMask, GlyphMaskBudgetExceeded, GlyphMaskError, GlyphMaskLimits, GlyphMaskService,
)
from runtime.presentation import Rect, SemanticNode
from runtime.scene import SceneGraph, SceneNode
from runtime.rasterizer import RasterError, SoftwareRasterizer
from runtime.text_shaping import FontFaceRef, ShapedGlyph, GlyphRun, ShapedText

LICENSE = LicenseProvenance("OFL", "SIL OFL", LicenseStatus.APPROVED,
    creator="fixture", source_uri="urn:font", review_record_id="font-review")
FONT_HASH = hashlib.sha256(b"font").hexdigest()
TEXT_HASH = hashlib.sha256(b"A").hexdigest()
FONT = FontFaceRef(AssetManifest("font", "1", FONT_HASH, "font/ttf", 64, LICENSE), "Fixture")
SHAPED = ShapedText(TEXT_HASH, (GlyphRun("font", "1", FONT_HASH, TEXT_HASH,
    0, 1, (ShapedGlyph(65, 0, 1, 2.0),), 1.0, -0.2, 0.0, 2.0, 0.0,
    "und", "Zyyy", "ltr", (), 1),))


class FakeMaskProvider:
    def __init__(self, mask=None, error=None):
        self.mask = mask or GlyphMask(2, 2, bytes((255, 128, 0, 255)))
        self.error = error
        self.calls = []

    def rasterize(self, font_asset_id, font_version, font_content_hash, glyph_id, pixel_size):
        self.calls.append((font_asset_id, font_version, font_content_hash, glyph_id, pixel_size))
        if self.error:
            raise self.error
        return self.mask


def test_mask_service_preserves_font_identity_cluster_and_advances():
    provider = FakeMaskProvider()
    prepared = GlyphMaskService(provider).prepare(SHAPED, x=3, baseline_y=8, font_size_px=12)
    assert provider.calls == [("font", "1", FONT_HASH, 65, 12.0)]
    glyph = prepared.glyphs[0]
    assert (glyph.x, glyph.y, glyph.advance_x, glyph.glyph_id) == (3, 8, 2.0, 65)
    assert (glyph.source_cluster_start, glyph.source_cluster_end) == (0, 1)
    assert prepared.total_pixels == 4


def test_glyph_offsets_are_applied_without_changing_pen_advance():
    offset_shape = ShapedText(TEXT_HASH, (GlyphRun("font", "1", FONT_HASH, TEXT_HASH,
        0, 1, (ShapedGlyph(65, 0, 1, 2.0, 0.0, 1.5, 2.0),),
        1.0, -0.2, 0.0, 2.0, 0.0, "und", "Zyyy", "ltr", (), 1),))
    glyph = GlyphMaskService(FakeMaskProvider()).prepare(
        offset_shape, x=3, baseline_y=8).glyphs[0]
    assert (glyph.x, glyph.y, glyph.advance_x) == (4.5, 6.0, 2.0)


def test_mask_dimensions_and_aggregate_budgets_are_enforced():
    with pytest.raises(GlyphMaskBudgetExceeded, match="dimensions"):
        GlyphMaskService(FakeMaskProvider(GlyphMask(3, 1, b"abc")),
            limits=GlyphMaskLimits(max_dimension=2)).prepare(SHAPED)
    with pytest.raises(GlyphMaskBudgetExceeded, match="aggregate"):
        GlyphMaskService(FakeMaskProvider(),
            limits=GlyphMaskLimits(max_total_pixels=3)).prepare(SHAPED)


def test_provider_failure_is_explicit_and_not_silently_skipped():
    with pytest.raises(GlyphMaskError, match="provider failed"):
        GlyphMaskService(FakeMaskProvider(error=RuntimeError("fake"))).prepare(SHAPED)


def test_scene_compile_preserves_semantics_and_shaped_text():
    semantic = SemanticNode("label", "text", "A")
    scene = SceneGraph("text-scene")
    scene.add(SceneNode("label", Rect(0, 0, 2, 2), semantics=semantic, shaped_text=SHAPED))
    command = scene.compile().commands[0]
    assert command.semantics is semantic
    assert command.shaped_text is SHAPED


def test_scene_text_requires_prepared_glyph_masks_and_renders_mask_in_linear_space():
    scene = SceneGraph("text-scene")
    scene.add(SceneNode("label", Rect(0, 0, 2, 2), shaped_text=SHAPED,
                        text_color=(255, 0, 0, 255)))
    frame = scene.compile()
    with pytest.raises(RasterError, match="prepared glyph masks missing"):
        SoftwareRasterizer().render_scene(3, 3, frame)
    prepared = GlyphMaskService(FakeMaskProvider()).prepare(SHAPED)
    surface = SoftwareRasterizer().render_scene(3, 3, frame,
        prepared_glyph_masks={"label": prepared})
    assert surface.pixel_at(0, 0) == (255, 0, 0, 255)
    assert surface.pixel_at(1, 0) == (128, 0, 0, 128)
    assert surface.pixel_at(0, 1) == (0, 0, 0, 0)


def test_mask_coverage_respects_scene_clip_and_opacity():
    scene = SceneGraph("clip-text")
    scene.add(SceneNode("parent", Rect(0, 0, 1, 2), clip_children=True))
    scene.add(SceneNode("label", Rect(0, 0, 2, 2), parent_id="parent",
        opacity=0.5, shaped_text=SHAPED, text_color=(255, 255, 255, 255)))
    prepared = GlyphMaskService(FakeMaskProvider()).prepare(SHAPED)
    surface = SoftwareRasterizer().render_scene(2, 2, scene.compile(),
        prepared_glyph_masks={"label": prepared})
    assert surface.pixel_at(0, 0) == (128, 128, 128, 128)
    assert surface.pixel_at(1, 0) == (0, 0, 0, 0)


def test_glyph_mask_contract_rejects_mismatched_coverage():
    with pytest.raises(GlyphMaskError, match="exactly"):
        GlyphMask(2, 2, b"short")
