# W1.13-B2-A4.4 — Job-Scoped StickyCache Identity and Argument Indexing

**Date:** 2026-12-06  
**Status:** ACCEPTED — scoped pure/in-memory routing metadata, invalidation, metrics and ABI regression  
**Parent:** W1.13-B2-A4  
**Predecessors:** A4.0–A4.3 ACCEPTED  
**Safety:** no filesystem-backed benchmark, `tmp_path`, L5/kernel/namespace/mount/Landlock/seccomp, VM/Guest, device or hardware test was run.

## 1. Key identity

Sticky cache keys are now `(job_id, table_id, cookie, handle_generation)` rather than only `(cookie, handle_generation)`.

Each `HandleTable` receives a unique lifetime identity at construction. The identity is exposed through a read-only property and prevents a newly created HandleTable from inheriting stale routing metadata even if a job ID, cookie and encoded handle generation are reused.

Mainspace supplies trusted job and table identities to every sticky lookup/bind. Handle close and job destruction invalidate only entries belonging to the exact job/table/generation. A same-cookie/same-generation entry in another job or another table remains independent.

`StickyCache.lookup/bind` retain their original positional arguments for compatibility; optional keyword-only `job_id` and `table_id` provide scoped operation. Unscoped direct callers share the legacy empty scope and are not used by Mainspace Gate dispatch.

## 2. Declared handle argument index

Gate dispatch now resolves the method contract before sticky lookup. The declared `arg_index` is used consistently by:
- `_handle_generation()` before lookup;
- contract-based HandleLease acquisition;
- `_live_handle_generation()` before bind.

No `args[0]` assumption remains in the sticky generation path. Methods without a handle contract use generation zero and are not bound as handle-bearing entries.

## 3. Immutable entries and stats

- `StickyEntry` is now frozen; lookup/bind return immutable values.
- `snapshot_entries()` returns an immutable tuple of frozen entries.
- `stats` is a detached read-only mapping compatibility view.
- `snapshot_stats()` returns a copied dictionary for MetricsCollector/benchmark consumers.
- MetricsCollector already prefers `snapshot_stats()`; the benchmark consumer now explicitly reads copied stats snapshots instead of accessing a mutable stats dictionary.
- Cache remains routing/telemetry metadata only. Gate authorization, HandleLease acquisition and policy checks still run on every request; sticky hit never bypasses them.

## 4. Tests

Added:
- same cookie + generation in two jobs/tables stays independent;
- invalidation is limited to exact job/table;
- StickyEntry and stats views are immutable snapshots;
- Mainspace integration uses a nonzero declared handle argument index and observes cache hits;
- closing one job's handle preserves the other job's same-generation entry;
- HandleTable lifetime identity is unique and read-only.

Existing metrics tests were updated to create real cache hit/miss observations rather than mutate the stats dictionary directly.

Exact selected suite:

```text
pytest -q \
  tests/contract/test_sticky.py \
  tests/mainspace/test_service_port_contract.py \
  tests/test_metrics.py \
  tests/mainspace/test_mainspace.py \
  tests/mainspace/test_policy_gate.py \
  tests/mainspace/test_concurrency.py \
  tests/mainspace/test_mem.py \
  tests/contract/test_handle.py \
  tests/contract/test_abi_golden.py
```

Result: **80 passed in 0.15s**. Selected `py_compile` passed for StickyCache, HandleTable, Mainspace, benchmark consumer and affected tests. `git diff --check` passed.

Filesystem-backed `tests/mainspace/test_sticky_integration.py`, `tests/test_bench.py` and `runtime.bench.stress_sticky()` were not executed because they create/use real filesystem paths. Benchmark source consumer was migrated to copied stats snapshots and compiled, but no benchmark run is claimed.

## 5. Acceptance

- [x] Sticky key includes trusted job and HandleTable lifetime identity.
- [x] HandleTable identity is unique/read-only.
- [x] Sticky lookup and bind use declared method contract arg_index.
- [x] Close and job-destroy invalidation are scoped to exact job/table/generation.
- [x] StickyEntry and stats observation are immutable/detached.
- [x] MetricsCollector consumes copied stats snapshot.
- [x] Benchmark consumer uses copied stats snapshot and compiles; benchmark runtime not executed.
- [x] Cross-job collision, nonzero arg index and scoped invalidation tests passed.
- [x] Gate policy/rights, HandleTable lifecycle, Mainspace concurrency and ABI golden selected regressions passed.
- [x] Exact selected pure/in-memory suite 80 passed.
- [x] py_compile and `git diff --check` passed.
- [x] No forbidden filesystem/kernel/VM/hardware tests.

**A4.4 ACCEPTED (scoped software routing/telemetry slice).**

## 6. Next

**NEXT: B2-A4.5 — Bounded job tombstones and event lifecycle.** Define job-ID non-reuse/generation semantics, bounded destroyed-job observations, drain-event waiter/reaper ownership and stale-ID behavior before implementing bounded retention. No Gate ABI change.
