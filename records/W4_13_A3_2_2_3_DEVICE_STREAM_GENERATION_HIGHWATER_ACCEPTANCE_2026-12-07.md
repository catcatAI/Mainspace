# W4.13-A3.2.2.3 — DeviceRef/InputStreamRef Generation High-water Acceptance

**Decision:** ACCEPTED  
**Date:** 2026-12-07  
**Architecture:** docs/SEAT_INPUT_STATE_GENERATION_HIGHWATER.md

## Implemented

Only the existing authorized files were changed:

- runtime/seat_input_state.py
- tests/test_seat_input_state.py

Added bounded, non-evictable generation high-water ledgers:

- exact (ProviderRef, device_id) → highest successfully registered DeviceRef generation;
- exact (DeviceRef, stream_id) → highest successfully accepted BEGIN generation, shared across POINTER and TOUCH.

Device generations remain stale after disconnect, seat replacement and provider replacement. Provider owner/id generation high-water continues to prevent rollback to retired provider generations. Stream generations remain stale after END/CANCEL/resync/revocation; a later stream lifetime must advance generation. Exact DeviceRef replacement creates a new stream namespace. Simultaneous reuse of one stream ID across active POINTER and TOUCH modalities on the same DeviceRef is rejected.

Default caps are 128 device identities and 256 stream identities. Callers may lower but not raise these hard limits. Unknown identities at capacity receive BACKPRESSURE without eviction; a known identity may advance its own generation. Capacity checks precede mutation.

## Verification

- tests/test_seat_input_state.py: **39 passed**.
- Selected input/router/spatial/cross-owner regression suite: **301 passed**.
- py_compile passed for runtime/seat_input_state.py and tests/test_seat_input_state.py.
- git diff --check passed.

Eight new tests cover device and stream retirement high-water, provider-generation replacement, seat replacement, END/CANCEL/resync, shared modality stream namespace, capacity/backpressure atomicity, exact DeviceRef scoping and constructor hard caps.

## Preserved boundaries

No changes to Input/1 or Input/2 shared contracts, InputRouter, adapter projection, InteractionSceneOwner, FocusPolicy, Shell, WindowManager, DisplayMapping, Device Broker, OS/platform services or hardware. No persistence across owner restart, provider authentication, Router cancellation orchestration, VM or hardware validation is claimed. No commit or push.

## Next

W4.13-A2.1.1 — lossless InputStreamCancellationV2 control path in InputRouter.
