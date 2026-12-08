# W4.15-A3.8 — Frame Publication Authority Implementation Readiness Static Review

- Date: 2026-12-08
- Status: ACCEPTED — static review completed; implementation readiness NOT READY
- Authorization: user authorized continuation after A3.7 and added a foundational one-user/one-Personal-AI continuity requirement.
- Scope: verify A3.7's proposed authority against actual GraphApplicationSupervisor, SceneFrame, Gate and test boundaries; analyze six dependency dimensions and smallest remaining blockers.
- Exclusions: no Runtime/test changes, no tests/py_compile, no hardware/device/driver/kernel/VM operations, no commit/push/history rewrite.

## 1. Decision

A3.7's domain split is directionally correct, but its shared-Gate lifecycle protocol is not yet implementation-ready. No Runtime/test allowlist is issued.

The exact lifecycle owner exists at runtime/graph/application_supervisor.py (GraphApplicationSupervisor), while runtime/graph_supervisor.py is a compatibility facade. It issues exact AppInstanceRef and bounded revisioned lifecycle events, but it has no Gate injection, no frame-source capability, and no canonical FramePublicationAuthority.

The smallest next action is a docs-only A3.9 protocol closure, not a broad implementation. A3.9 must resolve the lifecycle-transition/Gate contention semantics and neutral Gate placement before any source allowlist is safe.

## 2. Static source evidence

### 2.1 GraphApplicationSupervisor

- AppInstanceRef is a frozen typed value in runtime/spatial_contracts.py; exact identity includes owner_id, instance_id, generation, application_id and application_version.
- GraphApplicationSupervisor is implemented in runtime/graph/application_supervisor.py; it imports only standard-library modules and AppInstanceRef from spatial contracts. The public compatibility facade is runtime/graph_supervisor.py.
- Constructor currently accepts max_instances, owner_id and owner_generation only. It creates threading.Condition(threading.RLock()); there is no freshness/mutation Gate.
- Lifecycle record capacity is 256 and start backpressures when retained records reach capacity. max_instances is bounded to 1–32. Lifecycle event deque capacity is 256. _instances retains terminal records; no silent eviction.
- start() publishes STARTING under the condition, executes factory outside the condition, then publishes RUNNING or STOPPING/STOPPED/FAILED under the condition. A failed factory publishes FAILED.
- invoke() increments in-flight under the condition, executes dispatcher outside the condition, and on exception publishes FAILED under the condition. In-flight completion may claim close; application close callback executes outside the condition.
- stop() handles STARTING via stop_requested and condition wait; RUNNING→STOPPING occurs under the condition; it waits for in-flight calls; close callback runs outside the condition; STOPPING→STOPPED or FAILED is published afterward.
- close_all() sets _closed under the condition, then calls stop for each retained instance. It currently has no atomic owner-wide frame-source revocation because no capability exists.
- Lifecycle state changes and _publish_lifecycle_locked() are distributed across these paths. A3.9 must enumerate every transition and guarantee one exact shared serialization contract for each, including factory failure, dispatch failure, stop, close failure, start/stop race and close_all.
- Waiting on in-flight work and factory/dispatcher/application.close callbacks are intentionally outside the condition. Any future Gate must also be released before those waits/callbacks.

### 2.2 SceneFrame and coordinate space

- runtime/scene.py::SceneFrame is frozen but only contains scene_id, generation and commands. It has no AppInstanceRef, per-source publication revision, frame_id, content fingerprint or declared logical extent.
- SceneGraph.compile() creates a SceneFrame from the current local generation. SceneGraph generation is not a per-AppInstance publication revision.
- FrameCoordinateSpaceSnapshot has no current Runtime producer; it remains a neutral contract input. A3.7 correctly forbids inferring extent from command bounds or application_id-matched windows.

### 2.3 Existing Gate

- runtime/composition_freshness.py::CompositionFreshnessGate is a compositor-specific implementation with FIFO/non-reentrant acquisition, finite waiter cap, finite acquisition timeout, cooperative hold deadline and hold()/deadline_exceeded().
- freshness_serialized is defined in the same compositor-specific module.
- Current CompositorDomain requires exact CompositionFreshnessGate identity and four compositor owners. GraphApplicationSupervisor is not included.
- The Gate does not expose a neutral OwnerMutationGate Protocol/module for Graph to depend on.
- A3.7 says a shared Gate is used for lifecycle transitions and final frame commit, but does not define what happens when the finite Gate acquisition timeout/waiter cap rejects a mandatory STOPPING/FAILED/close_all revocation transition.

## 3. Six-dimensional dependency assessment

| Dimension | Current evidence / risk | Readiness |
|---|---|---|
| Import | Graph supervisor currently imports only spatial identity; importing runtime.composition_freshness would create Graph → compositor infrastructure coupling | BLOCKED pending neutral protocol/implementation placement |
| Call/control flow | Lifecycle transitions are spread across start/invoke/stop/close_all; frame authority must not call Supervisor or receive callbacks from it | DESIGNABLE, transition inventory required |
| Data/identity | AppInstanceRef exists; capability, frame_source_revision, immutable envelope and coordinate-space snapshot producer do not | NOT IMPLEMENTED |
| Lifecycle | Factory/dispatcher/close/wait paths are outside owner lock; every state transition must serialize with capability revocation without holding Gate across waits/callbacks | BLOCKED pending exact transition table |
| Resource/lock | Gate is finite FIFO and non-reentrant; lock order Gate→Supervisor condition or Gate→FrameAuthority local lock is plausible, but BUSY behavior for mandatory revocation is unspecified | BLOCKED |
| Security/authority | AppInstanceRef is typed lifecycle identity, but no host-only capability issuance/retention/revocation exists; same-process Python object is not a sandbox | NOT IMPLEMENTED |

## 4. Root-cause and minimal-structure assessment

The domain dependency graph itself remains acyclic; A3.8 did not find a new domain ownership cycle. The issue below is a protocol liveness conflict, not a reason to invent another owner or label every contention path a dependency cycle.

The minimal domain graph remains valid:
- GraphApplicationSupervisor is the only lifecycle identity/revocation authority.
- FramePublicationAuthority is the only per-instance frame publication/revision authority.
- Presentation/assets/Shell/compositor consume immutable envelopes.
- A neutral serialization primitive is infrastructure, not another owner.

However, the exact implementation cut is incomplete. The smallest unresolved protocol conflict is:

mandatory lifecycle revocation must complete, while the current shared Gate may reject acquisition on finite timeout/waiter-cap exhaustion.

If Gate contention can reject a STOPPING/FAILED/close_all transition, the source may remain accepting and a frame can be published after the user/system has requested termination. If lifecycle code bypasses the Gate, the frame authority's final freshness check can race. Adding callbacks, a second counter or a per-consumer revocation flag would only move the underlying ambiguity.

A3.9 must choose one coherent minimal protocol, for example a neutral owner-mutation primitive with guaranteed mandatory-revocation admission and explicit shutdown behavior, or another provably atomic capability-state protocol. The solution must remain bounded and must not force expensive work/callbacks under the serialization primitive. This record does not choose between alternatives; it requires a falsifiable transition and contention model before implementation.

## 5. Exact lifecycle transition inventory required by A3.9

| Path | Existing state transition | Required frame-source behavior |
|---|---|---|
| start admission | create instance → STARTING | capability exists but is non-accepting |
| factory success | STARTING → RUNNING | activate exact capability atomically with RUNNING publication |
| factory failure | STARTING → FAILED | revoke/non-accepting; no accepted frame |
| stop during STARTING | set stop_requested; later STOPPING/STOPPED | remains non-accepting throughout |
| normal stop | RUNNING → STOPPING → STOPPED/FAILED | revoke at STOPPING before waiting/close callback |
| dispatcher failure | RUNNING → FAILED | revoke in the same authoritative transition before returning failure |
| close callback failure | STOPPING → FAILED | remains revoked |
| close_all | _closed=True, then stop each | close admission and revoke all accepting sources atomically before per-instance close work |
| concurrent invoke/stop | in-flight increment/decrement races | no new invocation after STOPPING; in-flight completion cannot reactivate source |
| owner replacement | new owner generation | all old-generation capabilities invalid; new owner gets new exact identities |

The transition protocol must preserve the current behavior that factory, dispatcher, close callbacks and condition waits do not execute while the shared Gate is held.

## 6. Boundedness and compatibility

- Existing lifecycle record capacity is 256 and retained records backpressure starts. A3.7's frame capability/high-water retention should align with this authority bound, but it must not assume every downstream reference is retired when a lifecycle record remains retained.
- Do not add an independent capability capacity or silently evict a source while a frame/resource reference can still exist.
- Legacy supervisors constructed without the shared neutral primitive may remain usable for legacy lifecycle tests/callers, but must not issue an accepting canonical frame-source capability.
- Existing application_id Presentation path remains A2.6 compatibility only.
- No AppInstanceRef fields should be independently added to Presentation, AssetAsync, GlyphMaskService, Rasterizer or compositor before the canonical envelope exists.

## 7. Test inventory and missing acceptance coverage

Existing relevant test files:
- tests/test_supervisor.py
- tests/test_supervisor_lifecycle_export.py
- tests/test_app_lifecycle_adapter.py
- tests/test_spatial_integration_harness.py

No tests/test_graph_application_supervisor.py exists; the primary owner tests are the three files above.

Future A3.10 implementation review must explicitly enumerate tests for:
- all lifecycle transitions and exact capability state;
- Gate BUSY/timeout/waiter-cap contention while STOPPING/FAILED/close_all is requested;
- factory/dispatcher/close callback and in-flight wait outside Gate;
- concurrent start/stop/close_all and dispatch-failure races;
- two live instances sharing application_id and same SceneFrame scene_id/generation;
- exact capability object identity, owner-generation replacement and stale/late publication;
- 256-record retention/backpressure and reference-safe retirement;
- deterministic fingerprint and malformed mutable nested values;
- coordinate-space extent and revision binding;
- absence of reverse import/call/lifecycle edges across all six dependency dimensions.

No broad pytest and no tests/l5.

## 8. Separate W5.0 Personal AI pairing foundation

The user added a product-level invariant: each user profile must have one stable primary Personal AI identity, with context continuity rooted in that pair. Multi-agent, multi-user collaboration, model/provider switching and Personal AI replacement are designed above this foundation.

This is independent from the W4.15 Frame Publication Authority. Do not add PersonalPairRef or AI context state to AppInstanceRef/FramePublicationEnvelope. An App runtime instance is not a Personal AI identity; a ModelExecutionRef is not a PersonalAIRef; a ConversationRef is not the canonical root of personal memory.

Added docs/AI_PERSONAL_PAIRING_AND_CONTEXT_CONTINUITY_CONTRACT.md and registered W5.0 as a design foundation in plans/UNIFIED_AI_MAINSPACE_MIGRATION.md and the master W5 work table. W5.0 requires one UserProfileRef ↔ one PersonalAIRef, persistent canonical context outside conversation windows, model/provider identity separation, bounded delegated agents, isolated per-user contexts and explicit collaboration scope. This does not authorize W5 Runtime work.

## 9. A3.8 closure and next action

A3.8 is ACCEPTED as a static review, but A3.7's implementation readiness is NOT READY. No Runtime/test allowlist is issued.

Next candidate:
**W4.15-A3.9 — Lifecycle Revocation / Neutral OwnerMutationGate Protocol Closure (documentation-only design).**

A3.9 must:
1. Select a neutral Gate protocol and module location that Graph can depend on without importing compositor implementation.
2. Define mandatory lifecycle revocation behavior under finite admission timeout, waiter-cap exhaustion, Gate close and owner shutdown; no silently accepted STOPPING/FAILED/close_all failure.
3. Specify exact Gate→owner-lock order and ensure waits/factory/dispatcher/close callbacks execute outside Gate.
4. Specify capability issue/activate/revoke, exact capability object binding and owner-wide close_all behavior.
5. Define bounded capability/high-water/reference retirement consistent with lifecycle retention.
6. Re-draw the six-dimensional dependency graph and provide test oracles.
7. Only after A3.9, run a new A3.10 static implementation-readiness review. A3.10 may issue an exact Runtime/test allowlist only if the protocol is acyclic and every mandatory transition has deterministic contention behavior.

W5.0 Personal AI pairing is registered as a separate foundational design lane. It does not create a second global NEXT.

## 10. Validation and exclusions

- git diff --check passed.
- No Runtime/test files were edited by A3.8.
- No tests, py_compile, hardware/device/driver/kernel/VM operation.
- Existing A2.6 uncommitted Runtime/test changes preserved.
- No commit/push/reset/rebase/checkout/clean/history rewrite.

A3.8 closure: ACCEPTED static review; implementation readiness NOT READY. Sole global NEXT: W4.15-A3.9 documentation-only protocol closure.
