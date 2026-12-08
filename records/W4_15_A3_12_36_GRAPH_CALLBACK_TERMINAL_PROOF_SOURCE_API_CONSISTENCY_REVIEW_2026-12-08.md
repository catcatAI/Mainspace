# W4.15-A3.12.36 — Graph Callback-Terminal Proof / Source-API Consistency Readiness Review

**Status:** ACCEPTED — static source/API review; Graph lifecycle receipt Runtime and Probe remain NOT READY  
**Date:** 2026-12-08

## Scope

Inspected exact Graph supervisor, OwnerMutationGate, AppInstanceRef, compatibility/public facades and selected existing tests against A3.12.35 and preceding lifecycle/Probe contracts. Documentation-only phase. No Runtime/test source edits, tests, py_compile, package installation, native build or measurement.

## Confirmed findings

1. **G-RACE-01 factory-cancellation close join:** START changes instance to STOPPING without storing late-created application or reserving close_claimed, then calls application.close() outside Condition. Concurrent STOP can observe STOPPING + no app + no claim, publish STOPPED and return while close callback is executing.
2. **G-RACE-02 dispatcher-failure close join:** INVOKE can claim close while state is FAILED, release Condition and call close. Concurrent STOP only waits for a claimed close when state is STOPPING; in FAILED it can return while close callback is running.
3. No START/INVOKE/CLOSE operation tokens/receipts, per-instance terminal receipt or owner-wide close_all barrier receipt exist. inflight is a scalar with direct increment/decrement.
4. close_claimed is boolean; four direct close call sites have no common helper; INVOKE cleanup close exceptions are not reconciled into an exact close completion receipt.
5. close_all sets _closed, snapshots IDs and calls stop sequentially; no immutable shared barrier receipt or repeated-caller join exists.
6. AppInstanceRef is reconstructed for each lifecycle event and snapshot rather than canonically retained. It has no uint64 upper generation bound.
7. _source_revision is unbounded Python int with no uint64 exhaustion policy; it is not an operation or frame-source revision.
8. Concrete OwnerMutationGate has mandatory(intent), but OwnerMutationGateProtocol only declares hold() and deadline_exceeded(). execute=False is not a Graph receipt.
9. Native Probe API has no observer admission-close/active-call lifetime handshake; no proven safe Python guard exists.
10. START reservation and close_all setting _closed share Graph Condition, providing a useful admission linearization point but not callback completion proof.

## Minimum future seam

- Neutral data-only contract module candidate: runtime/graph_lifecycle_contracts.py; no Graph/Gate/Probe/application imports.
- GraphApplicationSupervisor exclusively owns canonical AppInstanceRef retention, pre-reserved operation slots, START/INVOKE/CLOSE receipts, one close state machine, per-instance terminal receipt and owner-wide close_all barrier receipt.
- Gate Protocol v2 declares concrete mandatory context-manager semantics; Graph rechecks its exact receipt after execute=True or False.
- One shared CLOSE wrapper covers all four current close call sites.
- Probe observer injection is deferred until lifecycle receipts exist; provider lifetime guard remains unselected pending native API/atomic/object-lifetime review.
- Exact focused future test allowlist is frozen in docs/GRAPH_CALLBACK_TERMINAL_PROOF_SOURCE_API_CONSISTENCY_REVIEW.md.

## Validation

- Documentation-only.
- git diff --check: PASS.
- Changed-document relative Markdown link audit: PASS (0 broken links).
- Master Plan and PROJECT_STATUS each contain exactly one current NEXT candidate.
- No tests or py_compile; no Runtime/native/build/test changes; no E0/stress/benchmark; no capacities selected; no commit/push.

## Next gate

**W4.15-A3.12.37 — Neutral Graph Lifecycle Runtime Schema / Source Contract Implementation-Readiness Review (PROPOSED; documentation-only).** Finalize neutral operation-token/receipt types, canonical AppInstanceRef identity rules, uint64 exhaustion behavior and bounded resource-profile binding. Reconcile schema conflicts before a later exact Runtime/test implementation allowlist. No implementation, tests, numeric capacities, package install, native build or E0.
