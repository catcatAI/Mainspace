# Shell Critical-Surface Authority & Trusted Failsafe Contract

**Contract:** shell-critical-surface-authority/1  
**Work package:** W4.15-A3.12.5  
**Status:** ACCEPTED — documentation-only design; Runtime implementation NOT READY  
**Date:** 2026-12-08  
**Normative parent:** docs/COMPOSITOR_CROSS_DOMAIN_BINDING_CONTRACT.md §§13–14, 16, 18–19  
**Related:** docs/SHELL_COMPOSITION_ARCHITECTURE.md, docs/SPATIAL_COMPONENT_CONTRACTS.md, docs/SPATIAL_CANONICAL_OWNER_MATRIX.md, docs/SYSTEM_RESOURCE_PRIORITY_AND_PRESENTATION_CONTINUITY.md

## 1. Purpose and decision

Define the minimum trusted Shell authority a future compositor/output publisher must consume before publishing or continuing to expose OS-owned system, recovery or security surfaces.

A3.5 source review established that the repository has no canonical Shell VisualSurfaceCatalogSnapshot producer, no SystemRail/SystemTray/SystemRecovery/security Runtime surface producers, no required-surface manifest and no trusted failsafe owner. InteractionSurfaceCatalogSnapshot is an input/hit-test projection, not visual authority. PresentationSupervisor's generic status/fallback records are not trusted Shell visual models.

**Canonical ownership:** OS Shell composition remains the sole owner of visual surface membership, geometry, visibility, clipping, band, total order, required-surface manifest, criticality and Shell-owned fallback content. CriticalSurfaceSnapshot is a typed projection/member of the same Shell-owned VisualSurfaceCatalogSnapshot. It is not a second catalog, owner or revision authority.

The compositor is a consumer. It must not infer criticality from strings, app status, PresentationMode, fallback presence, application_id or caller-supplied booleans.

## 2. Existing normative vocabulary

Reuse A3.3 without renaming or duplication:
- VisualSurfaceRef and VisualSurfaceDescriptor;
- visual-bands-v1 and Shell-issued unique non-reused uint64 stack_sequence;
- exact Shell owner/generation, catalog revision, composition transaction/revision;
- exact DisplayMappingRef/provider generation/revision;
- criticality: OPTIONAL, REQUIRED_WHEN_ACTIVE, ALWAYS_REQUIRED;
- failure actions: REJECT_CANDIDATE, INVALIDATE_OUTPUT, SHELL_FAILSAFE;
- immutable system visual model, resource bundle and CompositionBundle identity;
- shared OwnerMutationGate protocol.

The A3.3 visual-band ranks remain normative. Input SurfaceBand and caller-provided stack_order are not substitutes.

## 3. Single Shell authority and immutable snapshot

The Shell composition/system-surface owner is the sole writer for visual membership/identity, activation/visibility, geometry/clip/mapping/order, current visual policy, required-surface manifest, criticality/failure action and safe fallback model identity/provenance.

The immutable ShellCriticalSurfaceSnapshot is part of the same VisualSurfaceCatalogSnapshot transaction and binds:
- exact Shell owner identity/generation;
- exact ShellCompositionTransactionRef and composition_revision;
- exact VisualSurfaceCatalogSnapshot identity, catalog revision and fingerprint;
- complete current immutable Shell visual policy value, not merely its revision;
- existing composition_policy_revision, surface_catalog_revision and FocusScope owner/generation/revision;
- exact DisplayMappingRef/provider generation/revision for each output target;
- complete required-surface manifest for current Shell mode;
- active/inactive system surface entries, typed criticality and failure action;
- exact content model, safe fallback model, semantic source and interaction target refs;
- canonical fingerprint covering manifest and entries.

The complete policy value includes Shell mode, required-surface membership, layout/visibility policy, accessibility/input reachability requirements, critical failure behavior and safe-fallback policy/reference. A revision number alone is insufficient.

### 3.1 Revision discipline

Do not add critical_policy_revision or policy_state_revision.

- Membership, geometry, clip, order, visibility, criticality, system content/fallback identity or activation changes advance existing surface_catalog_revision.
- Shell mode, required-surface set or output-relevant policy changes advance existing composition_policy_revision.
- Each surface activation state has an owner-issued activation_revision, strictly increasing within that exact VisualSurfaceRef generation.
- Owner generation changes only on actual Shell owner replacement.
- Exact immutable policy value is compared; existing revision binds the update.
- Semantic no-op changes no revision. Changed policy without corresponding revision advance is rejected. No counter wraps/reuses.

## 4. Required-surface manifest

The manifest is authored by Shell for the exact current Shell mode and DisplayMapping. It states which surfaces must be present, visible, geometrically valid, accessible and input-reachable. It is included in the catalog fingerprint, not reconstructed from whichever surfaces happen to arrive.

Initial semantic mapping:

| Surface | Required presence | Critical behavior |
|---|---|---|
| SystemRail / SYSTEM_CHROME | ALWAYS_REQUIRED; compact/reflowed form may satisfy same semantic entry | Preserve navigation/status and stable recovery route |
| SystemTray | REQUIRED_WHEN_ACTIVE | Exact identity, geometry, content and interaction target while open |
| SystemRecovery / SYSTEM_RECOVERY | REQUIRED_WHEN_ACTIVE | Active recovery is critical; missing/stale content invalidates unsafe output |
| Security prompt / SYSTEM_SECURITY | REQUIRED_WHEN_ACTIVE | Every active security surface is critical; never show stale/app-owned/obsolete security image as current |
| Other OS modal/status | Per exact Shell mode manifest | Explicit criticality and failure action |

This defines initial policy intent, not numeric rank or geometry. Canonical catalog remains responsible for actual registered kind/band/sequence and layout. Changes require versioned policy/catalog update and review.

## 5. System visual model

Every system entry binds stable VisualSurfaceRef/generation; Shell owner/generation/catalog revision; DisplayMapping; registered kind/band/stack_sequence; immutable bounds/clip/visibility/parent; typed content model identity/generation/revision; criticality/activation revision/failure action; Shell-owned fallback model; semantic source/accessibility requirement; interaction target/input policy; provenance and exact resource bundle identity.

Content is typed primitives, text/resource references, localization keys/arguments and semantic bindings. Do not scrape mutable status strings or accept app-provided pixels, text, geometry, action targets, criticality or fallback content. User/app-derived dynamic content requires the independent Privacy/Consent authority.

Missing, malformed, stale, hidden, clipped-to-empty, wrong-mapping or unauthorized required entries reject the catalog candidate. Capacity overflow rejects; no truncation.

## 6. Trusted failsafe

A ShellFailsafeModel is separately versioned and bound to exact Shell owner/generation, triggering surface/activation revision, catalog/policy revisions, DisplayMapping, bounded geometry/clip, minimal typed content, prevalidated resource bundle/hash/byte totals, semantic description, authorized OS interaction target and validity/retirement conditions.

It must not depend on app code, app command bounds, untrusted strings, network retrieval, mutable callbacks or unverified dynamic assets. Resources must already be available and validated for the recovery path. If unavailable, the failsafe is unavailable; this contract does not assume an unimplemented ROM asset/font pack.

A Shell failsafe is not an ordinary app frame and cannot be inserted into an APP band. It uses a separately validated bounded minimal publication path. The normal compositor consumes immutable failsafe data; it does not call Shell/Recovery/Security/Asset/Accessibility providers during rasterization.

If no valid Shell failsafe or minimal path exists, transition logical output to OUTPUT_UNAVAILABLE, do not re-advertise an unsafe LKG, and report the reason. This does not claim physical monitor blanking, scanout suppression or GPU/DRM/KMS recovery.

If Shell authority itself is unavailable/corrupt/untrusted, compositor cannot manufacture authority. Report OUTPUT_UNAVAILABLE and defer to a separately implemented platform/boot failsafe.

## 7. Critical output validity and LKG

Every candidate and LKG/output lease binds the exact ShellCriticalSurfaceSnapshot identity/fingerprint.

- Ordinary noncritical candidate failure preserves LKG only if it still matches current Shell critical state and remains safe.
- If newly active security/recovery surface is absent from LKG, LKG becomes logically unsafe immediately; suppress/invalidate it and request Shell failsafe.
- Deactivation, revocation, content replacement, mapping change or policy change that makes a published critical surface inconsistent also invalidates LKG. Old security/recovery content is never resurrected.
- If current Shell snapshot cannot be captured/verified, no output is labelled current/safe; previous LKG is unavailable until current snapshot/failsafe validates.
- Stale candidate never replaces current LKG; stale LKG never becomes valid because Shell returns to an earlier-looking mode.
- Invalidation releases compositor's LKG lease exactly once. External OutputLeases remain charged until their own release.

The output owner revalidates Shell authority before returning output as current and before backend submission. Physical suppression/completion remains a separate W4.16/W8 gate; no physical guarantee is inferred.

## 8. Capture, revalidation and lock protocol

The composition root injects the exact same OwnerMutationGate into Shell authority and compositor/output owner.

- Shell mutation uses Gate → Shell local lock and atomically publishes immutable catalog/manifest/policy and existing revisions.
- Compositor captures ShellCriticalSurfaceSnapshot under Gate and Shell local lock only; it does not hold compositor lock while reading Shell.
- Hashing, resource preparation, fallback rendering and normal rasterization occur outside Gate and all owner locks.
- Before candidate/failsafe publication, compositor reacquires Gate, re-captures Shell snapshot and compares exact owner/generation/catalog/policy/mapping/manifest identity and fingerprint.
- It then takes only compositor local lock for exact candidate-token/LKG compare-and-publish. No Shell lock is held simultaneously with compositor lock.
- Gate → one owner-local lock at a time. No reverse import, callback, I/O, wait, hash, asset decode, shaping or rasterization under Gate.
- Shell never calls compositor; compositor never mutates Shell state. Composition root wires owners but does not become canonical data owner.

A2.6 long-Gate implementation remains unchanged and must not be silently wired to this lifecycle authority.

## 9. Input, accessibility, privacy and resources

Pixels alone do not make a critical surface usable.

- Input reachability binds same VisualSurfaceRef/generation, catalog revision, DisplayMapping, exact InteractionScene projection and authorized OS action target. InputRouter owns normalized input/fencing; compositor does not execute actions.
- Recovery/security actions route to canonical providers through capability checks; no app target/callback.
- Accessibility semantics bind the same CompositionBundle and surface identity. Critical surfaces require labels, descriptions, action names and non-color cues; missing semantic support makes critical presentation incomplete unless an approved equivalent accessibility path exists.
- Dynamic/user-derived semantics require current Privacy/Consent decision; a CompositionBundle is not a privacy grant.
- Failsafe resources count in aggregate compositor profile and OutputLease accounting; failsafe cannot bypass caps.

## 10. Failure matrix

| Condition | Required result |
|---|---|
| Missing/duplicate/unknown required surface | Reject complete catalog candidate |
| Unknown band/kind or app assigned OS band | Reject catalog |
| Stale Shell owner/catalog/policy/mapping | STALE; no publication |
| Active security/recovery absent from candidate | Invalidate unsafe LKG; exact Shell failsafe or OUTPUT_UNAVAILABLE |
| Security/recovery model stale/unauthorized | Reject; never show as current |
| Failsafe missing/stale/resource unavailable | OUTPUT_UNAVAILABLE; no stale LKG restoration |
| Critical accessibility/input projection missing | Critical candidate incomplete |
| Privacy/consent absent/revoked for dynamic content | Deny disclosure/action; apply independent redaction policy |
| Aggregate profile absent/over budget | Reject/backpressure; no guessed cap |
| Shell authority itself unavailable | OUTPUT_UNAVAILABLE; no compositor-manufactured authority |
| Backend completion/fence unavailable | Retain leases; do not claim presented/physically visible |

## 11. Future falsifiable tests

Require tests for required manifest per Shell mode; SystemRail reachability; Tray active lifecycle; Recovery/Security activation revisions; duplicate/unknown identity/band/order/mapping/content; stale owner/catalog/policy/mapping; exact immutable policy value and semantic no-op; critical LKG invalidation and no stale resurrection; failsafe exact bindings and unavailable behavior; app impersonation rejection; input/accessibility mapping; privacy revocation; exact-once lease retirement; lock order/callback absence; six-dimensional acyclic dependencies.

No tests are run or authorized by this design stage.

## 12. Dependency and maturity

A3.3 §§13–14 remain normative for visual order, criticality and fail-closed rules. This document adds the authority snapshot/consumer boundary; it does not replace A3.3.

A3.5 remains correct: canonical visual catalog producer and system surface Runtime models are NOT PRESENT. A3.12.4 remains ACCEPTED static review / implementation NOT READY. A3.12.5 is documentation-only. No Runtime/test allowlist, physical blanking claim, host observation, VM/kernel/device/driver/hardware operation.

Before short-Gate readiness can be reconsidered, the independent measured aggregate compositor resource-profile lane must also close.

