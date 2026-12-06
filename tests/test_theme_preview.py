from dataclasses import replace

import pytest

from runtime.presentation import Rect
from runtime.presentation_supervisor import PresentationSupervisor, SubmitStatus
from runtime.scene import SceneFrame
from runtime.theme import ThemeManifest, ThemeResolver, ThemeToken, TokenFallback
from runtime.theme_preview import ThemeCPUPreview, ThemePreviewError


def color(token_id, rgba):
    return ThemeToken(token_id, "color", token_id, 1,
                      {"color_space": "srgb", "rgba": rgba, "alpha_mode": "straight"},
                      TokenFallback("required"))


def state(state_id, cues=("text-label", "icon", "outline")):
    severity = {"error": "error", "recovery": "critical"}.get(state_id, "none")
    announce = state_id in {"error", "recovery"}
    token_id = f"state.{state_id}"
    return ThemeToken(token_id, "state", token_id, 1,
                      {"state_id": state_id, "label_key": f"state.{state_id}",
                       "visual_cues": cues, "severity": severity, "announce": announce},
                      TokenFallback("required"))


def manifest(theme_id, version, palette, *, omit=()):
    values = {
        "color.surface.canvas": palette[0],
        "color.surface.panel": palette[1],
        "color.content.primary": palette[2],
        "color.state.focus": palette[3],
        "color.state.error": palette[4],
    }
    tokens = [color(key, value) for key, value in values.items() if key not in omit]
    tokens += [state("focus"), state("error"), state("recovery")]
    tokens.append(ThemeToken(
        "motion.transition.standard", "motion", "motion.transition.standard", 1,
        {"duration_ms": 240, "easing": "ease-out",
         "reduced_motion": {"mode": "instant"}}, TokenFallback("required"),
    ))
    return ThemeResolver().resolve(ThemeManifest(
        theme_id, version, f"theme.{theme_id}", "1", tuple(tokens),
        required_features=("semantic-color-v1", "state-v1", "motion-v1"),
        provenance={"author": "cpu-preview-fixture", "review_record_id": "A5"},
    ))


PALETTES = {
    "light": ((0.96, 0.96, 0.96, 1), (1, 1, 1, 1), (0.05, 0.05, 0.05, 1),
              (0.0, 0.25, 0.9, 1), (0.8, 0.0, 0.0, 1)),
    "dark": ((0.04, 0.04, 0.04, 1), (0.12, 0.12, 0.12, 1), (0.95, 0.95, 0.95, 1),
             (0.3, 0.65, 1, 1), (1, 0.3, 0.3, 1)),
    "high-contrast": ((0, 0, 0, 1), (0, 0, 0, 1), (1, 1, 1, 1),
                      (1, 1, 0, 1), (1, 0, 1, 1)),
}


@pytest.mark.parametrize("theme_id", ["light", "dark", "high-contrast"])
def test_cpu_preview_renders_three_semantic_theme_fixtures(theme_id):
    snapshot = manifest(f"fixture.{theme_id}", "1", PALETTES[theme_id])
    result = ThemeCPUPreview(width=96, height=64).render(snapshot)
    assert result.theme_id == f"fixture.{theme_id}"
    assert result.surface.width == 96 and result.surface.height == 64
    assert len(result.frame.commands) == 5
    assert {item.state_id for item in result.states} == {"focus", "error", "recovery"}
    assert result.surface.pixel_at(0, 0) != result.surface.pixel_at(10, 10)


def test_light_dark_and_high_contrast_previews_are_deterministic_and_distinct():
    preview = ThemeCPUPreview(width=96, height=64)
    results = [preview.render(manifest(f"fixture.{name}", "1", palette))
               for name, palette in PALETTES.items()]
    assert results[0].surface != results[1].surface
    assert results[1].surface != results[2].surface
    repeated = preview.render(manifest("fixture.light", "1", PALETTES["light"]))
    assert results[0].surface == repeated.surface


def test_reduced_motion_is_resolved_in_preview_without_changing_scene_geometry():
    snapshot = manifest("fixture.motion", "1", PALETTES["light"])
    preview = ThemeCPUPreview()
    normal = preview.render(snapshot, reduced_motion=False)
    reduced = preview.render(snapshot, reduced_motion=True)
    assert normal.motion.mode == "animate"
    assert reduced.motion.mode == "instant" and reduced.motion.duration_ms == 0
    assert normal.frame.commands == reduced.frame.commands
    assert normal.surface == reduced.surface


def test_preview_rejects_missing_required_visual_token_and_preserves_previous_result():
    preview = ThemeCPUPreview()
    good = preview.render(manifest("fixture.good", "1", PALETTES["light"]))
    bad = manifest("fixture.bad", "1", PALETTES["dark"],
                   omit=("color.state.focus",))
    with pytest.raises(ThemePreviewError, match="resolution failed"):
        preview.render(bad)
    assert good.surface == preview.render(
        manifest("fixture.good", "1", PALETTES["light"])).surface


def test_preview_dimensions_and_raster_work_are_bounded():
    with pytest.raises(ThemePreviewError, match="dimensions"):
        ThemeCPUPreview(width=513, height=64)
    tiny = ThemeCPUPreview(width=1, height=1)
    result = tiny.render(manifest("fixture.tiny", "1", PALETTES["light"]))
    assert result.surface.width == 1


def test_presentation_supervisor_retains_last_known_good_on_stale_theme_frame():
    snapshot = manifest("fixture.lkg", "1", PALETTES["light"])
    rendered = ThemeCPUPreview().render(snapshot)
    supervisor = PresentationSupervisor(max_pending_frames=1)
    first = replace(rendered.frame, generation=1)
    assert supervisor.submit_frame("system-shell", first, now=1).status is SubmitStatus.ACCEPTED
    supervisor.present_pending()
    stale = replace(rendered.frame, generation=1)
    result = supervisor.submit_frame("system-shell", stale, now=2)
    assert result.status is SubmitStatus.REJECTED_STALE
    assert supervisor.snapshot().applications["system-shell"].last_known_good == first


def test_presentation_supervisor_backpressure_does_not_replace_last_known_good():
    rendered = ThemeCPUPreview().render(
        manifest("fixture.pressure", "1", PALETTES["dark"]))
    supervisor = PresentationSupervisor(max_pending_frames=1)
    first = replace(rendered.frame, generation=1)
    supervisor.submit_frame("system-shell", first, now=1)
    supervisor.present_pending()
    other = replace(rendered.frame, scene_id="other", generation=1)
    assert supervisor.submit_frame("other-app", other, now=2).status is SubmitStatus.ACCEPTED
    blocked = replace(rendered.frame, scene_id="blocked", generation=2)
    assert supervisor.submit_frame("third-app", blocked, now=3).status is SubmitStatus.REJECTED_QUEUE
    assert supervisor.snapshot().applications["system-shell"].last_known_good == first


def test_theme_version_replacement_is_new_frame_and_promotes_atomically():
    preview = ThemeCPUPreview()
    v1 = preview.render(manifest("fixture.replace", "1", PALETTES["light"]))
    v2 = preview.render(manifest("fixture.replace", "2", PALETTES["dark"]))
    supervisor = PresentationSupervisor()
    first = replace(v1.frame, generation=1)
    second = replace(v2.frame, generation=2)
    supervisor.submit_frame("system-shell", first, now=1)
    supervisor.present_pending()
    supervisor.submit_frame("system-shell", second, now=2)
    assert supervisor.snapshot().applications["system-shell"].last_known_good == first
    promoted = supervisor.present_pending()
    assert promoted.applications["system-shell"].last_known_good == second
    assert v1.surface != v2.surface


def test_fake_font_provider_and_text_shaper_preserve_long_text_overflow_metrics():
    import hashlib
    from runtime.assets import AssetManifest, LicenseProvenance, LicenseStatus
    from runtime.text_shaping import (
        FontFaceRef, GlyphRun, ShapedGlyph, ShapedText, TextShapeService,
    )
    from runtime.theme import ThemeAssetRef
    from runtime.theme_adapters import ThemeTypographyAdapter

    license_record = LicenseProvenance(
        "OFL", "SIL OFL", LicenseStatus.APPROVED, creator="fixture",
        source_uri="urn:theme-preview-font", review_record_id="A5-font",
    )
    digest = hashlib.sha256(b"preview-font").hexdigest()
    font_manifest = AssetManifest("font.preview", "1", digest, "font/ttf", 512,
                                  license_record)
    font = FontFaceRef(font_manifest, "Preview Sans", 400, "normal")
    token = ThemeToken(
        "typography.body.preview", "typography", "typography.body.preview", 1,
        {"font_ref": {"asset_id": "font.preview", "version": "1",
                       "content_hash": digest},
         "fallback_fonts": [], "font_size": {"value": 16, "unit": "logical_px"},
         "weight": 400, "style": "normal",
         "line_height": {"value": 20, "unit": "logical_px"}},
        TokenFallback("required"),
    )
    assets = (ThemeAssetRef("font.preview", "1", digest),)
    snapshot = ThemeResolver().resolve(ThemeManifest(
        "fixture.font", "1", "theme.font", "1", (token,), assets,
        ("typography-v1",), provenance={"author": "A5", "review_record_id": "font"},
    ))
    style = ThemeTypographyAdapter(
        lambda asset_id, version, content_hash: font
    ).resolve(snapshot, token.token_id)

    class FixtureShaper:
        def shape(self, request, limits):
            glyphs = tuple(ShapedGlyph(ord(char), i, i + 1, 8.0)
                           for i, char in enumerate(request.text))
            run = GlyphRun(
                font.manifest.asset_id, font.manifest.version,
                font.manifest.content_hash, request.source_text_hash,
                0, len(request.text), glyphs, 12.0, -4.0, 2.0,
                8.0 * len(glyphs), 0.0, request.language, request.script,
                request.direction, request.features, len(glyphs),
            )
            return ShapedText(request.source_text_hash, (run,))

    long_text = "Mainspace " * 8
    shaped = TextShapeService(FixtureShaper()).shape(
        style.make_text_run(long_text, language="en", script="Latn"))
    assert shaped.glyph_count == len(long_text)
    assert shaped.glyph_runs[0].advance_x > 96
    assert shaped.glyph_runs[0].font_asset_id == "font.preview"


def test_color_token_fallback_reference_remains_explicit_and_resolved():
    fallback = ThemeToken("color.surface.canvas.fallback", "color", "color.surface.canvas", 1,
                         {"color_space": "srgb", "rgba": (0.2, 0.2, 0.2, 1),
                          "alpha_mode": "straight"}, TokenFallback("required"))
    primary = ThemeToken(
        "color.surface.canvas", "color", "color.surface.canvas", 1,
        {"color_space": "srgb", "rgba": (0.1, 0.1, 0.1, 1),
         "alpha_mode": "straight"}, TokenFallback("token", "color.surface.canvas.fallback"),
    )
    snapshot = ThemeResolver().resolve(ThemeManifest(
        "fixture.fallback", "1", "theme.fallback", "1", (primary, fallback),
        provenance={"author": "A5", "review_record_id": "fallback"},
    ))
    assert snapshot.tokens["color.surface.canvas"].fallback_token_id == "color.surface.canvas.fallback"
    assert snapshot.tokens["color.surface.canvas.fallback"].token_id == "color.surface.canvas.fallback"


def _relative_luminance(rgba):
    channels = []
    for value in rgba[:3]:
        encoded = value / 255
        channels.append(encoded / 12.92 if encoded <= 0.04045
                        else ((encoded + 0.055) / 1.055) ** 2.4)
    return sum(weight * channel for weight, channel in zip((0.2126, 0.7152, 0.0722), channels))


def test_light_dark_and_high_contrast_content_cues_meet_fixture_contrast_target():
    for theme_id, palette in PALETTES.items():
        result = ThemeCPUPreview().render(
            manifest(f"fixture.{theme_id}", "1", palette))
        foreground = _relative_luminance(result.resolved_colors["color.content.primary"])
        background = _relative_luminance(result.resolved_colors["color.surface.panel"])
        ratio = (max(foreground, background) + 0.05) / (min(foreground, background) + 0.05)
        assert ratio >= 7.0


def test_invalid_theme_candidate_cannot_replace_supervisor_last_known_good():
    preview = ThemeCPUPreview()
    good = preview.render(manifest("fixture.retained", "1", PALETTES["light"]))
    supervisor = PresentationSupervisor()
    active = replace(good.frame, generation=1)
    supervisor.submit_frame("system-shell", active, now=1)
    supervisor.present_pending()

    invalid = manifest("fixture.invalid", "2", PALETTES["dark"],
                       omit=("color.state.error",))
    with pytest.raises(ThemePreviewError):
        preview.render(invalid)
    assert supervisor.snapshot().applications["system-shell"].last_known_good == active
