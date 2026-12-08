# W4.15-A3.12.11 — Shell Visual Catalog API Source Readiness & Minimal Implementation Slice Review

**Disposition:** ACCEPTED — static source/API review; implementation readiness NOT READY.  
**Date:** 2026-12-08  
**Reviewed contract:** `docs/SHELL_VISUAL_CATALOG_AND_CRITICAL_MANIFEST_API_CONTRACT.md`  
**Normative references:** A3.3 cross-domain binding contract; Shell critical authority contract; InteractionScene owner architecture and adapter transaction scope; dependency-cycle minimal-cut policy.

## 1. Executive decision

The A3.12.10 single-authority contract is directionally compatible with existing WindowManager/Shell/InteractionScene code, but there is not yet a safe minimal Runtime implementation slice. The blocker is not merely a missing class. There is no production composition root that owns and injects one exact OwnerMutationGate into the Shell visual catalog, Shell composition, Presentation, WindowManager, DisplayMapping, InteractionScene and compositor owners; current integration is assembled by a test harness and direct test construction. Shell composition publication currently has no visual-catalog candidate/transaction parameter or atomic publication slot. A3.3's VisualSurfaceRef/VisualSurfaceDescriptor and VisualSurfaceCatalogSnapshot are normative documentation vocabulary only; no corresponding Python runtime types exist.

**Do not implement a standalone ShellVisualCatalogOwner yet.** Doing so now would create a detached catalog whose lifecycle, revision publication, freshness Gate and interaction projection are not atomically owned by the existing Shell transaction. Attaching it later would require a second integration transaction or mutable side channel—the exact split authority A3.12.10 forbids.

## 2. Source evidence

### F-01 — No runtime visual-catalog type family exists

**Evidence:** Repository-wide Python source search finds no `VisualSurfaceRef`, `VisualSurfaceDescriptor`, `VisualSurfaceCatalogSnapshot` or `ShellVisualPolicyValue` definitions. Existing `runtime/spatial_contracts.py` contains exact shared identities such as `AppInstanceRef`, `WindowRef`, `DisplayMappingRef`, `FocusScopeSnapshot`, `WindowProjection` and `ShellCompositionTransactionRef`, but not the A3.3 visual-surface identity family.

**Impact:** The new API cannot safely reuse an existing runtime identity type. Defining an owner before the neutral typed contracts would force it to invent parallel identity/revision types or accept untyped objects.

**Minimal cut:** First freeze the neutral runtime contract module and exact typed relationships to existing spatial refs. Keep it free of Shell/compositor/InteractionScene imports and callbacks. This is a prerequisite contract/API slice, not an owner implementation.

### F-02 — InteractionSurfaceCatalogSnapshot is already a separate input projection

**Evidence:** `runtime/interaction_scene.py` defines:
- `InteractionSurfaceDescriptor`: target, target owner generation/revision, bounds, input regions/clips, `SurfaceBand`, caller-supplied `stack_order`, modalities, disposition, visibility and capture policy.
- `InteractionSurfaceCatalogSnapshot`: Shell owner/generation, ShellCompositionTransactionRef, existing catalog/policy revisions, immutable descriptors and InteractionInputScope.
- `_build_candidate()`: verifies the catalog is bound to the exact Shell transaction and DisplayMapping, then derives the input scene.
- `InteractionSceneOwner.publish_scene()`: publishes the input-scene candidate under its own lock.

This model is intentionally input-centric. Its SurfaceBand and stack_order are not A3.3 visual-bands-v1 and Shell-issued uint64 stack_sequence. Its descriptor does not carry visual content/frame identity, system visual model, criticality, activation revision, required manifest, fallback or trusted failsafe.

**Impact:** Promoting InteractionSurfaceCatalogSnapshot into the canonical visual catalog would couple visual ownership to input owner policy and leave required visual/critical facts unrepresented. Adding visual fields directly to it would also make InteractionScene a second visual authority.

**Minimal cut:** Keep the two contracts separate. Define a typed projection adapter from the canonical Shell snapshot to InteractionScene's existing input descriptor model. The projection must copy visual geometry/order and add input-only data, with parent catalog identity/fingerprint. Do not change InteractionScene to author visual order.

### F-03 — Shell transaction cannot atomically publish the visual catalog yet

**Evidence:** `runtime/shell_composition.py` currently defines `ShellCompositionPolicySnapshot` and `ShellCompositionSnapshot`. The snapshot contains composition revision, latest ShellCompositionTransactionRef, display WindowProjection tuples and FocusScope. `ShellCompositionCoordinator.submit()` derives WindowProjection tuples and atomically publishes that Shell snapshot under its RLock. There is no visual catalog candidate, required manifest, critical state, failsafe binding, catalog fingerprint or immutable policy value in the transaction/publication path.

**Impact:** A detached catalog owner would have to publish before/after Shell composition, leaving a window where the Shell transaction and visual catalog refer to different generations/revisions. A mutable lookup or second transaction to join them would violate A3.12.10's one-snapshot rule.

**Minimal cut:** Extend the Shell transaction design so the complete visual catalog candidate is prepared against the exact same Shell transaction and committed in the same atomic Shell publication. This requires an explicit candidate builder/input and a single immutable Shell snapshot containing both WindowProjection and visual catalog projection. No independent catalog publication API.

### F-04 — No production composition root or exact shared Gate injection path

**Evidence:**
- Runtime contains `SpatialIntegrationHarness`, ShellCompositionCoordinator, InteractionSceneOwner, PresentationSupervisor and GraphApplicationSupervisor, but no production `MainspaceCompositionRoot`, system assembly/bootstrap owner or equivalent single composition boundary was found.
- `tests/test_spatial_integration_harness.py` constructs Policy, Workspace, DisplayMappingProvider, WindowManager, FocusPolicy, ShellCompositionCoordinator, GraphApplicationSupervisor, AppLifecycleAdapter and PresentationSupervisor directly, then injects them into SpatialIntegrationHarness.
- InteractionScene tests separately construct InteractionSceneOwner and InteractionSurfaceCatalogSnapshot directly.
- ShellCompositionCoordinator accepts an optional `freshness_gate=None`; the shown test assembly constructs it without a Gate. InteractionSceneOwner has no shared Gate injection parameter in its constructor/publication path.
- These are test/in-process assembly paths, not evidence of a production root.

**Impact:** There is no authoritative place to guarantee exact object identity for the Gate across all owners or to own startup/shutdown order. Creating the visual catalog owner in a test fixture would prove only a fixture, not a system lifecycle.

**Minimal cut:** Define one explicit in-process assembly/lifecycle owner before catalog implementation. It owns the shared Gate instance and constructs/injects owners in acyclic dependency order. It also owns startup readiness and reverse-order shutdown. Do not hide assembly in a global singleton or import the compositor from Shell.

### F-05 — Shell policy/catalog revision and publication still have known gaps

**Evidence:** Existing `ShellCompositionCoordinator.update_policy()` prevents owner identity changes, revision regressions and FocusScope value changes without a FocusScope revision advance. It does not enforce that changed surface_catalog_revision/composition_policy_revision values advance exactly when their corresponding values change. `ShellCompositionSnapshot` also omits the complete policy value. This corroborates A3.12.9 F-02.

**Impact:** Even after adding typed visual descriptors, the consumer cannot validate all output-relevant Shell policy facts from one immutable snapshot.

**Minimal cut:** Use A3.12.10's existing revision domains and complete immutable policy value. Add value-to-revision binding and include the exact policy value/fingerprint in the same Shell snapshot. No duplicate counter.

### F-06 — Owner lifecycle and critical failsafe readiness are absent

**Evidence:** ShellCompositionCoordinator has no close/revoke/drain lifecycle for a visual-catalog authority; InteractionSceneOwner has its own shutdown state but no parent Shell catalog lifecycle binding. The Shell snapshot has no required manifest or trusted failsafe model. A3.12.5 contract requirements therefore cannot be satisfied by the current source path.

**Impact:** The system cannot establish OUTPUT_UNAVAILABLE/readiness semantics or prove that critical activation, revocation and shutdown invalidate stale LKG safely.

**Minimal cut:** The Shell assembly owner controls catalog activation/revocation and shutdown. Catalog publication remains unavailable until the required manifest and trusted failsafe references validate. Failsafe is a member of the same immutable Shell snapshot and same aggregate resource ledger, not a second owner.

## 3. Six-dimensional dependency-cycle review

| Dimension | Current risk | Required cut |
|---|---|---|
| Import/module | InteractionScene imports Shell snapshot; adding visual types inside InteractionScene risks reverse ownership | Neutral spatial visual contracts; Shell owns catalog; InteractionScene imports only projection contracts |
| Call/control flow | No root coordinates Shell transaction and visual catalog | Root prepares candidate; Shell commits atomically; no compositor callbacks |
| Data/identity/revision | Runtime visual identities absent; Interaction catalog has different identity/order semantics | One neutral typed identity family and existing Shell revision domains |
| Lifecycle/init/shutdown | No production root or shared Gate injection; no visual catalog lifecycle | Explicit assembly/lifecycle owner and exact Gate injection |
| Resource/lease/lock/retirement | Failsafe not represented in Shell; no complete ledger | Same immutable snapshot + same future ledger; short owner locks |
| Security/authority/capability | No trusted Shell failsafe in Runtime path | Typed Shell authority; fail closed until valid manifest/failsafe |

The root cause is the missing integration/authority boundary, not a missing helper class. The smallest safe cut is therefore **neutral contracts → explicit assembly/lifecycle owner → atomic Shell transaction integration → InteractionScene projection**. Do not build the owner first and patch the root later.

## 4. Proposed future implementation slices (not yet authorized)

1. **A3.12.12 — Neutral visual contract/API and assembly lifecycle design (docs-only):** freeze module dependency direction, typed ref/descriptor/snapshot schemas, root ownership, Gate injection, startup/shutdown and atomic Shell transaction boundary. Include constructor/API sketches and an explicit import graph.
2. **A3.12.13 — Runtime neutral spatial visual contracts:** only after A3.12.12 READY; likely one new neutral contracts module and focused schema tests. No owner.
3. **A3.12.14 — Minimal in-process assembly/lifecycle owner:** only after exact Gate and existing owner APIs can be injected without widening hardware/backend scope. Explicit source/test allowlist.
4. **A3.12.15 — Shell atomic visual catalog integration:** only after the previous two are accepted; Shell transaction and catalog publish as one immutable snapshot.
5. **A3.12.16 — InteractionScene projection adapter:** only after canonical Shell catalog exists; preserve input owner boundaries.

These are sequencing candidates, not a blanket implementation authorization. Each source slice needs a separate readiness review and exact allowlist. No broad tests.

## 5. Validation and exclusions

- Static source/API review only.
- No Runtime/test files modified.
- No tests, py_compile, E0 measurement, host stress, VM, kernel, device, driver, display backend or hardware operation.
- Existing uncommitted worktree changes were preserved; no commit/push/history rewrite.
- `git diff --check`: PASS.
- Master plan contains exactly one NEXT.

## 6. Next

**W4.15-A3.12.12 — Neutral Visual Contract & Assembly Lifecycle Dependency Design (documentation-only).** Freeze exact neutral type schema, module/import graph, one composition-root owner, exact shared Gate injection, Shell atomic transaction candidate/publication boundary, InteractionScene projection adapter, and startup/shutdown/failsafe lifecycle. It must prove the root does not become a second visual authority and that Shell/InteractionScene/compositor remain acyclic. No Runtime/test allowlist.
