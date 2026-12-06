# Presentation P6b.6.3 — Text, semantics and bounded glyph masks

**Status:** ACCEPTED — deterministic CPU/in-memory provider boundary only  
**Date:** 2026-12-06

## Delivered

- `SceneNode` now carries optional immutable `ShapedText`, text color, font size and line-height metadata. `DrawCommand` preserves the same text metadata and the exact `SemanticNode` reference through `SceneGraph.compile()`; semantic data no longer disappears at compilation.
- Added `runtime/glyph_masks.py`: injected `GlyphMaskProvider`, immutable single-channel `GlyphMask`, `GlyphMaskService`, and explicit aggregate accounting (`max_glyphs`, per-mask dimensions, total pixels and bytes).
- Glyph requests are keyed by the shaped run's exact font asset ID/version/content hash plus glyph ID and pixel size. Positioned output preserves glyph advances and Unicode-scalar source-cluster ranges. Provider exceptions and invalid outputs fail explicitly; no silent missing-glyph success.
- Added `RasterGlyphCommand`; `SoftwareRasterizer.render_scene(..., prepared_glyph_masks=...)` consumes prepared coverage masks, applies scene clip/opacity/z-order and composites the selected text color in the existing linear-sRGB premultiplied working space.
- Text-bearing scene commands require prepared glyph masks. No native font rasterizer, OS font service, font parser, thread, GPU or device integration was added.

## Acceptance

Explicit pure/in-memory command:

`pytest -q tests/test_glyph_masks.py tests/test_text_shaping.py tests/test_rasterizer.py tests/test_scene.py tests/test_scene_clipping.py tests/test_presentation.py tests/test_presentation_supervisor.py tests/test_presentation_asset_pipeline.py tests/test_assets.py tests/test_color_management.py tests/test_resource_priority.py tests/test_asset_async.py`

**224 passed in 0.32s.** `py_compile` for touched runtime modules and `git diff --check` passed.

## Limits

- The injected provider is a trust boundary, not a sandbox. The service validates returned dimensions and aggregate accounting after provider return; it cannot prevent a malicious/native provider from allocating excessive memory internally. Production native providers require a separate isolation and admission design.
- Masks are single-channel coverage only; no LCD/subpixel rendering, hinting, font parsing, bidi layout, line breaking or paragraph shaping is implemented here.
- `TextShapeService` remains responsible for producing validated `ShapedText`; `GlyphMaskService` rasterizes that immutable result and does not reshape text.
- `SceneFrame` carries semantic nodes on draw commands; this is not yet a complete accessible semantic tree traversal/navigation API.
- Resource lease ownership and last-known-good frame promotion remain P6b.6.4.

## Next

**P6b.6.4 — PresentationSupervisor frame/resource lease handoff.** Pending/stale/backpressured candidates must not replace last-known-good; candidate leases are pinned before acceptance, active leases survive until replacement commit, and only superseded leases are released.
