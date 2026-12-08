# W4.15-A3.12.42 — OwnerMutationGate v2 Independent Source/API Review and Graph Integration Boundary Reconciliation

**Date:** 2026-12-09  
**Disposition:** ACCEPTED — documentation-only/static review  
**Primary review:** docs/OWNER_MUTATION_GATE_V2_GRAPH_INTEGRATION_READINESS_REVIEW.md

## 1. Scope

Independently reviewed A3.12.41 against A3.12.40, rechecked Gate source/API and compatibility aliases, and inspected current Graph lifecycle source and focused tests. No Runtime/test source was changed in A3.12.42.

## 2. Gate v2 finding

ACCEPTED as a neutral dependency:
- Protocol signatures match the caller-facing v2 contract.
- mandatory_admissions covers duplicate joiners, capacity waiters and unique ticket handoff.
- mandatory_contexts covers the complete mandatory() body, including execute=False receipt inspection.
- close() checks all Gate-owned live state atomically under one Condition and fails immediately without leaving DRAINING when not quiescent.
- Existing ordinary lane and CompositionFreshness aliases remain intact.
- No new Gate source defect was confirmed.

A small test precision gap remains: the test asserts the mandatory intent annotation is non-empty rather than exactly Hashable. This does not block the source/API acceptance.

## 3. Graph integration finding

NOT READY. GraphApplicationSupervisor has no Gate injection or mandatory/ordinary phase integration; no operation-token or completion-receipt ledger; no canonical retained AppInstanceRef; no close callback state machine; and no owner-wide close_all receipt.

Confirmed races remain:
- G-RACE-01: factory-cancellation close can execute while concurrent STOP publishes STOPPED because no application attachment/close claim protects that callback.
- G-RACE-02: concurrent STOP in FAILED state does not wait for a dispatcher-failure close callback already claimed by INVOKE.

Other gaps include returned Application metadata-validation cleanup, BaseException callback settlement, factory rollback before return, unbounded inflight/diagnostics, missing resource handoff proof, no cooperative cancellation contract and no measured GraphLifecycleResourceProfile.

The six callback boundaries remain FACTORY ×1, DISPATCHER ×1, CLOSE ×4. Four close sites do not share a common Graph-owned close helper.

## 4. Focused verification

Exact recheck:
- py_compile: runtime/owner_mutation.py, tests/test_owner_mutation.py, tests/test_composition_freshness.py, runtime/graph/application_supervisor.py — PASS.
- pytest -q tests/test_owner_mutation.py tests/test_composition_freshness.py tests/test_supervisor.py tests/test_supervisor_lifecycle_export.py — **43 passed in 0.56s**.

No broad pytest, stress, benchmark, hung-callback experiment, package installation, target provisioning or numeric capacity selection.

## 5. Dependency decision

Gate v2 is cleared for future consumers. Graph Runtime remains NOT READY until:
1. a disposable E0 target and no-op teardown proof exist;
2. callback rollback/termination/resource-handoff contracts are frozen;
3. a versioned aggregate GraphLifecycleResourceProfile is measured and independently accepted;
4. a bounded Graph operation/receipt ledger and exact source/test allowlist are issued.

A3.12.43 is the next documentation-only/static target availability and control-plane review. No provisioning or workload is authorized by it.

No commit or push.
