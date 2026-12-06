# Presentation P6b.6.2 — Linear-sRGB PixelSurface / Image Blit / Blend

**Status:** ACCEPTED — CPU/in-memory reference path only  
**Date:** 2026-12-06

## Scope delivered

- `PixelSurface` retains its original positional constructor prefix and now declares `linear-sRGB` plus linear-premultiplied alpha metadata. The existing RGBA8 premultiplied pixel-format identifier remains for compatibility; color-space and alpha semantics are explicit separate fields.
- Solid fill and background inputs remain authored as sRGB RGBA8. They are transfer-decoded to linear-sRGB before premultiplication and source-over blending.
- Source-over blending now operates on linear-premultiplied channels; it no longer blends encoded sRGB byte values.
- Added `RasterImageCommand` for already-prepared `ColorBuffer` input. It rejects non-linear-sRGB or non-premultiplied inputs and validates source rectangles.
- `render_scene(..., prepared_assets=...)` consumes prepared asset pixel buffers without re-decoding or guessing color space. Image draw order uses the same stable z-index/insertion ordering as solid fills; bounds, clip and opacity are honored.
- Existing affine geometry, scene clipping, raster pixel/work/memory ceilings and deterministic CPU execution remain in place.

## Compatibility and visible semantic change

- `PixelSurface(width, height, pixels, pixel_format)` positional prefix is preserved; new metadata fields are appended.
- Pixel byte values now represent linear-sRGB premultiplied RGBA8, not legacy encoded-sRGB premultiplied bytes. Consumers that display/export these bytes must explicitly transform to the destination color space; they must not treat the bytes as display-ready sRGB.
- `SceneNode.fill_color` / `RasterCommand.color` are interpreted as straight-alpha sRGB RGBA8 input and converted by the rasterizer.
- Asset-backed scene commands still fail closed if the caller does not supply prepared assets.
- This is a quantized 8-bit linear working buffer, not floating-point/HDR rendering; quantization occurs at the buffer boundary and during each blend.

## Acceptance

Explicit pure/in-memory regression command covered:

- `tests/test_rasterizer.py`
- `tests/test_scene_clipping.py`
- `tests/test_scene.py`
- `tests/test_presentation.py`
- `tests/test_presentation_supervisor.py`
- `tests/test_presentation_asset_pipeline.py`
- `tests/test_assets.py`
- `tests/test_color_management.py`
- `tests/test_resource_priority.py`
- `tests/test_text_shaping.py`
- `tests/test_asset_async.py`

**216 passed in 0.27s.** `py_compile` for touched runtime modules and `git diff --check` passed.

No `tmp_path`/filesystem tests, native codecs, native font engine, threads, GPU, display backend, driver, kernel, VM/Guest or hardware tests were run.

## Known limits / next

- The 8-bit linear working surface is intentionally a bounded reference, with precision limitations at very low intensities and repeated compositing.
- Image scaling currently uses deterministic nearest-neighbor sampling; no filtering/antialiasing is claimed.
- This slice does not connect glyph masks or text shaping to rasterization.
- This slice does not hand resource leases to `PresentationSupervisor` or promote frames; pending/stale/backpressured frame protection remains P6b.6.4.
- Next: **P6b.6.3 — Text/semantics and bounded glyph-mask provider**, fake deterministic masks only.
