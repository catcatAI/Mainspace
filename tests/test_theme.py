import json

import pytest

from runtime.theme import (
    ThemeAssetRef, ThemeBudgetExceeded, ThemeError, ThemeManifest, ThemeResolver,
    ThemeToken, TokenFallback,
)


def color_token(token_id="color.surface.canvas", rgba=(0.1, 0.2, 0.3, 1.0),
                fallback=None, role=None):
    return ThemeToken(
        token_id, "color", role or token_id, 1,
        {"color_space": "srgb", "rgba": rgba, "alpha_mode": "straight"},
        fallback or TokenFallback("required"),
    )


def manifest(tokens=None, *, features=("semantic-color-v1",), minimum="1", assets=()):
    return ThemeManifest(
        "mainspace.test", "1.0.0", "theme.test.name", minimum,
        tuple(tokens if tokens is not None else [color_token()]),
        tuple(assets), tuple(features), provenance={"author": "test", "review_record_id": "fixture"},
    )


def test_manifest_round_trip_is_canonical_and_stable():
    value = manifest()
    payload = value.to_bytes()
    parsed = ThemeManifest.from_bytes(payload)
    assert parsed.to_bytes() == payload
    assert parsed.canonical_hash == value.canonical_hash


def test_resolver_returns_immutable_snapshot():
    snapshot = ThemeResolver().resolve(manifest())
    assert snapshot.theme_id == "mainspace.test"
    assert snapshot.tokens["color.surface.canvas"].value["rgba"] == (0.1, 0.2, 0.3, 1.0)
    with pytest.raises(TypeError):
        snapshot.tokens["new"] = snapshot.tokens["color.surface.canvas"]
    with pytest.raises(TypeError):
        snapshot.tokens["color.surface.canvas"].value["alpha_mode"] = "premultiplied"


def test_fallback_token_is_preserved_as_an_explicit_alternate():
    base = color_token("color.surface.base", (0.2, 0.2, 0.2, 1.0), role="color.surface.canvas")
    alias = color_token("color.surface.canvas", (0.1, 0.1, 0.1, 1.0),
                        TokenFallback("token", "color.surface.base"))
    snapshot = ThemeResolver().resolve(manifest([base, alias]))
    assert snapshot.tokens["color.surface.canvas"].resolved_from == "color.surface.canvas"
    assert snapshot.tokens["color.surface.canvas"].fallback_token_id == "color.surface.base"
    assert snapshot.tokens["color.surface.canvas"].value["rgba"] == (0.1, 0.1, 0.1, 1.0)


def test_fallback_cycle_is_rejected():
    a = color_token("color.surface.a", fallback=TokenFallback("token", "color.surface.b"), role="color.surface.shared")
    b = color_token("color.surface.b", fallback=TokenFallback("token", "color.surface.a"), role="color.surface.shared")
    with pytest.raises(ThemeError, match="cycle"):
        ThemeResolver().resolve(manifest([a, b]))


def test_fallback_type_or_role_mismatch_is_rejected():
    source = color_token("color.surface.canvas", fallback=TokenFallback("token", "color.content.primary"))
    target = color_token("color.content.primary", role="color.content.primary")
    # Same type but a different semantic role is not a valid fallback.
    with pytest.raises(ThemeError, match="identical type and semantic role"):
        ThemeResolver().resolve(manifest([source, target]))


def test_missing_fallback_target_is_rejected():
    token = color_token(fallback=TokenFallback("token", "color.surface.missing"))
    with pytest.raises(ThemeError, match="missing"):
        ThemeResolver().resolve(manifest([token]))


def test_unknown_required_feature_is_rejected():
    with pytest.raises(ThemeError, match="unsupported features"):
        ThemeResolver().resolve(manifest(features=("not-supported-v9",)))


def test_newer_runtime_contract_is_rejected():
    with pytest.raises(ThemeError, match="newer runtime"):
        ThemeResolver(runtime_contract=1).resolve(manifest(minimum="2"))


def test_duplicate_token_ids_are_rejected():
    token = color_token()
    with pytest.raises(ThemeError, match="duplicate token"):
        manifest([token, token])


def test_duplicate_asset_identity_version_is_rejected():
    asset = ThemeAssetRef("font.test", "1", "a" * 64)
    with pytest.raises(ThemeError, match="duplicate asset"):
        manifest(assets=(asset, asset))


def test_duplicate_json_keys_are_rejected():
    payload = b'{"schema_version":1,"schema_version":1}'
    with pytest.raises(ThemeError, match="duplicate"):
        ThemeManifest.from_bytes(payload)


def test_unknown_manifest_fields_are_rejected():
    raw = json.loads(manifest().to_bytes())
    raw["execute"] = True
    with pytest.raises(ThemeError, match="fields"):
        ThemeManifest.from_bytes(json.dumps(raw).encode())


def test_non_finite_json_values_are_rejected():
    payload = manifest().to_bytes().replace(b"0.1", b"NaN", 1)
    with pytest.raises(ThemeError, match="non-finite"):
        ThemeManifest.from_bytes(payload)


def test_oversized_manifest_is_rejected_before_parse():
    with pytest.raises(ThemeBudgetExceeded):
        ThemeManifest.from_bytes(b" " * (256 * 1024 + 1))


def test_invalid_color_channel_is_rejected():
    with pytest.raises(ThemeError, match="outside"):
        ThemeResolver().resolve(manifest([color_token(rgba=(1.1, 0.0, 0.0, 1.0))]))


def test_premultiplied_authored_color_is_rejected():
    token = ThemeToken("color.surface.canvas", "color", "color.surface.canvas", 1,
                       {"color_space": "srgb", "rgba": (0, 0, 0, 1),
                        "alpha_mode": "premultiplied"}, TokenFallback("required"))
    with pytest.raises(ThemeError, match="alpha mode"):
        ThemeResolver().resolve(manifest([token]))


def test_unknown_token_type_is_rejected():
    token = ThemeToken("color.surface.canvas", "script", "color.surface.canvas", 1,
                       {"source": "print(1)"}, TokenFallback("required"))
    with pytest.raises(ThemeError, match="unknown token type"):
        ThemeResolver().resolve(manifest([token]))


def test_invalid_token_identifier_is_rejected():
    with pytest.raises(ThemeError, match="canonical"):
        color_token("Color.Surface.Canvas")


def test_system_critical_token_cannot_be_omitted():
    token = color_token("color.system.critical", fallback=TokenFallback("omit"))
    with pytest.raises(ThemeError, match="cannot be omitted"):
        ThemeResolver().resolve(manifest([token]))


def test_geometry_requires_logical_units_and_finite_bounded_values():
    token = ThemeToken("geometry.spacing.small", "geometry", "geometry.spacing.small", 1,
                       {"value": 8, "unit": "physical_px"}, TokenFallback("required"))
    with pytest.raises(ThemeError, match="logical_px"):
        ThemeResolver().resolve(manifest([token], features=("geometry-v1",)))


def test_motion_requires_reduced_motion_alternative():
    token = ThemeToken("motion.transition.standard", "motion", "motion.transition.standard", 1,
                       {"duration_ms": 300, "easing": "ease-out",
                        "reduced_motion": {"mode": "none"}}, TokenFallback("required"))
    with pytest.raises(ThemeError, match="reduced motion mode"):
        ThemeResolver().resolve(manifest([token], features=("motion-v1",)))


def test_typography_font_must_be_declared_in_exact_asset_refs():
    font = {"asset_id": "font.body", "version": "1", "content_hash": "b" * 64}
    token = ThemeToken("typography.body.default", "typography", "typography.body.default", 1,
                       {"font_ref": font, "fallback_fonts": (),
                        "font_size": {"value": 16, "unit": "logical_px"},
                        "weight": 400, "style": "normal"}, TokenFallback("required"))
    with pytest.raises(ThemeError, match="absent from Theme asset_refs"):
        ThemeResolver().resolve(manifest([token], features=("typography-v1",)))


def test_fallback_chain_hop_limit_is_enforced():
    tokens = []
    for index in range(10):
        fallback = (TokenFallback("required") if index == 0
                    else TokenFallback("token", f"color.surface.t{index - 1}"))
        tokens.append(color_token(f"color.surface.t{index}", fallback=fallback,
                                  role="color.surface.shared"))
    with pytest.raises(ThemeBudgetExceeded, match="hop limit"):
        ThemeResolver().resolve(manifest(list(reversed(tokens))))


def test_omit_fallback_is_only_allowed_for_explicit_decorative_role():
    decorative = color_token("color.decoration.sparkle", fallback=TokenFallback("omit"))
    assert "color.decoration.sparkle" in ThemeResolver().resolve(manifest([decorative])).tokens
    non_decorative = color_token("color.surface.canvas", fallback=TokenFallback("omit"))
    with pytest.raises(ThemeError, match="decorative roles"):
        ThemeResolver().resolve(manifest([non_decorative]))


def test_geometry_token_accepts_bounded_logical_px():
    token = ThemeToken("geometry.spacing.small", "geometry", "geometry.spacing.small", 1,
                       {"value": 8, "unit": "logical_px"}, TokenFallback("required"))
    snapshot = ThemeResolver().resolve(manifest([token], features=("geometry-v1",)))
    assert snapshot.tokens[token.token_id].value["value"] == 8


def test_opacity_and_depth_tokens_are_bounded():
    opacity = ThemeToken("opacity.disabled", "opacity", "opacity.disabled", 1,
                         {"value": 0.5}, TokenFallback("required"))
    depth = ThemeToken("depth.surface.raised", "depth", "depth.surface.raised", 1,
                       {"value": 2}, TokenFallback("required"))
    snapshot = ThemeResolver().resolve(manifest([opacity, depth],
                                                features=("opacity-v1", "depth-v1")))
    assert set(snapshot.tokens) == {opacity.token_id, depth.token_id}


def test_motion_token_with_reduced_fade_is_valid():
    token = ThemeToken("motion.transition.standard", "motion", "motion.transition.standard", 1,
                       {"duration_ms": 300, "easing": "ease-out",
                        "reduced_motion": {"mode": "fade", "duration_ms": 80}},
                       TokenFallback("required"))
    assert token.token_id in ThemeResolver().resolve(
        manifest([token], features=("motion-v1",))).tokens


def test_asset_reference_token_requires_exact_manifest_reference():
    ref = ThemeAssetRef("icon.alert", "2", "c" * 64)
    token = ThemeToken("asset.icon.alert", "asset_reference", "asset.icon.alert", 1,
                       ref.to_dict(), TokenFallback("required"))
    snapshot = ThemeResolver().resolve(manifest([token], features=("asset-ref-v1",), assets=(ref,)))
    assert snapshot.tokens[token.token_id].value["content_hash"] == "c" * 64


def test_required_component_tokens_must_be_present():
    resolver = ThemeResolver(required_token_ids=("color.surface.canvas", "color.system.critical"))
    with pytest.raises(ThemeError, match="missing required token"):
        resolver.resolve(manifest())


def test_required_component_token_set_is_validated_at_resolver_creation():
    with pytest.raises(ThemeError, match="invalid token ID"):
        ThemeResolver(required_token_ids=("Not.A.Token",))


def test_asset_ref_count_is_rejected_before_object_construction():
    raw = json.loads(manifest().to_bytes())
    raw["asset_refs"] = [
        {"asset_id": f"asset-{index}", "version": "1", "content_hash": "a" * 64}
        for index in range(513)
    ]
    payload = json.dumps(raw).encode()
    with pytest.raises(ThemeBudgetExceeded, match="count"):
        ThemeManifest.from_bytes(payload)
