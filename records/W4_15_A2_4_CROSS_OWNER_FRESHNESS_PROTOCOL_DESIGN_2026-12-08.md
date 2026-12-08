# W4.15-A2.4 — Cross-owner Compositor Freshness / Serialization Protocol Design

**Date:** 2026-12-08
**Result:** PROPOSED SHARED-GATE PROTOCOL DEFINED; IMPLEMENTATION NOT AUTHORIZED
**Authorization:** documentation/static owner review only
**Global order authority:** plans/MAINSPACE_MASTER_EXECUTION_PLAN.md

## 1. Static review scope

Reviewed:
- runtime/window_manager.py
- runtime/shell_composition.py
- runtime/display_mapping.py
- runtime/presentation_supervisor.py
- runtime/spatial_integration_harness.py
- runtime/presentation_asset_pipeline.py public operation boundaries
- docs/SPATIAL_CROSS_OWNER_INTEGRATION_ARCHITECTURE.md
- docs/SPATIAL_COMPOSITION_COORDINATE_AND_OWNERSHIP_CONTRACT.md
- docs/COMPOSITOR_INTEGRATION_CONTRACT.md

No source or test files were modified. No tests, py_compile, VM, display server, GPU, DRM/KMS, driver, physical device or hardware operations were performed. No commit/push/history operation was performed.

## 2. Confirmed owner synchronization topology

| Owner | Existing local synchronization | Public mutation surface | Finding |
|---|---|---|---|
| WindowManagerService | RLock around immutable WindowManagerState | create/prepare/cancel/activate/visibility/move/close/fail; app runtime; workspace/display catalogs; owner/capability/focus generation updates | Locally serialized, not coordinated with other owners |
| ShellCompositionCoordinator | RLock around policy, accepted snapshot, revision, replay receipts and freshness high-water marks | update_policy, submit | Locally serialized, consumes caller snapshots without shared capture-to-publish reservation |
| DisplayMappingProvider | RLock around immutable provider state | publish, invalidate, provider owner generation, trusted source generation | Locally serialized, not coordinated with WindowManager/Shell |
| PresentationSupervisor | No local lock | policy/system surface; frame submit/prepared submit/poll; close; present; unhealthy/resume transitions | No explicit concurrent-caller synchronization contract; mutable dictionaries/counters/surfaces can race |

Read-only methods use each owner's local synchronization where present. PresentationSupervisor requires a local lock for concurrent snapshots and reads if it is to participate in the same domain.

## 3. Important cross-owner findings

1. WindowManagerService mutation paths are explicit and reducer-backed. Its state can change through multiple public methods, not only geometry or visibility calls; lifecycle, app runtime, workspace/display catalogs and policy-generation fences also affect projection eligibility/bindings.
2. ShellCompositionCoordinator has two state-changing entrypoints: update_policy and submit. make_transaction_ref is read/derive only; submit revalidates current Shell policy and transaction bindings under its local lock.
3. DisplayMappingProvider has four state-changing entrypoints: publish, invalidate, update_owner_generation, update_trusted_source_generation. The owner-generation update also rewrites retained snapshots, so it must be in the freshness domain.
4. PresentationSupervisor has no local lock. Its state-changing public API includes shell/policy state, pending and active frames, app statuses/fallbacks, prepared-frame maps and generation/counters.
5. Presentation asset methods call PresentationAssetPreparer.begin_frame, poll_frame and release_frame. A blanket shared lock around existing public methods would hold the global gate across external resource work and can create blocking/lock-inversion risks. Asset work requires reserve → external work outside locks → token revalidation/commit, and deferred release outside locks.
6. SpatialIntegrationHarness explicitly describes itself as single-caller sequential orchestration, not a global atomic coordinator. It propagates immutable snapshots one owner at a time and accepts partial upstream commits; no existing global lock or rollback is present.
7. The existing canonical-owner/coordinate contracts distinguish semantic ownership from presentation and explicitly do not turn the integration harness into a new canonical state owner.

## 4. Proposed protocol

A2.4 defines one Composition Freshness Gate object created by the composition assembly root and injected by identity into the four exact owner instances and compositor. Every relevant owner mutator acquires this gate before its local lock. The compositor holds it from before first snapshot capture through atomic Software Output LKG publication/discard.

Lock order:
1. shared gate;
2. at most one owner-local lock at a time;
3. compositor LKG pointer lock only after all owner locks are released.

No nested owner locks, no owner-to-owner calls under local locks, no gate acquisition while holding an owner lock, and no external Asset Preparer callbacks under gate or owner locks. PresentationSupervisor adds a local lock. Public readers use local locks; the compositor's shared gate prevents writers while it captures sequential snapshots.

Gate acquisition is bounded and fails closed before mutation/capture. Compositor timeout preserves old LKG. Candidate failure, exception or cooperative hold-deadline expiry discards candidate. The gate is never forcibly released while a thread is executing.

The gate is not a canonical state owner and introduces no shared revision. Every owner identity/generation/revision remains separately bound in the compositor transaction.

## 5. Freshness scope

The gate stabilizes only the four target-owner snapshots used by the compositor. It does not make WorkspaceService, PolicyModule, GraphApplicationSupervisor, AppLifecycleAdapter or every other upstream source owner part of a global transaction.

Freshness is defined as: the exact WindowManager, Shell, DisplayMapping and Presentation snapshots captured by a compositor transaction remain unchanged through publication/discard, and their cross-owner bindings are mutually consistent at capture. Upstream source changes become target-visible only when the corresponding target owner accepts a propagated update. A broader requirement for global upstream freshness is a separate future scope.

## 6. Phase closure classification

- **Confirmed integration blockers:** three owners have independent local locks with no common gate; PresentationSupervisor has no local lock; current harness is single-caller sequential orchestration; Presentation asset callbacks are interleaved with supervisor state mutation.
- **Usable primitives:** immutable owner snapshots, owner-local RLocks in WindowManager/Shell/DisplayMapping, explicit public mutator boundaries, existing owner-specific generation/revision/replay semantics.
- **Unverified design assumptions:** a single shared exclusive gate meets future measured latency budgets; all mutator entrypoints can be made to participate without compatibility regressions; Presentation reservation tokens can safely revalidate asynchronous asset work; chosen acquisition/hold budgets avoid starvation and unacceptable owner latency.
- **Accepted boundaries:** in-process only; no persistence/crash recovery; no upstream global atomic transaction; no hardware/backend/physical display claims; no exact AppInstanceRef-to-frame identity added by this protocol.
- **No Runtime defect repair was performed.** This is a protocol design and readiness dependency, not an implementation acceptance.

## 7. Exact document changes

- docs/COMPOSITOR_CROSS_OWNER_FRESHNESS_PROTOCOL.md: full owner mutation inventory, gate injection/lock order, writer and compositor flows, asset callback two-phase boundary, bounded failure behavior, freshness scope and future acceptance matrix.
- docs/COMPOSITOR_INTEGRATION_CONTRACT.md: replaced the generic freshness blocker with a reference to the detailed A2.4 protocol and retained implementation-blocked status.
- plans/MAINSPACE_MASTER_EXECUTION_PLAN.md: advanced sole NEXT to A2.5 static implementation-readiness review; updated W4.15 row and document index.
- PROJECT_STATUS.md: updated current NEXT snapshot.
- docs/README.md, records/README.md: indexed protocol and evidence record.

## 8. Next step and authorization boundary

**W4.15-A2.5 — cross-owner freshness protocol implementation-readiness static review** is the sole proposed next step. It must recheck every public mutator/read path, settle gate API/fairness/timeouts/BUSY mapping/asset reservation schema, derive exact Runtime/test allowlist and decide whether implementation can be authorized.

A2.4 does not authorize source/test changes. A2.5 is review only; any implementation requires a separate explicit authorization. No tests, py_compile, hardware operations, commits, pushes or history operations were performed.
