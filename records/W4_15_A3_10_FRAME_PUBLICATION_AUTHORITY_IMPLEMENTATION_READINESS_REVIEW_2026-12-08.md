# W4.15-A3.10 — Frame Publication Authority Implementation Readiness Static Review

- Date: 2026-12-08
- Status: ACCEPTED static review; implementation readiness NOT READY
- Scope: verify A3.9 neutral OwnerMutationGate protocol against current Runtime source; no implementation.
- Reference catalog: [R-GOV-001](../docs/MAINSPACE_REFERENCE_CATALOG.md#r-gov-001--governance-host-safety-and-dependency-cycle-policy), [R-APP-001](../docs/MAINSPACE_REFERENCE_CATALOG.md#r-app-001--graph-native-application-model), [R-UX-005](../docs/MAINSPACE_REFERENCE_CATALOG.md#r-ux-005--interactionscene--input-routing).
- Governing contracts: docs/OWNER_MUTATION_GATE_PROTOCOL.md, docs/FRAME_PUBLICATION_AUTHORITY_CONTRACT.md, docs/DEPENDENCY_CYCLE_MINIMAL_CUT_POLICY.md.
- No Runtime/test allowlist is issued.

## 1. Executive result

A3.9 closes the design-level mandatory-revocation versus ordinary-BUSY conflict and defines a neutral import direction. Static source inspection confirms that the current Runtime does not implement that protocol. The implementation cannot be considered ready.

The smallest safe next cut is to implement and validate the neutral Gate as an isolated infrastructure primitive before wiring it into Graph lifecycle or compositor owners. In parallel, the accepted A2.6 compositor must receive a separately scoped critical-section redesign so expensive rasterization does not hold the future shared lifecycle Gate. Do not combine those two changes into one large owner-integration patch.

## 2. Source-grounded findings

### F01 — Neutral Gate implementation is absent

- runtime/owner_mutation.py does not exist.
- runtime/composition_freshness.py defines CompositionFreshnessGate with one FIFO waiter queue, one acquisition timeout, one waiter cap and cooperative hold deadline.
- The existing class has no mandatory lifecycle lane, reserved mandatory ticket capacity, OPEN/DRAINING/CLOSED state machine, or quiescence-aware shutdown.
- runtime/compositor_domain.py validates exact identity only among the existing four compositor-side owners.

Classification: confirmed implementation gap; A3.9 remains design only.

### F02 — GraphApplicationSupervisor has no Gate or capability owner state

- runtime/graph/application_supervisor.py::GraphApplicationSupervisor.__init__ accepts max_instances, owner_id, and owner_generation; it creates only threading.Condition(threading.RLock()).
- It does not accept/inject OwnerMutationGate.
- _Instance has no AppInstanceFrameSource capability or capability state.
- STARTING, RUNNING, STOPPING, FAILED and STOPPED transitions publish lifecycle events under the condition alone.
- Factory, dispatcher and application.close() callbacks currently execute outside the condition, which is a useful existing boundary to preserve; they are not yet coordinated with a shared Gate.
- invoke() increments/decrements in-flight under the condition and executes dispatcher outside it. Dispatcher failure publishes FAILED under the condition only.
- stop() transitions RUNNING→STOPPING under the condition, then waits for in-flight calls and closes outside the condition. No capability revocation is coupled to the transition.

Classification: confirmed integration gap. AppInstanceRef lifecycle facts exist, but no lifecycle-controlled publication capability exists.

### F03 — close_all is not an owner-wide revocation transaction

Current close_all() sets _closed = True under the condition, snapshots instance IDs, releases the condition, then calls stop() one instance at a time.

This is not A3.9's required single mandatory Gate→condition operation that closes admission and revokes every active capability / marks RUNNING instances STOPPING before any per-instance drain or close callback. There are no capabilities to revoke today.

Classification: confirmed protocol mismatch; event polling cannot replace an authority because lifecycle event propagation lag cannot authorize frame promotion.

### F04 — A2.6 SoftwareCompositor holds the current Gate across rasterization

SoftwareCompositor.compose() enters gate.hold() before capturing WindowManager, Shell, DisplayMapping and Presentation snapshots. The same hold remains active through eligibility checks, command construction, SoftwareRasterizer.render(), deadline check and LKG pointer publication.

This long critical section is acceptable only within the already accepted A2.6 bounded legacy single-window reference. It cannot be wired to the canonical lifecycle OwnerMutationGate as-is: a slow rasterizer would delay mandatory STOPPING/FAILED/close_all capability revocation.

A future adapter must capture/reserve immutable inputs under Gate, release it for expensive validation/copy/compose/rasterize, then reacquire it only for exact final currentness validation and bounded LKG publication. The old A2.6 acceptance remains unchanged until a separate allowlisted migration is accepted.

Classification: confirmed integration blocker.

### F05 — Existing bounded capacities do not yet prove Gate admission bounds

- GraphApplicationSupervisor.MAX_RETAINED_LIFECYCLE_RECORDS = 256.
- Constructor caps max_instances at 32.
- Retained lifecycle records are not evicted; start() backpressures when the 256-record cap is reached.
- close_all() enumerates retained records, at most 256.
- A3.9 mandatory ticket capacity can be derived from at most 32 simultaneously active/starting sources plus one owner-wide close_all intent (33 unique intents) only if per-instance duplicate transitions are coalesced and close_all is represented as one owner-wide barrier.
- This derivation must be explicit in the Gate profile/configuration and tests. It is not evidence that current code already has this bound.
- Overflow callers waiting without tickets still require duplicate-intent coalescing; no hard wall-clock bound under arbitrary thread starvation is claimed.

Classification: existing owner capacities confirmed; mandatory admission implementation and duplicate-intent coalescing remain unimplemented.

### F06 — Exact imports and composition-root wiring are not yet present

- Graph supervisor imports runtime.spatial_contracts.AppInstanceRef; it does not import compositor modules. Current import direction is acyclic.
- WindowManager, ShellCompositionCoordinator and DisplayMappingProvider import the compatibility decorator from runtime.composition_freshness; CompositorDomain and SoftwareCompositor use the same legacy Gate type.
- No runtime/owner_mutation.py exists, no exact shared neutral Gate is injected into GraphApplicationSupervisor, and no composition-root proof wires Graph + FramePublicationAuthority + Presentation/assets/Shell/compositor to one object.
- runtime/spatial_integration_harness.py is an existing adapter/harness, not proof of canonical lifecycle capability delivery or a production composition root.

Classification: neutral direction is feasible but not implemented. Do not make Graph import a compositor module to obtain the Gate.

## 3. Six-dimensional acyclicity and readiness matrix

| Dimension | Static result | Readiness |
|---|---|---|
| Import/module | Current Graph→Compositor edge absent; neutral module does not exist yet | Direction feasible; implementation pending |
| Call/control | Existing callbacks are mostly outside condition; no Supervisor↔FrameAuthority calls exist | Preserve one-way downstream capability/envelope flow |
| Data/identity | AppInstanceRef exists; capability and immutable frame envelope do not | NOT READY |
| Lifecycle/init/shutdown | Lifecycle transitions and close_all are condition-only; no atomic capability activation/revocation | NOT READY |
| Resource/lease/lock/retirement | Current A2.6 Gate spans rasterization; no mandatory ticket coalescing or cross-owner frame retirement | NOT READY |
| Security/authority/capability | No host-only AppInstanceFrameSource capability or exact object-identity binding | NOT READY |

No domain cycle was discovered that requires a second owner. The root cause is the missing neutral synchronization implementation and the mismatch between a long compositor critical section and mandatory lifecycle progress. Do not create a second lifecycle authority, per-consumer revocation flags, or reverse callbacks to solve it.

## 4. Minimal safe implementation partition (proposed; no authorization)

1. A3.11 — Neutral OwnerMutationGate standalone implementation: implement only the neutral infrastructure primitive and its focused tests. No Graph, FramePublicationAuthority, compositor, Presentation, Shell or asset/glyph integration in this slice. Freeze ordinary FIFO/BUSY-before-mutation, mandatory reserved tickets, duplicate-intent coalescing, DRAINING/CLOSED and exception-safe ownership. Derive mandatory unique-intent capacity as 32 active sources + one owner-wide close_all barrier = 33, subject to source confirmation and explicit config.
2. A3.12 — A2.6 compositor critical-section migration readiness: separately review the exact snapshot/reservation/final-publication protocol and stale LKG behavior; do not change the accepted A2.6 implementation until its own exact allowlist is authorized.
3. A3.13 — Graph lifecycle capability integration readiness: only after A3.11 Gate acceptance and A3.12 compositor Gate-boundary closure, issue an exact Graph supervisor + focused test allowlist for capability mint/activate/revoke, every lifecycle transition, invoke/stop races and owner-wide close_all.
4. A3.14 — FramePublicationAuthority implementation readiness: only after the lifecycle capability source is accepted; FramePublicationAuthority consumes the exact capability and neutral coordinate snapshot, without reverse calls.

This ordering removes the synchronization/lifecycle cycle at its smallest infrastructure cut. Shell visual catalog and Asset/Glyph lanes remain independent; they are not pulled into the Gate primitive.

## 5. Required falsifiable tests before downstream integration

- Ordinary lane capacity/timeout returns BUSY before mutation and preserves FIFO order.
- Mandatory lane progresses despite ordinary waiter saturation; reserved capacity is finite and derived/configured.
- Duplicate per-instance mandatory intents coalesce; owner-wide close_all occupies one barrier intent.
- Overflow mandatory callers do not allocate unbounded Gate tickets or drop lifecycle transitions.
- OPEN→DRAINING rejects ordinary work while mandatory work remains admitted; CLOSED is rejected until all participants are quiescent.
- Reentrancy, wrong-thread release, holder exceptions and shutdown races are deterministic.
- A3.12 later proves rasterizer and all expensive work execute outside the shared Gate, while final LKG publication is freshness-serialized.
- A3.13 later proves all lifecycle transitions and close_all revoke exact capability before waits/callbacks.
- Cross-owner tests prove one exact Gate object and no Graph→Compositor import.
- Six-dimensional dependency audit remains acyclic.

No broad pytest; no tests/l5; no hardware/device/driver/kernel/VM.

## 6. Scope and validation

- Static source review only.
- No Runtime/test source changed; no tests or py_compile.
- No hardware/device/driver/kernel/VM operations.
- No commit/push/reset/rebase/checkout/clean/history rewrite.
- Existing A2.6 uncommitted Runtime/test changes preserved.
- The A3.10 conclusion is NOT READY; no Runtime/test allowlist is issued.

Next candidate: W4.15-A3.11 — Neutral OwnerMutationGate Standalone Implementation (PROPOSED; separate authorization required).

## 7. Reference consultation log

- **R-GOV-001 — consulted:** docs/DEPENDENCY_CYCLE_MINIMAL_CUT_POLICY.md; docs/OWNER_MUTATION_GATE_PROTOCOL.md; plans/MAINSPACE_MASTER_EXECUTION_PLAN.md §§0.2–0.4. Applied the six-dimensional cycle/liveness review and kept A3.10 static-only.
- **R-APP-001 — consulted:** docs/GRAPH_NATIVE_APPLICATION_ARCHITECTURE.md §§1–5, 7–8; runtime/graph/application_supervisor.py. Preserved the distinction between graph application identity, AppInstanceRef lifecycle ownership and OS process isolation; no graph implementation code or identity model was copied.
- **R-UX-005 — consulted:** docs/INTERACTION_SCENE_OWNER_ARCHITECTURE.md §§1–6, 8–11; docs/INPUT_ROUTER_OWNER_ARCHITECTURE.md §§1–5, 8. Confirmed InteractionScene is input/hit-test authority only, not compositor visual-order authority; it does not supply the missing lifecycle Gate or frame publication authority.
- **Not consulted:** R-AI-001–004 and creative/Office/IDE product references are not directly relevant to this Gate/lifecycle implementation-readiness slice; their use remains assigned to W5 and the corresponding W4 application work packages.
- **Disposition:** R-GOV-001 adopted as mandatory review policy; R-APP-001 and R-UX-005 used as boundary checks, not as implementation templates. No external code was copied.
