# ResMgr Durable Operation Authority Contract

**Status:** SPECIFIED — implementation not started. This document defines the
production boundary required to close W1.11. It is not evidence that a durable
backend, cross-process lease, WAL, or crash recovery currently exists.

**Safety boundary:** design and pure-memory conformance work only on the daily
host. No real Guest, kernel integration, namespace/mount/Landlock/seccomp,
KVM, device node, ioctl, firmware/driver, DMA, VFIO, passthrough, or physical
storage write tests are authorized by this specification. A future durable
backend prototype requires a separately approved disposable storage target.

## 1. Purpose and authority

The current `OperationLifecycleLedger`, child operation journals, lease model,
transaction journal and checkpoint/recovery model are process-local reference
implementations. They validate useful state transitions but cannot preserve
operation identity, fencing epochs, or recovery evidence across a process
crash. They also do not make parent accounting and child object publication one
atomic transaction.

The production authority must provide one durable answer to the question:

> For this resource and operation identity, did the effect commit, abort, or
> remain unresolved—and can every participant reconstruct the same answer?

`ResMgr` remains the logical owner of resource policy and participant state.
The durable authority owns operation ordering, transaction identity, fencing,
commit visibility and replay. Child managers must not independently claim a
successful durable transition outside that authority.

## 2. Non-negotiable invariants

1. **Stable identity:** an operation ID is unique within a resource scope and
   permanently bound to schema version, domain, action and canonical payload.
   Reuse with different content is rejected.
2. **Fenced ownership:** every mutation is authorized by a durable lease grant
   carrying resource ID, owner ID, monotonically increasing fencing epoch and
   grant identity. Validation and write authorization are one storage-side
   operation; local `validate()` followed by an unfenced write is insufficient.
3. **Commit is the visibility boundary:** PREPARE is not an effect. Only a
   durable COMMIT makes the operation visible to participant projections.
   ABORT is terminal and never contributes an effect.
4. **One source of truth:** committed journal records are authoritative. Child
   and parent in-memory states are deterministic projections or are committed
   atomically with the journal marker by a transactional backend. No unsafe
   dual-write may publish one side while losing the other.
5. **Replay is idempotent:** replaying a committed record more than once must
   not duplicate accounting, object publication, root switching, tier mutation,
   reservation release or garbage collection.
6. **Unknown outcome fails closed:** if a commit response is lost, query by
   operation/transaction ID and replay. Never issue a new operation ID or blindly
   repeat a side effect to guess whether the first attempt committed.
7. **Compensation is a new operation:** rollback/compensation has its own stable
   ID and payload, references the original operation, and has its own durable
   PREPARE/COMMIT/ABORT lifecycle. The original is considered compensated only
   when the compensation commit is durable and its projection is verified.
8. **Evidence completeness:** reconciliation requires evidence for the original
   effect, all required participants and any compensation. Missing evidence is
   unresolved, not proof that an effect did not happen.
9. **Conservation:** every committed capacity transition preserves the defined
   capacity invariants. A corrupted, stale or ambiguous history blocks further
   writes until recovery is complete.
10. **No wall-clock authority:** timestamps are diagnostic metadata only.
    Ordering and lease validity use durable sequence/epoch and a trusted lease
    authority, not caller wall-clock time.

## 3. Canonical operation and transaction record

The durable record schema is versioned. The canonical payload must be stable
across process versions and encoded deterministically before hashing.

Required fields:

| Field | Meaning |
|---|---|
| `schema_version` | Record and payload schema version |
| `resource_id` | Stable logical resource/ledger identity |
| `sequence` | Strictly increasing per-resource journal sequence |
| `transaction_id` | Stable transaction identity |
| `operation_id` | Stable logical operation identity |
| `phase` | `prepare`, `commit`, or `abort` |
| `domain` / `action` | Participant domain and typed operation |
| `canonical_payload` | Deterministic payload bytes, including amount and participant intents |
| `payload_digest` | Digest of canonical payload |
| `owner_id` | Lease owner identity |
| `fencing_epoch` | Durable monotonic epoch accepted by storage |
| `previous_record_digest` | Previous record link for tamper/truncation detection |
| `record_digest` | Digest over all authenticated record fields |

The payload must include the expected participant identities and generation
preconditions, not merely a signed byte delta. For example, a Migration commit
must bind job ID/generation, object ID, expected source tier and destination
tier. An Update commit must bind version ID, expected root generation and new
root identity. Snapshot and GC operations must bind their object/blob identity
and expected lifecycle generation.

Operation ID identity is `(resource_id, schema_version, domain, action,
canonical_payload_digest)`. Transaction ID additionally binds the lease epoch
used for PREPARE. A new owner may resolve an orphan PREPARE only through an
explicit fenced ABORT/recovery rule; it may not silently commit work prepared
under an expired owner epoch.

## 4. Lease and storage-side fencing

A production `LeaseBackend` must guarantee:

- one current lease owner per resource;
- durable, monotonically increasing fencing epoch per resource;
- exact-grant renewal and release;
- expiry decisions from the authority's trusted time source;
- atomic rejection of stale epochs at every authoritative write boundary;
- no epoch reuse after restart, restore or failover.

The storage authority must persist the highest accepted epoch alongside the
journal/state. Checking a lease in Python and then issuing an ordinary file or
object write leaves a time-of-check/time-of-use race and is not accepted.

A process that loses its lease may finish local computation, but it may not
publish a commit, checkpoint, child projection or compensation. A newer owner
must inspect the journal and resolve unfinished transactions under the current
fencing epoch.

## 5. Commit and projection protocol

Preferred architecture: an append-only committed event log is the sole durable
authority; participant states are deterministic projections.

1. Acquire/renew the resource lease and obtain the current fencing grant.
2. Validate operation ID, payload identity, participant generation tokens and
   capacity projection against the latest committed sequence.
3. Append PREPARE with the full canonical participant intent and fencing epoch.
   PREPARE alone changes no externally visible participant state.
4. Append exactly one terminal COMMIT or ABORT under storage-side fencing.
5. On COMMIT, apply the event to each in-memory projection using a deterministic
   idempotent reducer keyed by operation ID and committed sequence.
6. Publish `APPLIED` only after all required participant projections are
   verified against the committed event. A crash during projection is recovered
   by replaying the committed event; it is not treated as an uncommitted effect.
7. On ABORT, publish no participant effect and release only resources whose
   reservation intent is itself represented by committed authority.
8. Return success only when the durable terminal state is known. If the response
   is lost, callers query by transaction ID and receive the same terminal result.

If the selected storage technology cannot make the terminal marker and
projection atomic, projections must be reconstructible solely from the
committed journal. A sequence of independent writes to parent accounting and
child manager state is not an acceptable substitute.

## 6. Participant reducer requirements

Each participant adapter must implement a pure, deterministic reducer from a
committed event and a prior generation to a next generation. It must reject
stale generation preconditions and be idempotent for the same operation ID.

| Participant | Durable intent must bind | Replay effect |
|---|---|---|
| Snapshot | snapshot ID, create/delete action, manifests digest, retention, cost, expected generation | publish or tombstone snapshot and capacity projection |
| GC | blob ID, size, reserve/release/collect phase, root/candidate generation | publish candidate/release or physical-collection tombstone without double credit |
| Update | version ID, root generation, content digest, reservation and commit/rollback intent | switch root generation and reconcile reserved/committed bytes |
| Migration | job ID/generation, object ID, from/to tier, content digest, expected object generation | publish tier mutation or compensation exactly once |
| ResMgr capacity | resource ID, used/reserved deltas, source participant operation IDs | deterministic capacity projection with conservation checks |

GC's capacity credit and physical collection remain distinct transitions.
Snapshot deletion must retain a tombstone/operation identity so replay cannot
resurrect a deleted snapshot. Migration and Update compensation must reference
the original commit and may not reverse a newer generation.

## 7. Compensation protocol

Compensation is not an in-memory callback that silently undoes an effect.

- Original operation has a durable COMMIT and participant evidence.
- A compensation operation is prepared with `compensates_operation_id`, its
  own payload digest and current fencing epoch.
- The compensation COMMIT is durably appended.
- Participant reducers apply the inverse transition only if the current
  generation still matches the expected post-original generation.
- Reconciliation verifies both original and compensation evidence.
- Only then may the original operation be marked `COMPENSATED`.

If compensation fails or its commit outcome is unknown, the resource enters a
recovery-required state. Ordinary writes must not proceed through an unresolved
compensation merely because the live process still has a plausible object view.

## 8. Checkpoints and recovery

A checkpoint must bind resource ID, schema version, last included sequence,
last committed sequence, journal prefix digest, participant projection roots,
capacity projection and checksum. Checkpoint publication must be atomic and
fenced. The old journal prefix cannot be truncated until the new checkpoint is
durable and has been read back and verified.

Recovery sequence:

1. Acquire a new valid lease/fencing epoch.
2. Read the latest published checkpoint and journal under that epoch.
3. Validate schema, sequence continuity, hash chain, record digests, operation
   identity, legal transaction phases and fencing history.
4. Validate checkpoint against the exact journal prefix and participant roots.
5. Replay only committed suffix transactions; PREPARE-only and ABORT remain
   unapplied.
6. Rebuild participant projections and compare them with the checkpoint and
   each other.
7. Reconcile missing participants, compensation links and capacity conservation.
8. Keep the resource read-only if any record is corrupt, ambiguous, stale or
   incomplete. Do not skip records or guess a state.
9. Enable writes only after a fully consistent recovery report.

## 9. Required crash/failure matrix

| Failure point | Required behavior |
|---|---|
| Before PREPARE append | No operation exists; retry same ID/payload |
| During PREPARE append | Query durable transaction ID; reject ambiguous/torn record unless backend proves atomic append |
| After PREPARE, before terminal | No effect visible; current/new owner resolves with COMMIT only if still authorized by contract, otherwise fenced ABORT |
| During COMMIT append | Unknown outcome; query/replay, never blind retry with a new ID |
| After COMMIT, before any projection | Replay committed event into every participant |
| Between participant projections | Rebuild all projections from committed log; do not accept partial state as complete |
| During compensation | Preserve unresolved compensation state; retry/query same compensation ID |
| During checkpoint staging | Previous published checkpoint remains authoritative |
| During checkpoint publication | Read back and validate; choose only a fully published checkpoint |
| After checkpoint publish, before journal compaction | Repeated recovery is idempotent |
| Lease expiry during callback/commit | Storage-side fencing rejects stale owner write |
| Process restart / second ResMgr instance | New owner obtains higher durable epoch and replays same authority |
| Journal corruption / sequence gap / digest mismatch | Fail closed; no record skipping |
| Backend unavailable | No mutation success; preserve unresolved operation identity |

## 10. Backend interface boundary

The production interfaces should be separated into:

- `LeaseAuthority`: acquire, renew, release, inspect current epoch;
- `FencedJournal`: append PREPARE/COMMIT/ABORT under a grant, lookup by
  operation/transaction ID, scan by resource and verify sequence/digest;
- `CheckpointStore`: stage, publish, read published checkpoint and verify its
  journal prefix;
- `ProjectionStore`: read/write versioned participant projections using
  operation ID + committed sequence + fencing epoch;
- `RecoveryCoordinator`: replay, reconcile participants and keep a resource
  read-only until consistent.

Interfaces must express expected generation and fencing preconditions. A
backend that exposes only `read`, `write`, `lock` or `validate_lease` without
atomic fenced append/commit semantics does not satisfy the contract.

## 11. Implementation order and safety gates

| Stage | Work | Acceptance boundary |
|---|---|---|
| D0 | Freeze record schema, operation identity, lease and projection contracts | Reviewable pure-data schema and invariants |
| D1 | Extend pure-memory conformance models and deterministic crash injection | No OS filesystem or hardware access |
| D2 | Implement backend adapter only after Storage Fabric / FsService contracts are ready | Disposable isolated target and separate approval |
| D3 | Add durable lease epoch and storage-side fencing | Multi-process stale-owner tests against isolated backend |
| D4 | Add WAL append, terminal lookup, checkpoint and replay | Torn-write/uncertain-commit crash matrix on disposable target |
| D5 | Route all ResMgr participant mutations through committed event projection | Cross-subsystem conservation and recovery acceptance |
| D6 | Enable production use only after independent audit and rollback plan | W1.11 release gate; FS-C2 remains blocked until then |

D0/D1 can proceed as design and pure-memory work. D2–D5 are blocked on storage
backend contracts and independent hardware/storage approval; they must not be
experimented on the daily development host or user data. The current
`InMemoryLeaseBackend`, `InMemoryTransactionJournal`,
`InMemoryCheckpointStore`, `OperationLifecycleLedger` and child journals are
reference models only and do not satisfy D2–D6.


## 12. Current pure-memory conformance baseline (D1 partial)

`runtime/resmgr_transaction.py` now models schema-versioned records with owner
identity, per-resource sequence, payload digest, previous-record digest and a
record digest chained over all authoritative fields. Replay validates the
chain, schema, payload, phase ordering and fencing history. A duplicate PREPARE
from a different owner/epoch is rejected; a successor may still issue the
explicit higher-epoch ABORT for an orphan PREPARE. Checkpoint prefix digests
include the expanded record fields.

This is only an in-memory reference-model conformance improvement. The record
list and hash-chain head are volatile Python state; no durable append, fsync,
atomic storage-side epoch check, torn-write handling or cross-process replay is
implemented. D1 now injects response loss after an in-memory PREPARE/COMMIT append and
verifies same-transaction-ID retry, single sequence publication and single
capacity projection. The combined selected W1.11 pure-memory regression set
passed 100 tests. A corrupted terminal tail is rejected in a white-box memory
model rather than skipped. D1 remains PARTIAL: this does not simulate torn or
uncertain disk append, power loss, durable projection recovery or storage-side
fencing.
