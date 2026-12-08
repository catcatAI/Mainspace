# W4.15-A3.12.38 — Graph Resource Profile / Callback Termination Prerequisites

**Status:** ACCEPTED — documentation-only prerequisite review; Graph Runtime and measurement NOT READY  
**Date:** 2026-12-09

## Scope

Reviewed A3.12.25 measurement plan, A3.12.31 native ABI boundary, A3.12.33 probe adapter contract, A3.12.35 callback-terminal proof, A3.12.36 source/API review, A3.12.37 neutral schema, E0 probe design, current Graph supervisor source, current Gate source surface, project build/CI files and current target facts.

## Findings

1. Current Graph has six synchronous callback boundaries: FACTORY ×1, DISPATCHER ×1, CLOSE ×4. No cancellation token/checkpoint API, common close wrapper, callback termination receipt or resource-handoff acknowledgement exists.
2. The four close call sites must converge on one Graph-owned close path before wrapper observation and receipt evidence can be trusted.
3. Additional factory boundary: if factory allocates resources and raises before returning an Application, Graph has no object reference to close. Future factory contract must guarantee transactional rollback before raising or use a pre-reserved bounded resource scope with an exact rollback acknowledgement.
4. Current development host observed as CPython 3.12.3 / Linux x86_64 / glibc 2.39, with no evidence of an approved disposable target, enforced resource quotas or independent teardown boundary. Queried cgroup v2 quota files were unavailable. Repository search found only root pyproject.toml and no project CI workflow/container/runner definition. This does not prove external CI does not exist; it means no in-repository target evidence is available.
5. Arbitrary synchronous Python callbacks cannot be safely force-killed. Cooperative cancellation request/checkpoint is not callback termination. Hard upper-bound termination for non-cooperative callbacks would require a separately designed process boundary; IPC/process supervision is not authorized in this phase.
6. Callback return is necessary but not sufficient for resource quiescence. Canonical resource owner must acknowledge release/transfer of operation-scoped leases; Python reachability, GC, thread liveness or close() return alone is not proof.
7. A3.12.35 Graph terminal receipt → observer admission close → observer-call guard zero → ring drain/reconciliation → final native snapshot → provider close ordering remains unchanged.
8. GraphLifecycleResourceProfile still has no measured numeric values. Existing source constants are not measurements.

## Required isolated-target admission

Frozen image/runner identity, enforced CPU/memory/PID/storage/time quotas, process containment, no shared writable home/project/credentials, no network by default, independent target teardown, raw evidence retention and independent review are mandatory. A disposable no-op target-control check precedes workload authorization. No quota values were selected.

## Validation

- Documentation-only; git diff --check PASS.
- Relative Markdown link audit PASS (0 broken links).
- Master Plan and PROJECT_STATUS each exactly one NEXT.
- No tests/py_compile, package installation, target provisioning, callback experiment, benchmark, memory stress, native build or numeric profile selection.
- No Runtime/test/native/build source changed; no commit/push.

## Next gate

**W4.15-A3.12.39 — OwnerMutationGate Protocol v2 Source/API and Structural-Test Readiness Review (PROPOSED; documentation-only).** Inspect exact Protocol, concrete Gate, consumers and tests; resolve mandatory() typing/semantics and define a narrow future structural-test allowlist. This does not clear isolated-target, callback termination, resource handoff, native observer lifetime or E0 authorization blockers.
