import hashlib

import pytest

from runtime.assets import AssetManifest, LicenseProvenance, LicenseStatus
from runtime.color_management import (
    AlphaMode, ColorSpaceId, ColorTransformService, CPUColorTransformer,
)
from runtime.presentation import Rect
from runtime.scene import SceneGraph, SceneNode
from runtime.text_shaping import (
    FontFaceRef, GlyphRun, ShapedGlyph, ShapedText, TextRun, TextShapeService,
)
from runtime.theme import (
    ThemeAssetRef, ThemeError, ThemeManifest, ThemeResolver, ThemeToken, TokenFallback,
)
from runtime.theme_adapters import (
    ThemeAdapterError, ThemeColorAdapter, ThemeGeometryAdapter,
    ThemeTypographyAdapter, ThemeMotionAdapter, ThemeStateAdapter,
)


LICENSE = LicenseProvenance(
    "OFL", "SIL OFL", LicenseStatus.APPROVED, creator="fixture",
    source_uri="urn:fixture:font", review_record_id="theme-adapter-font",
)


def make_font(asset_id="font.body", version="1", weight=400, style="normal"):
    digest = hashlib.sha256(asset_id.encode()).hexdigest()
    manifest = AssetManifest(asset_id, version, digest, "font/ttf", 1024, LICENSE)
    return FontFaceRef(manifest, "Fixture Sans", weight, style)


def resolved_snapshot(tokens, assets=(), features=()):
    manifest = ThemeManifest(
        "mainspace.adapter-test", "1.0.0", "theme.test", "1", tuple(tokens),
        tuple(assets), tuple(features), provenance={"author": "test", "review_record_id": "adapter"},
    )
    return ThemeResolver().resolve(manifest)


def color_token(token_id="color.surface.canvas", rgba=(0.25, 0.5, 0.75, 1.0),
                space="srgb"):
    return ThemeToken(token_id, "color", token_id, 1,
                      {"color_space": space, "rgba": rgba, "alpha_mode": "straight"},
                      TokenFallback("required"))


def geometry_token(token_id, value):
    return ThemeToken(token_id, "geometry", token_id, 1,
                      {"value": value, "unit": "logical_px"}, TokenFallback("required"))


def typography_token(font, fallback=(), *, size=18, weight=400, style="normal"):
    refs = (font,) + tuple(fallback)
    assets = tuple(ThemeAssetRef(item.manifest.asset_id, item.manifest.version,
                                 item.manifest.content_hash) for item in refs)
    token = ThemeToken(
        "typography.body.default", "typography", "typography.body.default", 1,
        {"font_ref": assets[0].to_dict(),
         "fallback_fonts": tuple(item.to_dict() for item in assets[1:]),
         "font_size": {"value": size, "unit": "logical_px"},
         "weight": weight, "style": style,
         "letter_spacing": {"value": 0.25, "unit": "logical_px"},
         "line_height": {"value": 24, "unit": "logical_px"}},
        TokenFallback("required"),
    )
    return token, assets


def test_color_adapter_converts_srgb_token_to_legacy_scene_rgba():
    snapshot = resolved_snapshot([color_token()])
    adapter = ThemeColorAdapter(ColorTransformService(CPUColorTransformer()))
    result = adapter.resolve(snapshot, "color.surface.canvas")
    assert result.color_space is ColorSpaceId.SRGB
    assert result.alpha_mode is AlphaMode.STRAIGHT
    assert result.scene_rgba() == (64, 128, 191, 255)


def test_color_adapter_converts_linear_srgb_before_scene_projection():
    snapshot = resolved_snapshot([color_token(rgba=(0.5, 0.25, 0.0, 0.5), space="linear-srgb")])
    result = ThemeColorAdapter(ColorTransformService(CPUColorTransformer())).resolve(
        snapshot, "color.surface.canvas")
    assert result.scene_rgba() == (188, 137, 0, 128)


def test_color_adapter_rejects_missing_or_wrong_type_tokens():
    adapter = ThemeColorAdapter(ColorTransformService(CPUColorTransformer()))
    snapshot = resolved_snapshot([geometry_token("geometry.width", 10)])
    with pytest.raises(ThemeAdapterError, match="missing"):
        adapter.resolve(snapshot, "color.missing")
    with pytest.raises(ThemeAdapterError, match="must have type color"):
        adapter.resolve(snapshot, "geometry.width")


def test_color_adapter_preserves_explicit_straight_alpha_and_zero_alpha():
    snapshot = resolved_snapshot([color_token(rgba=(1.0, 0.5, 0.0, 0.0))])
    result = ThemeColorAdapter(ColorTransformService(CPUColorTransformer())).resolve(
        snapshot, "color.surface.canvas")
    assert result.scene_rgba() == (255, 128, 0, 0)


def test_typography_adapter_resolves_exact_font_and_builds_existing_text_run():
    primary = make_font()
    fallback = make_font("font.fallback")
    token, assets = typography_token(primary, (fallback,))
    snapshot = resolved_snapshot([token], assets, ("typography-v1",))
    fonts = {item.manifest.asset_id: item for item in (primary, fallback)}
    adapter = ThemeTypographyAdapter(lambda asset_id, version, digest: fonts[asset_id])
    style = adapter.resolve(snapshot, token.token_id)
    run = style.make_text_run("繁體中文 Mainspace", language="zh-Hant", script="Hani")
    assert isinstance(run, TextRun)
    assert run.font is primary
    assert run.fallback_fonts == (fallback,)
    assert run.font_size_px == 18
    assert run.letter_spacing_px == 0.25
    assert run.line_height_px == 24
    assert run.language == "zh-Hant"


def test_typography_adapter_rejects_resolver_identity_substitution():
    primary = make_font()
    token, assets = typography_token(primary)
    snapshot = resolved_snapshot([token], assets, ("typography-v1",))
    wrong = make_font("font.substituted")
    adapter = ThemeTypographyAdapter(lambda *_: wrong)
    with pytest.raises(ThemeAdapterError, match="exact Theme asset reference"):
        adapter.resolve(snapshot, token.token_id)


def test_typography_adapter_rejects_font_weight_or_style_mismatch():
    primary = make_font(weight=500)
    token, assets = typography_token(primary, weight=400)
    snapshot = resolved_snapshot([token], assets, ("typography-v1",))
    adapter = ThemeTypographyAdapter(lambda *_: primary)
    with pytest.raises(ThemeAdapterError, match="weight/style"):
        adapter.resolve(snapshot, token.token_id)


def test_typography_adapter_rejects_missing_and_wrong_type_tokens():
    adapter = ThemeTypographyAdapter(lambda *_: make_font())
    snapshot = resolved_snapshot([geometry_token("geometry.width", 10)])
    with pytest.raises(ThemeAdapterError, match="missing"):
        adapter.resolve(snapshot, "typography.missing")
    with pytest.raises(ThemeAdapterError, match="must have type typography"):
        adapter.resolve(snapshot, "geometry.width")


def test_geometry_adapter_keeps_logical_units_and_builds_scene_rect():
    snapshot = resolved_snapshot([
        geometry_token("geometry.width.panel", 320),
        geometry_token("geometry.height.panel", 180),
    ], features=("geometry-v1",))
    adapter = ThemeGeometryAdapter()
    width = adapter.resolve(snapshot, "geometry.width.panel")
    assert width.value == 320
    assert width.unit == "logical_px"
    assert adapter.resolve_rect(snapshot, x=12, y=24,
                                width_token_id="geometry.width.panel",
                                height_token_id="geometry.height.panel") == Rect(12, 24, 320, 180)


def test_geometry_adapter_rejects_zero_rect_extent_and_nonfinite_coordinates():
    snapshot = resolved_snapshot([
        geometry_token("geometry.width.panel", 0),
        geometry_token("geometry.height.panel", 180),
    ], features=("geometry-v1",))
    adapter = ThemeGeometryAdapter()
    with pytest.raises(ThemeAdapterError, match="must be positive"):
        adapter.resolve_rect(snapshot, x=0, y=0,
                             width_token_id="geometry.width.panel",
                             height_token_id="geometry.height.panel")
    with pytest.raises(ThemeAdapterError, match="finite logical coordinate"):
        adapter.resolve_rect(snapshot, x=float("nan"), y=0,
                             width_token_id="geometry.width.panel",
                             height_token_id="geometry.height.panel")


def test_adapters_reject_unvalidated_snapshot_input():
    with pytest.raises(ThemeAdapterError, match="ResolvedThemeSnapshot"):
        ThemeGeometryAdapter().resolve(None, "geometry.width")


def test_adapted_color_geometry_and_shaped_text_feed_existing_scene_contracts():
    primary = make_font()
    color = color_token("color.surface.panel", (0.1, 0.2, 0.3, 1.0))
    text_color = color_token("color.content.primary", (0.9, 0.9, 0.9, 1.0))
    typography, assets = typography_token(primary)
    width = geometry_token("geometry.width.panel", 120)
    height = geometry_token("geometry.height.panel", 48)
    snapshot = resolved_snapshot(
        [color, text_color, typography, width, height], assets,
        ("typography-v1", "geometry-v1"),
    )
    colors = ThemeColorAdapter(ColorTransformService(CPUColorTransformer()))
    geometry = ThemeGeometryAdapter()
    text_style = ThemeTypographyAdapter(lambda *_: primary).resolve(
        snapshot, typography.token_id)
    run = text_style.make_text_run("Mainspace")

    class FixtureShaper:
        def shape(self, request, limits):
            glyphs = tuple(ShapedGlyph(ord(char), index, index + 1, 8.0)
                           for index, char in enumerate(request.text))
            glyph_run = GlyphRun(
                request.font.manifest.asset_id, request.font.manifest.version,
                request.font.manifest.content_hash, request.source_text_hash,
                0, len(request.text), glyphs, 10.0, -3.0, 2.0,
                8.0 * len(glyphs), 0.0, request.language, request.script,
                request.direction, request.features, len(glyphs),
            )
            return ShapedText(request.source_text_hash, (glyph_run,))

    shaped = TextShapeService(FixtureShaper()).shape(run)
    bounds = geometry.resolve_rect(
        snapshot, x=4, y=8, width_token_id=width.token_id,
        height_token_id=height.token_id,
    )
    scene = SceneGraph("theme-adapter-scene")
    scene.add(SceneNode(
        "panel", bounds, fill_color=colors.resolve(snapshot, color.token_id).scene_rgba(),
        text_color=colors.resolve(snapshot, text_color.token_id).scene_rgba(),
        text_font_size_px=text_style.font_size_px,
        text_line_height_px=text_style.line_height_px,
        shaped_text=shaped,
    ))
    frame = scene.compile()
    assert frame.commands[0].bounds == Rect(4, 8, 120, 48)
    assert frame.commands[0].fill_color == (26, 51, 77, 255)
    assert frame.commands[0].text_color == (230, 230, 230, 255)
    assert frame.commands[0].shaped_text is shaped
    assert frame.commands[0].text_font_size_px == 18


def motion_token(token_id="motion.transition.standard", *, duration=320,
                 easing="ease-out", reduced=None):
    return ThemeToken(
        token_id, "motion", token_id, 1,
        {"duration_ms": duration, "easing": easing,
         "reduced_motion": reduced or {"mode": "instant"}},
        TokenFallback("required"),
    )


def state_token(state_id, *, cues=("text-label", "icon", "outline"),
                severity=None, announce=None):
    severity = severity or {
        "warning": "warning", "error": "error", "recovery": "critical",
        "os-owned-critical": "critical",
    }.get(state_id, "none")
    announce = announce if announce is not None else state_id in {
        "warning", "error", "recovery", "os-owned-critical",
    }
    token_id = f"state.{state_id}"
    return ThemeToken(
        token_id, "state", token_id, 1,
        {"state_id": state_id, "label_key": f"accessibility.state.{state_id}",
         "visual_cues": cues, "severity": severity, "announce": announce},
        TokenFallback("required"),
    )


def test_motion_adapter_resolves_normal_motion_and_reduced_instant():
    token = motion_token()
    snapshot = resolved_snapshot([token], features=("motion-v1",))
    adapter = ThemeMotionAdapter()
    normal = adapter.resolve(snapshot, token.token_id, reduced_motion=False)
    reduced = adapter.resolve(snapshot, token.token_id, reduced_motion=True)
    assert (normal.mode, normal.duration_ms, normal.easing) == ("animate", 320, "ease-out")
    assert (reduced.mode, reduced.duration_ms) == ("instant", 0)


def test_motion_adapter_resolves_reduced_static_and_fade_deterministically():
    static = motion_token("motion.transition.static", reduced={"mode": "static"})
    fade = motion_token("motion.transition.fade", reduced={"mode": "fade", "duration_ms": 80})
    snapshot = resolved_snapshot([static, fade], features=("motion-v1",))
    adapter = ThemeMotionAdapter()
    static_plan = adapter.resolve(snapshot, static.token_id, reduced_motion=True)
    fade_plan = adapter.resolve(snapshot, fade.token_id, reduced_motion=True)
    assert (static_plan.mode, static_plan.duration_ms) == ("static", 0)
    assert (fade_plan.mode, fade_plan.duration_ms, fade_plan.easing) == ("fade", 80, "linear")


def test_motion_adapter_requires_explicit_boolean_preference():
    token = motion_token()
    snapshot = resolved_snapshot([token], features=("motion-v1",))
    with pytest.raises(ThemeAdapterError, match="explicit boolean"):
        ThemeMotionAdapter().resolve(snapshot, token.token_id, reduced_motion=1)


def test_state_adapter_resolves_non_color_state_and_accessible_label():
    token = state_token("focus")
    snapshot = resolved_snapshot([token], features=("state-v1",))
    result = ThemeStateAdapter().resolve(snapshot, token.token_id)
    assert result.state_id == "focus"
    assert result.label_key == "accessibility.state.focus"
    assert result.visual_cues == ("text-label", "icon", "outline")
    assert result.severity == "none"


@pytest.mark.parametrize("state_id", [
    "focus", "selected", "pressed", "disabled", "loading", "warning",
    "error", "recovery", "os-owned-critical",
])
def test_all_required_semantic_states_are_resolvable(state_id):
    token = state_token(state_id)
    snapshot = resolved_snapshot([token], features=("state-v1",))
    result = ThemeStateAdapter().resolve(snapshot, token.token_id)
    assert result.state_id == state_id
    assert result.visual_cues
    assert result.label_key


@pytest.mark.parametrize("cues", [(), ("color",)])
def test_state_schema_rejects_color_only_or_empty_cues(cues):
    token = state_token("error", cues=cues)
    with pytest.raises(ThemeError, match="visual cues"):
        ThemeResolver().resolve(resolved_snapshot([token], features=("state-v1",)))


def test_state_schema_rejects_unknown_state_or_mismatched_role():
    token = ThemeToken(
        "state.unknown", "state", "state.unknown", 1,
        {"state_id": "unknown", "label_key": "state.unknown",
         "visual_cues": ("text-label",), "severity": "none", "announce": False},
        TokenFallback("required"),
    )
    with pytest.raises(ThemeError, match="supported state"):
        ThemeResolver().resolve(resolved_snapshot([token], features=("state-v1",)))


def test_critical_states_must_be_announceable_and_keep_severity():
    token = state_token("os-owned-critical", severity="none", announce=False)
    with pytest.raises(ThemeError, match="severity"):
        ThemeResolver().resolve(resolved_snapshot([token], features=("state-v1",)))
    token = state_token("error", announce=False)
    with pytest.raises(ThemeError, match="announceable"):
        ThemeResolver().resolve(resolved_snapshot([token], features=("state-v1",)))


def test_state_tokens_cannot_be_omitted_or_claim_authority():
    token = state_token("recovery")
    token = ThemeToken(token.token_id, token.token_type, token.semantic_role,
                       token.value_version, token.value, TokenFallback("omit"))
    with pytest.raises(ThemeError, match="cannot be omitted"):
        ThemeResolver().resolve(resolved_snapshot([token], features=("state-v1",)))


def test_state_adapter_does_not_change_focus_or_trust_authority():
    token = state_token("os-owned-critical")
    snapshot = resolved_snapshot([token], features=("state-v1",))
    result = ThemeStateAdapter().resolve(snapshot, token.token_id)
    assert result.state_id == "os-owned-critical"
    assert result.severity == "critical"
    assert result.announce is True
