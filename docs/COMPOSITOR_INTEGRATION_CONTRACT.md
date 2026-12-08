# Backend-neutral Compositor Integration Contrac

**Work package:** W4.15-A1 revised by W4.15-A2.1, A2.3 and implemented within A2.6
**Maturity:** SINGLE-WINDOW CPU SOFTWARE REFERENCE — A2.6 ACCEPTED; physical/backend and broader composition remain gated
**Date:** 2026-12-08
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`
**Revision note:** A2.3 supersedes A2.1's multi-window ordering assumption. A2.6 implements the single eligible application window transaction behind a shared CompositionFreshnessGate. The accepted implementation is bounded to in-process CPU software output and the exact limits below; it does not authorize or claim physical/backend presentation.

A3.12.1 defines the normative short-Gate migration contract in docs/COMPOSITOR_SHORT_GATE_TRANSACTION_CONTRACT.md; it does not change accepted A2.6 implementation or authorize Runtime/test edits.

## 1. Purpose and explicit scope

This contract defines a deliberately narrow **single-window CPU software-composition candidate**. It binds one eligible application window projection to one immutable active SceneFrame, converts scene-local geometry through window-logical and display-logical coordinates, and rasterizes through the existing bounded CPU reference rasterizer.

The one-window slice is valuable as a deterministic vertical integration test for scene-to-window placement, viewport translation, rational scale, orthogonal rotation, clipping, pixel-center coverage, working-space output and LKG failure behavior. It deliberately avoids inventing inter-window visual order.

**A2.6 implementation is accepted within the bounded software slice.** The four input owners share one exact Gate; the compositor holds it from before capture through publish/discard. Presentation callbacks and lease release occur outside Gate/owner locks with per-application reservations. The Gate protects these four owner states only and does not make upstream authorities globally atomic. Exact implementation and test evidence: records/W4_15_A2_6_COMPOSITION_FRESHNESS_AND_SOFTWARE_COMPOSITOR_ACCEPTANCE_2026-12-08.md.

This is not a complete desktop compositor. It does not establish system-shell composition, multi-window stacking, physical display output, monitor dimensions, native backend support or production presentation timing.

### 1.1 Single-window candidate inclusions

- Exactly one DisplayMappingSnapshot, available and pinned by exact DisplayMappingRef, owner generation and revision.
- Exactly one accepted ShellDisplayComposition selected from one ShellCompositionSnapshot.
- Exactly one eligible application WindowProjection for the selected display. Eligibility is exactly: composition_eligible=True, visibility=VISIBLE, app_runtime_state=RUNNING, lifecycle=READY. Zero eligible projections returns unavailable; more than one returns REJECTED_MULTI_WINDOW. The compositor must not choose the first, lowest, highest or otherwise preferred projection.
- Exactly one matching AppPresentationState and non-null last_known_good SceneFrame, joined by the exact application_id string. The AppInstanceRef identity limitation in §3.1 remains.
- An explicit scene-local extent supplied in the immutable input envelope. Its origin is (0,0) and its width/height must exactly equal the projected window's logical width/height. No implicit fit, stretch, crop-to-fit or scale-to-window behavior is permitted.
- Only solid-color rectangle commands. Asset-backed and shaped-text commands reject the candidate; no prepared asset or glyph lease is borrowed.
- Caller-supplied raster dimensions must equal the exact DisplayMapping-derived dimensions and satisfy the actual RasterLimits.
- One layer only. There is no inter-window ordering decision; the SceneFrame's own command order and z_index remain authoritative inside that layer.
- CPU raster output as the existing immutable PixelSurface: RGBA8_PREMULTIPLIED, LINEAR_SRGB, PREMULTIPLIED.
- A synchronous candidate and one prior Software Output LKG. Authoritative publication is allowed only after a future cross-owner freshness gate is designed, implemented and enforced.

### 1.2 Explicit exclusions

- More than one eligible window in a display transaction; no use of WindowProjection tuple order as visual order.
- SystemShellSurface and SystemFallbackSurface pixel layers. A visible system/recovery/security surface requirement rejects the candidate rather than publishing an incomplete image.
- Asset-backed and shaped-text frames until atomic snapshot-plus-lease capture exists.
- Any claim that application-ID equality proves exact AppInstanceRef owner/instance/generation identity.
- Any claim that plain owner snapshot re-reads guarantee freshness through publication.
- Native output encoding, display transfer function, HDR, wide gamut, monitor calibration or physical pixel claims.
- Backend Submit/Complete/fence lifecycle, DRM/KMS, GPU, Wayland/X11, scanout, real-time scheduling, physical display or input-to-photon claims.
- Multi-display synchronization, asynchronous queues, cross-process recovery, persistence or crash recovery.
- Accessibility truth derived from pixels; Accessibility and InteractionScene revision binding remains a separate gate.

## 2. Current authoritative owners and exact source boundaries

| Owner | Existing source-backed contract | First-slice use | Boundary retained |
|---|---|---|---|
| WindowManager / ShellCompositionCoordinator | ShellCompositionSnapshot → ShellDisplayComposition → WindowProjection tuple; each projection includes AppInstanceRef, LogicalRect, lifecycle, visibility, runtime state and eligibility. _derive_candidate() sorts by (owner_id, window_id, generation). | Select exactly one eligible projection; reject multiple eligible projections. | Tuple order is identity sort, explicitly not render order; no trusted render-stack token or system-surface geometry exists. |
| DisplayMappingProvider | DisplayMappingSnapshot with exact DisplayMappingRef, owner generation/revision, logical viewport/safe area and descriptor logical space, rational scale and rotation. | Pin exact mapping and validate projection mapping identity plus logical-space identity. | Supplies logical mapping, not raster pixel dimensions or physical DPI. |
| PresentationSupervisor | PresentationSnapshot with AppPresentationState keyed by application_id; active_prepared_frame() is a separate accessor. | Read immutable active semantic frame by application ID. | Snapshot and mutation methods have no shared owner lock/reservation; this owner cannot currently participate in a race-free cross-owner publication barrier. |
| SceneGraph | SceneFrame(scene_id, generation, commands); commands carry bounds, z-index, opacity, clip and content metadata. | Consume immutable frame accepted by PresentationSupervisor. | SceneFrame has no declared extent, AppInstanceRef, source owner/generation, mapping or Shell revision. |
| SoftwareRasterizer | Transform2D, RasterCommand, render_scene(), render(), bounded RasterLimits and immutable PixelSurface. | CPU reference output after explicit transform/clip conversion. | render_scene() does not apply the scene/window/DisplayMapping coordinate chain automatically. |
| Legacy DisplayBroker | Mutable Surface and metadata-returning composite(). | Not used. | Not a canonical compositor, pixel output or backend completion owner. |
| Accessibility / InteractionScene | Separate semantic and interaction owners. | No pixel-derived semantics. | Same-revision integration remains deferred. |

Each owner retains its own identity, generation and revision domain. The compositor must not compare unrelated revision integers as if they shared a counter.

## 3. Single-window immutable input envelope

Names in this document are conceptual contract vocabulary, not frozen Python symbols.

A future SoftwareCompositionInput must bind:
- compositor instance identity/generation;
- one ShellCompositionSnapshot and its composition_revision;
- exactly one ShellDisplayComposition contained in that snapshot;
- exactly one eligible WindowProjection in that display composition, selected by §1.1;
- one DisplayMappingSnapshot whose ref, owner generation and revision exactly match the selected Shell display composition and projection geometry; projection.geometry.space_id must also equal the mapping descriptor/viewport logical space;
- one PresentationSnapshot and its supervisor generation;
- exactly one AppPresentationState selected by the projection's application_id;
- one immutable SceneFrame equal to that state's last_known_good;
- an explicit scene-local extent (0,0,window_width,window_height), supplied by a trusted frame producer/input adapter; it is not inferred from SceneFrame;
- caller-supplied raster width/height;
- one deterministic transaction ID and a fingerprint over all source identities/revisions, mapping, selected projection/frame, scene extent and target dimensions.

Zero eligible projections returns UNAVAILABLE; more than one returns REJECTED_MULTI_WINDOW. Never choose by Shell tuple position or identity sort. Non-eligible projections may be excluded only by their explicit typed state; unknown or malformed state rejects.

### 3.1 Projection-to-presentation join and identity limitation

For the sole eligible projection:
1. Require composition_eligible=True, visibility=VISIBLE, app_runtime_state=RUNNING and lifecycle=READY.
2. Require projection.geometry.mapping to equal the exact selected DisplayMappingSnapshot.ref and projection.geometry.space_id to equal the mapping descriptor/viewport space_id.
3. Find AppPresentationState by the exact projection.app_instance.application_id string.
4. Require status=RUNNING, fallback is None and non-null last_known_good SceneFrame.
5. Require the frame to contain only solid-color rectangle commands as described in §4.2.

**Identity caveat:** this join proves only that the projection's application ID equals the PresentationSupervisor map key. AppPresentationState does not carry AppInstanceRef, and SceneFrame does not carry App instance owner/ID/generation. One-window-only removes inter-window selection ambiguity but does not solve this identity gap. A future trusted lifecycle/presentation binding is required before claiming exact AppInstanceRef-to-frame identity.

### 3.2 Cross-owner freshness is a blocking gate

A2.4 has specified a proposed shared Composition Freshness Gate for WindowManagerService, ShellCompositionCoordinator, DisplayMappingProvider and PresentationSupervisor. The same injected gate must serialize every relevant public mutation against the compositor's capture→validate→rasterize→publish/discard interval. The gate is a synchronization primitive, not a canonical state owner or shared revision counter.

The design requires gate-before-owner lock order, no nested owner locks, no external callbacks under gate/owner locks, bounded acquisition with fail-closed backpressure, two-phase reservation/revalidation around Presentation Asset Preparer callbacks, and a separate AssetAsyncCoordinator lock because its current queue/job/lease state is not thread-safe. It guarantees stability only for the four captured target-owner states; it does not claim global atomicity across upstream source owners.

Current code does not implement this gate; PresentationSupervisor currently has no local lock. Snapshot re-reads are not a substitute. Detailed mutation inventory, locking protocol, failure behavior and future acceptance matrix: docs/COMPOSITOR_CROSS_OWNER_FRESHNESS_PROTOCOL.md.

**Historical A2.5 readiness disposition:** the exact Gate API, Presentation reservation protocol, CompositorDomain/SoftwareCompositor components, proposed Runtime/test allowlist and acceptance matrix were recorded in records/W4_15_A2_5_COMPOSITOR_FRESHNESS_IMPLEMENTATION_READINESS_REVIEW_2026-12-08.md. At that point implementation was not yet authorized; the user subsequently authorized A2.6, which is now accepted within the bounded scope documented below. A2.5 itself made no Runtime/test changes.

## 4. Single-window layer and scene command model

A first-slice SoftwareSceneLayer contains:
- exact sole WindowProjection identity and source revision;
- exact AppPresentationState.application_id join key;
- exact immutable SceneFrame.scene_id and generation;
- projected window logical display rectangle and exact mapping reference;
- explicit scene-local extent from §3;
- one composed scene-local → window-logical → display-logical → raster transform;
- raster-space clip equal to the intersection of transformed window bounds, transformed DisplayMapping safe area and target extent;
- immutable solid-color commands in original frame tuple order.

There is no inter-window ordering. Do not use Shell projection tuple order, active_window, InteractionScene stack order or a fabricated global z-index. Within the single SceneFrame, retain each command's z_index; Rasterizer sorts ascending by (z_index, original tuple position).

### 4.1 Scene extent and size policy

SceneFrame has no declared width/height or scene-origin field. Do not infer extent from the union of command bounds: empty frames have no union and sparse content does not define the app coordinate space.

The future input envelope therefore requires a trusted explicit scene_extent with origin exactly (0,0) and width/height exactly equal to WindowProjection.geometry.width/height. This is a producer assertion, not a current SceneFrame field; producer/adapter trust boundary must be specified before implementation. Every command bounds rectangle and command-local clip must be finite and contained in that extent. Out-of-extent geometry rejects rather than silently cropping or scaling. Empty frames are valid transparent content when explicit extent is present.

No fit, stretch, letterbox, viewport-relative scale or device-pixel-ratio adjustment is inferred. A different app logical scene size requires a separately specified app-surface sizing contract.

### 4.2 Eligible SceneFrame subse

Accept only DrawCommand values with solid fill_color, no asset and no shaped_text. A command lacking solid fill or carrying asset/text content rejects the whole candidate as UNSUPPORTED_CONTENT; it is not silently dropped. SceneFrame command tuple order is the stable tie-breaker for equal z_index. Per-command clipping is intersected with window and display clips after conversion to raster space.

## 5. System shell and fallback policy

The first slice does not synthesize geometry or draw commands for `SystemShellSurface` or `SystemFallbackSurface`.

- `SystemShellSurface.visible/message/presentation_mode` remains semantic PresentationSupervisor state; it is not a pixel layer.
- `SystemFallbackSurface.bounds/message` is not a compiled SceneFrame and does not establish a trusted system surface catalog or z-order.
- A transaction requiring a visible recovery/security/OS-critical pixel overlay is rejected as unsupported by this first-slice contract. It must not publish an application-only image while implying the critical overlay was composed.
- A future system-layer slice requires an authoritative system surface owner/catalog with stable identity, owner generation, bounds, mapping, visibility, ordering, policy and accessibility/input relationship. No geometry or priority is guessed here.

## 6. Asset and glyph lifetime policy

No prepared assets or glyph masks are consumed in this first slice. Any frame containing `DrawCommand.asset` or `DrawCommand.shaped_text` is rejected as `UNSUPPORTED_CONTENT` before rasterization.

This is deliberate: `PresentationSnapshot` and `active_prepared_frame(application_id)` are separate reads, while `present_pending()` promotes semantic LKG and transfers/releases prepared leases as part of PresentationSupervisor ownership. A compositor must not infer lease validity from the snapshot generation or retain a reference after the owner may release it.

A later asset-enabled slice must choose one of:

- add an explicit atomic PresentationSupervisor capture object that binds snapshot generation, frame identity and lease ownership; or
- copy all prepared pixel/glyph data into compositor-owned bounded immutable memory under a documented lease protocol before rasterization.

Asset lease retirement and output-buffer retirement remain distinct lifetimes. Neither may be released based solely on the other's completion.

## 7. Scene-to-window-to-display-to-raster transform and target dimensions

Caller supplies positive integer raster width and height. These are software target dimensions, not physical monitor discovery.

Let projected window logical display rectangle be (wx,wy,ww,wh), scene-local point be (sx,sy) with origin (0,0), mapping viewport origin be (vx,vy), viewport extent be (W,H), and rational scale be s = scale_numerator / scale_denominator.

Apply exactly this chain:
1. Scene-local → window-logical/display-logical: X=wx+sx, Y=wy+sy. No implicit scene-to-window scaling is permitted because explicit scene extent must equal (ww,wh).
2. Viewport-local scaled coordinates: u=(X-vx)*s, v=(Y-vy)*s.
3. Clockwise display rotation:
   - 0°: (rx,ry)=(u,v)
   - 90°: (rx,ry)=(s*H-v,u)
   - 180°: (rx,ry)=(s*W-u,s*H-v)
   - 270°: (rx,ry)=(v,s*W-u)
4. Derive equivalent affine Transform2D by composing scene translation (wx,wy), viewport-origin subtraction, rational scale and rotation in that order. Matrix composition order is not interchangeable. Attach the result to each RasterCommand; never mutate source SceneFrame/DrawCommand.
5. Target dimensions are ceil(s*W) × ceil(s*H) for 0°/180° and ceil(s*H) × ceil(s*W) for 90°/270°. Caller dimensions must match exactly and satisfy actual RasterLimits.
6. Transform all four corners of window, safe area, command bounds and command clip. Quarter-turn rotations preserve axis alignment. Form raster AABBs, floor minima/ceil maxima, and intersect clips with target extent. RasterCommand.clip is raster-space, matching Rasterizer.
7. Rasterizer pixel-center coverage remains authoritative: candidate integer bounds use floor/ceil, while a pixel is painted only when its center inverse-maps inside original command bounds and raster-space clip. Empty intersections paint no pixels.

Exact DisplayMapping safe_area is clip authority. Do not apply safe insets twice. Window bounds are also mandatory clip, preventing commands from painting outside the projected window. Apply descriptor rotation once; no later target rotation.

**Source boundary:** SoftwareRasterizer._pixel_bounds() transforms all four corners and uses floor/ceil; _draw_command() inverse-maps pixel centers; RasterCommand.clip is raster-space. render_scene() does not apply this coordinate chain. A future compositor needs a separately tested adapter or equivalent explicit RasterCommand values.

## 8. Working color and pixel contrac

The first slice publishes only the existing `PixelSurface` working representation:

- pixel format: `RGBA8_PREMULTIPLIED`;
- color space: `LINEAR_SRGB`;
- alpha: `PREMULTIPLIED` in linear light.

This output is not ordinary display-encoded sRGB and does not imply a monitor-ready image. No output transfer function, HDR, wide-gamut, calibration, dithering or hardware color pipeline is claimed. The compositor preserves the Rasterizer's exact metadata and rejects any incompatible output rather than relabeling bytes.

## 9. Software output transaction and LKG

Intended synchronous in-process transaction:
1. ACQUIRE — acquire the future cross-owner freshness gate before reading any owner.
2. CAPTURE — while gate is held, capture immutable WindowManager-derived Shell composition, DisplayMapping and Presentation snapshots.
3. BIND — validate exact identities/generations/revisions, one display, exactly one eligible projection, one matching frame and explicit scene extent.
4. ADMIT — reserve one temporary candidate within actual Rasterizer limits; never evict active Software Output LKG.
5. COMPOSE — construct the single transformed/clipped layer and preserve SceneFrame command order/tie behavior.
6. RASTERIZE — invoke CPU Rasterizer with exact target dimensions.
7. VALIDATE — verify PixelSurface dimensions, byte extent, pixel format, color space and alpha mode.
8. PUBLISH OR DISCARD — while freshness gate is held, atomically replace Software Output LKG or discard candidate and preserve prior LKG.
9. RELEASE — release gate on every path, including exceptions.

The compositor publication lock protects only its own LKG pointer; it does not provide upstream freshness. The future gate must be the outer serialization authority and remain held through publication/discard. No owner lock may be held while calling another owner; the future protocol must define one lock order and ensure every relevant mutator participates.

**Current readiness:** steps 1–3 and 8 cannot be guaranteed by current owner APIs. This is a target contract only. No runtime/compositor.py, adapter or test allowlist is issued by A2.3. Do not implement a weaker re-read approximation and call it accepted.

Semantic LKG remains owned by PresentationSupervisor and may advance independently unless the future shared gate serializes that mutation. Software Output LKG is separate. There is no Backend Completion LKG.

## 10. Resource limits and admission

Reuse existing authoritative bounds rather than inventing independent capacities:

- Shell projection count: at most 64 per display, as defined by `ShellCompositionLimits.max_windows_per_display`.
- Raster target dimensions, pixels, bytes, working memory, command count and pixel operations: enforce the actual `RasterLimits` instance passed to the Rasterizer; default values are 4096×4096 max dimensions, 4 Mi pixels, 16 MiB output bytes, 32 MiB working bytes, 4096 commands and 16 Mi pixel operations.
- Each SceneGraph remains bounded by its own existing `max_nodes` and command production behavior; the compositor additionally enforces the aggregate Rasterizer command limit after expansion.
- Exactly one display per transaction; no transaction queue; one active output plus one temporary candidate.

The compositor must not assume that one owner's cap can be substituted for another's. Any new retained receipt history, asynchronous queue, multi-buffer pool, or backend in-flight limit is out of scope until separately specified and justified.

## 11. Failure outcomes

The first slice uses a typed outcome vocabulary at the contract level:

- `REJECTED`: malformed identity, unsupported policy/content or unresolved required input.
- `STALE`: any relevant owner generation/revision or mapping binding changes before publication.
- `BACKPRESSURE`: target or raster work exceeds the existing bounded resource limits, or the temporary candidate cannot be admitted.
- `UNSUPPORTED_CONTENT`: asset-backed, shaped-text, or system-overlay content requires an excluded integration.
- `FAILED`: rasterization or output validation fails.
- `PUBLISHED`: immutable Software OutputFrame became the active Software Output LKG.

No failure outcome advances Software Output LKG. No old output is reinterpreted under a new DisplayMapping generation. A mapping rotation/invalidation requires a fresh transaction and fresh output.

## 12. Deferred integration gates

| Gate | Required before claiming it |
|---|---|
| Exact App instance binding | A trusted lifecycle/presentation contract binding `AppInstanceRef` owner/instance/generation to the active frame; application ID equality alone is insufficient |
| System shell/recovery layers | Authoritative system surface catalog and compiled pixel-ready frames with geometry, ordering, policy and accessibility/input relation |
| Asset/glyph content | Atomic snapshot-plus-lease capture or a documented bounded copy/lease protocol |
| Output encoding | Explicit source/destination color, transfer function, channel order, alpha and deterministic conversion tests |
| Accessibility/InteractionScene | Explicit same-composition revision binding or an explicitly versioned supported projection relationship |
| Backend | Versioned target/buffer/submit/completion/fence/loss/recovery interface and separate mock acceptance |
| Multi-display | Per-display transaction model plus any required synchronized presentation contract |
| Persistence/crash recovery | Durable transaction/output journal and owner restart/reconciliation protocol |

## 13. Single-window acceptance matrix (proposed; not authorized)

A later owner-protocol design and implementation-readiness review must select the exact Runtime/test allowlist. Minimum eventual matrix:
1. Exact single-display Shell ↔ DisplayMapping ref/generation/revision and logical-space binding.
2. Eligibility predicate composition_eligible, VISIBLE, RUNNING, READY; zero eligible unavailable; more than one rejects; no tuple-order selection.
3. Exact Shell snapshot/display composition membership; prove identity-sorted tuple is never used as visual order.
4. Projection mapping identity and application-ID join; assert AppInstanceRef identity non-claim.
5. Presentation state RUNNING, no fallback, non-null active LKG frame.
6. Explicit scene extent required; origin (0,0), dimensions exactly projected window; reject commands/clips outside; no implicit scale-to-fit.
7. Solid-rectangle-only acceptance; asset-backed, shaped-text and unsupported commands reject whole candidate.
8. Scene-local → window-logical → viewport-local → rational scale → all four rotations; test non-zero window/viewport origins, fractional scale, all corners, floor/ceil rounding and exact dimensions.
9. Window-bounds, safe-area, command-local and target-extent clipping; pixel-center coverage against Rasterizer.
10. Raster width/height/byte/working-memory/command/pixel-operation rejection using configured RasterLimits.
11. Deterministic internal command order, including equal-z stable tuple order.
12. PixelSurface metadata and exact payload extent; no output color relabeling.
13. Cross-owner gate: concurrent WindowManager, Shell, DisplayMapping and PresentationSupervisor mutations blocked/serialized from capture through publish/discard; all mutation paths participate; lock-order/deadlock/exception-release tests.
14. Gate acquisition backpressure/failure preserves prior Software Output LKG.
15. Any candidate failure preserves prior LKG; success atomically swaps immutable output while gate is held.
16. Visible SystemShell/SystemFallback/security/recovery overlay requirements reject rather than publish incomplete output.
17. No asset lease accessor, backend, display server, physical device or hardware path is invoked.

The exact Runtime/test allowlist that governed A2.6 was defined by W4.15-A2.5 in records/W4_15_A2_5_COMPOSITOR_FRESHNESS_IMPLEMENTATION_READINESS_REVIEW_2026-12-08.md and was explicitly authorized before implementation. tests/test_scene.py, tests/test_rasterizer.py and tests/test_presentation.py remained outside the allowlist.

## 14. A2.3 scope correction and readiness status

A2.3 corrects A2.1's multi-window assumption. Shell projection tuple is a stable WindowRef identity sort, not visual stacking order; the first slice therefore accepts exactly one eligible application window and rejects multiple eligible windows. This avoids inventing inter-window order or borrowing InteractionScene's separate interaction stack.

The coordinate contract composes scene-local coordinates, projected window translation, viewport-origin subtraction, rational scale, clockwise quarter-turn rotation, window/safe-area/target clipping and Rasterizer pixel-center coverage. Because SceneFrame has no declared extent, a trusted explicit scene extent is required and must exactly match projected window dimensions; no implicit scale-to-fit is allowed.

The one-window CPU slice is a useful, testable vertical milestone for geometry, clipping, raster output and LKG failure behavior. It is not a complete desktop compositor and does not validate multi-window visual stacking, system shell pixels or physical presentation.

**Readiness decision: NOT READY FOR IMPLEMENTATION.** Current Shell, DisplayMapping, WindowManager and PresentationSupervisor owners cannot guarantee cross-owner freshness from capture through Software Output LKG publication. Snapshot re-reads leave a race window; a compositor-local lock cannot block upstream mutations. A future shared, enforceable serialization/freshness protocol must cover all relevant mutation entrypoints and be reviewed before implementation. A2.3 does not claim such a gate exists and issues no Runtime/test allowlist.

Remaining non-claims: exact AppInstanceRef-to-frame identity; system/recovery pixels; asset/glyph leases; multi-window visual order; output color encoding; Accessibility/InteractionScene same-revision binding; backend completion; multi-display; persistence/crash recovery; physical display/hardware.

**Next candidate:** W4.15-A2.4 — cross-owner compositor freshness/serialization protocol design (documentation/static owner review only). Inventory every relevant mutation path, define enforceable gate owner and lock order, prove all writers participate, specify bounded acquisition/failure behavior, and establish deadlock/exception-release tests. Only after A2.4 and a fresh readiness review may separate implementation authorization be considered.


## W4.15-A2.6 implementation disposition

A2.6 adds runtime/composition_freshness.py, runtime/compositor_domain.py and runtime/software_compositor.py; injects the shared Gate into WindowManagerService, ShellCompositionCoordinator, DisplayMappingProvider and PresentationSupervisor; adds Presentation callback reservations and AssetAsyncCoordinator serialization. The SoftwareCompositor accepts exactly one eligible app window, solid-color rectangle commands, exact mapping/shell/presentation snapshots, explicit scene extent and mapping-derived raster dimensions. It publishes one CPU PixelSurface LKG only after successful validation/rasterization while holding the Gate.

Validation: 190 selected tests passed across eight explicitly enumerated test files; exact eight Runtime and eight test files passed py_compile; git diff --check passed. No broad pytest, tests/l5, hardware, VM, display backend or physical device operation.

The following remain outside A2.6: exact AppInstanceRef-to-frame binding, multi-window visual order, SystemShellSurface/SystemFallbackSurface pixel composition, asset/text frames, same-revision Accessibility/InteractionScene capture, physical display/backend completion, persistence and cross-process recovery. The exact limitations and defect disposition are in the A2.6 acceptance record.


## W4.15-A3.0 — broader composition static review disposition

A3.0 inspected exact application/frame identity, multi-window visual order, system/recovery surfaces, prepared asset/glyph lifetime and Accessibility/InteractionScene revision coherence. The review is accepted as static-only; it does not authorize Runtime/test changes.

- **App identity:** WindowProjection carries exact AppInstanceRef, but PresentationSupervisor maps by application_id and SceneFrame carries no app/instance/window identity. Concurrent instances of one application are valid, so application_id equality is insufficient.
- **Visual order:** Shell projection tuples are WindowRef identity-sorted. Scene z_index is local to one frame. InteractionSurfaceDescriptor.stack_order and SurfaceBand are currently hit-test inputs; InteractionSceneOwner does not render, and the Shell transaction contract leaves numeric z-order/geometry open. No production Shell surface-catalog producer is present.
- **System surfaces:** SystemShellSurface has visibility/message/mode only. SystemFallbackSurface has application_id/message and app-frame-derived Rect only. Neither carries a stable surface identity, DisplayMapping-bound geometry, render content, clipping or visual order. Shell-owned interaction descriptors are not linked to these presentation surfaces and contain no pixels.
- **Assets/glyphs:** PreparedFrameAssets is immutable and READY image pixels are copied into immutable ColorBuffer bytes. However, PresentationSnapshot and prepared-frame accessors are separate, with no named compositor bundle API; glyph masks have a bounded service/output type but no frame-scoped owner or exact frame/resource binding.
- **Accessibility/InteractionScene:** InteractionSceneSnapshot binds Shell transaction and DisplayMapping; SemanticTreeSnapshot has its own tree/source revisions. SemanticBoundsRef carries only an independent bounds identity and mapping_revision. There is no common composition revision vector or exact semantic-to-rendered-frame binding. Semantic order_key is not visual stack order.

**Decision:** broader multi-window/system-surface/asset-text composition is NOT READY for Runtime implementation. No Runtime/test allowlist is issued. The next candidate is W4.15-A3.1 documentation-only cross-domain source-binding and canonical surface-catalog contract design; a separate A3.2 readiness review must precede any implementation proposal. Full source inventory and dependency order: records/W4_15_A3_0_MULTI_WINDOW_SYSTEM_SURFACE_STATIC_SCOPE_REVIEW_2026-12-08.md.


## W4.15-A3.1 — cross-domain binding design

The documentation-only design is now recorded in `docs/COMPOSITOR_CROSS_DOMAIN_BINDING_CONTRACT.md`. It defines exact AppInstanceRef/frame identity, optional exact WindowRef binding, Shell-owned canonical visual surface catalog and total order, first-class system/recovery/security surfaces, frame-bound prepared image/glyph resources, reservation/prepare/revalidation, and a shared CompositionBundle revision vector consumed by separate InteractionScene and SemanticTree projections.

This does not alter A2.6 acceptance or authorize broader Runtime/test work. The proposed Shell catalog producer and cross-domain bundle are not claimed to exist in Runtime. Dynamic/user-derived accessibility disclosure remains blocked by the independent Privacy/Consent authority gap. W4.15-A3.2 must review implementation readiness before any exact Runtime/test allowlist is proposed.

## W4.15-A3.3 — normative cross-domain authority closure

A3.3 closes the A3.1 conceptual contract with normative rules in docs/COMPOSITOR_CROSS_DOMAIN_BINDING_CONTRACT.md §§12–19:

- canonical immutable frame identity is exact (AppInstanceRef, frame_source_revision); lifecycle and frame revisions remain distinct, and application_id is legacy-only;
- visual-bands-v1 fixes back-to-front band ranks and Shell-issued non-reused stack sequence;
- system/recovery/security surfaces are Shell-owned immutable visual models with required-surface manifests and critical LKG invalidation/failsafe behavior;
- prepared image/glyph resources bind exact frame/manifest/font identities and use explicit reservation, copy, retirement and late-result release;
- CompositionBundle uses an owner-specific revision vector, one shared short freshness Gate, acyclic lock order and callbacks outside locks;
- InteractionScene and SemanticTree bind to the same catalog/bundle; semantic order remains separate from visual order; Privacy/Consent remains a live independent authorization authority;
- aggregate admission accounts simultaneous actual allocations, prior LKG and pending retirement; concrete aggregate caps require an evidenced platform profile and are not guessed.

A3.3 is documentation-only and ACCEPTED. It does not make the repository ready for multi-surface Runtime implementation and issues no Runtime/test allowlist. A3.2's NOT READY conclusion remains in force. The sole proposed next step is W4.15-A3.4 AppInstance/Frame Identity Foundation Static Scope Review, pending separate authorization. A2.6 remains accepted and unchanged.


## W4.15-A3.4 — AppInstance / Frame identity static review

A3.4 confirms that GraphApplicationSupervisor already produces exact AppInstanceRef lifecycle records/events and AppLifecycleAdapter preserves those references. However, this identity does not reach the frame publication or Presentation boundary:

- SceneFrame remains (scene_id, generation, commands); SceneGraph generation is a local mutation counter, not the per-AppInstance frame_source_revision.
- PresentationSupervisor state, LKG, pending queue, reservations, polling and close are application_id-keyed.
- SpatialIntegrationHarness handoff accepts any eligible projection with the matching application_id and submits by application_id; it does not bind the supplied frame to the exact selected AppInstanceRef.
- PreparedFrameAssets and AssetAsync scene namespaces omit AppInstanceRef/frame_source_revision; same application_id + scene_id + SceneGraph generation can collide across instances.
- Lifecycle terminal states reach WindowManager but do not revoke exact-instance Presentation state/resources.

**Decision:** lifecycle identity source PARTIALLY READY; frame publication authority NOT PRESENT; Presentation/asset identity integration NOT READY. No Runtime/test allowlist is issued. A3.4 findings remain prerequisites for later integration. Evidence: records/W4_15_A3_4_APP_INSTANCE_FRAME_IDENTITY_STATIC_SCOPE_REVIEW_2026-12-08.md. The next proposed stage is W4.15-A3.5 Shell Visual Catalog & System Visual Authority Static Scope Review, pending separate authorization.


## W4.15-A3.5 — Shell visual catalog and system visual authority static review

A3.5 confirms that ShellCompositionSnapshot contains WindowProjection tuples and focus scope, not a visual surface catalog payload. The surface_catalog_revision is a scalar policy binding. InteractionSurfaceCatalogSnapshot is an input/hit-test projection; repository construction currently exists only in tests. Its stack_order is caller-supplied 31-bit data, not a Shell-issued unique/non-reused stack_sequence, and its SurfaceBand vocabulary is not the frozen A3.3 visual-bands-v1 registry.

SystemRail/SystemTray/SystemRecovery/security remain semantic contracts without Runtime surface models, producers or a critical-surface manifest. PresentationSupervisor.SystemShellSurface is status metadata only. SystemFallbackSurface is application_id-keyed and derives bounds from App command bounds, conflicting with the A3.3 requirement for Shell-owned fallback geometry/content and exact failed AppInstance/frame provenance. A2.6 rejects visible fallback and remains a bounded single-window CPU reference.

**Decision:** canonical Shell visual catalog/order authority NOT PRESENT; system/recovery/security visual models NOT PRESENT; existing app fallback model NOT COMPLIANT. No Runtime/test allowlist is issued. Evidence: records/W4_15_A3_5_SHELL_VISUAL_CATALOG_SYSTEM_VISUAL_AUTHORITY_STATIC_SCOPE_REVIEW_2026-12-08.md. Next proposed stage: W4.15-A3.6 Frame-Bound Asset/Glyph Resource Readiness Static Review, pending separate authorization; A3.4 frame identity remains unresolved.
