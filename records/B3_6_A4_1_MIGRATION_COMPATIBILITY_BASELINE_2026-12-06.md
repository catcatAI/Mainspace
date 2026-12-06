# W1.13-B3.6-A4.1 — Migration compatibility baseline

**Date:** 2026-12-06  
**Status:** ACCEPTED — selected pure/in-memory scope  
**Previous:** B3.6-A4.0 static Migration extraction boundary audit  
**Next:** B3.6-A4.2 admission/retention and detached callback snapshot contract

## Baseline added

Added `tests/test_resmgr_migration_compatibility.py` to freeze:

- `runtime.migration` import path and `MigrationScheduler` availability.
- ResMgr migration wrapper method signatures.
- `schedule_migration()` result keys and `migration_status()` result keys.
- Read-only `migration_scheduler` facade behavior (`list_jobs`, `status`; no live `.jobs`).
- ResMgr extension operation callbacks execute without the parent RLock; internal finalize hooks execute with it; operation IDs remain paired across the two phases.
- Rollback operation/finalize callback lock ownership and terminal rollback status.
- Retryable `ROLLING_BACK` after callback failure, including recovery while global migration work is paused.
- Stale commit callback completion after cancellation triggers rollback compensation rather than publishing a commit.
- Recyclable extent delay and collection marker behavior; `gc_migrations()` is a software lifecycle marker, not physical storage reclamation.

Also ran exact existing pure-memory node IDs from `tests/test_resmgr_finalizer_failure_matrix.py` to preserve rollback retry, generation ordering, pause recovery, unlocked callbacks, stale generation rejection and stale commit compensation. No whole-file selection was used.

## Verification

Explicit selected suite:

```bash
pytest -q \\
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

**47 passed in 0.14s.** Selected `py_compile` and `git diff --check` passed.

## Boundaries

- `tests/test_migration.py` was not run because it contains `tmp_path` fixtures. Only exact pure-memory node IDs were selected from the finalizer matrix.
- No runtime implementation changed in A4.1.
- No filesystem, L5/kernel/namespace/mount/Landlock/seccomp, VM/Guest, device or hardware tests.
- No commit or push.
