import hashlib
from dataclasses import FrozenInstanceError

import pytest

from runtime.asset_decode import (
    RASTER_MEDIA_TYPES, AssetDecodeError, AssetDecodeService, DecodeLimits,
    DecodeRequest, DecodedImage, DecodedPixelFormat,
)
from runtime.assets import (
    AssetBudgetExceeded, AssetError, AssetIntegrityError, AssetLicenseError,
    AssetLicensePolicy, AssetManifest, LoadedAsset, LicenseProvenance, LicenseStatus,
)


ENCODED = b"fake encoded image payload"
DIGEST = hashlib.sha256(ENCODED).hexdigest()
APPROVED = LicenseProvenance(
    "CC0", "CC0", LicenseStatus.APPROVED, creator="fixture",
    source_uri="urn:fixture:image", review_record_id="review:fixture",
)
REVIEW = LicenseProvenance(
    "CC-BY", "CC BY", LicenseStatus.REVIEW_REQUIRED, creator="fixture",
    source_uri="urn:fixture:review",
)
REJECTED = LicenseProvenance(
    "custom", "Custom", LicenseStatus.REJECTED, creator="fixture",
    source_uri="urn:fixture:rejected",
)


def manifest(*, media_type="image/png", payload=ENCODED, license_record=APPROVED,
             width=None, height=None, color_space=None):
    return AssetManifest(
        "image", "1", hashlib.sha256(payload).hexdigest(), media_type,
        len(payload), license_record, width=width, height=height,
        color_space=color_space,
    )


def loaded(item=None, payload=ENCODED):
    return LoadedAsset(item or manifest(), payload)


def image(width=2, height=1, *, rgba8=None, color_space="srgb",
          pixel_format=DecodedPixelFormat.RGBA8_UNPREMULTIPLIED,
          frame_count=1, metadata=()):
    pixels = rgba8 if rgba8 is not None else bytes(width * height * 4)
    return DecodedImage(width, height, pixels, color_space, pixel_format,
                        frame_count, metadata)


class FakeDecoder:
    def __init__(self, result=None, error=None):
        self.result = result if result is not None else image()
        self.error = error
        self.calls = []

    def decode(self, request: DecodeRequest, limits: DecodeLimits):
        self.calls.append((request, limits))
        if self.error is not None:
            raise self.error
        return self.result


def test_valid_decode_preserves_source_color_space_and_unpremultiplied_rgba():
    decoder = FakeDecoder(image(rgba8=bytes((255, 0, 0, 128) * 2), color_space="srgb"))
    result = AssetDecodeService(decoder).decode(loaded())
    assert result.width == 2 and result.height == 1
    assert result.rgba8 == bytes((255, 0, 0, 128) * 2)
    assert result.pixel_format is DecodedPixelFormat.RGBA8_UNPREMULTIPLIED
    assert result.source_color_space == "srgb"
    assert decoder.calls[0][0].manifest == manifest()


def test_review_required_license_is_rejected_before_decoder():
    decoder = FakeDecoder()
    with pytest.raises(AssetLicenseError):
        AssetDecodeService(decoder).decode(loaded(manifest(license_record=REVIEW)))
    assert decoder.calls == []


def test_rejected_license_is_rejected_even_when_policy_allows_review_required():
    decoder = FakeDecoder()
    policy = AssetLicensePolicy(allowed_statuses=frozenset(LicenseStatus))
    with pytest.raises(AssetLicenseError):
        AssetDecodeService(decoder, license_policy=policy).decode(
            loaded(manifest(license_record=REJECTED)))
    assert decoder.calls == []


def test_unknown_media_type_is_rejected_before_decoder():
    decoder = FakeDecoder()
    item = manifest(media_type="application/x-unknown")
    with pytest.raises(AssetDecodeError, match="media type"):
        AssetDecodeService(decoder).decode(loaded(item))
    assert decoder.calls == []


def test_svg_is_excluded_from_raster_decoder_allowlist():
    decoder = FakeDecoder()
    assert RASTER_MEDIA_TYPES == frozenset({"image/png", "image/jpeg", "image/webp"})
    with pytest.raises(AssetDecodeError, match="media type"):
        AssetDecodeService(decoder).decode(loaded(manifest(media_type="image/svg+xml")))
    assert decoder.calls == []


def test_encoded_byte_budget_is_checked_before_decode():
    decoder = FakeDecoder()
    limits = DecodeLimits(max_encoded_bytes=len(ENCODED) - 1)
    with pytest.raises(AssetBudgetExceeded, match="input budget"):
        AssetDecodeService(decoder, limits=limits).decode(loaded())
    assert decoder.calls == []


def test_encoded_length_mismatch_is_rejected_before_decode():
    decoder = FakeDecoder()
    with pytest.raises(AssetIntegrityError, match="length"):
        AssetDecodeService(decoder).decode(loaded(payload=b"short"))
    assert decoder.calls == []


def test_encoded_hash_mismatch_is_rejected_before_decode():
    decoder = FakeDecoder()
    altered = LoadedAsset(manifest(), b"x" * len(ENCODED))
    with pytest.raises(AssetIntegrityError, match="hash"):
        AssetDecodeService(decoder).decode(altered)
    assert decoder.calls == []


def test_decoder_generic_failure_is_wrapped_as_typed_decode_error():
    decoder = FakeDecoder(error=RuntimeError("codec exploded"))
    with pytest.raises(AssetDecodeError, match="failed"):
        AssetDecodeService(decoder).decode(loaded())


def test_decoder_asset_error_is_preserved():
    error = AssetDecodeError("fixture failure")
    decoder = FakeDecoder(error=error)
    with pytest.raises(AssetDecodeError, match="fixture failure") as caught:
        AssetDecodeService(decoder).decode(loaded())
    assert caught.value is error


def test_invalid_decoder_result_type_is_rejected():
    decoder = FakeDecoder(result=object())
    with pytest.raises(AssetDecodeError, match="DecodedImage"):
        AssetDecodeService(decoder).decode(loaded())


def test_maximum_width_is_enforced():
    decoder = FakeDecoder(result=image(width=5, height=1))
    with pytest.raises(AssetBudgetExceeded, match="dimensions"):
        AssetDecodeService(decoder, limits=DecodeLimits(max_width=4)).decode(loaded())


def test_maximum_height_is_enforced():
    decoder = FakeDecoder(result=image(width=1, height=5))
    with pytest.raises(AssetBudgetExceeded, match="dimensions"):
        AssetDecodeService(decoder, limits=DecodeLimits(max_height=4)).decode(loaded())


def test_decoded_pixel_count_is_enforced():
    decoder = FakeDecoder(result=image(width=3, height=2))
    with pytest.raises(AssetBudgetExceeded, match="pixel count"):
        AssetDecodeService(decoder, limits=DecodeLimits(max_pixels=5)).decode(loaded())


def test_decoded_rgba_byte_budget_is_enforced():
    decoder = FakeDecoder(result=image(width=2, height=1))
    with pytest.raises(AssetBudgetExceeded, match="RGBA bytes"):
        AssetDecodeService(decoder, limits=DecodeLimits(max_decoded_bytes=4)).decode(loaded())


def test_decoded_frame_count_is_enforced():
    decoder = FakeDecoder(result=image(width=1, height=1, frame_count=2))
    with pytest.raises(AssetBudgetExceeded, match="frame count"):
        AssetDecodeService(decoder, limits=DecodeLimits(max_frames=1)).decode(loaded())


def test_decoded_metadata_byte_budget_is_enforced():
    decoder = FakeDecoder(result=image(metadata=(("description", "x" * 40),)))
    with pytest.raises(AssetBudgetExceeded, match="metadata"):
        AssetDecodeService(decoder, limits=DecodeLimits(max_metadata_bytes=16)).decode(loaded())


def test_manifest_width_claim_must_match_decoder_output():
    decoder = FakeDecoder(result=image(width=2, height=1))
    item = manifest(width=1, height=1)
    with pytest.raises(AssetIntegrityError, match="dimensions"):
        AssetDecodeService(decoder).decode(loaded(item))


def test_manifest_height_claim_must_match_decoder_output():
    decoder = FakeDecoder(result=image(width=2, height=1))
    item = manifest(width=2, height=2)
    with pytest.raises(AssetIntegrityError, match="dimensions"):
        AssetDecodeService(decoder).decode(loaded(item))


def test_manifest_color_space_claim_must_match_decoder_output():
    decoder = FakeDecoder(result=image(color_space="display-p3"))
    item = manifest(color_space="srgb")
    with pytest.raises(AssetIntegrityError, match="color space"):
        AssetDecodeService(decoder).decode(loaded(item))


def test_decoded_rgba_payload_must_match_width_height_exactly():
    with pytest.raises(AssetDecodeError, match="payload length"):
        image(width=2, height=1, rgba8=bytes(7))


def test_unsupported_pixel_format_is_rejected():
    with pytest.raises(AssetDecodeError, match="pixel format"):
        image(pixel_format="rgba8_premultiplied")


def test_source_color_space_identifier_is_bounded():
    with pytest.raises(AssetDecodeError, match="source_color_space"):
        image(color_space="x" * 65)


def test_duplicate_metadata_keys_are_rejected():
    with pytest.raises(AssetDecodeError, match="duplicate keys"):
        image(metadata=(("name", "a"), ("name", "b")))


def test_malformed_metadata_pairs_are_rejected():
    with pytest.raises(AssetDecodeError, match="metadata"):
        image(metadata=(("", "value"),))


def test_decode_limits_reject_bool_and_zero_values():
    with pytest.raises(AssetError, match="max_pixels"):
        DecodeLimits(max_pixels=True)
    with pytest.raises(AssetError, match="max_frames"):
        DecodeLimits(max_frames=0)


def test_custom_media_allowlist_cannot_enable_svg_or_unknown_types():
    decoder = FakeDecoder()
    with pytest.raises(AssetError, match="raster media"):
        AssetDecodeService(decoder, supported_media_types=frozenset({"image/svg+xml"}))


def test_decoder_is_invoked_with_the_exact_limits_object():
    decoder = FakeDecoder()
    limits = DecodeLimits(max_width=16, max_height=8)
    AssetDecodeService(decoder, limits=limits).decode(loaded())
    assert decoder.calls[0][1] is limits


def test_decode_request_and_result_are_immutable():
    decoder = FakeDecoder()
    result = AssetDecodeService(decoder).decode(loaded())
    with pytest.raises(FrozenInstanceError):
        result.width = 100
    with pytest.raises(FrozenInstanceError):
        decoder.calls[0][0].encoded_payload = b"changed"
