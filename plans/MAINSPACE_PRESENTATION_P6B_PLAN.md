# Mainspace Presentation P6b — Scene clipping, assets, text and color

**Workstream:** W4.9 / P6b  
**Status:** P6b.0–P6b.6.5 ACCEPTED; W4.9 P6b CPU/in-memory integration closed
**Safety:** CPU-only reference implementation; fake/in-memory providers; no display/GPU/device/kernel/hardware access.


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-UX-006；R-AI-004；R-UX-007（條件式：資產與創作語意）**。
- **階段對應：** P6b.0–P6b.6.5：asset/text/color/glyph 每個切片檢查 provenance、bounded resources 與 accessibility；Creative/Drawing 僅在資產 domain 有關時參考。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

## Objective

Extend the existing P6a CPU reference presentation pipeline without weakening its bounded-work, deterministic-output and failure-visible contracts. P6b adds inherited scene clipping, a bounded decoder boundary, asynchronous asset lifecycle/fallback, text shaping contracts and color management interfaces.

## P6b.0 — Existing boundary audit (ACCEPTED)

See `research/PRESENTATION_P6B_BOUNDARY_AUDIT_2026-12-06.md`.

## P6b.1 — Inherited scene clipping (ACCEPTED)

- Add `SceneNode.clip_children: bool = False`; default preserves existing overflow behavior.
- Append `DrawCommand.clip: Rect | None` without changing existing positional fields.
- During DFS compile, carry inherited clip; when a node clips children, intersect the current clip with its absolute bounds.
- Empty intersection prunes that clipped subtree; never construct a zero-area `Rect`.
- A node's own draw command is clipped only by ancestor clips; `clip_children` affects descendants, not the node itself.
- Pass `DrawCommand.clip` through `SoftwareRasterizer.render_scene()` into the existing `RasterCommand.clip` path.
- Tests: nested intersection, siblings, overflow opt-out, empty subtree, opacity/visibility interaction, surface edge and deterministic output.
- Implemented in `runtime/scene.py` and `runtime/rasterizer.py`; `SceneNode.clip_children` defaults to `False`, preserving prior overflow behavior.
- Acceptance: **79 selected pure/in-memory Presentation tests passed** across `test_scene_clipping.py`, `test_scene.py`, `test_rasterizer.py`, `test_assets.py`, `test_presentation.py` and `test_presentation_supervisor.py`. No tmp_path/filesystem/device tests. See `records/PRESENTATION_P6B_1_INHERITED_SCENE_CLIPPING_2026-12-06.md`.

## P6b.2 — Bounded decoder contract (ACCEPTED)

- Define immutable decode request/result types and an injected `AssetDecoder` protocol.
- Limits: encoded bytes, decoded width/height, decoded pixels, decoded RGBA bytes, frames and metadata.
- Validate decoder output type, dimensions, exact byte count, pixel format and manifest dimension claims before cache insertion.
- Use deterministic fake decoders only; no third-party/native codecs in this slice.
- Acceptance: **27 selected asset/decode tests passed**; selected compile/diff checks passed. See `records/PRESENTATION_P6B_2_BOUNDED_ASSET_DECODER_CONTRACT_2026-12-06.md`.

## P6b.3.0 — Async asset lifecycle and explicit fallback contract (ACCEPTED — design)

- Defined `AssetKey`, request leases, scene generation fencing, shared-work coalescing, cancellation/refcount, bounded job/byte/step limits, `ResourceBudget` tick consumption, explicit outcome/fallback states and last-known-good continuity.
- Defined a nonblocking injected worker `start/step/cancel` protocol. The deterministic coordinator owns state mutation; no thread/native codec is included.
- Required a pure `AssetDecodeService.validate_manifest()` / `validate_decoded()` path so async completion can be validated without calling synchronous decode on the pump.
- Contract: `docs/ASYNC_ASSET_LIFECYCLE_CONTRACT.md`.

## P6b.3.1 — Deterministic asynchronous asset coordinator (ACCEPTED)

- Implement bounded queue/lease/generation/coalescing/worker-step/pump/outcome/fallback contracts using fake workers only.
- Preserve synchronous `AssetLoader` and `AssetDecodeService.decode()` APIs.
- Integrate `ResourceBudget.asset_decode_budget_kib_per_tick`; zero budget performs no start/step.
- Validate completion before READY and preserve scene/last-known-good state on failure.
- Run explicit in-memory tests only; no filesystem/native codec/thread/device tests.
- Implemented `runtime/asset_async.py::AssetAsyncCoordinator`: bounded job/lease/byte/step/scene-generation admission, coalescing, refcount cancellation, generation fencing, cooperative worker start/step/cancel, rotating fairness, zero-budget no-op, decoded-output validation, explicit fallback and reservation release.
- Scene-generation registry is bounded to 1,024 slots by default and has explicit `forget_scene()` after all leases are released. Admission failure does not publish a new scene slot or job.
- `AssetPumpReport.completed_jobs` is a per-pump count; failed running workers receive cancellation; READY pixels remain only while leases exist.
- Acceptance: **27 focused async tests passed; 185 expanded Presentation/resource-budget tests passed**. Separate focused asset/decode/loader tests: 74 passed; nine-file Presentation/resource-priority run: 159 passed. See `records/PRESENTATION_P6B_3_1_ASYNC_ASSET_COORDINATOR_2026-12-06.md`.
- No threads, native codecs, filesystem, display/GPU/device/kernel/VM/hardware integration. Last-known-good frame wiring remains a later integration task.

## P6b.4 — Text shaping budget contract (ACCEPTED)

- Define `TextRun`, `GlyphRun`, glyph cluster/advance/offset and a `TextShaper` protocol.
- Preserve logical source text and expose script, language, direction and feature settings.
- Bound UTF-8 input bytes, Unicode scalar count, glyph count, fallback font candidates, output bytes and shaping work.
- Use deterministic fake shapers; no production font engine or raster font backend in this slice.
- Implemented `runtime/text_shaping.py`: `FontFaceRef` bound to approved `AssetManifest`; immutable `TextRun`, `ShapedGlyph`, `GlyphRun`, `ShapedText`; injected `TextShaper`; `TextShapeService` and bounded `TextShapeLimits`.
- `ShapedText` supports multiple contiguous font-selected GlyphRun segments so one logical string can use primary/fallback fonts. Segments partition the complete source string; glyph clusters use Unicode scalar half-open indices. Glyph order within a run may be visual (including RTL) while segments remain in logical order.
- Validates font media/license/version/hash, fallback chain, language/script/direction/features, glyph/run counts, source coverage, cluster mapping, output accounting and reported work units.
- Acceptance: **31 focused text-shaping tests passed; 216 expanded P6b/Presentation/resource-budget tests passed**. See `docs/TEXT_SHAPING_CONTRACT.md` and `records/PRESENTATION_P6B_4_TEXT_SHAPING_CONTRACT_2026-12-06.md`.
- No native font parser/shaper, paragraph bidi, grapheme segmenter, rasterizer, filesystem, display/GPU/device/kernel/VM/hardware integration.

## P6b.5 — Color management interface (ACCEPTED)

- Define validated color-space identifiers and a `ColorTransform` interface between asset source, renderer working space and output space.
- Define alpha/premultiplication order explicitly; avoid silently blending incompatible source spaces.
- Provide a deterministic CPU reference transform and tests for known transfer values/rounding.
- Do not claim ICC parsing, monitor calibration, HDR, GPU shader or physical display integration.
- Implemented `runtime/color_management.py`: explicit sRGB/linear-sRGB/Display-P3/linear-Display-P3 identifiers, immutable RGBA8 ColorBuffer, straight/linear-premultiplied alpha modes, injected ColorTransformer protocol, bounded ColorTransformService and deterministic D65 CPU reference.
- Defines exact transfer-decode → linear unpremultiply → XYZ primaries conversion → destination gamut clip → linear premultiply → transfer encode ordering; alpha remains unchanged. Defaults: 4,096 dimensions, 4,194,304 pixels, 16 MiB and 24 work units/pixel.
- Acceptance: **22 focused color-management tests passed; 238 expanded P6b/Presentation/resource-budget tests passed**. See `docs/COLOR_MANAGEMENT_CONTRACT.md`, `research/PRESENTATION_COLOR_PIPELINE_BOUNDARY_AUDIT_2026-12-06.md` and `records/PRESENTATION_P6B_5_COLOR_MANAGEMENT_INTERFACE_2026-12-06.md`.
- Existing `SoftwareRasterizer` is deliberately unchanged; its byte-domain premultiplication is not linear-light blending. P6b.6 must integrate pixel format/color-space metadata and blend path together.

## P6b.6 — Integration and acceptance

### P6b.6.0 — Integration boundary audit (ACCEPTED)

- Static audit in `research/PRESENTATION_P6B6_INTEGRATION_BOUNDARY_AUDIT_2026-12-06.md`.
- Confirmed missing exact `AssetRef` resolver, SceneFrame async asset bridge, raster image/glyph path, PixelSurface color metadata and supervisor resource lease handoff.

### P6b.6.1 — Exact asset resolution and async color preparation (ACCEPTED)

- `AssetRef.version` appended after the existing positional prefix; new producers populate it.
- `AssetCatalog.resolve_ref()` requires exact `(asset_id, version)` when version supplied; legacy versionless refs require a unique `(asset_id, content_hash)` match. Core and supplied optional metadata claims are checked.
- `PresentationAssetPreparer` creates per-node frame leases, runs only the cooperative async pump, converts READY unpremultiplied decoded RGBA8 to linear-sRGB/linear-premultiplied `ColorBuffer`, and preserves bounds/clip/opacity/z/alt-text on explicit fallback.
- Duplicate frame node IDs are rejected. Coordinator capacity admission is atomic with generation publication; `BACKPRESSURED` does not stale the previous admitted frame. Shared-job new-generation leases are attached before old-generation lease retirement.
- Frame limits: 128 asset commands and 16 MiB prepared RGBA bytes by default; unknown-dimension assets use the decoder's maximum output budget for preflight, with a second check on actual output.
- Acceptance: **25 focused pipeline tests; 267 unique expanded P6b/Presentation/resource-budget tests passed**. See `docs/PRESENTATION_PIPELINE_INTEGRATION_CONTRACT.md` and `records/PRESENTATION_P6B_6_1_ASSET_COLOR_PREPARATION_2026-12-06.md`.
- No Rasterizer/PixelSurface or PresentationSupervisor integration yet; PENDING, STALE and BACKPRESSURED frames must not replace last-known-good.

### P6b.6.2 — Linear-sRGB PixelSurface, image blit and blend migration (ACCEPTED)

- `PixelSurface` retains the legacy positional constructor prefix and appends explicit `linear-sRGB` / linear-premultiplied alpha metadata.
- Solid fill/background sRGB inputs are transfer-decoded before premultiplication; source-over blend operates in linear light.
- Added `RasterImageCommand`; it accepts only prepared linear-sRGB premultiplied `ColorBuffer` data, validates source rectangles and applies deterministic nearest-neighbor sampling, bounds, clip, opacity and stable z-order.
- `SoftwareRasterizer.render_scene(..., prepared_assets=...)` consumes prepared pixels without re-decoding or color-space guessing; absent prepared assets fail closed.
- Surface bytes now represent quantized linear-sRGB premultiplied RGBA8, not display-ready sRGB. Downstream output conversion remains required. No HDR/floating-point precision or filtered scaling claim.
- Acceptance: **216 selected pure/in-memory Presentation/P6b tests passed** across rasterizer, scene clipping, scene, Presentation, PresentationSupervisor, asset pipeline, assets, color management, resource priority, text shaping and async asset tests. `py_compile` and `git diff --check` passed.
- No filesystem/tmp_path/native codec/font/thread/GPU/display/driver/kernel/VM/hardware tests. See `records/PRESENTATION_P6B_6_2_LINEAR_SRGB_RASTERIZER_2026-12-06.md`.

### P6b.6.3 — Text/semantics and bounded glyph-mask provider (ACCEPTED)

- Preserve SceneNode semantics and TextRun/GlyphRun handoff through the compiled scene representation.
- Define a bounded injected glyph-mask provider; use fake deterministic masks only.
- No native font rasterizer or OS text service.
- Implemented `runtime/glyph_masks.py`: injected `GlyphMaskProvider`, immutable single-channel masks, exact font asset/version/hash + glyph ID request identity, positioned masks preserving advances and Unicode-scalar clusters, bounded glyph/dimension/aggregate pixel+byte accounting, explicit provider failure.
- `SceneNode` and compiled `DrawCommand` preserve `SemanticNode`, `ShapedText`, text color, font size and line-height metadata. `SoftwareRasterizer.render_scene(..., prepared_glyph_masks=...)` emits coverage-mask glyph commands and blends them in linear-sRGB with scene clip/opacity/z-order.
- Acceptance: **224 selected pure/in-memory Presentation/P6b tests passed** across glyph masks, text shaping, rasterizer, scene/clipping, Presentation/Supervisor, asset pipeline/assets, color, resource budget and async assets. `py_compile` and `git diff --check` passed.
- Provider is injected/trusted, not sandboxed; validation occurs after provider return. No native font parser/rasterizer, OS font service, bidi/paragraph layout, LCD/subpixel rendering or hardware tests. Semantic traversal/navigation remains separate work; frame lease handoff is covered by P6b.6.4.
- See `records/PRESENTATION_P6B_6_3_TEXT_GLYPH_MASKS_2026-12-06.md`.

### P6b.6.4 — PresentationSupervisor frame/resource lease handoff (ACCEPTED)

- `PresentationSupervisor` optionally owns a `PresentationAssetPreparer` and exposes prepared-frame submission/polling plus immutable active/pending prepared-frame views.
- Pending candidates cannot replace last-known-good. Only fully `READY` candidates can commit. `READY_WITH_FALLBACK` candidates are rejected, their diagnostics are retained on app state, and their candidate leases are released; actual fallback placeholder rendering is deferred.
- Candidate assets use isolated `application:scene:generation` lease scopes so preparing a replacement cannot trigger legacy shared-scene generation fencing and release active-frame resources.
- Candidate capacity backpressure (including partial admission) rejects the whole candidate and releases its partial leases; active and previous pending state remain intact.
- Coalescing releases only the superseded pending candidate. On promotion, publish the new active frame/resources first, then release the old active lease set.
- STATIC policy, app stall/failure and explicit close release candidate leases; active leases survive policy freeze and stall/failure until replacement or close. Fallback metadata is preserved in `AppPresentationState.asset_fallbacks`.
- `release_frame()` forgets frame-scoped generation slots after final release; asset-free scoped frames do not create unnecessary coordinator slots. Legacy unscoped `begin_frame()` generation fencing remains compatible.
- Acceptance: **234 selected pure/in-memory Presentation/P6b tests passed** across glyph/text/raster/scene/clipping/supervisor/asset pipeline/assets/color/resource budget/async. `py_compile` and `git diff --check` passed.
- No compositor/display/GPU fence/scanout guarantee, native codec/font, thread, kernel, VM or hardware integration. Asset fallback metadata is retained but not yet rasterized as placeholder surfaces.
- See `records/PRESENTATION_P6B_6_4_FRAME_RESOURCE_LEASE_HANDOFF_2026-12-06.md`.

### P6b.6.5 — Bounded integration acceptance (ACCEPTED)

- Added 1,200 sequential frame replacements (beyond the default 1,024 scene-slot ceiling), 1,000 candidate coalesces, running-candidate cancellation, cross-application shared-asset ownership, partial-admission atomic rollback and active prepared-asset → SoftwareRasterizer handoff.
- In steady state after commit: one active lease/job/scene slot, zero queued/inflight work, zero encoded reservation and 8 decoded bytes for the deterministic 2×1 fixture. During handoff no more than two leases/jobs/scopes. Application close returns all coordinator counters to zero.
- **239 selected pure/in-memory Presentation/P6b tests passed in 0.44s** across glyph/text/raster/scene/clipping/supervisor/asset pipeline/assets/color/resource budget/async. `py_compile` and `git diff --check` passed.
- Logical coordinator counters are not process RSS or native allocator measurements. Fake worker/decoder only; no concurrent-thread, native codec/font, display/GPU/driver/kernel/VM/hardware tests. Fallback diagnostics are retained but placeholder rendering remains deferred.
- W4.9 P6b CPU/in-memory integration is closed within these limits. See `records/PRESENTATION_P6B_6_5_BOUNDED_INTEGRATION_ACCEPTANCE_2026-12-06.md`.

## Cross-cutting invariants

- OS critical path remains highest priority; presentation continuity remains second; ordinary applications remain last.
- Preserve last-known-good frame/state under app stalls and asset failures.
- No unbounded queues, caches, decoded surfaces, font fallback loops or async task accumulation.
- No hidden decoder I/O, filesystem paths, network access, device handles or native driver calls.
- Every implementation slice updates this plan, `docs/PRESENTATION_SYSTEM_ARCHITECTURE.md`, `PROJECT_STATUS.md` and an acceptance record. Next global workstream: W4.10 Theme / Design System; see `plans/MAINSPACE_THEME_DESIGN_SYSTEM_PLAN.md` (A0 static boundary audit).
