# W4.13-A3.2.4.0 — First-wave Input Adapter Readiness Review

**Decision:** ACCEPTED — static readiness review only  
**Date:** 2026-12-07  
**Architecture:** docs/INPUT_ADAPTER_IMPLEMENTATION_SCOPE.md

## Review result

The accepted first-wave KEY/POINTER/WHEEL/basic TOUCH adapters can consume the current Input/2 envelope, compatibility projection, SeatInputStateOwner, InteractionSceneOwner and additive Router V2 cancellation control. However, the existing InteractionSceneOwner combines read/validation with sequence mutation in resolve_pointer_capture() and resolve_touch_binding(). Pointer capture grant publication also has no exact rollback method if the downstream Router grant fails.

This creates cross-owner partial-commit risk:
- resolving a scene binding before Router admission can advance the scene sequence while Router returns BACKPRESSURE;
- publishing a scene capture grant before Router grant admission can leave a dangling scene grant;
- routing first requires a read-only preview and an exact later commit/release boundary.

A3.2.4 implementation is therefore blocked pending W4.13-A3.2.3.2 — InteractionSceneOwner adapter preview/commit/rollback seam.

The review also freezes:
- KEY only uses exact FocusPolicy current target and Shell FocusScope; Composer regions are not keyboard focus.
- POINTER BEGIN/uncaptured input uses fresh hit test; captured UPDATE/END/CANCEL keeps exact target.
- WHEEL requires a same-seat, same-mapping, same-clock, strictly prior pointer sample no older than 100 ms; UNKNOWN pointer baseline defers.
- TOUCH BEGIN binds one exact target to one exact stream/contact generation; later events never retarget.
- State owner APPLIED receipts must be reused on retry; never fabricate or reapply state.
- Router V2 cancellation and upstream seat/scene fences are acknowledged only after all downstream operations succeed.
- No hardware/provider authentication/VM access.

## Evidence and scope

Static review inspected:
- runtime/input_adapter_contracts.py
- runtime/input_contracts.py
- runtime/seat_input_state.py
- runtime/interaction_scene.py
- runtime/input_router.py
- runtime/focus_policy.py
- tests/test_input_adapter_contracts.py
- tests/test_seat_input_state.py
- tests/test_interaction_scene.py
- tests/test_input_router.py

No runtime/test code was changed and no tests were run in this scope-review slice. The previously accepted owner/projection/Router suites remain their own evidence. No shared contracts, OS, VM or hardware changes.

## Next

W4.13-A3.2.3.2 — InteractionSceneOwner adapter preview/commit/rollback seam.
