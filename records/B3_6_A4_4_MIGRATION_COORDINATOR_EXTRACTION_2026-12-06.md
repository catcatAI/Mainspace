# W1.13-B3.6-A4.4 — ResMgrMigrationCoordinator extraction

**Date:** 2026-12-06  
**Status:** ACCEPTED — selected pure/in-memory scope  
**Previous:** B3.6-A4.3 bounded admission/payload lifecycle/detached callback actions  
**Next:** B3.6-A5.0 Quarantine extraction boundary audit (static only)

## Extracted ownership

Added `runtime/resmgr_migration.py::ResMgrMigrationCoordinator` and wired it into `ResMgr` after the migration scheduler, operation lifecycle ledger and child operation journal are constructed.

The coordinator now owns:

- ResMgr-specific migration submission callback wiring;
- prepare/tick and pending callback draining;
- unlocked extension callback execution;
- locked callback finalization and result aggregation;
- cancel prepare/drain/execute/finalize orchestration.

The coordinator receives the existing ResMgr parent RLock by reference. It does not instantiate or own a lock. `ResMgr` remains the synchronization owner and compatibility facade.

## Preserved contracts

- `runtime.migration.MigrationScheduler` / `MigrationJob` import paths remain unchanged.
- `ResMgr.schedule_migration`, `tick_migrations`, `cancel_migration`, `run_migration`, status/capacity/acknowledgement and pause/resume/GC wrappers retain their signatures and behavior.
- `ResMgr._migration_scheduler` and `_migration_operation_journal` remain available as compatibility owner aliases.
- `ResMgr._execute_migration_callbacks()` remains as a private compatibility delegate.
- One bounded scheduler tick is prepared under the parent RLock; extension callbacks execute outside it; finalize hooks execute after reacquiring the same parent RLock.
- Operation IDs, lifecycle ledger idempotency, journal append order, stale commit compensation, rollback retry, generation checks and recyclable timing are unchanged.
- Direct `MigrationScheduler.tick()` inline callback behavior is unchanged.

## Tests

Added `tests/test_resmgr_migration_coordinator.py` to verify:

- coordinator uses the exact ResMgr parent lock reference and does not create its own lock;
- facade scheduling/ticking delegates through the coordinator while preserving commit effects and journal evidence;
- cancellation rollback extension callbacks remain outside the parent lock and restore the original tier.

Updated the child-observation source-boundary test to locate scheduler submission in the new coordinator module rather than requiring it to remain inline in `runtime/resmgr.py`.

Explicit selected suite:

```bash
pytest -q \\
  tests/test_resmgr_migration_coordinator.py \\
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

**60 passed in 0.19s.** Selected `py_compile` and `git diff --check` passed.

## Boundaries

- `tests/test_migration.py` remains unrun because every test in that file requests `tmp_path`.
- No filesystem, L5/kernel/namespace/mount/Landlock/seccomp, VM/Guest, device or hardware tests.
- No change to the migration state machine, copy algorithm, verification, rollback semantics, capacity contract or payload lifecycle in this extraction.
- No commit or push.
