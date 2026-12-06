# Mainspace Presentation P6b — Scene clipping, assets, text and color

**Workstream:** W4.9 / P6b  
**Status:** P6b.0–P6b.5 ACCEPTED; NEXT P6b.6 bounded integration
**Safety:** CPU-only reference implementation; fake/in-memory providers; no display/GPU/device/kernel/hardware access.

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
- Acceptance: **79 selected pure/in-memory Presentation tests passed** across `test_scene_clipping.py`, `test_scene.py`, `test_rasterizer.py`, `test_assets.py`, `test_presentation.py` and `test_presentation_supervisor.py`. No tmp_path/filesystem/device tests. See `records/W4_9_P6B_1_INHERITED_SCENE_CLIPPING_2026-12-06.md`.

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

## P6b.6 — Integration and acceptance (NEXT)

- Integrate scene clipping, decoded asset surfaces, explicit fallback, text glyph runs and color transforms under shared resource budgets.
- Keep render work bounded by surface bytes, command count, decoded pixels, text shaping work and async in-flight limits.
- Failure in a noncritical asset must not clear the OS-owned last-known-good frame; fallback/diagnostic state remains explicit.
- Run selected pure/in-memory tests only. No `tmp_path` broad suites, no display device/GPU/driver/kernel/VM/hardware tests.

## Cross-cutting invariants

- OS critical path remains highest priority; presentation continuity remains second; ordinary applications remain last.
- Preserve last-known-good frame/state under app stalls and asset failures.
- No unbounded queues, caches, decoded surfaces, font fallback loops or async task accumulation.
- No hidden decoder I/O, filesystem paths, network access, device handles or native driver calls.
- Every implementation slice updates this plan, `docs/PRESENTATION_SYSTEM_ARCHITECTURE.md`, `PROJECT_STATUS.md` and an acceptance record.
