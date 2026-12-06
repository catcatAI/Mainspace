# W4.13-A3.0 — Typed Input Owner-Adapter Scope Acceptance

**Decision:** ACCEPTED — static scope only  
**Date:** 2026-12-07  
**Report:** `docs/INPUT_ROUTER_A3_ADAPTER_SCOPE.md`  
**Prerequisites:** W4.13-A2.1 ACCEPTED; W6.1-R1 Input source research ACCEPTED

## Evidence reviewed

- `runtime/input_contracts.py`, `runtime/input_router.py`, A2.1 architecture/tests and A2 owner-scope record.
- `runtime/focus_policy.py` / `FocusPolicySnapshot` and `WindowManagerState` consumption.
- `runtime/display_mapping.py` / immutable DisplayMappingProvider snapshots.
- `runtime/shell_composition.py` / `ShellCompositionSnapshot`, transaction revision vector and atomic publication.
- `runtime/spatial_contracts.py` / `FocusTargetRef`, `FocusScopeSnapshot`, `WindowProjection`, `ShellCompositionTransactionRef`.
- `runtime/accessibility_action_bridge.py` / resolver-policy-target ports and explicit absent-port fail-closed behavior.
- `runtime/session.py`, `runtime/trust.py`, `runtime/policy_capability.py` and W6.11/W6.12/W8 planning boundaries.
- W6.1-R1 source dossier: Linux evdev/libevdev/libinput/logind/HID/Bluetooth/XKB/IME/gamepad research.

## Accepted findings

1. FocusPolicy is the canonical keyboard focus owner; it must not be bypassed by an input adapter.
2. ShellComposition provides an atomic in-process composite of WindowManager source revision, DisplayMapping identity/revision, Shell policy and FocusScope; FocusPolicy is a separate owner and its snapshot does not expose the exact WindowManager source revision it consumed.
3. No canonical generic hit-test API/interaction owner or production InputDeviceBroker/provider authenticator exists in the current runtime.
4. Accessibility action bridge has no production resolver/policy/target ports registered; assistive input must fail closed until those are provided.
5. A2.1 provider bindings are injected structural identities, not OS authentication. W6.12 is the planned Device Broker boundary; W6.11 owns future adapter schemas.
6. Upstream `SYN_DROPPED`/libevdev state reconciliation needs explicit typed reset/baseline semantics not present in input/1; no adapter may disguise reconciliation as normal user action.
7. `input/1` lacks Gamepad/Controller, Tablet/Pen and Switch modalities. libinput itself does not support gamepads and does not determine touchscreen gestures.
8. Keyboard layout/XKB, IME/TextInput, key-repeat authority and assistive authorization remain separate owner responsibilities.

## Validation

- Static review only; no runtime files changed in A3.0.
- No tests were added or claimed for A3.0.
- `git diff --check` passed after documentation/plan updates.
- No device-node, sysfs, ioctl, udev/logind service, driver, firmware or hardware operation was performed.

## Decision and next step

A3.0 is ACCEPTED as a scope review, not as an implementation acceptance. The next unique slice is **W4.13-A3.1 — Input adapter shared-contract gap scope review**, covering revision provenance, upstream state resync/baseline, generic interaction hit-test result, provider authorization boundary and explicit modality scope. W6.11 adapter schemas, W6.12 Device Broker and W8.4 hardware backend remain separately gated.


## Subsequent progress

W4.13-A3.1 shared-contract gap scope review was subsequently ACCEPTED. It froze the input/2 provenance vector, resync/baseline control, SeatRef generation, generic hit-test result, Device Broker trust boundary and first-wave modality/repeat decisions. The current unique next slice is W4.13-A3.1.1 versioned Input/Spatial shared-contract extension; see `docs/INPUT_ROUTER_A3_1_SHARED_CONTRACT_SCOPE.md` and `records/W4_13_A3_1_INPUT_SHARED_CONTRACT_SCOPE_ACCEPTANCE_2026-12-07.md`.
