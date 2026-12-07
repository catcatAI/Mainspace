# W4.13-A3.2.0 — Typed Input Owner-Adapter Scope Review Acceptance

**Decision:** ACCEPTED — static/API scope only  
**Date:** 2026-12-07  
**Runtime/tests changed:** none  
**Hardware/OS access:** NOT AUTHORIZED

## Evidence reviewed

- `runtime/input_router.py`: A2.1 `accept()` consumes input/1 `InputEvent` plus local `InputRoutingDecision`; its freshness ledger indexes `source_revision` by target owner. It owns bounded per-device replay/sequence, stream/capture lease, queue and receipt state only.
- `runtime/input_contracts.py`: input/2 envelope/decision and provenance are additive, but v2 decision lacks route class, inner Shell focus-scope identity, target-owner revision and a direct event object join.
- `runtime/spatial_contracts.py`: generic `InteractionTargetRef` carries target kind; A2.1 local target does not. The target-kind information must remain in a typed sidecar projection.
- `runtime/focus_policy.py`: snapshot now exports consumed WindowManager owner/generation/source revision, but its exported scope generation denotes Shell owner generation; the exact inner scope ID/generation must come from the same `ShellCompositionSnapshot.focus_scope`.
- `runtime/shell_composition.py` / `runtime/display_mapping.py`: provide immutable Shell transaction/focus-scope and DisplayMapping source snapshots. Shell window projections are not a generic interaction geometry/z-order/input-region owner.
- Static runtime inventory: no canonical SeatInputStateOwner, InteractionSceneOwner, modality adapter module, OS InputDeviceBroker or libinput adapter exists.

## Decisions

1. Keep A2.1 InputRouter input/1 API and local target type unchanged. Do not make it consume input/2 directly.
2. Choose an explicit separately versioned `input-router-projection/1` contract. Preserve exact v2 envelope, decision, provenance and generic target kind beside the legacy A2.1 projection.
3. A2.1 `source_revision` MUST come from an exact target-owner revision stamp; it MUST NOT be populated from the v2 decision-authority revision by default.
4. Explicitly carry Shell FocusScope ID and inner scope generation, distinct from Shell owner generation.
5. Require event/decision join, provider/device/seat generations, mapping, Shell transaction, target-owner stamp, route semantic and projection outcome validation.
6. Require separate pure synthetic SeatInputStateOwner and InteractionSceneOwner before first-wave adapters.
7. Stage implementation: A3.2.1 projection contract; A3.2.2 seat-state owner; A3.2.3 interaction-scene owner; A3.2.4 KEY/POINTER/WHEEL/basic TOUCH synthetic adapters; A3.3 test-only integration acceptance.
8. No production provider authentication, Device Broker, OS input service or hardware work; W6.11/W6.12/W8 remain separate.

## Verification and limitations

This was a static/API review. No runtime modules or tests were changed, and no tests were run or claimed. Evidence was read directly from the current repository sources. No OS/device/driver/hardware operation occurred. The review does not claim that adapters or the two reference owners exist.

## Next

**W4.13-A3.2.1 — InputRouter compatibility projection contract.** Exact allowlist: new `runtime/input_adapter_contracts.py`, new `tests/test_input_adapter_contracts.py`, this architecture/scope documentation, acceptance record, `PROJECT_STATUS.md`, master plan and indexes. Do not modify `runtime/input_router.py`, existing input/1/input/2/spatial contracts, owner behavior, adapters, SeatInputStateOwner, InteractionSceneOwner or hardware paths in A3.2.1.
