# W4.15-A2.3 — Compositor First-Slice Scope Correction

**Date:** 2026-12-08
**Result:** SINGLE-WINDOW CONTRACT DEFINED; IMPLEMENTATION BLOCKED BY CROSS-OWNER FRESHNESS
**Authorization:** documentation-only correction; no Runtime/test implementation
**Global order authority:** plans/MAINSPACE_MASTER_EXECUTION_PLAN.md

## 1. Scope and inspected evidence

A2.3 reconciled the compositor first-slice scope against:
- runtime/shell_composition.py: ShellCompositionCoordinator._derive_candidate() sorts projections by (owner_id, window_id, generation).
- runtime/spatial_contracts.py: WindowProjection binds typed AppInstanceRef, logical geometry, lifecycle, visibility, app runtime state and composition eligibility; eligibility is not a visual stack token.
- docs/INTERACTION_SCENE_OWNER_ARCHITECTURE.md: WindowManager tuple order, active_window and SceneGraph.z_index do not decide trusted interaction stack ties; InteractionScene order is separate and not automatically render order.
- docs/SHELL_COMPOSITION_TRANSACTION_CONTRACT_SCOPE.md: semantic z-order/modal/clip policy is revision-bound, but numeric z-order values remain open.
- runtime/scene.py: SceneFrame contains scene ID, generation and command tuple but no declared scene extent or app-window identity.
- runtime/rasterizer.py: Transform2D, raster-space RasterCommand.clip, four-corner transformed bounds, floor/ceil candidate bounds, inverse-mapped pixel-center coverage, stable (z_index, original tuple position) ordering, bounded RasterLimits and immutable working-space PixelSurface.
- runtime/display_mapping.py: exact mapping identity, logical viewport/safe area, rational scale and quarter-turn rotation.
- runtime/presentation_supervisor.py: PresentationSnapshot is keyed by application ID; active prepared assets are separate; mutation/snapshot APIs do not provide a shared lock or reservation.

No source or test files were modified. No tests, py_compile, display server, subprocess, VM, GPU, DRM/KMS, driver or physical device operations were performed. No commit/push/history operation was performed.

## 2. Scope decision: exactly one eligible app window

A2.1's multi-window ordering premise is invalid: ShellCompositionCoordinator emits projections in stable WindowRef identity order, not visual stack order. InteractionScene's trusted interaction stack is a separate policy and cannot be silently reused as render order.

The first compositor candidate therefore admits exactly one eligible projection per transaction. Eligibility is fixed as:
- composition_eligible=True
- visibility=VISIBLE
- app_runtime_state=RUNNING
- lifecycle=READY

Zero eligible projections is unavailable. More than one eligible projection is rejected as REJECTED_MULTI_WINDOW. The compositor must not choose by tuple position, ID, active-window state or interaction stack order. Ineligible projections may be excluded only by explicit typed state.

This avoids inter-window stacking assumptions while retaining a meaningful vertical milestone: deterministic one-window placement, mapping transform, clipping, CPU rasterization and LKG failure preservation.

## 3. Coordinate and size contract

The contract defines:
1. Scene-local (sx,sy) has origin (0,0).
2. Add projected window logical origin: (X,Y)=(wx+sx, wy+sy).
3. Subtract exact mapping viewport origin and apply rational scale.
4. Apply exact clockwise rotation 0/90/180/270 once.
5. Transform all four corners of window, safe area, command bounds and clips; use floor minima / ceil maxima.
6. Intersect raster-space clips with window bounds, mapping safe area and output target.
7. Retain Rasterizer pixel-center inverse-map coverage.

SceneFrame has no scene width/height. The contract therefore requires a trusted explicit scene extent in the immutable input envelope, origin (0,0), dimensions exactly equal to projected window geometry. It is not inferred from command union. All command geometry/clips must remain inside that extent. No fit/stretch/letterbox/implicit scale is permitted. Empty frames are valid only with explicit extent.

Existing Rasterizer has affine/clipping primitives, but render_scene() does not apply this complete chain. A future implementation requires a dedicated adapter/equivalent RasterCommand generation and tests.

## 4. Cross-owner freshness: still a hard blocker

Single-window scope does not solve freshness:
- WindowManager source state can advance independently of a captured Shell projection.
- ShellCompositionCoordinator protects its own snapshot/commit/policy operations with its own lock.
- DisplayMappingProvider protects its own snapshot/publication/invalidation with its own lock.
- PresentationSupervisor snapshot and state mutations do not share a lock/reservation.
- Re-reading all snapshots before publication cannot prevent an owner changing immediately after its read.
- The compositor publication lock protects only its own LKG pointer.

A future protocol must provide an enforceable gate across all relevant mutation paths in WindowManager, Shell composition/policy, DisplayMapping and PresentationSupervisor. Acquire before capture and hold through output publication/discard; all writers participate; define lock ordering, bounded acquisition/backpressure, exception release and concurrency tests. A caller promise, isolated mutex or repeated snapshot reads is insufficient.

A weaker best-effort snapshot artifact is a separate product/contract decision and must not be labelled current Software Output LKG or race-free presentation.

## 5. Exact document changes

- docs/COMPOSITOR_INTEGRATION_CONTRACT.md: single-window admission; explicit scene extent/no-scale-to-fit; complete coordinate and clipping chain; cross-owner freshness hard gate; no Runtime/test allowlist.
- plans/MAINSPACE_MASTER_EXECUTION_PLAN.md: advanced sole NEXT to A2.4 documentation/static design of cross-owner freshness/serialization.
- PROJECT_STATUS.md: updated current NEXT snapshot and W4.15 state.
- records/README.md: indexed this decision record.

## 6. Phase closure classification

- **Confirmed integration blockers:** no trusted multi-window render stack; no SceneFrame extent field/owner contract; no shared cross-owner freshness barrier.
- **Confirmed usable primitives:** one-window projection identity/geometry; exact DisplayMapping viewport/safe area/scale/rotation; Rasterizer affine transform, raster-space clip, pixel-center coverage, deterministic internal command order, RasterLimits and PixelSurface.
- **Unverified assumptions:** which trusted app-frame producer can supply scene extent; whether a shared gate can be introduced across all relevant mutation entrypoints without violating owner boundaries; whether a future gate can be bounded without deadlock/starvation.
- **Accepted limitations:** exactly one eligible app window; no exact AppInstanceRef-to-frame binding; no system/recovery pixel layers; no assets/glyphs; no multi-window visual order; no display encoding/backend/multi-display/persistence/physical hardware.
- **No confirmed defect in the bounded Rasterizer primitive was established.** Remaining work is an integration/ownership protocol, not a Rasterizer rewrite.

## 7. Next step and authorization boundary

**W4.15-A2.4 — cross-owner compositor freshness/serialization protocol design** is the sole proposed next step. It is documentation/static owner review only. It must inventory all relevant mutators, define gate owner and lock order, prove writer participation, specify bounded failure behavior and derive concurrency/deadlock/exception-release tests.

No Runtime/test allowlist is issued. A2.4 requires a fresh implementation-readiness review and separate explicit implementation authorization. No tests, py_compile, hardware operations, commits, pushes or history operations were performed.
