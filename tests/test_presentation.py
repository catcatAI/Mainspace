import pytest

from runtime.presentation import (
    AccessibilityProfile, AnimationSpec, AssetRef, AudioCue, AudioPolicy,
    PresentationContractError, Rect, SemanticNode, ThemeTokens, WindowSpec,
)

HASH = "a" * 64


def image_asset():
    return AssetRef("wallpaper.main", HASH, "image/png", 1024,
                    alt_text="Mountain landscape", width=64, height=64,
                    color_space="sRGB", license_id="cc0")


def audio_asset():
    return AssetRef("sound.click", HASH, "audio/wav", 256, duration_ms=120)


def test_asset_reference_is_content_addressed_and_descriptive():
    asset = image_asset()
    assert asset.content_hash == HASH
    assert asset.alt_text == "Mountain landscape"
    with pytest.raises(PresentationContractError, match="SHA-256"):
        AssetRef("bad", "not-a-hash", "image/png", 1)
    with pytest.raises(PresentationContractError, match="provided together"):
        AssetRef("bad", HASH, "image/png", 1, width=10)


def test_window_geometry_and_opacity_contract():
    window = WindowSpec("window-1", "app.calc", "Calculator", Rect(0, 0, 800, 600))
    assert window.bounds.width == 800
    with pytest.raises(PresentationContractError, match="positive"):
        Rect(0, 0, 0, 100)
    with pytest.raises(PresentationContractError, match="opacity"):
        WindowSpec("window-2", "app.calc", "Bad", Rect(0, 0, 10, 10), opacity=2)


def test_theme_tokens_are_immutable_and_validated():
    theme = ThemeTokens("mainspace.dark", "1", {"background": "#101820"},
                        {"body": "Inter"}, {"small": 4})
    with pytest.raises(TypeError):
        theme.colors["background"] = "#ffffff"
    with pytest.raises(PresentationContractError, match="colors"):
        ThemeTokens("bad", "1", {"bad": "red"}, {}, {})


def test_semantic_tree_requires_accessible_labels_for_controls():
    button = SemanticNode("save", "button", "Save document", actions=("activate",))
    root = SemanticNode("root", "application", "Editor", children=(button,))
    assert root.children[0].label == "Save document"
    with pytest.raises(PresentationContractError, match="accessible label"):
        SemanticNode("bad", "button", "")
    with pytest.raises(PresentationContractError, match="unique"):
        SemanticNode("root", "group", "Group", children=(button, button))


def test_animation_has_bounded_repeat_and_reduced_motion_fallback():
    spec = AnimationSpec("window.open", 180, repeat_count=1,
                         reduced_motion_fallback="fade")
    assert spec.reduced_motion_fallback == "fade"
    with pytest.raises(PresentationContractError, match="limit"):
        AnimationSpec("infinite", 100, repeat_count=1001)


def test_audio_cue_requires_audio_asset_and_bounded_gain():
    cue = AudioCue("click", audio_asset(), "ui", gain=0.4)
    assert cue.gain == 0.4
    with pytest.raises(PresentationContractError, match="audio asset"):
        AudioCue("wrong", image_asset(), "ui")
    with pytest.raises(PresentationContractError, match="gain"):
        AudioCue("too-loud", audio_asset(), "ui", gain=1.5)


def test_audio_policy_and_accessibility_are_explicit_and_bounded():
    policy = AudioPolicy(muted=True, max_voices=8, captions_enabled=True)
    access = AccessibilityProfile(high_contrast=True, reduced_motion=True, text_scale=1.5)
    assert policy.muted and policy.captions_enabled
    assert access.high_contrast and access.reduced_motion
    with pytest.raises(PresentationContractError, match="max_voices"):
        AudioPolicy(max_voices=0)
    with pytest.raises(PresentationContractError, match="text_scale"):
        AccessibilityProfile(text_scale=4)


def test_asset_ref_rejects_malformed_optional_metadata_types():
    from runtime.presentation import AssetRef, PresentationContractError
    import pytest
    digest = "a" * 64
    with pytest.raises(PresentationContractError, match="positive integer"):
        AssetRef("asset", digest, "image/png", 1, width="wide", height=1)
    with pytest.raises(PresentationContractError, match="alt_text"):
        AssetRef("asset", digest, "image/png", 1, alt_text=object())
    with pytest.raises(PresentationContractError, match="color_space"):
        AssetRef("asset", digest, "image/png", 1, color_space=" ")
    with pytest.raises(PresentationContractError, match="license_id"):
        AssetRef("asset", digest, "image/png", 1, license_id=7)
