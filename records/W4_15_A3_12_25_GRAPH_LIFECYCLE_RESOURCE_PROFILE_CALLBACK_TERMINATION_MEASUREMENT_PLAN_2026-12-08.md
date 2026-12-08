# W4.15-A3.12.25 — Graph Lifecycle Resource-Profile Measurement & Cooperative Callback-Termination Evidence Plan

**Date:** 2026-12-08  
**Status:** ACCEPTED — documentation-only; no measurements executed; Graph Runtime NOT READY

## Objective

Create a reproducible evidence plan for Graph lifecycle token/receipt/ledger memory, INVOKE concurrency/drain work, lifecycle/diagnostic retention, factory/dispatcher/close callback cancellation and termination, Gate v2 behavior, and aggregate resource compatibility.

## Source-grounded findings

Reviewed:
- `runtime/graph/application_supervisor.py`
- `runtime/owner_mutation.py`
- `runtime/spatial_contracts.py`
- `docs/OWNER_MUTATION_GATE_PROTOCOL.md`
- `docs/COMPOSITOR_AGGREGATE_RESOURCE_PROFILE_AND_MEASUREMENT_PLAN.md`
- `docs/W4_15_SHORT_GATE_DEPENDENCY_CUT_AND_E0_PROBE_DESIGN.md`
- Graph lifecycle token/receipt, mandatory drain, STOP/close_all and Gate phase contracts.

Confirmed source facts:
- Graph max_instances is configurable 1–32, default 8.
- Retained lifecycle records and event deque are each capped at 256; record admission backpressures, while event deque evicts oldest entries by maxlen.
- INVOKE inflight has no per-instance cap or admission/completion receipts.
- Diagnostic error strings have no explicit retained-byte bound.
- `snapshot()` exposes process-global VmRSS, not per-instance memory or peak attribution.
- Factory, dispatcher and close callbacks execute synchronously on caller threads outside Condition; no cooperative cancellation/checkpoint/termination acknowledgement contract exists.
- `close_claimed` is a boolean, not a callback completion state machine.
- Concrete Gate has ordinary and mandatory APIs, duplicate-intent coalescing and basic live state observations. The structural Protocol omits `mandatory()`; there is no durable per-intent receipt lookup or historical wait/hold telemetry.
- Existing source identities/revisions and close_all implementation retain the A3.12.23 readiness defects; measurements cannot cure these correctness issues.

## Work performed

Created `docs/GRAPH_LIFECYCLE_RESOURCE_PROFILE_AND_CALLBACK_TERMINATION_MEASUREMENT_PLAN.md`, specifying:
1. Frozen target/build/config identity and disposable-runner restriction.
2. Graph allocation/lifetime ownership inventory.
3. Eighteen falsifiable workload scenarios covering concurrency, lifecycle races, callback cancellation, Gate contention and shutdown.
4. Trusted callback wrapper event schema and strict no-fabricated-completion rule.
5. Gate Protocol v2 measurement boundary and existing observability mismatch.
6. Profile derivation, raw evidence artifacts and independent review requirements.
7. Acyclic dependency order from source review → probe → profile → Runtime readiness → implementation/conformance.

## Decision

A3.12.25 is accepted at documentation maturity only. No target was selected, no measurements/benchmarks/stress/hung-callback experiments were executed, no numeric cap/duration was chosen, and no Runtime/test file was changed. Graph Runtime remains **NOT READY**.

## Validation

- Documentation-only changes.
- `git diff --check` required.
- Relative Markdown links checked for new docs/record.
- Master Plan must retain exactly one `**NEXT CANDIDATE**`.
- No commit/push.
