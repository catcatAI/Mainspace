# W1.13-B3.3 — Typed Child AccountingPort and Full Operation Identity

**Date:** 2026-12-06  
**Status:** ACCEPTED — typed in-process Update/Snapshot/GC accounting path and selected pure/in-memory regression  
**Parent:** W1.13-B3  
**Predecessors:** B3.0 source audit, B3.1 contracts and B3.2 CapacityLedger extraction ACCEPTED  
**Safety:** selected pure/in-memory tests only; no `tmp_path`, filesystem-backed ResMgr tests, L5/kernel/namespace/mount/Landlock/seccomp, VM/Guest, device or hardware tests.

## 1. Typed accounting adapter

Added `runtime/resmgr_accounting.py` with `ResMgrAccountingPort`, implementing the frozen `AccountingPort.execute(AccountingCommand) -> AccountingResult` protocol.

Supported live operations:
- `RESERVE` / `RELEASE_RESERVATION`: identified reservation ID, exact amount and CapacityLedger mutation;
- `APPLY_DELTA`: Update committed, Snapshot and GC usage domains;
- `COMPENSATE`: exact inverse linked to an original operation; current Update child manager uses it for committed Update rollback.

`TRANSFER` is explicitly rejected by this adapter and remains in the Quarantine/orchestration slice (B3.4). The port is synchronous and assumes the caller holds the parent ResMgr RLock. It creates no lock and performs no filesystem I/O.

`ResMgr` constructs one port over its CapacityLedger and OperationLifecycleLedger and passes it to UpdateManager, SnapshotStore and GCManager. ResMgr no longer supplies callback bundles (`reserve_fn`, `release_fn`, `commit_fn`, `rollback_commit_fn`, `accounting_operation_fn`, `add_used_fn`, `remove_used_fn`) to those three built-in child managers. Their old optional callback parameters remain for standalone/legacy construction compatibility; the production ResMgr path uses the typed port.

## 2. Full operation payload identity

`OperationRecord` now optionally stores `payload_identity`. `OperationLifecycleLedger.apply_once(..., payload_identity=...)` binds an operation ID to the full typed command identity:

- action;
- domain;
- signed amount;
- reservation ID;
- related/original operation ID;
- transfer source and target buckets.

Reusing an operation ID with a different payload fails before the effect. Existing non-typed callsites omit `payload_identity` and retain their prior `(domain, action, amount)` identity behavior.

Lifecycle `domain/action/amount` fields retain their previous compatibility labels (`update/commit`, `snapshot/delta`, `gc/delta`, etc.) so operation reconciliation and existing child evidence continue to agree. The full typed command is stored separately in `payload_identity`.

Compensation commands are checked against the exact original domain/action/amount and linked operation ID. The adapter checks a previously used compensation ID's payload **before** mutating the referenced original lifecycle record; a conflicting compensation replay therefore cannot move a second original operation into compensation state.

## 3. Ambiguous effect and compensation behavior

`OperationLifecycleLedger.require_compensation()` now accepts `allow_applying` (default `True` to preserve the existing Migration callback protocol). `ResMgrAccountingPort` explicitly calls it with `allow_applying=False`: an APPLYING accounting operation has an ambiguous outcome and cannot be blindly compensated.

`UpdateManager.commit()` now fails closed:
- if the commit effect is applied and the response is lost, exact compensation is allowed and the reservation is released after compensation succeeds;
- if commit remains APPLYING/ambiguous or compensation fails, the reservation is retained rather than released;
- cleanup errors are included in the failed result instead of escaping as an unhandled exception.

This preserves P while the U commit outcome is unresolved. It does not claim durable recovery across process exit; OperationLifecycleLedger is still in-memory.

## 4. Child evidence and lifecycle parity

- UpdateManager now appends reserve/commit/release/rollback-commit child evidence after the typed port returns success.
- SnapshotStore and GCManager continue appending their `delta` child evidence after typed accounting success.
- OperationLifecycleLedger uses compatibility action labels matching the existing child journal (`reserve`, `release`, `commit`, `rollback_commit`, `delta`).
- GC unregister no longer applies a second accounting release if the blob was already credited by sweep; it removes the tracking entry without double-decrementing GC usage.
- Reconciliation continues to validate original and compensation operation links; the selected update compensation integration test passes.

## 5. Tests

New `tests/test_resmgr_accounting_port.py` covers:
1. reservation replay and full payload binding (same operation ID, different reservation ID rejected);
2. delta replay, operation-ID payload conflict and exact Update compensation;
3. compensation amount/domain/original-operation validation;
4. ambiguous APPLYING effect cannot be compensated blindly;
5. Update/Snapshot/GC children use the typed port and reconcile successfully;
6. GC unregister after sweep does not double-release;
7. compensation ID payload conflict is rejected before a second original is mutated;
8. typed reservation no-space and reserved-cap errors.

`tests/test_operation_lifecycle.py` adds full payload identity binding, ambiguous APPLYING compensation rejection through the typed path, and payload identity preservation across compensation state transitions.

`tests/test_resmgr_finalizer_failure_matrix.py` now injects response loss at the typed port boundary and adds an Update ambiguous-commit test proving P remains reserved while the operation is APPLYING.

Exact selected suite:

```text
pytest -q \
  tests/test_resmgr_accounting_port.py \
  tests/test_operation_lifecycle.py \
  tests/test_resmgr_finalizer_failure_matrix.py \
  tests/test_operation_reconciliation_integration.py \
  tests/test_operation_reconciliation_matrix.py \
  tests/test_capacity_ledger.py \
  tests/test_resmgr_capacity_ledger_integration.py \
  tests/test_resmgr_concurrency.py \
  tests/test_resmgr_child_view_contract.py \
  tests/test_resmgr_contracts.py \
  tests/test_scrub_two_phase.py
```

Result: **118 passed in 0.20s**. Selected `py_compile` passed for CapacityLedger/contracts/port/OperationLifecycle/ResMgr/Update/Snapshot/GC and affected tests. `git diff --check` passed.

No broad pytest discovery, `tmp_path`, filesystem-backed ResMgr tests, L5/kernel, VM/Guest or hardware tests were run.

## 6. Remaining boundaries

- Quarantine U↔R transfer remains in ResMgr orchestration; AccountingPort `TRANSFER` is not yet live.
- MemoryService still uses the CapacityLedger-backed ResMgr facade (`place/reclaim/has_object`); its dedicated port adapter is not part of this slice.
- Standalone child manager constructors retain legacy callback parameters, but ResMgr no longer wires them for Update/Snapshot/GC.
- HostCapacityProvider remains contract-only; psutil read-only probing remains in ResMgr.
- Child operation journals and OperationLifecycleLedger remain in-memory/unbounded; durable WAL/fsync/fencing/recovery remains W2.16.
- No package/module movement occurred; `runtime.resmgr.ResMgr` remains the facade.

## 7. Acceptance

- [x] ResMgr wires typed AccountingPort into Update/Snapshot/GC.
- [x] Legacy callback constructor forms remain available for standalone compatibility.
- [x] Full operation payload identity includes reservation and compensation links.
- [x] Conflicting compensation ID rejected before changing a second original operation.
- [x] Ambiguous APPLYING operation cannot be blindly compensated through typed port.
- [x] Update keeps reservation when commit compensation is unresolved.
- [x] Child evidence and operation lifecycle labels remain reconciliation-compatible.
- [x] GC sweep/unregister cannot double-release accounting.
- [x] Existing migration compensation semantics preserved through `allow_applying=True` default.
- [x] Exact selected pure/in-memory suite 118 passed.
- [x] py_compile and `git diff --check` passed.
- [x] No filesystem/kernel/VM/hardware tests.

**B3.3 ACCEPTED (typed Update/Snapshot/GC AccountingPort; no package move).**

## 8. Next

**NEXT: B3.4 — Child lifecycle/orchestration boundary.** Move direct child-private-state inspection behind explicit APIs; model Quarantine U↔R as a single atomic transition; preserve Migration Prepare/Execute/Finalize, Scrubber staged proposals, Update verifier snapshot/revalidation and KeyRotation detached-object ownership. Keep one parent RLock and do not add child locks.
