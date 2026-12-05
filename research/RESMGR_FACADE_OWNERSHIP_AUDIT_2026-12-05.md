# ResMgr Facade Ownership and Lock Coverage Audit — 2026-12-05

**Scope:** Static AST/source inspection of `runtime/resmgr.py`, plus focused
pure-memory tests for all public child compatibility views. This audit does
not prove safety against hostile Python reflection, cross-process access,
filesystem/kernel behavior, or hardware effects.

## 1. Child-manager public surface

The eight historical child-manager attributes now return `_ReadOnlyChildView`
instances rather than live managers:

| Public view | Read-only allowlist | Explicitly blocked mutation examples |
|---|---|---|
| `migration_scheduler` | `list_jobs`, `status` | `create_job`, `tick`, `cancel`, `jobs` |
| `quarantine` | `used_bytes`, `available_bytes`, `list_items`, `get` | `quarantine`, `restore`, `delete`, `items` |
| `update_manager` | `status`, `list_versions`; detached `current`, `versions`, `generations` | `stage`, `verify`, `commit`, `rollback` |
| `snapshot_store` | `total_cost_bytes`, `list_snapshots`, `get` | `create`, `restore`, `delete`, `snapshots` |
| `scrubber` | `status` | `register`, `unregister`, `tick`, `blobs` |
| `gc` | `status`, `list_candidates` | `register_blob`, `unregister_blob`, `sweep`, `collect`, `blobs` |
| `key_rotation` | `status`, `list_jobs` | `create_job`, `tick`, `cancel`, `jobs` |
| `events` | `list_events`, `active_count`, `get` | `emit`, `acknowledge`, `events` |

The view rejects attribute assignment. Every allowlisted method/field access
acquires the parent RLock and returns a deep-copied result. Focused tests verify
all eight views reject representative mutation methods and that mutable field
and nested method results are detached.

## 2. ResMgr method lock inventory

An AST inventory of public methods found:

- Methods decorated with `_resmgr_locked` use the common parent RLock wrapper.
- The eight compatibility properties construct views carrying the parent lock;
  the view acquires it for each read.
- The public methods without the decorator are manually lock-managed:
  `tick_migrations`, `run_migration`, `cancel_migration`, `verify_update`,
  `scrub_tick`, `scrub_all` and `run_key_rotation`.
- The manual methods capture/validate state under the parent lock and release it
  around their bounded callback or multi-tick work. Migration uses
  Prepare/Execute/Finalize with generation/token validation. Update verifier
  receives a detached snapshot and its result is revalidated. Scrubber uses
  per-blob in-flight/generation state and releases the coordination lock around
  staged callbacks. KeyRotation reacquires the parent lock per bounded tick.

No public non-property method lacking both the decorator and an explicit lock
path was found in this source scan. This is a static source result, not a proof
against races in every possible interleaving.

## 3. G1 acceptance evidence

- All eight public child views have allowlist/mutation-boundary tests.
- Detached dataclass/dictionary/list results are tested for Update, Snapshot,
  GC and Scrubber.
- The selected W1.11 pure-memory suite (lifecycle, reconciliation integration
  and matrix, transaction, recovery, lease/fencing, finalizer failure matrix,
  Scrubber staged protocol and child-view contract) passed **109 tests**.
- Selected `py_compile` and `git diff --check` passed.

## 4. Explicit residual boundary

- Python underscore-prefixed fields remain reachable through deliberate
  reflection; this is an API/ownership boundary, not a hostile-code sandbox.
- Standalone child-manager classes retain lower-level APIs and do not gain
  cross-process synchronization from the ResMgr facade.
- Lease/fencing and transaction journal models are in-memory. The transaction
  journal is available only as an optional read-only reconciliation source;
  ResMgr mutations do not transact through it.
- No durable WAL, fsync, storage-side fencing, multi-process authority,
  uncertain disk-commit recovery, real torn-write test, VM, kernel or hardware
  validation has occurred.

## 5. Dependency conclusion

The in-process ownership/lock/finalizer contract (W1.11-G1) has sufficient
software evidence to unblock work that only requires the ResMgr facade and
finalizer ownership, including FS-C2 backend injection after the independent
ABI compatibility gate. The durable cross-process authority (W1.11-G2) remains
open and must be completed with the Storage Fabric/FsService durable backend
work; it must not create a dependency cycle that blocks the mock/backend
interface work needed to implement it.
