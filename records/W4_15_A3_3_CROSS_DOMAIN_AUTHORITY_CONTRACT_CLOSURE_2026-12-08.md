# W4.15-A3.3 — Cross-Domain Authority & Contract Closure

**Date:** 2026-12-08
**Status:** ACCEPTED — documentation-only normative contract closure; Runtime implementation NOT READY
**Authorization:** User explicitly authorized W4.15-A3.3.
**Inputs:** A3.1 conceptual binding contract; A3.2 implementation-readiness static review.
**Scope:** Contract/documentation only. No Runtime/test changes.

## 1. Decision

A3.3 closes the underspecified A3.1 rules into normative, testable contracts for identity, visual ordering, system/recovery/security surfaces, resource ownership, cross-owner freshness, semantics/privacy, aggregate admission and LKG publication.

This is **not** an implementation-readiness acceptance. A3.2's NOT READY conclusion remains in force. A3.3 creates no Runtime/test allowlist and does not authorize the A3.4–A3.8 implementation stages.

A2.6 remains the accepted bounded single-window, single-display, in-process CPU software reference. No change is made to its scope or acceptance.

## 2. Normative decisions closed

### D-01 — One canonical AppInstance/frame identity

- Canonical frame key is exact (AppInstanceRef, frame_source_revision).
- The trusted lifecycle/presentation authority assigns AppInstanceRef; app payload cannot self-assert it.
- frame_source_revision is strictly increasing positive uint64 per exact AppInstanceRef, never wraps/reuses; exhaustion requires a new AppInstanceRef generation.
- Each publication is immutable and carries frame_id, SceneFrame, explicit logical extent/coordinate space, provenance and content fingerprint.
- Any content/extent/resource/semantic change is a new frame publication/revision; no separate competing content revision counter.
- Lifecycle stream revision is distinct from frame_source_revision.
- WindowRef remains optional and independently exact.
- Legacy application_id API resolves only exactly one live AppInstanceRef; zero or multiple matches reject; it never chooses by recency/focus/order.

### D-02 — Frozen visual band registry and ordering

Registry visual-bands-v1, lower rank behind higher rank, ascending sort is back-to-front:

| Rank | Band |
|---:|---|
| 0 | BACKDROP |
| 100 | APP_CONTENT |
| 200 | APP_FLOATING |
| 300 | SYSTEM_CHROME |
| 400 | SYSTEM_MODAL |
| 500 | SYSTEM_RECOVERY |
| 600 | SYSTEM_SECURITY |

The Shell visual-order authority allocates globally unique, strictly increasing uint64 stack_sequence within a Shell owner generation; no reuse/wrap. Surface order is (band_rank, stack_sequence). Frame-local command order is (z_index, immutable tuple index) only within a surface. Apps cannot assign SYSTEM bands. Unknown/duplicate/mismatched order metadata rejects the whole catalog. Registry version is included in catalog and bundle fingerprints.

### D-03 — System/recovery/security model and critical fail-closed behavior

- System surfaces are Shell-owned immutable content models with exact surface/model/catalog/mapping identities, semantic and input projections, criticality and typed failure action.
- Status strings are not render models; fallback geometry is Shell-owned.
- Required surfaces are defined by a Shell-authored manifest for current mode.
- Missing/stale/hidden/clipped/malformed required surfaces reject the candidate.
- If a newly active security/recovery surface makes the old LKG unsafe, invalidate/suppress that LKG and invoke Shell failsafe. Never preserve a known-obsolete image merely as ordinary LKG. If no trusted failsafe model exists, report output unavailable; do not claim an unimplemented hardware blanking capability.

### D-04 — Unified frame-bound prepared resource bundle

- PreparedPresentationResources binds exact AppInstanceRef/frame revision/content fingerprint, SceneFrame extent, asset manifest/catalog, font/shaper identity, asset/glyph hashes, immutable copies, byte lengths/formats/provenance, and aggregate measured totals.
- Asset and glyph provider callbacks use reserve → callback outside locks → immutable copy/validate → revalidate → publish; late outputs release exactly once.
- Lease state is RESERVED → PREPARING → READY → PUBLISHED → RETIRING → RELEASED, with CANCELLED/FAILED terminal pre-publish branches.
- Provider lease and compositor-owned copy lifetimes are separate; output-buffer lease is separate again.
- Retirement waits for all readers/callback pins; no time-based free, double release or use-after-release.

### D-05 — CompositionBundle freshness and lock protocol

- Bundle contains an owner-specific revision vector; revisions from different owners are never compared numerically.
- Every mutable source claimed current participates in the exact same shared freshness/reservation Gate; otherwise it is explicitly historical/non-current.
- Gate protects short capture/reserve, bundle publication and final LKG validation/publication only. External callbacks, decode, shaping and rasterization run outside it.
- Owner mutations acquire Gate before their local lock and advance their own revision.
- No path holds two owner-local locks simultaneously. No callback into another owner while holding a local lock. All callbacks/releases/user code execute outside Gate and owner locks.
- Mutations between capture and bundle publication stale the reservation; mutations during rasterization fail final LKG revalidation. Bundle remains immutable/historical after source changes.

### D-06 — InteractionScene, SemanticTree and Privacy

- InteractionScene is a projection of exact visual catalog + CompositionBundle; it may add input-only regions/policies but cannot invent/reorder visual surfaces.
- SemanticTree order is semantic traversal order only, never visual z-order.
- Semantic node/bounds bind exact bundle, VisualSurfaceRef, source revision, AppInstance/frame when applicable, and exact DisplayMappingRef/provider identity/revision.
- PrivacyDecisionRef is a reference, not authorization. Live Privacy/Consent validation receipts bind authority generation/revision, subject/data categories, consumer/purpose, allowed fields/actions, surface/AppInstance and bundle, expiry/renewal/revocation.
- Missing/expired/mismatched/unverifiable receipts produce REDACTED content with no value/description/actions/live announcements.
- Privacy revocation invalidates cached semantic projections and in-flight candidates; final semantic output/LKG publication revalidates current authority.

### D-07 — Aggregate budget and LKG

- Admission is based on actual measured allocations and a platform-profile budget vector, including metadata, source pins, prepared copies, glyphs, candidate output, raster working memory, prior LKG and pending retirement.
- Shared backing counted once only with exact storage identity/lifetime proof; otherwise allocations are counted separately.
- Existing per-owner caps remain subordinate constraints. No new aggregate numeric cap is guessed; platform profile must derive it from memory class, target dimensions, concurrency and latency evidence.
- Missing budget profile/size rejects. No silent truncation or published-resource eviction.
- Ordinary failure preserves valid LKG; critical security/recovery transition invalidates an unsafe LKG and invokes failsafe.

## 3. Documentation changes

1. Updated docs/COMPOSITOR_CROSS_DOMAIN_BINDING_CONTRACT.md with normative §§12–19:
   - AppInstance/frame identity and compatibility;
   - fixed visual band/order registry;
   - system surface and failsafe contract;
   - prepared resource identity/lease lifecycle;
   - CompositionBundle revision vector, reservation and lock order;
   - InteractionScene/SemanticTree/Privacy binding;
   - aggregate budget and LKG;
   - staged dependency gates.
2. Updated plans/MAINSPACE_MASTER_EXECUTION_PLAN.md to the single A3.4 NEXT.
3. Updated PROJECT_STATUS.md.
4. Updated docs/README.md and records/README.md.
5. Added this acceptance record.

## 4. Explicit non-goals and authorization boundary

- No Runtime/test source changed or authorized.
- No tests or py_compile.
- No hardware/device/driver/kernel/VM/display backend operations.
- No commit/push/reset/rebase/checkout/clean/history rewrite.
- No A3.4+ implementation authorization.
- No numeric aggregate platform budget selected without platform profile/evidence.
- No assertion of distributed atomic commit or physical display atomicity.

## 5. Validation and phase closure

- git diff --check must pass.
- Master plan must contain exactly one authoritative NEXT candidate.
- git status --short -- runtime tests must remain identical to the pre-A3.3 baseline.
- A3.3 closes as **ACCEPTED documentation-only contract closure**.
- The repository remains **NOT READY** for end-to-end multi-surface compositor implementation.
- Sole proposed next: **W4.15-A3.4 — AppInstance/Frame Identity Foundation Static Scope Review**, pending separate user authorization.
