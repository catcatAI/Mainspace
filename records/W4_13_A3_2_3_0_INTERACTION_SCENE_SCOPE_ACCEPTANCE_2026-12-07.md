# W4.13-A3.2.3.0 — InteractionSceneOwner Scope Review Acceptance

**Decision:** ACCEPTED — static ownership/API/safety scope only  
**Date:** 2026-12-07  
**Runtime/test changes:** none  
**Hardware / OS / compositor / provider access:** NOT AUTHORIZED  
**Next:** W4.13-A3.2.3.1 — bounded synthetic InteractionSceneOwner reference

## Reviewed source inventory

Read-only inspection covered:

- runtime/spatial_contracts.py: WindowProjection, WindowRef, LogicalRect, DisplayMappingRef, InteractionTargetRef/Kind, InteractionSceneSnapshot, HitTestOutcome/Result, FocusScopeSnapshot;
- runtime/shell_composition.py and runtime/window_manager_model.py: immutable per-display WindowProjection derivation, active workspace and composition eligibility;
- runtime/display_mapping.py: exact DisplayMappingSnapshot, logical viewport, safe area, space ID and rotation metadata;
- runtime/scene.py and runtime/presentation.py: SceneGraph, local DrawCommand z_index and semantic metadata;
- runtime/presentation_supervisor.py: per-App frame/LKG and generic SystemShellSurface;
- runtime/input_contracts.py, runtime/input_router.py and runtime/input_adapter_contracts.py: input/2 provenance, InputRouter CaptureGrant storage and A3.2.1 projection;
- the canonical spatial owner matrix, coordinate/surface ownership contract, Shell composition scope and A3.2 adapter scope.

## Accepted decisions

1. InteractionSceneOwner is the sole reference authority for interaction geometry, hit-test ordering, input regions, spatial occlusion and pointer/touch target bindings. It consumes exact Shell composition, DisplayMapping and trusted synthetic Shell interaction catalog inputs. It does not own WindowManager, Shell, DisplayMapping, FocusPolicy, InputRouter, SeatInputStateOwner, Accessibility or Presentation state.
2. WindowProjection and SceneGraph are insufficient as hit-test authority. Global stack order, input regions, occlusion and Shell/Composer surface descriptors must be explicit trusted Shell catalog inputs; no inference from tuple order, active_window, App z_index, opacity or animation.
3. Pointer/wheel/touch modal input scope is distinct from keyboard FocusScopeSnapshot. FocusPolicy remains keyboard-only.
4. A3.2.3.1 first reference supports absolute DISPLAY_LOGICAL rectangular geometry only. NORMALIZED returns DEFERRED until a shared coordinate-transform convention is specified.
5. Generic InteractionTargetRef.generation is the target-object generation; target-owner generation/revision are separate. A3.2.1 currently conflates them. W4.13-A3.2.1.1 is a required follow-on before A3.2.4 adapters.
6. Pointer capture grants are minted only after exact pointer BEGIN HIT; InputRouter remains lease store. Touch target bindings are exact InputStreamRef-to-target bindings and never retarget. All cross-owner cancellation is an explicit ordered adapter operation.
7. SeatInputStateOwner currently has no fence acknowledgement API; its 256 retained fences can eventually exhaust. Add W4.13-A3.2.2.2 before adapters. InteractionSceneOwner must include read/ack fence delivery from its first implementation.
8. InputRouter's current cancel_stream accepts only Input/1 CancellationReason, which has no UPSTREAM_STATE_LOSS. Add W4.13-A2.1.1 additive InputStreamCancellationV2 cancellation control before adapters; never disguise the reason as OWNER_LOST/EXPLICIT.
9. SeatInputStateOwner also lacks device/stream generation high-water retention across retirement. A stale DeviceRef can be registered again after seat replacement/disconnect, and a completed touch stream ID/generation can be reused by the state owner even though InputRouter keeps a stream high-water. Add W4.13-A3.2.2.3 before adapters.
10. The implementation allowlist is only runtime/interaction_scene.py and tests/test_interaction_scene.py. No shared contracts, existing owners, Router, OS, platform, hardware or L5 tests may be modified or exercised.

## Verification

This was a static source/API review. No runtime code or tests were changed or run in this slice. No hardware, OS namespace, compositor, display, provider or device access was performed. Documentation consistency was checked with git diff --check.

## Next

**NEXT = W4.13-A3.2.3.1 — InteractionSceneOwner bounded synthetic reference owner.** After A3.2.3.1, complete W4.13-A3.2.1.1 target-owner/object-generation projection correction, W4.13-A3.2.2.2 SeatInputStateOwner fence delivery/acknowledgement, W4.13-A3.2.2.3 device/stream generation high-water retention, and W4.13-A2.1.1 additive Router Input/2 cancellation fence before A3.2.4 adapters.
