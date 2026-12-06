# W4.9-P6b.5 — Color management interface and CPU reference

**Date:** 2026-12-06  
**Status:** ACCEPTED — deterministic CPU reference / in-memory buffers only  
**Previous:** P6b.4 bounded text shaping contract  
**Next:** P6b.6 bounded Presentation integration

## Implemented

Added `runtime/color_management.py`:

- `ColorSpaceId` allowlist: sRGB, linear-sRGB, Display-P3 and linear-Display-P3; explicit parser rejects unknown IDs.
- `AlphaMode.STRAIGHT` and `AlphaMode.PREMULTIPLIED`, where premultiplication is defined in linear-light RGB before transfer encoding.
- Immutable `ColorBuffer`, `ColorTransformLimits`, `ColorTransformResult` and injected `ColorTransformer` protocol.
- `ColorTransformService` preflights width/height/pixel/byte/work budgets and validates output dimensions, exact byte count, requested color-space/alpha metadata and reported work.
- `CPUColorTransformer` deterministic reference using D65 sRGB/Display-P3 primaries matrices, sRGB transfer curves, linear-light alpha conversion, simple destination gamut clipping and round-half-up byte quantization.
- Both service and CPU backend enforce preflight; default accounting is 24 work units/pixel.

Transform ordering: decode source transfer → unpremultiply source in linear light → convert primaries via XYZ → clip destination linear RGB → premultiply destination in linear light if requested → encode destination transfer → preserve alpha byte.

## Verification

Focused:

```bash
pytest -q tests/test_color_management.py
```

**22 passed in 0.04s.**

Expanded P6b/Presentation/resource-budget suite:

```bash
pytest -q \
  tests/test_color_management.py \
  tests/test_text_shaping.py \
  tests/test_asset_async.py \
  tests/test_asset_decode.py \
  tests/test_assets.py \
  tests/test_scene_clipping.py \
  tests/test_scene.py \
  tests/test_rasterizer.py \
  tests/test_presentation.py \
  tests/test_presentation_supervisor.py \
  tests/test_resource_priority.py \
  tests/test_resource_decision.py \
  tests/test_frame_scheduler.py
```

**238 passed in 0.34s.** `tests/test_color_management.py` contains no `tmp_path`, `tmpdir` or file-opening tests. Selected `py_compile` and `git diff --check` passed.

## Boundaries and next work

- No ICC, HDR, monitor calibration, perceptual gamut mapping, native color library, GPU, display, kernel, VM or hardware integration.
- `SoftwareRasterizer` remains unchanged. Its current `_premultiply()`/`_blend()` byte-domain behavior is not linear-light compositing; P6b.6 must migrate PixelSurface color-space/alpha metadata and blend path together, with explicit compatibility tests.
- No decoded-image, text or rasterizer integration is claimed yet.
- No commit or push.
