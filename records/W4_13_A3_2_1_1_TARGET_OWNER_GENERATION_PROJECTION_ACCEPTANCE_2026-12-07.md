# W4.13-A3.2.1.1 — Target Owner/Object Generation Projection Acceptance

**Decision:** ACCEPTED  
**Date:** 2026-12-07  
**Architecture:** docs/TARGET_OWNER_GENERATION_PROJECTION.md

## Implemented correction

The spatial InteractionTargetRef.generation is preserved as target-object generation. The A2.1 legacy target.owner_generation is now projected from the exact target-owner OwnerRevisionStamp.generation. A2.1 source_revision is projected from target_owner.revision, never from the decision-authority revision.

Expected target-owner evidence is kind-specific:

- WINDOW: exact InputDecisionProvenance.window_manager stamp.
- SHELL_SURFACE and COMPOSER_REGION: exact Shell owner identity/generation plus ShellCompositionSnapshot.composition_revision.

The v2 InputRouterCompatibilityProjection retains the original InteractionTargetRef, object generation and typed kind. Non-accepted decisions still carry no target and no target-owner stamp.

## Verification

- tests/test_input_adapter_contracts.py: **12 passed**.
- Selected regression suite: **285 passed** across InteractionSceneOwner, input adapter projection, input/2 and input/1 contracts, spatial contracts, InputRouter, SeatInputStateOwner, Shell composition, DisplayMapping, input-routing integration, accessibility action bridge and spatial integration harness.
- py_compile passed for runtime/input_adapter_contracts.py and tests/test_input_adapter_contracts.py.
- git diff --check passed.

The tests deliberately separate target-object and owner generations: Window target generation 7 versus WindowManager owner generation 3; Composer-region target generation 17 versus Shell owner generation 2. They also reject mismatched target-owner ID, generation and revision. The unchanged A2.1 Router receives owner_generation and source_revision from the correct owner stamp.

## Preserved boundaries

Only runtime/input_adapter_contracts.py and tests/test_input_adapter_contracts.py were changed for this implementation. Shared input/spatial contracts, runtime/input_router.py, SeatInputStateOwner, InteractionSceneOwner, FocusPolicy, Shell, WindowManager and DisplayMapping were not modified. No OS, platform, hardware or L5 tests were run. No commit or push was performed.

## Next work

W4.13-A3.2.2.2 — SeatInputStateOwner fence delivery/acknowledgement.
