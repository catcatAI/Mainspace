# ResMgr Migration Extraction Boundary Audit

**Date:** 2026-12-06  
**Status:** W1.13-B3.6-A4.0 ACCEPTED — source/static audit only; no code movement or runtime tests.

## 1. Ownership map

- `runtime/migration.py::MigrationScheduler` owns mutable `MigrationJob` objects in `jobs`, submission order in `_order`, monotonically increasing `_next_generation`, callback deferral state `_defer_callbacks`, and queued callback actions in `_pending_callbacks`.
- `MigrationJob` owns source `data` bytes, mutable destination `dst` bytearray, copy/verification/commit/rollback state, recyclable timestamp, callback function references, generation, and pending callback phase/operation token.
- `ResMgr` constructs the scheduler or clones an injected empty scheduler. A non-empty injected scheduler is rejected. `runtime/resmgr.py` remains the composition and synchronization owner.
- ResMgr's `_migration_operation_journal` is a separate in-memory `ChildOperationJournal`; `OperationLifecycleLedger` is the operation identity/effect authority in-process. Neither is durable.
- `ResMgr.migration_scheduler` exposes only detached `list_jobs()` and `status()` through `_ReadOnlyChildView`; it does not expose live jobs or callback queues.

## 2. Execution and lock protocol (must be preserved)

1. `schedule_migration()` is parent-RLock protected. It validates the object exists, rejects `copier` through the ResMgr facade, creates the job, and registers four internal hooks. The object tier is not changed at schedule time.
2. Scheduler prepare/tick runs under the parent RLock with `defer_callbacks=True`. It may publish one pending commit/rollback action per job, identified by `(job_id, generation, phase, operation_id)`.
3. ResMgr drains pending actions while still in the lock, then releases the lock before `execute_callback()` invokes operation callbacks.
4. `execute_callback()` currently re-reads `jobs` and deep-copies the live `MigrationJob` outside the parent lock, then invokes the operation callback on the detached copy. This avoids handing extension code the live job, but the lookup/deepcopy itself is not synchronized against concurrent mutation. The generation/token is checked again during finalization; stale commit results schedule compensation. This read-side race is an explicit design risk for A4.1/A4.2, not proof of a demonstrated failure.
5. Finalization reacquires the parent RLock and validates exact generation/token before invoking the internal finalize hook. ResMgr's finalize hooks apply ledger state through `OperationLifecycleLedger.apply_once()` and append child journal evidence.
6. `run_migration()` deliberately acquires/releases the parent lock per bounded tick. `tick_migrations()` and `cancel_migration()` implement the same prepare → unlocked execute → locked finalize protocol. `pause/resume/status/pause_all/resume_all/gc_migrations` are locked facade operations.
7. Direct `MigrationScheduler.tick()` without `defer_callbacks` still supports legacy inline callback execution. Do not remove or silently change that standalone API while extracting the ResMgr coordinator.

## 3. Callback and lifecycle invariants

- Preserve both legacy `on_commit`/`on_rollback` and operation/finalize callbacks (`on_commit_operation`, `on_rollback_operation`, `on_commit_finalize`, `on_rollback_finalize`).
- Commit/rollback operation IDs include job ID and generation. Replays must retain the same operation ID for the same generation/phase.
- Rollback callback failure leaves `ROLLING_BACK`, retains `rollback_pending_terminal` and retry metadata, and is retried by later ticks. It must not be collapsed into FAILED/CANCELLED or have destination state discarded prematurely.
- Global pause stops ordinary migration work but must not starve `ROLLING_BACK` safety recovery.
- A commit action that completes after cancellation/supersession is not published as committed; the scheduler schedules rollback/compensation.
- Caller extension callbacks run outside the ResMgr lock; ResMgr's ledger/journal finalize effects run inside it. `ResMgr.schedule_migration()` rejects custom `copier` because the scheduler's copier hook executes inline in the tick path.
- `execute_callback()` currently deep-copies the job, including `dst` bytearray. A detached callback snapshot can temporarily duplicate a large destination buffer; account for this in future payload/memory bounds or narrow the snapshot contract.

## 4. Retention and admission findings

- `MigrationScheduler.submit()` has no active-job, per-job input, aggregate active payload, retained job or retained object cap. `jobs` and `_order` grow without bound.
- Active jobs retain source `data` plus an increasingly large `dst` bytearray. Completed jobs retain both source and destination payloads; failed/cancelled/rolled-back jobs retain source data and their terminal metadata. Terminal callback closures also remain attached to jobs.
- `gc_recyclable()` only clears `recyclable_at` and returns job IDs; it does not delete job history or perform physical storage reclamation. A completed job may still be needed until this logical old-extent handoff has been acknowledged.
- Any future terminal payload release must preserve `total_bytes`, `copied_bytes`, hashes, verification/commit/rollback state, generation, status result shape and recyclable state. Completed `dst` may be released only after verification/commit and only if no supported consumer requires the bytes. Source `data` may be released only after rollback is no longer possible and terminal state is established.
- Explicit terminal acknowledgement must reject active jobs, pending callback actions, `ROLLING_BACK`, and completed jobs whose `recyclable_at` has not yet been collected. There is no durable archive today; do not imply acknowledgement creates one.
- `total_bytes` can be explicitly supplied and is not validated against `len(data)`; a value larger than source length can cause a zero-length copy tick with no forward progress, while a smaller value leads to hash mismatch. `chunk_size` and `rate_limit_bps` are declared but not used by the current copy loop; `bytes_per_tick` is the operative limit. These are contract/validation topics for later slices, not changed here.

## 5. Compatibility consumers

- Production runtime import: `runtime/resmgr.py` imports `MigrationScheduler` and `MigrationJob`; other direct imports found are tests. Preserve `runtime.migration` and exported class names.
- Public ResMgr API to preserve: `migrate`, `schedule_migration`, `tick_migrations`, `migration_status`, `run_migration`, `pause_migration`, `resume_migration`, `cancel_migration`, `pause_all_migrations`, `resume_all_migrations`, `gc_migrations`.
- Preserve `migration_scheduler` read-only view methods (`list_jobs`, `status`) and constructor behavior: the first four positional ResMgr parameters stay fixed; an injected scheduler must be a `MigrationScheduler`, must be empty, and is cloned before use.
- Tests directly inspect `ResMgr._migration_scheduler.jobs[job_id]` for callback fault injection and live-state assertions. `tests/test_resmgr_child_observation_contract.py` explicitly asserts this owner is not exposed through the read-only child view. Keep `_migration_scheduler` as a compatibility alias until consumers are migrated.
- Tests inspect `_migration_operation_journal` for reconciliation evidence; preserve its in-memory event/observation semantics and private compatibility alias during extraction.
- Existing migration tests assert progress, status fields, hash, terminal state, callback timing, retryable rollback, generation rejection, stale commit compensation, recyclable timing, global pause recovery, and lock release around extension callbacks. The entire `tests/test_migration.py` must not be run in this audit because it includes `tmp_path` fixtures.

## 6. Extraction recommendation

- A4.1 should freeze the scheduler/ResMgr compatibility contract and focused pure-memory callback/lock/generation/recovery behavior before changing ownership.
- A4.2 should design bounded active admission, aggregate payload accounting (source + destination + callback snapshot budget), retained history/object metadata, terminal payload release, and explicit acknowledgement. It must define the interaction between completed-job retention and `recyclable_at`/`gc_migrations` before implementation.
- A4.3 may extract a lock-free `ResMgrMigrationCoordinator` that owns the prepare/drain/execute/finalize orchestration and ResMgr-specific callback wiring. It must not own a lock or bypass the parent RLock. Keep `MigrationScheduler` in `runtime/migration.py` and retain ResMgr wrappers.
- Resolve the unsynchronized live-job lookup/deepcopy in `execute_callback()` with a detached callback action/snapshot created under the parent lock; do not simply add a second child lock.
- Do not combine coordinator extraction with changing callback phases, migration copy semantics, rollback retry, generation tokens or physical reclaim behavior.

## 7. Audit boundary

- Source inspection and static consumer search only.
- No files changed by the audit itself other than this research record and plan/status pointers.
- No runtime tests, filesystem tests, L5/kernel/namespace/mount/Landlock/seccomp tests, VM/Guest tests or hardware tests.
