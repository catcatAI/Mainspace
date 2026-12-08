# W4.15-A3.1 — Cross-Domain Compositor Source Binding & Canonical Surface Catalog Contract Design

**Date:** 2026-12-08  
**Status:** ACCEPTED — documentation-only design  
**Authorization:** User explicitly authorized W4.15-A3.1.  
**Predecessor:** W4.15-A3.0 static scope review accepted.  
**Parent contract:** \`docs/COMPOSITOR_INTEGRATION_CONTRACT.md\`  
**Design contract:** \`docs/COMPOSITOR_CROSS_DOMAIN_BINDING_CONTRACT.md\`

## 1. Acceptance decision

A3.1 freezes a proposed cross-domain contract model for exact AppInstance/frame identity, a Shell-owned canonical visual surface catalog, system/recovery/security surfaces, prepared image/glyph resources, and a shared CompositionBundle revision vector. The design keeps visual order authority in Shell and makes InteractionScene and SemanticTree explicit projections/consumers rather than independent visual-order authorities.

**No Runtime/test allowlist is issued.** A3.1 is documentation-only. It does not assert that the proposed catalog producer, Presentation API, resource bundle, semantic bridge or CompositionBundle exists in Runtime. A3.2 static readiness review must verify implementation feasibility and exact source/test boundaries before any implementation authorization.

## 2. Contract decisions

1. **App identity:** canonical key is exact AppInstanceRef plus strictly increasing frame_source_revision within that instance. application_id/application_version are descriptive, not unique instance keys. WindowRef association is optional and independently exact; one app instance may own multiple windows or no window.
2. **Legacy API:** application_id-indexed PresentationSupervisor access remains a compatibility-only path for A2.6 and cannot feed the new canonical bundle if multiple live instances share an application_id.
3. **Visual authority:** Shell Composition owns VisualSurfaceCatalogSnapshot. InteractionScene is projected from the same snapshot and may add input-only regions/dispositions, but cannot assign conflicting visual bounds/order.
4. **Total order:** every visual surface has typed semantic band plus unique Shell-issued stack_sequence. Frozen policy defines front/back direction. Duplicate/unknown order tokens reject the catalog. Frame-local z_index applies only inside its own surface.
5. **System surfaces:** SystemRail/Tray/Recovery/security/fallback are first-class Shell-owned surface entries with stable identity/generation, content model, mapping-bound geometry, clip, band/order, semantic and input references, criticality and fail-closed behavior.
6. **Resources:** PreparedPresentationResources binds exact AppInstanceRef/frame revision, SceneFrame content revision, asset/glyph bundle revision, immutable copied bytes and bounded accounting. Resource leases and output-buffer leases have separate lifetimes.
7. **Callbacks:** external asset/glyph preparation runs outside Gate/owner locks using a reservation → prepare/copy → revalidate → publish protocol. All temporary resources are released outside locks on stale/failure.
8. **Cross-domain bundle:** one immutable CompositionBundle records independent exact owner identities/generations/revisions for Shell transaction, visual catalog, DisplayMapping, WindowManager, App/frame, system models, prepared resources, InteractionScene and SemanticTree. Revisions are never compared across owners.
9. **Accessibility/privacy:** SemanticTree binds to the same CompositionBundle and exact surface/mapping/frame identities. Semantic traversal order remains separate from visual order. Existing missing Privacy/Consent authority remains a hard boundary for dynamic/user-derived semantic disclosure.
10. **Atomicity:** bundle is a coherent immutable snapshot with explicit freshness; it is not a distributed atomic commit. A later owner change makes it historical/non-current, not mutable.

## 3. Required transaction

Capture exact revisions → reserve app/resource identities → prepare bounded assets/glyphs outside locks → reacquire Gate and revalidate all sources → publish immutable CompositionBundle → compose in Shell total order → validate aggregate bounds/critical surfaces/semantic-input coherence → publish Software Output LKG. Backend completion, if introduced later, has a separate buffer/resource retirement lifecycle.

## 4. Implementation dependency order

1. Exact AppInstance/frame identity and per-instance high-water/replacement fencing.
2. Shell canonical visual catalog producer, semantic bands and total order.
3. System/recovery/security immutable visual models and matching accessibility/input projection.
4. Frame-scoped prepared asset/glyph bundle, copy/lease lifetime and bounded accounting.
5. CompositionBundle revision vector, semantic bounds and InteractionScene projection.
6. Full mutation/callback/lock/resource/failure audit.
7. A3.2 implementation-readiness static review; only then may an exact Runtime/test allowlist be proposed.

## 5. Explicit exclusions

No Runtime/test changes, tests, py_compile, physical display, GPU, DRM/KMS, driver, kernel, VM, device, IPC, persistence, crash recovery or asynchronous backend implementation. A2.6 accepted single-window CPU reference remains unchanged. No commit/push/reset/checkout/clean/history rewrite.

## 6. Validation

- Documentation-only change set.
- \`git diff --check\` required.
- Master plan must contain exactly one authoritative NEXT candidate.
- Runtime/test working tree state must remain identical to the pre-A3.1 state.

