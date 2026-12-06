# W4.9-P6b.3.1 — Deterministic asynchronous asset coordinator

**Date:** 2026-12-06  
**Status:** ACCEPTED — deterministic cooperative reference; fake worker only  
**Previous:** P6b.3.0 async asset lifecycle/fallback contract  
**Next:** P6b.5 color management interface

## Implemented

Added `runtime/asset_async.py::AssetAsyncCoordinator` and immutable contracts:

- `AssetKey`, `AssetRequestHandle`, `AssetLoadStatus`, `AssetLoadOutcome` and `AssetFallback`;
- `AssetWorkProgress`, `AssetPumpReport`, `AssetAsyncLimits` and `AsyncAssetWorker` protocol;
- bounded queued/in-flight/retained jobs, leases, encoded/decoded memory reservations, worker step count/bytes and scene-generation slots;
- same-key coalescing with exact manifest equality; identity metadata rebinding is rejected;
- per-consumer lease release; final-lease cancellation/retirement; shared jobs continue while any lease remains;
- monotonic scene generation advance, stale request rejection, old lease release and stale poll outcomes; `forget_scene()` releases generation slots only when no lease remains;
- cooperative round-robin `pump(ResourceBudget)` consumes `asset_decode_budget_kib_per_tick`; zero budget starts no worker and performs no step; `AssetPumpReport.completed_jobs` reports only jobs completed in the current pump;
- worker start/step/cancel failures and malformed/over-budget progress fail closed, release reservations and return explicit fallback metadata; failed running tokens receive a cancellation request;
- READY is published only after `AssetDecodeService.validate_decoded()` checks output limits and manifest claims;
- pending/failed/cancelled/stale fallback preserves alt text and explicitly marks bounds/semantics preservation. The coordinator does not rewrite SceneNode or replace the last-known-good frame.

`AssetDecodeService` now exposes pure `validate_manifest()` and `validate_decoded()` methods. Existing synchronous `decode(LoadedAsset)` composes those validators and remains available; async pump never invokes the synchronous decoder method.

## Default async limits

- 64 active queued/running jobs; 256 retained jobs with leases;
- 4 in-flight worker tasks; 64 leases per asset;
- 64 MiB reserved encoded bytes and 64 MiB reserved decoded bytes;
- 16 worker steps per tick; 256 KiB maximum work bytes per step;
- 1,024 scene-generation slots. Admission does not publish a new scene slot until all job/byte capacity checks pass; `forget_scene()` requires zero remaining leases.

Unknown manifest dimensions reserve the decoder's full `max_decoded_bytes`; declared dimensions reserve exact `width * height * 4`. Successful completion shrinks reservation to actual bytes. No silent eviction is used; callers release leases.

## Verification

Focused async suite:

```bash
pytest -q tests/test_asset_async.py
```

**27 passed in 0.06s.**

Expanded cross-Presentation/resource-budget suite:

```bash
pytest -q \\
  tests/test_asset_async.py \\
  tests/test_asset_decode.py \\
  tests/test_assets.py \\
  tests/test_scene_clipping.py \\
  tests/test_scene.py \\
  tests/test_rasterizer.py \\
  tests/test_presentation.py \\
  tests/test_presentation_supervisor.py \\
  tests/test_resource_priority.py \\
  tests/test_resource_decision.py \\
  tests/test_frame_scheduler.py
```

**185 passed in 0.26s.** All selected files were scanned and contain no `tmp_path`/`tmpdir` fixtures. A separate focused asset/decode/loader run passed **74 tests**; a separate nine-file Presentation/resource-priority regression run passed **159 tests**. Selected `py_compile` and `git diff --check` passed.

## Boundaries

- No worker thread/process, native codec, CAS filesystem adapter, network, display, GPU, DRM/KMS, Wayland, font engine, kernel, VM or hardware path.
- Worker is an injected protocol; the tests use a deterministic fake. A production worker must provide genuinely incremental I/O/decode and marshal completion to the coordinator owner; Python protocol validation is not a sandbox.
- Fallback is a semantic resolution result only. Scene/Rasterizer image blit and last-known-good frame integration remain P6b.6 work.
- No commit or push.
