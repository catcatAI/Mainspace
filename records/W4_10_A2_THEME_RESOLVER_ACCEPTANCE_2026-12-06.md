# W4.10-A2 Theme Resolver & Bounded Snapshot Acceptance

**Date:** 2026-12-06  
**Status:** ACCEPTED — pure-data/in-memory implementation only  
**Implementation:** `runtime/theme.py`  
**Tests:** `tests/test_theme.py`

## Scope delivered

- Added immutable Theme schema objects: `ThemeManifest`, `ThemeToken`, `TokenFallback`, `ThemeAssetRef`.
- Added canonical bounded UTF-8 JSON serialization/parser with duplicate-key rejection, strict field sets, schema-version validation, non-finite-number rejection and a 256 KiB manifest ceiling.
- Added ceilings for 4,096 tokens, 512 asset refs, bounded IDs/versions/features/provenance and eight fallback hops.
- Added semantic token value validation for color, typography, geometry, opacity, depth, motion and exact asset-reference tokens.
- Color tokens require explicit supported color space, normalized RGBA channels and straight alpha. Typography requires exact declared font asset identities and logical-pixel metrics. Geometry uses logical pixels, not physical display density. Motion has a closed easing vocabulary and explicit Reduced Motion alternative.
- Added required/token/omit fallback policies. Token fallbacks must preserve type and semantic role; missing targets, cycles and excessive chains fail. Omit is restricted to explicit decorative roles; system-critical roles cannot be omitted.
- Added runtime contract and required-feature compatibility checks.
- Added `ThemeResolver`, `ResolvedThemeToken` and immutable `ResolvedThemeSnapshot`. Resolved token values are recursively immutable; fallback targets remain explicit metadata and do not silently replace the token's own authored value.
- Theme metadata remains presentation data only. No permission, capability, trust, focus, hit-testing, lifecycle, process/resource priority or recovery authority is introduced.

## Verification

Commands:

```bash
python3 -m py_compile runtime/theme.py tests/test_theme.py
pytest -q tests/test_theme.py
git diff --check
```

Results:

- `py_compile`: passed.
- `tests/test_theme.py`: **31 passed in 0.05s**.
- `git diff --check`: passed.

Coverage includes canonical round-trip/hash stability, immutable snapshots, explicit fallback preservation, cycle/missing-target/type-role mismatch/depth rejection, unsupported features/runtime version, caller-required token presence, duplicate token/asset IDs, asset-count preflight, duplicate JSON keys, unknown fields, NaN, oversized payload, color range/alpha, unknown type, canonical IDs, critical/decorative omission policy, geometry units, opacity/depth bounds, Reduced Motion contract and exact font/asset references.

## Explicit limitations

- Pure Python data/parser/resolver only; no filesystem, network, CAS read, AssetCatalog resolution, native UI, worker, GPU, display, kernel, VM or hardware access.
- Asset references are structurally exact and must be resolved against AssetManifest/license/provenance by later adapters; A2 does not load or approve asset payloads.
- No SceneNode/DrawCommand/TextRun migration or adapter yet; legacy raw RGBA/px fields are unchanged.
- No theme install/update/switch service, resource leases, PresentationSupervisor integration, CPU preview or last-known-good theme swap yet.
- No final palette, typography scale, spacing, radius, depth or motion values selected.
- No accessibility tree, localization runtime or audience-layer UI implementation.

**Conclusion:** W4.10-A2 is ACCEPTED within the pure-data/in-memory boundary. Next is W4.10-A3 Color/Typography/Geometry Token Adapters. No commit/push.
