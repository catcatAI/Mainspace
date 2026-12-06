# Mainspace Color Management Contract

**Workstream:** W4.9 / P6b.5  
**Status:** ACCEPTED — deterministic CPU reference / in-memory buffers only  
**Implementation:** `runtime/color_management.py`  
**Boundary audit:** `research/PRESENTATION_COLOR_PIPELINE_BOUNDARY_AUDIT_2026-12-06.md`

## 1. Supported color spaces

`ColorSpaceId` is an explicit allowlist. Canonical identifiers:

- `srgb` — sRGB primaries, D65, sRGB transfer function;
- `linear-srgb` — sRGB primaries, D65, linear-light channel values;
- `display-p3` — Display-P3 primaries, D65, sRGB transfer function;
- `linear-display-p3` — Display-P3 primaries, D65, linear-light channel values.

`ColorSpaceId.parse()` accepts case-insensitive spelling of these identifiers only. Unknown or empty values are rejected; no unknown-profile fallback or silent assumption is allowed. This initial contract does not claim arbitrary ICC profiles or other color spaces.

## 2. Pixel and alpha semantics

`ColorBuffer` is immutable packed RGBA8 with explicit `ColorSpaceId` and `AlphaMode` metadata. Alpha is linear and is never passed through an RGB transfer curve.

- `STRAIGHT`: encoded RGB represents unassociated color.
- `PREMULTIPLIED`: RGB represents linear-light RGB multiplied by alpha, then encoded using the selected color-space transfer function. It is not the legacy operation of multiplying sRGB-encoded byte values directly by alpha.

The transform order is fixed:

1. Decode source RGB transfer function to linear light.
2. If source is premultiplied, validate and unpremultiply in linear light. A zero-alpha premultiplied pixel must have zero RGB.
3. Convert source primaries to destination primaries through D65 XYZ matrices.
4. Clip destination linear RGB to `[0, 1]` (simple clipping, not perceptual gamut mapping).
5. If destination is premultiplied, multiply linear RGB by alpha.
6. Encode destination RGB transfer function and quantize using `floor(value * 255 + 0.5)`.
7. Preserve the alpha byte unchanged.

Both sRGB and Display-P3 use the sRGB transfer curve in this initial reference; their primaries differ. Linear variants use identity transfer curves.

## 3. Transform service and budgets

- `ColorTransformService` validates source buffer, destination space/alpha mode, dimensions, pixel count, byte count and estimated work before invoking a provider.
- The returned `ColorTransformResult` must preserve dimensions and exactly match requested color-space/alpha metadata and byte count. Reported work units are checked against the same limit.
- `CPUColorTransformer` is the deterministic reference backend. It uses fixed D65 sRGB/Display-P3 matrices, 24 declared work units per pixel and deterministic byte rounding.
- The CPU backend repeats preflight checks when called directly; callers should normally use the service boundary.

Defaults: 4,096 max width/height, 4,194,304 pixels, 16 MiB RGBA bytes and 100,663,296 work units (24 per maximum pixel).

Work units are deterministic accounting, not a wall-clock CPU guarantee. Python provider validation is not a sandbox.

## 4. Rasterizer integration boundary

This slice does not alter `SoftwareRasterizer`. Its existing `PixelSurface` only declares `RGBA8_PREMULTIPLIED`; `_premultiply()` and `_blend()` operate directly on byte channels without transfer decoding. That legacy path must not be described as linear-light compositing.

P6b.6 must integrate `ColorBuffer`/`ColorTransformService` with decoded assets and renderer working/output spaces, make PixelSurface color-space and alpha semantics explicit, and migrate blend behavior with dedicated compatibility/golden tests. Do not mix old encoded-byte premultiplication and the new linear-premultiplied contract silently.

## 5. Non-goals

No ICC parsing, profile discovery, monitor calibration, HDR/tone mapping, perceptual gamut mapping, GPU shader, display output, DRM/KMS, Wayland, kernel or hardware access.

## 6. Verification

`tests/test_color_management.py` covers explicit identifiers, transfer curves, primaries conversion, gamut clipping, alpha conversion, invalid premultiplied input, deterministic rounding, immutable buffers, provider validation and work/memory budgets. See `records/PRESENTATION_P6B_5_COLOR_MANAGEMENT_INTERFACE_2026-12-06.md`.
