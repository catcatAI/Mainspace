# W4.15-A3.2 — Cross-Domain Composition Implementation Readiness Static Review

**Date:** 2026-12-08  
**Status:** ACCEPTED — static review; cross-domain implementation NOT READY  
**Authorization:** User explicitly authorized W4.15-A3.2.  
**Predecessor:** W4.15-A3.1 documentation-only binding contract.  
**Reviewed contract:** `docs/COMPOSITOR_CROSS_DOMAIN_BINDING_CONTRACT.md`  
**Scope:** Static source/API inspection and documentation only.

## 1. Decision

A3.1 is a useful target architecture, but the repository does not yet contain the canonical producer/consumer chain required to implement a multi-surface CompositionBundle safely.

**Decision: NOT READY for the A3.1 end-to-end Runtime implementation. No Runtime/test allowlist is issued.** This is not a rejection of the target design. It means several required authorities and revision/lease bindings are still absent or only represented by partial, independently-owned models. Starting a compositor that joins these models now would require inference, application_id joins, independent visual/input ordering, or unbounded aggregate resource exposure.

The accepted A2.6 single-window, in-process CPU software reference remains unchanged and accepted. It must not be represented as a partial implementation of the A3.1 catalog/bundle architecture.

## 2. Evidence reviewed

- `runtime/spatial_contracts.py`: immutable `AppInstanceRef`, `WindowRef`, `WindowProjection`, and `ShellCompositionTransactionRef`.
- `runtime/graph/application_supervisor.py`: trusted AppInstanceRef lifecycle production, lifecycle owner generation and source revision.
- `runtime/app_lifecycle_adapter.py`: exact AppInstanceRef-keyed lifecycle snapshots/events and per-record lifecycle revisions.
- `runtime/presentation_supervisor.py`: application_id-keyed presentation state, frame submission, prepared asset reservations, LKG and system status/fallback models.
- `runtime/scene.py`: immutable `SceneFrame(scene_id, generation, commands)`; no AppInstanceRef, frame-source revision, frame ID, content revision or declared scene extent.
- `runtime/presentation_asset_pipeline.py`: PreparedFrameAssets keyed by application_id/scene key and SceneFrame; per-frame asset count/byte bounds.
- `runtime/glyph_masks.py`: bounded GlyphMaskService and immutable PreparedGlyphMasks; provider interface has no frame/AppInstance identity, cancellation token or lease.
- `runtime/shell_composition.py`: Shell transaction coordinator, policy revisions and WindowProjection aggregation; no visual surface catalog producer.
- `runtime/interaction_scene.py`: separate InteractionSurfaceCatalogSnapshot and InteractionSceneOwner with its own lock, revisions and mutation APIs.
- `runtime/accessibility_semantic_tree.py`: immutable SemanticTree snapshots, source refs, bounds refs and optional PrivacyDecisionRef; no CompositionBundle or live privacy-decision validator.
- `runtime/rasterizer.py`, `runtime/asset_decode.py`, `runtime/glyph_masks.py`: existing individual raster/decode/glyph caps.
- `runtime/software_compositor.py`: accepted A2.6 single eligible application window path; application_id Presentation lookup; system surfaces and asset/shaped-text frames are rejected/not rasterized.
- A2.6 shared freshness Gate participation is limited to WindowManagerService, ShellCompositionCoordinator, DisplayMappingProvider and PresentationSupervisor. AssetAsyncCoordinator has its own lock; InteractionSceneOwner, SemanticTree functions, lifecycle adapter, glyph service, and external system-model authorities are not part of that Gate.

No source files were modified. No tests, py_compile, hardware, device, kernel, VM, or display backend operations were run.

## 3. Findings

### F-01 — Trusted AppInstance identity exists, but Presentation/frame identity is not wired to it

**Status:** CONFIRMED integration gap; high confidence.

- GraphApplicationSupervisor emits exact AppInstanceRef values and lifecycle records. AppLifecycleAdapter stores records by exact AppInstanceRef and tracks lifecycle owner generation/source revision.
- WindowProjection also carries exact AppInstanceRef and WindowRef.
- SceneFrame only carries scene_id, generation and commands. It cannot prove which AppInstanceRef produced it or distinguish a restarted instance reusing scene identity.
- PresentationSupervisor maps all application state, pending submissions, reservations and active prepared resources by application_id. submit_frame/submit_prepared_frame and close_application are application_id APIs.
- PreparedFrameAssets repeats application_id + scene key + SceneFrame, not an exact AppInstanceRef/frame-source revision.
- Existing lifecycle revisions are owner-wide lifecycle stream revisions; they are not a per-AppInstance frame-source revision and cannot be repurposed as one.
- A2.6's application_id equality join therefore remains descriptive compatibility only and cannot establish the A3.1 canonical identity.

**Consequence:** Do not implement a multi-instance canonical CompositionBundle through current Presentation APIs. A dedicated instance-keyed frame authority and per-instance monotonic frame revision/high-water protocol are prerequisites. WindowRef must remain optional and independently exact.

### F-02 — Shell has transaction metadata, not a canonical visual surface catalog

**Status:** CONFIRMED missing producer/authority; high confidence.

- ShellCompositionPolicySnapshot contains owner/generation, surface_catalog_revision, composition_policy_revision and FocusScopeSnapshot. It does not contain a typed visual catalog or stack-order authority.
- ShellDisplayComposition contains DisplayMapping binding, WindowManager owner/revision and a tuple of WindowProjection values.
- ShellCompositionCoordinator derives WindowProjection values and sorts by identity tuple; it does not assign a trusted visual z-order.
- InteractionSurfaceCatalogSnapshot is an input-side contract owned by InteractionScene publication. It binds Shell transaction, mapping, input descriptors and input scope. It is not a Shell-owned visual catalog and must not be promoted into that role.
- A3.1's visual_band/band_order/stack_sequence fields are conceptual only. The exact band enumeration/ranks, front/back direction, sequence allocator, revision rollover/exhaustion and transaction publication authority are not implemented or fully frozen.

**Consequence:** A3.1's canonical catalog must be designed as a Shell-owned producer before any compositor multi-surface implementation. Do not derive visual order from WindowProjection tuple order, InteractionScene hit-test order, focus, timestamps or arrival order.

### F-03 — OS/system/recovery/security surfaces are status data, not complete renderable catalog entries

**Status:** CONFIRMED incomplete model; high confidence.

- PresentationSupervisor.SystemShellSurface contains visible/message/presentation_mode.
- SystemFallbackSurface contains application_id/message/optional bounds.
- These types do not carry stable VisualSurfaceRef/generation, DisplayMappingRef, Shell band/order token, immutable visual content, semantic source, input policy, criticality class or exact failed AppInstanceRef/frame provenance.
- A2.6 rejects candidates where these surfaces would need to be rendered; it does not provide a system surface renderer.
- ShellCompositionCoordinator has no producer for SystemRail/Tray/Recovery/security visual catalog entries.

**Consequence:** A typed Shell-owned system visual model and its semantic/input projections must precede multi-surface composition. Status strings and app command bounds are not trusted render models or OS geometry.

### F-04 — Asset preparation is partly bounded, but not frame-instance-bound; glyph preparation has no lifetime protocol

**Status:** CONFIRMED integration gap; high confidence.

- PreparedFrameAssets is immutable at the mapping/container level and carries prepared ColorBuffer values, but it binds only application_id, scene key and SceneFrame. It has no AppInstanceRef/frame-source revision/resource-bundle identity.
- PresentationAssetPreparer keys work by application_id + scene_id (+ optional lease scope); frame generation is not a sufficient exact cross-domain identity.
- Existing PresentationSupervisor callback reservations protect its application_id-keyed begin/poll/close/policy/new-frame paths. This is a useful pattern, not a complete A3.1 resource bundle.
- GlyphMaskService calls the injected provider synchronously and returns PreparedGlyphMasks. The provider contract has no exact frame identity, cancellation, reservation, release, immutable bundle identity or cross-call cache lifetime.
- Prepared glyph masks are bytes-backed, but the service does not prove that the shaped input, font revision, AppInstance/frame and output resource bundle share one immutable transaction.
- Asset/glyph resource leases and output-buffer leases are not unified; A2.6 currently avoids this by excluding asset-backed and shaped-text rendering.

**Consequence:** A3.1 requires one frame-bound PreparedPresentationResources capture with exact source/resource revisions, immutable compositor-owned copies, explicit provider provenance and bounded retirement. Existing callback reservations cannot simply be assumed to cover glyph preparation.

### F-05 — CompositionBundle revision vector has no single capture authority; several owners are outside A2.6 Gate

**Status:** CONFIRMED missing cross-owner serialization; high confidence.

- A2.6 Gate covers four owners: WindowManagerService, ShellCompositionCoordinator, DisplayMappingProvider and PresentationSupervisor.
- InteractionSceneOwner owns its own RLock and many mutation paths (publish, input capture/touch binding, fence operations, mapping invalidation and shutdown). It does not participate in the shared Gate.
- App lifecycle adapter/supervisor, glyph service/provider, system visual model source and SemanticTree publication/application are also outside the Gate.
- SemanticTree is currently a pure immutable model/apply API rather than a revision-reserved owner. PrivacyDecisionRef is only an identity tuple (owner/id/generation/source_revision); it does not prove current decision validity, scope, expiry or revocation.
- SemanticBoundsRef carries owner/bounds/generation/mapping_revision, but not exact DisplayMappingRef/provider identity.
- InteractionScene snapshot carries its own scene revision and source Shell/mapping bindings, but it is not bound to a future CompositionBundle identity.
- A3.1's capture → prepare outside locks → revalidate → bundle protocol is directionally sound, but the full mutation authority set, reservation invalidation paths and global lock ordering are not yet specified/implemented.

**Consequence:** A bundle cannot claim a coherent current cross-domain view until every mutable source either participates in the reservation protocol or is explicitly captured as immutable historical input with a well-defined freshness invalidation mechanism. Privacy/Consent must remain an independent authority; a non-null PrivacyDecisionRef is not authorization.

### F-06 — Aggregate resource bounds are not derivable by simply reusing individual caps

**Status:** CONFIRMED aggregate-budget gap; high confidence.

Existing independent defaults include:
- RasterLimits: 4 Mi pixels, 16 MiB output bytes, 32 MiB working bytes, 4096 commands, 16 Mi pixel operations.
- PresentationAssetLimits: 128 assets and 16 MiB prepared bytes per frame.
- GlyphMaskLimits: 4096 glyphs, 256 max dimension, 4 Mi pixels and 4 MiB mask bytes per prepared text.
- AssetDecode DecodeLimits: 4 Mi pixels and 16 MiB decoded bytes per image by default.
- ShellCompositionLimits: up to 64 windows per display.
- SemanticTreeLimits: up to 8192 nodes and 256 source fragments at hard maxima.

These limits describe different owners/scopes. Multiplying per-frame or per-text limits by the possible number of surfaces can exceed compositor memory/work budgets substantially. No single aggregate cap currently accounts for all visible surfaces, temporary copies, decoded assets, glyph masks, command expansion, raster target, and retained previous LKG/candidate.

**Consequence:** Before implementation, calculate a conservative simultaneous peak-memory/work envelope and define admission at bundle level. Reuse existing limits as inputs; do not invent a larger aggregate number or silently truncate. If the current caps cannot admit the maximum catalog, define explicit bounded admission/backpressure/degradation policy and prove it.

### F-07 — LKG/failure policy is valid only for the A2.6 single-window path

**Status:** CONFIRMED scope boundary; high confidence.

A2.6 preserves its prior Software Output LKG for stale, unsupported, deadline, mapping and raster failure. It has no multi-surface catalog, typed critical system surface, bundle revision vector, resource-bundle mismatch, semantic/input mismatch or privacy-decision validation path. It cannot yet implement A3.1 failure rows such as ambiguous order, missing security surface, stale system model, cross-frame asset/glyph mismatch or input/render catalog mismatch.

**Consequence:** Keep A2.6 acceptance intact. Extend LKG semantics only after the new bundle/catalog authority and resource retirement model exist.

### F-08 — A3.1 visual-order and privacy rules need one more contract freeze

**Status:** CONFIRMED contract detail gap; high confidence.

- A3.1 requires the front/back convention to be frozen, but the reviewed repository/contract does not yet provide a concrete immutable band registry and front/back comparison convention.
- SemanticNodeSnapshot has a deterministic semantic order_key, but semantic traversal order is not visual z-order.
- PrivacyDecisionRef does not encode scope, expiry or revocation evidence; current semantic validation only enforces presence for PRIVACY_FILTERED nodes.
- SemanticBoundsRef mapping_revision alone cannot prove exact DisplayMapping provider/ref identity.

**Consequence:** A documentation-only contract closure must freeze the visual band policy and exact ordering convention, and specify privacy decision validation and exact semantic bounds mapping binding before runtime work.

## 4. Cross-domain readiness matrix

| Domain | Existing foundation | Missing A3.1 requirement | Readiness |
|---|---|---|---|
| App identity | AppInstanceRef + lifecycle snapshots/events | Instance-keyed Presentation and per-instance frame revisions | NOT READY |
| Frame | SceneFrame immutable tuple | Producer identity, frame ID/content revision, declared extent | NOT READY |
| Shell visual catalog | Shell transaction + WindowProjection | Shell-owned catalog, trusted bands/order allocator, complete geometry/clip | NOT READY |
| System surfaces | Status/fallback metadata | Immutable OS render models + semantic/input/criticality binding | NOT READY |
| Assets | Bounded decode/prepare + Presentation reservation | Exact frame-bound resource bundle and copy/retirement proof | NOT READY |
| Glyphs | Bounded synchronous mask service | Frame-bound identity, provider provenance and lease/copy lifetime | NOT READY |
| Interaction | Immutable InteractionScene snapshots and owner lock | Projection from canonical visual catalog and bundle identity; shared freshness protocol | NOT READY |
| Semantics | Immutable SemanticTree + source refs | Bundle/surface/mapping binding and live privacy authority validation | NOT READY |
| CompositionBundle | Conceptual A3.1 schema | Complete source authority, reservation vector and fingerprint producer | NOT READY |
| Resource admission | Individual caps | Aggregate multi-surface peak memory/work cap | NOT READY |
| LKG | Accepted A2.6 single-window output | Multi-surface bundle/resource/critical-surface failure semantics | NOT READY |

## 5. Lock, callback and mutation-path disposition

The next design must explicitly enumerate and resolve:
1. GraphApplicationSupervisor lifecycle mutations and AppLifecycleAdapter snapshot/event application.
2. PresentationSupervisor instance-keyed state, frame high-water, close/revoke and prepared-resource reservations.
3. ShellCompositionCoordinator policy/transaction mutations plus the new visual catalog/order authority.
4. WindowManagerService and DisplayMappingProvider mutations already participating in A2.6 Gate.
5. InteractionSceneOwner publication, capture/touch binding, fence, mapping invalidation and shutdown paths.
6. SemanticTree publication/replacement and Privacy/Consent decision invalidation/revocation.
7. AssetAsyncCoordinator job/lease lifecycle and PresentationAssetPreparer resource callbacks.
8. GlyphMaskService/provider preparation, cache invalidation and release/retirement.
9. System visual model state transitions and recovery/security surface replacement.

A single global lock is not presumed to be the answer. The contract must distinguish:
- owner-local state locks;
- short shared freshness/reservation gates;
- external callbacks/providers outside locks;
- immutable copied resource lifetimes;
- revocation acknowledgements and delayed retirement.

No callbacks into an owner may run while its non-reentrant Gate/owner lock is held. Lock order must be acyclic and testable. Every in-flight callback must have an exact reservation token and a defined late-result release path.

## 6. Recommended staged path (proposal only)

A3.2 does **not** authorize any of these changes. They are sequencing recommendations for subsequent separately reviewed work:

1. **A3.3 — Documentation-only authority/contract closure.** Freeze AppInstance-scoped frame identity and legacy migration semantics; concrete Shell visual band/order registry and catalog producer boundary; system visual model contract; exact asset/glyph resource bundle and retirement protocol; semantic bounds/privacy validation contract; full mutation/reservation/lock inventory; aggregate budget calculation. No Runtime/test changes.
2. **A3.4 — AppInstance/frame identity foundation (future static scope review first).** Candidate source areas: `runtime/spatial_contracts.py` or a dedicated presentation contract module, `runtime/scene.py`, `runtime/presentation_supervisor.py`, `runtime/presentation_asset_pipeline.py`, and lifecycle integration only if the trusted producer boundary requires it. Candidate tests: `tests/test_presentation.py`, `tests/test_presentation_supervisor.py`, `tests/test_presentation_asset_pipeline.py`, `tests/test_app_lifecycle_adapter.py`. Exact allowlist must be narrowed by A3.4 review.
3. **A3.5 — Shell visual catalog and system-surface authority (future static scope review first).** Candidate source areas: `runtime/shell_composition.py`, a dedicated visual catalog/system visual model module, and a separately designed InteractionScene projection adapter. Candidate tests must be limited to the exact new/changed owner boundaries; no broad integration tests by default.
4. **A3.6 — Frame-bound asset/glyph resource capture (future static scope review first).** Candidate source areas: `runtime/presentation_asset_pipeline.py`, `runtime/asset_async.py` only if required, `runtime/glyph_masks.py`, and a dedicated prepared-resource contract. Must preserve external callback boundaries and separate resource/output-buffer retirement.
5. **A3.7 — CompositionBundle/semantic projection and aggregate admission (future static scope review first).** Candidate source areas include a dedicated bundle/compositor integration module and the narrow SemanticTree/InteractionScene adapters; privacy decision owner integration must be separately authorized and cannot be replaced by a local non-null-ref check.
6. **A3.8 — Multi-surface CPU compositor readiness/implementation gate.** Only after all preceding authorities and caps are accepted. Physical backend remains separately gated.

These are proposed dependencies, not additional global NEXT items. The master plan must continue to expose exactly one NEXT.

## 7. Exact authorization boundary

- A3.2 authorizes only static inspection and documentation updates for this review record, the master plan, status snapshot and documentation/record indexes.
- No Runtime/test file is authorized or modified.
- No tests or py_compile.
- No changes to rasterizer, DisplayBroker, input/kernel/VM/hardware/device paths.
- No commit/push/reset/rebase/checkout/clean/history rewrite.

## 8. Validation and phase closure

- `git diff --check` must pass.
- Master plan must contain exactly one authoritative NEXT candidate.
- `git status --short -- runtime tests` must remain identical to the pre-A3.2 baseline (the existing A2.6 uncommitted files remain untouched).
- A3.2 closes as **ACCEPTED static review / cross-domain implementation NOT READY**.
- The only proposed next item is A3.3 documentation-only authority/contract closure, pending separate user authorization.
