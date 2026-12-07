# W4.13-A3.2.1 — InputRouter Compatibility Projection Contract Acceptance

**Decision:** ACCEPTED — additive immutable compatibility contract  
**Date:** 2026-12-07  
**Prerequisite:** W4.13-A3.2.0 ACCEPTED; W4.13-A3.1.1 ACCEPTED  
**Runtime allowlist used:** new `runtime/input_adapter_contracts.py` only  
**Test allowlist used:** new `tests/test_input_adapter_contracts.py` only  
**Hardware/OS access:** NOT AUTHORIZED

## Delivered contract

Added `input-router-projection/1` and immutable `InputRouterCompatibilityProjection`, preserving the exact input/2 event envelope and decision/provenance alongside the legacy A2.1 decision projection.

- Event ID/sequence, provider/device identity and generations, SeatRef and full provenance must match across envelope and decision.
- Requires the exact immutable `ShellCompositionSnapshot`; validates its latest Shell transaction, inner FocusScope ID/generation/revision, and exact DisplayMapping owner generation/revision against the provenance vector.
- Carries the target-owner `OwnerRevisionStamp`; its owner/generation must match the generic target. The A2.1 `source_revision` is projected exclusively from this stamp, never from `decision.provenance.decision.revision`.
- Preserves the original generic `InteractionTargetRef` and target kind in the v2 sidecar. The A2.1 target is only the legacy `(owner_id, target_id, generation)` tuple; no kind inference or Window coercion occurs.
- Maps only KEYBOARD_FOCUS, POINTER_HIT, CAPTURED_POINTER, WHEEL_HIT and TOUCH_HIT. Gesture, text composition and assistive routes are rejected from this first wave.
- Keyboard targets must exist in the exact Shell FocusScope allowed-target set. Composer regions cannot be projected as keyboard focus.
- Spatial routes require exact scene/transaction/mapping/policy bindings, typed hit result and seat pointer-position evidence. Pointer/touch coordinates must match the exact event. Wheel uses a prior same-clock seat pointer sample no older than 100 ms; a wheel event cannot invent its own pointer coordinates.
- Captured pointer requires exact stream and UPDATE/END/CANCEL phase. Touch requires an exact contact stream.
- Non-accepted decisions project without target or target-owner revision. V2 `UPSTREAM_STATE_LOSS` has no lossy input/1 cancellation enum mapping; `ProjectionCancellation.to_input1_reason()` returns `None` for that reason.
- `to_legacy_decision()` creates the unchanged A2.1 `InputRoutingDecision`. The module does not call or mutate InputRouter.

## Verification

Selected combined regression: **248 passed** across input/1 contracts, input/2 contracts, spatial contracts, FocusPolicy, the new projection contracts, A2.1 InputRouter, legacy input-routing, DisplayMapping, Shell Composition, accessibility action bridge and spatial integration harness.

`py_compile runtime/input_adapter_contracts.py` passed. `git diff --check` passed. A new test passes the projected decision through the unchanged A2.1 InputRouter and verifies its delivery retains the target-owner revision (19), while the distinct decision-authority revision (77) remains only in v2 provenance.

`runtime/input_router.py`, existing input/1/input/2/spatial contracts, Shell, FocusPolicy and DisplayMapping owner behavior were not modified in this slice.

## Explicit limits

This is a pure in-process immutable contract, not an adapter implementation or serialized wire ABI. `SpatialPointEvidence` is trusted owner-supplied evidence; no pointer-state owner exists yet. No SeatInputStateOwner, InteractionSceneOwner, hit-test algorithm, capture-grant authority, snapshot collection/retry coordinator, real provider, Device Broker, OS input service, udev/logind/libinput, device node, driver, firmware, VM or hardware was used or implemented. Capture grant authority remains future InteractionSceneOwner work. No production OS integration is claimed.

## Next

**W4.13-A3.2.2.0 — SeatInputStateOwner scope review.** Static/API review only: define state ownership, per-device contributions, seat aggregate semantics, key/button multi-device holds, touch contact identity, generation fencing, complete/UNKNOWN baseline, upstream resync, disconnect/revoke, receipts and bounded capacities. Do not implement the owner until that scope review is accepted.
