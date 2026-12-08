# W4.15-A3.12.37 — Neutral Graph Lifecycle Schema / Source Contract Reconciliation

**Status:** ACCEPTED — documentation-only schema reconciliation; Graph Runtime NOT READY  
**Date:** 2026-12-09

## Scope

Reconciled A3.12.19, A3.12.21, A3.12.22, A3.12.24, A3.12.25, A3.12.35 and A3.12.36 against runtime/spatial_contracts.py, runtime/graph/application_supervisor.py and Gate declarations. No source changes, tests, py_compile, measurement or capacity selection.

## Source-derived clarification

At START reservation, Graph has deterministic AppInstanceRef application_version input: supplied application_version or existing UNVERSIONED_APPLICATION_VERSION sentinel. Canonical reference can therefore be minted at reservation and must not be rewritten by factory metadata.

A further cleanup gap was identified: factory may return an application object and later application.runtime, application.plan or plan.plan_hash validation may fail. Current exception path publishes FAILED without closing the already-created object. Unified schema now requires attachment plus a unique close claim before terminal settlement.

## Schema decisions

1. One shared positive uint64 per-instance operation sequence spans START, INVOKE, STOP and INSTANCE_CLOSE; CLOSE_ALL has separate owner-wide sequence.
2. Owner generation, AppInstanceRef generation, lifecycle source revision and operation sequences are positive uint64. Lifecycle cursor zero is allowed only as initial read cursor.
3. One canonical AppInstanceRef is minted at START reservation and reused exactly by events, snapshots, tokens, receipts and capability binding.
4. Lifecycle FAILED is not terminal proof. Separate immutable per-instance terminal receipt appears only after all accepted callbacks, close claims, observer END attempts and resource handoff settle.
5. Factory-returned object followed by metadata validation failure must be closed under unique close-claim protocol before START terminal receipt.
6. Immutable published receipts and bounded mutable ledger state are separated.
7. Multiple close_all callers join one owner-wide barrier token/receipt.
8. Existing max_instances/default/256 record/event constants are source facts, not measured GraphLifecycleResourceProfile values. No numeric capacity selected.
9. Concrete Gate mandatory() must be declared in Protocol v2, but no Gate Runtime edit was made.

## Validation

- Documentation-only.
- git diff --check: PASS.
- New/changed Markdown relative-link audit: PASS (0 broken links).
- Master Plan and PROJECT_STATUS each have exactly one NEXT candidate.
- No Runtime/test/native/build changes, tests/py_compile, package installation, E0 or stress/benchmark.
- No commit/push.

## Next gate

**W4.15-A3.12.38 — Graph Lifecycle Runtime Resource-Profile / Callback Termination Evidence Prerequisite Review (PROPOSED; documentation-only).** Determine exact isolated-target prerequisites and source/API blockers for measured Graph resource profile and cooperative callback termination/resource handoff. Do not select numeric capacities or run experiments in this review. Gate Protocol v2 source/test review remains a separate dependency.
