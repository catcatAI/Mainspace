# Presentation P6b Boundary Audit

**Date:** 2026-12-06  
**Status:** ACCEPTED — source/static audit only; no runtime changes or tests.

## 1. Existing scene and raster path

- `runtime/scene.py::SceneGraph` stores a bounded parent-relative tree and compiles stable `SceneFrame` / `DrawCommand` values.
- `SceneGraph.compile()` already inherits visibility and opacity and converts node bounds to absolute coordinates. It does not carry an inherited clip stack.
- `SceneNode` and `DrawCommand` have no clip field.
- `runtime/rasterizer.py::RasterCommand` already supports a command-level absolute `Rect | None` clip. `SoftwareRasterizer.render_scene()` currently drops no inherited clip because none is present in `DrawCommand`.
- P6b clipping can therefore be added without changing the CPU raster algorithm: compile effective clips into DrawCommand, then pass them through `render_scene()` to RasterCommand.

## 2. Asset loading and decoder boundary

- `runtime/assets.py` has versioned `AssetManifest`, immutable `AssetCatalog`, license provenance/policy, `BlobReader` protocol, `LoadedAsset`, `MemoryBlobStore` and `AssetLoader`.
- `AssetLoader.load()` is synchronous. It validates license, MIME allowlist, raw byte length, SHA-256, per-asset bytes (default 16 MiB), total loaded bytes (default 64 MiB) and loaded count (default 256), then retains raw payload bytes.
- No image decoder, decoded pixel buffer contract, decoder sandbox/budget boundary, async request queue, request cancellation, decode fallback or font shaping adapter exists.
- Supported media types list includes image and font MIME types, but this is only an allowlist; it does not mean those formats are decoded.
- CAS `get_blob_bounded()` is a raw bounded blob read, not chunk streaming. Do not describe it as incremental streaming.

## 3. Resource budget integration

- `runtime/resource_priority.py::ResourceBudget` already exposes `asset_decode_budget_kib_per_tick` (NORMAL 4096 KiB, CONSTRAINED 1024 KiB, OS_CRITICAL 128 KiB, RECOVERY 512 KiB; unhealthy backend forces 0).
- This budget is advisory output today. AssetLoader does not consume it and no async work queue enforces it.
- P6b must keep asset loading/decoding outside the compositor's frame-critical path. The future queue must consume the current policy budget and treat zero budget as no decode work, not as permission to borrow OS-critical capacity.

## 4. Font and color

- No text shaping engine, font-face parser, glyph-run contract, glyph atlas or font rasterization exists.
- `AssetManifest.color_space` and `AssetRef.color_space` are metadata only. There is no color profile registry, transfer-function conversion, output-space negotiation or HDR pipeline.
- P6b should define narrow injected interfaces and deterministic software references; no claim of production font shaping, ICC support or HDR without dedicated implementations and fixtures.

## 5. Safety and verification boundary

- Use synthetic bytes, deterministic fake decoders/shapers and in-memory fixtures only.
- No image/audio/font codec subprocess, native library loading, display device, GPU, DRM/KMS, Wayland, monitor, real font directory or hardware access.
- Do not run broad pytest. Explicitly select presentation tests; scan for `tmp_path`/filesystem fixtures before execution.

## 6. Recommended sequence

1. P6b.0 source boundary audit (this record).
2. P6b.1 inherited scene clipping: node-local clip rectangles, absolute effective clip intersection, propagation to descendants and rasterizer.
3. P6b.2 decoder boundary: immutable decoded-image output contract, strict dimensions/byte/pixel limits, fake decoder only; keep raw AssetLoader separate from decoding.
4. P6b.3 asynchronous asset work queue: bounded requests, dedupe, cancellation/generation, decode budget integration, non-blocking fallback and stale-result rejection.
5. P6b.4 font/text shaping interface: bounded input/glyph output, cluster mapping and layout budget; fake shaper only.
6. P6b.5 color management interface: explicit source/target spaces, deterministic reference transforms and unknown-profile fail-closed behavior; no HDR claim.
7. P6b.6 integration/replay acceptance across SceneGraph, Rasterizer, AssetLoader, async queue, font and color contracts.

## 7. Non-goals

- No production PNG/JPEG/WebP decoder or font engine is introduced by the initial software-reference slices.
- No compositor, GPU/display backend, monitor output, real-time guarantee, physical color calibration or hardware continuity claim.
