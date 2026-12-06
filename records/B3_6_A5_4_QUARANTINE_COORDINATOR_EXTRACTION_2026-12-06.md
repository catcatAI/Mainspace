# W1.13-B3.6-A5.4 — ResMgrQuarantineCoordinator extraction

**Date:** 2026-12-06  
**Status:** ACCEPTED — selected pure/in-memory verification  
**Previous:** B3.6-A5.3 bounded Quarantine admission and retention  
**Next:** B3.6-A5.5 cross-domain ResMgr extraction integration and compatibility closure

## Extracted ownership

Added `runtime/resmgr_quarantine.py::ResMgrQuarantineCoordinator` to own:

- typed USED↔RESERVED transfer saga, including GC blob/root registration, exact Quarantine item publication, CapacityLedger transition, effect-then-raise observation and reversible rollback;
- GC quarantine-root handoff for TTL and early deletion, including external-root retention and candidate-ready checks;
- bounded TTL batch orchestration (maximum 64 items, rotating cursor);
- legacy 24-hour early-delete protocol orchestration;
- terminal Quarantine metadata acknowledgement after verifying restored object-root ownership, live `candidate_ready` GC candidate, or the matching immutable GC collection event.

The coordinator receives references to the existing `CapacityLedger`, `QuarantineZone`, `GCManager` and ResMgr parent RLock. It creates no lock and does not take ownership of `OperationLifecycleLedger` or `ResMgrAccountingPort`.

## Construction and lock protocol

- `ResMgrAccountingPort` is constructed before `GCManager` and before the coordinator. Its transfer effect is a late-bound closure resolving `self._apply_quarantine_transfer(command)` only when invoked after full construction; that compatibility method delegates to `self._quarantine_coordinator.apply_transfer(command)`.
- The coordinator is constructed after `GCManager` and receives the already-existing parent RLock by reference.
- `quarantine_object`, `restore_quarantine`, TTL expiry, early deletion and terminal acknowledgement remain locked ResMgr facade methods. Transfer, handoff, expiry-batch, early-delete and acknowledgement coordinator calls therefore run under the parent lock.
- The facade transfer/restore wrappers now delegate command construction, admission/journal preflight, AccountingPort execution and child transfer-journal append to the coordinator; signatures and result shapes are unchanged.
- No second lock, callback timing change, or new unlocked interval was introduced.

## Compatibility preserved

- `ResMgr._apply_quarantine_transfer()` and `_handoff_quarantine_item()` remain private compatibility delegates.
- Public ResMgr wrapper signatures and result shapes remain unchanged.
- `runtime.quarantine` imports, `_quarantine` / `_gc` compatibility references, child read-only view, transfer receipts, operation journal and evidence projections remain.
- `ResMgrAccountingPort` remains the owner of lifecycle idempotency and calls the coordinator only as its transfer effect.
- U↔R/GC state-machine and failure-reconciliation logic were moved, not redesigned.

## Verification

Explicit selected suite:

```bash
pytest -q \\
  tests/test_resmgr_quarantine_coordinator.py \\
  tests/test_resmgr_quarantine_capacity.py \\
  tests/test_resmgr_quarantine_compatibility.py \\
  tests/test_resmgr_quarantine_transfer.py \\
  tests/test_resmgr_quarantine_transfer_contract.py \\
  tests/test_resmgr_capacity_ledger_integration.py \\
  tests/test_capacity_ledger.py \\
  tests/test_resmgr_contracts.py \\
  tests/test_resmgr_child_observation_contract.py \\
  tests/test_resmgr_compatibility_contract.py
```

**132 passed in 0.33s** in the original combined acceptance run. After moving TTL/early-delete/ack and public transfer/restore wrapper orchestration fully into the coordinator, a focused compatibility/failure-matrix rerun passed **89 tests in 0.21s**. Selected `py_compile` and `git diff --check` passed. Tests verify late-bound callback invocation under the parent lock, coordinator owner references/no child lock, transfer/handoff/public wrapper compatibility delegates, TTL/early-delete/acknowledgement delegation and existing U↔R/GC failure matrix.

## Boundaries and caveats

- `tests/test_quarantine.py` was not executed because it contains `tmp_path` fixtures.
- No filesystem-backed tests, L5/kernel/namespace/mount/Landlock/seccomp tests, VM/Guest tests, device access or hardware tests.
- Coordinator and all child state remain in-process/in-memory; no durable transaction or crash-recovery guarantee is implied.
- No commit or push.
