# W4.13-A3.2.2.1 — SeatInputStateOwner Synthetic Reference Acceptance

**Decision:** ACCEPTED — bounded in-process synthetic reference owner  
**Date:** 2026-12-07  
**Implementation allowlist:** runtime/seat_input_state.py, tests/test_seat_input_state.py  
**Shared contracts / A2.1 InputRouter:** unchanged  
**Provider authentication / platform / hardware:** not implemented or verified

## Delivered

Added SeatInputStateOwner as an independent, single-lock in-process owner of per-device input state contributions and per-seat aggregate snapshots.

- Exact SeatRef, ProviderRef and DeviceRef generation binding; immutable DeviceInputProfile with explicit KEYBOARD/POINTER/TOUCH participation and one pointer ID.
- Per-device keyboard key sets, pointer button snapshots and pointer samples, exact touch contact-to-InputStreamRef bindings; cross-device key/button union and fail-closed aggregate modality validity.
- Immutable detached snapshots, typed state/control/resync receipts, monotonic owner revision and typed stream cancellation/fence facts.
- Complete baselines replace the device contribution; UNKNOWN clears it. Resync fences and clears every declared modality before applying supplied complete baselines; omitted modalities remain UNKNOWN.
- Non-empty COMPLETE touch baselines are rejected because ModalityBaseline.active_items cannot carry exact stream generations. COMPLETE-empty/UNKNOWN touch baselines remain supported.
- Per-device sequence high-water and bounded event fingerprint receipts; duplicate, altered replay, stale sequence and sequence-gap fencing behavior.
- Wheel pointer sample lookup enforces exact mapping, same clock domain, strictly earlier timestamp, 100 ms maximum age, different event ID and deterministic ascending identity tie-break.
- Disconnect, provider/device generation replacement, seat replacement, mapping invalidation and shutdown invalidate owned state and emit typed stream fences where exact active streams exist.
- Hard resource limits cannot be raised by constructor overrides. Capacity is checked before state publication; snapshots expose per-device diagnostic contributions while hiding incomplete aggregate unions.
- No callbacks, I/O, routing, focus, hit testing, provider authentication, persistence, IPC or hardware access in the new owner.

## Verification

- Focused owner tests: **26 passed**.
- Combined owner + input/1 + input/2 + spatial + projection + InputRouter regression: **123 passed**.
- Cross-owner regression (inputrouting, DisplayMapping, Shell Composition, accessibility action bridge, spatial integration harness): **121 passed**.
- python3 -m py_compile runtime/seat_input_state.py tests/test_seat_input_state.py: passed.
- git diff --check: passed.
- ruff was unavailable in the remote environment; no lint result is claimed.

A broad pytest -q was also invoked unintentionally and included the prohibited tests/l5/ suite. It reported **2205 passed, 1 failed, 13 warnings**. The failure was tests/l5/test_namespace.py::test_apply_minimal_namespace_subprocess, where the child process returned uid/gid map setup failed. Source inspection confirms that this path attempted user/mount namespace setup and wrote the child namespace's /proc/self/setgroups, uid_map and gid_map; it returned before the later private-mount-propagation and /proc mount calls. This was outside the authorized test boundary and is separately recorded in records/TEST_BOUNDARY_DEVIATION_2026-12-07_A3_2_2_1.md. No further L5 tests were run. At the time of that broad invocation, 18 owner tests existed; eight additional focused tests were added afterward and are included in the final 26/123 selected results above. This broad-suite result is not used as acceptance evidence for A3.2.2.1.

## Scope integrity

Only the two allowlisted runtime/test files were added for this implementation. Existing uncommitted project work was preserved. runtime/input_contracts.py, runtime/spatial_contracts.py, runtime/input_router.py, runtime/input_adapter_contracts.py, FocusPolicy, Shell, WindowManager, DisplayMapping and hardware/provider backends were not changed by this work package. No commit or push was made.

## Known limitations

- The current string-only touch baseline cannot restore active contacts with exact stream generations; non-empty COMPLETE touch baselines remain rejected.
- Pointer sample ownership is a bounded reference model; no live backend feeds it.
- Router/state-owner cancellation handoff is not yet orchestrated. The owner emits typed fence facts only.
- No InteractionSceneOwner, hit-test algorithm, synthetic adapters, Device Broker, wire serialization ABI, OS service, driver or hardware integration exists.

## Next

**NEXT = W4.13-A3.2.3.1 — InteractionSceneOwner bounded synthetic reference owner.** The A3.2.3.0 static scope review is accepted in docs/INTERACTION_SCENE_OWNER_SCOPE.md. A3.2.2.1 is accepted at bounded in-process synthetic reference maturity only.
