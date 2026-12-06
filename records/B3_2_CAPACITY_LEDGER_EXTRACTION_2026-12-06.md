# W1.13-B3.2 — CapacityLedger Extraction and Legacy Facade Adapter

**Date:** 2026-12-06  
**Status:** ACCEPTED — in-process ledger extraction, facade parity and selected pure/in-memory regression  
**Parent:** W1.13-B3  
**Predecessors:** B3.0 source audit and B3.1 contract freeze ACCEPTED  
**Safety:** selected pure/in-memory tests only; no `tmp_path`, filesystem-backed ResMgr tests, host storage writes, L5/kernel/namespace/mount/Landlock/seccomp, VM/Guest, device or hardware tests.

## 1. New CapacityLedger component

Added `runtime/capacity_ledger.py`. It owns the mutable capacity state formerly stored directly on `ResMgr`:

- raw capacity C;
- object placement records (non-regenerable U and regenerable X);
- legacy aggregate in-flight reservation bucket;
- identified child reservation map;
- frozen state;
- isolation and persistent-swap reserve components;
- committed Update, Snapshot and GC accounting components.

It implements the `CapacityLedgerPort` operations: `snapshot()`, typed `place(ObjectPlacementRecord, quarantine_bytes=0)` and `reclaim(tuple[str, ...])`, plus explicit object tier/remove/restore and accounting transition methods.

`CapacityLedger` deliberately has **no Lock/RLock**. `ResMgr` remains the sole synchronization owner and calls the ledger under its existing parent RLock. No child lock was introduced and lock order did not change.

## 2. ResMgr compatibility facade

`runtime/resmgr.py` remains the composition root and public API. The following delegate to CapacityLedger:
- raw capacity, U/R/P/X calculations, `account()`, `capacity()`, `used_bytes()`, `regenerable_bytes()`, `reserved_bytes()`, `inflight_bytes()`, `free_raw_bytes()`, `available_bytes()`;
- object placement, tier updates, reclaim and quarantine transfer/restore;
- legacy and identified reservation state;
- Update/Snapshot/GC byte accounting.

`account()` retains its existing dictionary keys and `capacity()` retains its backward-compatible dictionary shape. `place`, `reclaim`, `reserve`, `release_reservation`, `freeze`, migration, quarantine and snapshot/GC public method names and result dictionary schemas remain in the facade.

Compatibility projections for legacy private white-box consumers:
- `ResMgr._objects` now returns a detached dictionary snapshot; mutating it cannot alter the ledger.
- `ResMgr._inflight` reads total legacy + identified P; its legacy setter writes only the legacy aggregate bucket.
- `_raw_capacity`, `_freeze`, `_isolation_bytes`, `_swap_persistent_bytes` are property projections into the ledger.
- `_committed_update_bytes`, `_snapshot_bytes`, `_gc_bytes` are read-only projections.

These underscore fields remain compatibility/test surfaces, not supported mutation APIs.

## 3. Reservation isolation

The ledger now separates:
- legacy `reserve(size, ttl, actor)` / `release_reservation(size)` aggregate reservations;
- identified child reservations stored by stable reservation ID.

Update callbacks derive `reservation_id = "update:<version_id>"` from the existing `update:<version_id>:reserve|release` operation IDs. Update commit/rollback and Snapshot/GC accounting deltas now mutate CapacityLedger-owned counters.

A legacy amount-only release can no longer consume an identified child reservation. This is an intentional ownership tightening: the old aggregate API has no identity with which to safely release a child-owned reservation. The public method shape and legacy bucket behavior remain unchanged.

The existing OperationLifecycleLedger still binds operation IDs to domain/action/amount only. CapacityLedger enforces reservation ID and exact amount, but full command-payload binding remains B3.3 work; no stronger idempotency claim is made here.

## 4. Accounting and object transition parity

- `free_raw = max(0, C-U-R-P-X)` and `available = max(0, C-U-R-P)` are computed by CapacityLedger.
- R includes base reserve, isolation bytes, persistent swap bytes and the externally owned QuarantineZone active bytes; Quarantine remains a child manager and its byte count is passed into the ledger snapshot/placement/reservation operations.
- `place()` still checks available capacity before duplicate object ID, preserving the legacy result ordering; object metadata is now a frozen `ObjectPlacementRecord`.
- `reclaim()` still removes only regenerable X records; non-regenerable U objects remain protected.
- Migration and override update only the tier field in the ledger record.
- Quarantine moves a record out of U while the QuarantineZone contributes its bytes to R; restore performs the inverse. Restore checks object-ID collision before changing QuarantineZone state.
- Update commit/rollback, Snapshot deltas and GC deltas retain the existing OperationLifecycleLedger idempotency wrapper and error behavior.

`set_raw_capacity()` now rejects bool, non-integer and negative values instead of silently coercing them. The constructor retains its historical `int(raw_capacity_bytes)` coercion. Capacity may still be lowered below current use; `CapacitySnapshot.conservation_ok` then reports inconsistency rather than hiding overcommit.

## 5. Still deferred

- `AccountingPort.execute(AccountingCommand)` is defined but not yet the live child-manager interface; B3.3 will replace callback bundles with typed operation-aware adapters.
- `HostCapacityProvider` is defined but not injected. Read-only psutil probing remains in ResMgr; no hardware probing experiment was run.
- `OperationLifecycleLedger` still does not bind reservation ID into its operation payload identity; B3.3 must close this.
- `_overrides`, `_signals`, `_recyclable`, Quarantine child state, child job histories, operation journals and event persistence remain outside CapacityLedger.
- No module/package movement occurred. `runtime.resmgr.ResMgr` and child manager module paths remain unchanged.
- No durable WAL/fsync/fencing/recovery claim; G2 remains W2.16.

## 6. Tests

Added:
- `tests/test_capacity_ledger.py` — seven direct ledger tests for C/U/R/P/X ownership, no second lock, legacy-vs-identified reservation separation, exact reservation identity, place/reclaim/tier, quarantine transfer, delta underflow and capacity shrink/validation.
- `tests/test_resmgr_capacity_ledger_integration.py` — six facade parity tests for account/capacity/place/reclaim, identified Update reservations vs legacy release, quarantine/restore, Snapshot/GC accounting, detached `_objects` compatibility projection, strict raw capacity and quarantine restore collision.

Selected suite:

```text
pytest -q \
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

Result: **104 passed in 0.20s**. This includes concurrent place/reclaim/reserve/release conservation, migration callbacks, Update/Snapshot/GC failure/compensation paths, reconciliation, scrub two-phase callbacks and facade parity.

Selected `py_compile` passed for CapacityLedger, ResMgr, contract types and new tests. `git diff --check` passed. Filesystem-backed `tests/test_resmgr.py`, placement/quarantine/snapshot/update/GC/diag/event/benchmark suites were not run because they use `tmp_path` or real filesystem paths.

## 7. Acceptance

- [x] C/U/R/P/X state moved into CapacityLedger.
- [x] ResMgr remains sole lock owner; CapacityLedger has no lock.
- [x] ResMgr public dict API and core call forms preserved.
- [x] Detached `_objects` compatibility snapshot prevents external alias mutation.
- [x] Legacy aggregate and identified child reservation buckets isolated.
- [x] Update reservation/commit/rollback and Snapshot/GC accounting delegate to ledger.
- [x] Place/reclaim/migration/override/quarantine transitions delegate to ledger.
- [x] Quarantine restore collision fails before child state mutation.
- [x] Capacity conservation and concurrency regressions passed.
- [x] Existing finalizer/compensation/reconciliation/scrub callbacks passed selected tests.
- [x] Exact selected pure/in-memory suite 104 passed.
- [x] py_compile and `git diff --check` passed.
- [x] No filesystem/kernel/VM/hardware tests.

**B3.2 ACCEPTED (in-process CapacityLedger extraction; no package move).**

## 8. Next

**NEXT: B3.3 — Typed child AccountingPort adapters and full operation identity binding.** Replace Update/Snapshot/GC callback bundles with explicit AccountingCommand execution, bind operation ID to reservation ID/domain/action/amount/compensation linkage, and preserve the current parent RLock and failure compensation semantics. Do not add child locks or durable WAL in this slice.
