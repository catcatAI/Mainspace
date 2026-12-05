# ResMgr / Child Manager Lock-Order and Callback Audit — 2026-12-05

**Scope:** Static inspection of ResMgr lock wrapper, child-manager construction, callback injection and callback execution. No runtime concurrency stress was added in this audit; no filesystem/kernel/hardware integration was performed.

## Lock inventory

- ResMgr creates one instance-wide `threading.RLock`; 89 of 90 instance methods are wrapped by `_resmgr_locked` (constructor excluded).
- The reviewed child managers — MigrationScheduler, QuarantineZone, UpdateManager, SnapshotStore, Scrubber, GCManager, KeyRotationManager and EventManager — contain no internal `threading.Lock` / `RLock` declarations in the inspected source.
- Therefore there is no presently demonstrated child-lock → ResMgr-lock inversion in these modules. The common ResMgr entry path acquires ResMgr first and then invokes a child manager; nested callbacks on the same thread re-enter the same RLock.
- This is not a proof of thread safety for direct child-manager access. ResMgr exposes child instances as public attributes, so callers can bypass the wrapper and concurrently mutate unsynchronized child state.

## Callback edges observed

| ResMgr entry | Child callback / extension point | Callback effect |
|---|---|---|
| `tick_migrations` / `run_migration` | MigrationJob.on_commit / on_rollback | Updates ResMgr tier ledger and appends decision records |
| `tick_migrations` / `run_migration` | optional MigrationJob.copier | User-supplied byte transformation called during scheduler tick |
| `verify_update` | optional verifier callable | User-supplied verification callback invoked by UpdateManager |
| UpdateManager construction | reserve/release/commit/rollback closures | Re-enter ResMgr capacity accounting |
| SnapshotStore construction | add_used/remove_used closures | Re-enter ResMgr accounting |
| Scrubber construction | signal_fn | Re-enters ResMgr.report_signal |
| GCManager construction | add_used/remove_used closures | Re-enter ResMgr accounting |
| Key rotation | on_commit/on_rollback | ResMgr installs internal decision-record callbacks |

## Findings

1. The internal callbacks above are synchronous. With current RLock and no child locks, same-thread re-entry is not itself a deadlock.
2. Arbitrary `copier` and `verifier` callbacks execute while the outer ResMgr method still owns the global RLock. A callback that starts another thread, waits for that thread, and that thread calls ResMgr can deadlock. Slow callbacks also block every unrelated ResMgr operation.
3. `run_migration`, `run_key_rotation`, `scrub_all` and similar convenience methods may perform many child ticks while holding the global ResMgr lock, causing long global stalls.
4. Public child-manager attributes allow callers to bypass ResMgr serialization; the child classes themselves do not provide synchronization in the inspected versions.
5. Child managers perform persistence/decision recording and callbacks while called under the global lock. This is safe from the currently observed lock inversion but increases critical-section duration and couples child implementation to ResMgr lock semantics.

## Recommended next engineering batch

- Define ResMgr as the exclusive mutation facade; expose read-only snapshots/status methods rather than mutable child instances.
- Separate short ledger transitions from long-running child work. Use explicit job state/version checks when a child tick must commit back to the ResMgr ledger.
- Do not execute arbitrary verifier/copier/user callbacks while holding the global ResMgr lock. Either reject such callbacks in the facade or use a two-phase callback protocol with state reservation, execution outside the lock, and validated commit/rollback.
- Add a concurrency test where a verifier/copier coordinates with a second thread that calls ResMgr; enforce bounded completion without relying on timing sleeps.
- Add lock-order assertions/documentation before introducing child locks. If child locks are added later, establish a single order and never call external callbacks while holding them.

## Status

Static audit complete. No lock inversion is currently proven in the inspected child-manager implementations. A real callback-under-global-lock deadlock scenario is possible through user-supplied callbacks, and public child-manager escape hatches leave synchronization unenforced. No code changes are made in this audit batch.


## Follow-up implementation note — 2026-12-05

This audit is a historical static snapshot of the code inspected at audit time.
Subsequent W1.11 slices changed the state described above: child managers are
now held behind ResMgr read-only views; migration and Scrubber callback paths
were split into bounded/validated phases; Update verifier callbacks run outside
the parent lock; and in-process child operation journals plus automatic
reconciliation adapters now cover Snapshot, GC, Update and Migration. An
optional in-memory transaction journal can be consumed by a read-only ResMgr
reconciliation adapter. These changes do not make the journal durable or
process-shared, and do not replace the production lease/fencing/WAL acceptance
gates. See `records/W1_11_RES_MGR_LOCK_SLICE_2026-12-05.md` for the sequence and
exact validation scope.
