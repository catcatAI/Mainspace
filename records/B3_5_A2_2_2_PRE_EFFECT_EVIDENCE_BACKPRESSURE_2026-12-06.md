# B3.5-A2.2.2 — Pre-Effect Evidence Capacity and Backpressure

**Date:** 2026-12-06  
**Status:** ACCEPTED — ResMgr in-process operation authority scope.  
**Master plan:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md` → W1.13-B3.5-A2.2.2.

## Implemented

- `OperationLifecycleLedger` now has a bounded record count (`max_records`, default 65,536) and a reserved compensation budget (default 1/16 = 4,096 records).
- New normal operations are rejected with `EvidenceCapacityError` before their effect once the normal budget is exhausted. Existing applied operation IDs remain replayable at capacity.
- Compensation operations use the reserved budget. `ResMgrAccountingPort` preflights a compensation slot before changing the original operation into COMPENSATION_REQUIRED/COMPENSATING, then the compensation `apply_once()` consumes the reserved slot. If no compensation slot remains, the original lifecycle is not mutated.
- Migration rollback finalization also preflights/uses the compensation budget. A migration whose commit evidence cannot be admitted fails its commit callback and uses the reserved rollback path; it does not publish the target tier.
- Added `AccountingErrorCode.EVIDENCE_CAPACITY` and `ResMgr.operation_evidence_capacity()` diagnostics.
- Operation IDs/domain/action lengths are bounded; retained error text is truncated to 1,024 characters.
- In ResMgr composition, child journal entries correspond to lifecycle-tracked operations; GC physical-collect entries are bounded by previously lifecycle-tracked blob registrations. Thus child event/index/observation counts cannot grow independently of the bounded lifecycle operation population. No child journal is truncated.

## Validation

Selected pure/in-memory suite: **79 passed**. Coverage includes normal capacity exhaustion before effect, replay at capacity, reserved compensation admission, compensation preflight leaving original state unchanged when reserve is exhausted, ResMgr GC registration backpressure before blob publication, migration commit backpressure and reserved rollback, export/pinning, typed decision/event ports, reconciliation, child observation and concurrency. Selected `py_compile` and `git diff --check` passed.

## Limits

- Default limits are process-local and configurable. They are not durable quotas or cross-process fencing.
- Compensation reserve exhaustion fails closed; manual reconciliation/recovery is required. It does not silently discard evidence.
- This bound is guaranteed for the ResMgr composition path where all relevant child accounting uses the shared OperationLifecycleLedger. Standalone direct child-manager use outside ResMgr remains a reference/compatibility path and does not inherit the parent ledger's bound.
- ChildOperationJournal records are not compacted or deleted. A durable archive backend does not exist, so evidence remains in memory until process exit.
- No filesystem-backed JSONL tests, WAL/fsync, crash recovery, L5/kernel/VM/Guest or hardware tests.
- No commit/push.
