# Compositor Cross-Domain Source Binding & Canonical Surface Catalog Contract

**Work package:** W4.15-A3.1
**Status:** ACCEPTED — documentation-only contract design
**Date:** 2026-12-08
**Parent:** \`docs/COMPOSITOR_INTEGRATION_CONTRACT.md\`
**Predecessor evidence:** \`records/W4_15_A3_0_MULTI_WINDOW_SYSTEM_SURFACE_STATIC_SCOPE_REVIEW_2026-12-08.md\`
**Authority:** \`plans/MAINSPACE_MASTER_EXECUTION_PLAN.md\`
**Maturity:** proposed neutral contract; no Runtime producer/consumer implementation is implied

## 1. Decision and purpose

A3.1 defines the cross-domain data model required before Mainspace can safely extend the accepted A2.6 single-window CPU reference to multi-window, system/recovery surfaces, prepared assets/glyphs and same-revision accessibility/interaction projections.

The design establishes five rules:

1. A frame is owned by an exact running AppInstance, not by application_id alone.
2. Visual order comes from one Shell-owned immutable visual surface catalog. InteractionScene is a projection of that catalog for hit testing, not a second ordering authority.
3. OS/system/recovery surfaces are first-class Shell-owned visual surfaces with explicit content, geometry, policy, accessibility and interaction bindings.
4. Pixels, glyph masks and any other prepared resources are captured as one frame-bound resource bundle with explicit lifetime. A resource lease and an output-buffer lease are different things.
5. Rendering, interaction and semantic accessibility consume one immutable CompositionBundle with an explicit revision vector and compatibility policy. No independent integer revision is compared to another owner's revision.

This is a design contract only. No Runtime/test allowlist is issued by A3.1. A3.2 statically reviewed implementation readiness and found the A3.1 end-to-end Runtime path NOT READY. A3.3 §§12–19 now close the normative identity, ordering, system-surface, resource, freshness, privacy and aggregate-admission contracts; implementation still requires later work-package reviews and explicit authorization.

## 2. Identity model: AppInstance → frame → optional window surface

### 2.1 Canonical application source identity

The canonical source identity is the exact immutable \`AppInstanceRef\` already defined in \`runtime/spatial_contracts.py\`:

- \`owner_id\`
- \`instance_id\`
- \`generation\`
- \`application_id\`
- \`application_version\`

The tuple \`(owner_id, instance_id, generation)\` is the instance identity. \`application_id\` and \`application_version\` are descriptive/catalog compatibility fields; they are not unique instance keys.

The producer must obtain this identity from the trusted App lifecycle authority, not from an app-supplied frame payload. Owner replacement, instance restart, generation rollover, close and failure revoke the old source identity. A frame from an old generation is stale even if application_id, scene_id or a local frame counter is reused.

### 2.2 Canonical frame identity

Define the conceptual immutable \`PresentationFrameRef\`:

| Field | Meaning |
|---|---|
| \`app_instance: AppInstanceRef\` | Exact producing runtime instance |
| \`frame_source_revision: int\` | Strictly increasing within that exact AppInstanceRef |
| \`scene_id: str\` | Existing SceneFrame scene identity |
| \`scene_generation: int\` | Existing SceneFrame generation |
| \`frame_id: str\` | Unique immutable frame identity within source generation |
| \`frame_content_revision: int\` | Monotonic revision for content replacement under the frame producer contract |

The canonical key is \`(AppInstanceRef, frame_source_revision)\`; frame_id is a stable opaque reference and must not replace the source revision. The frame envelope binds the exact immutable SceneFrame object/value and its explicit logical extent. SceneFrame's existing scene_id/generation remain useful internal identity but do not independently prove App ownership.

A source revision is strictly increasing per AppInstanceRef. It must not be compared numerically with another app's revision. The Presentation owner retains a high-water mark per exact AppInstanceRef and rejects late frames from older generations/revisions.

### 2.3 Window association is optional and separately versioned

An AppInstance may own zero, one or multiple windows. Therefore the frame identity must not require a WindowRef.

Define a typed \`PresentationSurfaceBinding\`:

- exact \`AppInstanceRef\`;
- exact \`PresentationFrameRef\`;
- optional \`WindowRef\`;
- optional Shell surface-catalog revision and surface identity;
- explicit coordinate-space identity and logical extent;
- binding revision and producer provenance.

For a window-targeted frame, the binding requires the exact \`WindowRef\`, exact WindowManager owner generation/source revision, and a Shell catalog entry that names the same AppInstanceRef and WindowRef. A window close/recreate or app/window reparent invalidates the binding. A windowless app frame may be valid for a non-window app surface only if the Shell catalog explicitly declares that surface class and owner.

No rule may infer a one-app-instance/one-window relationship. A window frame is not silently rebound to another window merely because application_id matches.

### 2.4 Presentation owner compatibility

The existing application_id-indexed PresentationSupervisor API may remain temporarily as a legacy compatibility adapter for the A2.6 single-window slice. It must be marked ambiguous whenever more than one live AppInstanceRef has the same application_id. It must not feed the new canonical CompositionBundle path.

The new canonical API is instance-keyed. It owns active/pending frame state and per-instance frame high-water marks. A3.2 inspected the current public paths; A3.3 fixes the canonical migration semantics in §12. No guessed Runtime class names or positional constructor changes are authorized by this document.

## 3. Canonical Shell visual surface catalog

### 3.1 One owner, two projections

The Shell Composition owner is the canonical authority for visual surface membership, geometry, visibility, clipping, band and total visual order. It publishes one immutable \`VisualSurfaceCatalogSnapshot\` per accepted Shell composition transaction.

The catalog is the source for:
- Compositor visual layers and their ordering;
- InteractionScene's hit-test surface descriptors and ordering projection;
- semantic surface-to-target associations;
- system/recovery surface inclusion and criticality checks.

InteractionScene remains the input/hit-test decision authority. It may add input disposition, input regions, pointer capture and modality-specific policy, but it cannot independently invent, reorder or suppress the visual surface catalog. A visual surface may intentionally be non-interactive; that is an explicit catalog property, not absence from the visual order.

The current \`InteractionSurfaceCatalogSnapshot\` is a useful synthetic input-side contract but is not itself the canonical visual catalog. A production Shell catalog producer does not yet exist. A future adapter must consume the same canonical catalog snapshot and project it into InteractionScene; do not make InteractionSceneOwner the catalog owner.

### 3.2 Surface identity and descriptor

Define conceptual immutable \`VisualSurfaceRef\`:

- \`shell_owner_id\`
- \`surface_id\`
- \`surface_generation\`

Define conceptual immutable \`VisualSurfaceDescriptor\` with:

- exact VisualSurfaceRef;
- typed \`surface_kind\`: APP_WINDOW, APP_NONWINDOW, SYSTEM_CHROME, SYSTEM_STATUS, SYSTEM_MODAL, SYSTEM_RECOVERY, SYSTEM_SECURITY, SYSTEM_OVERLAY;
- typed owner domain and exact owner identity (AppInstanceRef for app surfaces; Shell owner/generation for OS surfaces);
- optional exact WindowRef for window-associated surfaces;
- source owner generation and source revision;
- exact DisplayMappingRef and logical coordinate-space identity;
- logical bounds, explicit clip policy and optional parent surface;
- visibility and composition eligibility;
- semantic visual band;
- unique total-order token within the catalog;
- opacity/blend/composition policy reference;
- content-frame reference or typed system visual model reference;
- accessibility semantic source binding, if any;
- InteractionScene projection policy (target, block, passthrough, non-interactive);
- criticality/failure policy;
- provenance and catalog revision.

The descriptor is metadata, not pixel data. The referenced immutable content object is separately revision-bound.

### 3.3 Deterministic total order

The catalog must define a strict total order, not merely a partial order or a stable identity sort.

Each descriptor carries:
- \`visual_band\`: typed semantic layer class;
- \`band_order\`: fixed Shell policy rank for the band;
- \`stack_sequence\`: unique monotonic integer assigned by the Shell visual-order authority within the catalog revision.

The canonical sort key is \`(band_order, stack_sequence)\`. Both values are non-negative bounded integers; duplicate pairs reject the entire catalog. The policy defines whether a higher or lower key is visually in front; the convention must be frozen once in the shared neutral contract and used identically by rendering and interaction projection. No consumer may reverse or reinterpret it.

Window-local SceneFrame z_index orders commands only inside its owning surface. The composition key is lexicographic: catalog surface order first, then frame-local command z_index, then original command tuple position as the deterministic tie-breaker. A command cannot escape its surface bounds/clip by choosing a large z_index.

No order may be derived from:
- WindowProjection tuple order or WindowRef identity sort;
- active/focused window;
- InteractionScene's independently generated stack order;
- timestamps, dictionary insertion order or arrival order;
- app-provided z-index outside its own frame.

A catalog with ambiguous order, missing band policy, duplicate order token or unknown surface kind is rejected as a whole. Never guess a tie.

### 3.4 Geometry, clipping and visibility

All surface geometry is expressed in the exact DisplayMapping logical space named by the descriptor. Each catalog snapshot binds one exact ShellCompositionTransactionRef and one DisplayMappingRef/revision. A descriptor cannot point to another mapping.

The catalog must carry enough geometry to compute the visible region without querying mutable owners during rasterization:
- surface logical bounds;
- optional parent reference and parent clipping rule;
- explicit local clip regions;
- visibility state;
- safe-area policy (inherit exact DisplayMapping safe area or explicit Shell-owned override);
- transform policy, restricted to a typed supported transform set.

The effective clip is the intersection of surface bounds, parent clip chain, explicit clips, display safe area and target extent. Parent references must be acyclic, same-catalog and generation-exact. Unknown or stale parents reject the catalog.

Hidden/minimized surfaces remain represented in the complete catalog with explicit visibility and no visible pixels; omission must not be confused with deletion. A catalog transaction is complete relative to its source snapshots. Capacity overflow rejects rather than truncates.

### 3.5 Revision and transaction binding

Every catalog snapshot binds:
- exact Shell owner identity/generation;
- exact ShellCompositionTransactionRef and composition_revision;
- surface_catalog_revision;
- composition_policy_revision;
- exact DisplayMappingRef, provider owner generation and provider revision;
- exact WindowManager owner generation/source revision;
- exact AppInstanceRef and frame source revision for every app-owned entry;
- catalog content fingerprint.

The catalog revision is independent from Shell composition revision, WM source revision, mapping revision and app frame revision. The snapshot records all values; it does not collapse them into one counter.

Any change to surface membership, geometry, visibility, order, clipping, owner binding, content reference or composition policy advances surface_catalog_revision. An app frame content change may advance its frame source revision without requiring unrelated surface identities to be regenerated; the new CompositionBundle must still capture the exact current frame revision.

## 4. System, recovery and security surfaces

### 4.1 OS-owned surfaces are first-class visual entries

SystemShellSurface and SystemFallbackSurface are not special strings or incidental presentation flags. Each visible OS-owned surface must have:
- stable VisualSurfaceRef and generation;
- Shell owner/generation and surface-catalog revision;
- typed system surface kind and criticality;
- immutable visual content model or compiled frame reference;
- exact DisplayMappingRef, logical bounds and clipping;
- canonical visual band/order token;
- visibility and transition state;
- semantic/accessibility source reference;
- interaction policy/target reference;
- explicit failure and replacement behavior.

SystemRail, SystemTray, SystemRecovery, security prompts and other OS-owned UI are catalog entries, not app windows. App code cannot create, impersonate, rename, reorder or alter OS-owned entries.

### 4.2 Status, fallback and recovery content

Presentation health/status is source state, not a render model. A Shell-owned adapter must convert a typed status snapshot into an immutable system visual model. It must not scrape message strings from arbitrary owner state or let the app provide its own recovery overlay.

Fallback content must not use the app's command-bounds union as authoritative OS geometry. The Shell layout authority supplies its own bounds and safe-area behavior. The fallback model names the failed AppInstanceRef and the last accepted frame identity for provenance, but its pixels and accessibility description are Shell-owned.

### 4.3 Critical-surface fail-closed policy

Each system surface declares a typed failure class:
- NONCRITICAL: may be omitted only under an explicit degraded-mode policy recorded in the CompositionBundle;
- CRITICAL: if required but missing, stale, unrenderable, clipped unexpectedly or resource-incomplete, reject the entire candidate and preserve the previous Software Output LKG;
- SECURITY: always critical; no application-only or stale-security image may be published as if current.

A recovery surface may replace an unavailable app surface only through an explicit catalog transaction that binds the failed AppInstanceRef, recovery state revision and replacement surface identity. No consumer invents fallback geometry or silently drops the failed window.

## 5. Prepared image, glyph and other resource bundle

### 5.1 One frame-bound resource capture

Define conceptual immutable \`PreparedPresentationResources\`:

- exact PresentationFrameRef;
- exact SceneFrame identity/content revision;
- resource-bundle identity and revision;
- asset manifest/CAS references and prepared immutable ColorBuffer copies;
- prepared glyph masks and exact glyph-run/source references;
- color-space, channel/alpha and transform metadata;
- resource status per referenced item (READY, FALLBACK, MISSING, REJECTED);
- bounded aggregate dimensions, pixel count, byte count and work count;
- provenance from decoder/shaper/provider;
- ownership token and release/retirement state.

The bundle must be captured as part of one \`PreparedPresentationFrame\` with the exact AppInstanceRef and frame source revision. It is invalid to join an asset bundle from frame N with SceneFrame N+1 or to infer matching from application_id or scene_id alone.

### 5.2 Immutable copy boundary and leases

For the synchronous CPU compositor, immutable copied bytes may be the raster-read lifetime boundary if:
- all image and glyph bytes are copied into compositor-owned immutable bounded storage before the Presentation lease can be released;
- the capture operation proves exact frame/resource identity;
- aggregate caps are checked before allocation/copy;
- a failed or stale capture releases every temporary copy and retains the old output LKG;
- no provider-owned mutable memoryview/buffer survives into rasterization.

For an asynchronous backend, compositor-owned copies may still be retained until the backend completion fence. Alternatively a bounded retain/release lease may be used. In either case, the resource lifetime ends only after the last consumer completion or explicit cancellation/revocation acknowledgement. A submit return is not completion.

Resource lease and output buffer lease are separate:
- prepared resource lease protects source pixels/glyphs while they are read/copied;
- output buffer lease protects composed pixels while the backend may read them.

Neither lease can be released based on the other's lifecycle.

### 5.3 Callback and lock boundary

The A2.6 CompositionFreshnessGate is non-reentrant and protects the four existing owners; it must not be held while calling asset decoders, glyph shapers, external providers or potentially blocking resource callbacks.

A future capture protocol must use a two-phase reservation:
1. Under Gate and owner lock, capture immutable source identity/revisions and reserve the exact PresentationFrameRef/resource-bundle revision.
2. Release Gate/owner locks; call providers and copy/prepare bounded resources.
3. Reacquire Gate; revalidate every source and reservation token; reject if any owner/frame/catalog/mapping changed or token was revoked.
4. Publish one immutable CompositionBundle only after revalidation; otherwise release temporary resources outside locks.

The reservation prevents close, policy change, replacement or a newer frame from invalidating resources while a callback is in flight. The existing PresentationSupervisor reservation pattern is a starting point, not proof that glyph providers already participate. Glyph service integration needs its own exact owner/revision/lease contract.

### 5.4 Resource bounds and fallback

All per-item and aggregate limits must be explicit and finite. A3.3 defines the simultaneous peak accounting model in §18; concrete aggregate values require a platform profile and measured concurrency/target evidence before implementation. Existing RasterLimits, AssetAsyncCoordinator caps and GlyphMaskService caps remain subordinate constraints. No arbitrary new "large enough" values.

A missing resource is not silently transparent:
- critical/security surface missing content → reject candidate;
- app asset missing → use only an explicit, frame-bound fallback declared by the app/resource policy, otherwise reject that surface/candidate according to frozen policy;
- glyph missing → use an explicit deterministic fallback (e.g. a declared fallback glyph/run) or reject; do not substitute a different font or skip text silently;
- noncritical surface degradation must be explicit in the bundle and accessibility projection.

## 6. Accessibility and InteractionScene revision binding

### 6.1 CompositionBundle as the shared join point

Define conceptual immutable \`CompositionBundleRef\` and \`CompositionBundle\`. One bundle binds:
- exact ShellCompositionTransactionRef and composition_revision;
- exact VisualSurfaceCatalogSnapshot identity/revision/fingerprint;
- exact DisplayMappingRef, provider owner generation and revision;
- exact WindowManager owner generation/source revision;
- exact AppInstanceRef + PresentationFrameRef for each app surface;
- exact system visual model identity/revision for each OS surface;
- exact prepared resource-bundle identity/revision for every content frame;
- exact InteractionSceneSnapshot identity/generation/revision and policy revision;
- exact SemanticTreeRef/generation/revision and semantic source revision vector;
- bundle policy revision and a deterministic content fingerprint.

The bundle is immutable. All consumers receive the same bundle reference or a projection that carries that exact reference and a subset fingerprint. Consumers may not silently re-query owners and combine newer data.

### 6.2 Compatibility rules

| Member | Required rule | Failure/degraded behavior |
|---|---|---|
| Shell transaction / composition | Exact same transaction and committed composition revision | Reject |
| Visual surface catalog | Exact catalog revision/fingerprint named by transaction | Reject |
| DisplayMapping | Exact ref, owner generation and provider revision | Reject |
| WindowManager | Exact owner generation/source revision captured by catalog | Reject |
| AppInstance/frame | Exact AppInstanceRef and frame source revision per app surface | Stale frame rejects or explicit app-surface omission only if catalog policy permits |
| System visual model | Exact surface identity/generation/content revision | Critical/security reject; noncritical only explicit degraded mode |
| Prepared resources | Exact frame and resource-bundle identity/revision | Reject affected candidate/surface per explicit policy |
| InteractionScene | Exact Shell transaction, mapping and projected catalog revision/fingerprint | Reject input/render mismatch; no independent order |
| SemanticTree | Exact semantic projection bundle identity and source bindings for rendered surfaces | Dynamic content also requires independent valid privacy/consent authority |
| Privacy/consent | Exact decision source/generation/revision, scope and expiry as required by privacy owner | Deny dynamic/user-derived semantic disclosure; never infer authorization from non-null ref |

Revision integers from different owners are never directly compared. Compatibility is established by exact owner identity + generation + that owner's revision, plus explicit cross-reference equality. A revision vector is an immutable record of independent domains, not a shared clock.

### 6.3 InteractionScene projection

The canonical catalog is projected into InteractionScene using:
- same VisualSurfaceRef/target identity mapping;
- same surface generation and owner source stamps;
- same DisplayMappingRef and logical geometry;
- same band and total order token;
- explicit input disposition, input regions, clip regions and pointer-capture policy.

InteractionScene may refine input-only regions and policy only within the surface bounds and declared catalog policy. It cannot alter visual bounds/order or make a non-interactive surface interactive without a new Shell catalog/policy revision. Hit-test order must be the exact projection of visual order plus documented modality-specific blockers; no separately assigned stack_order is accepted as a conflicting authority.

### 6.4 SemanticTree binding and privacy boundary

SemanticTreeSnapshot must be associated with the exact CompositionBundleRef and carry per-node surface identity, source owner/generation/revision, semantic node identity and bounds bound to exact DisplayMappingRef plus mapping owner generation/revision. A bare mapping_revision is insufficient.

Semantic node order is semantic/navigation order and remains distinct from visual stack order. Semantic navigation may order children for assistive traversal, but it cannot change pixel composition order.

The current Accessibility architecture has no canonical Privacy/Consent authority for dynamic/user-derived content. Therefore A3.1 defines the binding shape but does not enable dynamic semantic names, values, descriptions, announcements or content-derived metadata. A valid privacy decision must be checked by the privacy authority immediately before disclosure/action; a composition bundle is not a privacy grant and cannot widen consent scope.

### 6.5 Atomicity level

The CompositionBundle is a coherent immutable snapshot assembled from exact owner references/revisions under the reservation/revalidation protocol. It does not imply a distributed atomic commit across all owners. If an owner changes after bundle publication, the bundle remains a valid historical snapshot but becomes non-current; consumers must apply the explicit staleness policy and must not label it latest/current without revalidation.

## 7. End-to-end composition transaction

The intended transaction is:

1. **Capture:** acquire the shared Gate and capture exact Shell transaction, visual catalog, DisplayMapping, WindowManager source, AppInstance/frame refs, system surface refs, InteractionScene and SemanticTree revisions.
2. **Reserve:** reserve frame/resource identities and owner generations. No external callback is invoked under Gate or owner locks.
3. **Prepare:** outside locks, acquire/copy bounded asset and glyph resources and compile immutable system visual models.
4. **Revalidate:** reacquire Gate, verify every exact identity/revision and reservation token; reject any stale/closed/replaced source.
5. **Bundle:** create one immutable CompositionBundle and fingerprint after all required members pass.
6. **Compose:** iterate canonical surface total order; within each app surface use frame-local z_index and stable command tuple order; apply exact clips and transforms.
7. **Validate:** enforce per-surface and aggregate raster/resource caps, critical system-surface presence, color/alpha contract and semantic/input binding consistency.
8. **Publish:** atomically replace Software Output LKG only after candidate validation. On failure, retain previous LKG. For an asynchronous backend, publication of a candidate is distinct from physical completion; buffer/resource leases persist until completion or cancellation is acknowledged.

The existing A2.6 single-window CPU implementation remains unchanged and accepted. This A3.1 model is a future extension; it does not retroactively enlarge A2.6.

## 8. Failure policy

| Condition | Required outcome |
|---|---|
| Unknown/replaced AppInstanceRef or old frame revision | STALE; reject frame |
| AppInstanceRef mismatch between WindowProjection and frame | REJECTED; no application_id fallback |
| WindowRef close/recreate or mapping mismatch | STALE |
| Missing/ambiguous surface order token | REJECTED entire catalog |
| Unknown parent/clip or cyclic parent chain | REJECTED entire catalog |
| Missing critical/security system surface | REJECT candidate; if newly active policy makes LKG unsafe, invalidate LKG and invoke Shell failsafe per §14 |
| Stale system visual model | STALE; preserve LKG only when no newly active critical policy makes it unsafe; otherwise invalidate and invoke failsafe per §14 |
| Asset/glyph bundle from another frame | REJECTED |
| Resource cap exceeded | BACKPRESSURE; preserve LKG |
| InteractionScene catalog/mapping mismatch | Reject bundle; do not publish mismatched input scene |
| SemanticTree bundle mismatch | Reject semantic projection; pixel rendering may proceed only if policy explicitly permits inaccessible/degraded presentation |
| Privacy decision absent, stale or revoked | Deny dynamic semantic disclosure; does not automatically imply pixels are hidden unless the independent privacy policy requires redaction |
| Gate timeout/deadline or reservation revoked | BACKPRESSURE/STALE; release temporary resources outside locks |
| Backend completion absent | Retain output/resource leases; do not claim presented |

The exact enum mapping, bounded history and cleanup semantics remain implementation details for later, separately authorized work packages. The normative critical-surface/LKG rule is closed in §14.

## 9. Dependency and implementation order

The mandatory staged sequence is:
1. A3.1 conceptual cross-domain identity/catalog/resource/bundle design.
2. A3.2 static implementation-readiness review (completed; end-to-end Runtime NOT READY).
3. A3.3 normative authority/contract closure (completed; §§12–19).
4. A3.4 static scope/readiness review for AppInstance/frame identity foundation.
5. A3.5 static scope/readiness review for Shell visual catalog and system visual authority.
6. A3.6 static scope/readiness review for frame-bound asset/glyph resources.
7. A3.7 static scope/readiness review for CompositionBundle, InteractionScene/SemanticTree/Privacy projection and aggregate admission.
8. A3.8 cross-domain integration readiness review; only then propose an exact multi-surface CPU compositor implementation allowlist.

Every stage after A3.3 requires its own static review and explicit user authorization before source/test changes. No later stage is implicitly authorized by this dependency list. W4.16/W8 physical display/backend and output-buffer completion remain separately gated.

## 10. Explicit non-goals and boundaries

This design does not authorize or claim:
- Runtime/test implementation, migrations or API compatibility changes;
- production Shell catalog producer existence;
- dynamic/user-derived Accessibility content before Privacy/Consent authority;
- real font shaping, asset decoding changes, CAS file reads or new resource backends;
- DRM/KMS, GPU, Wayland/X11, scanout, physical display, display discovery, hardware or drivers;
- asynchronous backend submission/completion/fences or physical visibility;
- multi-display synchronization, persistence, IPC, process recovery or crash recovery;
- global distributed atomicity across all owners.

A2.6 remains the accepted bounded in-process CPU single-window reference. W4.16/W8 physical display/backend gates remain unchanged.

## 11. A3.1 acceptance boundary

A3.1 is accepted when the conceptual identity model, canonical visual catalog authority, total order, system surface model, resource bundle lifetime, cross-domain revision vector, compatibility/failure rules and dependency order are documented and cross-linked.

No Runtime/test allowlist is issued. No tests or py_compile are required or run. The only validation is document consistency, exact single NEXT in the master plan, preservation of existing Runtime/test worktree state, and \`git diff --check\`.

**A3.3 closure:** W4.15-A3.3 closes the normative contract details in §§12–19. The repository remains NOT READY for end-to-end multi-surface Runtime implementation. No Runtime/test allowlist is issued. The sole next candidate is W4.15-A3.4 — AppInstance/Frame Identity Foundation Static Scope Review (PROPOSED; pending separate authorization).

## 12. A3.3 closure: canonical AppInstance/frame identity

This section is normative for future A3.x work.

### 12.1 One immutable frame publication, one source revision

The trusted App presentation authority assigns every accepted frame publication:
- exact AppInstanceRef;
- frame_source_revision, a strictly increasing positive unsigned 64-bit integer within that exact AppInstanceRef;
- opaque frame_id, unique within that AppInstanceRef generation;
- immutable SceneFrame value and content fingerprint;
- explicit finite positive logical scene extent and coordinate-space identity;
- producer identity/provenance and publication receipt.

The canonical identity key is **(AppInstanceRef, frame_source_revision)**. The frame content fingerprint is integrity evidence, not an identity or revision. A changed command, extent, asset reference, shaped run, or semantic source requires a new frame_source_revision and a new immutable frame publication. In-place mutation is forbidden. A separate frame_content_revision is not required and must not create a second counter that can disagree with frame_source_revision.

Existing SceneFrame scene_id/generation remain local scene identity. They do not establish App ownership, publication order, or frame freshness. A producer must not accept AppInstanceRef from untrusted app payload; the lifecycle/presentation authority supplies it.

The revision never wraps or reuses within an AppInstanceRef. Exhaustion is a terminal source-generation condition: reject new frames and require a new trusted AppInstanceRef generation. Never reset the counter while retaining the same AppInstanceRef. A delayed callback/result is accepted only if both the exact AppInstanceRef and exact reservation/frame revision remain current.

### 12.2 Lifecycle and compatibility transition

The lifecycle authority is the only source of AppInstanceRef creation, generation replacement and revocation. Presentation subscribes to lifecycle snapshots/events and maintains an exact per-instance state record. Lifecycle stream revision and frame_source_revision are independent counters.

W4.15-A3.7 further specifies the minimal acyclic producer boundary: GraphApplicationSupervisor issues/revokes a lifecycle-bound AppInstanceFrameSource capability; one FramePublicationAuthority consumes that capability and the immutable SceneFrame value, then assigns frame_source_revision and emits FramePublicationEnvelope. It does not call back into the lifecycle owner or Shell. Consumers use the exact envelope rather than reconstructing identity from application_id/scene_id/generation. Lifecycle events remain useful for proactive cleanup, but final candidate promotion must revalidate the exact source capability and latest frame revision under the shared neutral OwnerMutationGate; event propagation lag alone must not authorize stale promotion. The authority's read-only validation path never calls the consumer.

On close, stop, crash, owner replacement or generation revocation:
1. mark the exact AppInstanceRef non-accepting before accepting any replacement;
2. invalidate its pending frame/resource reservations;
3. reject late frame submissions and callback results for that ref;
4. retire its resources only after all in-flight readers/callbacks release their tokens;
5. never transfer its frame or lease to a replacement AppInstanceRef, even when application_id matches.

The legacy application_id API remains A2.6-only compatibility. It may resolve only when exactly one live AppInstanceRef maps to that application_id at the operation's reservation point. Zero matches returns unavailable/stale; more than one returns explicit ambiguous/rejected. It must never select newest, active, focused, first-in-dict, or identity-sorted instance. Canonical A3.x APIs require AppInstanceRef and cannot fall back to application_id. Compatibility removal is a separate migration decision, not an implicit side effect.

### 12.3 Optional window binding

An AppInstanceRef may publish windowless frames and may own zero, one or multiple windows. A window-bound VisualSurfaceDescriptor carries exact AppInstanceRef and WindowRef, plus exact WindowManager owner generation/source revision and catalog revision. The WindowProjection app_instance and window refs must equal the descriptor refs. Reparent, close/recreate, owner generation change or mapping change invalidates the binding. application_id equality is never sufficient.

## 13. A3.3 closure: Shell visual band registry and order authority

### 13.1 Canonical fixed band registry

The initial registry is fixed and versioned as visual-bands-v1; ranks are policy constants, not app-controlled values. Lower rank is behind higher rank; increasing order is back-to-front.

| Rank | Band | Permitted surface classes |
|---:|---|---|
| 0 | BACKDROP | Shell-owned display backdrop |
| 100 | APP_CONTENT | APP_WINDOW, APP_NONWINDOW |
| 200 | APP_FLOATING | Shell-authorized app popup/overlay surfaces |
| 300 | SYSTEM_CHROME | SYSTEM_CHROME, SYSTEM_STATUS |
| 400 | SYSTEM_MODAL | SYSTEM_MODAL |
| 500 | SYSTEM_RECOVERY | SYSTEM_RECOVERY |
| 600 | SYSTEM_SECURITY | SYSTEM_SECURITY |

Unknown bands, rank overrides, duplicate ranks, app assignment to any SYSTEM band, and unregistered surface-kind/band combinations reject the entire catalog. The registry version is part of the catalog fingerprint and CompositionBundle. A future band change requires a new registry version and compatibility review; no runtime-configurable rank edits.

### 13.2 Sequence allocation and comparison

Within one Shell owner generation, the Shell visual-order authority allocates a strictly increasing unsigned 64-bit stack_sequence. It never reuses a sequence within that generation, including after a surface is removed. The complete sort key is (band_rank, stack_sequence) in ascending order, rendered back-to-front. The sequence is unique across the entire catalog, not merely within one band. Exhaustion rejects new catalog publication; it never wraps. Recovery requires a new Shell owner generation and a complete new catalog snapshot.

For deterministic ordering within a surface, command order is (command.z_index, original immutable command tuple index), ascending back-to-front. A frame-local z_index cannot alter cross-surface order or escape the surface clip. All consumers—compositor, InteractionScene projection, hit-test tie resolution and diagnostics—must use the same catalog order and registry version. Input policy may change whether a surface receives input, but cannot change its visual order.

A catalog is rejected atomically on duplicate sequence, duplicate surface identity, unknown band/kind, invalid owner/band combination, missing geometry, invalid parent, cross-mapping reference, missing content reference or inconsistent source revision. No tie-breaking by focus, time, insertion, app z-index or ID is permitted.

### 13.3 Parent, clip and visibility semantics

Parent references must be acyclic, same-catalog, exact-generation and same-mapping. Effective visible region is the intersection of surface bounds, inherited parent clip chain, explicit surface clip, exact DisplayMapping safe area and output target bounds.

Every clip is finite and expressed in the descriptor's exact logical coordinate space. Unsupported transforms reject; no implicit fit/stretch/letterbox. Hidden/minimized entries remain in the catalog with explicit visibility state; they contribute no pixels and cannot receive input unless a separately typed accessibility/input policy explicitly allows it. Deletion is represented by a new catalog revision without the entry, not by silently treating hidden as removed. Capacity overflow rejects rather than truncates.

## 14. A3.3 closure: system/recovery/security visual model and fail-closed rules

A Shell-owned system visual entry references an immutable, versioned content model. The model specifies typed primitive/text/resource references, exact resource bundle identity, localization key/arguments (not preformatted untrusted strings), semantic source, interaction policy, safe-area/layout version and fallback model. The compositor consumes the immutable model; it does not read mutable status strings or query system owners during rasterization.

System visual model owner identity, generation, revision, VisualSurfaceRef, catalog revision and DisplayMappingRef must all be exact. System model replacement creates a new immutable model/revision. App-owned content cannot supply or override system model pixels, semantics, input policy, bounds, criticality or ordering.

Each system surface declares criticality (OPTIONAL, REQUIRED_WHEN_ACTIVE, ALWAYS_REQUIRED), activation state with owner-issued revision, typed failure action (REJECT_CANDIDATE, INVALIDATE_OUTPUT, or SHELL_FAILSAFE), and a Shell-owned safe fallback model with exact catalog binding where policy permits one.

The catalog transaction includes a Shell-authored required-surface manifest for the current Shell mode. A missing, stale, hidden, clipped-to-empty or malformed required surface rejects the candidate. A candidate cannot claim success merely because all surfaces it happened to receive were rendered.

**Critical transition rule:** if a newly active security/recovery surface is absent from the current LKG, that LKG is no longer safe to display. The compositor must invalidate/suppress that LKG and request the Shell/Display failsafe path; it must not preserve a known-obsolete image just to satisfy ordinary LKG retention. If a trusted Shell failsafe model is available, publish it through a separately validated minimal path. If not, report output unavailable and rely on the separately specified platform failsafe; do not invent a blanking or hardware capability in the CPU reference. Ordinary noncritical candidate failure continues to preserve the previous valid LKG.

System fallback geometry is Shell-owned. Failed app identity/frame are provenance only; app command bounds never define OS fallback bounds. A security/recovery surface must be non-app-owned and non-overridable by app bands.

## 15. A3.3 closure: prepared resource identity, copies and retirement

### 15.1 PreparedPresentationResources identity

One immutable PreparedPresentationResources bundle binds exact AppInstanceRef and PresentationFrameRef; exact SceneFrame content fingerprint and logical extent; exact AssetManifest/catalog revision and every referenced asset identity/version/content hash; exact font/shaper identity, font asset versions/content hashes and shaping result identity; immutable prepared image bytes and glyph-mask bytes (or immutable bounded buffers with equivalent lifetime guarantees); per-resource provenance, byte length, format/color-space/alpha metadata and semantic alt-text binding; resource bundle ID/generation, aggregate measured byte/count totals and integrity fingerprint.

No resource may be looked up by mutable path/name after bundle publication. Missing/changed hash, font version, frame revision, or asset manifest revision invalidates the bundle. A fallback is itself typed immutable content and retains original node bounds and semantic identity only where owning policy explicitly allows that fallback.

### 15.2 Provider reservation protocol

Asset and glyph providers use the same lifecycle pattern:
1. reserve exact frame/resource request under provider owner lock and return a unique token bound to AppInstanceRef, frame revision, provider generation and request fingerprint;
2. release all owner locks and shared freshness Gate;
3. invoke external decode/shaping/rasterization/provider callbacks;
4. copy/validate outputs into compositor-owned immutable bounded storage (or retain an explicit provider lease with documented pin guarantee);
5. reacquire the relevant short reservation/freshness protocol and revalidate token, frame, provider generation, catalog/manifest and cancellation state;
6. publish the resource bundle only if every identity remains exact;
7. otherwise release late output outside locks exactly once.

Callbacks must not re-enter the provider/coordinator/Presentation owner whose non-reentrant lock or Gate initiated the request. No user callback, decoder, font provider, shaper or release callback may execute under a shared Gate or owner state lock.

### 15.3 Lease and retirement state machine

A resource lease follows:
RESERVED → PREPARING → READY → PUBLISHED → RETIRING → RELEASED
with terminal CANCELLED or FAILED from any pre-published state. A published immutable copy may outlive the provider lease; the two lifetimes must be represented separately. A resource lease may be released after a verified immutable copy exists and no callback is using the source. A compositor-owned copy is retired only after every CompositionBundle/raster job reference releases it.

Retirement is reference/token based, not time based. Close/revoke invalidates new use immediately but does not free memory while an in-flight callback or reader still holds a valid pin. Late callback results after cancellation are released exactly once. Double release, use-after-release, lease transfer across AppInstanceRefs and silent eviction of a published resource are forbidden.

Output-buffer leases remain independent: backend completion/fence (future W4.16/W8) governs output-buffer reuse, not source asset/glyph resource retirement.

## 16. A3.3 closure: CompositionBundle capture, freshness and lock protocol

### 16.1 Revision vector and immutable historical bundle

A CompositionBundle records separate exact identities/revisions for Shell owner/generation, Shell transaction, policy and visual catalog/registry version; DisplayMapping provider owner/generation/ref/revision; WindowManager owner/generation/source revision; each AppInstanceRef/frame_source_revision and optional exact WindowRef; each system visual model owner/generation/revision; AssetManifest/catalog, font/shaper and PreparedPresentationResources bundle; InteractionScene owner/generation/scene revision and catalog projection fingerprint; SemanticTree owner/generation/tree revision and semantic projection fingerprint; Privacy authority decision refs and validation receipt identities.

Revisions from different owners are never numerically compared. The bundle fingerprint is over canonical typed identities, revisions and content fingerprints in deterministic order. A bundle is immutable. Once any source advances or revokes, the bundle becomes historical/non-current; it is never mutated to appear current.

### 16.2 Reservation and linearization

The bundle coordinator uses one shared freshness/reservation Gate injected by exact object identity into every mutable owner whose state is claimed current. This includes lifecycle/AppInstance frame publication, Presentation, Shell catalog/system models, WindowManager, DisplayMapping, InteractionScene, semantic publication and Privacy/Consent decision mutation. An owner outside the Gate may be included only as an immutable historical input with explicit non-current semantics; it cannot be claimed current.

The Gate protects only short state transitions:
1. acquire Gate with finite timeout/waiter cap;
2. capture immutable owner snapshots and reserve exact owner generation/revision tokens in deterministic owner-key order;
3. release Gate before asset/glyph/provider callbacks and expensive preparation;
4. reacquire Gate, revalidate every reservation/source revision and publish the immutable CompositionBundle as one linearization point;
5. release Gate; perform CPU composition outside the Gate using only the immutable bundle/resources;
6. before publishing Software Output LKG, reacquire Gate and verify the bundle remains current and all critical policy/Privacy revocations are still valid; publish or discard atomically, then release Gate.

Every source mutation participates in the same Gate before its owner-local lock and advances its own revision. A mutation between capture and bundle publication makes the reservation stale; a mutation during rasterization makes the final LKG check fail. Gate contention/timeout is bounded backpressure, not permission to use a partial or mixed snapshot. The Gate is not held during callbacks, decode, shaping, rasterization or arbitrary user code.

This protocol gives a coherent linearization point for the bundle and for LKG publication; it does not claim a distributed database transaction or atomicity with an asynchronous physical display backend.

### 16.3 Lock order and callbacks

The normative order is shared freshness Gate, then one owner-local state lock at a time, then release the owner-local lock before invoking another owner or external callback. No path may hold two distinct owner-local locks simultaneously. Snapshot/reservation APIs copy immutable state under their local lock and return before another owner is queried. Cross-owner coordination happens under the shared Gate, but owner methods must not call back into other owners while holding local locks. No nested public mutation API may reacquire a non-reentrant Gate; use private already-serialized helpers.

Provider callbacks, decoder/shaper/rasterizer plugins, release callbacks, event subscribers and user code run outside both Gate and owner locks. Their late results are checked against exact reservation tokens. The lock graph must remain acyclic and tests must force concurrent mutation, close/revoke, timeout and late callback completion.

## 17. A3.3 closure: InteractionScene, semantic bounds and Privacy/Consent

### 17.1 InteractionScene projection

InteractionScene is generated from the exact VisualSurfaceCatalogSnapshot and CompositionBundle identity. Its visual surface order and geometry are copied from the catalog; it may add input-only regions, modality, capture grants, hit-test disposition and input fence state. It cannot reorder, invent visual geometry or change a surface's visual visibility.

The projection records exact catalog ref/revision/fingerprint, DisplayMappingRef/provider generation/revision and CompositionBundleRef/fingerprint. Input-only regions are explicitly typed and do not create visual pixels. A mismatch invalidates the projection; the system must not combine a new hit-test scene with an old visual bundle.

### 17.2 Semantic tree and bounds

Every semantic node is bound to exact CompositionBundleRef/fingerprint; VisualSurfaceRef/generation (or explicitly typed nonvisual semantic source); semantic source owner/object/generation/revision/fragment; optional exact AppInstanceRef/PresentationFrameRef for app-derived semantics; exact DisplayMappingRef/provider generation/revision for bounds; SemanticBoundsRef owner/object/generation/revision and coordinate-space identity.

Semantic tree revision/order_key governs semantic traversal only. It never changes visual order. Bounds are derived from the same immutable surface/frame/mapping bundle; a mapping_revision integer without provider identity is insufficient. A stale/missing bounds ref rejects the node or marks it unavailable according to explicit semantic policy; it must not silently reuse prior geometry.

### 17.3 Privacy decision is a live independent authority

A PrivacyDecisionRef is a reference, not a capability. For every PRIVACY_FILTERED node, the Privacy/Consent authority must issue a validation receipt bound to exact decision ref and authority generation/revision; subject/data-source identity and data categories; requesting principal/consumer and purpose; allowed disclosure fields/actions; applicable surface/AppInstanceRef and CompositionBundle; authority-defined expiry/renewal and revocation sequence.

The semantic projection may include only fields/actions explicitly allowed by that receipt. Missing, expired, mismatched or unverifiable receipt means REDACTED (no value, description, actions or live announcements), not best-effort disclosure. Static public data and already-redacted data remain distinguishable from privacy-filtered data.

A decision mutation/revocation participates in the shared Gate and increments its authority revision. Before semantic output or Software Output LKG publication, the consumer revalidates the receipt. Revocation invalidates cached semantic projections and in-flight candidates; future output must redact/suppress affected content. Already delivered information cannot be recalled; audit records record disclosure decision and receipt identity without copying secret payloads.

## 18. A3.3 closure: aggregate resource admission and LKG

### 18.1 Bundle-level budget vector

Individual owner limits remain necessary but are not aggregate compositor limits. Admission uses measured actual allocation sizes and a separately configured platform-profile aggregate budget. It accounts for catalog/surface/command/semantic metadata counts and bytes; decoded source assets and compositor-owned prepared image copies; glyph mask bytes/pixels and shaping work; candidate output bytes and raster working bytes; retained prior LKG output bytes; in-flight provider outputs and pending retirement bytes; per-frame/per-surface counts and total raster pixel operations.

The conservative simultaneous peak is:

M_peak = M_metadata + M_source_pins + M_prepared_copies + M_glyphs + M_candidate_output + M_raster_working + M_prior_LKG + M_pending_retirement

Shared immutable backing storage is counted once only when exact storage identity and lifetime are proven; otherwise count each allocation. Source and copy memory are both counted while both are live. Candidate and prior LKG are both counted during replacement. Pending retirement remains charged until release acknowledgement.

Admission requires every count/work/memory component to be within its explicit profile cap. Existing limits (e.g. raster output/working bytes, per-frame asset bytes, per-prepared-text glyph bytes, decode bytes, window count and semantic node/source counts) are subordinate constraints, not values to multiply into a guessed total. The platform profile must choose aggregate caps from supported memory class, target dimensions, concurrency and latency evidence; no new numeric aggregate cap is asserted by this contract. Missing profile or missing measured size is REJECTED. No silent truncation or eviction of published resources. Backpressure is explicit and preserves current valid LKG unless a critical policy transition requires invalidation.

### 18.2 LKG publication and invalidation

A candidate may replace LKG only if its CompositionBundle is still current at final Gate revalidation; all required system/recovery/security surfaces for current Shell mode are present and valid; all app frames/resources match exact AppInstance/frame identity; visual catalog order/geometry and InteractionScene projection match; semantic/privacy receipts are current; all aggregate count/memory/work caps pass; and output format/size and raster validation pass.

Ordinary failure preserves prior LKG. A critical security/recovery transition that makes prior LKG unsafe invalidates it immediately and invokes the Shell failsafe path (§14); preserving an obsolete LKG is forbidden. A failed candidate never partially publishes pixels, semantic state or input state.

A2.6 single-window LKG semantics remain unchanged until a separately authorized multi-surface implementation. Async backend buffer completion/retirement remains a distinct W4.16/W8 gate.

## 19. A3.3 closure and implementation dependency gates

A3.3 is accepted as the normative design closure for A3.1 only. It does not make the current repository implementation-ready and issues no Runtime/test allowlist.

Future order is:
1. A3.4 static scope/readiness review for AppInstance/frame identity foundation.
2. A3.5 static scope/readiness review for Shell visual catalog and system visual authority.
3. A3.6 static scope/readiness review for frame-bound asset/glyph resources.
4. A3.7 static scope/readiness review for CompositionBundle, InteractionScene/SemanticTree/Privacy projection and aggregate admission.
5. A3.8 cross-domain integration readiness review; only then propose an exact multi-surface CPU compositor implementation allowlist.
6. W4.16/W8 physical backend/output-buffer completion remains separately gated.

Each future work package requires its own static review and explicit user authorization before source/test changes. This order does not authorize parallel implementation or expand any allowlist.
