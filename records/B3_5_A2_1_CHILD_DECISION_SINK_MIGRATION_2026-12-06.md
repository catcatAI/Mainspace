# B3.5-A2.1 — Child DecisionSink Migration

**Date:** 2026-12-06  
**Status:** ACCEPTED — scoped callsite migration.  
**Master plan:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md` → W1.13-B3.5-A2.1.

## Implemented

- Added a shared `append_decision_record()` adapter helper that converts injected sink exceptions into explicit `FAILED` receipts.
- Migrated Quarantine, Update, Snapshot, Scrub, GC, KeyRotation, PolicyModule and Runtime Supervisor decision callsites from direct `decision_record()` / local swallowed exceptions to typed DecisionSink calls.
- ResMgr now accepts an optional `decision_sink` constructor dependency and injects the same sink into its child managers and EventManager. Existing constructor positional arguments remain in place; the new dependency is appended as an optional argument.
- Runtime Supervisor creates one typed sink and shares it with PolicyModule and ResMgr.
- `decision_record()` is now called only inside the JSONL adapter; `runtime/diag.py` retains the legacy writer/query API.
- The typed adapter continues to emit the existing JSONL field schema. This slice changes ownership and failure observability, not the persisted field names.

## Validation

Selected pure/in-memory suite: **45 passed**. Includes injected sink success/failure, ResMgr child sink identity, PolicyModule field mapping, EventManager failure visibility, operation reconciliation, child observation and concurrency checks. Selected `py_compile` and `git diff --check` passed.

## Boundaries

- JSONL filesystem writes and read-back were not run. Existing filesystem-backed event/diagnostic/policy/resmgr suites were not executed.
- MigrationScheduler does not currently call `decision_record()`; its constructor/path remains compatibility configuration and no unnecessary sink was added.
- ChildOperationJournal and OperationLifecycleLedger retention/export are not changed by this slice. Their evidence remains unbounded and must not be evicted while required for idempotency/reconciliation.
- No WAL/fsync, durable transaction authority, crash recovery, L5/kernel/VM/Guest or hardware tests.
- No commit/push.
