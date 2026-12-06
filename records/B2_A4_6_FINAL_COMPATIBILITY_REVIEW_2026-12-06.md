# W1.13-B2-A4.6 — Final Compatibility Review and Closure

**Date:** 2026-12-06  
**Status:** ACCEPTED — A4.0–A4.5 compatibility closure  
**Parent:** W1.13-B2-A4  
**Safety:** selected pure/in-memory tests and static source checks only; no filesystem-backed tests, `tmp_path`, L5/kernel/namespace/mount/Landlock/seccomp, VM/Guest, device or hardware tests.

## 1. Compatibility review result

### Preserved public forms

- `Mainspace(policy=None, metrics=None)` remains positional-compatible; two optional keyword-only bounded job-retention controls were added: `max_job_ids=65536`, `max_job_tombstones=1024`.
- `Mainspace.create_job(job_id=None, *, tenant_id=None, persona_id=None)` source call shape is preserved. Active duplicate IDs remain idempotent if identity metadata matches; a destroyed ID is now permanently non-reusable within this Mainspace generation.
- `Mainspace.begin_job_drain(job_id)`, `destroy_job(job_id, timeout_s=0.0)`, `reap_job(job_id)` preserve their call shapes.
- `Mainspace.register_service(gate_id, handler, method_contracts=None, policy_points=None)` is unchanged.
- Built-in `FsService.make_handler(ms)`, `MemService.make_handler(ms)` and `objects.make_handler(ms)` retain their factory call shape; their closures now use a job-bound port.
- Gate IDs, Method IDs, rights bits, `MsError` numeric values, Gate ABI 2.1 bytes and Wire fields remain unchanged.
- Legacy positional StickyCache `lookup(cookie, generation)` and `bind(cookie, generation, gate_id, method)` remain callable; Mainspace supplies additional trusted keyword-only scope.

Source AST review confirmed the above signatures. Decorated methods do not preserve `__wrapped__` in this repository, so wrapper-level `inspect.signature()` is not used as evidence for their source signatures.

### Deliberate semantic changes with named adapters

- `create_object/get_object/find_object` return immutable `ObjectView` rather than a live owner `MsObject`; see A4.1.
- `HandleTable.lookup()` returns a detached mutable-shaped `HandleEntry` copy; internal state transitions use `_lookup_entry()`; see A4.2.
- Gate handler context no longer includes `ctx["mainspace"]`; it includes a job-bound `MainspaceServicePort` and optional Gate-owned operation lease/authorization; see A4.3.
- `close_handle(..., policy_checked=True)` is removed. Gate-authorized close uses an exact job/operation/handle-bound checked-operation proof; ordinary close still runs policy.
- `StickyEntry` and `StickyCache.stats` are immutable observation surfaces. Stats mutation is replaced by real cache observations and `snapshot_stats()`; see A4.4.
- `job_states` retains destroyed state only while the bounded tombstone is retained. `job_state(id)` is the stable lookup API; after tombstone expiry it returns `None`, while the exact used-ID registry still prevents reuse; see A4.5.

## 2. Static escape/bypass audit

Search of built-in services/Mainspace source confirms no remaining:
- `ms.handle_tables` or `ms.objects` direct access from Fs/Mem/Object service code;
- `ctx["mainspace"]` / `ctx.get("mainspace")` handler escape;
- `policy_checked` boolean bypass.

`Mainspace.objects`, `handle_tables`, policy and other owner maps remain Python attributes for trusted legacy in-process code. Finalizers still receive owner-held mutable `MsObject`. The service port is a coupling/accidental-authority boundary, not a sandbox, plugin isolation, process boundary or kernel security boundary.

## 3. Final selected regression

Exact final A4 integration selection:

```text
pytest -q \
  tests/mainspace/test_object_snapshot_contract.py \
  tests/mainspace/test_service_port_contract.py \
  tests/mainspace/test_job_gate_drain_hardening.py \
  tests/mainspace/test_mainspace.py \
  tests/mainspace/test_policy_gate.py \
  tests/mainspace/test_concurrency.py \
  tests/mainspace/test_mem.py \
  tests/contract/test_handle.py \
  tests/contract/test_sticky.py \
  tests/test_metrics.py \
  tests/contract/test_abi_golden.py \
  tests/mainspace/test_object_service_rights.py
```

Result: **100 passed in 0.15s**.

Selected `py_compile` passed for Mainspace, public exports, object/handle/sticky contracts, Fs/Mem/Object built-ins, benchmark consumer and affected tests. `git diff --check` passed. Public imports for `Mainspace`, `MainspaceObservation`, `MainspaceServicePort`, `JobTombstone`, `ObjectView`, `ObjectTraitsView`, `StickyCache`, `StickyEntry`, `HandleTable` and `HandleView` succeeded.

Filesystem-backed sticky/benchmark tests were not run. Benchmark source was updated to copied stats snapshots and compiled; no benchmark runtime result is claimed. No broad pytest discovery, `tests/l5/`, filesystem/kernel integration, VM/Guest or hardware test was run.

## 4. Closure decision

A4.0–A4.5 each have an individual acceptance record. This final review confirms their combined source/API/Gate ABI compatibility within the scoped selected software evidence.

**W1.13-B2-A4 ACCEPTED / CLOSED (scoped API encapsulation and compatibility).**

This does not authorize arbitrary module movement, broad privatization, filesystem backend integration, plugin sandboxing or kernel isolation. The next module-boundary work package is B3 ResMgr decomposition, beginning with a source-grounded callback/accounting/lock-ownership audit and a dedicated plan. No commit/push.
