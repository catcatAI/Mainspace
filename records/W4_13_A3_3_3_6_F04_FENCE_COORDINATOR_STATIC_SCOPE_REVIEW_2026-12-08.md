# W4.13-A3.3.3.6 — F-04 Fence Reconciliation Coordinator Static Scope Review

Date: 2026-12-08  
Status: **STATIC REVIEW COMPLETE; implementation NOT AUTHORIZED**  
No Runtime/test changes in this review.

## 1. Finding and source boundary

F-04 is a confirmed responsibility gap, not a defect in the SeatInputStateOwner's local prefix bookkeeping. The Owner's `read_fences()` delivers ordered facts at-least-once and advances a read high-water; `acknowledge_fences()` verifies that the requested generation was delivered and ends on an exact emitted fact, then reclaims the contiguous prefix. It does not know whether InteractionSceneOwner or InputRouter completed reconciliation.

The relevant existing operations are:

1. `SeatInputStateOwner.read_fences(after_generation, limit)`
2. `InteractionSceneOwner.apply_upstream_state_fence(fence)`
3. `InputRouter.cancel_stream_v2(fence.cancellation)`
4. `InputRouter.acknowledge_cancellation_v2(fence.stream)`
5. `SeatInputStateOwner.acknowledge_fences(fence.fence_generation)`

Existing integration tests manually compose these calls and inject failures at Scene delivery, Router cancellation submission, Router cancellation acknowledgement and upstream prefix acknowledgement. The 73-test real-owner matrix also demonstrates that the Owner can technically acknowledge any already-delivered prefix, including a later fence; therefore ordering is a caller responsibility.

Important boundaries:

- `InteractionSceneOwner.apply_upstream_state_fence()` clears the exact matching pointer/touch binding. It does not allocate a second SceneOwner-local fence for this upstream fact. A missing spatial binding returns DUPLICATE/no-op; this is expected for keyboard/non-spatial fences.
- Router cancellation submission and acknowledgement are separate operations. Submission BACKPRESSURE means no retained V2 cancellation fact; acknowledgement BACKPRESSURE means the exact accepted cancellation remains retained. Retry must distinguish these states by re-running the exact idempotent operations.
- SeatInputStateOwner prefix reclamation is the final step, not proof that downstream work happened.
- SceneOwner's own `read_fences()/acknowledge_fences()` ledger is a separate lifecycle and must not be confused with upstream SeatStateFence delivery.
- F-03 Adapter pending cancellation after a failed Scene commit is a separate transaction: it owns its own exact cancellation and paired admission tokens. F-04 is specifically the SeatStateFence reconciliation path.

## 2. Additional ordering risk found during review

A fence may be emitted while the DeviceRef remains registered, notably mapping invalidation and sequence-gap/device-wide stream loss. The Owner currently clears the affected stream but may still allow unrelated same-device events or a resync to proceed. The exact cancellation fact carries an ingress sequence derived from the device's current sequence. If a later same-device event reaches InputRouter before the fence is submitted, Router's cancellation validation can reject the older fence as STALE because its ingress sequence no longer reaches Router's current sequence.

Therefore a coordinator alone is not sufficient. While any unacknowledged upstream fence exists for a DeviceRef:

- SeatInputStateOwner must hold later same-DeviceRef events/resync and conflicting disconnect/replacement operations; independent DeviceRefs remain available.
- InputRouter must hold same-DeviceRef admission and conflicting device/stream lifecycle mutation while the coordinator owns the exact fence transaction.
- Router's fence reservation must remain held through upstream prefix acknowledgement, not merely through Router cancellation acknowledgement. Otherwise a device disconnect could erase Router's cancellation high-water after downstream ack but before an upstream-ack retry.

For a DeviceRef already disconnected in InputRouter before the coordinator acquires its fence reservation, the safe behavior is fail-closed (retain the upstream fence and report an inactive/stale Router boundary). This slice must not guess that an unknown Router state is reconciled. The lifecycle caller must order Seat fence reconciliation before Router device teardown, or a later explicit retirement-proof design must be reviewed.

## 3. Proposed coordinator protocol

Introduce one bounded `InputFenceReconciliationCoordinator` for the exact SeatInputStateOwner / InteractionSceneOwner / InputRouter tuple.

Each `process_next()` invocation handles **at most one head fence**:

1. Read `SeatInputStateOwner.read_fences(limit=1)`; no fact means IDLE.
2. Acquire an exact Router fence-reconciliation reservation bound to the immutable `InputStreamCancellationV2` and exact Router instance. If the Router DeviceRef is inactive or the cancellation ingress sequence has already been overtaken, stop without upstream acknowledgement.
3. Apply the exact fact to SceneOwner. APPLIED and DUPLICATE are complete; STALE/REJECTED/BACKPRESSURE/exception leave the head pending.
4. Submit the exact Router V2 cancellation with the reservation. ACCEPTED and exact DUPLICATE are complete; other outcomes leave the head pending.
5. Acknowledge the exact Router cancellation with the same reservation. ACCEPTED and exact DUPLICATE are complete; other outcomes leave the head pending.
6. Acknowledge only `fence.fence_generation` in SeatInputStateOwner. APPLIED and DUPLICATE are complete.
7. Release the Router fence reservation only after upstream prefix acknowledgement succeeds (or is confirmed DUPLICATE).

Retries re-read the same unacknowledged head and replay earlier completed stages idempotently. A single bounded pending record retains the exact head and Router reservation across failure. No batch read-ahead, no acknowledgement of a later delivered fence, no unbounded retry queue, no timers and no silent token eviction.

The coordinator serializes its own calls and never nests locks across SeatInputStateOwner, SceneOwner and InputRouter. Each owner operation is independently lock-protected. The Router reservation blocks same-device admission/disconnect and conflicting stream/capture/cancellation/mapping/target/scope invalidation until the full chain finishes. SeatInputStateOwner blocks same-device event/resync progression while its fence remains in the unacknowledged ledger.

## 4. Exact proposed implementation allowlist

Runtime (3):

1. **New** `runtime/input_fence_coordinator.py`
   - Typed coordinator stage/status/result.
   - One-head-at-a-time processing, exact retry and idempotent stage handling.
   - One bounded pending-head record and serialized `process_next()`.
   - Exact Owner instance binding; no automatic assumption that Router STALE means success.
2. `runtime/seat_input_state.py`
   - Detect unacknowledged fences by exact DeviceRef.
   - Hold same-device `apply_event` / `apply_resync` and conflicting disconnect/seat/provider/device replacement while the device has outstanding fences.
   - Release the barrier only when all outstanding fence facts for that DeviceRef have been prefix-acknowledged.
   - Preserve independent DeviceRef progress and existing ordered fence read/ack semantics.
3. `runtime/input_router.py`
   - Add bounded exact `RouterFenceReservation` acquisition/release.
   - Bind exact cancellation, stream/device and Router instance; permit token-bound cancel/ack.
   - Block same-device accept/disconnect/provider/device replacement and conflicting stream/capture/cancellation/mapping/target/scope mutation until the coordinator releases the token.
   - Reject inactive/unknown DeviceRef and sequence-overtaken cancellation without mutating Router state.

Tests (4):

1. **New** `tests/test_input_fence_coordinator.py`: idle, one-head processing, typed stages, exact retry, all failure points, duplicate replay, exception containment, bounded pending state and concurrent calls.
2. `tests/test_seat_input_state.py`: same-device event/resync/lifecycle barrier while fences are pending; multiple same-device fences keep the barrier until the last exact prefix is reclaimed; sibling DeviceRef progress.
3. `tests/test_input_router.py`: exact fence reservation, token-bound cancel/ack, same-device accept/disconnect/invalidation conflict, inactive/stale sequence fail-closed, token lifetime through upstream acknowledgement.
4. `tests/test_input_pipeline_integration.py`: multi-DeviceRef POINTER/POINTER/TOUCH head/middle/tail reconciliation; Scene, Router-submit, Router-ack and upstream-ack BACKPRESSURE; retry exact head only; no tail skip/premature prefix reclamation; disconnect ordering.

No shared Input/1 or Input/2 contract changes. No InteractionSceneOwner changes are proposed at this point because its existing exact fence application API is sufficient for the coordinator's ordered path. If implementation discovers a missing Scene contract, stop at the exact callsite rather than silently expanding the allowlist.

## 5. Acceptance matrix

- One call reads and processes no more than the first unacknowledged SeatStateFence.
- No Router cancellation submission before Scene reconciliation succeeds or is exact DUPLICATE.
- No Router acknowledgement before exact cancellation submission succeeds or is exact DUPLICATE.
- No upstream prefix acknowledgement before Router cancellation acknowledgement succeeds or is exact DUPLICATE.
- Only the exact head generation is acknowledged; later delivered fences remain unread/unreclaimed by the coordinator.
- Scene failure, Router cancellation BACKPRESSURE, Router acknowledgement BACKPRESSURE and upstream acknowledgement failure all retain the exact head and permit idempotent retry.
- Router fence reservation remains held through upstream acknowledgement; same-device accept/disconnect/replacement/invalidation cannot erase or overtake the exact cancellation.
- Seat owner same-device event/resync progression is held until all pending fence facts for that DeviceRef are acknowledged; independent devices continue.
- Router inactive DeviceRef or ingress-sequence-overtaken cancellation fails closed; no guessed success and no upstream ack.
- Duplicate process/retry after a stage already completed returns DUPLICATE semantics without changing Scene/Router state.
- One bounded pending head only; no unbounded queue, no time expiry, no silent eviction.
- Owner direct-ack bypass is explicitly documented as a caller responsibility; the coordinator is the required orchestration path for integrated consumers. The Owner itself still validates delivered contiguous prefixes, not downstream completion.
- Existing F-01/F-02/F-03 acceptance suites remain passing; no repository-wide pytest and no tests/l5/kernel/namespace/device operations.

## 6. Explicit exclusions and residual limitations

- No production Device Broker, OS event loop, real device, driver, kernel, VM or hardware integration.
- No durable/cross-process journal, crash recovery, reservation lease timeout or restart recovery claim.
- No automatic recovery if Router DeviceRef was already torn down before the fence coordinator can reserve it; that state remains pending/fail-closed and requires lifecycle ordering or a separately reviewed retirement-proof contract.
- No change to the Owner's generic public acknowledgement API in this proposed slice; direct callers can still violate orchestration order, so integrated consumers must route through the coordinator.
- No change to F-03 Adapter pending-cancellation semantics; that remains its separate exact token-owned compensation path.

## 7. Authorization gate

Static review is complete. The proposed implementation requires one consolidated authorization for exactly **3 Runtime files + 4 test files** listed above. No implementation has started. A3.3 end-to-end interface acceptance remains BLOCKED until F-04 is implemented/accepted and the full approved integration matrix is rerun.
