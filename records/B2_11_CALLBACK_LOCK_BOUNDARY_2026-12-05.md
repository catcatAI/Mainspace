# B2.11 — ResMgr Callback Lock Boundary

**Date:** 2026-12-05  
**Scope:** ResMgr facade and in-process Update/Migration callback paths only.

## Changes

- `ResMgr.verify_update()` now snapshots the staged version under the global RLock, invokes the caller-supplied verifier outside the lock, then reacquires the lock and checks version identity, status, hash, size and data have not changed before accepting the result.
- The verifier receives a detached `StagedVersion` snapshot with a copied roots mapping and immutable data bytes; edits to the callback argument cannot mutate the live staged version.
- If the staged version is rolled back, replaced or otherwise changes during callback execution, the result is rejected as stale.
- `ResMgr.schedule_migration()` rejects a caller-supplied `copier` until a bounded two-phase copy protocol exists. The built-in bounded chunk-copy path remains available.
- Direct access to public child managers remains a bypass around the ResMgr facade and is not solved in this batch.

## Validation

- ResMgr/update/migration and Mainspace FS focused suites: **100 passed**.
- A concurrency regression starts another thread from inside the verifier and waits for it to call `ResMgr.raw_capacity()`. It completes while the verifier is active, demonstrating the facade lock is not held around arbitrary verifier code.
- Detached-snapshot mutation and concurrent rollback/stale-result tests pass.

## Limits

- This is an in-process synchronization contract, not cross-process coordination.
- Internal callbacks still execute synchronously under the facade lock but are controlled ResMgr-owned closures and use the same-thread reentrant lock path.
- Direct mutation through `r.update_manager`, `r.migration_scheduler` and other public child attributes remains possible; encapsulation/read-only snapshots are a later compatibility task.
