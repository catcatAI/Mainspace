# Backend-neutral Compositor Integration Contract

**Work package:** W4.15-A1 revised by W4.15-A2.1 and W4.15-A2.3
**Maturity:** SINGLE-WINDOW SCOPE-CORRECTED CONTRACT — documentation only; implementation blocked pending cross-owner freshness protocol
**Date:** 2026-12-08
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`
**Revision note:** A2.3 supersedes A2.1's multi-window ordering assumption. The first candidate is exactly one eligible application window per transaction. The coordinate chain and size policy are explicit. Existing owners still lack an enforceable capture-to-publish freshness barrier, so this document does not authorize implementation or claim race-free Software Output LKG publication.

## 1. Purpose and explicit scope

This contract defines a deliberately narrow **single-window CPU software-composition candidate**. It binds one eligible application window projection to one immutable active SceneFrame, converts scene-local geometry through window-logical and display-logical coordinates, and rasterizes through the existing bounded CPU reference rasterizer.

The one-window slice is valuable as a deterministic vertical integration test for scene-to-window placement, viewport translation, rational scale, orthogonal rotation, clipping, pixel-center coverage, working-space output and LKG failure behavior. It deliberately avoids inventing inter-window visual order.

**Implementation remains blocked.** Current WindowManager, ShellCompositionCoordinator, DisplayMappingProvider and PresentationSupervisor APIs do not share an enforced serialization/reservation mechanism spanning snapshot capture through output publication. Re-reading immutable snapshots is not an atomic freshness barrier. A later owner-protocol design and readiness review are required before any Runtime/test implementation or authoritative Software Output LKG publication is authorized.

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

The current owners expose immutable snapshots but no shared transaction reservation:
- ShellCompositionCoordinator snapshot/commit and policy mutation are serialized only by its own lock.
- DisplayMappingProvider snapshot and mapping publication/invalidation are serialized only by its own lock.
- PresentationSupervisor snapshot and state mutations are not protected by a shared lock or reservation.
- WindowManager source state can advance independently of the already committed Shell projection.

Capturing snapshots sequentially and re-reading them before publication does **not** guarantee that all sources remain current until publication. A source may advance immediately after its re-read. Comparing unrelated owner revisions is invalid, and the compositor publication lock does not block upstream mutations.

Before authoritative Software Output LKG publication, a separately reviewed cross-owner protocol must provide an enforceable serialization/freshness gate. At minimum it must:
1. Cover every mutation that can change captured WindowManager source, Shell composition/policy, DisplayMapping or PresentationSupervisor state.
2. Be acquired before first source capture and remain held through candidate validation and atomic output publication or discard.
3. Ensure all relevant mutation entrypoints participate; a caller promise or unconnected mutex is insufficient.
4. Define one global lock order, avoid nested owner-lock acquisition and external callbacks under owner locks, and release on every success/failure/exception path.
5. Provide bounded acquisition/backpressure and tests proving concurrent mutation cannot cross the capture-to-publish interval.
6. Keep owner generations/revisions distinct while binding exact values in the transaction receipt.

No such common gate exists in inspected sources. Plain snapshot re-reads are not an acceptable substitute. A weaker “best-effort snapshot artifact” would require a separately approved product/contract decision and must not be labelled current Software Output LKG or race-free presentation.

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

### 4.2 Eligible SceneFrame subset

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

## 8. Working color and pixel contract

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

Potential focused regression sources only after a new allowlist: tests/test_scene.py, tests/test_rasterizer.py, tests/test_presentation.py, tests/test_presentation_supervisor.py, tests/test_shell_composition.py, tests/test_display_mapping.py and a new tests/test_compositor.py. This is not test authorization.

## 14. A2.3 scope correction and readiness status

A2.3 corrects A2.1's multi-window assumption. Shell projection tuple is a stable WindowRef identity sort, not visual stacking order; the first slice therefore accepts exactly one eligible application window and rejects multiple eligible windows. This avoids inventing inter-window order or borrowing InteractionScene's separate interaction stack.

The coordinate contract composes scene-local coordinates, projected window translation, viewport-origin subtraction, rational scale, clockwise quarter-turn rotation, window/safe-area/target clipping and Rasterizer pixel-center coverage. Because SceneFrame has no declared extent, a trusted explicit scene extent is required and must exactly match projected window dimensions; no implicit scale-to-fit is allowed.

The one-window CPU slice is a useful, testable vertical milestone for geometry, clipping, raster output and LKG failure behavior. It is not a complete desktop compositor and does not validate multi-window visual stacking, system shell pixels or physical presentation.

**Readiness decision: NOT READY FOR IMPLEMENTATION.** Current Shell, DisplayMapping, WindowManager and PresentationSupervisor owners cannot guarantee cross-owner freshness from capture through Software Output LKG publication. Snapshot re-reads leave a race window; a compositor-local lock cannot block upstream mutations. A future shared, enforceable serialization/freshness protocol must cover all relevant mutation entrypoints and be reviewed before implementation. A2.3 does not claim such a gate exists and issues no Runtime/test allowlist.

Remaining non-claims: exact AppInstanceRef-to-frame identity; system/recovery pixels; asset/glyph leases; multi-window visual order; output color encoding; Accessibility/InteractionScene same-revision binding; backend completion; multi-display; persistence/crash recovery; physical display/hardware.

**Next candidate:** W4.15-A2.4 — cross-owner compositor freshness/serialization protocol design (documentation/static owner review only). Inventory every relevant mutation path, define enforceable gate owner and lock order, prove all writers participate, specify bounded acquisition/failure behavior, and establish deadlock/exception-release tests. Only after A2.4 and a fresh readiness review may separate implementation authorization be considered.

