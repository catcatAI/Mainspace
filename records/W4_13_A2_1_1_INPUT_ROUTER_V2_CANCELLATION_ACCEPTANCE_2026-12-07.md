# W4.13-A2.1.1 — InputRouter Input/2 Cancellation Fence Acceptance

**Decision:** ACCEPTED  
**Date:** 2026-12-07  
**Architecture:** docs/INPUT_ROUTER_OWNER_ARCHITECTURE.md §8

## Implemented

Only the authorized files changed:

- runtime/input_router.py
- tests/test_input_router.py

Added:
- cancel_stream_v2(InputStreamCancellationV2) with typed ReceiptStatus;
- cancellation_v2(stream) returning the exact retained V2 control fact;
- acknowledge_cancellation_v2(stream) reclaiming the full control fact only after downstream fence work completes, while retaining a compact generation/digest high-water for exact duplicate/conflicting replay detection;
- a bounded V2 cancellation ledger separate from Input/1 StreamCancellation;
- exact live stream/capture invalidation and removal of queued DeliveryIntent values for the exact stream;
- pre-BEGIN cancellation, which advances stream generation high-water and prevents the cancelled generation from being admitted later;
- exact replay as DUPLICATE and changed-content replay as REJECTED;
- late old-generation cancellation as STALE without affecting newer active stream;
- future-generation cancellation cannot skip an older live stream;
- stale ingress-sequence rejection and fail-closed bounded capacity.

UPSTREAM_STATE_LOSS remains InputCancellationReasonV2.UPSTREAM_STATE_LOSS and is never mapped to Input/1 OWNER_LOST or EXPLICIT. The full SeatRef is preserved unchanged. The Router validates connected exact DeviceRef, seat_id correspondence and ingress sequence against its accepted device sequence; it does not authenticate or independently resolve SeatRef owner/generation.

Input/1 InputEvent, StreamCancellation, CancellationReason, cancel_stream() and cancellation() are unchanged. V2 cancellation never fabricates an END/CANCEL InputEvent and does not mutate device event sequence/receipt state.

## Verification

- tests/test_input_router.py: **30 passed**.
- Selected input/router/spatial/cross-owner regression suite: **311 passed**.
- py_compile passed for runtime/input_router.py and tests/test_input_router.py.
- git diff --check passed.

Ten new tests cover exact control retention, Input/1 separation, duplicate/conflicting replay, pre-BEGIN generation fencing, old/new generation ordering, exact queue removal, stale ingress, bounded backpressure atomicity, disconnect cleanup and acknowledged-fact reclamation.

## Preserved boundaries

No shared Input/1 or Input/2 contracts changed. No SeatInputStateOwner, InteractionSceneOwner, adapter, FocusPolicy, Shell, WindowManager, DisplayMapping, Device Broker, OS, VM or hardware changes. No provider authentication, persistence or production input service is claimed. No commit or push.

## Next

W4.13-A3.2.4 — first-wave synthetic KEY/POINTER/WHEEL/basic TOUCH adapters.
