# W1.13-B2-A4.5 — Bounded Job Tombstones and Drain Event Lifecycle

**Date:** 2026-12-06  
**Status:** ACCEPTED — scoped pure/in-memory job identity, bounded observation and waiter lifecycle  
**Parent:** W1.13-B2-A4  
**Predecessors:** A4.0–A4.4 ACCEPTED  
**Safety:** pure in-memory tests only; no filesystem, `tmp_path`, L5/kernel/namespace/mount/Landlock/seccomp, VM/Guest, device or hardware test was run.

## 1. Job identity and reuse contract

Job IDs are now permanently non-reusable within one Mainspace instance:
- active duplicate `create_job(id)` remains idempotent when trusted identity metadata matches;
- a draining ID cannot be reactivated;
- after successful destruction, the same ID is rejected even after its diagnostic tombstone expires;
- generated UUID IDs are checked against the used-ID registry before reservation;
- IDs are UTF-8 strings limited to 256 bytes.

A permanent no-reuse guarantee cannot be implemented with only a bounded exact tombstone cache: once an ID is forgotten, the system cannot distinguish it from a never-used ID. This implementation therefore keeps a bounded exact `_used_job_ids` registry with a hard configurable lifetime capacity (`max_job_ids`, default 65,536). Once full, new job creation fails closed rather than evicting identity history. Existing active jobs can continue and drain. The guarantee is scoped to one Mainspace instance/runtime generation; a new Mainspace instance starts a new identity registry.

## 2. Bounded diagnostic tombstones

Added frozen `JobTombstone(job_id, state, destroyed_at)` and an insertion-ordered retention set:
- `max_job_tombstones` defaults to 1,024 and may be configured to zero;
- oldest diagnostic records are evicted first;
- `Mainspace.job_state(id)` returns active/draining/finalization-failed state, retained `DESTROYED`, or `None` after tombstone expiry;
- `Mainspace.observe()` includes retained tombstone records and merges their states into the immutable job-state snapshot;
- tombstone expiry does not permit ID reuse because `_used_job_ids` is independent.

`job_states` retains active/in-progress states plus only the currently retained bounded `DESTROYED` tombstones, preserving the legacy direct state lookup while bounding its growth. When a tombstone expires, its `job_states` entry is removed too.

## 3. Drain event and waiter lifecycle

- Every active job receives one drain event and waiter counter at creation.
- `destroy_job()` registers its waiter before attempting reap, so a completion signal cannot be lost between the first reap attempt and wait registration.
- Concurrent destroy callers share the same event and increment the waiter count.
- Successful reap sets the completion event, moves the job into a tombstone, and removes active job state.
- The event and waiter record are released only after the job is no longer active/reaping and the final waiter exits.
- A timeout leaves the job in DRAINING and retains its event for later lease release/reap.
- Finalizer failure remains `FINALIZATION_FAILED`; the job is not tombstoned and may be retried.
- `_release_gate_call()` signals only an existing job event and then invokes reap; it does not recreate orphan events for destroyed jobs.

## 4. Capacity and boundedness

Constructor options:
- `max_job_ids=65536`: exact permanent no-reuse registry cap per Mainspace instance; positive integer, bool rejected.
- `max_job_tombstones=1024`: diagnostic retention cap; non-negative integer, bool rejected.
- `job_id`: non-empty UTF-8 string no longer than 256 bytes.

This intentionally trades unlimited job churn for exact stale-ID rejection and bounded memory. At capacity, new jobs are refused; the system must start a new Mainspace/runtime generation under its normal lifecycle/recovery procedure rather than silently recycle IDs.

## 5. Tests

Added to `tests/mainspace/test_job_gate_drain_hardening.py`:
1. permanent non-reuse survives tombstone eviction and ID registry capacity fails closed;
2. repeated create/drain/reap cycles retain only the configured newest tombstones and release all completed events/waiter records;
3. two concurrent destroy waiters share completion and both return successfully before event cleanup;
4. zero tombstone capacity still prevents ID reuse;
5. constructor bounds and UTF-8 job-ID length are validated.

Selected suite:

```text
pytest -q \
  tests/mainspace/test_job_gate_drain_hardening.py \
  tests/mainspace/test_mainspace.py \
  tests/mainspace/test_concurrency.py \
  tests/mainspace/test_policy_gate.py \
  tests/mainspace/test_service_port_contract.py \
  tests/contract/test_sticky.py \
  tests/test_metrics.py \
  tests/mainspace/test_mem.py \
  tests/contract/test_handle.py \
  tests/contract/test_abi_golden.py
```

Result: **89 passed in 0.16s** (final rerun after preserving the bounded legacy `job_states[id] == DESTROYED` lookup). Selected `py_compile` passed for Mainspace, exports and lifecycle tests. `git diff --check` passed.

No broad pytest discovery or filesystem/kernel/VM/hardware tests were run.

## 6. Acceptance

- [x] Explicit permanent non-reuse contract within a Mainspace runtime generation.
- [x] Exact used-ID registry is bounded and fails closed at capacity.
- [x] Job ID byte length is bounded and validated.
- [x] Destroyed-job diagnostic tombstones are bounded and ordered.
- [x] Tombstone expiry has explicit `job_state() -> None` semantics and does not enable reuse.
- [x] Event waiter registration precedes reap/wait and concurrent waiters share completion.
- [x] Events/waiter records are released only after successful destruction and final waiter exit.
- [x] Timeout/finalizer-failure retry semantics remain intact.
- [x] Repeated create/drain/reap, duplicate destroy, stale-ID reuse, capacity and multi-waiter tests passed.
- [x] Exact selected pure/in-memory suite 89 passed.
- [x] py_compile and `git diff --check` passed.
- [x] No forbidden filesystem/kernel/VM/hardware tests.

**A4.5 ACCEPTED (scoped software job identity/tombstone/event lifecycle slice).**

## 7. Next

**NEXT: B2-A4 final compatibility review and A4 closure.** Verify A4.0–A4.5 acceptance records against the master plan, check public signatures/imports/Gate ABI and search for remaining built-in service bypasses. No module movement or broad test run. Then W1.13-B2-A4 can close; next global package is selected by the master plan.
