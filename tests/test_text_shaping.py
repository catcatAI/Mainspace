import hashlib
from dataclasses import FrozenInstanceError

import pytest

from runtime.assets import (
    AssetLicenseError, AssetManifest, LicenseProvenance, LicenseStatus,
)
from runtime.text_shaping import (
    FontFaceRef, GlyphRun, ShapedGlyph, ShapedText, TextRun,
    TextShapeBudgetExceeded, TextShapeError, TextShapeLimits, TextShapeService,
)


APPROVED = LicenseProvenance(
    "OFL", "SIL OFL", LicenseStatus.APPROVED, creator="fixture",
    source_uri="urn:fixture:font", review_record_id="font-review",
)
REVIEW_REQUIRED = LicenseProvenance(
    "custom", "Custom", LicenseStatus.REVIEW_REQUIRED, creator="fixture",
    source_uri="urn:fixture:font-review",
)


def font(asset_id="font-primary", *, version="1", family="Fixture Sans",
         media_type="font/ttf", weight=400, style="normal", license_record=APPROVED,
         byte_length=1024):
    digest = hashlib.sha256(asset_id.encode()).hexdigest()
    manifest = AssetManifest(asset_id, version, digest, media_type,
                             byte_length, license_record)
    return FontFaceRef(manifest, family, weight, style)


def run(text="Hello", **kwargs):
    return TextRun(text, kwargs.pop("font", font()), **kwargs)


def glyph_run(request, *, selected_font=None, start=0, end=None, glyphs=None,
              work_units=None, direction=None, language=None, script=None,
              features=None, version=None, content_hash=None, source_hash=None):
    selected_font = selected_font or request.font
    end = len(request.text) if end is None else end
    glyphs = glyphs if glyphs is not None else tuple(
        ShapedGlyph(ord(char), index, index + 1, 8.0)
        for index, char in enumerate(request.text[start:end], start)
    )
    return GlyphRun(
        selected_font.manifest.asset_id,
        version or selected_font.manifest.version,
        content_hash or selected_font.manifest.content_hash,
        source_hash or request.source_text_hash,
        start, end, tuple(glyphs), 10.0, -3.0, 2.0,
        8.0 * len(glyphs), 0.0,
        language or request.language, script or request.script,
        direction or request.direction,
        request.features if features is None else features,
        len(glyphs) if work_units is None else work_units,
    )


class FakeShaper:
    def __init__(self, transform=None, error=None):
        self.transform = transform
        self.error = error
        self.calls = []

    def shape(self, request, limits):
        self.calls.append((request, limits))
        if self.error is not None:
            raise self.error
        if self.transform is not None:
            return self.transform(request, limits)
        runs = () if not request.text else (glyph_run(request),)
        return ShapedText(request.source_text_hash, runs)


def service(shaper=None, limits=None):
    return TextShapeService(shaper or FakeShaper(), limits=limits)


def test_basic_shape_preserves_logical_text_hash_font_identity_and_metrics():
    request = run("Hello")
    result = service().shape(request)
    assert result.source_text_hash == request.source_text_hash
    assert result.glyph_count == 5
    assert result.glyph_runs[0].font_asset_id == request.font.manifest.asset_id
    assert result.glyph_runs[0].font_content_hash == request.font.manifest.content_hash
    assert result.glyph_runs[0].advance_x == 40.0


def test_script_language_direction_and_features_are_forwarded_and_preserved():
    request = run("مرحبا", language="ar", script="Arab", direction="rtl",
                  features=(("kern", 1), ("liga", 1)))
    shaper = FakeShaper()
    result = service(shaper).shape(request)
    assert shaper.calls[0][0] is request
    assert result.glyph_runs[0].language == "ar"
    assert result.glyph_runs[0].script == "Arab"
    assert result.glyph_runs[0].direction == "rtl"
    assert result.glyph_runs[0].features == (("kern", 1), ("liga", 1))


def test_utf8_input_byte_budget_is_enforced():
    with pytest.raises(TextShapeBudgetExceeded, match="UTF-8"):
        service(limits=TextShapeLimits(max_input_utf8_bytes=16)).shape(run("🙂" * 10))


def test_unicode_scalar_count_budget_is_enforced_separately_from_utf8_bytes():
    with pytest.raises(TextShapeBudgetExceeded, match="scalar"):
        service(limits=TextShapeLimits(max_unicode_scalars=5)).shape(run("a" * 10))


def test_invalid_surrogate_code_point_is_rejected_before_shaper():
    shaper = FakeShaper()
    with pytest.raises(TextShapeError, match="Unicode scalar"):
        service(shaper).shape(run("bad\ud800text"))
    assert shaper.calls == []


def test_font_fallback_candidates_are_bounded():
    request = run("abc", fallback_fonts=(font("f1"), font("f2")))
    with pytest.raises(TextShapeBudgetExceeded, match="fallback"):
        service(limits=TextShapeLimits(max_fallback_fonts=1)).shape(request)


def test_duplicate_font_asset_ids_in_fallback_chain_are_rejected():
    request = run("abc", fallback_fonts=(font("font-primary"),))
    with pytest.raises(TextShapeError, match="duplicate"):
        service().shape(request)


def test_fallback_font_selection_and_segmented_runs_are_supported():
    primary, fallback = font(), font("fallback")
    request = run("abcd", font=primary, fallback_fonts=(fallback,))

    def split_runs(item, limits):
        return ShapedText(item.source_text_hash, (
            glyph_run(item, selected_font=primary, start=0, end=2),
            glyph_run(item, selected_font=fallback, start=2, end=4),
        ))

    result = service(FakeShaper(split_runs)).shape(request)
    assert result.glyph_count == 4
    assert [part.font_asset_id for part in result.glyph_runs] == [
        primary.manifest.asset_id, fallback.manifest.asset_id,
    ]


def test_font_asset_must_be_ttf_otf_or_woff2():
    with pytest.raises(TextShapeError, match="media type"):
        font(media_type="application/octet-stream")


def test_font_weight_style_and_font_size_are_bounded():
    with pytest.raises(TextShapeError, match="weight"):
        font(weight=1001)
    with pytest.raises(TextShapeError, match="style"):
        font(style="condensed")
    with pytest.raises(TextShapeBudgetExceeded, match="font size"):
        service(limits=TextShapeLimits(max_font_size_px=24)).shape(run("abc", font_size_px=48))


def test_language_script_and_direction_tags_are_validated():
    with pytest.raises(TextShapeError, match="language"):
        service().shape(run("abc", language="bad language"))
    with pytest.raises(TextShapeError, match="script"):
        service().shape(run("abc", script="Latin"))
    with pytest.raises(TextShapeError, match="direction"):
        service().shape(run("abc", direction="diagonal"))
    with pytest.raises(TextShapeError, match="direction"):
        service().shape(run("abc", direction=[]))


def test_opentype_feature_count_tag_value_and_duplicates_are_bounded():
    too_many = tuple((f"f{i:03d}", 1) for i in range(4))
    with pytest.raises(TextShapeBudgetExceeded, match="feature count"):
        service(limits=TextShapeLimits(max_features=3)).shape(run("abc", features=too_many))
    with pytest.raises(TextShapeError, match="four ASCII"):
        service().shape(run("abc", features=(("bad", 1),)))
    with pytest.raises(TextShapeError, match="unique"):
        service().shape(run("abc", features=(("kern", 1), ("kern", 0))))
    with pytest.raises(TextShapeError, match="uint16"):
        service().shape(run("abc", features=(("kern", -1),)))


def test_glyph_count_and_run_count_are_bounded():
    with pytest.raises(TextShapeBudgetExceeded, match="glyph count"):
        service(limits=TextShapeLimits(max_glyphs=2)).shape(run("four"))
    request = run("abcd")

    def too_many_runs(item, limits):
        return ShapedText(item.source_text_hash, tuple(
            glyph_run(item, start=i, end=i + 1) for i in range(4)
        ))

    with pytest.raises(TextShapeBudgetExceeded, match="run count"):
        service(FakeShaper(too_many_runs), TextShapeLimits(max_runs=2)).shape(request)


def test_glyph_cluster_indices_must_map_inside_source_segment():
    request = run("abc")

    def invalid_cluster(item, limits):
        return ShapedText(item.source_text_hash, (glyph_run(
            item, glyphs=(ShapedGlyph(1, 0, 4, 8.0),), work_units=1,
        ),))

    with pytest.raises(TextShapeError, match="cluster mapping"):
        service(FakeShaper(invalid_cluster)).shape(request)


def test_glyph_run_segments_must_form_contiguous_source_partition():
    request = run("abcd")

    def gap(item, limits):
        return ShapedText(item.source_text_hash, (
            glyph_run(item, start=0, end=1), glyph_run(item, start=2, end=4),
        ))

    with pytest.raises(TextShapeError, match="contiguous partition"):
        service(FakeShaper(gap)).shape(request)


def test_combining_sequence_can_map_to_one_multi_scalar_cluster():
    request = run("e\u0301")

    def combined(item, limits):
        return ShapedText(item.source_text_hash, (glyph_run(
            item, glyphs=(ShapedGlyph(233, 0, 2, 8.0),), work_units=2,
        ),))

    result = service(FakeShaper(combined)).shape(request)
    assert result.glyph_runs[0].glyphs[0].cluster_start == 0
    assert result.glyph_runs[0].glyphs[0].cluster_end == 2


def test_source_text_hash_must_match_exact_logical_input():
    request = run("abc")
    with pytest.raises(TextShapeError, match="source hash"):
        service(FakeShaper(lambda item, limits: ShapedText("0" * 64, ()))).shape(request)


def test_selected_font_version_and_hash_must_match_font_reference():
    request = run("abc")

    def wrong_font(item, limits):
        bad = glyph_run(item, version="wrong-version")
        return ShapedText(item.source_text_hash, (bad,))

    with pytest.raises(TextShapeError, match="font identity"):
        service(FakeShaper(wrong_font)).shape(request)


def test_font_selection_must_belong_to_declared_fallback_chain():
    request = run("abc")
    unknown = font("unknown")

    def wrong_font(item, limits):
        return ShapedText(item.source_text_hash, (glyph_run(
            item, selected_font=unknown,
        ),))

    with pytest.raises(TextShapeError, match="outside the fallback chain"):
        service(FakeShaper(wrong_font)).shape(request)


def test_glyph_run_context_must_match_text_run():
    request = run("abc", direction="rtl")

    def wrong_context(item, limits):
        bad = glyph_run(item, direction="ltr")
        return ShapedText(item.source_text_hash, (bad,))

    with pytest.raises(TextShapeError, match="context"):
        service(FakeShaper(wrong_context)).shape(request)


def test_shaping_work_units_and_output_bytes_are_bounded():
    request = run("abc")
    with pytest.raises(TextShapeBudgetExceeded, match="work units"):
        service(limits=TextShapeLimits(max_work_units=1)).shape(request)
    with pytest.raises(TextShapeBudgetExceeded, match="output bytes"):
        service(limits=TextShapeLimits(max_output_bytes=64)).shape(request)


def test_shaper_exception_is_wrapped_as_typed_error():
    with pytest.raises(TextShapeError, match="shaper failed"):
        service(FakeShaper(error=RuntimeError("font engine unavailable"))).shape(run("abc"))


def test_invalid_shaper_result_type_is_rejected():
    with pytest.raises(TextShapeError, match="ShapedText"):
        service(FakeShaper(transform=lambda item, limits: object())).shape(run("abc"))


def test_empty_text_produces_empty_shaped_text():
    result = service().shape(run(""))
    assert result.glyph_runs == ()
    assert result.glyph_count == 0
    assert result.work_units == 0


def test_text_run_and_shaped_text_are_immutable():
    request = run("abc")
    result = service().shape(request)
    with pytest.raises(FrozenInstanceError):
        request.text = "changed"
    with pytest.raises(FrozenInstanceError):
        result.source_text_hash = "changed"


def test_text_shape_limits_reject_bool_and_nonpositive_values():
    with pytest.raises(TextShapeError, match="max_glyphs"):
        TextShapeLimits(max_glyphs=True)
    with pytest.raises(TextShapeError, match="max_output_bytes"):
        TextShapeLimits(max_output_bytes=0)


def test_font_version_and_font_asset_bytes_are_bounded():
    long_version = font(version="v" * 200)
    with pytest.raises(TextShapeBudgetExceeded, match="font identity"):
        service(limits=TextShapeLimits(max_font_version_chars=32)).shape(
            run("abc", font=long_version))
    large_font = font("large-font", byte_length=4096)
    with pytest.raises(TextShapeBudgetExceeded, match="font asset byte length"):
        service(limits=TextShapeLimits(max_font_asset_bytes=1024)).shape(
            run("abc", font=large_font))


def test_letter_spacing_and_line_height_are_bounded():
    with pytest.raises(TextShapeBudgetExceeded, match="letter spacing"):
        service(limits=TextShapeLimits(max_letter_spacing_px=8)).shape(
            run("abc", letter_spacing_px=16))
    with pytest.raises(TextShapeBudgetExceeded, match="line height"):
        service(limits=TextShapeLimits(max_line_height_px=32)).shape(
            run("abc", line_height_px=64))


def test_fallback_and_feature_collections_must_be_immutable_tuples():
    with pytest.raises(TextShapeError, match="fallback_fonts"):
        TextRun("abc", font(), fallback_fonts=[font("fallback")])
    with pytest.raises(TextShapeError, match="features"):
        TextRun("abc", font(), features=[["kern", 1]])


def test_font_license_provenance_is_checked_before_shaper():
    shaper = FakeShaper()
    request = run("abc", font=font(license_record=REVIEW_REQUIRED))
    with pytest.raises(AssetLicenseError):
        service(shaper).shape(request)
    assert shaper.calls == []


def test_font_family_and_asset_id_metadata_are_bounded():
    long_family = font(family="F" * 200)
    with pytest.raises(TextShapeBudgetExceeded, match="font identity"):
        service(limits=TextShapeLimits(max_font_family_chars=64)).shape(
            run("abc", font=long_family))
