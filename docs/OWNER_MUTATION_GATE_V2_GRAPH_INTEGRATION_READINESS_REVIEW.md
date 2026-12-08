# OwnerMutationGate Protocol v2 / Graph Integration Readiness Review

**Work package:** W4.15-A3.12.42  
**Date:** 2026-12-09  
**Status:** ACCEPTED — independent static source/API review; Gate v2 is ready as a neutral dependency, Graph lifecycle integration remains NOT READY  
**Review basis:** A3.12.40 contract, A3.12.41 implementation acceptance, current Runtime and exact focused tests

## 1. Decision

A3.12.41 correctly implements the bounded neutral Gate v2 contract reviewed here. Its caller-facing Protocol, mandatory admission accounting, mandatory context lifetime and fail-closed close linearization agree with A3.12.40. Existing ordinary-lane behavior, concrete low-level compatibility and CompositionFreshness aliases remain intact.

This is not Graph integration readiness. GraphApplicationSupervisor still has no Gate injection, operation-token/receipt ledger, per-instance drain service or owner-wide close_all receipt. Two previously confirmed close-callback races remain in source. Resource/callback bounds and an isolated measurement target are also absent. Therefore Graph Runtime integration is NOT READY and no Graph Runtime/test allowlist is issued by A3.12.42.

## 2. Independent Gate source/API review

### 2.1 Protocol v2

Current source: runtime/owner_mutation.py, lines 258–263.

The declared consumer surface is exactly:
- hold() -> ContextManager[OwnerMutationGateProtocol]
- mandatory(intent: Hashable) -> ContextManager[bool]
- deadline_exceeded() -> bool

The concrete contextmanager implementations may correctly retain Iterator annotations. The Protocol does not expose close, begin_draining, acquire/release, private locks, receipt storage or telemetry. No current Graph source imports or consumes OwnerMutationGateProtocol, so there is no current Graph consumer to migrate; existing compositor callers use the established Gate hold lane.

### 2.2 Admission and ticket lifetime

Current source: runtime/owner_mutation.py, lines 145–197.

- CLOSED check and mandatory_admissions increment are atomic under the Gate Condition.
- Duplicate joiners remain counted until the exact existing intent disappears and the duplicate outcome linearizes.
- Distinct-key capacity waiters remain counted through capacity waits and any subsequent duplicate wait.
- A unique ticket is installed in the intent map and queue before its admission count drops; holder promotion occurs under the same Condition.
- Exception cleanup removes only the caller's own ticket and balances its admission count in finally.
- DRAINING continues to admit mandatory work, as required for revocation and drain obligations.

### 2.3 Context and close lifetime

Current source: runtime/owner_mutation.py, lines 215–263.

- mandatory() increments mandatory_contexts before acquisition and rejects CLOSED before incrementing.
- The count spans the entire yielded body, including execute=False receipt inspection.
- A True executor releases its exact ticket before decrementing the context count.
- A False duplicate never releases the leader's ticket.
- close() checks holder, ordinary queue, mandatory queue, intent map, mandatory_admissions and mandatory_contexts under one Condition critical section. Failure is immediate and leaves DRAINING; success commits CLOSED at that linearization point.
- Repeated close after CLOSED remains idempotent.

No contradiction with A3.12.40 was found. No new Gate Runtime defect was confirmed in this static review.

### 2.4 Compatibility and test evidence

- runtime/composition_freshness.py re-exports the exact OwnerMutationGate classes and functions under legacy names; it does not wrap or fork the implementation.
- Existing Presentation/SoftwareCompositor consumers remain on hold(), preserving the ordinary lane.
- A3.12.41 acceptance's two-file Gate test set remains 26 passed.
- Independent focused recheck for A3.12.42:
  - py_compile: runtime/owner_mutation.py, tests/test_owner_mutation.py, tests/test_composition_freshness.py, runtime/graph/application_supervisor.py — PASS.
  - pytest -q tests/test_owner_mutation.py tests/test_composition_freshness.py tests/test_supervisor.py tests/test_supervisor_lifecycle_export.py — 43 passed.
- No broad test suite was run.

### 2.5 Remaining Gate test coverage gap

The Protocol test verifies the ContextManager return annotations, but only checks that the mandatory intent annotation is non-empty; it does not assert exact Hashable equivalence. This is a small test precision gap, not a source defect or reason to block Gate v2. It can be strengthened in the next relevant Gate contract regression, without changing the API.

The direct low-level acquire_mandatory() compatibility path intentionally has no context-scope lifetime after it returns False. This is an accepted A3.12.40 limitation. Future Graph/Frame consumers must use mandatory() and inspect their own exact receipts inside that context.

## 3. Graph source/API recheck

Reviewed current source:
- runtime/graph/application_supervisor.py
- runtime/spatial_contracts.py
- runtime/owner_mutation.py
- runtime/composition_freshness.py
- tests/test_supervisor.py
- tests/test_supervisor_lifecycle_export.py
- Graph lifecycle/Gate, drain, receipt and callback prerequisite contracts

### 3.1 Missing Graph integration surface

The current Graph constructor has no OwnerMutationGateProtocol parameter or exact Gate reference. START and INVOKE admissions occur under Graph Condition only. STOP and close_all do not use mandatory(). No current Graph code calls Gate mandatory() or hold().

The current _Instance retains only scalar inflight and boolean close_claimed. It has no operation tokens, pre-reserved completion slots, immutable admission/completion receipts, close-state machine, per-instance terminal receipt or owner-wide close_all barrier receipt. AppInstanceRef is reconstructed when lifecycle events and snapshots are published rather than retained as one canonical object. Owner/instance generation and source revision do not enforce the neutral uint64 exhaustion rules.

### 3.2 Callback boundaries and confirmed defects

There are six synchronous callback boundaries in the current implementation: FACTORY ×1, DISPATCHER ×1 and CLOSE ×4. The four CLOSE paths are:
1. START cancellation after a factory returns: application.close() at application_supervisor.py:271.
2. INVOKE dispatcher-failure cleanup: close at :336.
3. INVOKE completion cleanup: close at :346.
4. STOP close owner: close at :388.

They do not share one Graph-owned close execution/receipt helper.

Confirmed race G-RACE-01 — factory-cancellation close is not claimed:
- start() can observe stop_requested or supervisor closed after factory returns, publish STOPPING, then call application.close() without attaching the application to the instance or reserving close_claimed.
- Concurrent stop() can observe STOPPING with no application and no close claim, publish STOPPED and return while the factory-cancellation close callback is still executing.
- Existing tests cover close_all waiting for the factory, but do not race a concurrent stop against the late factory close callback.

Confirmed race G-RACE-02 — STOP can return before FAILED-state close completes:
- invoke() can publish FAILED, decrement inflight, claim close using the boolean close_claimed and call application.close() outside the Condition.
- Concurrent stop() waits for a claimed close only while state is STOPPING. If the state is FAILED, it sees the already-claimed callback as no application to claim, does not wait for it and can return while close is still executing.
- Existing tests cover a failing dispatcher and a close failure, but not a concurrent STOP during the FAILED-state close callback.

Additional source gaps:
- Factory metadata validation can fail after an Application object has been returned; that object is not attached or closed on this error path.
- A factory/dispatcher/close callback raising a BaseException outside Exception bypasses the current cleanup branches and can leave STARTING/inflight/close state unsettled. Callback terminal semantics need to state how all exceptional exits settle while preserving propagation.
- A factory that allocates resources and raises before returning an Application has no returned object for Graph to close; transactional rollback or a pre-reserved resource scope is still unspecified.
- close_claimed cannot distinguish CLAIMED, RUNNING, COMPLETED and FAILED.
- close_all sets _closed and calls stop sequentially, but has no shared immutable barrier receipt or concurrent-caller join semantics.

### 3.3 Existing test coverage boundary

Existing tests cover:
- STOP waits for a blocked INVOKE.
- close_all waits for a blocked START factory and prevents a late RUNNING instance.
- STOPPED is not published until the normal STOP close callback returns.
- Dispatcher and close failures are reflected in lifecycle state.

Missing tests include G-RACE-01, G-RACE-02, multiple concurrent close_all callers joining one receipt, concurrent INVOKEs settling exact per-call receipts, factory metadata failure after object creation, BaseException callback settlement, canonical AppInstanceRef identity, uint64 exhaustion, and Gate/Condition lock-order assertions.

The lifecycle event journal and snapshots are not callback-terminal receipts and cannot substitute for an owner-wide quiescence proof.

## 4. Dependency and readiness decision

Gate v2 is a cleared neutral dependency. The next Graph implementation cut is still blocked by prerequisites that cannot be solved by adding Gate calls alone:

1. Establish a disposable isolated E0 target and prove its no-op process/resource teardown controls. No workload or hung-callback experiment is authorized before this gate.
2. Freeze callback terminal/resource-handoff semantics, including factory rollback before return, metadata-validation cleanup, exception precedence, cooperative cancellation checkpoints and the fact that in-process callbacks cannot be force-killed safely.
3. Measure and independently accept one versioned GraphLifecycleResourceProfile on that target. It must bound active INVOKE tokens, completion slots/batches, receipts, diagnostics, callback resources and aggregate Gate/Graph memory. Existing max_instances=32, default 8 and 256 retained record/event values are source facts, not a measured profile.
4. Only then issue the narrow Graph Runtime/test allowlist: neutral schema binding; canonical AppInstanceRef retention; operation tokens/receipts and bounded per-instance ledger; one close helper/state machine for all four close paths; Gate v2 phase integration; close_all barrier receipt; exact race/lock-order tests.
5. Add callback observation/Probe and FramePublicationAuthority/production assembly only after Graph terminal receipts and their independent lifecycle proof are accepted. These remain separate gates.

No numeric capacity, callback deadline, cancellation guarantee or hard-termination claim is inferred here.

## 5. Issue classification

### Confirmed defects / races
- G-RACE-01 factory-cancellation close can overlap a false STOPPED publication.
- G-RACE-02 FAILED-state close can outlive a concurrent STOP return.
- Returned Application metadata-validation failure can leave the object unclosed/unowned.
- BaseException callback exits can bypass current settlement code.

### Missing capabilities / contracts
- Graph Gate injection and phase-based lifecycle integration.
- Operation tokens, exact completion receipts, bounded per-instance ledger and owner-wide close_all receipt.
- Close callback state machine and shared close execution helper.
- Factory rollback and resource-handoff acknowledgement.
- Cooperative cancellation semantics and isolated target.
- Measured aggregate GraphLifecycleResourceProfile.
- Canonical AppInstanceRef retention and uint64 exhaustion enforcement.

### Coverage gaps
- The exact race tests and receipt/identity/lock-order matrix listed in section 3.3.
- Exact Hashable annotation assertion in the Gate Protocol test.

### Accepted limitations
- Gate remains in-process synchronization, not a callback supervisor, durable receipt store, cancellation mechanism or sandbox.
- A callback that never returns can leave Graph shutdown pending indefinitely; timeout cannot fabricate completion.
- No Graph/Frame/Compositor Runtime integration, native probe, E0 workload, hardware or bottom-layer operation was performed.

## 6. Acceptance boundary and next work

A3.12.42 is ACCEPTED for independent Gate v2 source/API review and Graph integration boundary reconciliation only. Gate v2 is ready for a future consumer; Graph Runtime remains NOT READY.

The next dependency is W4.15-A3.12.43 — Disposable E0 Measurement Target Availability and No-op Control-Plane Readiness Review (documentation-only/static discovery). It may inspect existing runner/CI/host isolation evidence and define the target admission checklist. It must not provision a VM/container/runner, install packages, run stress/hung-callback workloads, choose numeric quotas or alter the development host. Any actual target provisioning and workload execution requires a separate approved plan.

No commit or push.
