# ResMgr Extraction Boundary and Compatibility Audit

**Date:** 2026-12-06  
**Status:** B3.6-A0 ACCEPTED — static source/callsite audit only.  
**Scope:** `runtime/resmgr.py`, its collaborators, production importers and test consumers. No module movement.

## 1. Current composition-root baseline

- `runtime/resmgr.py`: **1,673 lines** at audit time; one `ResMgr` class plus `_resmgr_locked` and `_ReadOnlyChildView`.
- `ResMgr` owns the sole parent `threading.RLock`, constructs the CapacityLedger, OperationLifecycleLedger, AccountingPort, child managers, decision/event ports and compatibility projections.
- Extracted ownership modules already present: `runtime/capacity_ledger.py`, `runtime/resmgr_contracts.py`, `runtime/resmgr_accounting.py`, `runtime/operation_lifecycle.py`, `runtime/operation_reconciliation.py`, `runtime/resmgr_evidence.py`.
- Child implementations remain in their legacy import modules: migration, quarantine, update, snapshot, scrub, GC, keyrotation and events.
- `runtime/__init__.py` does not re-export ResMgr. The only production runtime importer of `runtime.resmgr.ResMgr` found in this audit is `runtime/supervisor.py`; tests import it directly across the resource subsystem.
- `tests/test_resmgr.py` imports `ResMgr` and the module constant `EIGHT_GIB`. Keep `EIGHT_GIB` at its current import path or provide a compatibility re-export.

## 2. ResMgr method/ownership map

| Area | Current methods / approximate source range | Main owner/dependencies | Extraction risk |
|---|---|---|---|
| Composition and compatibility views | constructor, private projections, child read-only properties; 102–299 | parent lock, all managers, injected ports | Very high; preserve constructor and private compatibility projections |
| Capacity facade | raw/used/reserved/inflight/free/available/account/capacity/conservation; 300–398 | CapacityLedger + Quarantine R observation | Low; already extracted, keep facade methods |
| Placement and migration | place/migrate/schedule/tick/run/pause/cancel/gc migration; 423–659 | MigrationScheduler, ledger, lifecycle, journal, lock handoff | High; custom prepare/execute/finalize and unlocked callback windows |
| Reclaim/reservation/policy overrides | reclaim/reserve/release/freeze/override; 662–744 | CapacityLedger, decision sink | Medium |
| Quarantine U↔R + GC ownership | `_apply_quarantine_transfer`, `_handoff_quarantine_item`, quarantine/restore/expire/early-delete; 749–1140 | CapacityLedger, QuarantineZone, GCManager, AccountingPort, lifecycle, single parent lock | Very high; effect-then-raise observation, compensation and root handoff are coupled |
| Operation evidence/reconciliation | child history, evidence capacity/export/pins, reconciliation; 1143–1272 | OperationLifecycleLedger, five child journals, pin registry | High; this is the idempotency/reconciliation evidence boundary |
| Update/Snapshot/Scrub/GC child facades | 1278–1443 | respective child managers + AccountingPort | Low-to-medium; mostly stable facade delegation, but public result shapes matter |
| Key rotation orchestration | rotate/tick/run/pause/cancel/status and compatibility write-back; 1449–1550 | KeyRotationManager, caller compatibility targets | Medium; caller-owned terminal objects are synchronized back |
| Diagnostics/events/health | why/explain, event facade, signal/health; 1556–1673 | diag JSONL reader, EventManager, read-only psutil, signal map | Low-to-medium; separate diagnostics from operation authority |

## 3. Lock and callback constraints

- `_resmgr_locked` is applied to the ordinary synchronous facade methods. Do not add a second lock in an extracted collaborator.
- Migration methods intentionally do **not** hold the parent lock for the full operation. `tick_migrations()` prepares under the lock, executes callbacks outside it, then finalizes/revalidates under the lock. `run_migration()` repeats one bounded tick at a time. `cancel_migration()` follows the same prepare/execute/finalize shape.
- `_apply_quarantine_transfer()` is called through `ResMgrAccountingPort` while the parent lock is held; `_handoff_quarantine_item()` is a locked orchestration helper. Moving either without an explicit lock-ownership contract would break atomic observation/compensation assumptions.
- `ResMgr` remains the only lock owner. Collaborators must receive references/callbacks and must not independently acquire a child lock or call extension callbacks under the parent lock.

## 4. Compatibility consumers and constraints

- Production: `runtime/supervisor.py` imports `ResMgr`; Runtime Supervisor constructs it positionally with `root` and shares a typed decision sink by keyword.
- Tests directly import `ResMgr` from `runtime.resmgr`; many tests directly inspect private `_ledger`, `_quarantine`, `_gc`, `_operation_lifecycle`, `_accounting_port`, `_snapshot_store`, `_update_manager`, `_scrubber`, `_key_rotation`, `_events`, `_migration_scheduler` and `_migration_operation_journal`.
- Tests directly import child classes from their current modules (`runtime.migration`, `runtime.quarantine`, `runtime.update`, `runtime.snapshot`, `runtime.scrub`, `runtime.gc`, `runtime.keyrotation`). These paths must remain usable even if implementations later move; keep thin compatibility facades/re-exports.
- Existing `ResMgr` constructor positional prefix is `(root, raw_capacity_bytes, migration_scheduler, scrub_repair_stage_fn)`. New optional dependencies were appended after this prefix; preserve it.
- Preserve public facade method names, keyword-only signatures, dictionary keys/reason strings, event/decision JSONL shapes, read-only child views and the module-level `EIGHT_GIB` import.
- `MigrationScheduler` injection requires an empty instance and is cloned; do not reintroduce mutable alias ownership.

## 5. Dependency observations

- `runtime.resmgr` imports child implementations and their contracts; child modules import `resmgr_contracts` / `resmgr_evidence` but do not import `runtime.resmgr`. No direct ResMgr↔child import cycle was observed.
- `runtime.supervisor` is the only production ResMgr importer. Tests are broad direct consumers, so module moves require compatibility shims even if production import count is small.
- `runtime/resmgr.py` currently has both composition responsibilities and orchestration logic. The most coupled code is Quarantine transfer/GC handoff and Migration callback finalization; the simplest facade-only methods are child status/control delegations.

## 6. Recommended extraction order (no move authorized by A0)

1. **B3.6-A1 compatibility baseline fixtures:** freeze constructor signature, `EIGHT_GIB`, public method signatures, result-shape keys/reason semantics, read-only child views, import paths, JSONL record shape and migration lock/callback behavior. Pure/in-memory tests only; do not invoke filesystem/L5 suites.
2. **First low-coupling extraction candidate:** diagnostics/event facade (query/explain/event methods) behind a typed service while keeping all `ResMgr` methods as locked wrappers. Do not combine this with operation lifecycle/reconciliation in the same move.
3. Extract simple child facade adapters one domain at a time, retaining `runtime.resmgr.ResMgr` wrappers and child-module compatibility imports.
4. Extract KeyRotation orchestration only after compatibility write-back contract is isolated.
5. Extract Migration orchestration only with the current prepare/execute/finalize and generation-token protocol intact.
6. Extract Quarantine U↔R/GC orchestration last; it has the highest cross-owner coupling and requires a dedicated transfer coordinator contract.

## 7. A0 acceptance boundary

- Static AST/method/import/callsite inventory completed.
- Current source sizes, production importer and direct test consumers recorded.
- Lock and callback handoff risks identified.
- No source modules moved or deleted; no constructor/API behavior changed by this audit.
- No runtime tests or filesystem/kernel/VM/hardware tests were run for A0.

**NEXT:** B3.6-A1 compatibility baseline fixtures. No module movement before A1 is accepted.
