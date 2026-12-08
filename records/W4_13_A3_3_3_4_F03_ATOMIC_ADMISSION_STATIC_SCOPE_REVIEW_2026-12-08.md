# W4.13-A3.3.3.4 — F-03 Atomic Admission Reservation Static Scope Review

**Date:** 2026-12-08  
**Disposition:** STATIC SCOPE REVIEW COMPLETE — proposed allowlist; implementation not authorized  
**Prerequisites:** F-01 identity-domain implementation accepted; F-02 stream-generation inspection accepted  
**Review boundary:** source/API/test inspection and protocol design only; no Runtime/shared-contract/test changes

## 1. Confirmed problem and deterministic evidence

F-02 now rejects an already-superseded/fenced stream receipt before downstream work, but its inspection is a read-only query. `SyntheticInputAdapter.route()` performs exact receipt/owner validation and stream inspection, then prepares Scene candidates, then calls `InputRouter.accept()`, then commits the Scene mutation. There is no reservation held across those operations.

Four deterministic injection tests demonstrate the remaining TOCTOU window:

- `test_seat_revocation_between_adapter_receipt_check_and_router_admission_is_not_atomic`
- `test_device_generation_revocation_between_adapter_receipt_check_and_router_admission_is_not_atomic`
- `test_provider_generation_revocation_between_adapter_receipt_check_and_router_admission_is_not_atomic`
- `test_stream_generation_replacement_between_adapter_receipt_check_and_router_admission_is_not_atomic`

The first three replace/revoke exact SeatRef, DeviceRef or ProviderRef state after Adapter receipt validation but before `InputRouter.accept()`. The old event is still admitted and can briefly publish Router queue/capture and Scene capture state; a later upstream fence compensates it. The fourth applies old-stream END and a newer-generation BEGIN after receipt validation but before Router admission; the old BEGIN is still admitted and publishes capture for the superseded generation. These are confirmed race/atomicity defects, not merely missing assertions.

## 2. Relevant ownership and mutation surfaces

### SeatInputStateOwner

- Owns exact `OwnerIdentityStamp`, SeatRef/DeviceRef active identity, per-device event sequence and `(DeviceRef, stream_id)` generation high-water, receipt retention, active POINTER/TOUCH state and upstream fences.
- Uses one `RLock` around `apply_event`, `apply_resync`, `register_device`, `disconnect_device`, `replace_seat`, `invalidate_mapping`, `shutdown`, receipt lookup and stream inspection.
- Revocation/change paths capable of invalidating an Adapter-validated event include provider/device replacement in `register_device`, Seat replacement, disconnect, resync/sequence-gap fencing, mapping invalidation and shutdown. `apply_event` can advance/retire the same stream generation.
- A reservation must serialize against all relevant conflicting mutations, not just the BEGIN high-water update. In particular, a reserved stream must not be ended, cancelled, superseded, fenced or removed while its Adapter transaction is in flight.

### InputRouter

- Owns an independent provider/device registry, event sequence/replay receipts, stream high-water/live stream set, queue, capture lease and Input/2 cancellation ledger, all under its own `RLock`.
- `register_provider`, `connect_device`, `disconnect_device`, `accept`, mapping/target/scope invalidation, cancellation and capture mutations can alter the Router-side admission facts independently of SeatInputStateOwner.
- A SeatInputStateOwner-only reservation is insufficient: Router-side provider/device replacement can race independently. Router needs a matching bounded admission reservation or an equivalent Router-serialized commit token, and its revocation/invalidation entry points must honor outstanding reservations.

### InteractionSceneOwner

- Owns target/mapping/shell scope, pointer capture grants, touch bindings, fence ledger and scene revision under a separate `RLock`.
- `prepare_*` operations are read/prepare operations; `commit_*` and `publish_scene` validate exact candidate/revision and can reject stale commits. The existing Adapter compensates a post-Router Scene commit failure through an exact cancellation.
- Scene publication can independently invalidate a target/mapping/scope between prepare and commit. It must remain fail-closed at commit; this F-03 slice should not weaken or bypass Scene revision checks. The Router and Seat reservations must remain held through Scene commit or exact compensation so a source identity cannot be revoked while a partially admitted transaction is being resolved.

## 3. Proposed reservation protocol

Use two bounded owner-issued reservations, acquired in a fixed order and held as logical tokens (not as nested Python locks) through the entire Adapter transaction:

1. **SeatInputStateOwner reservation:** after exact retained receipt, F-01 identity and F-02 stream inspection checks, reserve the exact Owner instance + SeatRef + DeviceRef + event ID/sequence + (when streamed) stream ID/generation. Acquisition under the Seat owner lock validates that the receipt is still retained/current and that the device sequence still equals the applied event sequence, then records a bounded opaque reservation token. While held, later `apply_event()` on that DeviceRef is serialized behind the reservation (or returns a typed retry/backpressure result); this prevents a later same-device event from overtaking the reserved event. All conflicting Seat owner mutation paths must fail atomically with BACKPRESSURE/DEFERRED (typed outcome selected during implementation) while that reservation is outstanding. This includes provider/device replacement, Seat replacement, same-device resync/sequence-gap fencing/disconnect, same stream transition, mapping invalidation affecting the stream, and shutdown. Non-conflicting independent DeviceRefs may continue.
2. **InputRouter reservation:** acquire after the Seat reservation and before Scene preparation. Under Router lock validate exact registered ProviderRef/DeviceRef, event sequence/replay state, stream high-water/transition preconditions, decision freshness/capacity, and reserve the exact Router admission identity. Router provider/device revocation and conflicting stream/capture/cancellation mutations must honor the reservation. `accept()` must consume/validate the exact token and perform admission without reopening a race.
3. Prepare Scene candidates, perform token-bound Router admission, then perform exact Scene commit. Keep both reservations active until Scene commit completes. If Scene commit fails after Router admission, execute exact cancellation compensation while the reservations remain active; release only after compensation is accepted/retained according to the existing cancellation contract.
4. On normal success or pre-admission failure, release Router reservation then Seat reservation in `finally`. On a post-admission Scene failure, issue token-bound exact Router cancellation while both reservations remain held. If cancellation is accepted, retain the reservations with the Adapter's exact pending-cancellation record until downstream reconciliation/Router cancellation acknowledgement completes; if submission is BACKPRESSURED, retain both reservations and the exact cancellation for retry. `acknowledge_cancellation(downstream_reconciled=True)` releases the paired tokens only after Router acknowledgement succeeds. This avoids releasing the revocation barrier while a partially admitted transaction remains unresolved.
5. Every exit/exception path must either release all acquired tokens or transfer their ownership into that bounded pending-cancellation record; there must be no orphaned token. Exact adapter completion replay must not reacquire or mutate reservations.

This is a reservation protocol, not a global lock held across owner calls. No Seat/Router/Scene `RLock` may be nested across owners. The lock acquisition order is Seat owner reservation → Router reservation; Scene operations remain individually serialized by SceneOwner. Tokens are exact-instance-bound, unforgeable within the in-process API, bounded, non-reusable after release, and have explicit owner shutdown/revocation semantics. No time-based expiry is assumed. Capacity exhaustion must fail before downstream effects and preserve all owner state. A leaked reservation must be observable and fail closed; cleanup/release must be idempotent only for the exact token and must never release another transaction's reservation.

## 4. Exact proposed implementation allowlist

### Runtime (3 files)

1. `runtime/seat_input_state.py`
   - Add bounded exact-identity admission reservation/result types and acquire/release operations.
   - Validate exact OwnerIdentityStamp, SeatRef, DeviceRef, receipt/event identity and F-02 current stream state at reservation acquisition.
   - Add conflict checks to the relevant mutation entry points: provider/device replacement, apply_event on reserved device/stream, apply_resync, disconnect_device, replace_seat, invalidate_mapping and shutdown.
   - Preserve non-conflicting device independence, existing high-water/receipt/fence semantics, and F-01/F-02 contracts.
2. `runtime/input_router.py`
   - Add bounded Router-side admission reservation/token and token-bound accept path (additive API; legacy `accept` remains compatible for non-Adapter callers).
   - Validate provider/device registration, stream generation/transition, event sequence/replay, decision freshness and capacity under Router lock before reserving.
   - Make provider/device revocation and conflicting stream/capture/cancellation mutations respect reservations; preserve queue, replay, capture and Input/2 cancellation behavior.
3. `runtime/input_adapters.py`
   - Acquire Seat then Router reservation after exact receipt/F-01/F-02 validation and before Scene preparation.
   - Use exact token-bound Router admission; hold both reservations through Scene commit or exact cancellation compensation; release in reverse order on all paths.
   - Preserve completion cache semantics and ensure every return/exception releases acquired tokens.

### Tests (4 files)

1. `tests/test_seat_input_state.py`: reservation identity validation, bounded capacity, exact conflicts for Seat/Device/Provider/Stream/resync/disconnect/mapping/shutdown, non-conflicting device/stream progress, release and failure atomicity, foreign/stale/double-release tokens.
2. `tests/test_input_router.py`: Router reservation against provider/device/stream replacement and cancellation/invalidation; token-bound accept; capacity/backpressure atomicity; exact release/foreign token/replay; legacy `accept` compatibility.
3. `tests/test_input_adapters.py`: reservation acquisition/release on every early return and exception; Router/Scene preparation/commit failure; compensation held under reservation; completion replay does not reserve twice.
4. `tests/test_input_pipeline_integration.py`: rewrite the four deterministic injection races so conflicting revocation attempts are rejected/deferred while reservations are held; assert no stale Router queue/capture/Scene publication; prove reservations release and the exact mutation can succeed after transaction exit; test Seat/Router reservation capacity and reverse-order release.

No shared contract changes are proposed at this review stage. If static implementation reveals a required consumer or mutation entry point outside these files, stop and report exact callsite before expanding scope.

## 5. Acceptance matrix

- Exact current receipt + Seat/Router reservations acquired atomically with respect to their respective owner mutation locks.
- Device, Provider and Seat generation replacement attempted during the reservation cannot revoke the reserved identity or admit a stale event; the mutation returns the selected typed blocked/capacity result without partial changes.
- Same-device later events cannot overtake a reserved event; same `(DeviceRef, stream_id)` END/CANCEL/newer BEGIN cannot race a reserved stream event.
- Resync, sequence-gap fence, disconnect, mapping invalidation and shutdown cannot invalidate a reserved transaction midway.
- Router provider/device replacement and conflicting stream/capture/cancellation/mapping/target/scope invalidation cannot race token-bound admission/Scene commit, except the exact token-authorized compensation operation.
- Scene publication or target/mapping/scope change remains guarded by exact Scene commit validation; stale Scene commit triggers exact cancellation compensation. Paired reservations remain held in the bounded pending-cancellation record until downstream reconciliation and Router cancellation acknowledgement finish.
- Reservation capacity exhaustion fails before Router/Scene effects; no unbounded ledger or silent eviction.
- Every route exit and exception either releases exactly the tokens acquired in reverse order or transfers them to one bounded exact pending-cancellation record; no orphan, token reuse or foreign release.
- Cancellation submission BACKPRESSURE retains the exact cancellation and both reservations; retry and downstream acknowledgement release only the matching reservation pair.
- Exact Adapter completion replay returns DUPLICATE without a second reservation/admission/commit.
- Existing non-conflicting devices/streams continue to progress.
- The four existing deterministic race tests become non-racy under reservation; no temporary stale queue/capture/Scene grant is published.
- Existing focused Input/Router/Scene/SeatState regression matrix and F-01/F-02 acceptance cases remain passing.

## 6. Explicit exclusions

- No F-04 fence reconciliation coordinator or downstream prefix-ack orchestration.
- No Input/1 ABI change or broad Input/2 shared-contract change.
- No global nested lock spanning SeatInputStateOwner, InputRouter and InteractionSceneOwner.
- No cross-process/durable reservation journal, lease timeout or crash recovery claim.
- No hardware/driver/OS device access, kernel integration, VM or physical-device testing.
- No commit/push.

## 7. Disposition

F-03 static source/test review is COMPLETE. The four deterministic tests confirm a cross-owner admission TOCTOU defect. A Seat owner reservation alone is insufficient because InputRouter has independent provider/device lifecycle and admission state; the proposed slice therefore requires paired bounded reservations in SeatInputStateOwner and InputRouter, coordinated by SyntheticInputAdapter and retained through Scene commit/compensation.

**Proposed implementation allowlist: three Runtime files + four test files. Implementation is NOT AUTHORIZED by this review.** F-04 remains a separate later orchestration slice. Overall A3.3 end-to-end interface acceptance remains BLOCKED until F-03/F-04 and re-integration are accepted.
