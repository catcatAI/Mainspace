from dataclasses import FrozenInstanceError

import pytest

from runtime.color_management import (
    AlphaMode, ColorBuffer, ColorSpaceId, ColorTransformBudgetExceeded,
    ColorTransformError, ColorTransformLimits, ColorTransformResult,
    ColorTransformService, CPUColorTransformer,
)


def service(*, limits=None):
    return ColorTransformService(CPUColorTransformer(), limits=limits)


def pixel(rgba, *, space=ColorSpaceId.SRGB, alpha=AlphaMode.STRAIGHT):
    return ColorBuffer(1, 1, bytes(rgba), space, alpha)


def test_color_space_parser_accepts_only_explicit_canonical_ids_and_alias_case():
    assert ColorSpaceId.parse("sRGB") is ColorSpaceId.SRGB
    assert ColorSpaceId.parse("linear-srgb") is ColorSpaceId.LINEAR_SRGB
    assert ColorSpaceId.parse("Display-P3") is ColorSpaceId.DISPLAY_P3
    assert ColorSpaceId.parse("linear-display-p3") is ColorSpaceId.LINEAR_DISPLAY_P3
    with pytest.raises(ColorTransformError, match="unsupported"):
        ColorSpaceId.parse("guess-this-color-space")
    with pytest.raises(ColorTransformError, match="required"):
        ColorSpaceId.parse(" ")


def test_srgb_identity_transform_preserves_straight_rgba_bytes():
    source = pixel((37, 128, 244, 173))
    result = service().transform(source, ColorSpaceId.SRGB)
    assert result.buffer.rgba8 == source.rgba8
    assert result.buffer.alpha_mode is AlphaMode.STRAIGHT
    assert result.work_units == 24


def test_srgb_to_linear_srgb_uses_srgb_transfer_curve():
    result = service().transform(pixel((128, 128, 128, 255)), ColorSpaceId.LINEAR_SRGB)
    assert result.buffer.rgba8 == bytes((55, 55, 55, 255))


def test_linear_srgb_to_srgb_uses_inverse_transfer_curve():
    source = pixel((55, 55, 55, 255), space=ColorSpaceId.LINEAR_SRGB)
    result = service().transform(source, ColorSpaceId.SRGB)
    assert result.buffer.rgba8 == bytes((128, 128, 128, 255))


def test_display_p3_to_srgb_clips_out_of_gamut_values_deterministically():
    source = pixel((255, 0, 0, 255), space=ColorSpaceId.DISPLAY_P3)
    result = service().transform(source, ColorSpaceId.SRGB)
    assert result.buffer.rgba8 == bytes((255, 0, 0, 255))


def test_srgb_to_display_p3_converts_primaries_not_only_transfer_curve():
    source = pixel((255, 0, 0, 255), space=ColorSpaceId.SRGB)
    result = service().transform(source, ColorSpaceId.DISPLAY_P3)
    red, green, blue, alpha = result.buffer.rgba8
    assert 225 <= red <= 235
    assert 45 <= green <= 60
    assert 25 <= blue <= 45
    assert alpha == 255


def test_alpha_is_preserved_while_rgb_is_converted():
    source = pixel((128, 64, 32, 91))
    result = service().transform(source, ColorSpaceId.LINEAR_SRGB)
    assert result.buffer.rgba8[3] == 91


def test_straight_to_linear_light_premultiplied_alpha_is_explicit():
    source = pixel((255, 0, 0, 128))
    result = service().transform(source, ColorSpaceId.SRGB, AlphaMode.PREMULTIPLIED)
    assert result.buffer.rgba8 == bytes((188, 0, 0, 128))
    assert result.buffer.alpha_mode is AlphaMode.PREMULTIPLIED


def test_linear_light_premultiplied_to_straight_alpha_round_trips():
    premultiplied = pixel((188, 0, 0, 128), alpha=AlphaMode.PREMULTIPLIED)
    result = service().transform(premultiplied, ColorSpaceId.SRGB, AlphaMode.STRAIGHT)
    assert result.buffer.rgba8 == bytes((255, 0, 0, 128))


def test_premultiplied_zero_alpha_requires_zero_rgb():
    valid = pixel((0, 0, 0, 0), alpha=AlphaMode.PREMULTIPLIED)
    assert service().transform(valid, ColorSpaceId.SRGB).buffer.rgba8 == bytes(4)
    invalid = pixel((1, 0, 0, 0), alpha=AlphaMode.PREMULTIPLIED)
    with pytest.raises(ColorTransformError, match="zero-alpha"):
        service().transform(invalid, ColorSpaceId.SRGB)


def test_invalid_premultiplied_linear_rgb_above_alpha_is_rejected():
    source = pixel((255, 0, 0, 128), alpha=AlphaMode.PREMULTIPLIED)
    with pytest.raises(ColorTransformError, match="exceeds alpha"):
        service().transform(source, ColorSpaceId.SRGB)


def test_linear_display_p3_and_encoded_display_p3_share_primaries():
    source = pixel((255, 0, 0, 255), space=ColorSpaceId.LINEAR_DISPLAY_P3)
    result = service().transform(source, ColorSpaceId.DISPLAY_P3)
    assert result.buffer.rgba8 == bytes((255, 0, 0, 255))


def test_buffer_requires_immutable_exact_rgba_bytes_and_valid_metadata():
    with pytest.raises(ColorTransformError, match="immutable"):
        ColorBuffer(1, 1, bytearray(4), ColorSpaceId.SRGB)
    with pytest.raises(ColorTransformError, match="byte count"):
        ColorBuffer(2, 1, bytes(4), ColorSpaceId.SRGB)
    with pytest.raises(ColorTransformError, match="ColorSpaceId"):
        ColorBuffer(1, 1, bytes(4), "srgb")
    with pytest.raises(ColorTransformError, match="AlphaMode"):
        ColorBuffer(1, 1, bytes(4), ColorSpaceId.SRGB, "straight")


def test_dimension_pixel_and_byte_budgets_preflight_before_transform():
    source = ColorBuffer(2, 1, bytes(8), ColorSpaceId.SRGB)
    transformer = CPUColorTransformer()
    with pytest.raises(ColorTransformBudgetExceeded, match="dimension/pixel/byte"):
        ColorTransformService(transformer, limits=ColorTransformLimits(max_width=1)).transform(
            source, ColorSpaceId.SRGB)
    with pytest.raises(ColorTransformBudgetExceeded, match="dimension/pixel/byte"):
        ColorTransformService(transformer, limits=ColorTransformLimits(max_pixels=1)).transform(
            source, ColorSpaceId.SRGB)
    with pytest.raises(ColorTransformBudgetExceeded, match="dimension/pixel/byte"):
        ColorTransformService(transformer, limits=ColorTransformLimits(max_bytes=4)).transform(
            source, ColorSpaceId.SRGB)


def test_work_unit_budget_preflights_before_transform():
    source = ColorBuffer(2, 1, bytes(8), ColorSpaceId.SRGB)
    with pytest.raises(ColorTransformBudgetExceeded, match="work-unit"):
        ColorTransformService(CPUColorTransformer(), limits=ColorTransformLimits(
            max_work_units=47,
        )).transform(source, ColorSpaceId.SRGB)


def test_output_metadata_must_match_requested_transform():
    class WrongMetadataTransformer:
        def transform(self, source, destination_space, destination_alpha_mode, limits):
            return ColorTransformResult(source, 1)

    with pytest.raises(ColorTransformError, match="metadata"):
        ColorTransformService(WrongMetadataTransformer()).transform(
            pixel((1, 2, 3, 4)), ColorSpaceId.DISPLAY_P3)


def test_transformer_result_type_and_reported_work_are_validated():
    class WrongTypeTransformer:
        def transform(self, source, destination_space, destination_alpha_mode, limits):
            return object()

    with pytest.raises(ColorTransformError, match="ColorTransformResult"):
        ColorTransformService(WrongTypeTransformer()).transform(
            pixel((1, 2, 3, 4)), ColorSpaceId.SRGB)

    class ExcessiveWorkTransformer:
        def transform(self, source, destination_space, destination_alpha_mode, limits):
            output = ColorBuffer(source.width, source.height, source.rgba8,
                                 destination_space, destination_alpha_mode)
            return ColorTransformResult(output, limits.max_work_units + 1)

    with pytest.raises(ColorTransformBudgetExceeded, match="reported"):
        ColorTransformService(ExcessiveWorkTransformer(), limits=ColorTransformLimits(
            max_work_units=24,
        )).transform(pixel((1, 2, 3, 4)), ColorSpaceId.SRGB)


def test_transformer_runtime_failure_is_wrapped():
    class BrokenTransformer:
        def transform(self, source, destination_space, destination_alpha_mode, limits):
            raise RuntimeError("fixture failure")

    with pytest.raises(ColorTransformError, match="injected color transformer failed"):
        ColorTransformService(BrokenTransformer()).transform(
            pixel((1, 2, 3, 4)), ColorSpaceId.SRGB)


def test_rounding_and_transform_output_are_deterministic():
    source = pixel((17, 99, 201, 137), space=ColorSpaceId.DISPLAY_P3)
    first = service().transform(source, ColorSpaceId.SRGB).buffer.rgba8
    second = service().transform(source, ColorSpaceId.SRGB).buffer.rgba8
    assert first == second


def test_transform_result_and_buffer_are_immutable():
    result = service().transform(pixel((10, 20, 30, 40)), ColorSpaceId.SRGB)
    with pytest.raises(FrozenInstanceError):
        result.work_units = 0
    with pytest.raises(FrozenInstanceError):
        result.buffer.rgba8 = bytes(4)


def test_color_transform_limits_reject_bool_and_zero():
    with pytest.raises(ColorTransformError, match="max_pixels"):
        ColorTransformLimits(max_pixels=True)
    with pytest.raises(ColorTransformError, match="max_work_units"):
        ColorTransformLimits(max_work_units=0)


def test_cpu_reference_backend_also_preflights_when_called_directly():
    source = ColorBuffer(2, 1, bytes(8), ColorSpaceId.SRGB)
    with pytest.raises(ColorTransformBudgetExceeded, match="dimension/pixel/byte"):
        CPUColorTransformer().transform(
            source, ColorSpaceId.SRGB, AlphaMode.STRAIGHT,
            ColorTransformLimits(max_width=1),
        )
