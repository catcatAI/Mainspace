# W4.15-A2.5 — Compositor Freshness Protocol Implementation-Readiness Review

**Date:** 2026-12-08
**Status:** STATIC REVIEW COMPLETE — READY FOR A SEPARATELY AUTHORIZED, BOUNDED IMPLEMENTATION SLICE
**Scope:** Source review only; no Runtime/test edits or execution

## 1. Executive result

A2.5 rechecked the A2.4 protocol against the current public methods and their actual mutation/callback behavior.

**Result: conditionally implementation-ready, but not implemented or authorized.** The four-owner shared-gate design is feasible without moving canonical state or making SpatialIntegrationHarness a global transaction owner. The implementation must use the exact API, owner wiring, Presentation two-phase rules, and bounded test allowlist below.

A2.4 was directionally correct but insufficiently precise in three areas:
1. It did not specify a concrete Gate lease/fairness/waiter API.
2. It did not fully account for all Presentation asset release callbacks, recursive submission, and in-flight callback races.
3. It assumed an assembly root and compositor existed; source review found no current SoftwareCompositor/CompositorDomain implementation. The first slice must add both as non-canonical wiring/transaction components.

No source or test file was modified. No tests, py_compile, hardware, VM, display server, GPU, DRM/KMS, driver, device or physical display operation was performed.

## 2. Rechecked public surface inventory

### 2.1 WindowManagerService
- Mutators requiring Gate-before-local-lock: create_window, complete_prepare, cancel_prepare, activate_window, set_visibility, move_window, begin_close, complete_close, mark_window_failed, update_app_runtime, update_workspace_snapshot, update_display_snapshot, update_window_owner_generation, update_capability_policy_generation, update_focus_policy_generation.
- Read-only local-lock methods: snapshot, validate_focus_outcome, validate_window_projection, validate_presentation_outcome.
- Private reducer/adoption/projection helpers remain inside their public caller's local-lock section. No external callbacks or owner-to-owner calls occur in these critical sections.
- Constructor injection is optional for standalone compatibility, but compositor attachment rejects a missing Gate.

### 2.2 ShellCompositionCoordinator
- Mutators requiring Gate-before-local-lock: update_policy, submit.
- Read-only methods: snapshot, make_transaction_ref. make_transaction_ref may capture policy independently; submit re-derives and validates the transaction against current policy and supplied immutable WM/mapping inputs. The compositor must acquire Gate before obtaining snapshots it consumes.
- Private candidate/fingerprint/replay/freshness helpers remain inside submit's local lock; no external owner callback occurs under the Shell lock.

### 2.3 DisplayMappingProvider
- Mutators requiring Gate-before-local-lock: publish, invalidate, update_owner_generation, update_trusted_source_generation.
- Read-only local-lock methods: snapshot, get_mapping.
- Private _guard, _commit, _reject are called under the public method's local lock. _reject returns a result and does not mutate state.
- DisplayMappingStatus currently has only ACCEPTED/DUPLICATE/REJECTED; do not add a fake state snapshot or map Gate contention to REJECTED.

### 2.4 PresentationSupervisor
- Mutators requiring Gate-before-local-lock: set_policy, set_system_message, submit_frame, submit_prepared_frame, poll_prepared_frames, close_application, present_pending, mark_stalled, mark_failed, resume_app.
- Read-only local-lock methods: active_prepared_frame, pending_prepared_frame, snapshot.
- Private _record_preparation_failure and _mark_unhealthy are state helpers, not independent Gate entrypoints.
- **Critical findings:** existing external begin_frame, poll_frame, and release_frame calls are interleaved with mutation of pending/prepared/active/application dictionaries, counters and generation. submit_prepared_frame also calls public submit_frame recursively. In addition, AssetAsyncCoordinator itself has no lock around its job/lease/queue/generation maps, counters, or worker pump. Moving callbacks outside Presentation locks therefore still permits concurrent mutation of one coordinator. A blanket Gate + local-lock conversion is unsafe and would call external code while locked or deadlock with a non-reentrant Gate.
- Every mutable dictionary/counter/shell/mode/time read must use a new Presentation local RLock. All external Asset Preparer calls must occur with neither Gate nor owner lock held. Add a non-reentrant lock inside AssetAsyncCoordinator around every public state read/mutation and pump; refactor nested public calls into private already-locked helpers. Worker start/step/cancel callbacks execute under that coordinator lock and must not re-enter the coordinator or call Presentation/owner APIs.

## 3. Exact Gate API decision

Add runtime/composition_freshness.py with:
- CompositionFreshnessGate
- CompositionFreshnessLease
- CompositionFreshnessBusy
- immutable CompositionFreshnessConfig

The Gate is a non-reentrant, in-process, FIFO exclusive lease. Configuration is explicit and finite: acquisition_timeout_s, max_hold_s, and max_waiters are required positive bounded values; no guessed millisecond defaults are introduced. Values are supplied by compositor-domain assembly and calibrated by later software-only workload measurement.

Required behavior:
1. FIFO ticket admission under a private Condition; no barging.
2. Finite waiter cap. When reached, fail immediately with CompositionFreshnessBusy; no unbounded waiter queue.
3. Each waiter has a finite acquisition deadline. Timeout removes its ticket and wakes the next eligible waiter.
4. Successful acquisition returns a thread-affine lease with a unique monotonically increasing lease sequence and monotonic acquired_at/deadline.
5. Lease release is valid only for its owning lease/thread. Wrong-thread release or stale/double release is a protocol error. Release always occurs in finally.
6. lease.check_deadline() is cooperative. It never forcibly unlocks a live transaction. The compositor checks before raster admission, after rasterization and immediately before LKG publication.
7. close() succeeds only when no lease or waiter exists; otherwise it fails closed. Owner replacement requires a new Gate and domain assembly.
8. Gate owns no semantic state, callbacks, deferred-work queue, shared revision or cross-owner rollback.

No per-owner timeout overrides in this slice. One configured acquisition timeout and one coarse Gate make behavior deterministic. A later measured optimization may revisit configuration granularity.

## 4. Exact owner API and BUSY mapping

Each target owner constructor accepts freshness_gate: CompositionFreshnessGate | None = None and exposes a read-only freshness_gate property. None preserves current standalone/non-compositor use. CompositorDomain requires object identity across all four owners and its own Gate.

Every public mutator acquires Gate before its local lock. State-dependent validation occurs only after both are acquired. No state, counter, replay cursor, receipt or lease reference may be mutated before Gate acquisition.

Uniform contention behavior: raise CompositionFreshnessBusy before mutation. Do not expand existing WindowManager, DisplayMapping or Presentation result enums merely to encode lock contention. Shell submit also raises this exception on Gate contention rather than returning transaction rejection; its existing BACKPRESSURE outcome remains reserved for Shell-owned capacity admission.

Pure argument-shape validation may run before acquisition. Anything that reads current state, generation, capacity, replay state or counters must run after acquisition.

## 5. Presentation reservation and callback protocol

Add a bounded per-application in-flight reservation table to PresentationSupervisor. Each immutable reservation contains:
- monotonically increasing supervisor-local reservation_sequence;
- opaque unique reservation_id;
- application_id;
- operation kind (begin or poll);
- exact SceneFrame.scene_id and generation;
- exact pending submission/candidate identity being replaced or polled;
- expected policy/mode epoch;
- current-token identity for cancellation/supersession, not a shared global revision.

Capacity is bounded by max_pending_frames; at most one in-flight preparation operation per application. A new submit/policy change/close invalidates the previous token. Tokens are never reused.

### 5.1 submit_prepared_frame
1. Under Gate + local lock: validate against current state, allocate token and capture exact frame identity; keep previous committed pending submission/candidate intact. Do not publish the new frame as pending yet.
2. Drop both locks; call begin_frame.
3. Reacquire Gate + local lock; adopt returned candidate and pending submission only if token identity, app, frame generation and policy epoch still match.
4. If stale/superseded/closed, do not adopt; drop locks and release returned candidate externally.
5. If begin raises, reacquire and clear only the matching token; previous pending state remains unchanged; re-raise.
6. Release replaced prepared leases only after Gate and local lock are released.

Factor a private locked submit-transition helper. Never call public submit_frame recursively while holding the non-reentrant Gate.

### 5.2 poll_prepared_frames
1. Under Gate + local lock, reserve each bounded candidate for polling and capture token/candidate identity.
2. Drop locks; call poll_frame.
3. Reacquire Gate + local lock; apply only if token and candidate identity remain current.
4. If close/policy/new submit invalidated token while polling, do not adopt result; schedule lease release outside locks.
5. Never allow two concurrent poll operations for the same app/candidate.

### 5.3 Every release path
release_frame is external work and must occur outside Gate and Presentation local lock. This includes set_policy(STATIC), ordinary submit_frame replacing a prepared candidate, failed/backpressured/stale begin results, poll stale/fallback results, close_application pending/active leases, present_pending superseded active lease, mark_stalled/mark_failed pending candidate removal, policy revocation and token cancellation.

State references are detached atomically under Gate + local lock, then released outside. In-flight callback results invalidated during the callback are released by the callback-return path, never concurrently by close_application. This prevents double release/use-after-release.

pump() is not a PresentationSupervisor public method and is not called by this owner, but it mutates the same AssetAsyncCoordinator queues/jobs and can race with begin/poll/release. It must use the coordinator's new local lock. This lock is independent of the Composition Gate and Presentation local lock.

## 6. Composition assembly and compositor components

Static search found no current SoftwareCompositor or dedicated compositor-domain assembly class. SpatialIntegrationHarness is explicitly caller-mediated integration and must not become a canonical owner or hold Gate around upstream propagation.

Add two non-canonical components:
- runtime/compositor_domain.py: immutable wiring/validation object. It receives the exact Gate and four already-constructed owners; validates object-identical Gate injection, non-null owner identities and non-replaced domain. It stores references only and owns no semantic state.
- runtime/software_compositor.py: synchronous CPU compositor transaction. It acquires Gate before first snapshot, captures four target owners sequentially, validates cross-owner joins, performs A2.3 single-window admission and scene→window→mapping→raster transform, rasterizes with existing SoftwareRasterizer, validates PixelSurface and atomically publishes/discards Software Output LKG.

The composition assembly caller creates one configured Gate, injects it into the four owner constructors, then creates CompositorDomain and SoftwareCompositor. No owner creates a fallback Gate. SpatialIntegrationHarness remains unchanged; its existing non-compositor instances may continue with freshness_gate=None.

First slice remains one display, exactly one eligible app window, synchronous in-process CPU raster only. No assets/glyphs/system-shell pixel layers/multi-window stack/backend submission/completion/physical display/multi-display/persistence/cross-process recovery.

## 7. Exact proposed implementation allowlist — NOT AUTHORIZED

Runtime:
1. runtime/composition_freshness.py — new Gate/config/lease/busy error.
2. runtime/window_manager.py — optional exact Gate injection and all 15 mutators.
3. runtime/shell_composition.py — optional Gate injection and both mutators.
4. runtime/display_mapping.py — optional Gate injection and four mutators.
5. runtime/presentation_supervisor.py — Gate injection, local RLock, full two-phase reservation and outside-lock resource release.
6. runtime/compositor_domain.py — new non-canonical exact-instance wiring validator.
7. runtime/software_compositor.py — new synchronous single-window CPU transaction and LKG owner.
8. runtime/asset_async.py — add coordinator-local non-reentrant lock, lock all public state reads/mutations/pump, and split nested public calls into private locked helpers.

Tests:
1. tests/test_composition_freshness.py — new Gate FIFO, waiter-cap, timeout, thread affinity, lease/deadline/release and exception tests.
2. tests/test_compositor_domain.py — new exact Gate identity, missing Gate, owner replacement and assembly validation tests.
3. tests/test_software_compositor.py — new capture-to-publish blocking, stale binding, one-window rejection, transform/raster, LKG preservation, timeout, exception and deadline tests.
4. tests/test_window_manager_runtime.py
5. tests/test_shell_composition.py
6. tests/test_display_mapping.py
7. tests/test_presentation_supervisor.py
8. tests/test_asset_async.py

No other Runtime/test files are in this allowlist. In particular, do not edit runtime/spatial_integration_harness.py, runtime/rasterizer.py, runtime/display.py or tests/l5. This proposed test list is not test authorization.

## 8. Acceptance and validation plan

- Gate FIFO ordering and finite waiter cap are deterministic under controlled threads; acquisition timeout removes tickets and wakes next waiter.
- Every mutator is source-audited and tested for Gate-before-owner-lock, timeout-before-mutation and exception-safe release.
- Compositor domain rejects any missing/non-identical Gate or replaced owner.
- Pause compositor after each owner snapshot; all four owners' writers must block or fail BUSY until publish/discard.
- Pause writer after Gate acquisition; compositor sees its committed new state after writer releases.
- All Presentation mutable state reads/writes use local lock; every external asset callback/release is proven outside Gate and local lock.
- begin/poll callbacks racing close, policy change, frame supersession and each other cannot adopt stale candidates or double-release leases.
- Every candidate rejection/exception/deadline preserves old LKG and releases Gate.
- Existing owner replay/idempotency/capacity semantics remain unchanged.
- Run only the eight explicitly allowlisted test files, py_compile on the eight allowlisted Runtime files, and git diff --check. No broad pytest, tests/l5, kernel/namespace/device/VM/hardware tests.

## 9. Phase closure

**Confirmed current-code gaps:** no shared Gate, no CompositorDomain validator, no SoftwareCompositor/LKG implementation; PresentationSupervisor has no local lock; asset callbacks are interleaved with owner state mutation; submit_prepared_frame recursively calls submit_frame; AssetAsyncCoordinator has no lock around shared job/lease/queue state or pump; current integration harness does not inject a compositor Gate.

**Unverified until implementation/tests:** measured acquisition/hold/waiter configuration values; contention/starvation under representative loads; asset callback cancellation/cleanup under all interleavings; end-to-end transform/scene-extent producer trust boundary and publication concurrency; whether upstream sources must join a later broader freshness definition.

**Accepted first-slice limitations:** coarse Gate across all apps/displays in four owners; freshness excludes unpropagated upstream state; Presentation frame binding remains application-ID keyed, not exact AppInstanceRef identity; one window only; CPU in-process output only.

**A2.5 conclusion:** implementation design is sufficiently specified to propose the bounded allowlist above. It is not authorization to edit Runtime/tests. Next candidate: W4.15-A2.6 — Composition Freshness Gate + single-window SoftwareCompositor implementation, pending separate explicit user authorization. No implementation, tests, py_compile, hardware operations, commits, pushes or history operations were performed.
