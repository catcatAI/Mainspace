# W4.15-A3.5 — Shell Visual Catalog & System Visual Authority Static Scope Review

**Date:** 2026-12-08
**Status:** ACCEPTED — static source/scope review only; canonical visual catalog and system visual models NOT READY
**Authorization:** User explicitly authorized W4.15-A3.5 after A3.4.
**Scope:** Shell visual catalog authority, visual order production, SystemRail/SystemTray/recovery/security surface models, fallback geometry/provenance, InteractionScene visual/input relationship.
**Out of scope:** AppInstance/frame implementation (A3.4 findings remain open), asset/glyph preparation, CompositionBundle integration implementation, physical display/backend.

## 1. Decision

The repository has a Shell composition transaction owner and a runtime InteractionScene catalog type, but it does not yet have a canonical Shell-owned VisualSurfaceCatalogSnapshot producer or visual-order authority.

The existing InteractionSurfaceCatalogSnapshot is an input/hit-test projection. It is only constructed by test helpers in the reviewed repository; its stack_order is supplied directly on descriptors, is not a Shell-issued sequence token, and is not bound to a separate visual catalog fingerprint. ShellCompositionSnapshot contains WindowProjection tuples and focus scope, not visual surface entries or a total visual order.

SystemRail, SystemTray, SystemRecovery and security visual models are specified in contracts but have no corresponding runtime-owned surface model/producer. PresentationSupervisor's SystemShellSurface is a generic status record. Its SystemFallbackSurface is app-id keyed and derives bounds from the App frame command-bounds union, which conflicts with the A3.3 requirement that Shell owns fallback geometry and content.

Therefore:
- Shell composition transaction owner: PARTIALLY READY (WindowProjection transaction only).
- Interaction/input catalog: PARTIALLY READY as a separately validated input projection, not visual authority.
- Canonical Shell visual catalog/order authority: NOT PRESENT.
- System/recovery/security visual models and critical-surface manifest: NOT PRESENT.
- Existing app fallback model: NOT COMPLIANT with A3.3 visual authority/provenance requirements.
- End-to-end multi-surface compositor remains NOT READY.

No Runtime/test allowlist is issued. No Runtime/test source was changed.

## 2. Source inventory and evidence

### 2.1 ShellCompositionCoordinator — transaction does not contain visual surfaces

runtime/shell_composition.py:
- ShellCompositionPolicySnapshot carries owner/generation, surface_catalog_revision, composition_policy_revision and FocusScopeSnapshot. The catalog revision is a scalar policy/version binding, not a catalog payload.
- ShellDisplayComposition carries exact mapping/window owner stamps, source revision, catalog/policy revisions and a tuple of WindowProjection.
- ShellCompositionSnapshot carries composition_revision, latest_transaction, displays and focus_scope. It has no VisualSurfaceRef, surface descriptor, geometry/order record, system surface model or required-surface manifest.
- make_transaction_ref() fingerprints the derived WindowProjection candidate and policy revisions. It does not include a visual surface catalog payload or order entries.
- _derive_candidate() derives and sorts WindowProjection values by (owner_id, window_id, generation). This is identity ordering only, not render order.
- update_policy() accepts monotonic catalog/policy revision values but does not publish or validate a visual catalog's contents.

Evidence: runtime/shell_composition.py lines 54–95, 102–173, 283–350.

The Shell transaction is a valid bounded WindowProjection transaction, but surface_catalog_revision must not be mistaken for proof that a visual catalog exists or was validated.

### 2.2 InteractionSurfaceCatalogSnapshot — input projection, not visual catalog

runtime/interaction_scene.py:
- InteractionSurfaceCatalogSnapshot is immutable and binds owner_id/generation, exact ShellCompositionTransactionRef, surface_catalog_revision, composition_policy_revision, InteractionSurfaceDescriptor tuple and InteractionInputScope.
- _build_candidate() checks exact Shell transaction, Shell owner/generation, catalog/policy revisions, mapping, WindowProjection geometry/provenance, input regions, target identities, modal allowlists and parent/child constraints.
- It validates a Window descriptor against its exact WindowProjection geometry; Shell descriptors are checked for Shell owner/generation and composition revision.
- It does not carry a VisualSurfaceRef, typed visual_band-v1 rank, Shell-issued stack_sequence, immutable visual content model, required-system-surface manifest, content fingerprint from a Shell visual authority, or output-renderable surface payload.
- InteractionSurfaceDescriptor.stack_order is a bounded non-negative 31-bit integer supplied as part of the descriptor. It is not issued by a monotonic Shell visual-order authority and duplicate values are not rejected at catalog construction. Hit-test code detects some ambiguous overlaps at query time rather than rejecting a globally incomplete/ambiguous visual order at publication time.
- SurfaceBand values are APP_CONTENT, SHELL_CHROME, SHELL_OVERLAY, OS_MODAL and OS_CRITICAL. They are input policy categories, not the A3.3 frozen visual-bands-v1 registry (BACKDROP, APP_CONTENT, APP_FLOATING, SYSTEM_CHROME, SYSTEM_MODAL, SYSTEM_RECOVERY, SYSTEM_SECURITY). No explicit, normative one-to-one mapping exists.
- _build_candidate() sorts descriptors by canonical target identity for stable storage. hit_test() separately ranks band priority and stack_order for input targeting. This is not a shared visual render order proof.

Evidence: runtime/interaction_scene.py lines 72–80, 142–203, 281–316, 480–692, 994–1046, 1637–1645.

Producer inventory:
- Repository search found InteractionSurfaceCatalogSnapshot construction only in tests/test_interaction_scene.py: make_catalog().
- Shell surface descriptor creation likewise appears only in tests/test_interaction_scene.py helpers.
- No Runtime Shell owner currently produces the catalog from canonical surface membership/placement state.

Evidence: tests/test_interaction_scene.py lines 130–205; repository-wide constructor search.

Conclusion: this catalog is a useful input/interaction validation layer, but it cannot be promoted or renamed as the compositor's visual catalog. The current caller-provided stack_order is not the Shell-issued non-reused stack_sequence required by A3.3.

### 2.3 SystemRail/SystemTray/SystemRecovery/security — semantic contracts only

Runtime search across runtime/ found no SystemRail, SystemTray, SystemRecovery or security prompt/surface model/owner implementation. The only SystemShellSurface runtime type is in PresentationSupervisor.

The semantic ownership and behavior are documented:
- SystemRail and SystemTray are distinct OS Shell-owned surfaces; Tray is independently visible/closable and does not replace Rail.
- SystemRail provides navigation/status/recovery reachability; SystemTray projects notifications/system status and routes actions to canonical providers.
- SystemRecovery and security prompts are OS-owned and cannot be impersonated/reordered by Apps.
- Final geometry/breakpoints/placement details remain open in the spatial contracts.

Evidence: docs/SPATIAL_COMPOSITION_COORDINATE_AND_OWNERSHIP_CONTRACT.md §§2, 5, 8; docs/SPATIAL_COMPONENT_CONTRACTS.md §§3.1, 5, 6; docs/SPATIAL_CANONICAL_OWNER_MATRIX.md lines 19–23; runtime repository search.

The A3.3 contract additionally requires each visible system surface to bind stable VisualSurfaceRef/generation, Shell owner/generation, catalog revision, typed kind/criticality, immutable visual content, exact DisplayMappingRef/bounds/clip, visual band/order, visibility transition, semantic source, interaction target and explicit failure behavior. None of these are represented by a current Runtime SystemRail/Tray/Recovery/Security model.

### 2.4 PresentationSupervisor system records — metadata only and fallback geometry violation

runtime/presentation_supervisor.py:
- SystemShellSurface has only visible, message and presentation_mode. It has no stable surface identity/generation, Shell owner/catalog revision, DisplayMapping, bounds/clip, visual content model, semantic reference, interaction target, band/order or criticality.
- set_policy() and set_system_message() update this generic status record; they do not publish a Shell visual surface.
- SystemFallbackSurface has only application_id, message and bounds.
- _mark_unhealthy() creates fallback bounds using _frame_bounds(current.last_known_good), which computes the union of App-provided DrawCommand bounds.
- The fallback is therefore keyed by application_id, does not identify exact AppInstanceRef/last accepted frame identity, and uses App command geometry rather than Shell-owned fallback geometry/content.

Evidence: runtime/presentation_supervisor.py lines 67–80, 165–198, 520–543; _frame_bounds() lines 158–165.

This is a confirmed contract mismatch, not merely a missing optional field. A3.3 requires Shell layout authority to supply fallback bounds and Shell-owned pixels/accessibility description; the failed AppInstanceRef and accepted frame identity are provenance only.

### 2.5 Critical surface manifest and LKG safety

No Runtime source was found for:
- required system/recovery/security surface manifest;
- criticality class and per-surface fail action;
- Shell-owned recovery/security content model;
- atomic activation/invalidation of unsafe prior output LKG;
- trusted Shell failsafe model or explicit output-unavailable transition.

A2.6 SoftwareCompositor rejects a visible Presentation fallback because it requires a separate compositor layer; it does not yet implement critical-surface invalidation/failsafe. This remains an accepted A2.6 boundary and must not be misrepresented as a safety guarantee for physical output.

Evidence: runtime/software_compositor.py visible-fallback rejection path; docs/COMPOSITOR_CROSS_DOMAIN_BINDING_CONTRACT.md §§4, 12–14, 18–19.

## 3. Findings and classification

| ID | Finding | Classification | Confidence / consequence |
|---|---|---|---|
| A3.5-F01 | ShellCompositionSnapshot contains only WindowProjection tuples/focus scope; no visual surface catalog payload. | Confirmed integration gap | High; transaction cannot prove visual membership/order. |
| A3.5-F02 | surface_catalog_revision is only a scalar policy binding in ShellCompositionPolicySnapshot/transaction. | Confirmed semantic limitation | High; revision alone is not a catalog snapshot. |
| A3.5-F03 | InteractionSurfaceCatalogSnapshot is an input/hit-test projection; only tests currently construct it. | Confirmed producer gap | High; no Runtime Shell catalog producer exists. |
| A3.5-F04 | InteractionSurfaceDescriptor.stack_order is caller-supplied 31-bit integer, not Shell-issued unique/non-reused stack_sequence. | Confirmed authority gap | High; cannot establish canonical visual total order. |
| A3.5-F05 | SurfaceBand vocabulary and input priority differ from A3.3 visual-bands-v1; no canonical mapping is frozen in Runtime. | Confirmed semantic mismatch | High; render/input disagreement risk if one is inferred from the other. |
| A3.5-F06 | SystemRail/SystemTray/SystemRecovery/security have semantic docs but no Runtime surface models/owner producer. | Confirmed implementation gap | High; no renderable trusted system surfaces or manifest. |
| A3.5-F07 | SystemShellSurface is message/status metadata, not immutable visual content or a surface descriptor. | Confirmed contract mismatch | High; cannot be rendered as a trusted OS surface. |
| A3.5-F08 | SystemFallbackSurface uses application_id and App command-bounds union for geometry. | Confirmed contract violation | High; conflicts with exact AppInstance/frame provenance and Shell-owned geometry. |
| A3.5-F09 | No required critical system-surface manifest or typed failsafe/invalidation authority exists in Runtime. | Confirmed safety integration gap | High; no claim of critical LKG safety/blanking is allowed. |
| A3.5-F10 | A2.6 compositor rejects visible fallback instead of rendering it. | Accepted bounded limitation | High; single-window CPU reference remains unchanged and cannot satisfy system-surface coverage. |
| A3.5-F11 | InteractionScene hit_test() independently ranks input bands/stack_order; visual renderer has no matching catalog/order authority. | Confirmed cross-domain gap | High; do not treat input hit order as render order. |

## 4. Required future design and implementation gates

Before Shell visual catalog/system surfaces can be accepted:

1. Add a Shell-owned immutable VisualSurfaceCatalogSnapshot producer, separate from InteractionSurfaceCatalogSnapshot. It must bind exact Shell owner/generation, composition transaction, catalog revision and canonical fingerprint.
2. Define VisualSurfaceRef/generation and immutable VisualSurfaceDescriptor content/geometry/clip/mapping/visibility/criticality/provenance.
3. Implement the frozen A3.3 visual-bands-v1 registry and Shell-issued unique non-reused uint64 stack_sequence. Reject duplicate/unknown band/order tokens at publication. Freeze back-to-front convention once and use the same projection for renderer and input.
4. Make InteractionScene consume the exact visual catalog and derive input surface bounds/band/order from it. It may add input-only regions/dispositions but may not assign conflicting visual geometry/order.
5. Implement OS-owned SystemRail/SystemTray/SystemRecovery/security model producers with stable identities, independent lifecycle, typed content models, required-surface manifest and explicit criticality/failure classes.
6. Convert Presentation status into a typed Shell status snapshot adapter; do not scrape arbitrary strings or let Presentation own Shell geometry.
7. Replace app fallback geometry with Shell-owned layout/content models bound to exact failed AppInstanceRef and last accepted frame identity. Preserve A3.4's unresolved exact frame identity prerequisite.
8. Define critical transitions: if newly active security/recovery surface makes previous LKG unsafe, invalidate/suppress it and invoke a trusted Shell failsafe; if none exists, report output unavailable. Do not claim physical blanking.
9. Add tests for independent Rail/Tray identity/lifecycle, overlay/modal/security ordering, duplicate sequence rejection, input/render order coherence, mapping replacement, fallback geometry independence from App commands, critical LKG invalidation, unavailable failsafe and owner-generation replacement.
10. Include Shell visual catalog and system-surface owner mutations in the A3.3 shared freshness Gate before claiming CompositionBundle atomicity. Do not hold Gate/owner locks across external callbacks.

No implementation allowlist is issued by this static review.

## 5. Dependency-aware next sequence

1. **W4.15-A3.6 — Frame-Bound Asset/Glyph Resource Readiness Static Review** (static review only; proposed, pending separate authorization). Inspect asset/glyph producers, frame binding, immutable copies, callback/lease retirement and cross-instance namespace. A3.4 identity findings remain unresolved prerequisites.
2. A3.7 — CompositionBundle, InteractionScene/SemanticTree/Privacy and aggregate admission static readiness review.
3. A3.8 — cross-domain integration readiness review. Only after A3.8 may a bounded multi-surface CPU compositor implementation allowlist be proposed.

A3.6 may inspect the resource domain independently but must not claim its resources can be safely bound to the absent canonical frame identity until A3.4 is resolved.

## 6. Explicit boundaries and validation

- No Runtime/test source changed.
- No tests, py_compile or broad pytest run.
- No Shell visual catalog/system surface implementation, Glyph implementation, multi-surface compositor, physical display/backend, hardware, driver, kernel or VM operation.
- No commit/push/reset/rebase/checkout/clean/history rewrite.
- Existing A2.6 Runtime/test changes remain untouched and uncommitted.
- Documentation validation: git diff --check; zero trailing whitespace in changed documents; exactly one global NEXT candidate; Runtime/test status unchanged from pre-A3.5 baseline.

**A3.5 closure:** ACCEPTED as static review. Interaction catalog exists as an input projection, but canonical visual catalog/order and system visual models are NOT PRESENT. Existing app fallback geometry violates the A3.3 ownership contract. Sole proposed next: W4.15-A3.6 Frame-Bound Asset/Glyph Resource Readiness Static Review, pending separate authorization.

