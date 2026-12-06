# W4.13-A3.1 — Input Adapter Shared-Contract Gap Scope Acceptance

**Decision:** ACCEPTED — architecture and A3.1.1 implementation scope only  
**Date:** 2026-12-07  
**Report:** `docs/INPUT_ROUTER_A3_1_SHARED_CONTRACT_SCOPE.md`  
**Prerequisites:** W4.13-A3.0 and W6.1-R1 Input ACCEPTED

## Evidence inspected

- `runtime/input_contracts.py`: input/1 immutable event, device/provider identity, per-device sequence, stream cancellation and receipt types.
- `runtime/input_router.py`: A2.1 bounded owner, `InputRoutingDecision.source_revision`, local `InteractionTargetRef`, injected `CaptureGrant`; no owner callbacks, hit testing or platform I/O.
- `runtime/focus_policy.py`: FocusPolicy internally retains the exact immutable `_wm_state` and updates it atomically with `FocusScopeSnapshot`; `FocusPolicySnapshot` currently exports only FocusPolicy revision and Shell scope revision, not consumed WindowManager owner/generation/revision.
- `runtime/shell_composition.py` / `runtime/spatial_contracts.py`: Shell composition snapshot and transaction ref bind WindowManager source revision, DisplayMapping identity/generation/revision, Shell identity/generation, focus scope, workspace, catalog and policy revisions.
- `runtime/display_mapping.py`: immutable DisplayMappingSnapshot includes mapping/provider/source provenance.
- `runtime/accessibility_action_bridge.py`: semantic action bridge remains fail-closed without production resolver/policy/target ports.
- W6.1-R1 source dossier: evdev `SYN_DROPPED`, libevdev state reconciliation, libinput logical seats, HID/USB/Bluetooth, XKB/IME and Wayland repeat/TextInput semantics.

## Accepted architectural decisions

1. Use an immutable typed owner revision vector; a single scalar `source_revision` cannot stand for several independent owner revisions.
2. Extend FocusPolicySnapshot to export the WindowManager source identity/revision it already retains internally.
3. Introduce versioned input/2 rather than silently changing input/1; input/1 API and tests remain supported during migration.
4. Represent upstream event loss with a typed resync control/baseline and receipt, not synthetic key/button/touch/gesture/text events. Fence old streams/captures first.
5. Introduce SeatRef with generation and a separate SeatInputStateOwner; InputRouter remains per-device and does not aggregate cross-device pressed state.
6. Introduce generic InteractionTargetRef and typed HitTestResult in neutral spatial contracts; a dedicated future InteractionSceneOwner owns z-order/input regions/occlusion and produces results bound to exact Shell composition and DisplayMapping snapshots.
7. W6.12 Device Broker owns OS provider authentication and endpoint lifecycle. `InputTrustClass` is not authorization; A3.2 uses fake providers only.
8. First synthetic adapter wave: KEY, POINTER, WHEEL, basic TOUCH. GESTURE and TEXT_COMPOSITION deferred; ASSISTIVE uses the separate Accessibility path; GAMEPAD/CONTROLLER, TABLET/PEN, SWITCH/POWER and HID feature reports are explicitly out of the first wave.
9. Exactly one upstream repeat source per backend/seat; adapter normalizes it to `InputPhase.REPEAT`; InputRouter does not create timers or duplicate repeat.
10. A3.1.1 is authorized only for the exact shared-contract allowlist in §9 of the design report. Input/1 classes remain immutable; new input/2 envelope/decision types carry the new SeatRef/provenance semantics without silently changing the existing A2.1 API. It does not authorize adapter, broker, scene-owner, hit-test algorithm or hardware implementation.

## Validation

- Static source and plan review only; no runtime or test files changed in A3.1.
- No tests or `py_compile` results are claimed for this documentation-only slice.
- `git diff --check` passed after documentation/plan updates.
- No OS service, device node, sysfs, ioctl, driver, firmware, VM or physical hardware operation was performed.

## Next step

The unique next slice is **W4.13-A3.1.1 — versioned Input/Spatial shared-contract extension**, restricted to `runtime/input_contracts.py`, `runtime/spatial_contracts.py`, `runtime/focus_policy.py` and the focused test files listed in the A3.1 design report, plus its plan/status/index updates. A3.2 adapters require a new scope gate after A3.1.1 acceptance.
