# Graph Lifecycle Drain / STOP / close_all State-Machine Reconciliation

**Work package:** W4.15-A3.12.22  
**Status:** ACCEPTED — documentation-only state-machine reconciliation; Runtime implementation NOT READY  
**Date:** 2026-12-08  
**Parents:** docs/GRAPH_APPLICATION_LIFECYCLE_GATE_PHASE_CONTRACT.md; docs/BOUNDED_INVOKE_COMPLETION_RECEIPT_AND_MANDATORY_DRAIN_PROTOCOL.md; docs/APP_INSTANCE_FRAME_SOURCE_CAPABILITY_AND_GATE_PROTOCOL.md; docs/OWNER_MUTATION_GATE_PROTOCOL.md.

## 1. Purpose and source-grounded findings

This contract reconciles STARTING cancellation, STOP ownership, close callback completion, failure precedence, immutable per-instance terminal receipts, and close_all barrier semantics before any Runtime allowlist.

Source review of runtime/graph/application_supervisor.py confirms:
- STARTING is reserved under the Condition; factory runs outside it; concurrent STOP sets stop_requested and waits.
- Factory failure currently publishes FAILED without reconciling a concurrently requested STOP.
- Successful factory completion checks _closed/stop_requested, then performs close outside the Condition; close completion has no distinct receipt.
- _claim_close_locked sets close_claimed before callback; callback-in-progress and callback-completed are not separately represented.
- INVOKE increments/decrements inflight directly under the Condition; no admission/completion receipt ledger exists.
- Concurrent STOP callers wait on STOPPING + close_claimed, but have no exact per-caller obligation receipt.
- close_all sets _closed, snapshots instance IDs, and calls stop sequentially. It has no owner-wide barrier receipt or aggregate quiescence proof.
- GraphApplicationSupervisor has no Gate injection, lifecycle operation tokens, frame capability runtime, or FramePublicationAuthority.
- OwnerMutationGate coalesces an outstanding mandatory key: one caller executes; same-key callers wait and receive execute=False after that intent disappears. execute=False is not acknowledgement.

## 2. Canonical lifecycle state machine

Canonical lifecycle states remain STARTING, RUNNING, STOPPING, FAILED and STOPPED. STOP_REQUESTED is a sticky obligation, not a sixth externally published state.

| From | To | Trigger | Required condition |
|---|---|---|---|
| absent | STARTING | START reservation | ordinary admission; supervisor open; capacity reserved |
| STARTING | RUNNING | successful factory finalization | exact start token current; no stop request; supervisor not closing |
| STARTING | STOPPING | STOP/close_all wins before factory finalization | sticky stop request; no capability activation |
| STARTING | FAILED | factory/validation failure | exact start token current; terminal failure recorded |
| RUNNING | STOPPING | STOP/close_all | mandatory transition; revoke capability before Gate release |
| RUNNING | FAILED | dispatcher failure | completion receipt acknowledged under mandatory drain; revoke before Gate release |
| STOPPING | STOPPED | close obligation completed successfully | no active invocation; close callback absent or succeeded; no failure outcome |
| STOPPING | FAILED | invocation/start/close failure | failure receipt acknowledged; callback completion settled |
| FAILED | STOPPED | prohibited | FAILED is terminal |
| STOPPED | any | prohibited | terminal and immutable |

Lifecycle state and cleanup obligation are distinct dimensions:
- lifecycle_state: STARTING/RUNNING/STOPPING/FAILED/STOPPED;
- start_outcome: PENDING/SUCCEEDED/FAILED/CANCELLED_BEFORE_ACTIVATION;
- close_state: NOT_REQUIRED/NOT_CLAIMED/CLAIMED/RUNNING/COMPLETED/FAILED;
- stop_obligation: NONE/PENDING/ACKNOWLEDGED;
- invocation ledger: bounded active tokens and completion receipts;
- owner close barrier: NOT_REQUESTED/PENDING/ACKNOWLEDGED.

These are conceptual typed fields, not authorization to add ad hoc booleans or unbounded lists. Exact immutable schemas must be frozen before implementation.

## 3. STARTING cancellation and factory completion

START reservation creates one exact instance generation and immutable start operation token. The factory runs without Gate or Graph Condition.

STOP or close_all during STARTING:
1. Publishes one sticky stop request against the exact instance generation.
2. Prevents any later RUNNING transition or capability activation.
3. Does not claim close while the factory may still be constructing the application.
4. Waits outside Gate until the factory publishes its exact terminal start receipt.

Factory success after cancellation:
1. Under mandatory per-instance drain, revalidate exact start token and sticky stop request.
2. Retain the newly created application only as cleanup input; never publish RUNNING or activate a frame capability.
3. Publish/acknowledge start outcome CANCELLED_BEFORE_ACTIVATION and make the close obligation claimable.
4. The single close claimant invokes application.close() outside Gate and Condition.
5. Record callback completion and then publish STOPPED, unless callback failed; callback failure produces FAILED.

Factory failure:
- Publish start outcome FAILED exactly once.
- If no STOP request exists, lifecycle becomes FAILED.
- If STOP already won, lifecycle remains STOPPING while the start failure is retained as primary diagnostic; no application exists to close, so close_state becomes NOT_REQUIRED and terminal lifecycle settles to FAILED.
- A later factory completion cannot overwrite an already settled start receipt.

A STOP waiter waits on the exact start/stop receipt, not merely a state predicate that another generation could satisfy. No timeout may invent factory completion while factory code is still running.

## 4. STOP ownership and close callback state

Exactly one per-instance owner may claim application.close() for one AppInstanceRef generation.

The mandatory per-instance drain transaction:
1. Gives STOP/revocation priority over normal completion receipts.
2. Moves RUNNING to STOPPING and revokes the exact frame capability before releasing Gate.
3. Marks STARTING cancellation sticky without pretending the factory has completed.
4. Acknowledges each eligible invocation completion exactly once and decrements inflight exactly once.
5. Makes close claimable only when start outcome is settled, inflight is zero, and an application exists.
6. Atomically changes close_state NOT_CLAIMED to CLAIMED and records one immutable close-operation token.

The callback owner:
- invokes application.close() outside Gate and Condition;
- publishes exactly one immutable CloseCompletionReceipt (SUCCEEDED or FAILED) to its pre-reserved per-instance slot;
- requests the same stable mandatory per-instance drain intent;
- retries after execute=False until its exact receipt is acknowledged.

The drain leader acknowledges the close receipt exactly once and sets close_state COMPLETED or FAILED. Only after that acknowledgement may the lifecycle terminal receipt be published. A second STOP caller never calls close again; it waits for the same close/terminal receipts.

If application.close() raises:
- close_state becomes FAILED and the callback is never retried automatically;
- lifecycle becomes FAILED unless already FAILED;
- the original failure remains primary; close failure is retained as a secondary bounded diagnostic;
- cleanup failure cannot cause a second callback claim or false STOPPED result.

No Gate or Condition is held during callback execution. No caller waits for callback completion while holding Gate.

## 5. Failure precedence and monotonicity

Normative precedence:
1. Revocation/STOPPING is monotonic and immediate. Once STOPPING commits, late successful factory/dispatcher results cannot restore RUNNING or reactivate a capability.
2. The first eligible failure serialized by the owner drain is primary. Later cleanup failures are secondary.
3. STOP wins the intermediate lifecycle state over a later dispatcher failure. If STOPPING commits first, a dispatcher failure is still recorded and makes the final terminal lifecycle FAILED; a successful late dispatcher completion cannot alter terminal outcome.
4. Close failure is terminal failure and cannot be hidden by prior successful work.
5. FAILED never transitions to STOPPED. Successful cleanup after FAILED changes only cleanup state.
6. Terminal receipt is immutable. Repeated STOP/close_all calls observe the same receipt and cannot rewrite outcome or diagnostics.

Primary failure selection is deterministic: first failure receipt accepted by the serialized owner drain wins; later failures are bounded secondary diagnostics in stable invoke_sequence order. Never retain arbitrary exception objects or tracebacks in the owner ledger.

## 6. Per-instance terminal receipts

Each instance generation has one immutable terminal receipt, published once after:
- start outcome is settled;
- every accepted invocation token is acknowledged and inflight is zero;
- STOP/revocation obligation is acknowledged when requested;
- close callback is NOT_REQUIRED or its completion receipt is acknowledged;
- no per-instance drain obligation remains pending.

The receipt includes contract version, exact supervisor owner/generation, exact AppInstanceRef, final lifecycle state, final lifecycle revision, start outcome, close outcome, primary failure classification/digest if any, and monotonic completion sequence. It contains no mutable application, dispatcher, args, results, exception object, or runtime handle.

A caller's successful return requires acknowledgement of its exact obligation receipt. Observing STOPPED/FAILED in a snapshot is not a substitute for receipt identity.

## 7. close_all owner-wide barrier

close_all is a two-level operation: one owner-wide barrier followed by bounded per-instance drains.

### 7.1 Barrier claim

Under the unique owner-wide mandatory key:
- atomically close ordinary START/INVOKE admission;
- publish one immutable CloseAllOperationToken and barrier receipt;
- snapshot exact retained AppInstanceRef generations;
- set sticky stop requests for STARTING instances;
- transition RUNNING instances to STOPPING and revoke each exact capability;
- publish one fixed per-instance STOP obligation for each nonterminal instance;
- make repeated close_all calls join the same barrier receipt.

The barrier does not call public stop(), acquire per-instance Gate intents, wait, or invoke callbacks while it owns Gate.

### 7.2 Drain orchestration

After releasing owner-wide Gate:
- request each exact per-instance drain intent;
- allow INVOKE completion and close callback receipts to enter pre-reserved slots;
- process bounded batches and retry exact pending obligations after execute=False;
- wait outside Gate for factory, dispatcher and close callback completion;
- do not allocate a second close_all queue or unbounded list of per-instance retries; retained instances are already bounded by max_instances.

A repeated close_all caller observes/retries the exact owner-wide barrier receipt; it does not independently orchestrate a second stop pass.

### 7.3 Barrier completion

The owner-wide terminal receipt may be acknowledged only when every retained generation is terminal and:
- no START operation remains unsettled;
- no active invocation token or pending completion receipt remains;
- inflight equals zero for every instance;
- all requested STOP obligations are acknowledged;
- every application close callback is NOT_REQUIRED or completed exactly once;
- every per-instance terminal receipt exists;
- no per-instance mandatory drain remains outstanding.

The shared Gate must not be moved to CLOSED by Graph alone. Assembly may close it only after Graph and every other Gate owner report quiescence, ordinary waiters are absent, and mandatory intents are absent. A factory/dispatcher/callback that never returns leaves close_all visibly pending; timeout cannot fabricate quiescence.

## 8. Lost-wakeup and deadlock proof obligations

Focused tests must prove:
- START factory blocked; STOP arrives; factory success yields no RUNNING/capability and exactly one close.
- START factory blocked; close_all arrives; no new admission; factory completion is settled by exact receipts.
- START factory raises while STOP is pending; no waiter is stranded and failure precedence is deterministic.
- Multiple STOP callers race; exactly one close claim and one terminal receipt.
- STOP races INVOKE completion before/after drain snapshot; every receipt is acknowledged once.
- Dispatcher failure arrives after STOPPING; final state is FAILED, never RUNNING/STOPPED.
- Close callback blocks while duplicate STOP/close_all arrives; no duplicate callback and no Gate/Condition held while blocked.
- Close callback raises; exactly one close attempt, FAILED terminal receipt, bounded secondary diagnostic.
- Multiple close_all callers race with START and INVOKE; one barrier receipt and all exact per-instance obligations settle.
- close_all starts while Gate is DRAINING; mandatory work remains possible and ordinary admission remains rejected.
- Gate deadline stops a drain only at a safe batch boundary; remaining receipts stay pending and can be retried.
- No path holds Graph Condition while acquiring Gate; no callback/wait occurs under either lock; no nested Gate acquisition.
- Every wait predicate is tied to an exact operation/receipt and every predicate transition notifies waiters.
- Gate CLOSED is impossible while any receipt, callback, factory, invocation, per-instance drain or owner barrier remains outstanding.

## 9. Explicit unresolved implementation blockers

This reconciliation does not authorize Runtime implementation. Remaining prerequisites:
1. Versioned aggregate resource profile with max_inflight_per_instance, max_completion_drain_batch, receipt/diagnostic byte bounds, aggregate 32-instance peak, and measured Gate work/time.
2. Explicit cooperative cancellation/termination contract for factory/dispatcher/callback work that may never return. Without it, STOP/close_all may remain pending indefinitely and must expose that state.
3. Exact immutable START, STOP, close callback, per-instance terminal and close_all receipt schemas and bounded slot reservation.
4. LifecycleOperationToken sequence exhaustion policy and exact canonical AppInstanceRef retention.
5. Same-Gate FramePublicationAuthority mint/revoke primitive with no nested Gate and no reverse callback.
6. Gate Protocol v2 declaration and mandatory admission/context close-quiescence semantics — **fulfilled for the neutral Gate by A3.12.41/A3.12.42**; Graph receipt inspection and consumer integration remain unimplemented.
7. Production assembly root that injects the exact same Gate instance and coordinates global DRAINING/CLOSED.

No numeric caps are inferred. No Runtime/tests/py_compile, Gate changes, capability plumbing, host adapter, E0, persistence, IPC, VM, kernel, device, driver, firmware, GPU, display, audio or hardware work is authorized by this document.

## 10. Acceptance decision

A3.12.22 is ACCEPTED as a documentation-only reconciliation of state ownership, cancellation, close callback completion, failure precedence, terminal receipts and close_all barrier semantics.

Implementation remains NOT READY. Next work must review receipt/operation-token schemas and aggregate profile/cancellation dependencies against actual source APIs, then issue a narrow Runtime/test allowlist only after a complete acyclic cut and bounded resource proof.


## 2026-12-09 Gate Protocol v2 prerequisite update

The neutral Gate Protocol v2 prerequisite listed above is now accepted: see A3.12.41 implementation acceptance and A3.12.42 independent source/API review. This does not change the Graph Runtime NOT READY disposition. Graph still lacks lifecycle operation/receipt implementation, bounded resource profile, callback terminal/resource-handoff contracts and production assembly integration.
