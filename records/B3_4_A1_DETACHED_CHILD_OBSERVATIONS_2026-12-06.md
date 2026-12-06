# W1.13-B3.4-A1 — Detached Child Observations and ResMgr Facade Encapsulation

**Date:** 2026-12-06  
**Status:** ACCEPTED — in-process observation boundary; pure/in-memory scope only  
**Parent:** W1.13-B3.4  
**Predecessor:** B3.4-A0 static child lifecycle source audit ACCEPTED  
**Safety:** selected pure/in-memory tests only. No filesystem-backed child suites, `tests/l5/`, namespace/mount/Landlock/seccomp, VM/Guest, device or hardware tests.

## 1. Child-owned observation APIs

Added explicit child queries/projections:

- `QuarantineZone.get_snapshot(item_id)` returns a detached `QuarantinedItem` copy; `capacity_snapshot()` returns capacity/used/available values as a copied dictionary.
- `Scrubber.has_pending_initial_scrub()` answers whether any non-quarantined blob still needs its first scrub without exposing `_order` or the mutable blob map.
- `KeyRotationManager.terminal_object_results(job_id)` returns an immutable tuple of frozen `KeyedObjectResult` records only after terminal state. It does not expose the live `RotationJob` or nested `KeyedObject` instances.
- Migration orchestration uses the existing detached `status(job_id)` dictionary for existence and state checks.

## 2. ResMgr changes

- `run_migration()` now checks the child status projection instead of reading `.jobs` directly. It retains one parent-lock acquisition per bounded tick and preserves callback execution outside the lock plus generation/token revalidation.
- `quarantine_object` restore collision checks use `get_snapshot`; `quarantine_status()` uses `capacity_snapshot()`.
- `scrub_all()` uses `has_pending_initial_scrub()` rather than inspecting `_order` and mutable `ScrubBlob` records.
- KeyRotation compatibility write-back uses immutable `terminal_object_results`; `run_key_rotation()` uses detached status projections instead of `.jobs`.
- Public `ResMgr.quarantine` and `ResMgr.scrubber` read-only child views expose the new allowlisted observation methods.
- Static grep confirms no remaining production `ResMgr` direct access to Migration `.jobs`, Quarantine `.capacity_bytes`, Scrub `.blobs`/`._order`, or KeyRotation `.jobs`.

## 3. Preserved boundaries

- ResMgr remains the only in-process synchronization owner; no child lock was introduced.
- Migration prepare/execute/finalize callback timing and generation/token checks are unchanged.
- Scrub extension callbacks still run outside the parent lock and are revalidated against blob generation tokens before commit.
- KeyRotation caller-owned legacy objects are updated only from terminal immutable snapshots; the manager retains authoritative detached copies.
- Quarantine U↔R transfer ordering and lock scope are unchanged; atomic typed transfer is deferred to a later slice.
- Test-only white-box mutations in scrub corruption and migration finalizer fault injection remain test fixtures, not production API.
- No module/package movement occurred. No filesystem, durability, process-isolation or hardware claims are made.

## 4. Tests

Added `tests/test_resmgr_child_observation_contract.py` covering:

- Quarantine item snapshot isolation and capacity projection;
- Scrubber pending-initial-work query;
- immutable/detached KeyRotation terminal results;
- AST guard against ResMgr direct child map/list/config access;
- integrated ResMgr migration, scrub, quarantine restore and key-rotation compatibility facade behavior.

Selected regression command:

```text
pytest -q \
  tests/test_resmgr_child_observation_contract.py \
  tests/test_resmgr_accounting_port.py \
  tests/test_capacity_ledger.py \
  tests/test_resmgr_capacity_ledger_integration.py \
  tests/test_resmgr_concurrency.py \
  tests/test_resmgr_finalizer_failure_matrix.py \
  tests/test_operation_lifecycle.py \
  tests/test_operation_reconciliation_integration.py \
  tests/test_operation_reconciliation_matrix.py \
  tests/test_resmgr_child_view_contract.py \
  tests/test_resmgr_contracts.py \
  tests/test_scrub_two_phase.py
```

Result: **123 passed in 0.26s**. Selected `py_compile` and `git diff --check` passed. Filesystem-backed Quarantine/Scrub/KeyRotation/Migration suites were not run because they use `tmp_path`/filesystem paths.

## 5. Acceptance

- [x] Child-owned detached observation APIs added for Quarantine, Scrub and KeyRotation.
- [x] Migration state reads use existing detached status API.
- [x] ResMgr no longer reads mutable child maps/lists/config fields directly for these four children.
- [x] Public read-only child views expose only allowlisted detached observations.
- [x] Parent RLock and existing callback/generation protocols preserved.
- [x] Selected pure/in-memory regression 123 passed; compile and diff checks passed.
- [x] No filesystem/kernel/VM/hardware tests and no module movement.

**B3.4-A1 ACCEPTED (detached observation/facade boundary only).**

## 6. Next

**NEXT: B3.4-A2 — Quarantine capacity-transfer ownership and compensation audit.** Review U↔R transfer ordering, child publication failure and restore/expiry semantics before changing the implementation. Do not introduce a second lock or claim physical deletion.
