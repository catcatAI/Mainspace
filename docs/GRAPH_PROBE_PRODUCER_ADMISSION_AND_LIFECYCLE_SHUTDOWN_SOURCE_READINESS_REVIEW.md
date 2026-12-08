# Graph Probe Producer Admission / Lifecycle Shutdown — Source-Readiness Review

**Work item:** W4.15-A3.12.34  
**Status:** ACCEPTED — static source-readiness review; adapter/ring/Graph implementation NOT READY  
**Date:** 2026-12-08

## 1. Scope

Review A3.12.33's producer-admission/quiescence handshake against the accepted fixed-capacity observation-ring design, actual GraphApplicationSupervisor callback/lifecycle source, accepted Graph STOP/close_all and INVOKE completion receipt contracts, and selected existing supervisor tests.

Static review only. No Runtime/tests/native/build edits, tests, py_compile, stress, callback-hang experiment, target provisioning, numeric capacity selection or Graph/Gate integration.

## 2. Exact callback boundary inventory

Reviewed runtime/graph/application_supervisor.py.

| Callback kind | Source site | Invocation location | Existing lifecycle protection |
|---|---|---|---|
| FACTORY | start() factory call | Outside Graph Condition | STARTING reservation only; no operation token/terminal receipt |
| DISPATCHER | invoke() dispatcher call | Outside Graph Condition | inflight += 1 under Condition; decremented directly on return/raise |
| CLOSE-1 | start() factory-cancellation cleanup | Outside Graph Condition | No close claim/state/receipt; app not installed in instance |
| CLOSE-2 | invoke() dispatcher-exception cleanup | Outside Graph Condition | Boolean close_claimed; no close completion receipt |
| CLOSE-3 | invoke() dispatcher-success cleanup after FAILED | Outside Graph Condition | Boolean close_claimed; no close completion receipt |
| CLOSE-4 | stop() | Outside Graph Condition | Boolean close_claimed; STOP caller publishes terminal state after callback |

There are six callback invocation boundaries: one factory, one dispatcher, and four close call sites. All six need BEGIN/END coverage if callback observation is ever implemented. A shared close helper is not present.

No observer parameter/protocol, ring, producer admission gate, callback wrapper, operation token, completion receipt, or terminal receipt exists in Runtime. No observation/probe source files exist in the current runtime/tests inventory.

## 3. Source-grounded shutdown findings

### 3.1 Existing useful linearization point

start() reserves a STARTING instance under the same Graph Condition used by close_all() to set _closed and snapshot retained instance IDs.

Therefore:
- a START reservation that commits before _closed = True is included in close_all's retained-instance snapshot;
- a START arriving after _closed = True is rejected;
- factory execution remains outside the Condition.

This gives a useful admission-close ordering point for START, but it is not an immutable close_all barrier receipt and does not prove callback completion.

### 3.2 Confirmed START-cancellation / close race

In start(), a factory that succeeds after stop_requested or _closed is observed transitions the instance to STOPPING under the Condition, then calls application.close() outside the Condition. That newly created application is not first installed in instance.application, and this path does not set close_claimed.

A concurrent stop() waiter wakes when STARTING ends. It can observe STOPPING, see inflight == 0, call _claim_close_locked() which returns None because instance.application is None, and publish STOPPED while the factory-cancellation application.close() callback is still running.

This is a concrete false-terminal race. It directly invalidates any use of current STOPPED/FAILED snapshots or close_all() return as proof that every close callback has returned. The A3.12.22 contract already describes the required fix: reserve one exact close claim before releasing the owner transition, keep callback RUNNING distinct from COMPLETED, and publish terminal receipt only after the exact close completion receipt is acknowledged.

### 3.3 Confirmed dispatcher-failure close-join gap

When invoke() settles the last inflight call in FAILED, it may claim close and execute application.close() outside the Condition. A concurrent stop() observing FAILED waits for inflight to reach zero, but its special wait for close_claimed is restricted to state == STOPPING. It may therefore return while the already-claimed close callback is still executing.

The boolean close_claimed cannot distinguish CLAIMED/RUNNING/COMPLETED/FAILED and no exact close-completion receipt is available to join. This is another reason current stop()/close_all() return is not an authoritative callback-quiescence proof.

### 3.4 INVOKE and START completion are not receipt-backed

- INVOKE admission increments inflight under Condition, calls dispatcher outside, and decrements directly in each return/raise branch. There is no per-call admission token, pre-reserved completion slot, immutable completion receipt or exact acknowledgement.
- START factory result/failure is finalized under Condition but has no exact operation token or terminal start receipt. STOP can set stop_requested, but cannot await a stable immutable start receipt.
- close_all() sets _closed, snapshots IDs and calls stop() sequentially. It has no owner-wide barrier token/receipt and no aggregate terminal receipt.
- lifecycle_snapshot() reconstructs AppInstanceRef values rather than returning canonical retained references. The lifecycle event journal is a bounded diagnostic stream, not a completion ledger.

These are existing design gaps already captured by A3.12.18–A3.12.25; this review does not propose local fixes or a second lifecycle authority.

## 4. Observation-ring producer admission feasibility

A3.12.29 requires non-blocking producer-lock acquisition, drop-on-contention/full, an independent native atomic loss counter, and a host drainer outside Graph/owner locks.

A3.12.31's proposed native counter contains only loss_count and loss_accounting_incomplete, with create_counter, try_record_drop, snapshot, and close_counter. It does not provide a producer-admission gate, active-producer count, producer lease, or close-vs-producer handshake.

A3.12.33 introduced a fixed producer admission gate and bounded active-producer count as requirements, but did not identify an implementation primitive. A Python integer protected by the ring's producer lock cannot count producers that fail to acquire that lock; those failed producers still call the native drop counter. A separate Python lock/counter would violate the callback non-blocking/portable-atomic constraint and would not close the native object-lifetime race. The current two-field native API therefore does not implement the newly stated producer admission token.

This is a contract gap, not permission to add a guessed native counter or another lock. It must be resolved by the lifecycle proof below or by a separately reviewed native API extension with explicit close/use semantics.

## 5. Minimal safe shutdown proof — lifecycle first, observation second

The smallest acyclic and evidence-sound ordering is:

1. **Close Graph ordinary admission.** An owner-wide close_all barrier must atomically reject new START and INVOKE admissions. Existing START reservations and INVOKE admissions remain represented by exact operation tokens.
2. **Settle every admitted START.** Every factory returns/raises and publishes one exact terminal start receipt. A factory result after cancellation cannot activate RUNNING/capability; if it created an application, one unique close claim is reserved before releasing the Graph owner transition.
3. **Settle every admitted INVOKE.** Every accepted dispatcher invocation publishes exactly one completion receipt into its pre-reserved slot. The mandatory drain acknowledges it exactly once and decrements inflight exactly once. No timeout fabricates completion.
4. **Settle every CLOSE.** Each close callback has one unique close-operation token and exactly one completion receipt. No instance terminal receipt is published while close is CLAIMED/RUNNING or its receipt remains unacknowledged.
5. **Publish exact per-instance terminal receipts and owner-wide close_all barrier receipt.** The owner-wide receipt is acknowledged only when all retained generations are terminal, all admitted START/INVOKE tokens are settled, inflight is zero, all close callbacks are completed/not-required, and no per-instance drain remains.
6. **Only then close observation admission.** The Graph receipt must be ordered after the corresponding observer END write. Thus terminal receipt acknowledgement proves no Graph callback boundary can still write an event for that run. The observer gate is a final defensive seal, not a substitute for Graph shutdown.
7. **Drain/reconcile the ring, take final native snapshot, then close provider.** Since the lifecycle proof establishes no remaining producer callback, no separate active-producer counter is required for correctness. The provider object remains owned until this proof and final snapshot complete.

The observer BEGIN must be emitted after callback admission is accepted and before entering the external callback. Observer END must be emitted after callback return/raise and before the corresponding Graph completion/close receipt is published. If either event cannot be recorded, loss accounting marks evidence incomplete; lifecycle completion remains unaffected.

If the project still requires an independent observer-producer count for defensive verification, its atomic admission/close handshake must be specified and implemented in the native provider itself (or another independently reviewed target primitive). It cannot be inferred from the current two-atomic loss counter API. This is optional redundancy, not the primary quiescence proof.

## 6. Required failure semantics

- Graph lifecycle receipt missing/pending: observer admission must remain open or the run must be marked incomplete; no final evidence claim.
- Callback or close callback never returns: Graph terminal receipt remains pending; no observer quiescence claim; no timeout-generated completion.
- Observer admission closed before Graph terminal proof: any later callback event is omitted and the run is permanently incomplete.
- Ring producer lock contention/full: callback proceeds; drop accounting occurs once; if drop accounting itself fails, evidence is unavailable/incomplete.
- Provider close attempted before Graph terminal proof/final snapshot: reject close; never free storage while callback code may still use it.
- Forced disposable-target destruction: target disposal is not callback completion and cannot produce complete evidence.

## 7. Existing test coverage and gaps

Reviewed tests/test_supervisor.py and tests/test_supervisor_lifecycle_export.py.

Existing focused coverage includes:
- STOP waits for a blocked INVOKE to finish;
- close_all waits for a blocked START factory and prevents late RUNNING;
- STOPPED is not published until the ordinary STOP close callback returns;
- close failure publishes FAILED;
- repeated STOP is idempotent in the simple sequential case.

Missing tests for the confirmed gaps:
- factory-cancellation close callback blocked while concurrent STOP/close_all runs; no STOPPED/terminal receipt before close returns;
- dispatcher-failure cleanup close blocked while concurrent STOP/close_all joins the exact close receipt;
- multiple close_all callers join one owner-wide barrier receipt;
- BEGIN/END event ordering relative to START/INVOKE/CLOSE terminal receipt publication;
- observer admission closure only after all Graph callback terminal receipts;
- final drain and provider close rejected while any lifecycle receipt/callback remains pending;
- observer loss/failure does not change Graph callback result, exception, lifecycle or close behavior.

No tests were run in this static review.

## 8. Minimal dependency cut and future allowlist

The correct next implementation order is not to implement the adapter's producer count independently. It is:

1. Complete the neutral Graph lifecycle operation/receipt schemas and versioned aggregate resource/cancellation contract (A3.12.19–A3.12.25 design lineage).
2. Implement and accept Gate Protocol v2 plus Graph START/INVOKE/STOP/close/close_all receipt machinery under a separately reviewed exact Graph/Gate allowlist.
3. Prove the two close races above are closed with deterministic event/barrier tests.
4. Add the Graph-local observer/ring only after lifecycle callback boundaries have an exact receipt order. The observer END record must precede the corresponding Graph terminal receipt.
5. Implement host-side adapter/quiescence using the owner-wide Graph terminal receipt as the primary proof. Add a native active-producer protocol only if a separate source review demonstrates it is still necessary.
6. Only then consider isolated CI provider build and E0 workload measurement.

### Future test candidates (not authorized now)

- tests/test_supervisor.py: exact factory-cancellation/STOP close race; dispatcher-failure close join; multiple close_all callers; exact terminal receipt barriers.
- New narrowly scoped observation-ring tests (filename not frozen): disabled no-op, six call-site pair coverage, contention/full/drop, callback transparency, drain sequence/pairs, Graph-receipt-before-finalize ordering, provider close rejection while Graph obligations remain.

No existing test file is authorized for modification by A3.12.34. The future allowlist must be frozen after Graph receipt/Gate API source review and must not expand to unrelated supervisor or Graph tests.

## 9. Disposition

**A3.12.34 static review: ACCEPTED. Adapter/ring/Graph implementation: NOT READY.**

Confirmed defects:
- factory-cancellation close race can publish STOPPED before application.close() returns;
- dispatcher-failure close claimant is not reliably joined by concurrent STOP;
- no exact Graph operation/terminal receipts exist to prove all callback boundaries have ended.

Design gaps:
- A3.12.33's producer admission token/count has no backing primitive in A3.12.31's native API;
- current Graph close_all return/snapshot and lifecycle event journal are not authoritative quiescence receipts.

Accepted boundary:
- all six callback sites remain outside Graph Condition;
- no observer may change callback semantics or make Graph shutdown wait for telemetry;
- no timeout may fabricate callback termination;
- final evidence requires Graph-owned callback/close completion proof before observer admission closure and final drain.

No Runtime/test/native/build files changed; no tests/py_compile/stress, package installation, numeric caps, target provisioning, Graph/Gate integration, hardware/device/kernel/VM operation, commit or push.

**Next candidate:** W4.15-A3.12.35 — Graph Lifecycle Receipt / Callback-Terminal Proof Schema Reconciliation (documentation-only). Reconcile the existing neutral operation-token, mandatory-drain, close_all barrier and aggregate-profile contracts into one exact proof surface consumed by the probe adapter. Resolve whether observer producer accounting is redundant once Graph terminal receipts order after all callback END writes. No Runtime/native/build implementation, tests, numeric capacities or Gate/Graph integration.
