# W1.11 Progress Record — ResMgr Migration Lock Slicing

**Date:** 2026-12-05  
**Scope:** One bounded reduction of ResMgr global-lock hold time.  
**Status:** PARTIAL; W1.11 remains open.

## Evidence reviewed

- `runtime/resmgr.py`: parent-wide `RLock` decorator; public child-manager
  attributes; migration facade; verifier two-phase snapshot implementation.
- `runtime/migration.py`: mutable job scheduler without an internal lock;
  optional copier and commit/rollback callback hooks.
- `runtime/update.py`, `runtime/snapshot.py`, `runtime/gc.py`,
  `runtime/scrub.py`, `runtime/keyrotation.py`: synchronous accounting and
  extension callback edges; child managers have no internal lock in the
  inspected implementations.
- `research/RESMGR_LOCK_ORDER_AUDIT_2026-12-05.md`: no child-lock inversion
  demonstrated; direct child mutation and callback-under-parent-lock remain.

## Change

`ResMgr.run_migration()` no longer holds the global parent lock for the entire
`run_to_completion()` loop. It now validates the job and performs one scheduler
tick per lock acquisition, allowing unrelated ResMgr calls to acquire the
parent lock between ticks. Invalid `max_ticks` values are rejected.

Added `docs/RESMGR_OWNERSHIP_AND_LOCK_PROTOCOL.md` to state the current owner,
legacy escape hatches, supported lock order, callback restrictions, bounded
work rule, cross-process non-capability, and remaining acceptance gates.

## Second slice — child-manager read-only views

- ResMgr now stores its child managers under underscore-prefixed private
  attributes and exposes the legacy public attribute names as allowlisted
  diagnostic views.
- View methods/fields return detached deep copies; attribute assignment is
  rejected. External mutation through the old public names can no longer alter
  the owned child-manager state.
- Existing tests were migrated so deliberate corruption is explicit white-box
  fault injection against private internals; normal observation uses ResMgr
  facade/status methods or detached views.
- Focused child-manager regression: **102 passed in 0.19s** across ResMgr,
  migration, update, scrub and GC tests. This included legacy tests using
  temporary directories; no L5/kernel/hardware test was run.

## Safety and limitations

- Python underscore privacy is not a hostile-code security boundary.
- Injected `MigrationScheduler` instances are now required to be empty and
  cloned on construction; pre-populated schedulers are rejected so jobs cannot
  bypass ResMgr accounting callback installation.
- The views acquire the parent RLock while taking detached snapshots. They are
  diagnostic compatibility surfaces, not mutation APIs; calls through them are
  not a substitute for ResMgr facade methods.
- No kernel, namespace, mount, device, filesystem backend, KVM, or hardware
  integration was executed.
- No claim of cross-process coordination is made; it is explicitly absent.
- Child manager public names expose detached read-only views; Python private
  attributes remain reachable by deliberate reflection. Injected scheduler
  aliasing is addressed by empty-instance cloning.
- `scrub_all()` was subsequently changed to bounded `scrub_tick()` steps.
- Arbitrary migration copiers remain rejected by the ResMgr facade.
- Child managers still do not have hostile-code security isolation or
  cross-process ownership tokens.

## Validation (first two slices)

The migration and child-view focused results are recorded above. The later
Scrubber slice has its own validation record below. Do not run `tests/l5` or
broad filesystem/kernel integration suites.


## Third slice — Scrubber callback two-phase commit

- ResMgr `scrub_tick()` now owns the lock only around capture/commit phases;
  `repair_fn`, `isolate_fn` and `signal_fn` execute with the parent lock
  released. `scrub_all()` drives bounded ticks rather than holding the lock
  for its entire loop.
- Each blob scrub captures a detached snapshot and generation token, marks
  the blob in-flight, and commits only if the blob still exists at the same
  generation. Concurrent/reentrant ticks skip in-flight blobs; unregister
  invalidates the token; stale callback results are returned as `stale` and
  do not alter scrub accounting.
- Isolation and health signals are post-commit best-effort notifications.
  Callback exceptions do not undo the committed state.
- Compatibility: `repair_fn(blob_id, replica_id) -> bool` is unchanged. Its
  boolean remains the success decision. Because legacy callbacks may perform
  external side effects, those effects cannot be rolled back if the generation
  becomes stale. This is explicitly not a transactional repair-output API;
  staged immutable repair output and owner-controlled apply remain future work.
- Focused pure-memory validation: `tests/test_scrub_two_phase.py` plus
  `tests/test_resmgr_concurrency.py` — **13 passed** (including ResMgr facade lock availability and stale unregister). `py_compile` and
  `git diff --check` passed. No tmp_path tests, L5, kernel, namespace, mount,
  KVM, VM or hardware tests were run in this slice.


## Callback surface audit follow-up

Static inspection of the current ResMgr wiring found:

- `verify_update()` and Scrubber extension callbacks are the externally supplied
  callback paths; both now execute outside the parent lock and validate a
  captured token/snapshot before accepting results.
- Migration `on_commit`/`on_rollback`, UpdateManager reserve/release/commit/
  rollback accounting, SnapshotStore accounting, GC accounting, and
  KeyRotation commit/rollback hooks are installed internally by ResMgr. They
  remain synchronous under the parent lock and must stay bounded and free of
  arbitrary user code.
- `ResMgr.rotate_keys()` now snapshots caller-owned mutable `KeyedObject`
  instances and list. Caller references are terminal-only write-back sinks,
  not authoritative state; those references are released after mirroring.
- No cross-process lease, fencing epoch, durable transaction log, or crash
  recovery coordinator was found. W1.11 remains PARTIAL / NEXT.


## Fourth slice — staged Scrubber repair and KeyRotation input ownership

- Added immutable `RepairProposal` and preferred `repair_stage_fn` callback.
  The callback receives detached target/replica snapshots and returns staged
  bytes plus source identity and SHA-256. Scrubber applies bytes only after
  validating both target and source replica generations; stale source or target
  results are discarded. Invalid proposals are rejected and follow isolation
  policy. ResMgr exposes the stager as the additive constructor argument
  `scrub_repair_stage_fn`.
- Legacy `repair_fn(blob_id, replica_id) -> bool` remains compatible but is
  explicitly non-transactional: external effects cannot be rolled back after
  a stale result. New integrations should use staged proposals.
- `ResMgr.rotate_keys()` now snapshots the caller list and exact KeyedObject
  instances into manager-owned objects. Original objects receive a terminal
  result mirror (complete/fail/cancel/rollback), then the manager releases
  those compatibility references. Caller mutation during an active job no
  longer mutates authoritative rotation state. Direct KeyRotationManager use
  remains a lower-level API without this facade guarantee.
- `ResMgr.run_key_rotation()` now releases the parent lock between bounded
  rotation ticks, matching the migration runner's lock-slicing rule.
- Staged proposal validation additionally requires exact source replica identity,
  payload bytes and expected hash; a stager cannot substitute unrelated data.
- Explicitly selected pure-memory tests: **28 passed in 0.10s**; `py_compile`
  and `git diff --check` passed. No fixture-based filesystem tests were part of
  this accepted run.


## Fifth slice — lease/fencing reference model (not production coordination)

- Added `runtime/resmgr_lease.py`: immutable `LeaseGrant`, `LeaseBackend`
  contract and thread-safe `InMemoryLeaseBackend` reference model.
- Model behavior: one active owner per resource, TTL expiry, exact-grant
  renewal/release, monotonic per-resource fencing epoch and stale-owner
  rejection after expiry/reacquisition.
- Added five deterministic pure-memory tests. They validate the reference
  model only; they do not start multiple processes or use filesystem locks.
- The model is intentionally not wired into ResMgr. A real backend still needs
  durable epoch persistence, storage-side fencing enforcement on every write,
  transaction journal/replay and crash recovery. W1.11 remains PARTIAL / NEXT.


## Sixth slice — transaction journal / replay reference model

- Added `runtime/resmgr_transaction.py`: `TransactionRecord`,
  `TransactionJournal` protocol and `InMemoryTransactionJournal` reference
  implementation.
- Modeled prepare/commit/abort, exact transaction ID + payload idempotency,
  fencing grant validation at append, terminal-state rejection, contiguous
  per-resource sequence, non-regressing epochs, payload checksum validation,
  and committed-only replay.
- Prepared-only and aborted transactions are not projected. Commit is visible
  once; stale/expired owners cannot append a terminal marker. Replay rejects
  sequence gaps, duplicate/invalid phase order and checksum mismatch.
- Added six pure-memory tests (together with six lease-model tests: 12 passed).
  This is not a durable journal: no filesystem, fsync, process-shared storage,
  storage-side fencing, torn-write recovery, hash-chain persistence or atomic
  checkpoint publication is implemented.
- Updated the production contract: write-ahead ordering, storage-side fencing,
  deterministic replay, checkpoint sequence/hash, crash matrix and fail-closed
  recovery are mandatory. W1.11 remains PARTIAL / NEXT.


## Current combined W1.11 focused acceptance

- Explicitly selected pure-memory suite covering Scrubber staged repair,
  ResMgr concurrency, KeyRotation ownership, lease model and transaction
  journal model: **35 passed in 0.09s**.
- `py_compile` passed for all touched runtime/test modules; `git diff --check`
  passed.
- No `tmp_path`-backed tests, filesystem integration, L5, namespace, mount,
  Landlock, seccomp, KVM, VM or hardware tests were selected.
- This result validates Python reference-model and in-process behavior only;
  it does not validate durable storage, cross-process exclusion, kernel
  isolation or hardware safety.


## Seventh slice — checkpoint and crash-recovery reference model

- Added `runtime/resmgr_recovery.py` and `tests/test_resmgr_recovery_model.py`.
- `CapacityProjection` enforces integer deltas and the invariant
  `used_bytes >= 0`, `reserved_bytes >= 0`, and
  `used_bytes + reserved_bytes <= capacity_bytes`.
- `Checkpoint` binds resource/schema, last sequence, last committed sequence,
  journal-prefix digest and projection snapshot with a checksum.
- `InMemoryCheckpointStore` separates staged candidates from published state;
  recovery ignores unpublished candidates. Checkpoints are accepted only at a
  transaction-terminal boundary, with matching journal prefix, sequence,
  digest, checksum and recomputed projection.
- Recovery validates the full journal, restores the verified snapshot and
  applies only committed suffix records. Repeated recovery is deterministic;
  retaining the full journal after checkpoint publication is safe in this
  model. Corruption and capacity violations fail closed.
- Crash matrix covered in pure memory: before prepare; after prepare; after
  commit but before projection; abort; unpublished candidate; published
  checkpoint with uncleared journal; repeated recovery; sequence/checksum/
  prefix corruption; checkpoint splitting an open transaction; and capacity
  overcommit/underflow.
- Explicitly selected pure-memory tests across lease, transaction and recovery
  models: **23 passed**. `py_compile` and `git diff --check` passed.
- Limitations: no durable WAL, fsync, torn-write handling, hash-chain, durable
  fencing, storage-side fencing, atomic on-disk checkpoint publication, or
  actual process crash. In-memory append is modeled as atomic; uncertain commit
  outcome during a real append remains a production requirement. No L5,
  namespace, mount, Landlock, seccomp, KVM, VM or hardware tests were run.

## Current combined W1.11 focused acceptance after seventh slice

- Explicitly selected pure-memory suite across Scrubber staged repair,
  ResMgr concurrency, KeyRotation ownership, lease/fencing, transaction
  journal and checkpoint/recovery: **46 passed in 0.10s**.
- `py_compile` passed for the touched runtime/test modules; `git diff --check`
  passed. Five governing/status documents were confirmed present and non-empty.
- This remains software/reference-model validation only. No filesystem-backed
  tests, L5, namespace, mount, Landlock, seccomp, KVM, VM or hardware tests were
  run. No commit or push was performed.


## Eighth slice — orphaned PREPARE resolution and journal serialization

- `InMemoryTransactionJournal` now serializes transaction index, append and
  sequence mutations with an in-process `RLock`; read snapshots are copied
  under the same lock. This is thread-level model serialization only.
- A successor lease holder with a newer fencing epoch may ABORT an orphaned
  PREPARE. It may not COMMIT work prepared under an older epoch. Replay requires
  COMMIT epoch equality and permits ABORT only at an epoch not lower than the
  prepare epoch. Stale former owners remain unable to append.
- Added deterministic threaded tests for duplicate concurrent prepare/commit,
  independent concurrent transactions, contiguous sequence allocation, and
  successor-owner abort followed by valid checkpoint/recovery.
- This resolves the previously identified model dead-end where an expired
  owner's PREPARE could remain permanently non-terminal and prevent any later
  checkpoint. It does not decide arbitrary business intent: successor policy
  defaults to abort, never silently commits old work.


## Ninth slice — capacity check-and-commit race model

- Added `CapacityTransactionCoordinator` to the pure-memory recovery model.
  It serializes capacity projection, invariant validation and journal commit
  under one per-resource in-process coordinator lock.
- Competing transactions each attempting to consume 60 bytes from a 100-byte
  capacity cannot both commit: one commits, the other remains prepared and can
  be explicitly aborted. The recovered projection remains 60 bytes, never 120.
- Added idempotent coordinator commit, wrong-resource rejection, and paired
  reservation-to-used conversion/release tests. The invariant accounts for
  `used + reserved`, not only used bytes.
- Boundary: every capacity commit for a resource must use the same coordinator
  instance. Direct journal commits bypass capacity validation; multiple
  coordinator instances/processes are not coordinated. Production storage-side
  atomic fencing and durable accounting are still absent.


## Combined focused acceptance after eighth/ninth slices

- Explicitly selected suite across Scrubber staged repair, ResMgr concurrency,
  lease/fencing, transaction journal, checkpoint/recovery, capacity coordinator
  and KeyRotation ownership: **54 passed in 0.12s**.
- `py_compile` passed for selected runtime/test modules; `git diff --check`
  passed. W1.11 remains PARTIAL / NEXT.
- This does not close all pause/cancel/finalizer/child-accounting races, nor
  provide production process-shared ownership, durable WAL, storage-side
  fencing, crash recovery or hardware safety. No L5/kernel/VM/hardware tests;
  no commit or push.


## Tenth slice — child-manager accounting failure matrix

- Static inspection found SnapshotStore and GCManager paths that swallowed
  parent accounting callback exceptions and nevertheless published/deleted
  child state. This could leave parent accounting and child-manager ownership
  inconsistent.
- Snapshot creation now fails without publishing a snapshot when reservation
  accounting fails. Snapshot deletion retains its record when release accounting
  fails.
- GC blob registration now fails without publishing the blob when reservation
  accounting fails. Unregister retains the blob when release accounting fails.
  Sweep does not publish a reclaim candidate or increment swept statistics if
  the parent capacity-credit callback fails.
- Added `tests/test_resmgr_finalizer_failure_matrix.py` with pure-memory
  pre-effect failure injection for all five transitions.
- Combined explicitly selected pure-memory W1.11 regression set, including
  Scrubber, ResMgr concurrency, lease, transaction, recovery and the new
  failure matrix: **56 passed in 0.13s**.
- Boundary: a callback that mutates parent accounting and then raises remains
  ambiguous because the current size-only callback contract has no operation
  token/shared transaction. These changes assume callback failure means no
  effect was committed; production idempotency tokens or a shared journal are
  still required. No durable or cross-process atomicity is claimed.
- No filesystem-backed tests, L5, namespace, mount, Landlock, seccomp, KVM,
  VM or hardware tests were run. No commit or push was performed.


## Eleventh slice — idempotent accounting operation IDs

- Added optional `accounting_operation_fn(operation_id, signed_delta)` to
  SnapshotStore and GCManager. ResMgr supplies an in-process idempotency ledger
  protected by its parent RLock; each ID is bound to `(domain, delta)`, exact
  replay is a no-op, and payload mismatch is rejected.
- Snapshot create accepts a caller-stable operation ID. A successful replay
  with identical payload returns the original Snapshot; reusing the ID with a
  different payload is rejected. Delete replay is terminal/idempotent.
- GC register replay for the same blob ID and size is idempotent; size mismatch
  is rejected. GC reserve/release IDs are derived from blob identity and phase,
  so sweep retry after an accounting response loss does not double-credit.
- Added effect-then-raise fault injection: the parent accounting operation is
  applied and then the callback raises, simulating response loss. Retrying
  Snapshot create/delete and GC register/sweep preserves one accounting delta.
- Latest explicitly selected pure-memory W1.11 regression set, including the
  final payload-mismatch assertion: **63 passed in 0.16s**. Selected `py_compile`
  and `git diff --check` passed.
- Boundary: the operation ledger is volatile, process-local and unconnected to
  the in-memory transaction journal. It has no durable replay, cross-process
  fencing, compaction or crash recovery. Snapshot create retry after an
  ambiguous failure must resupply the returned operation ID. Legacy size-only
  callback consumers retain weaker semantics. W1.11 remains PARTIAL / NEXT.
- No L5, namespace, mount, Landlock, seccomp, KVM, VM, filesystem integration or
  hardware tests; no commit or push.


## Twelfth slice — UpdateManager accounting retries

- UpdateManager gained an optional typed accounting callback with stable
  operation IDs for stage reserve, commit, reservation release and committed
  accounting compensation. ResMgr routes it through the shared in-process
  operation ledger, binding each ID to action + amount.
- Stage reserve fault injection applies the parent reservation and then raises;
  retrying the same version ID succeeds without a second reservation.
- Commit fault injection applies committed-byte accounting and then raises;
  the failure path issues an idempotent compensation, restores the previous
  generation, releases the reservation and preserves conservation.
- Latest selected pure-memory W1.11 regression set: **65 passed in 0.14s**;
  selected `py_compile` and `git diff --check` passed.
- Boundary: volatile in-process operation ledger only. Compensation failure
  still needs durable journal/reconciliation; this is not crash-atomic.
  MigrationScheduler commit/rollback callback ownership remains the next
  lifecycle target. W1.11 remains PARTIAL / NEXT.
- No L5, namespace, mount, Landlock, seccomp, KVM, VM, filesystem integration
  or hardware tests; no commit or push.


## Thirteenth slice — MigrationScheduler commit/rollback lifecycle

- Added scheduler-assigned monotonically increasing job generations and
  operation-aware callbacks. Stable IDs are
  `migration:<job_id>:g<generation>:commit|rollback`.
- ResMgr migration callbacks now validate the current object tier before
  applying commit/rollback; stale tier transitions fail closed instead of
  overwriting a value changed by another owner.
- `committed` is no longer set before the commit callback succeeds. Callback
  completion is tracked separately. Commit effect-then-raise invokes rollback;
  ResMgr accepts the already-applied destination tier and restores the original
  tier.
- Rollback callback exceptions are no longer swallowed. The job enters
  `ROLLING_BACK`, preserves its intended terminal state, and retries with the
  same operation ID on a later tick. Staged destination bytes and terminal
  `rolled_back` state are published only after callback success.
- Repeated cancellation of an already-cancelled job is idempotent.
- Fault injection covers ResMgr commit effect-then-raise and tier restoration,
  rollback callback effect/response loss and later retry, duplicate cancel,
  and monotonic generation assignment.
- Latest explicitly selected pure-memory W1.11 regression set: **69 passed in
  0.15s**; selected `py_compile` and `git diff --check` passed.
- Remaining boundary: no durable/cross-process callback ledger or fencing.
  `tick_migrations()` still invokes callbacks while holding the parent RLock;
  `run_migration()` releases it between ticks but not during a tick. A safe
  prepare/execute/finalize split is still required before claiming all callback
  work is outside the parent lock. W1.11 remains PARTIAL / NEXT.
- No L5, namespace, mount, Landlock, seccomp, KVM, VM, filesystem integration
  or hardware tests; no commit or push.


## Fourteenth slice — MigrationScheduler prepare/execute/finalize

- Added deferred callback actions bound to job ID, scheduler generation, phase,
  stable operation ID and prepare timestamp.
- ResMgr `tick_migrations()` now performs Prepare under parent lock, Execute
  without parent lock, and Finalize after reacquiring parent lock. `run_migration`
  uses this facade for each bounded tick; `cancel_migration` uses deferred
  rollback callback execution too.
- Extension callbacks receive detached deep-copied MigrationJob snapshots,
  not the authoritative mutable job. ResMgr tier mutation and event recording
  moved into finalize hooks under the parent lock.
- Finalize revalidates generation and callback token. A commit result arriving
  after cancellation/state supersession is not published as successful; it
  schedules rollback compensation. Replaced-job/stale callback actions reject.
- Added lock ownership assertions for both commit and rollback callbacks,
  detached-snapshot mutation test, stale commit-after-cancel compensation test,
  and replaced-generation rejection test.
- Latest selected pure-memory W1.11 regression set: **73 passed in 0.16s**;
  selected `py_compile` and `git diff --check` passed.
- Boundary: standalone `MigrationScheduler.tick()` retains synchronous callback
  compatibility. The no-parent-lock guarantee is specifically the ResMgr
  facade path. Operation IDs are not durable or cross-process; irreversible
  extension effects still require callback-side idempotency/compensation.
  This is not crash consistency or distributed fencing. W1.11 remains PARTIAL.
- No L5, namespace, mount, Landlock, seccomp, KVM, VM, filesystem integration
  or hardware tests; no commit or push.


## Fifteenth slice — shared operation lifecycle authority

- Added `runtime/operation_lifecycle.py`: immutable `OperationRecord`, explicit
  `APPLYING`, `APPLIED`, `COMPENSATION_REQUIRED`, `COMPENSATING`,
  `COMPENSATED` and `FAILED` state vocabulary, payload-bound operation IDs,
  exact replay and compensation identity validation. If an effect raises, the
  record remains `APPLYING` and blocks blind replay. The ledger is caller-locked
  and memory-only.
- ResMgr now owns one `OperationLifecycleLedger`; the former untyped
  `_accounting_operations` dictionary is replaced by this authority. Update,
  Snapshot and GC accounting adapters share it while retaining existing stable
  operation ID formats.
- Migration commit/rollback finalizers now publish through the same ledger. A
  rollback associated with a previously applied migration commit records its
  compensation relationship and terminal compensation state. Update committed
  accounting rollback is linked to the original commit operation; failed
  compensation remains retryable and records the failure reason.
- Added deterministic pure-memory lifecycle tests for exact replay, payload
  mismatch, failed effects, compensation retry and immutable compensation ID.
- Validation: initial lifecycle/finalizer selection passed **23 tests**; after
  adding direct in-memory ResMgr Update and Migration lifecycle integration
  cases, the final focused selection passed **26 tests**. An additional run reported
  **40 passed** across lifecycle/finalizer/migration selections. Note: the latter
  command included `tests/test_migration.py`, whose tests use `tmp_path`; this
  was outside the intended no-filesystem-test boundary and is recorded as a
  validation-boundary deviation. No kernel/L5/VM/hardware tests were run.
- Final selected `py_compile` and `git diff --check` passed after the code and
  test changes. No broad suite was run.
- Limits: in-memory/process-local only; no WAL, fsync, durable replay,
  cross-process lease/fencing, or crash-safe compensation. `APPLIED` is not a
  durable commit. This does not yet make all child object records and parent
  accounting one atomic transaction. W1.11 remains PARTIAL / NEXT.
- No commit or push.


## Sixteenth slice — cross-subsystem reconciliation contract

- Added `runtime/operation_reconciliation.py` with immutable child operation
  observations, reconciliation findings/reports and deterministic statuses.
- The coordinator compares operation identity/payload/state, compensation
  relationships and optional transaction journal phases. It distinguishes
  ambiguous APPLYING outcomes, missing/orphan child evidence, payload/state
  mismatch, missing compensation, pending PREPARE and COMMIT/ABORT conflicts.
- Only an all-CONSISTENT report is marked `safe_to_continue`. Missing evidence
  is not interpreted as proof of absent child state. Reconciliation is read-only
  and never retries or repairs.
- Added `ResMgr.reconcile_operation_lifecycle()` as a parent-lock-protected
  entry point using the shared lifecycle authority and detached observations.
- Added pure-memory tests for missing evidence, matching terminal transaction,
  unresolved APPLYING, ABORT conflict, orphan child evidence, payload mismatch,
  compensation linkage/publication and ResMgr integration.
- Validation: focused lifecycle/reconciliation selection **12 passed**;
  `py_compile` and `git diff --check` passed. No broad suite or filesystem tests.
- Limits: child observations are currently adapter-supplied; automatic complete
  adapters for Update/Snapshot/GC/Migration and durable journal integration are
  not complete. This is not automatic recovery, WAL, crash consistency, or
  cross-process fencing. W1.11 remains PARTIAL / NEXT.
- No L5, namespace, mount, Landlock, seccomp, KVM, VM or hardware tests; no
  commit or push.


## Seventeenth slice — automatic child evidence adapters

- Added `runtime/child_operation_journal.py`: immutable append-only in-process
  lifecycle events, operation-ID payload binding, exact duplicate suppression,
  and detached latest observations. Evidence is retained independently of
  current child objects; journals are explicitly not durable.
- SnapshotStore records create/reserve and delete/release evidence. A replay of
  a completed create operation after its snapshot was deleted now fails closed
  instead of resurrecting a new snapshot without a second accounting effect.
- GCManager records blob reserve/release and a separate physical collection
  event. The collection event remains inspectable after the blob and candidate
  have been removed; collection is not confused with capacity accounting.
- UpdateManager accounting callbacks now publish reserve/release/commit and
  committed-compensation evidence into its child journal, including compensation
  linkage. Generation transitions remain explicit in event state fields.
- ResMgr migration finalizers publish job-generation-bound commit/rollback
  evidence. Rollback evidence links to its commit operation when applicable.
- `ResMgr.child_operation_history()` exposes immutable per-subsystem histories.
  `reconcile_operation_lifecycle()` now auto-collects observations from all four
  child journals by default; explicit observations remain supported for tests.
  Reconciliation requires evidence for both the original effect and its
  compensation; a compensation record cannot conceal missing original evidence.
- Added pure-memory integration coverage for Snapshot create/delete, GC
  reserve/sweep/collect, Update stage/commit/rollback, Migration commit,
  post-delete Snapshot replay, and a migration evidence-publication failure
  followed by compensation. The latter correctly remains NOT safe to continue
  because original child-effect evidence is missing.
- Focused pure-memory selection: **17 passed in 0.05s**. Selected `py_compile`
  and `git diff --check` passed. No tmp_path/filesystem tests, broad suite, L5,
  namespace, mount, Landlock, seccomp, KVM, VM or hardware tests.
- Limits: all journals and lifecycle authority remain volatile and local to one
  ResMgr instance. Transaction phase observations are still caller-supplied;
  no durable WAL, fsync, process-shared journal, cross-process fencing, automatic
  crash recovery or atomic multi-subsystem commit is implemented. W1.11 remains
  PARTIAL / NEXT. No commit or push.


## Eighteenth slice — transaction journal reconciliation adapter

- Extended `ResMgr.reconcile_operation_lifecycle()` with an optional read-only
  `InMemoryTransactionJournal` adapter (`transaction_journal` plus
  `transaction_resource_id`). The adapter first invokes full journal replay
  validation, covering sequence continuity, payload digests, legal phase
  transitions and fencing epoch rules.
- Transaction payloads bind `operation_id`, `domain`, `action` and `amount` to
  the shared lifecycle authority. PREPARE/COMMIT/ABORT phases are translated
  automatically; malformed/orphan bindings, payload mismatch, duplicate
  transaction claims and caller/journal phase conflicts fail closed.
- The adapter consumes the latest phase of a transaction after validating its
  complete history; a valid PREPARE followed by COMMIT is not misclassified as
  a duplicate transaction.
- Added pure-memory cases for pending PREPARE, terminal COMMIT, ABORT conflicting
  with an applied child operation, payload mismatch, orphan operation binding,
  and two transactions claiming one lifecycle operation.
- Focused pure-memory lifecycle/reconciliation selection: **22 passed in
  0.06s**; selected `py_compile` and `git diff --check` passed.
- Limits: this is a read-only adapter for an explicitly supplied in-memory
  journal. ResMgr accounting mutations do not yet execute through a shared
  transaction coordinator; the journal is not durable/process-shared, and no
  WAL/fsync, storage-side fencing, uncertain-commit recovery or atomic
  multi-subsystem transaction is implemented. W1.11 remains PARTIAL / NEXT.
- No filesystem/tmp_path tests, broad suite, L5/kernel/VM/hardware tests; no
  commit or push.


## Nineteenth slice — cross-subsystem reconciliation failure matrix

- Added `tests/test_operation_reconciliation_matrix.py` as an integrated
  pure-memory failure matrix across Snapshot, GC, Update and Migration.
- For every child domain, remove all its observations and verify the shared
  reconciliation report refuses `safe_to_continue`; independently mutate a
  child amount and verify payload mismatch is reported.
- Added explicit checks that a compensated Update cannot hide missing original
  commit evidence or missing compensation evidence, and that orphan child
  evidence is not silently ignored.
- Combined selected W1.11 pure-memory regression set (lifecycle, reconciliation
  integration/matrix, transaction, recovery, lease/fencing, finalizer failure
  matrix and staged Scrubber): **95 passed in 0.16s**. Selected `py_compile` and
  `git diff --check` passed.
- This is a software contract/fault matrix only. It does not validate durable
  journals, cross-process ownership, kernel isolation, filesystem integration,
  VM behavior or hardware safety. W1.11 remains PARTIAL / NEXT.
- No filesystem/tmp_path tests, broad suite, L5/kernel/VM/hardware tests; no
  commit or push.


## Twentieth slice — transaction record schema and hash-chain conformance

- Extended the in-memory `TransactionRecord` to carry schema version, owner
  identity, previous-record digest and record digest in addition to sequence,
  resource, transaction, fencing epoch, phase and payload digest.
- `InMemoryTransactionJournal` now computes a deterministic per-resource hash
  chain from all authoritative record fields. Replay validates schema version,
  owner identity presence, previous digest, record digest, sequence, payload
  digest, transaction phase ordering and fencing epoch.
- Duplicate PREPARE replay is now bound to the original owner and fencing epoch;
  a successor cannot silently reclaim the same transaction ID as a new PREPARE.
  Successor ABORT of an orphan PREPARE remains explicitly supported.
- Checkpoint prefix digests now include the expanded record schema and hash-chain
  fields, so the checkpoint binds the exact journal records.
- Added pure-memory tests for owner/schema/previous-digest tampering and
  cross-epoch duplicate PREPARE rejection. Injected response loss after an
  in-memory PREPARE/COMMIT append and verified retry resolves by the same
  transaction ID without duplicate sequence or capacity projection. A corrupted
  terminal tail is rejected by record-digest validation rather than skipped.
- Combined selected W1.11 pure-memory regression set: **100 passed in 0.15s**.
  Selected `py_compile` and `git diff --check` passed.
- D1 is accepted as a pure-memory reference-model baseline only. Hash chaining
  in Python memory is not durable storage, tamper-proof storage, fsync,
  storage-side fencing or a real crash/torn-write test. The response-loss injection happens after an
  in-memory append returns; the corrupted-tail case is white-box memory
  injection, not a torn or uncertain disk write. W1.11 remains PARTIAL / NEXT; no filesystem, L5,
  VM or hardware tests; no commit or push.


## Twenty-first slice — facade ownership/lock coverage audit and gate split

- Added `research/RESMGR_FACADE_OWNERSHIP_AUDIT_2026-12-05.md` with an AST
  inventory of all public ResMgr methods and the eight public child views.
  All public non-property methods are either `_resmgr_locked` or use explicit
  parent-lock sections; manual paths release the lock around callbacks or
  bounded multi-tick work and validate before publishing results.
- Added `tests/test_resmgr_child_view_contract.py`: all eight compatibility
  views reject representative mutation APIs; view assignment is rejected;
  Update/Snapshot/GC/Scrubber mutable results are detached. Focused tests:
  **9 passed**.
- Combined selected W1.11 pure-memory regression set: **109 passed in 0.16s**;
  selected `py_compile` and `git diff --check` passed.
- Accepted **W1.11-G1**: in-process owner/lock/finalizer/child-history and
  reconciliation software contract. This is not a security boundary against
  deliberate Python private-attribute reflection.
- Split **W1.11-G2** as OPEN / DEFERRED: production durable lease/epoch,
  storage-side fencing, WAL/fsync, cross-process authority, participant
  projections and crash recovery. These require W2 storage contracts and are
  now a W2.16 durable integration gate.
- Corrected the dependency cycle: W2.3 FS-C2 backend injection no longer waits
  for the W2.16 durable backend; it may proceed after W1.12 using MockFsBackend.
  W2.16 must wait for G2. The unique global NEXT is now W1.12 ABI golden
  compatibility. This is a dependency refinement, not a relaxation of the
  production durability requirements.
- No filesystem/tmp_path, L5/kernel, VM or hardware tests; no commit or push.
