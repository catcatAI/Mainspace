# W4.15-A3.12.12 — Neutral Visual Contract & Assembly Lifecycle Dependency Design

**Disposition:** ACCEPTED — documentation-only architecture/API design. Runtime implementation NOT READY.  
**Date:** 2026-12-08  
**Design:** `docs/W4_15_SHELL_VISUAL_CONTRACT_AND_ASSEMBLY_LIFECYCLE_DESIGN.md`

## 1. Decisions

1. The missing prerequisite is one assembly/lifecycle boundary, not another owner.
2. A future MainspaceRuntimeAssembly owns wiring, exact shared OwnerMutationGate creation/injection, startup readiness, drain and reverse-order shutdown only. It does not own visual catalog/app/resource data.
3. Add one neutral `runtime/visual_surface_contracts.py` contract family; it reuses existing spatial identity types and imports no mutable owner.
4. ShellCompositionCoordinator remains the only visual catalog writer.
5. Use PreparedVisualCatalogCandidate and committed VisualSurfaceCatalogSnapshot as separate values. The candidate binds the existing ShellCompositionTransactionRef; the committed snapshot binds the accepted Shell composition revision. Do not feed the catalog fingerprint back into ShellCompositionTransactionRef, which would create a data/identity cycle.
6. ShellCompositionSnapshot becomes the only atomic publication point for WindowProjection + complete policy + visual catalog + required manifest + critical/failsafe projections.
7. InteractionScene remains input/hit-test owner. A pure adapter derives its existing InteractionSurfaceCatalogSnapshot from the exact committed Shell visual snapshot; it cannot invent visual membership/order.
8. One exact OwnerMutationGate object is injected into every current-state owner. Gate is not nested; Gate → one owner lock; no locks during callbacks/rasterization.
9. Persistence is a separate checkpoint owner. Assembly only exposes startup/periodic/critical/clean-shutdown lifecycle seams. Autosave interval remains 30-minute default, configurable 10–60 minutes under the existing autosave policy.

## 2. Cycle cuts

- Fingerprint cycle: Shell transaction ref remains source-transaction identity; catalog fingerprint remains separate; final Shell snapshot/CompositionBundle binds both.
- Owner/root cycle: owners never import/call assembly; assembly constructs/injects only.
- Visual/input authority cycle: Shell owns visual catalog; InteractionScene consumes a pure projection.
- Resource/lifecycle cycle: failsafe belongs to Shell snapshot and the same future resource ledger; assembly does not own buffers.
- Gate nesting cycle: orchestration invokes one owner transaction at a time; no nested Gate-taking APIs.

## 3. Why no Runtime implementation yet

The existing source does not yet expose the neutral visual runtime types, a production assembly root, exact Gate injection into all participating owners, or atomic Shell transaction/catalog publication. A3.12.11 found these are coupled prerequisites. Implementing only a catalog owner now would create detached mutable state and later require a second publication transaction.

## 4. Validation

- Documentation-only; no Runtime/test changes.
- No tests, py_compile, E0 measurement, host stress, VM/kernel/device/driver/display/hardware.
- `git diff --check`: PASS.
- Master plan exactly one NEXT.
- Existing uncommitted work preserved; no commit/push/history rewrite.

## 5. Next

**W4.15-A3.12.13 — Neutral Visual Runtime Contract API Static Readiness Review.** Review exact Python type schemas and import DAG for `runtime/visual_surface_contracts.py`, map each field to existing A3.3 contracts and `runtime.spatial_contracts`, validate bounded sizes/canonical fingerprint rules, and freeze a one-module plus focused-test allowlist only if READY. No owner, assembly, Shell or InteractionScene implementation in this slice.
