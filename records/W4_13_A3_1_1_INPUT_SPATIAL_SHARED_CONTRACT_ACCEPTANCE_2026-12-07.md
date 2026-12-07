# W4.13-A3.1.1 — Versioned Input/Spatial Shared-Contract Extension

**Decision:** ACCEPTED — bounded additive contract implementation  
**Date:** 2026-12-07  
**Prerequisite:** W4.13-A3.1 ACCEPTED; W6.1-R1 generic upstream input evidence ACCEPTED  
**Maturity:** pure immutable in-process contracts and snapshot export only  
**Hardware/provider operations:** NOT AUTHORIZED

## Delivered

### Input contract versioning

- Preserved `INPUT_CONTRACT_VERSION = "input/1"` and all existing input/1 event/device/stream/receipt/cancellation types and constructor behavior.
- Added `INPUT_CONTRACT_VERSION_V2 = "input/2"` and additive `SeatRef`, `OwnerRevisionStamp`, `InputDecisionProvenance`, `InputEventEnvelopeV2`, and `InputRoutingDecisionV2`.
- Provenance is a typed immutable revision vector: decision authority, WindowManager, exact Shell composition transaction, FocusPolicy, FocusPolicy-consumed WindowManager, Shell focus scope, DisplayMapping and source, interaction scene, hit-test policy, provider/device/seat identities and generations, and source event sequence.
- Construction rejects cross-owner WindowManager mismatch, Shell transaction/WM mismatch, mapping mismatch, scene transaction mismatch, provider/device/seat identity or generation mismatch, and event sequence mismatch. Non-accepted routing outcomes cannot carry a target; accepted targets must be generic `InteractionTargetRef`.
- Added explicit v2 cancellation reason `UPSTREAM_STATE_LOSS`, bounded `InputStateResync`, per-modality `ModalityBaseline` with COMPLETE/UNKNOWN semantics, and typed resync receipt status, an explicit clock-domain ID, and a v2 stream-cancellation record carrying `UPSTREAM_STATE_LOSS`. Recovery records are control-plane state, not `InputEvent`; only keyboard, pointer-button and touch-contact baselines are admitted; text-composition, assistive, gesture and non-stateful wheel modalities are excluded.

### Spatial and FocusPolicy contracts

- Added neutral `InteractionTargetRef` and `InteractionTargetKind` (WINDOW, SHELL_SURFACE, COMPOSER_REGION), plus immutable `InteractionSceneSnapshot`, `HitTestOutcome`, and `HitTestResult`.
- Scene and hit result bind the exact Shell composition transaction and DisplayMapping. HIT requires a target; NO_TARGET/DEFERRED/STALE forbid one. No hit-test algorithm or scene owner was implemented.
- `FocusPolicySnapshot` now exports the exact consumed WindowManager owner, owner generation and source revision already held in `_wm_state`; arbitration behavior is unchanged.

## Verification

- Focused contract/snapshot suite: **95 passed** (`test_input_contracts.py`, `test_input_v2_contracts.py`, `test_spatial_contracts.py`, `test_focus_policy.py`).
- Cross-owner compatibility regression: **121 passed** (`test_inputrouting.py`, `test_display_mapping.py`, `test_shell_composition.py`, `test_accessibility_action_bridge.py`, `test_spatial_integration_harness.py`).
- `py_compile` passed for the three changed runtime modules; `git diff --check` passed.
- `runtime/input_router.py` was not modified.

## Explicit limits

No InputRouter adapter, SeatInputStateOwner, InteractionSceneOwner, hit-test algorithm, cross-owner coordinator, provider authentication, Device Broker, OS input service, udev/logind/libinput integration, device-node/sysfs/ioctl access, driver/firmware work, VM or hardware test was performed. No production OS or accessibility integration is claimed. The new contracts are in-process Python dataclasses, not a serialized wire ABI; serialization/golden-wire compatibility remains open.

## Next

**Historical next at the time of this record:** W4.13-A3.2.0 — typed input owner-adapter scope review (subsequently ACCEPTED). The current next slice is recorded in `PROJECT_STATUS.md` and the master plan. It must re-check adapter API compatibility against input/2, decide whether adapters consume v2 directly or use a bounded explicit compatibility projection, and keep synthetic providers only. It does not authorize production device access. Device Broker remains W6.12; real hardware remains W8.
