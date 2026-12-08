# W4.13-A3.3.3.2 — F-02 Stream-Generation Inspection Static Scope Review

**Date:** 2026-12-07  
**Disposition:** STATIC SCOPE REVIEW COMPLETE — proposed allowlist; implementation not authorized  
**Parent design:** records/W4_13_A3_3_2_INTERFACE_BOUNDARY_DESIGN_2026-12-07.md  
**Prerequisite:** F-01 accepted in records/W4_13_A3_3_3_1_F01_IDENTITY_IMPLEMENTATION_ACCEPTANCE_2026-12-07.md  
**Review boundary:** Source/API inspection and test inventory only; no Runtime/shared-contract/test changes

## 1. Finding and source evidence

SeatInputStateOwner already retains _stream_generation_high[(DeviceRef, stream_id)] as a non-evictable bounded high-water. apply_event() checks a new BEGIN against it and advances it only after the event candidate passes validation. Active streams are represented separately in _DeviceState.contacts and _DeviceState.pointer_streams.

The high-water is private. receipt(device, event_id) returns an exact retained receipt but does not establish that the stream generation remains current. snapshot() exposes aggregate active state but not retired stream-generation identity. SyntheticInputAdapter currently validates the exact retained APPLIED receipt and then proceeds to Scene preparation and Router admission without inspecting stream-generation state.

The existing test test_stream_generation_replacement_rejects_old_projection_after_real_end_and_new_begin demonstrates the gap: the old BEGIN receipt remains retained after its END and a newer BEGIN; a fresh Adapter does not reject it at the state-owner boundary. Router/Scene rejection and exact cancellation compensate later, but that is not early stale rejection. The deterministic race test test_stream_generation_replacement_between_adapter_receipt_check_and_router_admission_is_not_atomic is a separate F-03 race.

## 2. Important semantic correction: event application precedes Adapter inspection

The Adapter receives a receipt **after** SeatInputStateOwner.apply_event() has already applied the event. Therefore inspection must describe post-application state:

- A successful BEGIN has already advanced the high-water and installed the stream as active. Adapter inspection should observe CURRENT_ACTIVE, not NEWER_CANDIDATE.
- A successful UPDATE leaves the exact generation active; inspection should observe CURRENT_ACTIVE.
- A successful END/CANCEL has already removed the stream from the active map. It remains admissible only if inspection proves that this exact generation was retired by this exact terminal event (event ID and sequence), not merely because the generation is inactive.
- If resync or another upstream fence retired the stream, a previously retained END/CANCEL receipt must not be mistaken for a valid terminal transition.
- If a newer BEGIN advanced the high-water, any older retained receipt is SUPERSEDED and must fail before Scene/Router mutation.
- WHEEL is stateless at the event level and has no event.stream; it continues to rely on exact prior pointer-sample evidence and is outside this query.

This corrects a limitation in the broad A3.3.2 wording “END/CANCEL require exact active generation”: after Owner applies END/CANCEL, the stream is no longer active. Safe post-application validation requires exact terminal-retirement proof.

## 3. Proposed typed read-only inspection contract

Add a frozen result value and enum in runtime/seat_input_state.py (names are proposals):

StreamGenerationStatus:
- OWNER_CLOSED
- DEVICE_INACTIVE
- STREAM_UNSEEN
- SUPERSEDED
- NEWER_CANDIDATE
- CURRENT_ACTIVE
- CURRENT_ENDED
- CURRENT_FENCED
- CURRENT_RETIRED_UNCLASSIFIED (defensive fail-closed state)

StreamGenerationInspection should carry detached immutable values:
- exact OwnerIdentityStamp;
- exact DeviceRef, stream_id and requested generation;
- retained high-water generation (or None);
- exact active InputStreamRef when active;
- status;
- exact terminal event ID, sequence and terminal phase when retired by END/CANCEL;
- Owner revision observed under the same lock.

Add read-only SeatInputStateOwner.inspect_stream_generation(device, stream_id, generation). Validate typed DeviceRef, bounded non-empty stream ID and positive integer generation. Under the existing Owner lock inspect _closed, exact active DeviceRef, non-evictable high-water and active stream maps. Never return mutable dictionaries, _DeviceState references, or a capability that advances/resets identity.

### Retirement evidence required

The current code retains only generation high-water and active maps. That is insufficient to distinguish a stream ended by its exact END/CANCEL from one retired by resync/upstream fencing after an old terminal receipt was minted.

Within the existing bounded stream-identity capacity, retain one current-generation retirement fact per (DeviceRef, stream_id):
- active generation (derivable from active maps);
- exact terminal END/CANCEL event ID, sequence and phase; or
- fenced retirement marker.

On accepted BEGIN, establish the new current generation and clear prior-generation retirement metadata. On accepted END/CANCEL, record exact terminal receipt identity. In _fence_device_locked(), mark every fenced stream generation CURRENT_FENCED before active state is cleared. Device removal remains DEVICE_INACTIVE. Do not evict/recycle this metadata independently of _stream_generation_high; existing stream identity capacity bounds the combined identity lifetime. Failed preflight/invalid events must not partially update high-water or retirement metadata.

## 4. Adapter phase-specific admission rules

Modify SyntheticInputAdapter.route() after exact APPLIED receipt/SeatRef/Owner identity validation and before Scene preparation or Router admission:

| Event phase | Required inspection |
|---|---|
| POINTER/TOUCH BEGIN | CURRENT_ACTIVE and exact active stream equals envelope stream |
| POINTER/TOUCH UPDATE | CURRENT_ACTIVE and exact active stream equals envelope stream |
| POINTER/TOUCH END/CANCEL | CURRENT_ENDED, exact stream generation, terminal event ID and sequence equal envelope event |
| SUPERSEDED, CURRENT_FENCED, DEVICE_INACTIVE, OWNER_CLOSED, STREAM_UNSEEN, NEWER_CANDIDATE or CURRENT_RETIRED_UNCLASSIFIED | Fail closed as AdapterStatus.STALE (malformed identity may be REJECTED) |

The superseded-BEGIN replay must return STALE before Scene preparation, router.accept(), cancellation compensation or downstream mutation. Keep exact retained-receipt equality and all F-01 identity checks.

The query is read-only and does not reserve the identity. A concurrent generation advance can still occur after inspection and before Router admission. This remains F-03; do not claim F-02 closes TOCTOU or add a second lookup as a purported atomicity fix.

## 5. Exact proposed implementation allowlist

### Runtime (2 files)
1. runtime/seat_input_state.py
   - Add typed inspection status/result values and inspect_stream_generation().
   - Add bounded current-generation retirement metadata tied to exact (DeviceRef, stream_id) high-water.
   - Update only accepted BEGIN, accepted END/CANCEL and _fence_device_locked() retirement bookkeeping.
   - Preserve high-water, event sequence, receipt retention, fence capacity, resync, device replacement/disconnect and snapshot semantics.
2. runtime/input_adapters.py
   - Add phase-specific inspection in SyntheticInputAdapter.route() after exact receipt/Owner/SeatRef checks and before Scene prepare/Router admission.
   - Preserve Router/Scene order, cancellation compensation, completion cache and F-01 bindings.
   - Do not implement reservation, lock nesting or F-03 retries.

### Tests (3 files)
1. tests/test_seat_input_state.py
   - Typed result validation; exact active/current generation; unseen stream; newer candidate; superseded generation; ended-by-exact-event; fenced-by-resync; inactive/retired DeviceRef; owner closed; read-only/no revision change; non-evictable capacity; POINTER/TOUCH shared namespace; metadata bounded by existing stream-identity capacity.
2. tests/test_input_adapters.py
   - Reject superseded/fenced/inactive/unknown stream evidence before Router/Scene mutation; accept current BEGIN/UPDATE; accept exact current END/CANCEL only when terminal event ID/sequence match; reject old terminal receipt after resync; WHEEL path unchanged.
3. tests/test_input_pipeline_integration.py
   - Change the fresh-Adapter old-BEGIN-after-END/new-BEGIN expectation from late CANCEL_PENDING to early STALE, with unchanged Router stats, Scene revision and pending-cancellation ledger.
   - Add end-to-end POINTER and TOUCH terminal acceptance; resync-fenced old terminal receipt rejection; unknown/inactive Owner/device fail-closed.
   - Preserve all A3.3.1 and F-01 cases.
   - Keep the existing F-03 stream-generation injection race separate and explicitly do not assert it is fixed by query-only F-02.

No other Runtime or test file is authorized. If another consumer is discovered, stop and report the exact symbol/callsite; do not silently expand the allowlist.

## 6. Acceptance matrix

- Current accepted BEGIN and UPDATE: inspection reports exact active generation; Adapter routes.
- Exact accepted END/CANCEL: inspection reports current generation retired by that exact event; Adapter routes terminal transition.
- Old retained BEGIN after END plus newer BEGIN: SUPERSEDED; Adapter returns STALE before Router/Scene mutation.
- Old retained END/CANCEL after resync/upstream fence: CURRENT_FENCED; Adapter returns STALE.
- Current generation ended by an unrelated terminal event: terminal event ID/sequence mismatch; Adapter returns STALE.
- Unknown stream identity, newer candidate without an applied receipt, closed Owner, inactive/retired DeviceRef: fail closed.
- Exact DeviceRef keying: another DeviceRef's same stream ID/generation cannot satisfy query.
- Capacity exhaustion for a new stream identity: existing BACKPRESSURE and atomicity semantics remain unchanged.
- POINTER and TOUCH continue sharing (DeviceRef, stream_id) namespace.
- WHEEL without event.stream retains its prior-pointer-sample path.
- Inspection does not mutate Owner revision, receipts, high-water, fences or active state.
- Query-to-Router race remains reproducible and assigned to F-03 reservation.

## 7. Explicit exclusions

- No F-03 admission reservation, commit-time validation or lock-order changes.
- No F-04 fence reconciliation coordinator.
- No Router/Scene contract or behavior changes.
- No Input/1 or Input/2 shared-contract changes.
- No hardware, Device Broker, OS device-node, driver or physical-device access.
- No durable/cross-process stream identity or retirement journal.
- No commit or push.

## 8. Disposition

**A3.3.3.2 static scope review COMPLETE. Proposed implementation allowlist: two Runtime files + three test files. Implementation is NOT AUTHORIZED by this review.** Next step is one consolidated authorization for this exact allowlist. F-03 and F-04 remain separate later slices.

