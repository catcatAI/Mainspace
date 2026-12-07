# W4.13-A3.2.3.1 — InteractionSceneOwner Architecture

**Status:** ACCEPTED — bounded in-process synthetic reference  
**Scope:** one display scene per owner instance; trusted synthetic Shell catalog only  
**Implementation:** runtime/interaction_scene.py  
**Tests:** tests/test_interaction_scene.py  
**Scope baseline:** docs/INTERACTION_SCENE_OWNER_SCOPE.md

## 1. Purpose

InteractionSceneOwner is the spatial interaction authority between the already-existing Shell composition snapshot and future input adapters. It decides which exact interaction target owns a point for POINTER, WHEEL or TOUCH, and it maintains the target binding for an already captured pointer stream or active touch contact.

It does not render, choose keyboard focus, ingest device events, aggregate device state, or call InputRouter. It consumes immutable evidence from those owners and returns immutable decisions/fences.

The implementation is deliberately a synthetic reference. It proves the owner contract and deterministic state transitions; it does not prove that a production Shell surface-catalog producer or compositor exists.

## 2. Owner topology

The reference owner consumes one immutable bundle:

1. ShellCompositionSnapshot with its exact latest ShellCompositionTransactionRef and one display projection bundle.
2. DisplayMappingSnapshot with exact DisplayMappingRef, provider generation/revision, logical viewport and coordinate-space identity.
3. InteractionSurfaceCatalogSnapshot with the exact Shell transaction, catalog/policy revisions, immutable surface descriptors and an independent spatial InteractionInputScope.

The owner publishes one InteractionSceneSnapshot. The snapshot binds the InteractionSceneOwner identity/generation/revision, exact Shell transaction and exact DisplayMappingRef.

The owner is single-display. A different display identity requires a separate owner instance. A changed DisplayMappingRef within the same provider owner can be published as a new scene and fences all old pointer/touch bindings. If the mapping is invalidated or the provider identity is replaced, invalidate_mapping retires the old owner; recovery uses a new owner generation.

## 3. Canonical types and target stamps

InteractionSurfaceDescriptor is immutable and identifies exactly one WINDOW, SHELL_SURFACE or COMPOSER_REGION. It carries:

- InteractionTargetRef, whose generation is the target-object generation;
- target_owner_generation and target_owner_revision, which are separate owner stamps;
- DisplayLogical bounds, input regions and clip rectangles;
- semantic band, trusted stack-order token and explicit TARGET/BLOCK/PASSTHROUGH disposition;
- exact optional parent for a Composer region;
- pointer-capture eligibility.

Window descriptors must match one exact WindowProjection. Their target owner is WindowManager, target owner generation is WindowProjection.window_owner_generation, and target owner revision is WindowProjection.source_revision. The WindowRef generation remains the target-object generation. The implementation retains both domains separately and records owner/source high-water even when a scene has no eligible Window descriptors.

ShellSurface and ComposerRegion descriptors are Shell-owned and use the Shell owner generation and committed Shell composition revision. SystemRail and SystemTray are distinct target identities.

The read-only surface_descriptor(scene, target) API returns the exact current descriptor, including target-owner generation/revision. It returns no descriptor for a stale scene or target generation.

## 4. Candidate publication and high-water

Candidate construction is side-effect free and occurs before publication. It validates:

- exact Shell transaction/catalog/policy revisions;
- exact DisplayMapping reference, provider generation/revision, availability and logical viewport;
- exact display projection mapping and space;
- WindowManager owner generation/source revision, WindowRef generation, Workspace membership and lifecycle/runtime eligibility;
- one descriptor for every eligible WindowProjection and no active descriptor for an ineligible projection;
- exact Shell ownership for ShellSurface/ComposerRegion;
- parent, clip, input-region and modality bounds;
- modal allowlist references and preemption target.

The candidate is rejected as a whole if any required evidence disagrees. DisplayMapping content cannot change under an unchanged provider owner revision. Shell FocusScope and spatial InteractionInputScope identities/revisions cannot regress or change content without a revision.

Successful scene publication increments the scene revision once. Exact replay of the current scene is DUPLICATE. Stale transaction/source/target generations are STALE. Invalid candidate evidence is REJECTED. Capacity exhaustion is BACKPRESSURE. Every non-success leaves the prior scene and active bindings unchanged.

Generation/revision high-water is retained for Shell and WindowManager owner stamps even when there are no visible target descriptors. Target-object generation high-water survives target removal, so a retired target identity cannot reappear with the same object generation.

## 5. Hit-test algorithm

Only absolute DISPLAY_LOGICAL rectangles are implemented. NORMALIZED and unsupported coordinate spaces return DEFERRED; no guessed transform, DPI, rotation or physical-pixel conversion is attempted.

For each query, the owner requires the exact current InteractionSceneSnapshot and DisplayMappingRef. It validates finite bounded coordinates and the half-open display viewport, then applies:

1. exact descriptor visibility and modality;
2. the current spatial InteractionInputScope;
3. input-region union, explicit clip intersection, parent bounds/clip and viewport;
4. semantic band priority;
5. trusted stack order within the band;
6. explicit disposition.

Bands are ordered OS_CRITICAL, OS_MODAL, SHELL_OVERLAY, SHELL_CHROME, APP_CONTENT. ComposerRegion is resolved as a child of its exact parent, inherits its band and clipping, and is limited to one child level.

TARGET returns the exact target and stops. BLOCK returns NO_TARGET and stops. PASSTHROUGH continues to lower eligible surfaces. Equal-priority overlapping roots or sibling Composer regions without a unique stack order return NO_TARGET; insertion order, target IDs, WindowManager tuple order, active_window and SceneGraph.z_index never decide a tie.

OS_CRITICAL surfaces cannot be PASSTHROUGH. A blocking modal scope must retain every visible OS_MODAL/OS_CRITICAL surface that supports each modality in that modality's allowlist. This prevents filtering a higher-priority OS surface and accidentally exposing a lower modal target.

## 6. Spatial modal policy is not keyboard focus

InteractionInputScope is a separate typed policy for POINTER, WHEEL and TOUCH. It has its own owner/scope identity, generation, revision, modality-specific allowlists, blocks_background flag and exact preemption target.

FocusScopeSnapshot is still validated as Shell evidence and is used only for the Shell focus-scope identity/generation carried by capture grants. It is not reused as a spatial hit-test allowlist. FocusPolicy remains the keyboard-focus authority.

## 7. Pointer capture and touch binding

### Pointer

A pointer capture grant can be issued only for an exact POINTER BEGIN with:

- an exact current-scene envelope/provenance vector;
- an APPLIED SeatInputStateReceipt matching the exact event/device/seat;
- a fresh recomputed hit result matching the supplied result;
- a visible TARGET descriptor explicitly marked capture-eligible;
- exact stream, pointer ID, seat, target-object generation, target-owner generation/revision, mapping and Shell FocusScope identity/generation.

Captured UPDATE/END/CANCEL events resolve to the same target without re-hit-testing. A changed pointer ID, mapping, target generation, owner generation, focus-scope identity or spatial modal eligibility cannot silently retarget the stream. Scene replacement fences grants that are no longer valid; unrelated scene updates may preserve a still-valid grant.

### Touch

A TOUCH BEGIN binds one exact InputStreamRef/contact generation to the target hit at begin. UPDATE/END/CANCEL resolves through that binding and never re-hit-tests or retargets. Contact ID must remain equal to the stream ID. Scene transaction replacement fences touch bindings; upstream SeatInputStateOwner state-loss fences clear the exact binding without synthesizing an InputEvent END.

## 8. Fences, delivery and retirement

Scene invalidation produces typed InputStreamCancellationV2 facts inside InteractionSceneFence. The owner does not call InputRouter and does not convert upstream state loss into an ordinary Input/1 cancellation.

The scene-fence ledger is bounded and never evicts unacknowledged entries. read_fences advances a delivery high-water. acknowledge_fences accepts only a contiguous prefix already delivered to the caller; skipped or unread entries cannot be acknowledged. Backpressure leaves the scene and bindings unchanged.

invalidate_mapping requires the exact current DisplayMappingRef, emits MAPPING_CHANGED fences, clears the scene and retires the owner. shutdown emits SHUTDOWN fences and retires it. A replacement mapping/provider starts a new owner generation. If the fence ledger cannot retain all required invalidations, retirement returns BACKPRESSURE without partial mutation.

## 9. Boundedness and concurrency

Default hard limits; constructor values may lower but never raise them:

| Resource | Limit |
|---|---:|
| Active display scenes per owner | 1 |
| Window projections per display | 64 |
| Interaction surfaces per scene | 256 |
| Input regions per surface | 16 |
| Clip regions per surface | 16 |
| Parent references per scene | 32 |
| Active pointer grants + touch bindings | 256 |
| Retained scene fences | 256 |
| Target-object generation identities | 256 |
| Target-owner identity/generation/revision entries | 32 |

A single short owner RLock serializes publication, binding transitions and fence cursor/ack operations. Candidate validation occurs before publication. No callbacks, awaits, I/O, cross-owner calls, user code or payload logging occur under the lock. Snapshots, descriptors, grants, bindings, receipts and fences are immutable. Active state and generation/fence high-water are never evicted to make room.

## 10. Verification

- 41 focused InteractionSceneOwner tests passed.
- 285 selected input/router/spatial/cross-owner/accessibility regression tests passed.
- py_compile passed for the new runtime and test modules.
- git diff --check passed.
- Existing A2.1 InputRouter, input/1 and shared spatial/input contracts were not modified.

The tests cover exact transaction/mapping binding, owner/object generation separation, owner/source high-water with empty scenes, target non-resurrection, WindowProjection eligibility, semantic band and stack order, ambiguous overlap, BLOCK/PASSTHROUGH, Composer clipping, modal allowlists, DISPLAY_LOGICAL/normalized behavior, stale scene/mapping, pointer capture stability/invalidation, touch binding/no-retarget, upstream state-loss fences, fence delivery/ack, mapping retirement, capacity/backpressure, deterministic ordering and immutable snapshots.

## 11. Explicit non-goals and next work

This is not a production compositor, real Shell catalog producer, input adapter, InputRouter replacement, OS input service, hardware driver, provider-authentication boundary, IPC protocol, persistence layer or production accessibility integration. Gesture recognition, text/IME, gamepad, tablet, switch, assistive routing, arbitrary transforms and non-rectangular geometry remain deferred.

Before A3.2.4 adapters, the next required packages remain:

1. W4.13-A3.2.4 — first-wave synthetic KEY/POINTER/WHEEL/basic TOUCH adapters.

The target-object/target-owner generation projection correction (W4.13-A3.2.1.1), SeatInputStateOwner fence delivery/acknowledgement (W4.13-A3.2.2.2), DeviceRef/InputStreamRef generation high-water (W4.13-A3.2.2.3), and lossless InputStreamCancellationV2 Router control (W4.13-A2.1.1) are ACCEPTED; see docs/TARGET_OWNER_GENERATION_PROJECTION.md, docs/SEAT_INPUT_STATE_FENCE_DELIVERY.md, docs/SEAT_INPUT_STATE_GENERATION_HIGHWATER.md and docs/INPUT_ROUTER_OWNER_ARCHITECTURE.md.

Only after these are accepted may the first-wave synthetic KEY/POINTER/WHEEL/basic TOUCH adapters proceed.
