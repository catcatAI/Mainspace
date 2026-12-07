# W4.13-A3.2.3 — InteractionSceneOwner Scope and API Contract

**Scope review:** W4.13-A3.2.3.0 — ACCEPTED  
**Implementation:** W4.13-A3.2.3.1 — ACCEPTED, bounded in-process synthetic reference  
**Next:** W4.13-A3.2.4 — first-wave synthetic KEY/POINTER/WHEEL/basic TOUCH adapters  
**Runtime/test:** runtime/interaction_scene.py, tests/test_interaction_scene.py  
**Hardware / OS / compositor / provider access:** NOT AUTHORIZED

## 1. Purpose and canonical ownership

InteractionSceneOwner is the sole in-process reference authority for interaction geometry, hit-test ordering, input regions, spatial occlusion and pointer/touch target bindings. It consumes one exact immutable Shell composition transaction, one exact DisplayMapping snapshot and a trusted Shell interaction-surface catalog.

It does not own or mutate:

- WindowRef/AppInstanceRef/WorkspaceRef, window lifecycle or canonical window geometry (WindowManager);
- Shell composition membership, Shell surface identity or canonical surface placement (Shell Composition Coordinator);
- DisplayMapping identity, coordinate transforms or physical display capability (DisplayMappingProvider);
- keyboard focus arbitration or focus restoration (FocusPolicy);
- event ingress, per-device replay, stream lifecycle, queues or capture lease storage (InputRouter);
- per-device key/button/contact state or state-loss baselines (SeatInputStateOwner);
- Accessibility semantic tree/navigation cursor or actions;
- SceneGraph rendering, App-local z-index, SceneFrame/LKG, PresentationSupervisor or physical presentation;
- provider authentication, IPC, persistence, platform services, drivers or hardware.

A hit result is a decision input, not authorization to activate a target. Capture authority belongs to this owner; InputRouter only stores a grant supplied by the trusted adapter.

## 2. Static source findings

The following existing contracts and implementations were inspected read-only:

- runtime/spatial_contracts.py: WindowProjection, WindowRef, LogicalRect, DisplayMappingRef, InteractionTargetRef/Kind, InteractionSceneSnapshot, HitTestOutcome/Result, FocusScopeSnapshot;
- runtime/shell_composition.py and runtime/window_manager_model.py: immutable per-display WindowProjection derivation, active workspace and composition eligibility;
- runtime/display_mapping.py: exact DisplayMappingSnapshot, logical viewport, safe area, space ID and rotation metadata;
- runtime/scene.py and runtime/presentation.py: SceneGraph, local DrawCommand z_index and semantic metadata;
- runtime/presentation_supervisor.py: per-App frame/LKG and SystemShellSurface;
- runtime/input_contracts.py, runtime/input_router.py and runtime/input_adapter_contracts.py: input/2 provenance, InputRouter CaptureGrant storage and the A3.2.1 projection;
- docs/SPATIAL_CANONICAL_OWNER_MATRIX.md, docs/SPATIAL_COMPOSITION_COORDINATE_AND_OWNERSHIP_CONTRACT.md, docs/SHELL_COMPOSITION_COORDINATOR_SCOPE.md and docs/INPUT_ROUTER_A3_2_ADAPTER_SCOPE.md.

### 2.1 Existing WindowProjection is not a hit-test scene

WindowProjection carries exact WindowRef, WindowManager owner/generation/source revision, AppInstanceRef, WorkspaceRef, LogicalRect, lifecycle, visibility, App runtime state and a composition_eligible hint. It does not carry:

- trusted global z-order or a stack token;
- input-region geometry;
- input pass-through/blocking behavior;
- occlusion policy;
- Shell surface or Composer subregion descriptors;
- pointer-specific modal allowlists or capture eligibility.

ShellCompositionCoordinator sorts projections by stable WindowRef identity for deterministic snapshots. That ordering is not z-order. WindowManager tuple order, active_window and App-local SceneGraph.z_index are not valid substitutes for trusted global interaction ordering.

### 2.2 No trusted Shell interaction-surface catalog exists yet

ShellCompositionSnapshot carries a surface_catalog_revision and composition_policy_revision in its transaction, but it does not contain the actual trusted surface descriptors. SystemShellSurface in PresentationSupervisor is only a generic status/recovery frame descriptor; it is not SystemRail/SystemTray or the Shell interaction catalog.

The first reference owner therefore requires an explicit immutable InteractionSurfaceCatalogSnapshot input bound to the exact Shell transaction. A3.2.3.1 may use synthetic trusted catalog fixtures only. This does not claim that a production Shell catalog producer exists.

### 2.3 FocusScope is not pointer/touch input policy

FocusScopeSnapshot.allowed_targets and shell_targets are keyboard-focus scope inputs. Composer regions need not be keyboard focus targets. Do not use FocusScope.allowed_targets as the pointer/wheel/touch hit allowlist.

The catalog must carry a distinct modality-specific InteractionInputScope for POINTER, WHEEL and TOUCH. FocusPolicy remains the sole keyboard focus owner. The Shell input scope is spatial admission/preemption policy only; it cannot set keyboard focus.

### 2.4 Coordinate-space contract gap

InputEvent permits DISPLAY_LOGICAL and NORMALIZED. DisplayMappingProvider records logical viewport, scale and rotation metadata, but the current contracts do not define a complete NORMALIZED-to-DisplayLogical transform convention, including normalized range and rotation semantics.

A3.2.3.1 therefore accepts only DISPLAY_LOGICAL for hit testing. NORMALIZED input returns DEFERRED with no target. No guessed transform, inferred DPI or physical-pixel conversion is allowed. A later shared coordinate-transform review may add normalized support.

### 2.5 Target-object generation and target-owner generation are different domains

The A3.1 scope prose originally described InteractionTargetRef.generation as an owner generation, while FocusTargetRef.from_window_ref preserves WindowRef.generation (the target-object generation). OwnerRevisionStamp.generation is the target owner's generation. W4.13-A3.2.1.1 corrected the projection and this shared-scope wording: spatial InteractionTargetRef.generation is target-object generation; target-owner generation and revision live only in the separate OwnerRevisionStamp. The legacy A2.1 target.owner_generation is sourced from OwnerRevisionStamp.generation, and source_revision from OwnerRevisionStamp.revision. The v2 sidecar retains the target-object generation and typed target kind. No generation is encoded into target IDs or conflated inside InteractionSceneOwner.

W4.13-A3.2.1.1 is ACCEPTED. The projection validates WINDOW against the exact provenance.window_manager stamp and SHELL_SURFACE/COMPOSER_REGION against the exact Shell owner generation and Shell composition revision. Tests deliberately use WindowRef generation 7 versus WindowManager owner generation 3, and Composer object generation 17 versus Shell owner generation 2. A2.1 InputRouter and shared runtime contracts remain unchanged.

## 3. Frozen input bundle for A3.2.3.1

One InteractionSceneOwner instance is bound to one display identity and holds one current display scene; multi-display composition uses separate owner instances. The synthetic owner accepts exactly three immutable inputs:

1. ShellCompositionSnapshot — one committed transaction and one display projection bundle.
2. DisplayMappingSnapshot — exact mapping identity, provider owner generation/revision, logical viewport, safe area and logical space ID.
3. InteractionSurfaceCatalogSnapshot — trusted synthetic catalog bound to the exact Shell transaction.

The catalog contains:

- exact Shell owner ID/generation;
- exact ShellCompositionTransactionRef;
- exact surface_catalog_revision and composition_policy_revision;
- bounded tuple of InteractionSurfaceDescriptor values;
- a distinct InteractionInputScope for POINTER/WHEEL/TOUCH.

Publication rejects the entire candidate if any binding is stale or incoherent. Required checks include exact transaction equality, Shell owner/generation, catalog/policy revisions, DisplayMappingRef/provider generation/revision, display projection mapping, logical space ID, WindowManager owner/generation/source revision, WorkspaceRef and WindowRef generations, and descriptor-to-projection geometry equality.

The catalog is a trusted in-process input port for this reference implementation, not an authentication mechanism. Only a future Shell-owned producer may populate it in production. App-provided descriptors, arbitrary caller z-order and self-asserted OS surface identity are not trusted.

## 4. InteractionSurfaceDescriptor

The reference descriptor is an immutable typed value with these semantic fields:

- exact InteractionTargetRef (WINDOW, SHELL_SURFACE or COMPOSER_REGION only);
- target_owner_generation and target_owner_revision, separate from target object generation;
- exact absolute DisplayLogical LogicalRect bounds;
- bounded tuple of absolute DisplayLogical input-region rectangles;
- bounded tuple of absolute DisplayLogical clip rectangles;
- typed semantic surface band and trusted stack_order token;
- optional exact parent target for a Composer subregion;
- explicit input disposition: TARGET, BLOCK or PASSTHROUGH;
- explicit pointer-capture eligibility.

The descriptor must not use opacity, blur, parallax, animation, visual depth or App-local z_index to infer hit behavior.

### 4.1 Window descriptors

A WINDOW descriptor must match exactly one WindowProjection:

- target owner/id/object generation match WindowManager owner and WindowRef;
- target_owner_generation matches WindowProjection.window_owner_generation;
- target_owner_revision matches WindowProjection.source_revision;
- bounds equal WindowProjection.geometry;
- mapping and space ID match the candidate DisplayMapping;
- stack_order and input regions come from the trusted Shell catalog, never from the App.

The owner independently rechecks lifecycle READY, visibility VISIBLE, App runtime RUNNING, active Workspace membership, exact mapping and composition eligibility. Every eligible WindowProjection must have exactly one matching descriptor; ineligible projections must not have an active hit descriptor. A stale/ineligible projection cannot win a hit. A disagreement between recomputed eligibility and the Shell projection hint rejects the candidate.

### 4.2 Shell surfaces

SHELL_SURFACE descriptors must be owned by the exact Shell owner/generation and bound to the committed Shell composition revision. SystemRail and SystemTray remain distinct targets. OS-critical/recovery surfaces use a non-coverable semantic band and cannot be hidden or displaced by App content.

### 4.3 Composer regions

COMPOSER_REGION descriptors are Shell-owned subregions in the first reference implementation. Each must name one exact WINDOW or SHELL_SURFACE parent, fit within the parent's bounds and inherit its clipping. Only one child level is supported initially. Composer regions do not become keyboard focus targets merely because they are pointer-hit targets.

All first-wave bounds and input regions are absolute DisplayLogical rectangles. ComponentLocalSpace transforms, arbitrary nested transforms, polygons, paths and non-rectangular regions are deferred; a trusted Shell layout producer must resolve them before catalog publication.

## 5. Z-order, occlusion and modal policy

### 5.1 Semantic bands

The owner uses typed semantic bands with this relative precedence:

1. OS_CRITICAL / recovery;
2. OS_MODAL;
3. SHELL_OVERLAY;
4. SHELL_CHROME;
5. APP_CONTENT.

COMPOSER_REGION is resolved as a child of its exact parent, not as an arbitrary global band. Exact numeric band values and stack token ranges remain policy-owned and OPEN; this review does not invent numeric defaults.

Within a band, only a trusted Shell stack_order token decides order. The owner never infers order from WindowManager tuple order, active_window, target ID, insertion order or SceneGraph.z_index. Equal-priority overlapping peers with no unique trusted order produce NO_TARGET/ambiguous_overlap, never an alphabetical guess.

### 5.2 Input disposition and occlusion

Input disposition is independent from visual opacity:

- TARGET: an enabled interactive region returns its exact target and stops search;
- BLOCK: the region occludes lower surfaces and returns NO_TARGET;
- PASSTHROUGH: the region does not consume input and hit testing continues behind it.

A disabled or non-interactive surface must declare BLOCK or PASSTHROUGH explicitly; it cannot win a hit. OS_CRITICAL surfaces cannot be PASSTHROUGH. Hidden, closing, failed, stale or ineligible surfaces are excluded. Rectangles use half-open bounds: left/top inclusive, right/bottom exclusive.

A hit region is clipped to its own bounds, explicit clip rectangles, exact parent bounds (for Composer regions) and DisplayLogical viewport. Partial overlap is evaluated point-wise from top to bottom. No click-through occurs through a blocking surface. Equal-priority overlapping roots or sibling Composer regions without a unique stack order return NO_TARGET rather than selecting by insertion/alphabetical order.

### 5.3 Spatial modal scope

InteractionInputScope carries modality-specific allowed targets for POINTER, WHEEL and TOUCH, plus blocks_background and exact preemption metadata. When a modal scope blocks background, disallowed background targets are removed before hit selection. Every visible OS_MODAL/OS_CRITICAL surface that supports a modality must remain in that modality's allowlist; otherwise the candidate is rejected, preventing a filtered high-priority OS surface from exposing a lower modal target. If the point is outside all allowed modal regions, return NO_TARGET; never fall through to a blocked App target.

FocusScopeSnapshot remains separately validated for keyboard focus. FocusPolicy and InputRouter remain separate owners.

## 6. Hit-test algorithm contract

hit_test(snapshot, mapping, point, modality, coordinate_space) is synchronous, deterministic and side-effect free.

1. Validate exact current InteractionSceneSnapshot identity/revision/policy revision. Stale snapshot returns STALE with no target.
2. Validate exact DisplayMappingRef/provider generation/revision. Mismatch returns STALE.
3. Require coordinate_space=DISPLAY_LOGICAL. NORMALIZED returns DEFERRED.
4. Validate finite bounded point coordinates.
5. Resolve point against exact input-region rectangles and parent/viewport clips.
6. Apply the modality-specific InteractionInputScope before selecting a target.
7. Evaluate topmost eligible surface by semantic band and trusted stack_order.
8. TARGET returns HIT with exact InteractionTargetRef; BLOCK returns NO_TARGET and stops; PASSTHROUGH continues.
9. Ambiguous equal-priority overlap returns NO_TARGET. No eligible region returns NO_TARGET.

HitTestResult uses the existing spatial/1 contract and binds the exact scene snapshot, mapping, coordinate space, point, modality, target/no-target outcome and a stable bounded reason code. Reasons contain no user text, content, filenames or private payload.

Wheel always performs a fresh hit test and never inherits pointer capture. Keyboard routing is FocusPolicy-derived and never uses hit testing.

## 7. Pointer capture and touch target binding

### 7.1 Pointer capture

Only a valid pointer BEGIN HIT, accompanied by an exact APPLIED SeatInputStateReceipt for the same envelope/device/seat/event ID/sequence, may produce an InteractionCaptureGrant. The scene owner does not call SeatInputStateOwner; the adapter passes the immutable receipt as proof that the state owner accepted the exact event. The grant binds:

- exact InputStreamRef (device and stream generation);
- exact target object reference and separate target-owner generation/revision;
- exact DisplayMappingRef;
- exact Shell focus scope ID/generation;
- exact InteractionSceneSnapshot/policy revision and Shell transaction;
- grant identity and capture-eligible descriptor decision.

No wheel, touch, keyboard, pointer UPDATE or pointer-down without an exact stream may mint a grant. InputRouter remains the capture lease store and validates its own active pointer stream; the scene owner does not call InputRouter. If capture is not permitted for a streamed pointer BEGIN, later events on that exact stream are deferred/rejected; they are never re-hit-tested or retargeted as a fallback.

The scene owner retains a bounded issued-grant/fence ledger only to emit revocation facts. It does not become a second capture-lease owner. Captured UPDATE/END/CANCEL resolves through the exact issued grant and returns a target-bound spatial result; it does not perform a fresh geometric hit test. On END/CANCEL the grant reference is retired. Target removal/generation replacement, mapping replacement, Shell owner-generation change, Shell focus-scope ID/generation change, policy/modal preemption or loss of capture eligibility emits an exact typed fence. No retargeting is allowed for a captured stream.

### 7.2 Touch binding

TOUCH BEGIN performs one exact hit test and requires an exact APPLIED SeatInputStateReceipt for the same envelope/device/seat/event ID/sequence. It creates an immutable binding from exact InputStreamRef to exact target object generation, target-owner generation/revision, mapping and scene transaction. UPDATE/END/CANCEL require the matching APPLIED SeatInputStateReceipt and resolve through that binding; they may produce a target-bound spatial result using the current event's exact point, but never re-hit-test or retarget.

A scene transaction replacement, mapping replacement, target removal/generation change, modal preemption or loss of target eligibility fences the exact contact. The owner emits typed cancellation/fence facts only; its control API accepts upstream SeatInputStateOwner state-loss fences to clear the exact binding. It does not call SeatInputStateOwner or InputRouter.

SeatInputStateOwner remains the canonical owner of whether the contact is physically active. InteractionSceneOwner owns only the contact's spatial target binding. An upstream state-loss fence from SeatInputStateOwner is forwarded by a later adapter to InteractionSceneOwner and InputRouter so the exact binding/route is cleared; it is never translated into an ordinary user END. Conversely, a target/mapping/scene invalidation emitted by InteractionSceneOwner is forwarded to InputRouter only: it must not clear SeatInputStateOwner's physical contact state. Device disconnect/revoke is coordinated as two explicit ordered owner operations, not a cross-owner call.

## 8. Invalidation and atomicity

A new scene candidate is fully validated and capacity-checked before publication. One short owner lock serializes publication, hit-test snapshot selection and binding/fence mutation. No callback, I/O, await or cross-owner call occurs under the lock.

Fence delivery is an acknowledged bounded stream, not a permanent append-only list. The owner exposes read_fences(after_generation, limit) and acknowledge_fences(through_generation). Acknowledgement is monotonic and may advance only through a contiguous prefix already emitted to the caller. Acknowledged entries may be removed; unacknowledged entries, current fence high-water and active bindings are never evicted. The adapter acknowledges only after every required downstream owner operation succeeds. If the ledger is full, publication or binding mutation that needs another fence returns BACKPRESSURE without partial state change.

- Mapping generation replacement invalidates all pointer grants and touch bindings for the old mapping.
- Shell owner-generation replacement invalidates all scene entries and bindings.
- Target owner/object generation replacement, removal, hidden/closing/failed state or input-policy revocation invalidates bindings to that exact target.
- Modal preemption invalidates bindings whose target is no longer permitted by the exact InteractionInputScope.
- Shell FocusScope ID/generation change invalidates pointer capture grants because the A2.1 capture lease is bound to that exact Shell scope.
- A touch binding is tied to its exact scene transaction; a new scene transaction fences old touch bindings rather than silently retargeting them.
- Pointer capture may survive an unrelated scene update only if exact target object/owner generations, mapping, capture policy and modal permission remain unchanged. Otherwise it is fenced.
- No old scene, target generation, mapping or policy is resurrected after invalidation.
- An upstream SeatInputStateOwner fence is consumed through an explicit control method and clears the exact touch binding. Scene-originated target/mapping invalidation fences are delivered to InputRouter only; they do not clear physical contact state in SeatInputStateOwner.

All emitted fences have monotonic fence generations and exact stream/target/reason. Fence capacity is checked before scene publication; if all required fence facts cannot be retained, reject the candidate with BACKPRESSURE and leave the old scene/bindings unchanged.

## 9. Proposed hard bounds for A3.2.3.1

Constructor overrides may lower, never raise, these reference limits:

- 1 active display scene per owner instance;
- 64 WindowProjection entries per display (existing Shell limit);
- 256 total interaction surfaces per scene;
- 16 input rectangles per surface;
- 16 explicit clip rectangles per surface;
- 32 parent references per composed scene;
- 256 active pointer-grant/contact-binding entries;
- 256 retained scene-fence entries;
- 256 target-object generation high-water identities;
- 32 target-owner identity/generation/revision high-water entries.

No event/transition receipt FIFO is maintained by this owner; publication replay is bounded by the current exact Shell transaction and monotonic owner/source high-water. Active bindings, current generations, current scene and fence high-water are never evicted to make room. Capacity failure is typed and leaves the previous published scene unchanged.

## 10. A3.2.3.1 implementation allowlist and exclusions

Allowed files only:

- runtime/interaction_scene.py
- tests/test_interaction_scene.py

The implementation may define private/reference values for InteractionSurfaceDescriptor, InteractionSurfaceCatalogSnapshot, InteractionInputScope, capture grants, touch bindings and scene fences in the new module. Its public control surface includes publish_scene, snapshot, surface_descriptor, hit_test, issue_pointer_capture_grant, resolve_pointer_capture, bind_touch_begin, resolve_touch_binding, apply_upstream_state_fence, invalidate_mapping, shutdown, read_fences and acknowledge_fences. surface_descriptor(scene, target) returns the exact current descriptor (including target-owner generation/revision) and returns no descriptor for a stale scene. invalidate_mapping(exact_ref) emits MAPPING_CHANGED fences and retires the owner; a replacement display mapping/provider must use a new owner generation. shutdown emits SHUTDOWN fences. Fence acknowledgement is permitted only through a contiguous prefix already returned by read_fences. It must consume existing ShellCompositionSnapshot, DisplayMappingSnapshot and spatial/1 InteractionSceneSnapshot/HitTestResult. It must not modify runtime/spatial_contracts.py or any existing owner.

No A2.1 Router changes, shared-contract edits, FocusPolicy changes, Shell/WindowManager/DisplayMapping implementation changes, Accessibility tree changes, Presentation/SceneGraph changes, OS service, IPC, persistence, provider authentication, platform, hardware or L5 tests.

### Required test matrix

- exact Shell transaction/catalog/mapping/WindowManager generation and revision binding, including owner/source high-water when no Window descriptors are present;
- exact current-scene surface_descriptor lookup and target-owner stamp;
- DisplayMapping snapshot content cannot change without its owner revision; exact mapping invalidation retires the owner with typed fences;
- WindowRef object generation distinct from WindowManager owner generation;
- window eligibility recomputation and stale/ineligible target rejection;
- ShellSurface ownership and distinct SystemRail/SystemTray identities;
- Composer parent/clip containment and one-level nesting;
- semantic band ordering, explicit stack order, ambiguous overlap rejection;
- TARGET/BLOCK/PASSTHROUGH occlusion, including disabled/non-interactive surfaces;
- modal pointer/wheel/touch scope independent from FocusScope; visible OS_MODAL/OS_CRITICAL surfaces remain allowlisted; OS_CRITICAL cannot pass through;
- DisplayLogical boundary and half-open rectangle behavior; NORMALIZED DEFERRED;
- mapping/scene stale hit result has no target;
- wheel fresh hit and no capture inheritance;
- pointer BEGIN-only capture grant, exact stream generation and target-owner stamp;
- captured pointer target stability and exact invalidation fences;
- touch BEGIN binding, exact UPDATE/END generation and no retarget after scene invalidation;
- upstream state-loss fence clears exact touch binding without fabricating END;
- capacity/backpressure leaves prior scene and active bindings unchanged; fence acknowledgement requires a delivered contiguous prefix;
- immutable snapshots, deterministic order, one revision per visible publication, no callbacks/I/O/cross-owner locks.

## 11. Follow-on dependency

A3.2.3.1 is ACCEPTED at bounded in-process synthetic-reference maturity. Complete these independent prerequisites before A3.2.4 adapters:

- W4.13-A3.2.1.1 — Target Owner/Object Generation Projection Correction. Resolve the shared wording/implementation ambiguity, preserve target-object generation separately from OwnerRevisionStamp.generation, and use owner generation for the legacy A2.1 target.
- W4.13-A3.2.2.2 — SeatInputStateOwner Fence Delivery/Acknowledgement (ACCEPTED). Bounded read cursor and contiguous emitted-fact acknowledgement reclaim only downstream-completed prefixes; see docs/SEAT_INPUT_STATE_FENCE_DELIVERY.md.
- W4.13-A3.2.2.3 — DeviceRef/InputStreamRef Generation High-water (ACCEPTED). Non-evictable provider/device/stream generation ledgers; see docs/SEAT_INPUT_STATE_GENERATION_HIGHWATER.md.
- W4.13-A2.1.1 — InputRouter Input/2 Cancellation Fence (ACCEPTED). Additive control API preserves exact InputStreamCancellationV2 and UPSTREAM_STATE_LOSS separately from Input/1; see docs/INPUT_ROUTER_OWNER_ARCHITECTURE.md and its acceptance record.

InteractionSceneOwner implements its own bounded acknowledged scene-fence stream: read_fences advances a delivery high-water and acknowledge_fences accepts only a contiguous delivered prefix. A3.2.4 adapters may acknowledge source fences only after all required downstream operations succeed. The adapter must sequence SeatInputStateOwner acceptance → exact InteractionSceneOwner binding/resolve → InputRouter projection/route; an event without an APPLIED state receipt and current-scene result must not be routed. These prerequisites do not change the frozen Input/1 event ABI.

A3.2.3.1 is a bounded synthetic in-process reference only. It does not claim a real Shell surface-catalog producer, compositor, OS service, hardware path or production hit-test service exists.
