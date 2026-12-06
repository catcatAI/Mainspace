# Presentation color pipeline boundary audit

**Date:** 2026-12-06  
**Workstream:** W4.9 / P6b.5  
**Type:** Static source audit; no hardware observation

## Observed source facts

- `AssetManifest.color_space` and `AssetRef.color_space` are optional strings. AssetManifest checks non-empty values but does not constrain them to a supported color-space registry.
- `DecodedImage.source_color_space` is a bounded non-empty string. `AssetDecodeService` checks equality with a manifest claim but does not parse a supported color-space identifier.
- `SoftwareRasterizer.PixelSurface` declares `RGBA8_PREMULTIPLIED` but has no color-space metadata.
- `runtime/rasterizer.py::_premultiply()` multiplies byte RGB channels by alpha directly; `_blend()` composites those byte channels. No explicit transfer-function decode, primaries conversion or linear-light blending is present.
- No color transform interface or deterministic color-space reference implementation existed at audit time.
- No display profile, ICC parser, HDR, monitor calibration or GPU/display backend is present.

## P6b.5 scope

Add an independent, bounded color-transform contract and deterministic CPU reference for sRGB, linear-sRGB, Display-P3 and linear-Display-P3. Define alpha operations in linear-light space, including the exact order of transfer decode, unpremultiplication, primaries conversion, gamut clipping, premultiplication and transfer encode.

Do not silently change the existing rasterizer in this slice. Its pixel format/color-space semantics and blend path must be migrated together during P6b.6 integration, with compatibility tests updated deliberately.
