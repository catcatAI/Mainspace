# W4.10-A5 CPU Theme Preview and Bounded Acceptance

**Date:** 2026-12-06  
**Status:** ACCEPTED — deterministic CPU/in-memory preview fixture only  
**Implementation:** `runtime/theme_preview.py`  
**Tests:** `tests/test_theme_preview.py`

## Delivered

- `ThemeCPUPreview` consumes an immutable `ResolvedThemeSnapshot`, resolves semantic color/state/motion tokens through the A3/A4 adapters, composes a bounded `SceneGraph`, and rasterizes with the existing `SoftwareRasterizer`.
- Fixed preview canvas is bounded to 1..512 logical pixels per dimension; raster limits are explicitly capped at 512×512, 32 scene/raster commands, and bounded pixel work/memory.
- Light, dark and high-contrast fixtures produce deterministic CPU surfaces. Fixture content/panel foreground contrast is checked at >= 7:1 using sRGB relative luminance. This is a fixture assertion, not a whole-UI/WCAG conformance claim.
- Focus and error are shown with independent structural visual cues; the returned state metadata retains focus/error/recovery labels and non-color cue semantics.
- Reduced Motion resolves to a deterministic plan; preview geometry and pixels remain unchanged between normal and reduced-motion modes. No animation is run.
- Fake font AssetManifest/provider and fake TextShapeService shaper exercise exact font identity and long-text advance metrics. The fixture detects that a long run exceeds its nominal preview width; it does not implement wrapping, ellipsis, glyph rasterization or native font loading.
- Theme-version replacement is exercised as monotonically newer immutable SceneFrame submissions through the existing `PresentationSupervisor`. Before promotion, last-known-good remains visible; after promotion, the newer frame becomes last-known-good.
- Stale-generation and pending-queue backpressure tests prove rejection without replacing the retained last-known-good frame. A malformed/incomplete candidate fails preview resolution before it can be submitted; a combined fixture confirms it cannot replace the Supervisor-retained last-known-good frame.
- Token fallback identity remains explicit in the resolved snapshot; missing required preview tokens fail closed.

## Verification

```bash
python3 -m py_compile runtime/theme.py runtime/theme_adapters.py runtime/theme_preview.py tests/test_theme.py tests/test_theme_adapters.py tests/test_theme_preview.py
pytest -q tests/test_theme.py tests/test_theme_adapters.py tests/test_theme_preview.py tests/test_color_management.py tests/test_text_shaping.py tests/test_scene.py tests/test_scene_clipping.py tests/test_rasterizer.py tests/test_presentation.py tests/test_presentation_supervisor.py
git diff --check
```

Result: **210 passed in 0.61s** across the explicit ten-file pure/in-memory regression matrix. No broad pytest discovery was used. The selected files were checked for `tmp_path`, `tmpdir`, direct file writes and open calls before execution; none were found.

## Boundaries and non-claims

- CPU/in-memory reference preview only. No file/CAS/AssetManifest loading, asynchronous asset preparation, native font loading, glyph-mask rasterization, GPU, display, compositor, WindowManager, input, accessibility tree, screen reader, kernel, VM or hardware.
- Fake font provider and shaper validate identity and shaping metadata contracts only; no physical font or real shaping engine was used.
- The long-text fixture checks advance overflow metrics only. No automatic wrapping, clipping policy, ellipsis, bidi/layout engine or localization-quality acceptance is claimed.
- The 7:1 contrast check covers only the three authored fixture foreground/background pairs, not every component/state, monitor profile, HDR mode or accessibility conformance.
- Stale/backpressure/LKG behavior is verified against the existing in-memory PresentationSupervisor contract. This does not prove durable theme installation, async asset lease lifecycle or real display continuity.
- `ThemeCPUPreview` is a preview harness, not a Theme manager, install/switch service or desktop UI.

**Conclusion:** W4.10-A5 is ACCEPTED within the explicit CPU/in-memory preview and existing PresentationSupervisor model boundary. W4.10 A0–A5 is complete at its stated maturity. Next global work package: W4.10a-A — Spatial Desktop composition contract freeze/acceptance, before W4.11 WindowManager. No commit/push.
