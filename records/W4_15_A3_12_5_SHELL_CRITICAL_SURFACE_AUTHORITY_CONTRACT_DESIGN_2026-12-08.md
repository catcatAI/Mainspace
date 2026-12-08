# W4.15-A3.12.5 — Trusted Shell Critical-Surface Authority and Failsafe Contract Design

- **Status:** ACCEPTED — documentation-only contract design; Runtime implementation NOT READY.
- **Date:** 2026-12-08.
- **Scope:** Minimum Shell-owned critical-surface authority, exact freshness binding, safe fallback and fail-closed consumer protocol required by corrected short-Gate compositor transaction.
- **References read/applied:** R-GOV-001; R-UX-002 Spatial Desktop; R-UX-005 InteractionScene/Input; R-UX-006 Presentation/Accessibility. R-APP-001 not triggered.
- **Boundary:** No Runtime/test allowlist, source/test changes, tests/py_compile, host observation, storage/device/display/backend/VM/kernel/driver/hardware operations.

## 1. Source evidence reviewed

docs/COMPOSITOR_CROSS_DOMAIN_BINDING_CONTRACT.md §§13–14, 16, 18–19; docs/COMPOSITOR_SHORT_GATE_TRANSACTION_CONTRACT.md; docs/SHELL_COMPOSITION_ARCHITECTURE.md; docs/SPATIAL_COMPONENT_CONTRACTS.md; docs/SPATIAL_CANONICAL_OWNER_MATRIX.md; docs/SPATIAL_COMPOSITION_COORDINATE_AND_OWNERSHIP_CONTRACT.md; docs/SYSTEM_RESOURCE_PRIORITY_AND_PRESENTATION_CONTINUITY.md; docs/OWNER_MUTATION_GATE_PROTOCOL.md; records/W4_15_A3_5_SHELL_VISUAL_CATALOG_SYSTEM_VISUAL_AUTHORITY_STATIC_SCOPE_REVIEW_2026-12-08.md.

## 2. Decision

Added docs/SHELL_CRITICAL_SURFACE_AUTHORITY_CONTRACT.md.

The contract does not create a second Shell catalog, critical-policy owner or duplicate revision counter. Shell composition remains the sole owner of visual surface membership, geometry, visibility, order, required-surface manifest, criticality and Shell-owned fallback content. CriticalSurfaceSnapshot is part of the same immutable VisualSurfaceCatalogSnapshot and fingerprint.

It specifies exact Shell owner/generation, composition transaction, catalog/policy revisions, full immutable current policy, DisplayMapping and required manifest; visual-bands-v1/order; SystemRail/Tray/Recovery/Security policy; typed system content and fallback identity; critical LKG invalidation and OUTPUT_UNAVAILABLE; separately validated bounded failsafe path without physical blanking claims; exact input/accessibility/privacy binding; Gate/lock/revalidation protocol; future falsifiable tests.

## 3. Root cause and minimal cut

A3.5 established ShellCompositionSnapshot only contains WindowProjection/focus data; InteractionSurfaceCatalogSnapshot is input-only and test-produced; system surface models/critical manifest are absent; generic Presentation status/fallback records do not establish Shell authority; fallback geometry is derived from app command bounds.

Minimal cut: extend the single Shell-owned visual catalog transaction with the immutable required-surface manifest and critical policy value, then expose a read-only exact snapshot to compositor consumers. Do not create a parallel CriticalSurfaceRegistry, duplicate critical_policy_revision, compositor-owned system surfaces or reverse callbacks.

Output consumer captures/revalidates exact snapshot under shared neutral Gate, computes outside locks, and publishes only against exact current Shell snapshot. A critical transition that makes LKG unsafe invalidates it; if failsafe cannot validate, output is logically unavailable. No physical monitor/scanout/blanking guarantee is claimed.

## 4. Blocker disposition

| Item | Result |
|---|---|
| Canonical Shell visual catalog producer | Still absent; A3.5 remains NOT PRESENT |
| Typed SystemRail/Tray/Recovery/Security producers | Still absent |
| Full immutable current Shell policy value | Required; current ShellCompositionPolicySnapshot is insufficient as implemented |
| Critical manifest and activation revisions | Contract defined; not implemented |
| Trusted Shell failsafe | Contract defined; no Runtime path |
| Physical output invalidation/blanking | Not claimed; W4.16/W8 backend gate remains |
| Aggregate compositor resource profile | Independent blocker; not addressed here |

## 5. Next step

**Sole next candidate: W4.15-A3.12.6 — Aggregate Compositor Resource Profile Source Inventory & Measurement Plan (PROPOSED; documentation-only/static research; pending separate authorization).**

Inventory every simultaneously live allocation/lease in corrected short-Gate transaction; distinguish per-render/per-frame limits from aggregate lifetime accounting; identify statically derivable sizes/concurrency bounds versus those requiring a measured target platform profile. Define measurement method/evidence without observing daily host, guessing caps or changing Runtime/tests.

After A3.12.6, corrected readiness review must verify both Shell authority and aggregate resource profile before any implementation proposal.

## 6. Validation boundary

Documentation-only. No tests/py_compile or Runtime/test edits. No host metrics, physical storage, swap, VM, kernel, display, GPU, driver, device or hardware operations. No commit/push/reset/rebase/checkout/clean/history rewrite.

