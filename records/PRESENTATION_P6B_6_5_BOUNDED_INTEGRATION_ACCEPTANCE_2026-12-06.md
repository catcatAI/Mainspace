# Presentation P6b.6.5 — Bounded integration acceptance

**Status:** ACCEPTED — CPU-only deterministic in-memory reference  
**Date:** 2026-12-06

## Scope

Close the P6b.6 integration chain across SceneGraph/DrawCommand, bounded asset decode and async leases, color preparation, glyph masks, SoftwareRasterizer and PresentationSupervisor. This acceptance checks ownership, state transitions and explicit coordinator accounting. It does not claim process RSS, native allocator, concurrent-thread or physical device behavior.

## Added integration coverage

- 1,200 sequential asset-backed frame generations, exceeding the default 1,024 scene-generation registry capacity if retired slots were leaked. At each committed generation: exactly one active lease, one retained coalesced job, one scene slot, no queued/inflight jobs, zero encoded reservation and exactly 8 decoded bytes for the deterministic 2×1 fixture. During handoff, active + candidate never exceeded two leases/two scene slots. Closing the app returned every coordinator counter to zero.
- 1,000 candidate coalesces while retaining one last-known-good frame. Only active + newest candidate leases/scopes/jobs remained; the final candidate committed and close returned all counters to zero.
- Superseded running candidate cancellation: final lease release cancelled only the obsolete worker task; active asset/job stayed alive; newest candidate committed.
- Cross-application shared AssetKey: two applications owned two independent leases and generation scopes while sharing one retained job. Closing either application did not invalidate the other's prepared frame.
- Partial candidate admission rollback: a candidate that temporarily acquired a shared active-asset lease and then hit capacity backpressure released its partial lease atomically; active frame and its only lease remained intact.
- Rasterizer handoff: the immutable active prepared asset mapping from PresentationSupervisor was consumed by `SoftwareRasterizer.render_scene(prepared_assets=...)`; output dimensions, byte length and representative color-channel ordering were checked.
- Existing selected tests additionally cover pending, stale, permanent preparation failure, async worker failure, STATIC policy, app stall/failure, close, asset-free replacement, explicit fallback diagnostics and legacy plain-frame submission.

## Acceptance command

```bash
pytest -q tests/test_glyph_masks.py tests/test_text_shaping.py tests/test_rasterizer.py tests/test_scene.py tests/test_scene_clipping.py tests/test_presentation.py tests/test_presentation_supervisor.py tests/test_presentation_asset_pipeline.py tests/test_assets.py tests/test_color_management.py tests/test_resource_priority.py tests/test_asset_async.py
```

**239 passed in 0.44s.**

Also passed:
- `python3 -m py_compile runtime/presentation_supervisor.py runtime/presentation_asset_pipeline.py runtime/asset_async.py runtime/rasterizer.py runtime/scene.py runtime/glyph_masks.py`
- `git diff --check`

## Resource accounting result

| Lifecycle point | Leases | Retained jobs | Scene slots | Queued / inflight | Reservations |
|---|---:|---:|---:|---:|---:|
| Active frame steady state | 1 | 1 | 1 | 0 / 0 | 0 encoded / 8 decoded bytes |
| Candidate handoff peak | ≤2 | ≤2 | ≤2 | bounded by fixture | bounded by coordinator limits |
| After replacement commit | 1 | 1 | 1 | 0 / 0 | 0 encoded / 8 decoded bytes |
| After application close | 0 | 0 | 0 | 0 / 0 | 0 / 0 bytes |

The 1,200-generation and 1,000-coalesce tests establish these bounds for the deterministic in-memory workload; they are not a general proof for arbitrary worker implementations or concurrent execution.

## Limits / non-claims

- Fake worker and fake decoder only; 2×1 RGBA fixture. No native codec/font, thread/concurrency, GPU, display, driver, kernel, VM/Guest or hardware execution.
- Coordinator counters prove logical reservations and retained references in this model, not actual Python process RSS, allocator fragmentation or native provider allocations.
- No real compositor, window manager, frame deadline scheduler, GPU fence, scanout or physical monitor continuity guarantee.
- Fallback diagnostics are retained, but actual placeholder surface rendering remains deferred.
- Glyph masks are immutable CPU data and do not yet use the decoded-asset lease coordinator.

## Closure and next work

P6b.6.5 is ACCEPTED. W4.9 P6b CPU/in-memory integration is closed within the stated boundaries. The single next work package is **W4.10-A0 — Theme / Design System static boundary audit**. W4.10a shell design and W4.17 art production remain downstream; do not start formal asset production or WindowManager runtime in this slice.
