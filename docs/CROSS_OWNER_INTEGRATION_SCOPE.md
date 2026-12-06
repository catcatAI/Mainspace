# Cross-owner Integration Scope — W4.11-D3H0

**Status:** ACCEPTED — static source/contract review only  
**Date:** 2026-12-07  
**Scope authority:** `plans/MAINSPACE_WINDOW_MANAGER_PLAN.md` and `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`  
**Next:** W4.11-D3H1 — bounded in-memory cross-owner integration replay

## 1. Purpose and decision

D3H0 inventories the accepted software owners and freezes the boundary for the first real-owner integration harness. It does not add a global transaction coordinator. Each owner remains authoritative for its own state, lock, generation and revision. The integration caller captures immutable snapshots, submits explicit owner requests, validates the exact acknowledgement, then propagates the accepted result to the next owner. No caller may claim cross-owner atomicity or roll back an already committed upstream owner by merely restoring a downstream snapshot.

**D3H0 decision: ACCEPTED with explicit limitations.** The current owners are sufficient for deterministic in-process orchestration and fault/replay tests, but not for atomic multi-owner commit, durable recovery, IPC, live privacy enforcement, semantic accessibility, pointer/input routing or physical presentation.

## 2. Canonical owner inventory

| Domain | Canonical owner / public boundary | Version and freshness | Integration rule |
|---|---|---|---|
| Workspace | `WorkspaceService.snapshot()`, `create_workspace`, `select_workspace`, `reorder_workspace`; `WorkspaceSelectionAck` | Workspace owner ID/generation + Workspace revision; separate policy generation; request sequence/idempotency receipts | WorkspaceService owns catalog/order/active selection. WindowManager owns window membership. After an accepted Workspace mutation, caller explicitly propagates the immutable ordered `WorkspaceRef` tuple and active ref through `WindowManagerService.update_workspace_snapshot`. No close/delete exists; D3B2 remains blocked on membership-drain. |
| Display mapping | `DisplayMappingProvider.snapshot()`, `get_mapping`, `publish`, `invalidate` | Provider owner/generation/revision; per-display `DisplayMappingRef.generation`; trusted source owner/generation and source request revision/sequence | Publish/invalidate first at the provider, then explicitly propagate the accepted mapping-ref catalog to WindowManager. Exact mapping snapshot must be available and match the WM mapping ref. A mapping update never silently rewrites WM geometry. Unavailable/stale mapping blocks composition; old geometry requires explicit re-resolution. |
| Capability policy | `PolicyModule.policy_generation`, `set_capability_grant`, `revoke_capability_grant`, `query`; `PolicyCapabilityAdapter.decide_window/decide_workspace` | Policy owner ID + monotonic policy generation; typed decision binds requester, subject, capability, request/fingerprint and issuer generation | PolicyModule is sole grant authority. On effective policy change, caller explicitly propagates the new generation to both WindowManager and WorkspaceService before relying on new decisions. Old decisions fail closed. Adapter is translation-only and does not mutate consumers. `ttl_ms` is not an expiry lease; ALLOW_ONCE remains DEFER. |
| Window state | `WindowManagerService.snapshot()` and explicit request/update/validate methods | WindowManager owner + owner generation; monotonic `WindowManagerState.revision`; independent capability/focus policy generations; per-request receipts | WindowManager owns windows, geometry, lifecycle, visibility, App runtime facts and window-to-workspace membership. All state updates are serialized by its own RLock. `RuntimeOperationResult`/`RuntimeUpdateResult` projections cover affected windows only; never use them as a complete Shell composition input. |
| Keyboard focus | `FocusPolicy.snapshot()`, `update_inputs(wm_state, scope)`, `transition(request)` | Independent FocusPolicy owner/generation/state revision; exact WindowManager owner/generation/source revision; Shell scope owner/generation/revision; requester source revision; bounded receipts | FocusPolicy alone owns global keyboard focus. It consumes immutable WM and Shell focus-scope snapshots and publishes decisions; caller separately validates/projects a Window focus outcome into WindowManager. Shell focus targets cannot be coerced into WindowRef. Pointer capture/input remains W4.13. |
| Shell composition | `ShellCompositionCoordinator.snapshot()`, `update_policy`, `make_transaction_ref`, `submit` | Shell owner/generation, surface-catalog and composition-policy revisions; transaction sequence/idempotency/fingerprint; WM owner/generation/source revision; DisplayMapping provider generation/revision/ref; independent composition revision | Submit only complete immutable `WindowManagerState` + exact `DisplayMappingSnapshot` + current Shell policy. The coordinator derives all per-display projections, bounded to 64 (reject, never truncate), fingerprints canonical data, fences replay/freshness and atomically promotes its own in-memory candidate. Ack is not evidence of pixels rendered or physical visibility. |
| App lifecycle | `GraphApplicationSupervisor.lifecycle_snapshot()`, `lifecycle_events_since(cursor)`; `AppLifecycleAdapter.apply_snapshot/apply_events` | Supervisor owner/generation + monotonic source revision; 256-event journal and 256-record cap; exact `AppInstanceRef` generation; adapter single-consumer revision | Initial full snapshot is mandatory. Apply contiguous events only; GAP/STALE or malformed discontinuity requires authoritative snapshot reset. Adapter is read-only; caller explicitly maps accepted lifecycle facts to `WindowManagerService.update_app_runtime`. It does not start/stop Apps or inspect process state. |
| Presentation | `PresentationSupervisor.submit_frame/submit_prepared_frame/poll_prepared_frames/present_pending/snapshot` | Presentation's own generation and per-app frame generation / resource readiness; independent from WM, mapping and Shell composition revisions | Treat presentation as a separate downstream owner. Submit only frames built from one accepted composition/mapping generation; validate any resulting `PresentationOutcome` through WindowManager's existing validator. Presentation generation does not equal Shell composition revision, and a Shell COMMITTED ack does not imply Presentation READY or display output. |

## 3. Cross-owner sequencing and freshness

The harness must orchestrate explicit steps, not nest owner calls under another owner's lock:

1. Capture each required immutable source snapshot independently; record owner ID, owner generation and source revision with the candidate.
2. Obtain PolicyModule decisions for the exact requester/subject/capability/request identity. Do not hold a Workspace, WindowManager, FocusPolicy or Shell lock while querying policy.
3. Apply one canonical owner mutation at a time and validate its exact result/ack before propagating a new immutable snapshot to another owner.
4. After Workspace selection, propagate its ordered refs and active Workspace to WindowManager; then re-capture WindowManager state before focus or composition.
5. After DisplayMapping publish/invalidate, propagate the accepted mapping-ref catalog to WindowManager; then re-capture WM state and fetch the exact provider snapshot for composition.
6. After lifecycle snapshot/events are accepted by AppLifecycleAdapter, caller explicitly applies each relevant AppInstanceRef runtime fact to WindowManager; then re-capture the full WM snapshot.
7. Feed the same immutable WM snapshot and exact mapping snapshot into Shell Composition. Never assemble a candidate from per-window deltas.
8. Feed FocusPolicy the current WM snapshot and the exact current Shell FocusScopeSnapshot. Any focus decision is a separate receipt; WindowManager compatibility validation is another separate operation.
9. Presentation consumes a candidate derived from one accepted Shell composition and mapping generation; its READY/LKG/failure state is independently observed and validated.

There is no global “latest” read spanning owners. Between two reads, another owner may advance. The harness must make this limitation visible in test records and reject known-stale bindings; it must not describe independently captured snapshots as a simultaneous atomic cut.

## 4. Lock, callback and rollback rules

- WorkspaceService, DisplayMappingProvider, PolicyModule, WindowManagerService, FocusPolicy, ShellCompositionCoordinator and GraphApplicationSupervisor serialize their protected state with their own process-local RLock/Condition. No shared lock-order protocol or multi-owner transaction lock exists.
- AppLifecycleAdapter is a mutable single-consumer adapter without an internal concurrency protocol. PresentationSupervisor is synchronous in the inspected implementation and exposes no explicit lock/concurrent-caller contract. D3H1 must serialize calls to both from one harness thread; it must not imply thread safety.
- Never call a second owner while holding the first owner's lock. Capture a detached immutable snapshot, release the lock, then call the next owner.
- Do not run UI callbacks, application callbacks, renderer callbacks or arbitrary external work inside a canonical owner lock. D3H1 harness callbacks must be deterministic test orchestration outside owner calls.
- PolicyModule queries are serialized by its lock; its decision evidence sink is an injected side effect. Do not query PolicyModule while holding another owner lock.
- Owner-local atomic candidate promotion/rollback is valid only inside that owner. If Workspace/DisplayMapping/Policy has committed but downstream WindowManager propagation fails, record a partial integration state and fail closed; do not fabricate a global rollback or claim upstream state was reverted.
- Retry only with the exact request/idempotency identity supported by that owner. A changed payload requires a new request identity. Never retry stale/gap data as if it were a duplicate.

## 5. Failure, replay and recovery semantics

| Condition | Required harness behavior |
|---|---|
| Policy generation changes/revocation | Propagate generation to each consumer explicitly; old decision must be rejected. Do not continue using a prior ALLOW. |
| Workspace/DisplayMapping owner generation changes | Treat previous refs/snapshots as stale; acquire a fresh authoritative snapshot and explicitly reconcile consumers. |
| Display mapping unavailable or generation mismatch | Do not compose with stale/mixed mapping; preserve prior accepted Shell snapshot and report unavailable/stale. |
| WindowManager source revision changes during preparation | Discard candidate and recapture the complete WM snapshot; never mix projections from different revisions. |
| Supervisor event GAP/STALE or adapter reset-required | Fetch full lifecycle snapshot and reinitialize adapter before applying later events. No partial event application. |
| Focus scope blocks background or target becomes ineligible | FocusPolicy alone selects declared eligible OS preemption target or safe anchor; stale focus outcome is not a WM mutation. |
| Shell transaction duplicate/conflict/stale/backpressure | Exact retained replay returns original receipt; conflicting ID/key rejects; sequence/revision regression is stale; capacity is backpressured. No duplicate composition promotion. |
| Presentation preparation/fallback/backpressure/failure | Preserve Presentation's last-known-good according to its own policy; never infer that a Shell commit made the frame visible. |
| Downstream propagation failure after upstream commit | Mark orchestration incomplete, stop dependent operations, retain authoritative upstream state and reconcile from fresh snapshots. No pretend cross-owner rollback. |

## 6. Privacy, modal and presentation boundary

- W4.10a-E defines semantic/privacy/consent rules, but this D3 owner set does not contain an implemented semantic tree, consent enforcement runtime or cross-owner privacy revocation coordinator. D3H1 may test only the freshness and fail-closed seams that already exist; it must not claim actual content redaction or AI-submission enforcement.
- Unknown content classification defaults sensitive in the semantic contract; absence of a runtime semantic owner means no D3H1 test may claim that rule is enforced end-to-end.
- OS Shell focus scope is the trusted source for allowed targets, blocking/modal state, preemption target and safe anchor. Apps cannot manufacture OS-owned surfaces or bypass FocusPolicy.
- FocusPolicy owns keyboard focus only. InputRouter pointer capture, normalized events, IME and device identity remain W4.13; Accessibility navigation remains W4.12.
- Shell composition acceptance is logical in-memory publication only. Presentation frame readiness/LKG is separate. Physical compositor, GPU, DRM/KMS, monitor and hardware output remain gated.

## 7. D3H1 exact implementation allowlist

D3H1 is authorized only for this bounded in-memory integration harness slice:

**New files**
- `runtime/spatial_integration_harness.py` — deterministic orchestration over the existing WorkspaceService, DisplayMappingProvider, PolicyModule/PolicyCapabilityAdapter, WindowManagerService, FocusPolicy, ShellCompositionCoordinator, GraphApplicationSupervisor/AppLifecycleAdapter and PresentationSupervisor. No new canonical owner or global mutable state authority.
- `tests/test_spatial_integration_harness.py` — explicit deterministic in-memory integration and fault/replay matrix.
- `docs/SPATIAL_CROSS_OWNER_INTEGRATION_ARCHITECTURE.md` — harness topology, scenarios, limits and evidence boundary.
- `records/W4_11_D3H1_CROSS_OWNER_INTEGRATION_ACCEPTANCE_2026-12-07.md` — exact test command/results and acceptance decision.

**Existing documentation tracking files**
- `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`
- `plans/MAINSPACE_WINDOW_MANAGER_PLAN.md`
- `PROJECT_STATUS.md`
- `docs/README.md`
- `records/README.md`

**Forbidden in D3H1**
- Any modification to canonical owner implementations or shared contracts (`runtime/workspace_service.py`, `runtime/display_mapping.py`, `runtime/policy.py`, `runtime/policy_capability.py`, `runtime/focus_policy.py`, `runtime/shell_composition.py`, `runtime/graph/application_supervisor.py`, `runtime/app_lifecycle_adapter.py`, `runtime/window_manager*.py`, `runtime/spatial_contracts.py`).
- Any changes to existing owner test modules; only the new integration test file is allowed.
- Filesystem/persistence, IPC/network, process telemetry/isolation, global transaction coordinator, asynchronous worker/threads, real UI, input device, semantic tree/privacy runtime, compositor/GPU/display/driver/kernel/VM/Guest/hardware.
- Changing Workspace close/delete scope or W4.13 Input integration.

## 8. D3H1 acceptance matrix

1. **Owner identity and generation:** foreign owner, stale generation and generation replacement are rejected or reset only through documented owner paths.
2. **Policy revocation:** effective grant/trust change advances policy generation; old WM and Workspace decisions cannot commit after propagation.
3. **Workspace propagation:** accepted create/select/reorder produces exact snapshot propagation; active selection does not imply keyboard focus or move windows.
4. **DisplayMapping propagation:** publish/invalidate/re-publish advances exact refs/revisions; stale mapping/geometry cannot enter composition.
5. **App lifecycle:** initial snapshot, contiguous event apply, exact replay, GAP/STALE reset, STOPPED only after close completion; WindowManager update remains explicit caller action.
6. **WindowManager complete-state discipline:** affected-window deltas are never used as complete composition state; full snapshots include all windows, hidden/ineligible included.
7. **Focus/modal:** explicit focus, no automatic stealing, OS modal/critical preemption, safe-anchor fallback and stale scope rejection; focus remains sole-owner.
8. **Shell composition:** exact mapping binding, full candidate, canonical fingerprint, duplicate/conflict/stale/high-water/backpressure, atomic owner-local promotion and retained previous snapshot on rejection.
9. **Presentation handoff:** Shell COMMITTED is not presentation-ready; prepared-frame pending/failure/fallback/LKG and mapping-generation consistency are independently asserted.
10. **Failure between owners:** inject downstream failure after upstream commit; prove no false global rollback, no dependent stale operation and successful later reconciliation from authoritative snapshots.
11. **Bounds:** retain each owner's documented caps; harness adds its own explicit finite scenario/event bounds and does not silently truncate.
12. **Authority boundaries:** no App process authority, no privacy/consent enforcement claims, no InputRouter or Accessibility owner substitution, no physical display claims.

D3H1 acceptance requires focused new integration tests plus the explicit selected upstream owner regression set. It must report exact commands and counts; no full-suite discovery. `git diff --check` and an exact changed-file allowlist audit are mandatory.

## 9. Open gates retained

- D3B2 Workspace close/delete remains deferred until WindowManager membership-drain/finalization contract exists.
- W4.12 Accessibility semantic tree/navigation and privacy runtime remain separate.
- W4.13 InputRouter/device integration remains separately gated.
- W4.15 compositor/display backend and all platform/hardware work remain separately gated.
- Durable cross-process generations, wire serialization, crash recovery and true cross-owner atomicity remain future work.
