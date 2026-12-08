# W4.15-A3.12.22 — Graph Lifecycle Drain / STOP / close_all State-Machine Reconciliation

**Date:** 2026-12-08  
**Decision:** ACCEPTED — documentation-only  
**Runtime implementation:** NOT READY  
**Primary contract:** docs/GRAPH_LIFECYCLE_DRAIN_STOP_CLOSE_ALL_STATE_MACHINE.md

## Scope

Reconciled STARTING cancellation, STOP ownership, close callback completion, failure precedence, immutable per-instance terminal receipts, owner-wide close_all barrier and quiescence conditions. Compared the contract with runtime/graph/application_supervisor.py and runtime/owner_mutation.py.

## Confirmed source facts

- START factory runs outside the Condition; concurrent STOP sets stop_requested and waits.
- Factory exception currently publishes FAILED directly, without an explicit START receipt or coordinated STOP outcome.
- Successful factory after cancellation performs close outside the Condition, but has no distinct callback-completion receipt.
- close_claimed only records claim; callback-running/completed state is not explicit.
- invoke() still performs direct inflight accounting under Condition, with no reserved admission/completion slots.
- stop() waits on predicates and calls close outside Condition, but concurrent callers do not share exact immutable obligation/terminal receipts.
- close_all() sets _closed, snapshots IDs and calls stop() sequentially; there is no owner-wide barrier receipt or aggregate quiescence proof.
- Gate mandatory duplicate callers wait for the same intent to disappear and return False; this cannot be treated as acknowledgement.

## Reconciliation decisions

1. STOP_REQUESTED is a sticky obligation, not a lifecycle state.
2. STARTING cannot activate a frame capability after STOP/close_all wins. Factory completion must settle before its created application can be closed.
3. One per-instance owner claims close exactly once. Claim, callback execution, callback completion and terminal acknowledgement are distinct phases.
4. Callback and factory/dispatcher work execute outside Gate and Condition. Waits also execute outside Gate.
5. FAILED and STOPPED are terminal and immutable. Cleanup completion cannot rewrite FAILED to STOPPED.
6. First serialized eligible failure is primary; later failures are bounded secondary diagnostics. A late successful callback cannot restore RUNNING.
7. Each instance generation has one immutable terminal receipt; close_all has one owner-wide barrier/terminal receipt.
8. close_all closes admission and revokes all current capabilities in one mandatory barrier, then drains per-instance obligations after releasing Gate.
9. Gate CLOSED requires global quiescence; Graph alone cannot close a shared Gate.
10. A timeout cannot fabricate completion for work that may still be executing.

## Validation and limitations

- Static source comparison completed for Graph supervisor and OwnerMutationGate.
- Documentation-only task. No Runtime/test source was modified or executed.
- No py_compile or pytest was run.
- Resource-profile values and cooperative cancellation remain unresolved; implementation is explicitly NOT READY.
- No hardware, driver, kernel, VM, IPC, persistence or real-device work.
