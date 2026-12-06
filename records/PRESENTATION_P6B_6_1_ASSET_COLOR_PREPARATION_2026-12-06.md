# W4.9-P6b.6.1 — Exact asset resolution and async color preparation

**Date:** 2026-12-06  
**Status:** ACCEPTED — CPU/in-memory integration boundary  
**Previous:** P6b.6.0 static integration boundary audit  
**Next:** P6b.6.2 linear-sRGB PixelSurface, image blit and blend migration

## Implemented

- Added optional `AssetRef.version` at the end of its existing field sequence, preserving the old positional prefix. `AssetLoader.to_ref()` now carries the exact manifest version.
- Added `AssetCatalog.resolve_ref()`: exact version lookup when supplied; otherwise a unique `(asset_id, content_hash)` match is required. Ambiguous versions and metadata mismatches fail closed. Core identity plus optional dimensions, duration, color-space, license and alt-text claims are checked.
- Added `runtime/presentation_asset_pipeline.py::PresentationAssetPreparer` and immutable `PreparedFrameAssets`/`PreparedAsset`/`PreparedAssetFallback` contracts.
- `begin_frame()` validates unique node IDs, resolves exact manifests and admits per-node async leases. Duplicate node IDs are rejected before publication.
- `AssetAsyncCoordinator.submit()` advances generation only after capacity preflight. A new-generation lease is attached before old-generation leases are fenced, preserving a coalesced shared job.
- Coordinator admission backpressure has a distinct `AssetAsyncCapacityError`. If all requests are blocked, `FrameAssetStatus.BACKPRESSURED` preserves the previously admitted generation and the caller retries. If admission is partial, successful leases establish the new generation and blocked nodes receive explicit fallbacks. Asset-free/permanent all-fallback frames fence old work only after the outcome is known.
- `PresentationAssetLimits` caps 128 asset commands and 16 MiB prepared RGBA bytes per frame by default. Unknown-dimension assets reserve the decoder's maximum output allowance; actual transformed output is rechecked.
- `pump(ResourceBudget)` delegates only to the cooperative async coordinator; it never invokes synchronous decode.
- `poll_frame()` turns READY unpremultiplied decoded images into `ColorBuffer` values in `linear-srgb` + linear-light premultiplied alpha. Unknown source color spaces, transform failures and asset failures become explicit bounds/clip/opacity/z/alt-text-preserving fallbacks. STALE never becomes publishable.
- `release_frame()` releases only the frame's leases; `forget_scene()` is explicit and requires no outstanding leases.

## Verification

Focused:

```bash
pytest -q tests/test_presentation_asset_pipeline.py
```

**25 passed in 0.08s.**

Expanded P6b/Presentation/resource-budget integration matrix:

```bash
pytest -q \
  tests/test_presentation_asset_pipeline.py \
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

**267 passed in 0.36s.** Selected `py_compile` and `git diff --check` passed. The new pipeline test file contains no `tmp_path`, `tmpdir` or file-opening tests.

## Boundaries

- No raster image blit or PixelSurface changes yet; those are P6b.6.2.
- No SceneGraph semantics/TextRun handoff or glyph masks yet; those are P6b.6.3.
- No PresentationSupervisor frame submission or last-known-good/resource lease handoff yet; those are P6b.6.4. The host must not publish a PENDING or STALE prepared frame.
- No native codec/font engine, filesystem, display, GPU, driver, kernel, VM or hardware integration.
- No commit or push.
