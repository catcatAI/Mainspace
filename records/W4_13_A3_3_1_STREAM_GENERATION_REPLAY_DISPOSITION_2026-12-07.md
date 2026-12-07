# W4.13-A3.3.1 — Stream-generation stale replay disposition

**Date:** 2026-12-07  
**Disposition:** OPEN INTERFACE GAP — A3.3.1 remains IN PROGRESS  
**Implementation boundary:** No runtime or shared-contract changes in A3.3.1

## Observed behavior

The full-owner integration test in tests/test_input_pipeline_integration.py (test 18) establishes this sequence:

1. A generation-1 POINTER BEGIN is accepted and captured.
2. Generation-1 POINTER END is accepted and retires that stream.
3. A generation-2 POINTER BEGIN with the same stream ID is accepted and captured.
4. A fresh adapter instance, with no completed-replay cache, receives the old generation-1 projection and its still-retained exact APPLIED SeatInputStateOwner receipt.
5. The adapter validates the retained receipt and submits the old event to InputRouter.
6. InteractionSceneOwner rejects the old stream generation. Adapter returns CANCEL_PENDING and submits/retains the exact Input/2 cancellation to compensate the Router admission.
7. Final Router queue/live-stream/capture state and SceneOwner revision remain unchanged; generation-2 capture remains intact.

This proves fail-closed compensation and final-state preservation. It does not prove stale-generation rejection before Router admission.

## Source inspection

Inspected runtime/seat_input_state.py and runtime/input_adapters.py.

SeatInputStateOwner maintains the non-evictable private high-water map:

- _stream_generation_high[(DeviceRef, stream_id)]

The map is scoped to the exact DeviceRef and stream namespace, consistent with the owner tests for pointer/touch shared stream namespace and device-generation replacement.

Current public read APIs are:

- receipt(device, event_id): exact retained event receipt only.
- snapshot(seat): current aggregate state and active contacts/pointers; it does not expose retired stream-generation high-water.
- read_fences(...): already-emitted cancellation/fence facts; a normally completed END followed by a newer BEGIN does not necessarily produce a fence for the retired generation.

No public read-only API currently exposes the current stream-generation high-water for an exact (DeviceRef, stream_id). Adapter therefore cannot directly distinguish a still-retained old receipt from a receipt whose stream generation has since been superseded.

## Required follow-up capability

A separately scoped owner/adapter interface review should consider a typed, read-only stream-generation validation/query capability keyed by exact DeviceRef and stream_id, returning enough information to distinguish:

- exact current generation;
- older/stale generation;
- unknown stream identity;
- retired device / stale device generation;
- owner lifecycle or unavailable state.

The interface must preserve the existing non-evictable high-water invariant and avoid exposing mutable/private dictionaries. Its concurrency semantics must be explicit: a simple query can reject already-stale replay before Router admission, but cannot eliminate a replacement racing after the query. That race still requires the existing SceneOwner commit validation and exact Router cancellation compensation, unless a later design introduces a safe reservation/validation token protocol.

Do not infer that this follow-up requires a particular API shape before its own scope review. Do not weaken generation high-water, evict identity history, or move SceneOwner mutation ahead of Router admission.

## A3.3.1 boundary and acceptance effect

- No runtime/shared-contract files were changed to address this finding.
- Existing test 18 remains valid evidence of compensation, not early stale rejection.
- A3.3.1 cannot claim the early-rejection property as implemented.
- The gap is explicitly dispositioned for a later scoped interface review; A3.3.1 still needs its remaining test-only stale/capacity/fence permutations and an overall acceptance decision.
