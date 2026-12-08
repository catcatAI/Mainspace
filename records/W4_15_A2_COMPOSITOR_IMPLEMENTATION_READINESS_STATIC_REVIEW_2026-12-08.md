# W4.15-A2 — Compositor In-Memory Integration Implementation-Readiness Static Review

**Date:** 2026-12-08  
**Result:** REVIEW COMPLETE — NOT IMPLEMENTATION-READY UNDER A1 AS WRITTEN  
**Authorization:** documentation/source review only; no Runtime/test implementation  
**Global order authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`

## 1. Scope and evidence inspected

A2 checked the A1 contract against the current implementations and owner APIs. Inspected:

- `runtime/scene.py` — `SceneGraph`, `DrawCommand`, `SceneFrame`.
- `runtime/rasterizer.py` — `RasterLimits`, `PixelSurface`, `SoftwareRasterizer.render_scene()` / `render()`.
- `runtime/display_mapping.py` — `DisplayMappingSnapshot`, `DisplayMappingDescriptor`, `DisplayMappingProvider`.
- `runtime/shell_composition.py` and `runtime/spatial_contracts.py` — `ShellCompositionSnapshot`, `ShellDisplayComposition`, `WindowProjection`.
- `runtime/presentation_supervisor.py` — `PresentationSnapshot`, `AppPresentationState`, `present_pending()`, `active_prepared_frame()` and `pending_prepared_frame()`.
- `runtime/interaction_scene.py` — `InteractionSceneOwner` snapshot and display-scoped snapshot APIs.
- `runtime/color_management.py` — `ColorBuffer`, `ColorTransformService`, `CPUColorTransformer`.
- `runtime/display.py` — legacy `Surface` / `DisplayBroker`.
- `runtime/frame_scheduler.py` — independent pure-software frame scheduler.
- Existing focused test names in Scene, Rasterizer, PresentationSupervisor, ShellComposition, DisplayMapping, DisplayBroker and frame scheduler suites.

No source or test files were modified. No tests, py_compile, display server, subprocess, VM, GPU, DRM/KMS, driver, or physical device operations were performed. No commit/push/history operation was performed.

## 2. Confirmed implementation facts

### 2.1 Scene and rasterization

- `SceneFrame` is immutable and carries `scene_id`, scene-local `generation`, and `DrawCommand` tuple. It does **not** itself carry a scene owner ID/generation, source revision, `DisplayMappingRef`, target display, or transaction binding.
- `SceneGraph.compile()` creates deterministic draw commands with geometry, z-index, opacity, clipping and semantic/text/asset metadata. It does not consume `WindowProjection` or produce a multi-window/system-shell composition.
- `SoftwareRasterizer.render_scene(width, height, frame, ...)` consumes one `SceneFrame`, dimensions and optional prepared asset/glyph maps. It returns immutable `PixelSurface` bytes. The rasterizer enforces finite dimensions, pixel/byte/working-memory/command/operation caps.
- `PixelSurface` is fixed to linear-sRGB, linear-light premultiplied RGBA8. This is a working-space output, not a display-encoded output contract.
- `render_scene()` does not accept a `DisplayMappingSnapshot` or apply its rational scale/rotation/safe-area transform. The generic `RasterCommand` supports `Transform2D`, but `render_scene()` currently maps `DrawCommand` to raster commands without a mapping transform.
- Asset-backed commands require separately prepared assets; shaped text requires prepared glyph masks. Missing resources fail explicitly. The rasterizer does not own or release the associated leases.

### 2.2 Shell and window composition

- `WindowProjection` is a typed immutable WindowManager-to-Shell projection. It includes window/app/workspace identity, logical geometry, lifecycle, visibility, source revision and eligibility. Its source explicitly says it is **not** a compositor command.
- `ShellDisplayComposition` binds a `DisplayMappingRef`, mapping owner generation/revision, WindowManager owner/generation/source revision, catalog/policy revisions and a tuple of projections.
- `ShellCompositionSnapshot` carries composition revision, latest transaction, per-display compositions and focus scope. It does not carry a compiled system/app `SceneFrame`, a system surface geometry catalog, canonical numeric z-order, or pixel-ready layers.
- There is no current adapter that converts accepted Shell projections plus application frames into a canonical ordered set of transformed/clipped SceneFrames or draw commands. In particular, the app identity in `WindowProjection` is a typed `AppInstanceRef`, while `AppPresentationState` is keyed by a string `application_id`; a trusted binding rule is not present in this path.

### 2.3 PresentationSupervisor and prepared assets

- `PresentationSupervisor` owns per-application semantic candidate/active frames, semantic LKG, system status/fallback values and prepared asset leases.
- `present_pending()` promotes pending semantic frames to `last_known_good` and transfers prepared leases to active ownership before any compositor rasterization or output publication exists. This is an intentional owner boundary, but it means A1 cannot assume that a future raster failure atomically rolls back semantic promotion.
- `PresentationSnapshot` exposes active semantic frames and shell/fallback state, but not the prepared lease objects. `active_prepared_frame(application_id)` is a separate accessor. A2 found no atomic snapshot-plus-lease handoff API that would let a compositor safely capture the snapshot and its exact lease set as one immutable read.
- `SystemShellSurface` contains visibility/message/presentation mode, not geometry or a SceneFrame. `SystemFallbackSurface` has bounds/message but is not itself a pixel layer.

### 2.4 Display mapping, color and legacy display

- `DisplayMappingSnapshot` provides exact mapping identity, owner generation/revision, logical viewport/safe area, rational scale, rotation and availability. It does not provide raster pixel dimensions or a buffer allocation descriptor.
- `ColorTransformService` exists and supports CPU color transforms, but the compositor path has not defined how its `ColorBuffer`/transform result is bound to the rasterizer's `PixelSurface`, nor a frozen output encoding/transfer-function contract.
- Legacy `DisplayBroker.composite()` returns Surface metadata, not composited pixels. `Surface` is mutable; frame timestamps use wall-clock time; frame/timing histories are not the canonical bounded OutputBuffer/fence lifecycle in A1. Its direct-scanout flag is a software field only. It must not be extended or cited as a canonical compositor/backend implementation.
- `FrameDeadlineScheduler` is a separate deterministic queue model. It is not currently bound to compositor transactions, output-buffer reservations or backend completion.

## 3. A1-to-source reconciliation: confirmed gaps and contradictions

| ID | Finding | Classification | Consequence |
|---|---|---|---|
| A2-01 | A1 requires exact owner/revision binding on each SceneFrame, but `SceneFrame` only exposes scene ID/generation | CONFIRMED CONTRACT/SOURCE GAP | The transaction needs an explicit immutable source-binding envelope; scene generation cannot stand in for owner generation or Shell revision |
| A2-02 | Shell projections are not pixel layers and no trusted projection-to-layer adapter exists | CONFIRMED INTEGRATION GAP | A1 COMPOSE stage is not implementable from current Shell snapshot alone |
| A2-03 | System shell/fallback values have no geometry/SceneFrame projection or canonical surface catalog in this path | CONFIRMED INTEGRATION GAP | System-over-app ordering and recovery overlays cannot be truthfully rendered yet |
| A2-04 | Presentation snapshot and prepared asset leases are retrieved through separate APIs | CONFIRMED SNAPSHOT/HANDOFF GAP | A compositor cannot claim an atomic exact snapshot/lease capture; lease lifetime cannot be safely inferred from snapshot generation |
| A2-05 | `present_pending()` advances semantic LKG before rasterization | CONFIRMED OWNER SEMANTICS | Semantic LKG and raster LKG must remain explicitly independent; no rollback assumption is valid |
| A2-06 | DisplayMapping has logical geometry but no raster target size/stride; rasterizer does not apply mapping transforms | CONFIRMED MAPPING/RASTER GAP | A1's logical-to-raster chain needs an explicit transform and target descriptor before a meaningful end-to-end test |
| A2-07 | Rasterizer output is linear-sRGB premultiplied RGBA8; output encoding conversion is not bound to PixelSurface publication | CONFIRMED COLOR GAP | A software OutputFrame can preserve working-space metadata, but cannot claim monitor-ready sRGB/HDR/wide-gamut output |
| A2-08 | Legacy DisplayBroker is metadata-only and its lifecycle is not A1's output buffer/fence model | CONFIRMED MATURITY/BOUNDARY RISK | Do not reuse its `composite()` or direct-scanout state as proof of compositor output/completion |
| A2-09 | Accessibility/InteractionScene snapshots are not currently captured as a presentation transaction input | COVERAGE / CROSS-OWNER GAP | A1 must define whether they are consistency guards in the first slice or a separately gated follow-up; pixels remain non-canonical |
| A2-10 | Existing raster limits provide useful source values, but A1's total layer/transaction/buffer/receipt/in-flight caps have no derived owner yet | CONFIRMED RESOURCE DESIGN GAP | New caps must be local, finite and independently tested; do not infer them from unrelated queues |

## 4. Readiness decision

**Decision: NOT READY for an implementation slice that claims the A1 compositor integration contract.** The rasterizer itself is reusable, and a small pure-memory output owner is technically possible. However, adding only `runtime/compositor.py` around one `SceneFrame` would test a raster-output wrapper, not the promised Shell/window/system-surface compositor integration. Adding a mock backend at this point would risk freezing incorrect assumptions about Shell layers, asset lease handoff, coordinate transforms and output color.

Accordingly, A2 does **not** authorize or recommend a Runtime/test allowlist. In particular, none of the following files is authorized for modification by this review:

- `runtime/scene.py`
- `runtime/rasterizer.py`
- `runtime/presentation_supervisor.py`
- `runtime/shell_composition.py`
- `runtime/display_mapping.py`
- `runtime/display.py`
- any tests

This is not a finding that those existing owners are defective. Most findings are missing cross-owner integration contracts; the bounded owners remain valid within their existing scopes.

## 5. Recommended next slice — W4.15-A2.1 (documentation-only contract reconciliation)

Before implementation, revise A1 into a source-backed first-slice contract and separate deferred integration requirements. The next review should resolve, in order:

1. **Canonical layer input:** define a typed, immutable projection from one accepted `ShellDisplayComposition` / `WindowProjection` plus the matching active `AppPresentationState` into an app layer. Specify the exact trusted `AppInstanceRef` ↔ presentation application identity binding and reject ambiguous/missing mappings.
2. **System layer:** decide whether the first slice has an explicitly typed system shell/fallback SceneFrame with caller-supplied trusted geometry, or whether a system surface catalog owner is a prerequisite. Do not invent SystemRail/Tray geometry or numeric z-order.
3. **Asset capture:** choose either a narrowly documented first slice that excludes asset-backed frames, or design an atomic PresentationSupervisor snapshot/lease capture handoff. Separate lease retirement from backend buffer retirement.
4. **Mapping transform:** specify target raster dimensions and a deterministic logical-to-raster transform using the exact DisplayMappingSnapshot; define clipping, scale and rotation exactly once. Do not infer physical DPI.
5. **Color scope:** first slice may publish only working-space `PixelSurface` with explicit linear-sRGB/premultiplied metadata. Any monitor/output encoding conversion is a separate explicit stage and must not be implied.
6. **Transaction scope:** begin with one display and a finite layer count; define exact Shell, mapping and frame freshness checks, software Output LKG and bounded immutable buffer retention. Keep backend submission/completion and physical presentation out of the first slice unless a separate mock contract is fully specified.
7. **Accessibility/interaction binding:** state the exact same-revision invariant or explicitly defer it with a clear non-claim; do not derive semantic truth from pixels.

### Proposed A2.1 documentation allowlist

- `docs/COMPOSITOR_INTEGRATION_CONTRACT.md`
- `records/W4_15_A2_COMPOSITOR_IMPLEMENTATION_READINESS_STATIC_REVIEW_2026-12-08.md` (this record, only if later correction is necessary)
- `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`
- `PROJECT_STATUS.md`
- `records/README.md`

No Runtime/test files are proposed for A2.1. Once the revised contract is source-backed, a **new** readiness decision must name the exact implementation/test allowlist and selected tests before any code change.

## 6. Test inventory (not an execution authorization)

Existing focused suites inspected as potential later regression sources:

- `tests/test_scene.py`
- `tests/test_rasterizer.py`
- `tests/test_presentation.py`
- `tests/test_presentation_supervisor.py`
- `tests/test_shell_composition.py`
- `tests/test_display_mapping.py`
- `tests/test_display.py`
- `tests/test_display_frame.py`

A future first-slice suite should preferably add one dedicated `tests/test_compositor.py`, then select only directly relevant existing owner tests. No tests were run in A2; this list is not a test allowlist.

## 7. Phase closure classification

- **Confirmed defects:** none newly established in the existing bounded owners.
- **Confirmed integration gaps:** A2-01 through A2-08.
- **Coverage / cross-owner gaps:** A2-09 and A2-10.
- **Unverified assumptions:** feasibility of a trusted Shell-to-layer projection without a new system-surface catalog; whether an atomic prepared-asset capture seam can be added without changing PresentationSupervisor semantics; exact mapping transform and output-color stage.
- **Accepted limitations:** current SceneGraph, Rasterizer, PresentationSupervisor, ShellComposition, DisplayMappingProvider, ColorTransformService and legacy DisplayBroker retain their existing bounded scopes; no physical display/backend capability is claimed.

No implementation, tests, hardware, commit, push or history operation was performed.
