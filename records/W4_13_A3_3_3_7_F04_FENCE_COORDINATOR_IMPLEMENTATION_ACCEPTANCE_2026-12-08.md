# W4.13-A3.3.3.7 — F-04 Fence Reconciliation Coordinator Implementation Acceptance

Date: 2026-12-08  
Status: **ACCEPTED within the bounded in-process synthetic Input/Scene/Router boundary**  
Authorization: exact three-Runtime + four-test-file allowlist approved by the user  
Commit/push: none

## 1. Objective and exact implementation allowlist

Close F-04 by making upstream SeatStateFence reconciliation a bounded, serialized, head-of-line operation. The integrated path must finish Scene reconciliation, exact Router cancellation submission, Router cancellation acknowledgement, and only then upstream contiguous-prefix reclamation.

Runtime (3):
- New `runtime/input_fence_coordinator.py`
- `runtime/seat_input_state.py`
- `runtime/input_router.py`

Tests (4):
- New `tests/test_input_fence_coordinator.py`
- `tests/test_seat_input_state.py`
- `tests/test_input_router.py`
- `tests/test_input_pipeline_integration.py`

No shared Input/1 or Input/2 contracts, InteractionSceneOwner, Adapter, other Runtime/test files, OS/device/driver/kernel, VM, hardware, persistence or cross-process journal were changed.

## 2. Implemented behavior

### SeatInputStateOwner pending-fence barrier

- While an unacknowledged fence exists for an exact DeviceRef, later events and resync on that still-active DeviceRef return BACKPRESSURE.
- Conflicting same-device disconnect/replacement and matching ProviderRef/SeatRef generation replacement are held while their fence facts remain pending.
- Seat replacement is held while any old-generation fence for that exact seat identity remains unacknowledged.
- Shutdown refuses to close while an upstream fence remains outstanding; after all prior fences are acknowledged, shutdown may emit its own final fences, which remain readable/reconcilable after close.
- A stale old DeviceRef that is already inactive continues to return STALE rather than being disguised as BACKPRESSURE.
- Independent sibling DeviceRefs continue to register, resync and progress while another DeviceRef has a pending fence.
- The barrier is derived from the bounded, non-evictable upstream fence ledger. It is released only when the corresponding exact prefix is reclaimed.

### InputRouter exact fence reservation

- Adds typed `RouterFenceReservationResult` with ACCEPTED / BACKPRESSURE / STALE / REJECTED status and exact optional token.
- Reservation validates exact active DeviceRef, seat-id consistency and cancellation ingress sequence against Router's current device sequence. Inactive DeviceRef or sequence-overtaken cancellation fails closed as STALE.
- One outstanding fence reservation per DeviceRef, bounded by active Router device capacity.
- Token is bound to the exact cancellation, Router owner/generation and exact in-process Router instance (an unforgeable per-instance object identity; no new platform or UUID dependency).
- Same-device admission, disconnect/replacement/provider replacement, capture grant/invalidation, cancellation, relevant mapping/target/scope invalidation and queue drain cannot overtake the reservation.
- Only the exact token can submit the exact V2 cancellation and acknowledge that stream's cancellation while held.
- Router refuses to release a fence reservation until Router cancellation acknowledgement has succeeded or returned exact DUPLICATE. The coordinator retains it further until upstream prefix acknowledgement is confirmed.
- Legacy Router accept/cancel APIs remain available outside a held fence reservation; a caller cannot use them to bypass a reservation.

### InputFenceReconciliationCoordinator

- New bounded `InputFenceReconciliationCoordinator` binds one exact SeatInputStateOwner / InteractionSceneOwner / InputRouter tuple.
- `process_next()` serializes calls and reads at most one head fence.
- Processing order is fixed: acquire exact Router fence reservation → Scene exact-fact reconciliation → Router exact V2 cancellation submission → Router cancellation acknowledgement → Seat exact fence-generation prefix acknowledgement → Router reservation release.
- Scene and Router exact DUPLICATE outcomes are successful idempotent stage completions.
- BACKPRESSURE, STALE, REJECTED and exceptions retain the same bounded pending-head record and Router reservation; retry replays only unfinished stages and exact prior facts.
- If Router has already disconnected the DeviceRef or its sequence has overtaken the cancellation before reservation acquisition, the coordinator returns STALE without Scene mutation or upstream acknowledgement.
- One pending head only; no batch read-ahead, tail skipping, timer expiry, silent eviction, unbounded retry queue or cross-owner nested locks.
- If an external direct Owner acknowledgement occurs after the coordinator has completed Router acknowledgement, the coordinator can observe the exact upstream high-water and release its token. If the fence disappears before downstream completion, it fails closed and retains the reservation.

## 3. Deterministic coverage

The four F-04 allowlisted test files pass **168 tests**. Coverage includes:

- One-head processing and ordered Scene → Router submit → Router ack → upstream prefix reclamation.
- Multiple same-DeviceRef POINTER/TOUCH fences: one call reclaims only the head; the tail continues holding same-device replacement until its own reconciliation.
- Independent sibling DeviceRef progress while another DeviceRef has a pending fence.
- Same-device event/resync/lifecycle barriers and release after exact prefix acknowledgement.
- Router inactive and sequence-overtaken fences fail closed before Scene or upstream mutation.
- Exact Router instance-bound tokens, foreign Router token rejection, exact cancellation binding and typed reservation outcomes.
- Same-device accept/disconnect/provider/device replacement, capture/cancellation, mapping/target/scope invalidation and queue drain conflicts.
- Scene exception, Router cancellation submission BACKPRESSURE, Router acknowledgement BACKPRESSURE and upstream acknowledgement BACKPRESSURE all retain the exact head and retry safely.
- Concurrent `process_next()` calls serialize; no duplicate acknowledgement or cancellation.

## 4. Re-integration verification

Explicitly enumerated test commands only; no repository-wide pytest:

```text
pytest -q tests/test_seat_input_state.py tests/test_input_router.py tests/test_input_fence_coordinator.py tests/test_input_pipeline_integration.py
168 passed

pytest -q tests/test_input_adapters.py tests/test_input_adapter_contracts.py tests/test_input_v2_contracts.py tests/test_interaction_scene.py
76 passed
```

**Total: 244 selected tests across eight explicitly enumerated test files passed.** This includes the complete A3.3 real-owner integration file and the F-01/F-02/F-03 adapter/contract/scene regression files.

All seven F-04 allowlisted Runtime/test files passed `py_compile`. `git diff --check` passed. The prohibited L5/kernel/namespace boundary was not entered; no repository-wide test command was run.

## 5. Phase-closure issue audit

- **F-01 — SeatRef generation vs SeatInputStateOwner instance generation:** ACCEPTED from A3.3.3.1; remains passing in the re-integration set.
- **F-02 — superseded InputStreamRef generation early validation:** ACCEPTED from A3.3.3.3; remains passing in the re-integration set.
- **F-03 — receipt-validation/Router-admission TOCTOU:** ACCEPTED from A3.3.3.5; paired admission reservations remain passing in the re-integration set.
- **F-04 — downstream fence orchestration vs upstream prefix acknowledgement:** **CLOSED within this bounded in-process synthetic boundary** by this slice.
- **Same-DeviceRef sequence overtake:** CLOSED for integrated coordinator path by Seat pending-fence barriers and Router exact reservation. Router already torn down before reservation remains an explicit lifecycle ordering boundary; coordinator reports STALE and does not guess.
- **Direct Owner acknowledgement bypass:** remains a caller responsibility. The generic SeatInputStateOwner API still validates delivered contiguous prefixes, not downstream completion. Integrated consumers must route through this coordinator; no global API enforcement or owner coupling was introduced.
- **No durable recovery claim:** all reservations and pending-head state are in-process only. Process crash/restart, cross-process coordination and lease expiry are out of scope.
- **No additional files/shared contracts were required.** Exact 3 Runtime + 4 test allowlist respected.

## 6. A3.3 end-to-end disposition

The approved bounded synthetic A3.3 interface integration matrix is now **ACCEPTED**: F-01 through F-04 accepted and 244 selected tests across eight explicit files passed. This does not claim production Device Broker, OS input loop, real device, driver, kernel, VM, hardware or cross-process behavior.

The earlier F-02 repository-wide pytest boundary deviation remains separately recorded in `records/TEST_BOUNDARY_DEVIATION_2026-12-08_F02_FULL_PYTEST.md`; it is not acceptance evidence and no further L5 operation was performed.

No commit or push was made.
