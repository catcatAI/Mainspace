# Presentation P6b.6.4 — Frame/resource lease handoff

**Status:** ACCEPTED — deterministic CPU/in-memory lifecycle model only  
**Date:** 2026-12-06

## Delivered

- `PresentationSupervisor` accepts an optional `PresentationAssetPreparer` and exposes `submit_prepared_frame()`, `poll_prepared_frames()`, `active_prepared_frame()` and `pending_prepared_frame()`.
- A candidate frame is prepared under an isolated lease scope (`application:scene:generation`). This is essential: the legacy shared scene-generation slot fences/releases older generations on admission, which would otherwise invalidate resources belonging to the currently visible last-known-good frame. The optional `lease_scope_id` preserves legacy `begin_frame()` behavior for existing callers while allowing supervisor-managed frame scopes to coexist.
- Pending candidates cannot be promoted. Only fully `READY` candidates can replace the active frame. `READY_WITH_FALLBACK` is treated as failed preparation: preserve last-known-good, retain diagnostics, release candidate leases.
- Candidate admission backpressure (including partial asset admission) is fail-closed: admitted partial candidate leases are released, the prior pending candidate is restored, and the active frame remains untouched.
- Coalescing releases only the superseded pending candidate after the new candidate has been admitted. Active-frame leases remain pinned until a replacement is committed.
- Promotion publishes the new `AppPresentationState` and active prepared-resource reference before releasing the old active frame's leases.
- Asset fallback records are retained in `AppPresentationState.asset_fallbacks`; they are not silently discarded. A failed candidate never replaces last-known-good; candidate leases are released. This is diagnostic metadata, not yet a rendered placeholder surface.
- STATIC policy and app failure/stall discard pending candidate leases while retaining active-frame leases. `close_application()` explicitly releases pending and active frame resources.
- Frame-scoped scene-generation slots are explicitly forgotten after final release; asset-free scoped candidates do not allocate a coordinator generation slot.
- Existing direct `submit_frame()` API remains available and discards any superseded pending prepared candidate safely.

## Acceptance

Explicit pure/in-memory command:

`pytest -q tests/test_glyph_masks.py tests/test_text_shaping.py tests/test_rasterizer.py tests/test_scene.py tests/test_scene_clipping.py tests/test_presentation.py tests/test_presentation_supervisor.py tests/test_presentation_asset_pipeline.py tests/test_assets.py tests/test_color_management.py tests/test_resource_priority.py tests/test_asset_async.py`

**234 passed in 0.31s.** `py_compile` for touched runtime modules and `git diff --check` passed.

## Limits / non-claims

- This is an in-process lifecycle/ownership model, not a compositor, display server, frame scheduler, GPU fence, scanout guarantee or physical-display continuity guarantee.
- `active_prepared_frame()` exposes immutable prepared asset buffers for a later renderer handoff; this slice does not invoke the rasterizer or present pixels to a display.
- `asset_fallbacks` preserves failure descriptions and semantic bounds, but actual fallback placeholder rendering is not implemented here.
- No native codec/font engine, thread, GPU, display, driver, kernel, VM/Guest or hardware tests were run.
- Resource leases are managed for decoded assets. Glyph masks are currently prepared immutable CPU data without an independent external resource lease.

## Next

**P6b.6.5 — Bounded integration acceptance:** consolidate state-transition/failure/resource accounting tests, ensure no candidate/active lease or scene-generation slot leaks across replacement, cancellation, policy freeze, fallback, close and repeated generations. Keep all validation pure/in-memory.
