# Graph Callback-Terminal Proof / Source-API Consistency Readiness Review

**Work package:** W4.15-A3.12.36  
**Status:** ACCEPTED — static source/API review; Graph lifecycle receipt implementation and Probe remain NOT READY  
**Date:** 2026-12-08

## 1. Decision

A3.12.35 is architecturally consistent but not directly implementable against current Runtime APIs. Source review confirms two close-join races, missing operation/receipt state, unstable AppInstanceRef retention, incomplete Gate Protocol declaration, and no production assembly root.

A3.12.36 accepts the source/API findings and freezes the minimum future seam and focused test allowlist. No implementation is authorized. The first implementation slice must be Graph lifecycle receipt/operation-token ownership, not Probe instrumentation or native provider work.

The observer-call lifetime guard remains a separate unresolved provider-lifetime primitive. Current APIs do not provide a proven non-blocking admission-close handshake for native counter lifetime. Do not assume a Python lock/counter is safe and do not restore a second Graph callback census.

## 2. Exact source surface reviewed

Runtime:
- runtime/graph/application_supervisor.py
- runtime/owner_mutation.py
- runtime/spatial_contracts.py — AppInstanceRef
- runtime/graph_supervisor.py — compatibility facade
- runtime/graph/__init__.py — stable Graph public facade

Tests:
- tests/test_supervisor.py
- tests/test_supervisor_lifecycle_export.py
- tests/test_owner_mutation.py
- Located compatibility call sites in tests/test_spatial_integration_harness.py, tests/test_app_lifecycle_adapter.py and tests/test_application_registry.py.

Normative documents: A3.12.19, A3.12.21, A3.12.22, A3.12.24, A3.12.25, A3.12.27, A3.12.31, A3.12.33, A3.12.34 and A3.12.35.

No source was changed and no tests or compilation were run.

## 3. Current Graph source facts and blockers

### 3.1 START / FACTORY

start() reserves an _Instance in STARTING under the Condition, then invokes factory() outside it. It subsequently reads application.runtime, application.plan and plan.plan_hash outside the Condition before finalization.

- No START operation token, immutable admission receipt, completion receipt or terminal receipt exists.
- No token revalidation fences late factory completion.
- Factory exception publishes FAILED directly; factory failure is not distinguished from later application metadata/property validation failure.
- On late factory success after _closed or stop_requested, the instance changes to STOPPING, but the created application is not stored on the instance and no unique close claim is reserved.
- Cancellation cleanup invokes application.close() outside the Condition and then publishes STOPPED/FAILED.

The START lifecycle operation must encompass factory invocation and post-factory metadata validation/finalization. The FACTORY observer event brackets the user factory call; START settlement cannot publish until validation and cancellation cleanup have settled.

### 3.2 Confirmed race G-RACE-01 — factory-cancellation close is not joined

1. START factory is running while instance is STARTING.
2. STOP sets stop_requested and waits while state is STARTING.
3. Factory returns; START changes state to STOPPING and exits the Condition without assigning instance.application or reserving close_claimed.
4. START invokes application.close() outside the Condition.
5. Concurrent STOP wakes, sees STOPPING, inflight == 0, close_claimed == False and instance.application is None.
6. _claim_close_locked() returns None; STOP publishes STOPPED and returns while the factory-cancellation close callback may still be running.

**Required cut:** after factory result and cancellation are known, reserve the exact unique close claim and attach the application to the lifecycle-owned instance under the Condition before releasing the transition. All STOP/close_all callers join the exact close claim/completion receipt. No terminal state/receipt before actual close callback return, observer END attempt, resource handoff and receipt acknowledgement.

### 3.3 INVOKE / DISPATCHER

invoke() increments inflight under Condition, calls dispatcher outside it, then decrements directly under Condition. No per-call identity or pre-reserved completion slot exists.

- Concurrent INVOKEs are represented only by a scalar counter.
- No immutable admission/completion receipt, exact-once acknowledgement or bounded per-instance completion ledger exists.
- Dispatcher failure can claim close and call application.close() outside the Condition.
- Success and failure cleanup paths each contain a direct close call; there is no common close callback helper.
- Close exceptions raised from INVOKE cleanup are not reconciled into an exact close-completion receipt and may mask the original dispatcher exception.

### 3.4 Confirmed race G-RACE-02 — dispatcher-failure close is not joined by STOP

1. DISPATCHER raises; under Condition, invoke() changes RUNNING to FAILED, decrements inflight to zero and reserves close via boolean close_claimed=True.
2. INVOKE leaves Condition and executes application.close().
3. Concurrent STOP sees FAILED, not STOPPING. Its wait-on-close branch is conditioned only on state == STOPPING and close_claimed, so it does not join this close callback.
4. _claim_close_locked() returns None because close is already claimed. STOP returns without waiting for close.

**Required cut:** one close claim state machine independent of FAILED/STOPPING presentation state. Any STOP/close_all caller encountering CLAIMED/RUNNING joins the exact close completion receipt. Close callback is invoked once. The drain owner acknowledges close success/failure before publishing terminal receipt. A hung callback remains pending.

### 3.5 STOP / close_all

- STOP waits on STARTING and inflight, but has no exact operation receipts to join.
- close_claimed is a boolean; it cannot distinguish NOT_REQUIRED, CLAIMED, RUNNING, COMPLETED and FAILED.
- close_all() sets _closed=True, snapshots instance IDs, then calls stop() sequentially.
- No immutable owner-wide close_all barrier token/receipt, shared repeated-caller join, or aggregate acknowledgement exists.
- Lifecycle event journal is bounded history, not an operation-completion ledger. lifecycle_snapshot() is a state snapshot, not a quiescence receipt.

Useful existing linearization: START reservation and close_all setting _closed are serialized by the same Condition. A START reserved before the barrier is included in the retained instance set; later STARTs are rejected. This does not prove callback completion.

### 3.6 Canonical identity and revision

- _publish_lifecycle_locked() constructs a new AppInstanceRef for every event.
- lifecycle_snapshot() constructs another new AppInstanceRef for every record.
- AppInstanceRef is frozen/slotted and checks non-empty fields and positive generation, but has no uint64 upper bound.
- _source_revision is an unbounded Python integer with no uint64 exhaustion policy.
- Supervisor-wide lifecycle revision is not an operation sequence or per-instance frame-source revision.

**Required cut:** mint one canonical immutable AppInstanceRef at START reservation and retain it in _Instance; events, snapshots, tokens, receipts and capability issuance reuse that exact value. Add checked sequence exhaustion for every contractually uint64 sequence; never wrap/reuse. Do not repurpose lifecycle revision as operation token or frame-source revision.

## 4. OwnerMutationGate exact API compatibility

Concrete OwnerMutationGate provides hold(), mandatory(intent), begin_draining(), close(), and read-only state/is_closed/is_held/mandatory_outstanding properties. OwnerMutationGateProtocol declares only hold() and deadline_exceeded(); it omits the concrete mandatory() API required by the normative Gate Protocol v2.

Duplicate mandatory callers wait until the original intent is removed, then receive execute=False. This is not a completion receipt. Graph must re-read its own exact pre-reserved receipt after either True or False and retry the same stable intent while pending. Never decrement inflight or discard a completion because execute is False.

Current public Gate properties do not expose a complete immutable quiescence snapshot (notably ordinary waiter count and holder/queue identity). Gate close() itself fails closed if holders/waiters/mandatory intents remain and requires DRAINING first. The assembly root, not Graph, owns the final shared Gate transition.

Minimum Protocol v2: typed ordinary hold(), typed mandatory(stable_intent_key) context manager yielding bool, and deadline_exceeded(). Add a public immutable quiescence observation only if assembly design proves it is needed beyond close()'s fail-closed check. Do not make Graph own begin_draining() or close() on the shared Gate.

## 5. Observer wrapper and provider lifetime consistency

Six external callback invocation sites remain:
- FACTORY ×1 in START;
- DISPATCHER ×1 in INVOKE;
- CLOSE ×4: factory-cancellation cleanup, INVOKE failure cleanup, INVOKE success cleanup, STOP cleanup.

No observer parameter/protocol, common CLOSE helper, ring, observer-call guard or Probe provider source exists.

The smallest future observer seam remains a host-owned optional dependency with no-op default, added only after lifecycle tokens/receipts can order it. One shared close helper must cover every close path. Observer BEGIN/END are bounded best-effort facts; observer loss/failure cannot alter callback result/exception or Graph settlement.

A3.12.35 is consistent only if END try-record is synchronous with respect to the observer call: the wrapper returns from END attempt before publishing the corresponding Graph completion fact. Ring/provider lifetime still needs a separately proven guard or equivalent provider API.

**Unresolved provider blocker:** A3.12.31 native API describes loss_count and sticky incomplete only; it has no atomic observer admission-close/active-call lifetime handshake. A Python lock/count has not been shown portable, non-blocking on the callback path, or safe against native object destruction. The primitive cannot be selected from current sources. Until a separate C/Python object-lifetime and target-atomic review proves it, the optional native provider stays unavailable for complete evidence. Do not add a second callback census.

## 6. Minimum future source/API seam — dependency ordered

No implementation is authorized by this review.

### S0 — neutral schemas, no owner imports

Candidate module: runtime/graph_lifecycle_contracts.py. Frozen/slotted bounded data-only values:
- lifecycle operation kind/state and opaque operation token;
- START admission/terminal receipt;
- INVOKE admission/completion receipt;
- CLOSE claim/completion receipt;
- per-instance terminal receipt;
- owner-wide close_all barrier token/receipt;
- bounded failure/outcome enums and checked sequence validation.

No imports of GraphApplicationSupervisor, OwnerMutationGate, Probe, application code or FramePublicationAuthority. No arbitrary payloads, callbacks, exception objects, traceback, app/runtime/provider references.

### S1 — Graph owner integration

Only GraphApplicationSupervisor owns canonical AppInstanceRef retention, versioned resource-profile admission and pre-reserved bounded token/receipt/diagnostic slots, START/INVOKE operation tokens, one per-instance completion ledger and mandatory-drain acknowledgement, one close claim state machine shared by all close paths, per-instance terminal receipt and owner-wide close_all barrier receipt.

External factory/dispatcher/close callbacks, waits and cancellation joins remain outside Gate and Condition. Gate → Condition is the only nested lock order. Completion ingress under Condition publishes facts only; it does not acquire Gate. Drain leader acquires mandatory Gate first, then Condition, acknowledges exact receipts, and releases both before external callbacks/waits.

START cancellation must attach/reserve its unique close claim before releasing the owner transition. STOP joins close claims regardless of FAILED/STOPPING display state. close_all admission closure shares the Condition linearization point with START reservation.

### S2 — Gate Protocol v2

Update runtime/owner_mutation.py Protocol declaration to match the concrete mandatory() context manager and preserve duplicate semantics. Tests prove structural typing/API compatibility and execute=False receipt recheck. Separate prerequisite for Graph Gate integration.

### S3 — callback observer seam

Only after S0–S2 are source-ready: optional no-op observer injection, one wrapper per FACTORY/DISPATCHER/CLOSE boundary, one common CLOSE helper, BEGIN/END ordering and loss transparency. Probe does not own Graph lifecycle.

### S4 — provider adapter and assembly

Probe host closes observer admission only after Graph close_all receipt; then waits for observer-call lifetime guard, drains ring, reconciles loss, snapshots native provider, releases references and closes provider. Production assembly root and shared Gate injection remain separate prerequisites. No FramePublicationAuthority or compositor integration in this allowlist.

## 7. Exact future focused test allowlist

Proposed for later implementation acceptance; none were run in A3.12.36.

### Existing files to extend

1. tests/test_supervisor.py
   - factory-cancellation close blocked while concurrent STOP runs; STOP cannot return/publish terminal until close returns;
   - same race with close_all;
   - dispatcher-failure close blocked while concurrent STOP runs; STOP joins exact close claim;
   - dispatcher-failure close raises; preserve primary/secondary bounded outcomes and settle receipt;
   - concurrent INVOKEs each get one admission/completion receipt and inflight equals unacknowledged token count;
   - multiple STOP callers share one close claim; application.close called exactly once;
   - multiple close_all callers join one owner-wide barrier receipt;
   - START racing close_all is either admitted before barrier and covered or rejected after barrier;
   - callback never returns: receipt remains pending; no timeout fabricates terminality.

2. tests/test_supervisor_lifecycle_export.py
   - canonical AppInstanceRef object reused by lifecycle event, snapshot, token and receipt;
   - terminal receipt only after START/INVOKE/CLOSE obligations acknowledged;
   - FAILED close failure terminal only after callback returns/raises and preserves cleanup-failure classification;
   - close_all QUIESCENT receipt covers every retained canonical generation and is shared by repeated callers;
   - event journal GAP does not affect authoritative receipts;
   - uint64 exhaustion fails closed without wrap/reuse.

3. tests/test_owner_mutation.py
   - Protocol v2 structurally declares concrete mandatory();
   - duplicate stable intent yields one executor and execute=False joiners;
   - execute=False caller rechecks exact Graph receipt and retries while pending;
   - ordinary waiter/mandatory intent quiescence remains fail-closed;
   - no Graph Condition → Gate order and no callbacks/waits under Gate.

### New focused files only if needed

4. tests/test_graph_lifecycle_receipts.py — pure neutral token/receipt validation, immutability, identity, sequence exhaustion and bounded failure classification.
5. tests/test_graph_callback_observation.py — BEGIN/END ordering, all six call sites, observer loss/failure/exception transparency, no arbitrary argument/result retention.
6. tests/test_probe_observer_lifetime.py — provider lifetime guard, admission close, active observer call, ring drain/snapshot/release/close ordering. Blocked until safe primitive and isolated target are approved.

Do not run the entire test suite. Later implementation acceptance must enumerate exact test node IDs and run only those files/nodes plus py_compile on exact changed Python files.

## 8. Existing coverage vs missing coverage

Existing coverage includes normal STOP idempotence and one close; STOP waiting for blocked INVOKE; close_all waiting for blocked START factory and preventing late RUNNING; normal STOP not publishing STOPPED until close returns; close exception publishes FAILED; factory/dispatcher failure lifecycle events; Gate ordinary FIFO, mandatory priority, duplicate coalescing, overflow, draining, close quiescence and non-reentrancy.

Missing coverage: both confirmed races, receipt identity/acknowledgement, multiple close_all joining, all four close paths, observer END ordering, native observer-call lifetime and provider finalization.

## 9. Six-axis minimal-cut result

| Axis | Source finding | Minimum cut |
|---|---|---|
| Import/module | No lifecycle receipt module; compatibility facade mutates class __module__ | Neutral data-only contracts; no Probe/Gate imports; preserve facades |
| Call/control | No tokens/receipts; close paths duplicated | Reservation → wrapper → completion ingress → Gate-first drain → exact receipt |
| Data/identity/revision | AppInstanceRef reconstructed; lifecycle revision unbounded and not operation/frame revision | Canonical retained ref; independent checked token/receipt/frame revisions |
| Lifecycle | Boolean close_claimed; no close completion or terminal/barrier receipt; two races | One close state machine and receipt joins independent of presentation state |
| Resource/lease/lock | No versioned Graph profile; no native observer lifetime primitive; Gate Protocol omits mandatory | Pre-reserved bounded ledger; Protocol v2; separate provider lifetime proof |
| Security/authority | No lifecycle receipts or observer seam | Host-owned receipts; observer evidence-only; app cannot acknowledge or close provider |

## 10. Readiness and exclusions

**A3.12.36 static source/API review ACCEPTED. Graph lifecycle receipt Runtime NOT READY. Probe/native provider NOT READY.**

Dependency order:
1. A3.12.37 — neutral Graph lifecycle Runtime schema/source contract readiness: finalize neutral types, canonical identity, uint64 exhaustion and bounded profile binding before Runtime edits.
2. Versioned Graph resource profile and callback cancellation/resource-handoff contract before numeric capacities or callback termination guarantees.
3. Gate Protocol v2 and Graph lifecycle integration readiness.
4. Implement Graph tokens/receipts/close claims and fix both races under exact allowlist.
5. Focused race/receipt tests.
6. Only then observer seam, observer-call lifetime primitive, optional native build/isolated CI, Probe adapter and E0.
7. Production assembly root, shared Gate injection and FramePublicationAuthority remain separate later gates.

No Runtime/test/native/build changes, tests, py_compile, package installation, native compilation, stress/benchmark/hung-callback experiment, numeric capacity selection, E0, production assembly, FramePublicationAuthority, persistence, IPC, VM, kernel, device, driver, firmware, GPU, display, audio or hardware work occurred or is authorized. No commit/push.
