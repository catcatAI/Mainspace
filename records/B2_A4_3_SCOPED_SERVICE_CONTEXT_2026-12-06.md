# W1.13-B2-A4.3 — Scoped Service Context and Mainspace Observation Facade

**Date:** 2026-12-06  
**Status:** ACCEPTED — scoped trusted in-process service API, observation snapshot and selected pure/in-memory regressions  
**Parent:** W1.13-B2-A4  
**Predecessors:** A4.0 API audit, A4.1 immutable object views and A4.2 detached HandleTable lookup ACCEPTED  
**Safety:** no filesystem-backed tests, `tmp_path`, L5/kernel/namespace/mount/Landlock/seccomp, VM/Guest, device or hardware tests were run.

## 1. Service context boundary

`Mainspace.gate()` no longer places the full Mainspace object in the handler context. The previous `ctx["mainspace"]` entry is removed. Gate handlers now receive:

- `job_id`
- trusted `tenant_id`
- trusted `persona`
- `service`: a job-bound `MainspaceServicePort`

The port exposes only the service operations needed by the current built-ins: create object in the bound job, grant/inspect handles in that job, read/update metadata for objects owned by that job, discard an unreferenced object owned by that job, close a handle in that job, and (only on the unbound registration port) register an object finalizer.

The port does not expose `objects`, `handle_tables`, `jobs`, `policy`, `sticky`, or `services`. A job-bound port cannot be rebound to a different job. The implementation checks object ownership for read/update/discard operations; a second job cannot use an object ID to inspect or mutate another job's object metadata through this port.

FsService, MemService and ObjectService retain their `make_handler(ms)` factory call shape for compatibility, but immediately obtain a narrow service port. Their Gate dispatch closures no longer read `ms.handle_tables` or call Mainspace directly. Existing `register_service(gate_id, handler, method_contracts, policy_points)` signatures and handler metadata remain unchanged.

## 2. Checked close operation

The public `close_handle(..., policy_checked: bool)` boolean bypass was removed.

After Gate has successfully evaluated the registered `PO_HANDLE_CLOSE` policy point, it mints an internal `_CheckedOperation` bound to the exact Mainspace instance, job ID, operation name and handle value. The handler receives this proof as `ctx["checked_operation"]`; the service port validates every binding before passing it to the owner close method.

Without a matching proof, the close path performs its own policy query. An arbitrary object, wrong job, wrong operation or wrong handle cannot bypass policy. This is a trusted in-process capability handoff, not a sandbox or protection against hostile Python reflection; registered Python handlers remain trusted code.

## 3. Observation facade

Added frozen `MainspaceObservation` and `Mainspace.observe()`:
- job IDs, job states and draining set are detached immutable values;
- active Gate-call counters and finalization errors are read-only mapping snapshots;
- object entries are immutable `ObjectView` snapshots;
- per-job HandleTable entries are immutable `HandleView` tuples.

The observation contains no live owner objects, HandleTables or mutable owner dictionaries. `MainspaceObservation` and `MainspaceServicePort` are exported through `runtime.mainspace`.

The legacy `Mainspace.objects`, `handle_tables` and other owner maps remain reachable by trusted in-process code for compatibility. This slice does not claim to make Python attributes private against reflection or to sandbox plugins. The built-in Gate handler path no longer receives these maps.

## 4. Job ownership and lifecycle

The job-bound port validates ownership for object metadata reads/updates and discard. Handle inspection/grant/close are bound to the same job. Existing Mainspace Gate admission, operation lease release, finalizer execution outside the metadata lock and job drain/reap paths are unchanged.

`discard_unreferenced_object_for_job()` checks ownership and references under the metadata lock, then calls the existing finalizer path without retaining an outer recursive lock across the callback.

## 5. Tests

New `tests/mainspace/test_service_port_contract.py` covers:
1. handler context contains the job-scoped port and no `mainspace` reference;
2. built-in ObjectService OPEN/LOOKUP/CLOSE through the port and one Gate-authorized close policy decision;
3. arbitrary close authorization cannot bypass a denied close policy;
4. a job-bound port cannot be rebound to another job;
5. legacy `policy_checked=True` is no longer accepted;
6. observation snapshots are detached and recursively read-only;
7. port shape does not expose owner maps/policy/sticky/service registry;
8. one job cannot read/update/discard another job's object through the port.

Selected suite:

```text
pytest -q \
  tests/mainspace/test_service_port_contract.py \
  tests/mainspace/test_object_snapshot_contract.py \
  tests/mainspace/test_mainspace.py \
  tests/mainspace/test_policy_gate.py \
  tests/mainspace/test_concurrency.py \
  tests/mainspace/test_mem.py \
  tests/contract/test_handle.py \
  tests/contract/test_abi_golden.py
```

Result: **73 passed in 0.12s**. This includes Gate policy deny/defer/fail-closed cases, handle rights/lifecycle, object finalization/refcount and per-job drain/reap regression, fake in-memory FS cursor behavior, MemService bytearray behavior and frozen ABI golden fixtures.

Selected `py_compile` passed for Mainspace, Fs/Mem/Object services and the new contract tests. `git diff --check` passed.

The following were deliberately not run: filesystem-backed FS tests, tests using `tmp_path`, MemService+ResMgr filesystem accounting concurrency test, broad pytest discovery, `tests/l5/`, kernel/namespace/mount/Landlock/seccomp, VM/Guest or hardware tests.

## 6. Acceptance

- [x] Gate handler context no longer exposes full Mainspace.
- [x] Job-bound service port introduced and consumed by Fs/Mem/Object built-ins.
- [x] Port exposes no owner maps, policy, sticky cache or service registry.
- [x] Port operations enforce job binding and object ownership.
- [x] Boolean `policy_checked` bypass removed.
- [x] Exact-handle/job checked-operation proof minted after Gate policy approval.
- [x] Immutable Mainspace diagnostic observation facade added and exported.
- [x] Built-in object service Gate flow, policy/rights, finalizer, per-job drain and compatibility regression passed in selected in-memory tests.
- [x] Existing `make_handler(ms)` and `register_service(...)` signatures preserved.
- [x] Gate ABI 2.1 golden fixtures unchanged and passed.
- [x] Exact selected pure/in-memory suite 73 passed.
- [x] py_compile and `git diff --check` passed.
- [x] No forbidden filesystem/kernel/VM/hardware tests.

**A4.3 ACCEPTED (scoped trusted in-process API/observation slice).**

## 7. Remaining boundary and next

- `Mainspace.objects`, `handle_tables`, policy and other owner maps remain public attributes for legacy trusted in-process code. The service-port migration removes them from the built-in Gate handler path, but does not prevent direct Python access by arbitrary code.
- Finalizers still receive owner-held mutable `MsObject` because they are trusted owner callbacks; this is not the general observation interface.
- The service port is not process isolation, a plugin sandbox or kernel security boundary.
- Filesystem-backed FS behavior and ResMgr-backed Mem accounting were not exercised in this slice due the host safety boundary.

**NEXT: B2-A4.4 — Job-scoped StickyCache identity and argument indexing.** Bind cache keys/invalidation to the trusted job/HandleTable identity, resolve the method contract before selecting its handle argument, and expose immutable cache/stats snapshots. No Gate ABI change.
