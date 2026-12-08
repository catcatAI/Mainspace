# W4.15-A3.12.23 — Graph Receipt / Operation-Token / Aggregate-Profile Source Readiness Review

**Date:** 2026-12-08  
**Decision:** ACCEPTED as a source-readiness review  
**Runtime readiness:** NOT READY — no implementation allowlist  
**Reviewed sources:** runtime/graph/application_supervisor.py; runtime/owner_mutation.py; runtime/spatial_contracts.py; docs/APP_INSTANCE_FRAME_SOURCE_CAPABILITY_AND_GATE_PROTOCOL.md; docs/BOUNDED_INVOKE_COMPLETION_RECEIPT_AND_MANDATORY_DRAIN_PROTOCOL.md; docs/GRAPH_LIFECYCLE_DRAIN_STOP_CLOSE_ALL_STATE_MACHINE.md; docs/OWNER_MUTATION_GATE_PROTOCOL.md.

## 1. Executive decision

A3.12.23 confirms the required direction is coherent at the contract level, but the proposed receipt/token/profile seam is not yet an implementable bounded slice. The existing Graph source is a synchronous in-process supervisor with direct Condition-based inflight accounting. It does not expose reserved completion slots, operation tokens, terminal receipts, cooperative cancellation or Gate integration.

No Runtime/test changes are authorized by this review. Next work must freeze the minimal immutable receipt/token schemas and derive a Graph-specific bounded profile/cancellation contract before considering any source edits.

## 2. Confirmed source facts

### 2.1 Graph identity and lifecycle

- GraphApplicationSupervisor accepts max_instances in [1, 32], default 8.
- It retains at most 256 lifecycle records and has a 256-event bounded deque. It backpressures new START when the retained record cap is reached; no terminal-record retirement path was found.
- Each _Instance has generation=1, lifecycle_revision, inflight, error, close_claimed and stop_requested. It has no operation-token sequence, completion ledger, terminal receipt, close-completion receipt, capability or cancellation object.
- _publish_lifecycle_locked() creates a new AppInstanceRef on each event. lifecycle_snapshot() independently creates another AppInstanceRef. This violates the exact canonical object-retention requirement in A3.12.19.
- _source_revision is a Python integer incremented without an explicit positive uint64 exhaustion guard. It is supervisor-wide lifecycle revision, not a per-operation token or frame-source revision.
- START reserves STARTING under Condition, runs factory/validation outside Condition, then finalizes under Condition. No operation token fences late finalization.
- Factory failure publishes FAILED under Condition and notifies; there is no immutable start receipt.
- Factory success after _closed/stop_requested publishes STOPPING, then calls application.close() outside Condition, and later publishes STOPPED/FAILED. That close path does not claim close_claimed or publish a callback-completion receipt.
- Concurrent STOP callers can observe STOPPING while the factory cancellation path is already closing an application that was never assigned to instance.application. A second STOP may see no application and publish STOPPED before the first close callback returns. This is a concrete close ownership/terminalization race.
- stop() waits for STARTING/inflight under Condition, claims close through close_claimed, calls close outside Condition and publishes STOPPED/FAILED. close_claimed does not distinguish CLAIMED/RUNNING/COMPLETED/FAILED.
- invoke() increments inflight under Condition, calls dispatcher outside Condition, then decrements directly under Condition. It has no per-invocation identity, pre-reserved completion slot, exact-once receipt or bounded per-instance concurrency cap.
- Dispatcher exception publishes FAILED only if state was RUNNING, decrements inflight, may claim close and invokes close outside Condition. A concurrent STOP can therefore affect final outcome without a stable per-invocation receipt.
- close_all() sets _closed, snapshots instance IDs and calls stop() sequentially. There is no atomic owner-wide STOP/revocation barrier receipt.

### 2.2 Gate

- OwnerMutationGateConfig requires finite acquisition timeout, hold deadline, ordinary waiter capacity and mandatory intent capacity; mandatory capacity defaults to 33.
- Concrete OwnerMutationGate implements hold(), mandatory(intent), deadline_exceeded(), begin_draining() and close().
- OwnerMutationGateProtocol declares only hold() and deadline_exceeded(); protocol v2 requires mandatory(intent). This is a real declaration/API mismatch.
- mandatory duplicate semantics are leader=True, duplicate waits for the same key to disappear then returns False. No receipt query or quiescence snapshot exists on the protocol.
- Gate does not expose a stable operation receipt, cancellation primitive or domain-specific drain state. Graph must supply those in its own owner ledger.
- No production composition root was found in the reviewed Graph/Gate sources to inject the exact same Gate into Graph and FramePublicationAuthority.

### 2.3 AppInstanceRef and operation tokens

- AppInstanceRef is frozen/slotted and validates non-empty IDs plus positive integer generation; it does not enforce uint64 upper bound.
- Existing Graph instance generation is currently fixed at 1 for newly generated random instance IDs. There is no restart/reuse operation-token lifecycle.
- No Graph LifecycleOperationToken, START/STOP token, InvokeAdmissionReceipt, InvokeCompletionReceipt, CloseCompletionReceipt, InstanceTerminalReceipt or CloseAllBarrierReceipt type was found in runtime.
- A3.12.19's exact-object retention requirement is currently unmet.
- The documents describe receipt contents and ordering, but exact immutable Python schemas, equality/idempotency rules, payload/result retention, slot ownership and sequence exhaustion behavior are not yet frozen.

### 2.4 Resource profile and cancellation

- No Graph-specific versioned aggregate resource profile artifact or measured evidence was found.
- Existing max_instances=32 is an active-instance count, not a max_inflight_per_instance value.
- Existing 256 lifecycle record/event bounds do not bound invoke arguments, result payloads, pending completion receipts, exception diagnostics, dispatcher execution time or close callback duration.
- The compositor aggregate profile plan is a different resource domain. It cannot be reused as a Graph invocation profile.
- No factory/dispatcher cancellation token, cancellation callback protocol, bounded termination guarantee or callback join contract exists in Graph runtime.
- Other runtime subsystems have domain-specific cancellation patterns, but none is a generic, safe contract for arbitrary Graph factory/dispatcher callbacks. Reusing an unrelated cancellation type would conflate ownership and semantics.
- Without cooperative cancellation/termination, a blocked factory/dispatcher/close callback can keep STOP/close_all pending indefinitely. A timeout cannot safely decrement inflight or claim quiescence.

## 3. Defect and gap classification

### Confirmed defects / races
1. STARTING cancellation close path bypasses close_claimed and has no callback completion receipt; concurrent STOP can publish STOPPED while close is still running.
2. Canonical AppInstanceRef object identity is not retained; event and snapshot projections reconstruct values.
3. OwnerMutationGateProtocol omits mandatory(), despite concrete implementation and frozen v2 contract requiring it.
4. Dispatcher failure and STOP outcomes are represented by mutable state/inflight counters, not exact invocation receipts; final precedence cannot be audited per accepted call.

### Confirmed missing capabilities
1. No operation-token fencing for START, INVOKE, STOP, close callback or close_all.
2. No bounded per-instance invoke admission cap or pre-reserved completion ledger.
3. No immutable close/terminal/close_all receipt types.
4. No cooperative cancellation interface for factory/dispatcher/close callback.
5. No FramePublicationAuthority and no shared Gate assembly root.

### Coverage gaps
1. No tests can assert exact receipt acknowledgement or token stale-finalizer rejection because those APIs do not exist.
2. Existing Graph tests cover current synchronous behavior, not the A3.12.21/22 receipt protocol or mandatory drain races.
3. No measured worst-case memory/work/hold-time evidence exists for a Graph receipt ledger.

### Accepted limitations
- Current Graph is in-process only and does not manage OS processes. This is not a defect in the present bounded prototype.
- No forced cancellation is promised for arbitrary Python callbacks. Until a cooperative contract exists, indefinite pending shutdown must remain visible rather than falsely acknowledged.

## 4. Minimal acyclic implementation cut

The minimal dependency order is:

1. **Neutral schema only:** immutable operation tokens, invoke admission/completion receipts, close callback receipt, per-instance terminal receipt and close_all barrier receipt; explicit owner/generation identity and uint64 sequence exhaustion behavior. No imports from Graph implementation or Gate implementation.
2. **Graph-specific resource/cancellation contract:** versioned profile with finite per-instance inflight cap, bounded drain batch, receipt/result/diagnostic byte budgets, aggregate worst-case across max_instances, and explicit cooperative cancellation/termination semantics.
3. **Gate protocol v2 declaration:** structural mandatory(intent) signature and documented duplicate/execute=False retry semantics. Add quiescence observation only if a concrete owner contract demonstrates it is required; do not widen Gate with speculative Graph state.
4. **Graph lifecycle integration:** exact AppInstanceRef retention; Gate injection; START/INVOKE/STOP/close/close_all phase operations with operation tokens and bounded reserved slots. External callbacks/waits remain outside Gate and Condition.
5. **FramePublicationAuthority and assembly:** capability activation/revocation and frame revision ownership after Graph contract is stable; production root injects one exact Gate instance.
6. **Focused tests:** only after the above API and profile are frozen; exact files and test cases must be named in the implementation allowlist.

Do not implement receipt schemas in the Graph module first and later extract them; that would create avoidable import/data ownership cycles. Do not implement FramePublicationAuthority before canonical AppInstanceRef and capability lifecycle exist.

## 5. Runtime readiness matrix

| Prerequisite | Source status | Decision |
|---|---|---|
| Canonical AppInstanceRef retention | Reconstructed in event/snapshot paths | NOT READY |
| Lifecycle operation-token owner | Absent | NOT READY |
| Per-invocation admission/completion receipts | Absent | NOT READY |
| Bounded invocation ledger/slot reservation | Absent | NOT READY |
| Close callback claim/completion receipt | Boolean claim only; START cancellation bypasses it | NOT READY |
| Per-instance terminal and close_all receipts | Absent | NOT READY |
| Gate protocol v2 mandatory declaration | Concrete method exists; Protocol omits it | NOT READY |
| Shared Gate injection root | Absent in reviewed source | NOT READY |
| Graph aggregate resource profile | No artifact/measurements | NOT READY |
| Cooperative cancellation/termination | No Graph callback contract | NOT READY |
| FramePublicationAuthority | Absent | NOT READY |

## 6. Validation

- Static inspection only; no source files modified.
- No py_compile or pytest executed.
- No broad test invocation.
- No Runtime/test allowlist issued.
- No hardware, kernel, driver, VM, device, persistence, IPC or external callback execution performed.
- No commit/push/reset/rebase/checkout/clean.

## 7. Acceptance and next candidate

A3.12.23 is ACCEPTED as a source-readiness review, not as implementation readiness.

**NEXT CANDIDATE:** W4.15-A3.12.24 — Neutral Graph Lifecycle Receipt / Operation-Token Schema and Bounded Resource-Cancellation Contract (documentation-only). Freeze exact schemas, idempotency/equality rules, result retention and bounded slot ownership; define the profile fields and cancellation semantics without inventing numeric values. After that, a separate evidence-backed profile measurement task is required before Runtime implementation can be reconsidered.
