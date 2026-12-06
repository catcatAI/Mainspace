# P6b.6 Presentation integration boundary audit

**Date:** 2026-12-06  
**Workstream:** W4.9 / P6b.6.0  
**Type:** Static source audit; no runtime/hardware execution

## Existing component boundaries

| Component | Existing capability | Integration gap |
|---|---|---|
| `AssetRef` | Asset ID, content hash, media type, byte length, alt text, dimensions, color-space and license ID | No version field; async coordinator requires exact `AssetManifest` version |
| `AssetCatalog` | Immutable `(asset_id, version)` manifest lookup | No exact `AssetRef` resolver or metadata consistency check |
| `AssetAsyncCoordinator` | Bounded leases, generation fencing, worker progress, decoded-image result | No SceneFrame/PresentationSupervisor ownership bridge |
| `DecodedImage` | Immutable unpremultiplied RGBA8 and source color-space label | Not converted to renderer working space automatically |
| `ColorTransformService` | Validated source/destination color space and alpha transforms | No asset-frame consumer yet |
| `SceneGraph` | Emits DrawCommands with bounds, asset reference, fill, clip | `SceneNode.semantics` is not copied into DrawCommand; no TextRun field |
| `SoftwareRasterizer` | CPU rectangles, clips, transforms and blending | Rejects asset-backed commands; no image blit or glyph rasterization |
| `PixelSurface` | Immutable RGBA8 premultiplied bytes | No color-space or alpha-mode metadata; current blend operates on encoded byte channels |
| `PresentationSupervisor` | Bounded frame queue and retained last-known-good `SceneFrame` | Does not own asset leases, transformed pixels or prepared render surfaces |
| `TextShapeService` | Validated `ShapedText` / multi-font GlyphRun segments | No SceneGraph handoff or glyph-mask rasterizer |

## Required integration invariants

1. Resolve each `AssetRef` to one exact immutable manifest by ID/hash/version; ambiguous or mismatched references fail closed.
2. Asset worker/decode work stays off the render-critical path. A frame with pending assets must not replace the currently presented last-known-good frame.
3. READY decoded assets are converted to a declared renderer working space and alpha mode before rasterization. Unknown source color-space identifiers are rejected, not guessed.
4. Asset leases remain pinned while a pending or presented frame references their pixels; superseded/rejected frames release only their own leases.
5. Failed assets may use an explicit placeholder preserving bounds and semantics; stale-generation results may never publish.
6. `PixelSurface` must declare color space and alpha mode. The rasterizer's fill, background, image and blend operations must use one consistent working-space contract.
7. Text semantics must survive compilation. Shaped glyph runs are data, not pixels; actual glyph display requires a separate bounded glyph-mask/rasterizer contract. No real font engine is implied.
8. If a new frame cannot be prepared, the supervisor retains its previous last-known-good frame and system shell.

## Ordered P6b.6 slices

- **P6b.6.0 ACCEPTED:** this static boundary audit and integration sequencing.
- **P6b.6.1 NEXT:** exact AssetRef→AssetManifest resolution and frame-scoped async asset/color preparation with lease ownership.
- **P6b.6.2:** explicit linear-sRGB working `PixelSurface`, asset image blit and linear-light blend migration.
- **P6b.6.3:** SceneGraph text/semantics handoff and bounded glyph-mask provider contract; fake masks only.
- **P6b.6.4:** PresentationSupervisor last-known-good frame/resource lease handoff and stale/failure behavior.
- **P6b.6.5:** bounded integration matrix and final acceptance.

All P6b.6 tests remain explicit pure-memory CPU tests. No real display, GPU, native codec/font engine, device, kernel, VM or hardware access.
