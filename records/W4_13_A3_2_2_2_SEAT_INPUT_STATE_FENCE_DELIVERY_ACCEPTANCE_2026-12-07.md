# W4.13-A3.2.2.2 — SeatInputStateOwner Fence Delivery/Acknowledgement Acceptance

**Decision:** ACCEPTED  
**Date:** 2026-12-07  
**Architecture:** docs/SEAT_INPUT_STATE_FENCE_DELIVERY.md

## Implemented

Updated only the authorized runtime and test files:

- runtime/seat_input_state.py
- tests/test_seat_input_state.py

Added:

- immutable FenceAckReceipt with exact owner identity/generation and read/ack/state-fence high-water values;
- read_fences(after_generation, limit) with a monotonic delivered high-water, bounded paging and at-least-once retry from the acknowledged cursor;
- acknowledge_fences(through_generation) that accepts only an exact emitted fence generation ending a delivered contiguous prefix;
- reclamation of acknowledged fence facts, releasing capacity for later invalidations;
- read/ack availability after shutdown, allowing final fences to be drained.

The owner does not equate state-fence epoch integers with emitted fence facts. Each invalidation advances the state-fence epoch once before assigning later generations to its emitted stream facts; if there are no active streams, only the epoch advances. These gaps are not acknowledgeable. Contiguity is over the ordered emitted fence-fact stream. Read and acknowledgement do not increment the input-state owner revision.

## Verification

- tests/test_seat_input_state.py: **31 passed**.
- Selected regression suite: **291 passed** across InteractionSceneOwner, input adapter projection, input/2 and input/1 contracts, spatial contracts, InputRouter, SeatInputStateOwner, Shell composition, DisplayMapping, input-routing integration, accessibility action bridge and spatial integration harness.
- py_compile passed for runtime/seat_input_state.py and tests/test_seat_input_state.py.
- git diff --check passed.

The five new tests cover delivered-prefix-only acknowledgement, partial reclamation, capacity recovery, generation gaps, read-cursor skip/replay limits, unchanged state revision and post-shutdown draining.

## Preserved boundaries

No changes to:

- runtime/input_router.py or the A2.1 Input/1 ABI;
- runtime/input_contracts.py or runtime/spatial_contracts.py;
- runtime/input_adapter_contracts.py or runtime/interaction_scene.py;
- FocusPolicy, ShellCompositionCoordinator, WindowManager or DisplayMappingProvider;
- Device Broker, OS/platform services or hardware.

No direct Router handoff/orchestration, IPC, persistence, hardware or L5 test execution was performed. No commit or push was performed.

## Next work

W4.13-A3.2.2.3 — DeviceRef/InputStreamRef generation high-water across retirement.
