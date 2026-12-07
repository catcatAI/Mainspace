# W4.13-A3.2.2.2 — SeatInputStateOwner Fence Delivery and Acknowledgement

**Status:** ACCEPTED  
**Owner implementation:** runtime/seat_input_state.py  
**Tests:** tests/test_seat_input_state.py  
**Baseline:** docs/SEAT_INPUT_STATE_OWNER_SCOPE.md

## 1. Purpose

A3.2.2.1 already emits immutable SeatStateFence facts when an active pointer/touch stream is invalidated by resync, sequence gap, disconnect, provider/device replacement, seat replacement, mapping invalidation or shutdown. Before this slice, the owner retained those facts in a bounded list but had no safe way to reclaim delivered facts.

A3.2.2.2 adds an at-least-once delivery cursor and a contiguous acknowledge-through operation. The owner retains every unacknowledged fence. It never assumes that a read means the adapter completed downstream cancellation.

## 2. Public API

### read_fences(after_generation=None, limit=None)

Returns an immutable tuple of SeatStateFence facts in ascending fence-generation order.

- The default cursor starts at acknowledged_fence_generation, so retries can re-read the full unacknowledged prefix.
- An explicit cursor supports paging; the caller normally passes the last returned fence_generation.
- The cursor must not precede the acknowledged high-water or exceed the delivered read high-water.
- limit defaults to min(64, configured max_fences); explicit limits above the configured cap are rejected.
- Reading advances read_fence_generation to the last returned fence. It does not remove facts or increment the input-state owner revision.

The owner exposes fence_generation, read_fence_generation and acknowledged_fence_generation as read-only high-water properties. The fences property returns currently retained unacknowledged facts.

### acknowledge_fences(through_generation)

Returns immutable FenceAckReceipt containing exact owner identity/generation, status, owner revision, current state-fence epoch, delivered high-water and acknowledged high-water.

The operation:

1. Rejects an acknowledgement beyond the delivered read high-water.
2. Requires through_generation to equal an actual emitted SeatStateFence generation.
3. Reclaims only the ordered prefix of retained fence facts ending at that exact generation.
4. Returns DUPLICATE for the current acknowledged high-water and STALE for a value below it.
5. Does not increment owner revision or mutate any input-state contribution.

The owner advances the state-fence epoch once for each invalidation, then assigns subsequent increasing generations to the individual emitted stream-fence facts. Therefore integer gaps may represent the invalidation epoch itself; when no stream exists, the epoch is the only generation advance. These non-emitted epoch values are not acknowledgeable fence facts. Contiguity is defined over the ordered emitted fence-fact stream, not every integer.

## 3. Lifecycle and capacity

The 256-entry cap now applies to outstanding unacknowledged fence facts. Acknowledgement reclaims the acknowledged prefix and makes that capacity available to future invalidations. No automatic FIFO eviction is permitted.

If a new transition would exceed the outstanding-fence cap, it returns BACKPRESSURE before mutation. Existing state, active streams and all unacknowledged fence facts remain unchanged.

Fence reading and acknowledgement remain available after shutdown. This permits the adapter to drain final SHUTDOWN facts after the state owner has stopped accepting new input.

## 4. Adapter ordering

The owner only records the fact. It does not call InputRouter or InteractionSceneOwner.

The future adapter must:

1. Read the exact SeatStateFence.
2. Apply the corresponding exact stream invalidation to every required downstream owner.
3. Wait for those operations to succeed.
4. Acknowledge only the contiguous delivered prefix whose downstream work is complete.

UPSTREAM_STATE_LOSS remains a distinct v2 cancellation reason and must not be translated into an ordinary Input/1 END/CANCEL event. Scene-owner fence delivery and Router cancellation remain separate ordered operations.

## 5. Verification

Five new focused tests extend the SeatInputStateOwner suite to 31 passing tests. They cover delivered-prefix acknowledgement, partial prefix reclamation, capacity recovery after acknowledgement, non-acknowledgeable generation gaps, cursor skip/replay bounds, revision stability and draining final fences after shutdown.

The selected cross-owner/input/router regression suite is recorded in the A3.2.2.2 acceptance record. No shared contracts, InputRouter, InteractionSceneOwner, FocusPolicy, Shell/WindowManager, DisplayMapping, OS or hardware code is changed by this slice.
