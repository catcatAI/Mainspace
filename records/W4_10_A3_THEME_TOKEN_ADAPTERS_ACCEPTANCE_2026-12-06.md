# W4.10-A3 Theme Color / Typography / Geometry Adapter Acceptance

**Date:** 2026-12-06  
**Status:** ACCEPTED — pure-data/CPU/in-memory adapter integration only  
**Implementation:** `runtime/theme_adapters.py`  
**Tests:** `tests/test_theme_adapters.py`

## Delivered

### Color adapter

- `ThemeColorAdapter` consumes a validated `ResolvedThemeSnapshot` and an explicit color token ID.
- Validates token type and reads authored normalized RGBA, explicit `ColorSpaceId`, and straight-alpha semantics.
- Converts a single authored color through the existing bounded `ColorTransformService` into sRGB/straight RGBA8 for the existing `SceneNode` color fields.
- Returns `ThemeResolvedColor`, whose `scene_rgba()` projection is explicitly limited to the legacy SceneNode RGBA8 contract.
- No implicit premultiplied-alpha reinterpretation, monitor profile, HDR, ICC, GPU or display behavior is claimed.

### Typography adapter

- `ThemeTypographyAdapter` resolves exact `(asset_id, version, content_hash)` font references through an injected font catalog/provider.
- Requires the provider to return a `FontFaceRef` with exactly matching `AssetManifest` identity; it cannot silently substitute a similarly named font.
- Validates primary/fallback font uniqueness and Theme weight/style agreement with the resolved font metadata.
- Returns `ThemeTextStyle`, which builds the existing `TextRun` contract while preserving logical text, language, script, direction, OpenType features and fallback candidates.
- Actual shaping remains the responsibility of the existing bounded `TextShapeService`; font loading/parsing and license approval remain outside this adapter.

### Geometry adapter

- `ThemeGeometryAdapter` resolves explicit `logical_px` values to `ThemeLogicalLength`.
- Can construct the existing `Rect` contract from explicit logical x/y inputs and token-backed positive width/height.
- Never reads host display dimensions or invents device scale / physical pixels.

### Existing contract integration

A deterministic in-memory integration fixture adapts Theme colors and geometry, resolves typography to a `TextRun`, shapes it through an injected fake `TextShapeService` provider, then constructs and compiles an existing `SceneGraph` / `SceneNode`. Legacy SceneNode fields retain their original meanings and constructors are unchanged.

## Verification

```bash
python3 -m py_compile runtime/theme.py runtime/theme_adapters.py tests/test_theme.py tests/test_theme_adapters.py
pytest -q tests/test_theme.py tests/test_theme_adapters.py tests/test_color_management.py tests/test_text_shaping.py tests/test_scene.py tests/test_scene_clipping.py
git diff --check
```

Result: **117 passed in 0.26s** across the explicit selected files. The adapter-specific file contains 12 tests, including the end-to-end in-memory SceneGraph integration. No broad pytest discovery was used.

## Limitations / non-claims

- Pure Python and CPU reference only; no file access, CAS lookup, native font parsing, native shaping engine, font rasterizer, GPU, display, device, kernel, VM or hardware access.
- Font catalog/provider is injected. It must independently enforce trusted AssetManifest/license/provenance policy; `TextShapeService` retains its existing license-policy boundary.
- Color conversion goes through existing 8-bit `ColorBuffer`, so authored float channels are quantized at the established RGBA8 boundary. This is not a floating-point/HDR pipeline.
- SceneNode/DrawCommand raw RGBA and px APIs are not removed or silently reinterpreted. Adapter use is explicit and opt-in.
- Geometry remains logical pixels. Physical display scale, density, monitor calibration and device transforms are deliberately absent.
- No Theme installation/switch lifecycle, asset lease, WindowManager, accessibility runtime, or last-known-good promotion is implemented here.

**Conclusion:** W4.10-A3 is ACCEPTED within the explicit adapter and in-memory SceneGraph boundary. Next is W4.10-A4 Motion and State Semantics. No commit/push.
