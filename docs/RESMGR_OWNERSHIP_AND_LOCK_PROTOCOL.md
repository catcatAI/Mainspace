# ResMgr Ownership and Lock Protocol — W1.11

**Status:** Draft contract; implementation is partial. This document does not
claim cross-process safety or complete child-manager encapsulation.

## 1. Ownership model

- `ResMgr` is the authoritative owner of capacity/accounting state:
  `_objects`, `_inflight`, `_freeze`, `_overrides`, `_signals`, isolation/swap
  reservations, and update/snapshot/GC byte totals.
- Child managers are subordinate state machines. Their mutation is intended
  to pass through `ResMgr` methods so the parent can coordinate accounting and
  lifecycle transitions.
- Child managers are stored under private implementation attributes. Read-only
  views acquire the parent RLock while taking a detached snapshot. The
  historical public names (`migration_scheduler`, `quarantine`,
  `update_manager`, `snapshot_store`, `scrubber`, `gc`, `key_rotation`,
  `events`) now return allowlisted diagnostic views. View methods and fields
  return detached deep copies; view attribute assignment is rejected. Mutation
  must use ResMgr facade methods.
- This is an API/ownership boundary inside ordinary Python code, not a security
  boundary against hostile reflection: Python callers can still deliberately
  reach underscore-prefixed implementation attributes. Production callers must
  not do so. Tests that inject corruption use those private attributes only as
  explicit white-box fault injection.
- An externally supplied `MigrationScheduler` must now be empty and is cloned
  during construction; its decision path is rebound to the ResMgr root. This
  prevents caller-held aliases to the scheduler's mutable state. Pre-populated
  schedulers are rejected; jobs must be submitted through ResMgr so object
  accounting callbacks are installed by the owner.

## 2. Lock order

Current implementation has one parent `threading.RLock` and no child locks in
 the reviewed managers. The supported order is therefore:

1. Acquire `ResMgr._lock`.
2. Perform a bounded child-manager state transition.
3. Re-enter the same parent lock only for synchronous internal accounting
   callbacks on the same thread.
4. Release the parent lock.

No child lock may be introduced without updating this protocol and proving a
single global order. A child manager must never call arbitrary external code
while holding a child lock. Cross-thread callbacks must not wait for work that
needs the ResMgr lock.

## 3. Callback policy

- Arbitrary verifier callbacks use detached snapshots outside the parent lock;
  commit is accepted only if object identity, status, hash, size and data still
  match the captured token.
- Arbitrary migration copiers remain rejected by the ResMgr facade. The current
  scheduler's optional copier hook is not an approved extension point.
- Migration commit/rollback callbacks installed by ResMgr are internal,
  synchronous callbacks. They may only update the parent ledger and emit its
  decision record; they must not block, perform I/O, or invoke user code.
- Scrubber callbacks now use a per-blob two-phase protocol through the ResMgr
  facade: capture a detached blob snapshot plus generation token and reserve
  the blob under the parent lock; run repair decision callbacks without that
  lock; reacquire and validate object presence, generation and in-flight token;
  then commit exactly once or return `stale`. Isolation/signal notifications
  are post-commit and run outside the lock.
- Preferred Scrubber extension: `repair_stage_fn(target_snapshot,
  replica_snapshot) -> RepairProposal | None`. `RepairProposal` is immutable,
  carries source replica identity, replacement bytes and their SHA-256, and is
  applied only by Scrubber after both target and source replica generations
  still match. The source must be one of the target's declared replicas.
  Replacement bytes are therefore not written before owner-controlled commit.
- Legacy `repair_fn(blob_id, replica_id) -> bool` remains supported for API
  compatibility. It is a decision/operation callback, not a transaction
  participant; external side effects it performs cannot be rolled back if the
  target becomes stale. New integrations should use the staged proposal API.
- Migration, UpdateManager reserve/commit/rollback, SnapshotStore accounting,
  GC accounting and KeyRotation commit/rollback callbacks are currently
  installed internally by ResMgr and execute synchronously under the parent
  lock. They are owner callbacks, not arbitrary plugin hooks; keep them bounded
  and side-effect-limited. Update verifier and Scrubber extension callbacks
  are the externally supplied callback paths and run outside the parent lock.
- `ResMgr.rotate_keys()` now copies the caller's list and each exact
  `KeyedObject` into manager-owned authoritative state. The original objects
  are retained only as compatibility write-back targets and are updated once
  the job reaches a terminal state; those references are then released. Caller
  mutations during execution cannot change the live rotation job. The direct
  `KeyRotationManager.create_job()` API remains a lower-level ownership API and
  does not provide this ResMgr facade guarantee.
- `isolate_fn` and `signal_fn` are notifications after state commit. Their
  exceptions are contained and do not roll back the committed quarantine or
  health state. Delivery is best-effort, not durable or exactly-once across
  process crashes.
- In-flight blob reservations prevent a reentrant/concurrent tick from
  processing the same blob twice. Register/unregister and committed transitions
  advance a per-blob generation; stale callback results are discarded.

## 4. Bounded work and lock duration

- Single migration and KeyRotation ticks are the bounded transition units.
- `ResMgr.run_migration()` now reacquires/releases the parent lock per tick
  instead of holding it for the entire migration. Other ResMgr operations can
  proceed between ticks.
- `tick_migrations()` remains one scheduler tick under the parent lock.
- `ResMgr.run_key_rotation()` now reacquires/releases the parent lock per
  rotation tick; other ResMgr operations can proceed between chunks.
- `scrub_all()` now drives bounded `scrub_tick()` steps and does not hold the
  parent lock across the full loop. Each callback boundary follows the same
  per-blob generation protocol. The loop is bounded by `max_ticks`.

## 5. Cross-process boundary and fencing contract

All current ResMgr state and child-manager ledgers are in-process Python
objects. `runtime/resmgr_lease.py` defines `LeaseGrant`, the `LeaseBackend`
interface and an `InMemoryLeaseBackend` reference model. The model exercises
owner identity, TTL expiry, exact-grant renewal/release, monotonic fencing
epochs and stale-owner rejection. `runtime/resmgr_transaction.py` adds a
`TransactionJournal` contract and in-memory reference model for prepare,
commit, abort, idempotency, fencing validation and committed-only replay. Its
append/sequence/transaction-index mutations are serialized by an in-process
RLock. A successor lease holder may abort an orphaned PREPARE using its newer
fencing epoch, but may not commit work prepared under an older epoch; replay
requires COMMIT to match the prepare epoch and permits ABORT only at the same
or a newer epoch. This closes an in-memory lifecycle dead end without claiming
production recovery. The lease backend remains a standalone reference model.
The transaction journal is now consumed by an optional read-only
`ResMgr.reconcile_operation_lifecycle()` adapter: the adapter validates full
replay and binds operation ID/domain/action/amount before mapping the latest
PREPARE/COMMIT/ABORT phase. This does not route accounting mutations through
the transaction coordinator. Neither model is process-shared or durable.

The normative durable backend and recovery contract is maintained in
`docs/RESMGR_DURABLE_OPERATION_AUTHORITY_CONTRACT.md` (SPECIFIED, not
implemented). A production backend must provide the following as one coherent
storage protocol:

1. **Lease authority:** stable resource identity; exclusive bounded lease;
   durable monotonically increasing fencing epoch; renew/release conditioned on
   exact owner + epoch + grant identity.
2. **Storage-side fencing:** every journal append, snapshot publication and
   authoritative state write carries the fencing epoch. The storage authority
   atomically rejects epochs lower than the highest accepted epoch. A local
   `validate()` call alone is insufficient because the lease can expire between
   validation and write.
3. **Write-ahead transaction:** append a uniquely identified `prepare` record
   containing schema version, transaction ID, resource ID, fencing epoch,
   operation kind, canonical payload and checksum; then append exactly one
   terminal `commit` or `abort`. Repeated requests with the same ID and payload
   are idempotent; ID reuse with another payload/epoch is rejected.
4. **Commit visibility:** authoritative accounting state changes only from a
   committed transaction. The implementation must avoid an unsafe dual-write
   where memory/accounting changes before the durable commit marker. Prefer a
   deterministic projection from committed journal entries, or a transaction
   store that atomically commits both journal marker and state.
5. **Replay:** validate schema, sequence continuity, checksum/hash chain,
   transaction phase ordering, matching prepare/terminal epoch and payload,
   and fencing history. Prepared-only work is not applied; aborted work is not
   applied; committed work is applied exactly once. Corruption or ambiguous
   history fails closed rather than skipping records.
6. **Checkpointing:** snapshots carry the last committed sequence and journal
   hash. Publish checkpoints atomically; recovery verifies the checkpoint then
   replays the strict suffix. Never truncate the only valid journal before a
   verified checkpoint is durable.
7. **Crash matrix:** define behavior for crash before prepare, after prepare,
   during terminal append, after commit but before projection, during checkpoint
   publication, owner restart, lease expiry in critical sections, clock skew,
   corruption and backend unavailability. Unknown commit outcome is resolved by
   transaction ID lookup/replay, not by blindly repeating the operation.
8. **Operational policy:** backend unavailability, invalid epoch, malformed
   record or unresolvable transaction state fails closed. Recovery must preserve
   capacity conservation and child-manager accounting before accepting writes.

The current in-memory journal models only the transaction state machine and
replay validation. `runtime/resmgr_recovery.py` adds a pure-memory recovery
model: capacity conservation (`used + reserved <= capacity`), terminal-boundary
checkpoints, checkpoint checksum + journal-prefix digest validation, separately
staged versus published checkpoint visibility, and strict suffix replay. A
checkpoint cannot split a prepared transaction. Recovery validates the complete
journal, validates the published checkpoint against its exact prefix and
projection, then applies only committed suffix transactions. Repeating recovery
is deterministic; an unpublished candidate is ignored. `CapacityTransactionCoordinator`
serializes typed capacity validation and commit within one process, preventing
competing commits from overcommitting a capacity projection; all commits for a
resource must use the same coordinator instance. Reservation-to-used conversion
and release are represented as paired deltas. The journal also serializes its
own append/index/sequence updates with an in-process RLock. Its records now
carry schema version, owner identity, previous-record digest and a deterministic
record digest chained per resource; replay validates the chain and rejects a
new-owner duplicate PREPARE. Checkpoint prefix digests bind these expanded
records. These remain reference models, not durable stores or cross-process
synchronization.

It does not model durable fsync, torn writes, storage-side fencing, hash-chain
persistence, atomic on-disk checkpoint publication, partial WAL append or an
actual process crash. The journal's in-memory append remains a single atomic
Python operation, so a crash *during* terminal append is not experimentally
represented; a production backend must resolve uncertain append outcomes by
transaction ID and durable replay.

The in-memory reference model does not prove any of these properties across
processes. There is no production process-shared lock, durable transaction log,
fencing authority, lease epoch persistence, or crash-recovery protocol that
makes two ResMgr instances coordinate. Therefore:

- one ResMgr instance has one in-process mutation owner;
- multiple processes must not independently open the same logical resource
  ledger and assume serialization;
- JSONL decision records are audit output, not a transaction coordinator or
  write-ahead journal;
- production cross-process ownership/leases remain NOT IMPLEMENTED and block
  W1.11 acceptance; the in-memory model is specification/test scaffolding only.

## 6. Shared in-process operation lifecycle (W1.11 fifteenth slice)

`runtime/operation_lifecycle.py` now defines the shared immutable
`OperationRecord` and `OperationState` contract, owned by ResMgr through one
`OperationLifecycleLedger`. It replaces the previous untyped accounting
identity dictionary as the sole in-process operation authority.

- `apply_once()` binds an operation ID to `(domain, action, amount)`, publishes
  `APPLYING` before the bounded owner effect, then publishes `APPLIED` only
  after the effect returns. Exact `APPLIED` replay is a no-op; payload mismatch
  is rejected. If the effect raises, `APPLYING` and its error are retained and
  blind replay is blocked because the side-effect outcome may be ambiguous.
  This process-local marker still cannot survive a process crash.
- Migration commit/rollback finalizers now use the same ledger. A rollback
  linked to an applied migration commit records the compensation operation ID
  and advances `COMPENSATION_REQUIRED -> COMPENSATING -> COMPENSATED`.
- Update committed-byte rollback is linked to its original commit operation in
  the same lifecycle ledger. Failed compensation remains
  `COMPENSATION_REQUIRED` with an error and can be retried; successful
  compensation is terminal and idempotent.
- Snapshot and GC reserve/release deltas, and Update reserve/commit/release
  deltas, use the same operation authority. Their existing operation ID
  formats remain stable.
- The ledger is volatile and process-local. It does not solve a process crash
  between a side effect and durable publication, nor does it coordinate two
  ResMgr instances. No durable WAL, fsync, transaction replay integration or
  storage-side fencing is claimed. `APPLIED` means applied in this live Python
  process, not durably committed. `APPLYING` means the in-process outcome is
  unresolved and requires explicit reconciliation; it must not be retried
  blindly.

This is a lifecycle contract and in-process authority consolidation, not yet a
single atomic transaction spanning every child manager's full object state.
Child records and parent accounting can still require reconciliation after
process loss; that remains a production acceptance gate.

## 7. Cross-subsystem reconciliation contract (W1.11 sixteenth slice)

`runtime/operation_reconciliation.py` defines immutable child observations,
findings and reports. `ResMgr.reconcile_operation_lifecycle()` snapshots the
shared lifecycle authority under the parent lock and, by default, gathers
observations from immutable in-process child journals owned by SnapshotStore,
GCManager, UpdateManager and ResMgr's Migration finalizers. Explicit detached
observations remain supported for fault injection. An optional in-memory
transaction journal can also be supplied; its full replay is validated before
its operation binding and latest phase are included. The reconciliation engine
is read-only; it never repairs or retries operations.

The report distinguishes:

- unresolved `APPLYING` outcomes (ambiguous side effect; fail closed),
- missing child evidence and orphan child evidence,
- payload or child-state mismatches,
- missing/mismatched compensation links,
- journal PREPARE without terminal record and COMMIT/ABORT conflicts.

Only a report in which every finding is `CONSISTENT` is `safe_to_continue`.
Missing observations are not proof that a child object is absent; they mean the
adapter has not supplied evidence. A journal `prepare` is never treated as a
commit. A completed compensation must have both the original child-effect evidence
and a matching compensation operation record/child observation linked to the
original operation. Missing original evidence cannot be hidden by a successful
rollback. The child journals retain lifecycle history independently of current
objects (for example, GC collection evidence remains after the Blob is removed).

Automatic in-process adapters now cover Snapshot create/delete, GC reserve /
sweep / collect, Update reserve / commit / release / compensation, and
Migration generation-bound commit / rollback. The optional transaction adapter
validates sequence, payload digest, phase transition and fencing epoch before
mapping PREPARE/COMMIT/ABORT. Fault-matrix tests cover missing evidence, payload
mismatch, orphan evidence, compensation gaps, transaction phase conflicts and
duplicate transaction claims. These adapters remain volatile and local to one
ResMgr instance; no automatic repair is attempted. WAL/fsync, durable participant
evidence, crash-recovery orchestration and cross-process fencing remain open
gates.

## 8. Remaining acceptance gates

1. Audit compatibility of all read-only views and ensure every child read
   path is parent-lock protected.
2. Update verifier and preferred staged Scrubber repair now use detached
   snapshots and generation-validated commit. Legacy bool repair callback
   side-effects remain non-transactional; arbitrary migration copiers remain
   rejected rather than executed under the parent lock.
3. Scrubber callback lock release, target/source generation validation,
   in-flight exclusion, stale-result discard and post-commit notification are
   implemented for the current in-process API.
4. Deterministic in-memory tests cover Scrubber stale callback results,
   duplicate transaction prepare/commit, independent journal append sequencing,
   successor-owner abort of orphaned prepare, competing capacity check-and-commit,
   and cross-subsystem reconciliation failure matrices for Snapshot/GC/Update/
   Migration (missing evidence, payload mismatch, orphan evidence and
   compensation gaps).
5. **W1.11-G2 / W2.16:** implement and validate a production durable
   lease/fencing authority and write-ahead journal backend; the current
   transaction adapter is read-only, and in-memory models are not sufficient.
6. **W1.11-G2 / W2.16:** define crash/replay/checkpoint recovery and prove
   accounting conservation after success, failure, cancellation, retry and
   every crash point. The in-memory model covers before/after prepare,
   response loss after terminal append, corrupted tail, committed-before-
   projection, abort, checkpoint visibility, retained journal replay, repeated
   recovery, sequence/prefix/checksum corruption and capacity invariant failure.
   Production torn-write, uncertain terminal append and durable publication
   cases remain open.

The D0–D6 implementation sequence and explicit disposable-storage approval
boundary are specified in `docs/RESMGR_DURABLE_OPERATION_AUTHORITY_CONTRACT.md`.
W1.11 is split into two gates: G1 (in-process owner/lock/finalizer/child
observation contract) is accepted by `research/RESMGR_FACADE_OWNERSHIP_AUDIT_2026-12-05.md`;
G2 (production durable cross-process authority) remains open and is completed
with W2.16 Storage durability integration. FS-C2 may proceed after W1.12 using
MockFsBackend; it must not claim G2 or production durability.

### Child-accounting failure rule (W1.11 follow-up)

Snapshot and GC state publication/removal is conditional on the parent accounting
callback succeeding. A failed reserve must not publish a Snapshot/GCBlob; a
failed release must not delete a Snapshot/GCBlob; and a failed GC capacity
credit must not publish a reclaim candidate. These paths now fail closed and
retain the child record for retry/reconciliation. The callback executes before
the corresponding child-state transition.

The legacy size-only callback path still assumes that callback failure means
no parent-side effect was committed. ResMgr's current Snapshot/GC facade uses
stable operation IDs and the shared in-process lifecycle ledger, so
side-effect-then-raise retries are idempotent within one live ResMgr instance.
Child journals now retain immutable operation evidence and reconciliation can
compare it with the parent authority. These are still volatile and not
crash-atomic: production closure requires durable operation tokens or a shared
transaction store covering both parent accounting and child state.


### Idempotent child-accounting operations (W1.11 follow-up)

SnapshotStore and GCManager now accept an optional owner-controlled
`accounting_operation_fn(operation_id, signed_delta)` in addition to their
legacy size-only callbacks. ResMgr wires this path to an in-process operation
ledger protected by its parent RLock. The ledger binds each operation ID to a
(domain, signed-delta) identity, rejects ID reuse with a different accounting
payload, and applies the parent projection at most once. Snapshot creation can
accept a caller-stable `operation_id`; a repeated successful create with the
same ID and identical snapshot payload returns the original snapshot instead
of creating a duplicate. Reusing that ID with a different payload is rejected.
Snapshot deletion uses a stable ID derived from the snapshot identity and
returns an idempotent terminal result on repeated deletion. GC reserve/release
IDs derive from the blob identity and transition, and repeated registration of
the same blob ID and size is idempotent; size mismatch is rejected.

The regression matrix injects a callback that first commits the parent
operation and then raises, simulating loss of the callback response. Retrying
Snapshot create/delete and GC register/sweep does not double-apply the parent
accounting delta; successful request replay is also covered. Latest explicitly
selected pure-memory W1.11 regression set: 63 passed. This remains an
in-process reference implementation: the operation ledger is not durable,
not shared between ResMgr instances/processes, has no compaction/recovery
protocol, and does not provide crash atomicity. Callers retrying an ambiguous
Snapshot create must retain and resupply the returned operation ID. Legacy
size-only callback users retain their previous weaker semantics. W1.11 remains
PARTIAL / NEXT.


### UpdateManager accounting operation IDs (W1.11 follow-up)

UpdateManager now optionally uses `accounting_operation_fn(operation_id,
action, size)` for reserve, commit, reservation release and committed-byte
rollback. ResMgr binds each operation ID to the action and amount in the same
in-process accounting ledger used by Snapshot/GC. Stage reservation retry after
an applied-but-unacknowledged reserve does not reserve twice. Commit marks the
accounting intent before callback invocation; if the callback applies the
committed-byte delta and then raises, the commit failure path uses a distinct
idempotent compensation operation, restores the prior root generation and
releases the reservation. Regression tests assert the parent in-flight and
committed-byte projections return to baseline and conservation remains true.

This remains volatile, single-instance compensation, not a durable atomic
transaction. Compensation failures remain explicit in the shared lifecycle
ledger and can be inspected by the read-only reconciliation entry point; no
automatic recovery worker is implemented. MigrationScheduler callback
commit/rollback ownership and stale job generation were subsequently completed
in the thirteenth/fourteenth W1.11 slices; see the chronological slice record.


### MigrationScheduler callback ownership and retry state (W1.11 follow-up)

MigrationJob now carries a scheduler-assigned monotonically increasing
`generation`. Commit and rollback callbacks may use operation-aware forms
`on_commit_operation(job, operation_id)` and
`on_rollback_operation(job, operation_id)`; IDs are stable for the job
`migration:<job_id>:g<generation>:<phase>`. ResMgr uses these callbacks to
validate the target object's expected tier before changing it, so an old job
cannot blindly overwrite a tier already changed by another owner.

The scheduler no longer marks `committed=True` before the commit callback
returns. It records callback completion separately. If a commit callback
applies the tier change and then raises, the failure path runs the
operation-aware rollback, which accepts either the expected source tier or the
already-applied destination tier and restores the source tier. A rollback
callback failure is no longer swallowed: the job enters explicit
`ROLLING_BACK`, retains the intended terminal state and error, and retries the
same rollback operation ID on a later tick. Only after rollback callback
success does the scheduler clear staged bytes and publish FAILED/CANCELLED.
Repeated cancellation of an already-cancelled job is idempotent; scheduler
submission assigns distinct monotonically increasing generations. Rollback
recovery is safety work and continues during global migration pause, while
ordinary copy/verify/commit work remains paused.

Pure-memory fault injection covers commit effect-then-raise with ResMgr tier
restoration, rollback callback response loss followed by tick retry, duplicate
cancel, and generation ordering. Latest selected W1.11 pure-memory regression
set: **69 passed**. This is not durable callback deduplication or cross-process
fencing. Also, current ResMgr `tick_migrations()` still invokes Scheduler
callbacks while holding the parent RLock; only `run_migration()` releases the
lock between bounded ticks. A prepare/execute/finalize split is still needed
to move arbitrary migration callbacks outside the parent lock safely.


### MigrationScheduler prepare / execute / finalize split (W1.11 follow-up)

The ResMgr migration facade now uses a three-stage callback protocol:

1. **Prepare (parent lock held):** `MigrationScheduler.tick(...,
   defer_callbacks=True)` advances bounded in-memory copy/verification work,
   creates a callback action bound to `(job_id, generation, phase,
   operation_id, now)`, and returns the action to the facade.
2. **Execute (parent lock released):** `execute_callback()` validates the
   current job generation/token and invokes the extension callback with a
   detached deep copy of `MigrationJob`. Extension code cannot mutate the
   authoritative live job through the callback argument.
3. **Finalize (parent lock reacquired):** `finalize_callback()` revalidates
   job generation and operation token, then publishes commit/rollback state.
   ResMgr's authoritative object-tier mutation and event recording occur in
   `on_commit_finalize` / `on_rollback_finalize` under the parent lock.

`tick_migrations()` now drives this protocol. `run_migration()` delegates each
bounded tick through that facade. `cancel_migration()` also defers rollback
callbacks and executes them after releasing the parent lock. A commit callback
that completes after cancellation or state supersession is not published as a
successful commit; the finalize phase schedules compensation under the same
job generation. Stale/replaced job actions are rejected. Both commit and
rollback extension callbacks are covered by lock-ownership assertions.

The standalone `MigrationScheduler.tick()` default remains synchronous for
compatibility; the no-parent-lock guarantee applies to the ResMgr facade path.
The callback operation IDs are still not backed by a durable or shared ledger;
callbacks that perform irreversible external effects must themselves be
idempotent/compensatable. The prepare/execute/finalize protocol is an in-process
synchronization boundary, not crash consistency or cross-process fencing.

Latest selected pure-memory W1.11 regression set after this slice: **73
passed**; selected `py_compile` and `git diff --check` passed. W1.11 remains
PARTIAL / NEXT.
