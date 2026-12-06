# W1.13-B3.6-A5.5 — Quarantine final compatibility review and B3.6 closure

**Date:** 2026-12-06  
**Status:** ACCEPTED — B3.6 CLOSED (scoped extraction)  
**Previous:** B3.6-A5.4 ResMgrQuarantineCoordinator extraction  
**Next:** W4.9 P6b clipping/decoder boundary/async asset/fallback/font shaping/color

## Final source review

### Ownership and extraction

- `runtime/resmgr_quarantine.py::ResMgrQuarantineCoordinator` is the sole implementation owner for ResMgr U↔R transfer effects and Quarantine→GC handoff proof/rollback orchestration.
- `runtime/resmgr.py::_apply_quarantine_transfer()` and `_handoff_quarantine_item()` contain only compatibility delegation; no transfer/GC handoff state-machine implementation remains in ResMgr.
- `ResMgrAccountingPort` still owns typed command/result mapping and `OperationLifecycleLedger.apply_once()`. Its transfer effect is a late-bound lambda through the retained `_apply_quarantine_transfer()` delegate.
- The public `quarantine_object()` / `restore_quarantine()` facade wrappers now delegate command construction, admission/journal preflight, AccountingPort execution and child journal append to the coordinator. TTL expiry, early-delete and terminal acknowledgement wrappers also delegate; ResMgr retains signatures, locking decorators and detached status/capacity/evidence projections.
- Coordinator construction occurs after `GCManager` construction, resolving the prior callback dependency cycle without moving lifecycle ownership or introducing a lock.
- Coordinator receives the exact ResMgr parent RLock by reference and creates no lock. ResMgr remains the sole mutation-lock owner.

### Compatibility and boundaries

- `runtime.quarantine.QuarantineZone` / `QuarantinedItem` imports remain unchanged; the child module remains a low-level owner primitive.
- ResMgr public wrapper signatures and receipt/status shapes are frozen by A5.1/A5.3 tests; A5.5 revalidated that the facade wrappers contain no transfer/GC implementation.
- `_quarantine` / `_gc` compatibility references and transfer-in/out fault-injection hooks remain intact.
- Read-only Quarantine view exposes only byte/count observations and detached projections; live `items`, `_order`, `get()` and mutation methods remain unavailable through the facade.
- Item/journal capacity preflight, explicit GC-proof acknowledgement, rotating 64-item expiry batching and U↔R/GC state machine remain owned by their respective child/coordinator layers.
- Quarantine child journal, GC journal, operation lifecycle evidence and decision diagnostics remain distinct; no durable archive, physical disk reclaim or crash recovery is claimed.

### Test boundary

Final explicit selected pure/in-memory combined matrix:

- Quarantine coordinator/capacity/compatibility/transfer/contract tests;
- CapacityLedger and ResMgr contracts/observation/compatibility tests;
- Migration and KeyRotation coordinator/capacity/compatibility tests;
- exact selected Migration finalizer-failure node IDs.

**134 passed in 0.32s** in the original final acceptance matrix. After the final wrapper-orchestration delegation described above, an expanded cross-domain revalidation suite passed **230 tests in 0.46s**. The 230-test selection spans ResMgr accounting/ledger, child views, compatibility, concurrency, diagnostics/evidence, finalizer failure matrix, KeyRotation, Migration, Quarantine and in-memory lease/recovery/transaction models. The selected-file fixture scan found no `tmp_path`/`tmpdir` in the 230-test selection. Selected `py_compile` and `git diff --check` passed.

`tests/test_quarantine.py` and `tests/test_migration.py` were not run because they contain `tmp_path` fixtures. No filesystem, L5/kernel/namespace/mount/Landlock/seccomp, VM/Guest, device or hardware tests were run.

## Closure decision

B3.6's scoped decomposition/extraction objectives are complete:

- Decision query aggregation extracted to `DecisionQueryService`;
- KeyRotation bounded lifecycle and `ResMgrKeyRotationCoordinator` extracted;
- Migration bounded lifecycle, detached callback actions and `ResMgrMigrationCoordinator` extracted;
- Quarantine bounded item/journal lifecycle and `ResMgrQuarantineCoordinator` extracted.

`ResMgr` intentionally remains the compatibility facade and parent RLock owner. This closure does not claim complete decomposition of all ResMgr responsibilities, durable cross-process transaction authority, filesystem isolation, or kernel/hardware integration.

No commit or push.
