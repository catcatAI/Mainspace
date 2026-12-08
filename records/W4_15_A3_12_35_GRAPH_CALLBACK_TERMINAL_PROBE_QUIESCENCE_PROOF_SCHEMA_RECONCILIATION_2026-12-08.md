# W4.15-A3.12.35 — Graph Callback-Terminal / Probe-Quiescence Proof Schema Reconciliation

**Status:** ACCEPTED — documentation-only schema reconciliation; Graph Runtime / Probe implementation NOT READY  
**Date:** 2026-12-08

## Scope

Reconciled A3.12.24 lifecycle token/receipt schema, A3.12.21 bounded INVOKE completion/mandatory drain protocol, A3.12.22 STOP/close_all state machine, A3.12.33 Probe availability/quiescence contract, A3.12.25 resource/callback measurement plan and A3.12.34 source findings into one exact callback-terminal proof surface.

## Accepted decisions

1. GraphApplicationSupervisor remains the sole authority for START/INVOKE admission and settlement, unique CLOSE claims/completion, per-instance terminal receipts and owner-wide close_all barrier receipts.
2. Trusted callback wrapper ordering is fixed: operation reservation → observer BEGIN attempt → external callback → resource handoff → observer END attempt returns → Graph completion fact publication → mandatory drain acknowledgement → terminal receipt.
3. A per-instance terminal receipt proves START settled, every accepted INVOKE receipt acknowledged/inflight zero, all applicable close callbacks completed or NOT_REQUIRED, no pending per-instance drain, and all observer END attempts returned before Graph completion publication.
4. close_all QUIESCENT proves ordinary admission closed and every retained canonical AppInstanceRef generation terminal; shared Gate CLOSED remains a separate assembly-wide decision.
5. A3.12.33's independent active-producer count is not required as a second Graph callback census if Graph receipt ordering is implemented. A narrower Probe observer-operation lifetime guard remains required unless ring/provider API provides an equivalent proof; it protects native/ring lifetime, not callback termination.
6. Probe finalization order is Graph close_all terminal proof → close observer admission → wait observer-call guard zero → bounded ring drain/reconciliation → final native snapshot → freeze evidence/release references → close provider.
7. Loss, missed BEGIN/END, missing Graph receipts, non-cooperative callbacks, pending close claims or failed ring reconciliation make evidence incomplete; none may be converted into successful termination by timeout.
8. No numeric capacities or implementation allowlist are introduced.

## Findings consolidated

- The two A3.12.34 confirmed close races remain concrete Runtime defects until fixed: factory-cancellation cleanup can be unjoined by STOP; dispatcher-failure close can outlive concurrent STOP.
- Existing INVOKE coalescing rule remains: execute=False is not acknowledgement; every caller rechecks its exact receipt and retries the same stable mandatory intent while pending.
- Existing Graph close_all barrier and per-instance receipts remain the only lifecycle proof; Probe shutdown cannot replace or shortcut them.
- The observer-call guard is deliberately narrower than the A3.12.33 callback producer count. Its primitive is not selected because the native object lifetime/atomic contract and isolated build target remain unresolved.

## Validation

- Documentation-only changes.
- `git diff --check`: PASS.
- Relative Markdown link audit for changed documents/records: PASS (0 broken links).
- Master Plan and PROJECT_STATUS each contain exactly one current NEXT candidate.
- No Runtime/native/build/test changes; no tests or py_compile; no package installation or compilation; no measurement/stress/E0; no numeric profile; no hardware/low-level operations.
- No commit/push.

## Next gate

**W4.15-A3.12.36 — Graph Callback-Terminal Proof / Source-API Consistency Readiness Review (PROPOSED; documentation-only).** Review the reconciled proof against exact Graph, Gate and Probe source APIs; determine the minimum neutral runtime schema/API seams and exact race-focused test allowlist, and verify that the observer-call lifetime guard can be specified without adding a second callback census or lock inversion. No implementation or measurement is authorized.
