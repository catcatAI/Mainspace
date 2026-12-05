# G0-B — ResMgr Accounting and Callback Correction

**Date:** 2026-12-05  
**Scope:** Static source audit + isolated temporary-directory tests. No runtime service, kernel, VM or hardware integration.

## Source findings

- ResMgr is the composition root for MigrationScheduler, QuarantineZone, UpdateManager, SnapshotStore, Scrubber, GCManager, KeyRotationManager and EventManager.
- It owns the shared capacity equation and the mutable P/U counters; several child managers mutate those counters through injected callbacks.
- Migration completion callbacks also mutate the ResMgr object-tier ledger.
- Snapshot/GC callback failures are currently swallowed by those managers.
- ResMgr's mutable state has no explicit lock; thread-safety remains unproven.
- Reservation TTL is recorded but not enforced; reservations are aggregate bytes rather than individually identified leases.

## Reproduced defects

### R1 — committed update rollback leaked U accounting

Using a temporary directory and explicit 10,000-byte synthetic capacity:
- Stage/verify/commit a 100-byte update.
- Roll back the committed version.
- Root generation returned to 0, but used_bytes remained 100.

### R2 — failed update rollback double-released P

- Stage A=100 bytes and B=200 bytes; aggregate P=300.
- Reject A during verification; P correctly becomes 200.
- Roll back already-failed A; old code released another 100.
- P became 100 although B remained staged and required 200.

### R3 — aggregate over-release was silently clamped

Old release_reservation used max(0, P-size), concealing underflow and allowing one request's duplicate release to consume another request's aggregate reservation.

## Changes

- runtime/update.py:
  - StagedVersion now records reservation_released and committed_accounted.
  - Added rollback_commit_fn, separate from release_fn.
  - Reservation release is idempotent per staged version.
  - Committed rollback reverses committed accounting before changing root pointer/status.
  - Accounting rollback failure returns failure without switching root.
  - Failed version rollback does not release a reservation already released by verification failure.
  - Release callback failure is no longer silently marked as completed.
- runtime/resmgr.py:
  - Connects rollback_commit_fn to _rollback_update_bytes.
  - _rollback_update_bytes rejects underflow.
  - release_reservation rejects over-release with MS_E_RESERVATION_UNDERFLOW and leaves P unchanged.
  - Update release adapter propagates unsuccessful release as an exception.
- tests/test_resmgr.py:
  - Added three regression tests for underflow, committed U rollback and cross-version P preservation.

## Validation

Command:
python3 -m pytest -q tests/test_resmgr.py tests/test_update.py tests/test_snapshot.py tests/test_gc.py tests/test_migration.py tests/test_keyrotation.py tests/test_quarantine.py tests/test_scrub.py tests/test_events.py tests/test_placement.py tests/test_diag_query.py

Result: **176 passed in 0.24s**.  
git diff --check: passed.

## Remaining issues — not silently declared fixed

- SnapshotStore and GCManager suppress exceptions from accounting callbacks.
- No synchronization protects ResMgr capacity check + mutation or its shared mutable maps/counters.
- Reservation TTL is not enforced and no reservation IDs/lease handles exist.
- Decision log and EventManager event log have distinct schemas and durability behavior.
- No persistence/restart test proves reconstruction of ResMgr child state or aggregate accounting.

## Extraction decision

Do not split ResMgr into independently running managers yet. First freeze an AccountingPort contract with reservation identity, idempotent release, commit/revert semantics, callback failure propagation, concurrency/locking rules, and recovery/reconciliation behavior. Keep ResMgr as the compatibility facade until that contract is tested.
