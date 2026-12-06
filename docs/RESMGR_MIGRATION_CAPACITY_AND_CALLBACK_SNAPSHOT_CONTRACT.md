# ResMgr Migration Capacity and Callback Snapshot Contract

**Work package:** W1.13-B3.6-A4.2  
**Date:** 2026-12-06  
**Status:** IMPLEMENTED — A4.3 accepted; see `records/B3_6_A4_3_MIGRATION_BOUNDED_ADMISSION_AND_SNAPSHOT_2026-12-06.md`  
**Scope:** `MigrationScheduler` admission, manager-owned payload lifetime, callback action snapshots, terminal retention and explicit acknowledgement.

## 1. Goals and non-goals

Goals:

- Bound active migration work and retained job metadata before publishing a job.
- Bound manager-owned source, destination and detached callback snapshot payload memory.
- Preserve rollback/retry and old-extent recycling obligations.
- Stop reading/deep-copying a live `MigrationJob` outside the ResMgr parent RLock.
- Preserve the existing callback signatures, ResMgr facade methods, scheduler import path and status result shape.
- Reject capacity exhaustion before any job, generation, order entry or callback target is published.
- Never silently evict terminal job IDs or status.

Non-goals:

- Durable job archive, cross-process coordination, crash recovery or secure memory zeroization.
- Physical block I/O or physical extent reclamation. `gc_migrations()` remains a software lifecycle acknowledgement only.
- Changing copy algorithm, verification/hash semantics, callback phase order, rollback policy or operation ledger semantics.
- Bounding arbitrary memory retained by user callback code after it has received a detached snapshot. The manager bounds only references it owns; callback contract must prohibit retaining the snapshot beyond callback execution.

## 2. Proposed default limits

| Limit | Default | Meaning |
|---|---:|---|
| `max_active_jobs` | 16 | All nonterminal jobs, including paused, COMMITTING and ROLLING_BACK |
| `max_retained_jobs` | 1,024 | All job records still queryable, active or terminal |
| `max_job_payload_bytes` | 64 MiB | Maximum `len(data)` for one job |
| `max_retained_payload_bytes` | 512 MiB | Aggregate conservative reservation for all retained jobs whose payload has not been released |

All values are positive integers (bool is invalid). Append optional ResMgr constructor parameters after existing parameters; preserve the first four positional arguments and existing keyword defaults. An injected empty `MigrationScheduler` is cloned with its capacity configuration, not shared.

These are software admission budgets, not claims about total process RSS. Python object overhead, allocator fragmentation, caller-owned input buffers, callback closure memory and unrelated process memory are outside this byte counter.

## 3. Payload accounting model

### 3.1 Conservative per-job reservation

At admission, reserve:

`reservation(job) = 3 * len(job.data)`

The factor of three conservatively covers:

1. manager-owned immutable source `data`;
2. live destination `dst` as it grows to at most the source length;
3. a detached callback snapshot's copied `dst` bytearray.

`bytes` is immutable and `deepcopy(bytes)` normally reuses the same object; the `bytearray` destination is copied. The 3x reservation therefore covers the worst observed callback snapshot shape without pretending the source bytes are copied three times.

Admission requires both `len(data) <= max_job_payload_bytes` and aggregate retained reservation plus the new reservation to be no greater than `max_retained_payload_bytes`. This reservation remains charged while the job is active and while a successful job awaits recyclable-extent collection. It is conservative after callback completion but makes the bound deterministic.

With the defaults, one 64 MiB job reserves 192 MiB; two reserve 384 MiB; a third maximum-size job is rejected by the 512 MiB aggregate budget. Smaller jobs can use the remaining budget, up to the independent 16-active-job limit.

### 3.2 Reservation release points

- `PENDING`, `RUNNING`, `PAUSED`, `VERIFYING`, `COMMITTING`, `ROLLING_BACK`: retain full reservation. This includes pending/in-flight callback actions and rollback retries.
- `FAILED`, `CANCELLED`, `ROLLED_BACK`: after the terminal callback/finalize phase succeeds, release manager-owned `data` and `dst` references and set payload reservation to zero. Keep scalar metadata, hashes, status and error fields.
- `COMPLETED`: keep source/destination payload and reservation until `gc_recyclable()` marks the old extent collected. Then release manager-owned payload references and callback references, while retaining query metadata.
- A failed rollback callback is not terminal. Keep payload and reservation until retry reaches a terminal state.
- A completed job with `recyclable_at is None` has had its software reclaim marker collected; it may be acknowledged. Do not infer physical storage was reclaimed.

Reference release is not secure erase. The caller may retain the original immutable bytes object, and Python may keep freed memory in allocator arenas.

### 3.3 Input validation

Before any scheduler mutation:

- Require immutable `bytes` input (or normalize a documented bytes-like input once, before accounting); do not retain mutable caller buffers.
- Preserve legacy `total_bytes == 0` as “derive from `len(data)`”; otherwise require `total_bytes == len(data)`. This prevents a larger total from causing zero-progress ticks and a smaller total from causing a guaranteed hash mismatch.
- Validate `bytes_per_tick` as a positive non-bool integer after applying the configured default for legacy nonpositive values only if compatibility fixtures confirm that behavior is required. Do not silently permit a zero-progress copy loop.
- Reject per-job and aggregate capacity overflow before changing `_next_generation`, `jobs`, `_order`, pending actions or any ResMgr state.
- Duplicate job ID and invalid configuration are rejected before publication.

`chunk_size` and `rate_limit_bps` are currently declared but not operative in the copy loop; A4.3 must not imply they enforce limits. `bytes_per_tick` is the actual per-tick copy bound. Their future semantics are a separate work item.

## 4. Job metadata and history

- `max_retained_jobs` counts every record in `jobs`, including active and terminal records.
- Terminal jobs are never automatically evicted to make room.
- If retained metadata capacity is full, new submission fails before publication until the caller explicitly acknowledges eligible terminal records.
- `acknowledge_terminal(job_id)` is an explicit destructive history operation. It rejects unknown jobs, active/nonterminal jobs, ROLLING_BACK jobs, jobs with pending or in-flight callback actions, and COMPLETED jobs whose recyclable marker has not been collected.
- Acknowledgement removes the job record and order entry; subsequent `status(job_id)` returns the existing unknown-job result. No archive is implied or created. The caller must export/archive any information it needs before acknowledgement.
- ResMgr exposes a locked `acknowledge_migration(job_id)` wrapper and a read-only capacity observation. Preserve existing wrapper result shapes; new failure reasons are additive only for the new method.

## 5. Detached callback action and synchronization contract

### 5.1 Prepare under the parent lock

- `ResMgr.tick_migrations()`, `run_migration()` and `cancel_migration()` continue to prepare scheduler state under the existing parent RLock.
- When a deferred callback is queued, construct its detached `MigrationJob` snapshot and capture the exact callback function references while still under that parent lock.
- The queued action carries `job_id`, `generation`, `phase`, `operation_id`, `now`, detached snapshot and callback references. It must not require `execute_callback()` to look up or deepcopy the live job.
- Track pending and in-flight callback tokens in the scheduler. An action remains in-flight until exact finalization consumes it; acknowledgement cannot remove its job while any token remains pending/in-flight.

### 5.2 Execute outside the parent lock

- `execute_callback(action)` invokes only the callback reference and detached snapshot stored in the action.
- It must not access `self.jobs`, read live job fields or acquire a scheduler/child lock.
- Extension callbacks continue to run outside `ResMgr._lock`.
- The detached snapshot is callback-scoped. Extension callbacks must not retain it after returning. Manager-owned references to the snapshot are dropped after callback/finalize processing.

### 5.3 Finalize under the parent lock

- `finalize_callback(action, error)` reacquires/executes under the existing parent RLock and revalidates exact `(job_id, generation, phase, operation_id)` against live state.
- A stale action cannot publish a successful commit. Existing stale-commit compensation and rollback retry semantics remain unchanged.
- Internal ResMgr finalize hooks continue to execute under the parent RLock and use the same operation IDs.
- No second lock is added to `MigrationScheduler`; ResMgr remains the synchronization owner.
- Standalone legacy `MigrationScheduler.tick()` without deferred callbacks retains its inline callback behavior.

## 6. Required capacity observation

Expose an immutable/detached capacity snapshot with at least:

- `active_jobs`, `max_active_jobs`;
- `retained_jobs`, `max_retained_jobs`;
- `reserved_payload_bytes`, `max_retained_payload_bytes`;
- `max_job_payload_bytes`;
- `pending_callbacks`, `inflight_callbacks`.

It must be observational only and must not expose mutable jobs, callback objects or payload bytes.

## 7. Compatibility invariants

Preserve:

- `runtime.migration.MigrationScheduler` and `MigrationJob` import paths.
- Direct scheduler APIs and standalone inline callback mode.
- ResMgr migration wrappers/signatures and existing status keys.
- First four positional ResMgr constructor parameters and injected-empty-scheduler clone semantics.
- Callback function signatures (`MigrationJob` snapshot and operation ID where applicable).
- Parent RLock prepare/finalize ownership and unlocked extension callback execution.
- Generation/token checks, rollback retry, stale commit compensation, global pause recovery and recyclable marker timing.
- `_migration_scheduler` and `_migration_operation_journal` compatibility aliases until their consumers are migrated.

## 8. A4.3 implementation acceptance

- Admission limits and validation reject before publication with no generation/order/history mutation.
- Active count includes paused, COMMITTING and ROLLING_BACK jobs.
- Byte reservation includes source + destination + detached snapshot worst case; release follows the lifecycle table above.
- Completed payload remains until recyclable collection; failed/cancelled/rolled-back payload releases only after terminal finalize succeeds.
- Terminal metadata remains until explicit acknowledgement; capacity pressure never silently evicts.
- Detached snapshot and callback references are captured under parent lock; execute phase performs no live-job lookup/deepcopy; finalize revalidates generation/token.
- Existing A4.1 compatibility tests and selected pure-memory rollback/generation/pause/recyclable tests remain green.
- No `tmp_path` suite, filesystem/L5/kernel/namespace/mount/Landlock/seccomp/VM/Guest/hardware tests on the daily host.

## 9. Open risks

- Callback code can retain the detached snapshot or copy its payload elsewhere; this is outside manager-owned accounting and must be prohibited by callback contract or addressed by a future bounded callback interface.
- `recyclable_at=None` currently means the reclaim marker has been collected, not necessarily that a real storage backend completed physical reclamation. Future storage integration needs a typed durable reclaim receipt before treating it as physical completion.
- Public direct access to `MigrationScheduler.jobs` remains a legacy escape hatch. ResMgr's read-only child view is the supported observation API; direct concurrent mutation is unsupported.
- The in-memory limits do not bound journal/evidence history; those remain governed by their own lifecycle contracts.
