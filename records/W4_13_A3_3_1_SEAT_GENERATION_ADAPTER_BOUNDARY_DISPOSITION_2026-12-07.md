# W4.13-A3.3.1 — Seat generation / Adapter boundary disposition

**Date:** 2026-12-07  
**Disposition:** OPEN RUNTIME INTERFACE DEFECT — no A3.3.1 runtime fix authorized  
**Observed during:** test-only Seat generation replacement continuation  
**Implementation boundary:** tests/test_input_pipeline_integration.py only

## Reproducible owner-level evidence

The passing real-owner integration case test_seat_generation_replacement_fences_all_active_device_streams_in_order establishes:

1. A real SeatInputStateOwner is created with owner identity seat-owner, owner generation 1.
2. The SeatInputStateOwner registers two devices against SeatRef(owner_id=seat-owner, seat_id=seat-0, generation=1).
3. Both devices produce admitted POINTER BEGIN streams, with real Router captures and SceneOwner grants.
4. replace_seat(SeatRef(..., generation=2)) succeeds. It removes both old device contributions and exact event receipts, and emits one ordered SeatStateFence per old stream.
5. A fresh SyntheticInputAdapter instance replays either old projection/receipt pair. Both return STALE before Router statistics or SceneOwner revision change.
6. The old Seat fences are reconciled in order through SceneOwner, Router cancellation/acknowledgement, and SeatInputStateOwner prefix acknowledgement. All old captures, queued deliveries, live streams and fence payloads are removed.

A separate passing capacity test establishes that when two active devices require two fences but the upstream fence ledger has one slot, replace_seat returns BACKPRESSURE atomically. Both receipts, the old Seat snapshot, owner revision, fence generation/read/ack cursors, SceneOwner state and Router state remain unchanged.

## Additional boundary defect found by a controlled experiment

A follow-up experiment attempted to register a newer DeviceRef generation on the replacement SeatRef (generation 2), apply a complete pointer baseline, and route a new POINTER BEGIN through the existing SyntheticInputAdapter.

The new event and receipt were accepted by SeatInputStateOwner. Projection construction was made coherent with the replacement SeatRef. However, SyntheticInputAdapter.route returned STALE before Router admission with reason:

state receipt is not the exact retained APPLIED receipt from the provenance-bound owner

Source inspection of runtime/input_adapters.py shows the relevant predicate compares:

- projection.envelope.provenance.seat.owner_id/generation
- against self.seat_state.owner_id/generation

This conflates the generation of the SeatRef carried by the event with the generation of the SeatInputStateOwner instance. In the controlled case, the SeatRef generation is 2 while the owner instance generation remains 1. The exact retained APPLIED receipt and matching event/device/Seat identities do not overcome this predicate.

This is an observed runtime boundary defect, not an accepted behavior. It means the existing owner can replace a Seat generation and accept new state under that SeatRef, while the Adapter currently rejects the resulting valid event because it treats the SeatRef generation as the owner-instance generation.

## Required follow-up

A separately authorized Adapter/SeatInputStateOwner interface review must distinguish at least:

- SeatInputStateOwner instance identity and lifecycle generation;
- exact SeatRef identity and generation;
- event/receipt binding to that exact SeatRef;
- current SeatRef generation validation after replacement;
- race semantics if Seat replacement occurs between receipt validation and Router admission/SceneOwner commit.

Do not fix this within A3.3.1. Do not simply remove all generation checks. The follow-up must preserve exact owner identity, exact receipt binding, stale SeatRef rejection and fail-closed behavior under replacement races.

## A3.3.1 impact

- Seat replacement itself is tested for multi-device fencing, old receipt removal, fresh-adapter stale replay rejection, ordered downstream reconciliation, and atomic capacity failure.
- New event routing on a newer SeatRef is not accepted by the current Adapter boundary; the exact failure and source predicate are recorded above.
- No runtime/shared-contract changes were made.
- A3.3.1 remains IN PROGRESS. This defect is a separate OPEN interface item alongside the Stream-generation early-stale-rejection gap.
