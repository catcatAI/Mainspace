# Mainspace Asynchronous Asset Lifecycle Contract

**Workstream:** W4.9 / P6b.3  
**Status:** P6b.3.0 DESIGN and P6b.3.1 deterministic coordinator IMPLEMENTED/ACCEPTED  
**Depends on:** `runtime/assets.py` raw `AssetLoader`, `runtime/asset_decode.py` bounded decoder contract, `ResourceBudget.asset_decode_budget_kib_per_tick`, `PresentationSupervisor` last-known-good retention.

## 1. Goals and non-goals

Goals:

- Keep asset load/decode work outside `SceneGraph.compile()` and `SoftwareRasterizer.render_scene()`.
- Preserve the existing synchronous `AssetLoader.load()` API; add an independent asynchronous request/pump interface.
- Bound queued/in-flight jobs, leases, encoded bytes, decoded bytes and work steps per tick.
- Coalesce identical `(asset_id, version, content_hash)` requests while rejecting metadata rebinding.
- Fence stale scene generations and make cancellation/reference ownership explicit.
- Consume `ResourceBudget.asset_decode_budget_kib_per_tick`; zero budget means no worker start/step.
- Return explicit pending/ready/failed/cancelled/stale outcomes. Failure fallback preserves asset bounds, semantics and alt text, and records a bounded reason.
- A failed or late noncritical asset never clears/replaces the PresentationSupervisor last-known-good frame.

Non-goals:

- No worker thread, process, native codec, filesystem, network, GPU or display backend in the deterministic reference implementation.
- No decoded cache independent of active leases; no implicit eviction or unbounded history.
- No claim that the Python protocol itself sandboxes a future native decoder.

## 2. Identity and coalescing

`AssetKey = (asset_id, version, content_hash)` is the immutable work identity.

- First request creates one job and one consumer lease.
- Further requests with the same key and byte-for-byte equivalent `AssetManifest` join that job; they do not reserve encoded/decoded bytes again.
- Same key with different manifest metadata is an integrity conflict and is rejected.
- Failed jobs remain observable while any lease exists. A retry is possible only after all old leases are released and the old job is retired.

## 3. Request and lease model

An `AssetRequestHandle` contains a monotonic request ID, AssetKey, scene ID, scene generation and consumer ID. It is a lease, not ownership of the shared job.

- Each lease is independently released.
- Releasing one consumer does not cancel work while another lease remains.
- When the final lease is released, queued work is retired; running work receives `worker.cancel()`; ready decoded bytes are released; terminal metadata is retired.
- Lease count per asset is bounded.

## 4. Scene generation fencing

The coordinator tracks the latest generation per scene ID.

- First request establishes the generation.
- A request older than the latest generation is rejected as stale.
- A newer generation advances the scene and releases all older-generation leases for that scene.
- Shared jobs continue if other scenes/consumers still hold leases.
- `poll()` never returns READY for a stale generation; it returns STALE with an explicit fallback reason.
- Worker completion is accepted only for a still-live job token and at least one live lease. Late completion after cancel/retire is discarded.

## 5. Bounded capacities and reservations

Proposed defaults:

| Limit | Default |
|---|---:|
| Active queued + running jobs | 64 |
| Retained jobs with leases | 256 |
| Concurrent worker tasks | 4 |
| Leases per asset job | 64 |
| Reserved encoded bytes | 64 MiB |
| Reserved decoded bytes | 64 MiB |
| Worker steps per pump tick | 16 |
| Maximum bytes passed to one worker step | 256 KiB |
| Retained scene-generation slots | 1,024 |
| Retained scene-generation slots | 1,024 |

Admission reserves:

- encoded bytes = `manifest.byte_length`;
- decoded bytes = `manifest.width * manifest.height * 4` when dimensions are declared, otherwise the configured decoder `max_decoded_bytes`.

If either reservation or any job/lease count is unavailable, request fails before creating a job or starting worker work. A job's declared dimensions must fit the decoder limits. On successful decode, the decoded reservation shrinks to the exact pixel payload size; encoded reservation is released. On failure/cancel, all reservations are released.

No silent eviction is used to make room. The caller releases leases to free capacity. Scene-generation bookkeeping is separately bounded; `forget_scene(scene_id)` releases a slot only after all leases for that scene have been released.

## 6. Worker and cooperative budget protocol

The injected `AsyncAssetWorker` exposes:

- `start(manifest, decode_limits) -> token` — nonblocking setup only;
- `step(token, budget_bytes) -> AssetWorkProgress` — performs at most the supplied work budget;
- `cancel(token)` — requests cancellation; no coordinator state mutation callback is permitted.

`AssetWorkProgress` reports consumed work bytes, completion, decoded image or bounded failure code/message. Invalid accounting (negative/over-budget consumption, malformed terminal state, completion without an image) fails the job closed.

`pump(ResourceBudget)`:

1. reads `asset_decode_budget_kib_per_tick` and converts it to bytes;
2. if zero, starts no queued worker and performs no step;
3. starts queued jobs up to `max_inflight`;
4. visits running jobs in rotating order, at most once per tick and no more than `max_steps_per_tick` total;
5. gives each worker no more than the remaining tick budget and per-step cap;
6. validates completion through `AssetDecodeService` output validation before publishing READY.

The deterministic coordinator has no thread and owns all state mutation on its caller's pump thread. The reference implementation is `runtime/asset_async.py::AssetAsyncCoordinator`; focused tests: 26 passed, expanded cross-Presentation/resource-budget suite: 184 passed. See `records/PRESENTATION_P6B_3_1_ASYNC_ASSET_COORDINATOR_2026-12-06.md`. A future real worker must marshal completions back to this owner and provide genuinely incremental I/O/decode; it must not call back into presentation state directly.

## 7. Outcomes and fallback

`AssetLoadStatus`: PENDING, READY, FAILED, CANCELLED, STALE.

- READY carries a validated `DecodedImage` and no fallback.
- PENDING carries a placeholder fallback with reason `asset pending`.
- FAILED carries a fallback with the exact bounded failure code/reason.
- CANCELLED and STALE carry explicit non-success fallback reasons.

`AssetFallback` preserves the original asset's `alt_text`, `bounds` identity (the scene node is not rewritten), semantic attachment, and a stable placeholder kind. It does not fabricate decoded pixels and does not imply a successful load. The rendering caller keeps the existing SceneNode bounds/semantics and the PresentationSupervisor's last-known-good frame.

License/media policy rejection occurs before worker admission; it is an explicit request error, not a successful fallback asset.

## 8. Decoder validation boundary

The worker is responsible for bounded raw CAS loading and encoded SHA-256/length validation before decode. On completion, the coordinator independently validates decoded dimensions, pixel count, exact RGBA bytes, frame/metadata bounds and manifest claims through `AssetDecodeService`.

`AssetDecodeService` now exposes pure `validate_manifest()` and `validate_decoded()` paths so async completion does not invoke its synchronous decoder method from the pump. The existing synchronous `decode(LoadedAsset)` remains supported and composes those validators.

## 9. Acceptance tests

- queue/lease limits and encoded/decoded reservation backpressure;
- same-key coalescing and manifest identity conflict;
- independent release and final-lease cancellation;
- scene generation advance, stale request rejection and late completion discard;
- worker step budget accounting, zero-budget no-op, fairness/rotation and max steps;
- decode failure and malformed worker progress fail closed with explicit fallback;
- decoded output validation before READY;
- fallback retains alt text and does not mutate scene bounds/semantics;
- existing synchronous AssetLoader/AssetDecodeService APIs remain compatible.

All tests use deterministic fake workers and in-memory manifests/payloads. No `tmp_path`, filesystem, native codec, subprocess, network, display, GPU, kernel, VM or hardware tests.


## 10. P6b.3.1 implementation acceptance

Implemented in `runtime/asset_async.py::AssetAsyncCoordinator` with immutable handles/outcomes and a fake-worker protocol. The coordinator implements coalescing, lease refcounts, atomic capacity admission, bounded scene-generation slots, stale-generation release, worker start/step/cancel, zero-budget no-op, rotating per-tick work, output validation, explicit fallback and reservation release. `AssetPumpReport.completed_jobs` is a per-pump delta. Failed running tasks request worker cancellation before their reservations are released.

Acceptance: **27 focused async tests passed** and **185 expanded Presentation/resource-budget tests passed**. A separate focused asset/decode/loader run passed 74; a nine-file Presentation/resource-priority run passed 159. Selected compile/diff checks passed. No filesystem/native codec/thread/device/kernel/VM/hardware tests. See `records/W4_9_P6B_3_1_DETERMINISTIC_ASSET_COORDINATOR_2026-12-06.md`. Next: P6b.4 TextRun/GlyphRun shaping budget contract.
