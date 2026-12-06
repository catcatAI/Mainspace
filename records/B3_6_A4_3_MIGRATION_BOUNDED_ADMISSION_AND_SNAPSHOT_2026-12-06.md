# W1.13-B3.6-A4.3 — Migration bounded admission, payload lifecycle and detached callback actions

**Date:** 2026-12-06  
**Status:** ACCEPTED — selected pure/in-memory scope  
**Previous:** B3.6-A4.2 design contract  
**Next:** B3.6-A4.4 `ResMgrMigrationCoordinator` extraction (lock-free; preserve facade)

## Implemented

### Admission and accounting

- `MigrationScheduler` now has configurable positive integer limits:
  - 16 active jobs;
  - 1,024 retained jobs;
  - 64 MiB source payload per job;
  - 512 MiB aggregate retained payload reservation.
- Every payload-bearing retained job reserves `3 * len(data)` to conservatively account for source bytes, live destination bytearray and a detached callback snapshot's destination bytearray.
- Active count includes paused, COMMITTING and ROLLING_BACK jobs. Completed jobs waiting for recyclable collection no longer count as active, but remain retained and continue consuming payload reservation.
- Admission checks duplicate ID, immutable bytes input, total_bytes consistency, bytes_per_tick type, per-job/aggregate payload budget, retained history and active capacity before mutating generation, job map, order or reservation accounting.
- `total_bytes=0` remains the legacy derive-from-data sentinel; any other value must equal `len(data)`. Mutable bytearray input is rejected. Nonpositive integer `bytes_per_tick` retains the legacy fallback to a positive scheduler default.
- Added `MigrationCapacityError` for capacity backpressure. `ResMgr.schedule_migration()` maps capacity rejection to its existing `{ok: False, reason: ...}` result without publishing a job.
- Appended optional ResMgr constructor settings without changing the original four positional parameters. An injected empty scheduler is still cloned; optional migration limits configure only the clone.
- Added detached `capacity()` counters and ResMgr `migration_capacity()` / readonly `migration_scheduler.capacity()` observation.

### Payload lifecycle and history

- Failed, cancelled and rolled-back payload references/callback references are released only after terminal rollback/finalize succeeds. Scalar metadata, total byte count, hashes, status and error remain queryable.
- Successful completed jobs retain payload and reservation until `gc_recyclable()` marks the recyclable extent collected; then manager-owned data/destination/callback references are released.
- Added explicit `MigrationScheduler.acknowledge_terminal()` and locked `ResMgr.acknowledge_migration()`. Acknowledgement rejects nonterminal jobs, completed jobs awaiting recyclable collection, and jobs with pending/in-flight callback actions. It removes the retained job record; subsequent status returns unknown-job.
- No automatic terminal history eviction, archive, secure erase, durable reclaim receipt or physical reclamation is claimed.

### Callback snapshot synchronization

- `_queue_callback()` now captures a detached `MigrationJob` snapshot and exact extension callback reference during prepare, while ResMgr holds its parent RLock.
- `take_pending_callbacks()` transfers action tokens to an in-flight set. `execute_callback()` invokes only action-owned snapshot/callback data; it performs no live `jobs` lookup and no deepcopy outside the lock.
- `finalize_callback()` revalidates generation/phase/operation token, preserves stale-commit compensation and rollback retry, then drops manager-owned action snapshot/callback references. In-flight tokens prevent acknowledgement while callbacks are outstanding.
- Internal ResMgr finalize hooks still execute under the parent RLock. No child lock was added. Standalone legacy inline scheduler callbacks remain supported.
- Updated the stale-generation compatibility assertion: a detached action executes without consulting live state; locked finalize is the authority that rejects the stale generation. Direct private-map replacement is unsupported; acknowledgement cannot remove a job while an action is in flight.

## Verification

Explicit selected suite (no broad test discovery):

```bash
pytest -q \\
  tests/test_resmgr_migration_capacity.py \\
  tests/test_resmgr_migration_compatibility.py \\
  tests/test_resmgr_keyrotation_compatibility.py \\
  tests/test_resmgr_child_observation_contract.py \\
  tests/test_resmgr_compatibility_contract.py \\
  tests/test_resmgr_concurrency.py \\
  tests/test_resmgr_finalizer_failure_matrix.py::test_migration_rollback_callback_failure_remains_retryable \\
  tests/test_resmgr_finalizer_failure_matrix.py::test_migration_cancel_replay_and_job_generations_are_stable \\
  tests/test_resmgr_finalizer_failure_matrix.py::test_migration_global_pause_does_not_starve_rollback_recovery \\
  tests/test_resmgr_finalizer_failure_matrix.py::test_resmgr_migration_extension_callback_runs_outside_parent_lock \\
  tests/test_resmgr_finalizer_failure_matrix.py::test_migration_stale_commit_result_is_compensated_after_cancel \\
  tests/test_resmgr_finalizer_failure_matrix.py::test_migration_callback_action_rejects_replaced_job_generation \\
  tests/test_resmgr_finalizer_failure_matrix.py::test_resmgr_rollback_extension_callback_runs_outside_parent_lock
```

**57 passed in 0.15s.** Selected `py_compile` and `git diff --check` passed.

New tests cover admission atomicity, active/retained limits, 3x payload reservation, per-job cap, total_bytes/mutable input validation, paused active jobs, terminal payload release, completed/recyclable release, pending/in-flight acknowledgement rejection, snapshot/callback capture, ResMgr capacity observation and backpressure.

## Boundaries

- `tests/test_migration.py` was not run; every test in that file requests `tmp_path`. No `tmp_path`-backed suite was executed.
- No filesystem, L5/kernel/namespace/mount/Landlock/seccomp, VM/Guest, device or hardware tests.
- Payload counters bound manager-owned references conservatively, not process RSS. Callback code retaining snapshots after return is outside manager-owned accounting and prohibited by the callback-scoped contract.
- No commit or push.
