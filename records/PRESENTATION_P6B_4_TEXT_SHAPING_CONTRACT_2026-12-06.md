# W4.9-P6b.4 — Bounded text/font shaping contract

**Date:** 2026-12-06  
**Status:** ACCEPTED — injected shaper / deterministic fake reference  
**Previous:** P6b.3.1 asynchronous asset coordinator  
**Next:** P6b.5 color management interface

## Implementation

Added `runtime/text_shaping.py`:

- `FontFaceRef` references `AssetManifest`, requires TTF/OTF/WOFF2 media identifiers, positive encoded byte length, family, weight and style.
- `TextShapeService` applies `AssetLicensePolicy` to the primary and all fallback fonts before invoking the injected shaper.
- `TextRun` preserves logical source text and records font size, language, script, direction, OpenType features, immutable fallback chain, letter spacing and line height.
- `ShapedGlyph` records glyph ID, half-open source cluster range in Unicode scalar indices, advances and offsets.
- `GlyphRun` represents one font-selected logical source segment with metrics, context, source hash and declared work units.
- `ShapedText` supports multiple font-segmented runs; source ranges must form a contiguous partition of the full logical text. This supports explicit fallback font selection without losing source mapping.
- `TextShapeLimits` bounds UTF-8 bytes, Unicode scalars, glyphs, runs, fallback candidates, output bytes, work units, features, font size/manifest bytes, letter spacing, line height and font metadata.
- Output validation checks source hash, selected font membership/version/hash, shaping context, cluster ranges, complete source coverage, glyph/run/work/output budgets.

## Verification

Focused suite:

```bash
pytest -q tests/test_text_shaping.py
```

**31 passed in 0.06s.**

Expanded P6b/P6a/Presentation/resource-budget suite:

```bash
pytest -q \\
  tests/test_text_shaping.py \\
  tests/test_asset_async.py \\
  tests/test_asset_decode.py \\
  tests/test_assets.py \\
  tests/test_scene_clipping.py \\
  tests/test_scene.py \\
  tests/test_rasterizer.py \\
  tests/test_presentation.py \\
  tests/test_presentation_supervisor.py \\
  tests/test_resource_priority.py \\
  tests/test_resource_decision.py \\
  tests/test_frame_scheduler.py
```

**216 passed in 0.29s.** All selected files were scanned and contain no `tmp_path`/`tmpdir` fixtures. Selected `py_compile` and `git diff --check` passed.

## Boundaries

- Fake shaper only; no font bytes read, native font engine, shaping library, subprocess, filesystem, display, GPU, kernel, VM or hardware tests.
- `TextShapeService.shape()` is synchronous and must not run in the compositor/frame-critical path. `work_units` are declared accounting units, not measured CPU time; P6b.6 must schedule shaping in the bounded quality-work lane.
- Glyph runs are metadata/layout, not rasterized pixels. Color transforms and glyph rasterization remain separate work.
- No commit or push.
