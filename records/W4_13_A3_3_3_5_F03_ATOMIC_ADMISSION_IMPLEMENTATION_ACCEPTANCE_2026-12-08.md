# W4.13-A3.3.3.5 — F-03 Atomic Admission Reservation Implementation Acceptance

Date: 2026-12-08  
Status: **ACCEPTED within the bounded in-process synthetic Adapter boundary**  
Authorization: exact three Runtime + four test-file allowlist approved by the user  
Commit/push: none

## 1. Objective and accepted boundary

Close the confirmed F-03 time-of-check/time-of-use gap between Adapter validation of an exact SeatInputStateOwner receipt and InputRouter admission. A valid receipt must not remain admissible after a conflicting SeatRef, DeviceRef, ProviderRef or InputStreamRef transition has overtaken it.

This slice changes only:

- Runtime:
  - `runtime/seat_input_state.py`
  - `runtime/input_router.py`
  - `runtime/input_adapters.py`
- Tests:
  - `tests/test_seat_input_state.py`
  - `tests/test_input_router.py`
  - `tests/test_input_adapters.py`
  - `tests/test_input_pipeline_integration.py`

No Input/1 or Input/2 shared contract changes; no other Runtime/test files; no hardware, OS device, kernel, VM, driver, cross-process or durable journal integration.

## 2. Implemented protocol

### SeatInputStateOwner reservation

- Adds immutable `SeatAdmissionReservation` and typed `SeatAdmissionResult`.
- Reservation binds exact OwnerIdentityStamp, SeatRef, DeviceRef, event ID/sequence, optional stream ID/generation and optional prior-pointer mapping.
- Acquisition occurs under the Seat owner lock and revalidates the exact retained APPLIED receipt, exact seat and current device sequence. Stream reservations also revalidate the retained stream high-water/current stream identity.
- WHEEL preserves its prior-pointer-sample evidence path: reservation verifies the exact retained pointer sample event ID/sequence/mapping even when unrelated later events have advanced the device sequence.
- One outstanding reservation per DeviceRef. This is bounded by the Owner's active-device capacity; no eviction or time-based expiry.
- Conflicting same-device event/resync/disconnect, DeviceRef replacement, ProviderRef generation replacement, SeatRef replacement, relevant mapping invalidation and shutdown are rejected/deferred while held. Independent sibling DeviceRefs continue.
- Release requires the exact token from the exact Owner instance; foreign and repeated release fail closed.

### InputRouter reservation

- Adds immutable `RouterAdmissionReservation`, bound to exact DeviceRef, event ID/sequence, event fingerprint, full immutable routing decision, optional stream and target/mapping/shell-scope revision identities.
- Acquisition validates exact registered provider/device, sequence/replay preconditions, stream transition, decision freshness and bounded owner/mapping/scope capacity under the Router lock.
- Token-bound `accept_reserved` is additive; legacy `accept` remains compatible but cannot bypass an outstanding reservation for that DeviceRef.
- Reservation conflicts with provider/device replacement or disconnect, same-stream cancellation/capture invalidation, mapping/target/scope invalidation, cancellation submission/acknowledgement and conflicting queue drain. Token-authorized capture grant, exact cancellation compensation and acknowledgement remain possible.
- One outstanding reservation per DeviceRef, bounded by Router device capacity. Token IDs are monotonic per Router instance and never reused.

### Adapter transaction coordinator

- Serializes route/pending-cancellation bookkeeping with an Adapter-local RLock so bounded cancellation capacity cannot be double-allocated by concurrent routes.
- Acquires reservations in fixed order: SeatInputStateOwner, then InputRouter. It does not nest locks across owners.
- Acquires both after receipt/stream inspection but before Scene preparation; each owner independently revalidates its exact state under its own lock, closing the earlier query-to-admission gap.
- Holds both reservations through token-bound Router admission and exact Scene commit.
- Releases in reverse order on pre-admission rejection, backpressure, successful Scene commit and preparation/commit exceptions where no downstream admission needs compensation.
- If Scene commit/capture grant fails or raises after Router admission, exact cancellation compensation is submitted using the Router token. Both tokens transfer into one bounded Adapter pending-cancellation record, including when cancellation submission backpressures/raises.
- Retry uses the same exact cancellation and Router token. Tokens are released only after caller-confirmed downstream reconciliation and successful Router cancellation acknowledgement. Ack BACKPRESSURE/exception retains both tokens for ack-only retry.
- Exact completed-event replay remains DUPLICATE and does not reserve/admit/commit a second time.

## 3. Deterministic race results

The former Seat, Device, Provider and InputStreamRef race tests now assert that conflicting mutations return BACKPRESSURE while the Adapter transaction owns its reservations. The exact receipt remains retained and Router/Scene receive only the intended current event. Once the transaction completes and releases tokens, the same mutation succeeds.

Additional coverage verifies:

- Same-device later event/resync/disconnect and Seat replacement are held; an independent sibling DeviceRef continues.
- Router legacy admission, provider/device replacement, target invalidation and queue drain cannot bypass a held token.
- Router reservation rejects a changed event payload even when event ID/sequence are reused; the exact event succeeds.
- Cancellation submission BACKPRESSURE, retry, downstream acknowledgement and Router acknowledgement BACKPRESSURE retain exact token ownership until final acknowledgement.
- WHEEL can reserve its exact prior pointer sample after unrelated later device sequence advancement; relevant mapping invalidation is blocked until release.
- Exact, foreign and duplicate token release behavior.

## 4. Verification

Explicitly enumerated four-file test command only:

```text
pytest -q tests/test_seat_input_state.py tests/test_input_router.py tests/test_input_adapters.py tests/test_input_pipeline_integration.py
166 passed
```

The seven allowlisted Runtime/test files passed `py_compile`. `git diff --check` passed.

No repository-wide pytest was run in this slice. The earlier F-02 test-boundary deviation remains separately documented and is not evidence for this acceptance.

## 5. Phase-closure issue audit

- **F-03:** confirmed atomic-admission TOCTOU gap — **CLOSED within this bounded in-process synthetic Adapter boundary**.
- **Reservation scope:** each owner has its own bounded logical reservation; no cross-owner nested lock or atomic multi-lock claim is made. Fixed acquisition order plus independent owner-side revalidation and mutation guards establishes the required serialization.
- **WHEEL:** retained prior-pointer-sample path needed a distinct exact sample reservation because its evidence receipt can precede unrelated later device events. This is now explicitly bound to the retained pointer sample identity and mapping.
- **F-04:** still open and intentionally not implemented here. SeatInputStateOwner acknowledgement remains an owner-level delivered-prefix operation; the orchestration caller must still guarantee Scene reconciliation → Router cancellation submission → Router acknowledgement → upstream prefix reclamation.
- **Crash/restart:** reservations are in-process only. No lease timeout, crash recovery, persistence or cross-process fencing is claimed.
- **Scene:** SceneOwner retains its own exact revision validation. Scene changes can still make a prepared candidate stale; Adapter then uses token-authorized Router cancellation compensation and retains both reservations until downstream acknowledgement.
- **No extra files or shared contracts were needed.** The exact 3 Runtime + 4 test allowlist was respected.

## 6. Next step

A3.3.3.5 is ACCEPTED. Next candidate is a separate F-04 fence-orchestration static scope review and implementation proposal. It must define and test one bounded head-of-line coordinator for Scene reconciliation, Router cancellation submission, Router cancellation acknowledgement and only then upstream contiguous fence-prefix reclamation.

A3.3 end-to-end interface acceptance remains **BLOCKED** until F-04 is separately implemented/accepted and the approved integration matrix is rerun. No commit or push was made.
