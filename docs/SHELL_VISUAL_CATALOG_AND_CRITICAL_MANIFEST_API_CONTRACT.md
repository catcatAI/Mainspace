# Shell Visual Catalog & Critical Manifest API Contract

**Contract:** shell-visual-catalog/1  
**Work package:** W4.15-A3.12.10  
**Status:** ACCEPTED — documentation-only API/authority freeze; Runtime implementation NOT READY  
**Date:** 2026-12-08  
**Normative parents:** docs/COMPOSITOR_CROSS_DOMAIN_BINDING_CONTRACT.md §§3–4, 13–19; docs/SHELL_CRITICAL_SURFACE_AUTHORITY_CONTRACT.md; docs/DEPENDENCY_CYCLE_MINIMAL_CUT_POLICY.md  
**Related projections:** docs/INTERACTION_SCENE_OWNER_ARCHITECTURE.md; docs/INTERACTION_SCENE_ADAPTER_TRANSACTION_SCOPE.md

## 1. Decision and minimal authority

The OS Shell composition owner is the **only canonical writer** of visual surfaces. One accepted Shell composition transaction publishes one immutable complete visual catalog snapshot. The critical-surface view, required-surface manifest and failsafe binding are members/projections of that same snapshot, not additional owners or registries.

The compositor consumes and revalidates this snapshot. It does not register surfaces, determine criticality, allocate Shell order, synthesize a trusted fallback, or call back into Shell during rendering.

InteractionScene remains the input/hit-test owner. It consumes a projection of the canonical Shell visual catalog and adds modality-specific input regions/disposition/capture policy. It does not own visual membership, geometry, band or total order.

This contract freezes data and authority boundaries, not concrete Python class/function names. Runtime names and constructors must be selected only after a source/API readiness review; no guessed API is implied.

## 2. Existing vocabulary to reuse

Reuse the normative A3.3 concepts without creating aliases or parallel identity domains:

- `VisualSurfaceRef` and `VisualSurfaceDescriptor`;
- `visual-bands-v1` and Shell-issued unique, strictly increasing, non-reused uint64 `stack_sequence`;
- exact Shell owner identity/generation;
- exact `ShellCompositionTransactionRef` and composition revision;
- exact DisplayMappingRef/provider owner generation/revision;
- `AppInstanceRef` and optional exact WindowRef for app-owned surfaces;
- criticality: `OPTIONAL`, `REQUIRED_WHEN_ACTIVE`, `ALWAYS_REQUIRED`;
- failure actions: `REJECT_CANDIDATE`, `INVALIDATE_OUTPUT`, `SHELL_FAILSAFE`;
- immutable system visual model/resource bundle identity;
- neutral `OwnerMutationGate`.

Do not reuse `InteractionSurfaceCatalogSnapshot` as visual authority. It is an input/hit-test projection. Its `SurfaceBand` and caller-provided `stack_order` are not the canonical visual-bands-v1 registry or Shell-issued stack sequence.

## 3. Canonical snapshot contents

One immutable `VisualSurfaceCatalogSnapshot` is published atomically with the Shell composition transaction and binds:

1. exact Shell owner ID/generation;
2. exact ShellCompositionTransactionRef and accepted composition revision;
3. exact `surface_catalog_revision` and `composition_policy_revision`;
4. complete immutable `ShellVisualPolicyValue` (see §4), not only revision numbers;
5. existing FocusScope owner ID/generation/revision;
6. exact DisplayMappingRef/provider owner generation/revision for every output target;
7. the complete ordered tuple of visual surface descriptors;
8. complete required-surface manifest for the exact Shell mode;
9. active/inactive critical-surface state, each exact activation revision and failure action;
10. exact system content model and trusted failsafe model references/provenance;
11. semantic/accessibility source and interaction target/projection bindings;
12. deterministic canonical fingerprint over policy, manifest, descriptors, activation state and references.

The snapshot is a complete immutable value. A consumer must not query another mutable Shell field and combine it with this snapshot after capture.

### 3.1 Visual surface descriptor

Each descriptor follows A3.3 and includes:

- exact VisualSurfaceRef and surface generation;
- typed surface kind;
- typed owner domain and exact owner identity (AppInstanceRef for app-owned surfaces; Shell owner/generation for OS-owned surfaces);
- optional exact WindowRef;
- source owner generation/revision;
- exact DisplayMappingRef and coordinate-space identity;
- logical bounds, parent/clip chain, visibility and composition eligibility;
- visual band and Shell-issued stack_sequence;
- typed opacity/blend policy reference;
- immutable content/frame reference or typed system visual model reference;
- semantic source and accessibility requirements;
- interaction projection policy;
- criticality, activation revision and failure action;
- provenance and catalog revision.

Visual descriptors are metadata; content is a separately immutable, revision-bound object. App-owned surfaces cannot supply OS-owned content, criticality, visual band, order, fallback, or OS action targets.

### 3.2 Total order

The exact A3.3 rule remains normative:

- `visual-bands-v1` is a fixed versioned Shell policy registry;
- Shell allocates a unique strictly increasing uint64 stack_sequence within the Shell owner generation;
- canonical sort key is `(band_rank, stack_sequence)`, ascending back-to-front;
- no sequence reuse or wrap; exhaustion rejects publication;
- duplicate keys, unknown kinds/bands or ambiguous order reject the entire catalog.

Window-local SceneFrame z_index only orders commands inside that surface. It cannot reorder surfaces or escape surface bounds/clips.

## 4. Complete Shell visual policy value

The immutable policy value must explicitly encode all output-relevant policy facts:

- Shell mode/profile identity;
- required-surface membership and criticality rules;
- visual layout/visibility and safe-area policy;
- band registry version and front/back convention;
- accessibility/semantic requirements for required and critical surfaces;
- input reachability and authorized OS action-target requirements;
- critical failure action and LKG invalidation policy;
- trusted failsafe selection/validity policy;
- supported surface/content model versions and bounded capacity profile reference.

It is compared by complete value/fingerprint. A revision number alone is not sufficient.

### 4.1 Revision binding; no duplicate counter

Do not add `critical_policy_revision`, `policy_state_revision` or a second catalog revision.

- Surface membership, descriptor geometry/clip/order/visibility, owner/content reference, criticality, activation/fallback identity changes advance the existing `surface_catalog_revision`.
- Shell mode, required manifest, band/layout/accessibility/input/failure policy changes advance the existing `composition_policy_revision`.
- FocusScope changes advance its existing FocusScope revision.
- A surface activation/deactivation/content replacement advances `activation_revision` strictly within that exact VisualSurfaceRef generation.
- Owner generation changes only when the Shell owner itself is replaced.
- A semantic no-op changes no revision.
- A changed value without advancing its corresponding existing revision is rejected.
- Independent owner revisions are never numerically compared.

Where one atomic transaction changes both catalog membership/content and policy, both corresponding existing revisions advance once in the same publication. No partial snapshot is visible.

## 5. Required-surface manifest

The manifest is part of the canonical snapshot and declares which surfaces must be present, visible, geometrically valid, semantically available and input-reachable for the exact Shell mode/output mapping. It is not reconstructed from whichever surfaces happen to arrive.

Initial semantic defaults:

| Surface | Requirement | Minimum guarantee |
|---|---|---|
| SystemRail / SYSTEM_CHROME | ALWAYS_REQUIRED | Stable navigation/status semantics and a route to recovery |
| SystemTray | REQUIRED_WHEN_ACTIVE | Exact visible geometry/content/input binding while active |
| SystemRecovery / SYSTEM_RECOVERY | REQUIRED_WHEN_ACTIVE | Active recovery state must be current and critical |
| Security prompt / SYSTEM_SECURITY | REQUIRED_WHEN_ACTIVE | Every active security surface is critical; stale or app-owned substitutes forbidden |
| Other OS status/modal/overlay | Explicit per-mode manifest entry | Typed criticality, accessibility/input requirements and failure action |

A compact/reflowed SystemRail may satisfy the same semantic manifest entry only when Shell policy explicitly declares it equivalent. This table defines semantic defaults, not final geometry or numeric visual ranks.

Missing, duplicate, stale, malformed, hidden, clipped-to-empty, wrong-mapping, inaccessible or unauthorized required entries reject the complete catalog candidate. Capacity overflow rejects; never truncate.

## 6. Critical state is a projection, not another owner

The `ShellCriticalSurfaceSnapshot` is a typed projection/member of the exact same VisualSurfaceCatalogSnapshot. It contains no independently mutable catalog or policy revision.

It identifies:
- the exact parent catalog snapshot identity/fingerprint;
- the complete required manifest;
- each active critical VisualSurfaceRef/generation and activation_revision;
- exact content/failsafe model refs and resource bundle identity;
- exact failure action and mapping;
- current validity result.

The projection may be precomputed when the canonical catalog is published, but it cannot be updated independently. Its identity and fingerprint are covered by the parent snapshot.

## 7. InteractionScene projection boundary

The Shell catalog is the source for visual membership/order and the visual-to-target association. InteractionScene receives an immutable projection of the exact catalog transaction/revision/fingerprint and may add:

- input regions and clips;
- supported modalities;
- TARGET/BLOCK/PASSTHROUGH/NON_INTERACTIVE disposition;
- pointer capture eligibility and modality-specific scope;
- exact input target and authorized OS action reference.

It may not:
- add/remove/reorder visual surfaces;
- invent a visual band or stack_sequence;
- override Shell geometry, visibility or clipping;
- downgrade a critical surface's input-blocking/accessibility requirements;
- treat its own stack_order as visual z-order.

For a visual surface that is intentionally non-interactive, Shell explicitly marks it non-interactive in the catalog and InteractionScene projects that fact. A critical interactive surface is incomplete if its exact target/authorized action and input projection are absent.

The projection carries the same parent catalog identity/fingerprint. Any mismatch makes the input/render composition incompatible; do not independently repair ordering in InteractionScene.

## 8. Trusted failsafe lifecycle

A ShellFailsafeModel is referenced by the canonical Shell snapshot and binds exact Shell owner/generation, triggering surface/activation revision, catalog/policy revisions, DisplayMapping, bounded geometry/clip, minimal typed content, prevalidated resource bundle/hash/byte total, semantic description, authorized OS action target and validity/retirement conditions.

It must be independent of:
- application code or application-owned frame content;
- untrusted or dynamically scraped strings;
- network retrieval or mutable callbacks;
- unverified assets/fonts/glyphs;
- compositor callbacks into Shell/Recovery/Security providers.

The failsafe is a reserved critical resource class in the same aggregate CompositorResourceProfile and production ledger. It is not a second memory pool/ledger and cannot bypass resource limits.

Startup/lifecycle:
1. Shell authority validates the minimum required catalog and failsafe references before declaring the visual state ready.
2. If Shell authority is not yet available or fails validation, output state is OUTPUT_UNAVAILABLE; do not synthesize a trusted Shell identity in the compositor.
3. Critical activation invalidates any LKG whose catalog fingerprint does not contain the active current critical surface.
4. A trusted failsafe may be published only from the exact Shell snapshot and prevalidated resources.
5. On deactivation/replacement, old critical content is retired; it cannot be resurrected by restoring an earlier-looking policy.
6. If no valid failsafe exists, remain OUTPUT_UNAVAILABLE and report the reason. No physical blanking/scanout/GPU/DRM/KMS guarantee is claimed.

## 9. Mutation and publication transaction

The Shell owner publishes catalog, complete policy, required manifest, activation state and failsafe binding atomically.

- Mutation: exact same OwnerMutationGate → Shell local lock → validate complete candidate → publish immutable snapshot and corresponding existing revisions → release.
- Expensive fingerprint calculation, resource preparation and fallback asset validation occur before the short publication lock or in a prepared candidate; they must not call other owners while holding Shell lock.
- Compositor capture: Gate → Shell local lock only; no compositor lock is held while reading Shell.
- Rasterization, shaping, resource preparation and callbacks occur outside Gate and owner locks.
- Final publication: reacquire Gate, capture/revalidate exact current Shell snapshot; then briefly take compositor lock for exact candidate-token/LKG compare-publish.
- No Shell lock is held simultaneously with compositor lock.
- Shell never calls compositor; compositor never mutates Shell.

The accepted A2.6 long-Gate implementation remains unchanged and must not be silently wired to this new lifecycle.

## 10. Fail-closed and LKG semantics

Every candidate and LKG/output lease binds the exact catalog identity/fingerprint.

- Ordinary candidate failure may preserve LKG only if it still matches current Shell critical state and remains safe.
- Activation of a new security/recovery surface invalidates an LKG that lacks it.
- Deactivation, revocation, content replacement, mapping change or policy change invalidates an LKG that no longer matches.
- If current Shell authority cannot be captured/verified, no old output is labelled current/safe.
- If the failsafe is missing, stale, unauthorized or over budget, return OUTPUT_UNAVAILABLE.
- External OutputLeases remain charged until exact release even after the compositor releases its LKG lease.
- This is logical publication safety only; physical output suppression/completion is a separate W4.16/W8 gate.

## 11. Capacity and validation

The canonical catalog and manifest are finite and bounded by a target-specific profile. Existing limits in InteractionScene are input-side limits and cannot be repurposed as visual catalog limits without evidence.

A future source implementation must prove:
- bounded descriptor/manifest counts and canonical fingerprint input size;
- unique non-reused stack_sequence and exact catalog revision binding;
- immutable policy value ↔ existing revision binding;
- atomic catalog/manifest/critical/failsafe publication;
- projection consistency into InteractionScene without second ordering authority;
- no Shell→compositor reverse dependency/callback;
- failsafe resources included in aggregate output profile/ledger;
- critical activation invalidates unsafe LKG and never restores stale security/recovery content;
- no output publication when authority/failsafe/profile is unavailable.

No numeric capacity is invented here. If the target profile cannot prove a finite bound, publication is unavailable.

## 12. Maturity and exclusions

This contract is ACCEPTED at documentation-only API/authority freeze. It does not implement a Shell catalog producer, SystemRail/Tray/Recovery/Security surfaces, failsafe renderer, visual ordering runtime, InteractionScene projection adapter, compositor migration or physical output.

A3.3 remains normative for the shared visual model and cross-domain CompositionBundle. A3.12.5 remains normative for critical-surface/failsafe semantics. This document consolidates their Shell-owned API boundary and explicitly excludes a second catalog.

No Runtime/test allowlist, tests, py_compile, host measurement, VM, kernel, device, driver, display backend or hardware operation.
