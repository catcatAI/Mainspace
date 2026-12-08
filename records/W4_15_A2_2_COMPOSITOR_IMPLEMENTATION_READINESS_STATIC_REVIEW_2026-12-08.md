# W4.15-A2.2 — Compositor First-Slice Implementation-Readiness Static Review

**Date:** 2026-12-08  
**Result:** NOT IMPLEMENTATION-READY — A2.1 MULTI-WINDOW CONTRACT HAS UNRESOLVED ORDERING, COORDINATE AND FRESHNESS BINDINGS  
**Authorization:** static source/document review only; no Runtime/test implementation  
**Global order authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`

## 1. Scope and inspected sources

A2.2 reviewed the A2.1 contract against these current source/document boundaries:

- `runtime/shell_composition.py`: `ShellCompositionCoordinator._derive_candidate()`, `ShellDisplayComposition`, `ShellCompositionSnapshot`, `snapshot()`.
- `runtime/spatial_contracts.py`: `WindowProjection`, `LogicalRect`, `AppInstanceRef`, lifecycle/visibility/runtime enums.
- `runtime/interaction_scene.py` and `docs/INTERACTION_SCENE_OWNER_ARCHITECTURE.md`: trusted interaction stack ordering and explicit prohibition on using WindowManager tuple order as z-order.
- `docs/SHELL_COMPOSITION_TRANSACTION_CONTRACT_SCOPE.md`: semantic z-order policy revision and statement that numeric z-order values remain open.
- `runtime/scene.py`: `SceneGraph.compile()`, `DrawCommand`, `SceneFrame`.
- `runtime/rasterizer.py`: `Transform2D`, `RasterCommand`, `_pixel_bounds()`, `render_scene()`, `render()` and configured `RasterLimits`.
- `runtime/display_mapping.py`: `DisplayMappingDescriptor`, `DisplayMappingSnapshot`, provider state and locked `snapshot()` / `get_mapping()`.
- `runtime/presentation_supervisor.py`: `PresentationSupervisor.snapshot()`, `present_pending()`, submission and active-frame accessors.

No source or test files were modified. No tests, py_compile, display server, subprocess, VM, GPU, DRM/KMS, driver or physical device operations were performed. No commit/push/history operation was performed.

## 2. Confirmed findings

### A2.2-01 — Shell projection tuple order is NOT render order (BLOCKER)

`ShellCompositionCoordinator._derive_candidate()` at `runtime/shell_composition.py` sorts selected WindowRecords using:

`(item.ref.owner_id, item.ref.window_id, item.ref.generation)`

and emits that sorted sequence as `ShellDisplayComposition.projections`.

This is a deterministic identity order, not a z-order or trusted stack order. The existing `docs/INTERACTION_SCENE_OWNER_ARCHITECTURE.md` explicitly states that ShellCompositionCoordinator sorts projections by stable WindowRef identity and that this ordering is not z-order; WindowManager tuple order, active_window and SceneGraph.z_index are not substitutes for trusted global interaction ordering. `docs/SHELL_COMPOSITION_TRANSACTION_CONTRACT_SCOPE.md` says `composition_policy_revision` binds semantic z-order/modal/clip policy, but numeric z-order values remain open and the current WindowProjection schema has no stack-order token.

Therefore A2.1's statement that Shell projection tuple order is authoritative for inter-window rendering is contradicted by current source and existing architecture documentation. A compositor using that tuple order would be deterministic but could composite overlapping windows in the wrong visual order.

**Disposition:** do not implement multi-window composition until a trusted Shell-owned render-stack order is available. Do not reuse InteractionScene's interaction stack token as a rendering order without an explicit cross-owner contract; interaction target order and visual render order are separate responsibilities unless deliberately bound by a new owner contract.

### A2.2-02 — SceneFrame-to-window coordinate binding is underspecified (BLOCKER)

`SceneGraph.compile()` accumulates node bounds from the scene tree's root coordinate origin and emits those absolute-within-scene bounds in `DrawCommand`. `WindowProjection.geometry` separately supplies the window's logical display position and extent. There is no existing adapter in `SceneGraph`, `ShellCompositionCoordinator` or `SoftwareRasterizer.render_scene()` that combines a SceneFrame's scene-local coordinates with the projected window origin, clips the app scene to the projected window rectangle, and then applies DisplayMapping scale/rotation.

A2.1 says the layer transform is derived from mapping and projection geometry, but does not define the exact composition of scene-local coordinates, window origin, app-window clip and display transform. Applying only the display viewport transform would place a scene at the display origin rather than at its projected window position unless an additional translation is applied.

**Disposition:** A2.3 must specify one coordinate-space chain, including the app-scene origin, window translation, window-bounds clip, mapping viewport origin, safe-area clip and final raster transform. It must not infer scene dimensions from the WindowProjection unless an explicit fit/scale policy is specified; no implicit scaling-to-window is allowed.

### A2.2-03 — Owner freshness recheck cannot guarantee a race-free cross-owner commit (BLOCKER)

- `ShellCompositionCoordinator.snapshot()` and `DisplayMappingProvider.snapshot()` return immutable owner snapshots under their respective owner locks.
- `PresentationSupervisor.snapshot()` constructs a `PresentationSnapshot` without acquiring an owner lock. `present_pending()` and frame submission mutate its application state/generation without a shared snapshot/commit lock.
- Re-reading these three snapshots before publication is not an atomic multi-owner freshness barrier. Even if all three reads return matching generations, an owner can advance after its read and before Software Output LKG publication. The compositor publication lock cannot prevent an upstream owner mutation.
- There is no shared owner transaction lock, generation-validation reservation, read lease, or commit token spanning Shell, DisplayMapping and PresentationSupervisor.

**Disposition:** do not claim race-free `RECHECK → PUBLISH` across current owners. A first implementation must either (a) be explicitly constrained to a single-threaded serialized owner/coordinator execution context that also serializes all relevant upstream mutations, with that precondition enforced by the integration boundary, or (b) add a separately reviewed cross-owner validation/reservation protocol. Merely re-reading snapshots is insufficient. No owner locks should be acquired in an undocumented cross-owner lock order.

### A2.2-04 — Rasterizer affine capability is useful but does not close the integration contract

`Transform2D` supports finite invertible affine transforms. `Rasterizer._pixel_bounds()` transforms all four rectangle corners and uses floor/ceil bounds; raster drawing inverse-maps pixel centers. `RasterCommand.clip` is applied in raster-space axis-aligned coordinates. This is a usable primitive for a future tested transform adapter.

However, `render_scene()` converts `DrawCommand` to `RasterCommand` without applying DisplayMapping transform, and the source scene/window coordinate chain remains unspecified as described in A2.2-02. A2.1's rotation formulas are mathematically expressible as affine transforms, but the current integration is not yet fully defined or validated by source semantics.

**Disposition:** retain the explicit four-rotation/rational-scale algorithm as a candidate; A2.3 must specify matrix composition order and coordinate spaces, then a later implementation test must verify all four corners, pixel-center coverage, clip behavior, fractional scales and edge rounding against the actual Rasterizer.

### A2.2-05 — Working-space PixelSurface and resource caps are source-backed

The inspected Rasterizer enforces the `RasterLimits` instance supplied to it, validates `PixelSurface` payload length and metadata, and produces linear-sRGB premultiplied RGBA8. The A2.1 decision to keep first-slice output in this working representation and reuse actual RasterLimits is consistent with source.

This does not establish monitor output, display encoding or backend completion.

## 3. Readiness decision

**Decision: NOT READY for the A2.1 multi-window first-slice implementation.**

The blockers are not cosmetic:

1. Inter-window visual stacking has no trusted source. The tuple order is provably an identity sort, not z-order.
2. The scene-local → window-logical → display-logical → raster coordinate chain is not fully specified.
3. Current owner APIs cannot provide a race-free cross-owner freshness barrier before publication.

Consequently A2.2 does not issue a Runtime/test allowlist. No `runtime/compositor.py`, Rasterizer adapter, or test file is authorized by this review. In particular, do not work around the blockers by alphabetically layering windows, borrowing interaction stack order, assuming SceneFrame bounds are display-global, or treating snapshot re-reads as atomic.

## 4. Recommended next slice — W4.15-A2.3 (documentation-only first-slice scope correction)

Revise the first-slice contract to one application window per transaction, or alternatively defer implementation until a trusted multi-window render-stack contract is added. The recommended narrow first slice is one-window-only because it can validate the raster pipeline without inventing a global z-order:

1. Exactly one eligible `WindowProjection` and one matching active `AppPresentationState`/SceneFrame per transaction. Reject a display composition containing more than one eligible visible running window rather than selecting one by identity sort.
2. Define scene-local coordinates as relative to the projected app window's logical origin, translate by `WindowProjection.geometry.(x,y)`, clip to the exact projected window rectangle, then apply viewport-origin subtraction, rational scale and rotation exactly once. Explicitly state whether a SceneFrame must fit within the window bounds; do not silently scale it to fit.
3. Keep the AppInstanceRef-to-frame limitation explicit; one-window restriction avoids duplicate application-ID ambiguity but does not prove instance generation identity.
4. Choose and enforce a freshness model: either a coordinator execution context that serializes PresentationSupervisor, Shell and DisplayMapping mutations during capture-to-publish, or a new owner reservation/validation protocol. Do not describe plain re-reads as atomic.
5. Retain working-space-only PixelSurface, solid rectangles only, no system/recovery layer, no asset/glyph, no backend, no physical display and no multi-display.
6. Re-evaluate whether a one-window software raster output is a meaningful, testable implementation milestone; if not, stop and plan the required trusted Shell render-stack and owner-freshness contracts first.

### Proposed A2.3 documentation allowlist

- `docs/COMPOSITOR_INTEGRATION_CONTRACT.md`
- `records/W4_15_A2_3_COMPOSITOR_FIRST_SLICE_SCOPE_CORRECTION_2026-12-08.md` (new evidence/decision record)
- `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`
- `PROJECT_STATUS.md`
- `records/README.md`

No Runtime/test changes are proposed for A2.3. A new static readiness review and explicit implementation authorization are required after the corrected contract.

## 5. Test inventory (not an execution authorization)

Potential future focused regression sources:

- `tests/test_shell_composition.py`
- `tests/test_interaction_scene.py`
- `tests/test_scene.py`
- `tests/test_rasterizer.py`
- `tests/test_display_mapping.py`
- `tests/test_presentation_supervisor.py`
- a new dedicated `tests/test_compositor.py`

No tests were run in A2.2. This list is not a test allowlist.

## 6. Phase closure classification

- **Confirmed defects:** none newly established inside the existing bounded owners.
- **Confirmed integration blockers:** A2.2-01 (no trusted render stack), A2.2-02 (coordinate-space binding incomplete), A2.2-03 (no race-free owner freshness barrier).
- **Confirmed usable primitives:** affine Rasterizer transform/clipping, immutable Shell/DisplayMapping snapshots, PixelSurface working format and existing RasterLimits.
- **Unverified assumptions:** whether one-window-only provides sufficient value; whether a serialized coordinator execution context can be introduced without changing owner semantics; exact intended SceneFrame/window size relationship.
- **Accepted limitations:** no multi-window visual stacking, no exact AppInstanceRef-to-frame identity, no system/recovery pixels, no assets/glyphs, no display encoding, no backend/physical display, no multi-display, no persistence/crash recovery.

No implementation, tests, hardware, commit, push or history operation was performed.
