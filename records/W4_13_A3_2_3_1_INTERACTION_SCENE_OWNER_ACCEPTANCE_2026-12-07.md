# W4.13-A3.2.3.1 — InteractionSceneOwner Acceptance

**Decision:** ACCEPTED — bounded in-process synthetic reference only  
**Date:** 2026-12-07  
**Scope baseline:** docs/INTERACTION_SCENE_OWNER_SCOPE.md  
**Architecture:** docs/INTERACTION_SCENE_OWNER_ARCHITECTURE.md

## 1. Implemented

Added only the authorized runtime and test files:

- runtime/interaction_scene.py
- tests/test_interaction_scene.py

The implementation provides a single-display bounded InteractionSceneOwner consuming exact ShellCompositionSnapshot, DisplayMappingSnapshot and trusted synthetic InteractionSurfaceCatalogSnapshot values. It publishes immutable InteractionSceneSnapshot values and supports:

- typed immutable surface descriptors and modality-specific spatial input scope;
- exact WindowProjection/WindowRef/WindowManager owner generation and source revision checks;
- separate target-object generation and target-owner generation/revision;
- retained Shell/WindowManager owner/source high-water, including empty scenes;
- retained target-object generation high-water after target removal;
- explicit OS_CRITICAL/OS_MODAL/SHELL_OVERLAY/SHELL_CHROME/APP_CONTENT ordering;
- trusted stack-order, ambiguous-overlap fail-closed behavior and TARGET/BLOCK/PASSTHROUGH;
- Composer child containment and inherited clipping;
- DISPLAY_LOGICAL-only rectangular hit testing; NORMALIZED returns DEFERRED;
- independent POINTER/WHEEL/TOUCH modal allowlists, separate from keyboard FocusScope;
- pointer BEGIN-only capture grants with exact pointer/stream/seat/target/mapping/focus-scope binding;
- exact touch BEGIN bindings and stable UPDATE/END/CANCEL target resolution;
- typed scene invalidation and upstream state-loss fences;
- bounded scene-fence read/delivery high-water and contiguous acknowledgement;
- exact mapping invalidation and owner retirement;
- bounded immutable snapshots, receipts and deterministic ordering.

The read-only surface_descriptor API returns the exact current descriptor and target-owner stamp for adapter use. Mapping invalidation retires the owner after emitting MAPPING_CHANGED fences; replacement uses a new owner generation.

## 2. Verification

- Focused: pytest -q tests/test_interaction_scene.py — **41 passed**.
- Selected regression: interaction scene, input adapter projection, input/2 and input/1 contracts, spatial contracts, InputRouter, SeatInputStateOwner, Shell composition, DisplayMapping, input-routing integration, accessibility action bridge and spatial integration harness — **285 passed**.
- python3 -m py_compile runtime/interaction_scene.py tests/test_interaction_scene.py — passed.
- git diff --check — passed.

No unfiltered full-suite or tests/l5 invocation was used for this acceptance.

## 3. Preserved boundaries

No changes to:

- runtime/spatial_contracts.py or runtime/input_contracts.py;
- runtime/input_router.py or the A2.1 Input/1 event/cancellation ABI;
- runtime/input_adapter_contracts.py;
- runtime/seat_input_state.py;
- FocusPolicy, ShellCompositionCoordinator, WindowManager or DisplayMappingProvider;
- SceneGraph, PresentationSupervisor, Accessibility owners, OS/platform services or hardware.

No OS access, compositor integration, provider authentication, IPC, persistence, driver/backend, physical device or hardware operation was performed. The surface catalog is a trusted synthetic in-process fixture port, not a production Shell producer.

## 4. Remaining limitations

- Only one display per owner instance.
- Only DISPLAY_LOGICAL rectangular geometry; normalized transforms and physical-pixel conversion are deferred.
- No real Shell interaction-surface catalog producer exists yet.
- No adapter to InputRouter is implemented.
- No direct cross-owner calls; adapters must sequence SeatInputStateOwner acceptance, InteractionSceneOwner binding/resolve, then InputRouter projection/route.
- Scene fences must be acknowledged only after downstream processing succeeds.
- Gesture/IME/controller/tablet/switch and production accessibility/platform integration remain deferred.

## 5. Next work

The unique next package is **W4.13-A3.2.1.1 — Target Owner/Object Generation Projection Correction**. Preserve InteractionTargetRef.generation as target-object generation and use the exact target-owner OwnerRevisionStamp.generation for the legacy A2.1 target owner_generation. Keep the full v2 evidence sidecar and leave A2.1 InputRouter unchanged.

Then complete W4.13-A3.2.2.2 fence delivery/acknowledgement, A3.2.2.3 DeviceRef/InputStreamRef generation high-water, and A2.1.1 lossless InputStreamCancellationV2 control before A3.2.4 synthetic adapters.

No commit or push was performed.
