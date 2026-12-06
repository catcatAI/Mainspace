# W1.13-B3.6-A4.2 — Migration capacity and callback snapshot contract

**Date:** 2026-12-06  
**Status:** ACCEPTED — design/contract only; runtime implementation deferred to A4.3  
**Previous:** B3.6-A4.1 Migration compatibility baseline  
**Next:** B3.6-A4.3 bounded admission, payload retention and detached callback action implementation

## Decisions

1. Bound active jobs (16), retained job metadata (1,024), one job's source payload (64 MiB), and aggregate conservative retained payload reservation (512 MiB). These are proposed software defaults, configurable through appended optional constructor parameters.
2. Reserve `3 * len(data)` per retained payload-bearing job. This accounts conservatively for source bytes, live destination bytearray, and a detached callback snapshot's destination bytearray. Keep the reservation until failure/cancel/rollback terminal finalization or, for successful completion, recyclable extent collection.
3. Completed jobs retain payload until `gc_recyclable()` marks the old extent collected. Failure/cancel/rollback release payload only after terminal callback/finalize success. `ROLLING_BACK` remains active and retains all payload.
4. Retained job metadata is never silently evicted. New submissions backpressure when full. Explicit terminal acknowledgement removes metadata only when no pending/in-flight callback exists and any completed-job recyclable obligation is collected. No archive is implied.
5. Prepare the detached callback `MigrationJob` snapshot and capture callback references while the ResMgr parent RLock is held. Execute callbacks outside the lock using only action-owned data; finalize under the parent lock and revalidate the exact generation/phase/operation token. Do not add a child lock.
6. Preserve direct scheduler inline callback compatibility, ResMgr wrappers, result/status shapes, callback signatures and generation/rollback/recycling behavior.
7. Validate `total_bytes` against source length (retaining zero as legacy derive sentinel) to prevent zero-progress loops/hash mismatch. Keep `chunk_size`/`rate_limit_bps` documented as currently non-operative; `bytes_per_tick` is the actual per-tick bound.

## Important accounting qualification

The byte reservation bounds manager-owned payload references conservatively; it is not a process RSS cap. It excludes Python allocator overhead, callback closure memory, caller-owned input references and memory a callback deliberately retains after returning. Snapshot lifetime must therefore be callback-scoped by contract.

## Verification and scope

- Source review of `runtime/migration.py`, `runtime/resmgr.py`, A4.0 audit, A4.1 compatibility tests and callsites only.
- Design arithmetic reviewed: a 64 MiB job reserves 192 MiB; two reserve 384 MiB; a third maximum-size job exceeds the 512 MiB aggregate limit.
- No runtime implementation or tests changed/executed in A4.2.
- No filesystem, L5/kernel/namespace/mount/Landlock/seccomp, VM/Guest, device or hardware tests.
- No commit or push.
