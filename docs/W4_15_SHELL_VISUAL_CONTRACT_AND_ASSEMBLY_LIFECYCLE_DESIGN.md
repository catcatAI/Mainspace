# W4.15 — Neutral Visual Contract & Assembly Lifecycle Dependency Design

**Work package:** W4.15-A3.12.12  
**Status:** ACCEPTED — documentation-only dependency/API design; Runtime implementation NOT READY  
**Date:** 2026-12-08  
**Parents:** A3.3 Cross-Domain Binding Contract; A3.12.5 Shell Critical Surface Authority; A3.12.10 Shell Visual Catalog API Contract; A3.12.11 Source Readiness Review; OwnerMutationGate protocol; Dependency Cycle Minimal Cut Policy.

## 1. Architecture decision

The missing element is a single **assembly/lifecycle boundary**, not another owner and not a second compositor coordinator.

Define one future in-process `MainspaceRuntimeAssembly` (name is provisional) whose responsibilities are limited to:
- create one exact OwnerMutationGate instance;
- construct and inject that same instance into every participating mutable owner;
- establish dependencies in an acyclic order;
- own startup readiness, orderly drain and reverse-order shutdown;
- expose typed owner handles to the application/system entry point;
- coordinate calls between owners without owning their canonical data.

The assembly is wiring/lifecycle authority only. It is not a visual catalog, Shell, App lifecycle owner, compositor, policy owner or resource ledger. It cannot invent revisions, surface order, failsafe content, app identity or current-state claims.

Canonical authority remains:
- GraphApplicationSupervisor: AppInstanceRef and app lifecycle;
- WindowManager: WindowRef/window state;
- DisplayMappingProvider: DisplayMappingRef and coordinate mapping;
- ShellCompositionCoordinator: Shell visual membership/order/policy/required manifest/critical/failsafe catalog publication;
- PresentationSupervisor: accepted app/system frame state;
- InteractionSceneOwner: input/hit-test scene and capture/fence state;
- SoftwareCompositor: immutable composition consumption and software output;
- future single CompositorResourceLedger: allocation/lease/retirement accounting.

No owner imports or calls the assembly. No owner calls the compositor while publishing source state.

## 2. Neutral runtime contract module and import graph

### 2.1 One neutral visual contract module

Proposed module: `runtime/visual_surface_contracts.py`.

It may import:
- standard-library immutable/value utilities only;
- shared identity/geometry types from `runtime.spatial_contracts`;
- no mutable owner, Shell coordinator, InteractionScene owner, compositor, rasterizer, Presentation supervisor, resource ledger or assembly module.

It defines the A3.3 vocabulary exactly once:
- VisualSurfaceRef;
- VisualSurfaceDescriptor;
- VisualSurfaceCatalogSnapshot;
- ShellVisualPolicyValue;
- ShellRequiredSurfaceManifest;
- ShellCriticalSurfaceSnapshot (a projection/member, not a separate owner);
- ShellFailsafeModelRef/descriptor;
- typed enums for kind, owner domain, band, criticality, visibility, failure action and content reference kind;
- prepared-candidate and committed-snapshot forms where commit-time Shell composition revision is not yet known.

It reuses `AppInstanceRef`, `WindowRef`, `DisplayMappingRef`, `LogicalRect`, `ShellCompositionTransactionRef` and FocusScope owner stamps from `runtime.spatial_contracts`. It must not redefine or alias these identities.

The contract module contains no provider callbacks and no filesystem, CAS, network, display or device operations. Content and failsafe are immutable references with exact owner/generation/revision/hash/size/provenance, not mutable paths or callback objects.

### 2.2 Import DAG

The allowed direction is:

```text
runtime.spatial_contracts
        ↑
runtime.visual_surface_contracts
        ↑                         ↑
runtime.shell_composition         runtime.interaction_scene_projection
        ↑                         ↑
runtime.spatial_integration_harness / future application orchestration
        ↑
runtime.mainspace_assembly
        ↓
(owner construction and dependency injection only)

runtime.software_compositor
    ├── consumes Shell/Composition immutable snapshots
    └── consumes visual_surface_contracts

runtime.interaction_scene
    ├── consumes Shell transaction snapshot
    └── consumes InteractionSurfaceCatalogSnapshot (input-only)
```

More precisely:
- `visual_surface_contracts` imports shared identity contracts, never Shell.
- `shell_composition` imports neutral visual contracts and remains the canonical visual writer.
- `interaction_scene_projection` imports neutral visual contracts plus InteractionScene input contracts and converts one exact Shell snapshot to an input projection. It does not mutate Shell or InteractionScene policy.
- `interaction_scene` must not import the assembly or compositor.
- `software_compositor` consumes committed immutable Shell visual snapshots; Shell does not import compositor types.
- `mainspace_assembly` is a leaf wiring module importing owner constructors. No owner imports it.
- `SpatialIntegrationHarness` remains a test/integration harness, not the production assembly root.

The graph must be checked mechanically for cycles before Runtime integration.

## 3. Prepared candidate vs committed snapshot: remove transaction cycle

A ShellCompositionTransactionRef already identifies the WindowManager/DisplayMapping/Shell source transaction and existing Shell catalog/policy revisions. A visual catalog must bind to that exact transaction, but its complete fingerprint cannot be inserted back into the transaction fingerprint if the visual catalog itself contains the transaction ref.

That would create a data/identity cycle:

`transaction fingerprint → visual catalog fingerprint → transaction ref → transaction fingerprint`.

**Minimal cut:** keep the existing ShellCompositionTransactionRef as the upstream source-transaction identity. The visual catalog candidate binds to it and has its own canonical fingerprint. The committed ShellCompositionSnapshot binds both identities. Do not put the visual catalog fingerprint back into ShellCompositionTransactionRef.

Use two values:

1. `PreparedVisualCatalogCandidate`: immutable, fully validated descriptor/policy/manifest/critical/failsafe data, exact ShellCompositionTransactionRef, exact DisplayMapping refs and source owner stamps, catalog/policy revisions, canonical content fingerprint; no accepted Shell composition revision yet.
2. `VisualSurfaceCatalogSnapshot`: committed immutable form created only at Shell's linearization point; binds the prepared candidate fingerprint plus the assigned Shell composition revision and exact committed Shell transaction.

This avoids predicting/reusing a commit revision and avoids a second catalog publication.

## 4. One atomic Shell transaction

Future Shell API shape (conceptual, not yet a Python signature):

```text
prepare_visual_candidate(
    shell_policy_value,
    window_manager_snapshot,
    display_mapping_snapshot,
    system_surface_inputs,
    app_surface_inputs,
    critical_manifest,
    failsafe_refs
) -> PreparedVisualCatalogCandidate

make_transaction_ref(...existing source transaction inputs...)
    -> ShellCompositionTransactionRef

commit_composition(
    exact transaction ref,
    exact WindowManager snapshot,
    exact DisplayMapping snapshot,
    exact prepared visual candidate
) -> ShellCompositionAck
```

The assembly/orchestration layer prepares inputs; Shell validates that all exact identities and revisions agree. Shell alone commits.

At commit:
1. acquire the shared Gate through the existing short mutation path;
2. take the Shell local lock;
3. revalidate owner identity/generation, source revisions, current policy-to-revision binding, candidate transaction ref, mapping identity and expected catalog/policy revisions;
4. allocate the next Shell composition revision and convert the prepared candidate into its committed snapshot;
5. construct one immutable ShellCompositionSnapshot containing:
   - existing ShellCompositionTransactionRef;
   - existing display WindowProjection tuple;
   - complete current ShellVisualPolicyValue;
   - committed VisualSurfaceCatalogSnapshot;
   - required manifest and critical/failsafe projections (all bound to that catalog);
   - FocusScope snapshot and existing source stamps;
6. atomically replace the single Shell snapshot pointer and update high-water marks/receipts;
7. release Shell lock, then Gate.

There is no separately observable visual catalog commit. A rejected candidate changes none of the published Shell state or revisions.

Fingerprint calculation, content preparation, failsafe validation, asset/font preparation and external callbacks occur before the short Shell lock. They cannot call other owners while holding the Shell lock.

The Shell source transaction fingerprint remains independent of the visual-catalog fingerprint to avoid §3's cycle. The complete Shell snapshot/final CompositionBundle fingerprint includes both.

## 5. OwnerMutationGate: one exact instance

The assembly creates exactly one Gate. It passes the same object by identity to all owners whose mutations participate in the current-state claim:
- GraphApplicationSupervisor/App frame publication authority;
- WindowManager;
- DisplayMappingProvider;
- ShellCompositionCoordinator;
- PresentationSupervisor;
- InteractionSceneOwner;
- semantic/privacy authorities when they join the current CompositionBundle;
- compositor final publication/OutputLease retirement coordinator.

No owner constructs its own replacement Gate. No owner may silently run ungated while the assembly claims a coherent current snapshot.

Constructor/API migration must be explicit and testable:
- accept a narrow `OwnerMutationGateProtocol`/neutral mutation interface;
- preserve current lock order: Gate → one owner-local lock;
- never hold two owner locks at once;
- never call owner APIs/callbacks while holding another owner lock;
- do not hold Gate during rasterization, decoding, shaping, provider callbacks or user code;
- mandatory revocation/close intents use the Gate mandatory lane; ordinary updates use bounded ordinary admission;
- no owner can mark the assembly ready until its exact Gate identity is verified.

The current Gate's `hold()` protocol is non-reentrant and cooperative-deadline based. Root orchestration must not nest Gate-taking owner methods. Either the assembly invokes one serialized owner transaction at a time or a deliberately designed internal `*_under_gate` API is used; do not add a reentrant Gate workaround.

## 6. Assembly startup/readiness state machine

The assembly is not a second owner of visual or app state. It owns only wiring and aggregate lifecycle state:

`NEW → CONSTRUCTING → VALIDATING → READY → DRAINING → CLOSED`

Failure before READY yields `FAILED` and no normal application admission.

Startup order:
1. create the shared Gate and immutable target-independent runtime configuration;
2. construct low-level identity providers (Policy, Workspace, DisplayMapping);
3. construct GraphApplicationSupervisor and AppLifecycleAdapter;
4. construct WindowManager and FocusPolicy from exact upstream refs/snapshots;
5. construct ShellCompositionCoordinator with exact shared Gate and trusted initial policy;
6. construct PresentationSupervisor and InteractionSceneOwner with the same Gate;
7. construct the bounded software compositor and its not-yet-active output lifecycle;
8. validate exact owner identities/generations and Gate object identity;
9. validate initial Shell required manifest, trusted failsafe references and target resource profile;
10. publish/validate the first coherent Shell/InteractionScene/Presentation state;
11. only then set assembly READY and admit ordinary app/window work.

If Shell critical authority, failsafe, mapping, resource profile or required initial snapshots are missing, assembly remains not READY and output state is OUTPUT_UNAVAILABLE. Do not synthesize a fake trusted identity or treat a test fixture as production readiness.

The exact constructor ordering may be refined after owner APIs are reviewed, but dependencies must remain acyclic and every step must have an explicit failure/rollback action. Construction rollback closes already-created owners in reverse order without claiming the system reached READY.

## 7. Shutdown, critical revocation and persistence boundary

### 7.1 Shutdown

1. stop admitting new ordinary app/window/presentation work;
2. transition assembly to DRAINING and call Gate.begin_draining();
3. process mandatory revocations/critical invalidations and close_all barriers;
4. cancel/retire app and in-flight resource work through owning services;
5. invalidate current output if critical authority is no longer current;
6. release compositor LKG and wait for all OutputLeases/resource leases and callback reservations to retire;
7. shut down InteractionScene, Presentation, Shell, WindowManager, app lifecycle and lower services in reverse dependency order;
8. verify no Gate holders/waiters/mandatory intents and no output/resource leases remain;
9. close Gate; transition assembly CLOSED.

No timeout permits falsely claiming CLOSED while leases or callbacks remain. A stuck owner leaves DRAINING/FAILED with an explicit diagnostic, not a fabricated clean shutdown.

### 7.2 Persistence and resident-system model

The assembly does not own persistence. It provides a lifecycle event seam to the future checkpoint coordinator:
- startup restore completes before READY;
- periodic checkpoint requests are ordinary bounded work and may be deferred under pressure;
- critical durability events (security/recovery/identity transitions) use their own explicit durability contract;
- clean shutdown requests a final checkpoint before owner teardown;
- checkpoints serialize logical state/revisions/owner identities and provenance, never raw pointers, locks, threads, device handles or raster buffers.

The user's requested general autosave interval (default 30 minutes, configurable 10–60 minutes; expert mode changes only with validated platform profile) remains governed by `docs/SYSTEM_AUTOSAVE_AND_CHECKPOINT_POLICY.md`. It is not implemented by the assembly and is not a substitute for fsync/atomic durability guarantees.

## 8. InteractionScene projection

One adapter module, `runtime/interaction_scene_projection.py`, consumes the exact committed ShellCompositionSnapshot and produces the existing InteractionSurfaceCatalogSnapshot.

It must:
- derive visual membership, exact bounds/clip, visibility and parent order from the canonical visual catalog;
- translate Shell visual band/stack sequence to input projection ordering only as an explicitly derived view, preserving the parent catalog fingerprint;
- bind the exact ShellCompositionTransactionRef and catalog fingerprint;
- add input-only modalities, regions, disposition, capture and target policy from trusted input owners;
- reject missing/duplicate/stale/unauthorized input targets for required interactive surfaces;
- retain explicit non-interactive entries as such;
- never allow InteractionScene to add/remove/reorder visual surfaces or downgrade critical requirements.

The adapter is pure bounded transformation. It has no owner lock, no callback and no mutation authority. InteractionSceneOwner still performs its own exact input-scene validation/publication.

## 9. Testable readiness gates before Runtime work

A3.12.12 is accepted only as a design. Before the first Runtime slice, a separate static review must verify:
- exact module import DAG with no cycles;
- exact shared identity types and no duplicate refs/revisions;
- prepared-candidate/committed-snapshot split prevents fingerprint/revision cycles;
- Shell snapshot is the single atomic publication point;
- assembly owns wiring/lifecycle only, not visual/app/resource data;
- all participating owners accept exact Gate identity or are explicitly historical/non-current;
- Gate acquisition is not nested and owner lock order is acyclic;
- startup cannot reach READY without required Shell surfaces, trusted failsafe and resource profile;
- shutdown cannot reach CLOSED with outstanding OutputLeases, callbacks or resource leases;
- InteractionScene projection cannot create a second visual order/registry;
- checkpoint integration is an event seam, not an assembly-owned persistence store.

Only then freeze one exact Runtime/test allowlist per slice. No broad pytest; enumerate only focused tests. Keep tests/l5 and hardware/kernel/device/driver/VM boundaries unchanged.

## 10. Explicit non-goals

This design does not implement:
- production boot or hardware composition root;
- kernel/driver/device/firmware or real display backend;
- GPU/DRM/KMS/physical scanout or physical blanking;
- actual SystemRail/Tray/Recovery/Security pixels/assets;
- persistent checkpoint storage or power-loss durability;
- multi-display or multi-window compositor;
- full CompositionBundle/Privacy/SemanticTree integration;
- E0 measurement or target resource caps.

## 11. Result

The minimum acyclic implementation order is now:

**neutral visual contracts → one assembly/lifecycle owner + exact Gate injection → atomic Shell visual-catalog publication → pure InteractionScene projection → compositor/resource-ledger integration.**

Do not reverse this order. In particular, a standalone visual catalog owner before assembly and atomic Shell publication would create a second mutable authority and must be rejected.
