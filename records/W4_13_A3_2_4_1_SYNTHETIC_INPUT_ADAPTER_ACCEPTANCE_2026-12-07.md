# W4.13-A3.2.4.1 — First-wave Synthetic Input Adapter Acceptance

**Date:** 2026-12-07  
**Decision:** ACCEPTED — bounded admission/commit coordinator reference  
**Allowlist:** runtime/input_adapters.py, tests/test_input_adapters.py

## Delivered

- Added SyntheticInputAdapter for KEY, POINTER, WHEEL and basic TOUCH route projections.
- Requires a fully validated immutable InputRouterCompatibilityProjection and the exact retained StateStatus.APPLIED receipt from the provenance-bound SeatInputStateOwner.
- KEY routes as a resolved keyboard-focus decision; POINTER routes spatial events and performs capture as a two-owner transaction (Router admission, Router CaptureLease, then exact SceneOwner grant commit); WHEEL uses the exact retained APPLIED receipt for its prior pointer sample because SeatInputStateOwner deliberately does not treat WHEEL as a stateful modality; TOUCH BEGIN commits a prepared stable binding only after Router admission; captured POINTER and active TOUCH commit exact existing binding only after admission.
- Scene candidates/previews are acquired before Router admission; every mutating scene commit follows successful Router admission.
- A bounded exact-completion ledger prevents successful event replay from repeating downstream commits.
- Streamed events reserve pending-cancellation capacity before Router admission; capacity exhaustion fails closed before queue/stream mutation.
- Router BACKPRESSURE/DEFERRED/STALE/REJECTED outcomes are surfaced without scene commit.
- If a downstream scene/capture commit fails after Router admission, emits an exact InputStreamCancellationV2. Cancellation facts are bounded and retained; even an accepted Router cancellation is not acknowledged/reclaimed until the caller explicitly confirms downstream reconciliation. Cancellation ledger exhaustion fails closed before submitting an unretainable control.
- Legacy InputRouter Input/1 API and all upstream owners/contracts remain unchanged.

## Explicit interface boundary

This first slice is an admission/transaction coordinator, not the complete decision engine. The caller must first apply the event (or obtain the retained exact APPLIED receipt for a WHEEL pointer sample), obtain the exact current FocusPolicy/Shell/DisplayMapping/InteractionScene evidence, perform the appropriate hit-test or captured-binding preview, and construct the validated projection. The adapter verifies the exact retained state receipt, admits the unchanged event/decision into InputRouter, and performs the required post-admission SceneOwner transaction. It does not synthesize focus decisions, discover providers, or hit-test using guessed state.

The cancellation acknowledgement API requires an explicit downstream_reconciled=True assertion from the orchestrating caller. The adapter does not fabricate SeatStateFence facts. The caller must deliver genuine upstream fences to downstream owners before reclaiming cancellation facts.

## Verification

- tests/test_input_adapters.py: **8 passed** (including exact adapter replay without repeating downstream commit).
- tests/test_interaction_scene.py: **45 passed**.
- Selected input/adapter/contracts/router/seat-state/Shell/display/accessibility/integration regression suite: **335 passed**.
- Targeted py_compile and git diff --check: passed.

## Limits / next

This is deterministic synthetic in-process reference code. It does not provide a production orchestrator, autonomous focus/hit-test resolver, provider authentication, durable transaction, IPC, native OS input, libinput/evdev/HID integration, VM or hardware support. It does not yet constitute complete end-to-end acceptance of all POINTER/TOUCH stream failure/recovery combinations; those belong to W4.13-A3.3 test-only integration acceptance.

**Next:** W4.13-A3.3 — test-only integration acceptance across accepted owners, projections, adapters and InputRouter.


## Post-acceptance hardening revalidation

The adapter implementation was tightened to prepare/read scene candidates before Router admission, cache exact completed adapter replays, and reserve a cancellation-ledger slot before admitting any streamed event. A new focused test verifies cancellation-ledger exhaustion does not admit the event. Updated verification: 8 adapter tests and 335 selected input/adapter/contracts/router/seat-state/Shell/display/accessibility/integration regression tests passed; py_compile and git diff --check passed.
