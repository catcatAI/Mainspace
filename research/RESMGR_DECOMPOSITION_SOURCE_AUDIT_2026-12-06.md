# ResMgr Decomposition Source Audit — 2026-12-06

**Work package:** W1.13-B3.0  
**Status:** ACCEPTED — source/static audit only  
**Inputs:** current `runtime/resmgr.py`, all eight child managers, diagnostics/event/journal/operation-lifecycle modules, runtime production callsites, existing W1.11/G0 ResMgr audits.  
**No runtime tests or filesystem operations were run for this audit.**

## 1. Current composition root and API surface

`runtime/resmgr.py` is a 1,332-line composition root and public facade. The AST inventory of `ResMgr` found:

- 106 class methods total, including private helpers and properties;
- 83 public non-property methods;
- 76 public methods decorated by `_resmgr_locked`;
- 7 public methods with explicit manual lock protocols:
  - `tick_migrations`
  - `run_migration`
  - `cancel_migration`
  - `verify_update`
  - `scrub_tick`
  - `scrub_all`
  - `run_key_rotation`

All seven manual methods have explicit lock acquisition/release paths in the inspected source. This is a static control-flow review, not a proof for every possible interleaving.

Public API groups and method counts:

| Domain | Public methods |
|---|---:|
| Capacity/accounting/placement/reclaim/reservation | 19 |
| Migration | 10 |
| Quarantine | 6 |
| Update | 7 |
| Snapshot | 6 |
| Scrub | 5 |
| GC | 11 |
| Key rotation | 8 |
| Events/diagnostics/health/reconciliation | 11 |
| **Total** | **83** |

`runtime.supervisor.Supervisor` is the production composition root. Current production consumers are narrow:
- `Supervisor`: `capacity()`, `health()`;
- `ResMgrMemoryAccountingPort` in `runtime/services/mem.py`: `place()`, `reclaim()`, `has_object()`;
- CLI/UI: event listing/count and decision explanation (`list_events`, `active_event_count`, `why`).

Most of the broad facade surface is consumed by tests and internal orchestration. Tests still directly inspect some private state such as `_objects` and `_migration_scheduler`; these are compatibility/white-box fixtures, not production service contracts.

## 2. State ownership map

### ResMgr-owned core state

- Capacity inputs/ledger: `_raw_capacity`, `_objects`, `_inflight`, `_freeze`, `_overrides`, `_signals`, `_isolation_bytes`, `_swap_persistent_bytes`, `_recyclable`.
- Aggregated child accounting: `_committed_update_bytes`, `_snapshot_bytes`, `_gc_bytes`.
- Coordination: one instance-wide `threading.RLock` (`_lock`).
- Operation authority/evidence: `_operation_lifecycle`, migration operation journal, and child journals owned by Update/Snapshot/GC.
- Composition and callback compatibility: child manager instances, callback closures, `_key_rotation_compat_targets`.

Capacity invariants are encoded in `account()`:
- `C = U + R + P + X + free_raw`;
- `A = C - U - R - P` (regenerable `X` deliberately excluded from available capacity).

`used_bytes()` aggregates non-regenerable `_objects` plus committed Update, Snapshot and GC accounting. `reserved_bytes()` combines base reserve, isolation bytes, persistent swap bytes and Quarantine usage. `ResMgr` is the authoritative aggregate ledger; child managers hold domain-local records and invoke parent callbacks to alter aggregate accounting.

### Eight child managers

| Child | Current owner field | Role | Callback/accounting edge |
|---|---|---|---|
| MigrationScheduler | `_migration_scheduler` | migration jobs, tick state, pending callbacks | ResMgr commit/rollback finalize closures mutate object tier ledger and operation evidence |
| QuarantineZone | `_quarantine` | quarantine items/capacity | ResMgr moves object bytes from U into quarantine reserve R |
| UpdateManager | `_update_manager` | staged versions, roots, generation history | reserve/release/commit/rollback callbacks into ResMgr; operation-aware accounting callback |
| SnapshotStore | `_snapshot_store` | snapshots and retention | add/remove-used and operation-aware accounting callbacks |
| Scrubber | `_scrubber` | blob checks, replicas, in-flight generations, repair proposals | staged repair callback and signal callback into ResMgr |
| GCManager | `_gc` | blobs, roots, candidates, mark/sweep | add/remove-used and operation-aware accounting callbacks |
| KeyRotationManager | `_key_rotation` | rotation jobs and copied KeyedObjects | ResMgr-installed commit/rollback decision callbacks and compatibility write-back targets |
| EventManager | `_events` | event state, dedup, acknowledgements | decision JSONL and event JSONL append callbacks |

The eight public compatibility properties return `_ReadOnlyChildView` allowlists and deep-copied read results. This protects ordinary API use; Python name-mangling/underscore reflection is not a hostile-code security boundary.

## 3. Lock and callback protocol observed

- One ResMgr RLock serializes the capacity ledger and child transitions. Inspected child manager modules do not declare their own `threading.Lock`/`RLock`; no current child-lock inversion is demonstrated.
- The default call order is ResMgr lock → child method. Internal child callbacks may re-enter ResMgr on the same thread through the RLock.
- Migration uses prepare/tick under lock, callback execution outside lock, then generation/token-validated finalize under lock. `run_migration()` releases the parent lock between bounded ticks.
- Update verifier receives a detached `StagedVersion` snapshot outside the parent lock; commit revalidates object identity/state/hash/size/data before applying the result.
- Scrubber's staged repair protocol reserves per-blob generation/in-flight state under the coordination lock, runs extension callbacks outside it, and validates before applying proposals.
- KeyRotation `run_key_rotation()` releases the parent lock between bounded ticks; its manager callback/write-back path remains coupled to ResMgr compatibility targets.
- Snapshot/GC/Update accounting callbacks are synchronous and re-enter the parent lock. They currently execute inside the parent-controlled child transition. Their ordering and failure compensation are part of the accounting contract and must not be broken by moving callbacks mechanically.

## 4. Persistence and evidence boundaries

- `runtime/diag.py` writes `decisions.jsonl` by `mkdir` + text append. There is no fsync, atomic replacement, hash chain, transaction boundary or recovery protocol in this helper.
- `EventManager` appends `events.jsonl` best-effort and catches persistence exceptions; in-memory event publication can therefore succeed while file append fails.
- ChildOperationJournal and OperationLifecycleLedger are append/update-only in-memory structures, not durable journals. Their retained lists/maps have no configured capacity bound in the inspected source.
- EventManager supports explicit pruning of acknowledged events, but the inspected ResMgr public surface does not expose a general automatic retention scheduler. Event/dedup maps can grow until explicitly pruned or superseded.
- SnapshotStore retains `_create_operations` and `_deleted_snapshots` for idempotency; Migration/KeyRotation retain job histories until their GC paths; these histories need explicit bounded-retention semantics before production-scale lifetime claims.
- `runtime/resmgr_lease.py`, `runtime/resmgr_transaction.py` and `runtime/resmgr_recovery.py` are standalone in-memory reference models. Production ResMgr does not import/use their lease grants, fencing epochs, transaction journal or recovery coordinator. Existing reconciliation accepts an optional journal as a read-only observation source only.
- W1.11-G2 durable authority (WAL/fsync, storage-side fencing, cross-process lease authority, torn-write/uncertain-commit recovery) remains deferred to W2.16 and is not part of B3 decomposition acceptance.

## 5. Host observation boundary

When `raw_capacity_bytes` is omitted, `ResMgr.__init__` reads `psutil.disk_usage("/").total`, falling back to virtual memory total on OSError. `capacity()` also reads virtual memory/disk usage when psutil is available. These are read-only host observations. B3 must keep host probing behind an injectable provider/port and must not turn decomposition into device mutation or hardware experiments.

## 6. Decomposition findings / risks

1. **Capacity authority is centralized but not a standalone component.** The U/R/P/X accounting equations, object placement ledger, reservation state, aggregate child bytes and callback effects are all fields/methods on ResMgr.
2. **Child managers are already separate files, but not independent ownership domains.** Their constructors receive parent callbacks; some child state is directly inspected/mutated by ResMgr orchestration (e.g. MigrationScheduler jobs, Scrubber blobs/order, KeyRotation jobs, operation journals).
3. **Callback closures create ownership cycles.** Child transitions call closures that mutate parent ledger state. Extracting a child module without first defining a typed accounting/decision port risks losing atomic ordering or idempotency.
4. **Single parent lock is the current in-process authority.** Introducing child locks during extraction without a lock order and callback protocol would create deadlock risk. B3 must preserve the single-lock model until an explicit alternative is justified.
5. **Diagnostics and capacity are coupled.** `_record()` is called from ledger and child transition paths; EventManager writes both event and decision records. Persistence must be injected without pretending current JSONL append is durable.
6. **Operation evidence is unbounded and volatile.** Journals/ledgers need retention and export policy, but truncation must not destroy evidence needed for in-process idempotency or reconciliation.
7. **G2 reference models are not production integration.** Do not move them into the live ResMgr path or claim durability as a side effect of module extraction.
8. **Compatibility surface is broad.** Keep `runtime.resmgr.ResMgr`, public methods/result dictionaries, child read-only properties and existing import paths as facades until callsite gates pass.

## 7. B3 entry decision

B3 must begin with domain contract/ownership freeze, not file movement. The first implementation slice should define a typed accounting port and the capacity-ledger ownership contract only after the exact C/U/R/P/X transitions, reservation identity, child callback ordering, error propagation and compatibility result schemas are mapped. Keep existing RLock as the sole lock owner during early extraction. Do not combine this work with durable G2, real storage backend, filesystem integration, kernel isolation or hardware bring-up.

**B3.0 ACCEPTED (source/static audit only).** No runtime tests were executed in this audit.
