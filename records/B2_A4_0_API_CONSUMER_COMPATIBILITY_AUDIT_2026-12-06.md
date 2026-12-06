# W1.13-B2-A4.0 — API Consumer and Compatibility Audit

**Date:** 2026-12-06  
**Status:** AUDIT COMPLETE — implementation not started  
**Scope:** source/static inspection only; no runtime tests executed in this slice  
**Safety:** no L5/kernel/namespace/mount/Landlock/seccomp/Guest/device/hardware tests; no commit/push.

## 1. Executive result

A4.0 has completed the required source-grounded inventory for the current repository state. It does **not** authorize broad privatization, return-type changes, module movement, or Gate ABI changes. The next implementation release remains A4.1, after its explicit compatibility adapters and ownership contract are designed.

The audit confirms six concrete API/ownership surfaces:

1. `MsObject` instances and their mutable `data`/`traits` escape through `create_object()`, `get_object()`, and `find_object()`.
2. `HandleTable.lookup()` returns a live mutable `HandleEntry`; production HandleTable methods use it internally, while external direct lookup is presently concentrated in the HandleTable contract tests.
3. `StickyCache.lookup()` and `bind()` return live mutable `StickyEntry` objects; `stats` is a public mutable dictionary.
4. Mainspace exposes authoritative mutable maps/sets and lifecycle ledgers; runtime services, Supervisor, CLI, benchmarks and tests read or mutate some of them directly.
5. `close_handle(..., policy_checked=True)` is a public policy-check bypass parameter used by built-in FS/Object service handlers after Gate policy evaluation.
6. Destroyed job state and drain Event tombstones are retained without a bound; `create_job(job_id=...)` can reactivate a destroyed identifier because only `draining_jobs` is rejected.

No evidence was found that StickyCache is an authorization bypass: Gate admission, handle lease/rights checks and policy evaluation still occur independently. Its current defect is owner-scope/collision/invalidation and argument-index correctness.

## 2. Object API and alias ownership

### Public methods

`Mainspace.create_object(obj_type, namespace, name, traits=None, data=None, job_id="", tenant_id="", persona_id="") -> MsObject`

`Mainspace.get_object(obj_id) -> MsObject | None`

`Mainspace.find_object(namespace, name, *, job_id="", tenant_id="", persona_id="") -> MsObject | None`

All three return the live object currently stored in `Mainspace.objects` (create returns the same object it inserts). `MsObject` is a mutable dataclass; `ObjectTraits` is mutable; `data` is a mutable dictionary.

`MsObject.create()` currently assigns `traits or ObjectTraits()` and `data or {}`. A non-empty caller-provided data dictionary and any truthy `ObjectTraits` instance are retained by reference. Thus callers may mutate Mainspace-owned state through retained aliases. Empty `data={}` happens to be replaced by a new dictionary due to truthiness, but this is not a sound ownership contract.

### Production consumers

- `runtime/services/fs.py`: creates file objects; reads object data; mutates `obj.data["pos"]` during SEEK. The FS service relies on mutable per-object cursor state while Gate's object lock is held.
- `runtime/services/mem.py`: creates SHM objects and reads `slot`/`size` metadata; backing bytes live in the service's slot table.
- `runtime/services/objects.py`: creates objects and grants handles; currently only needs object identity from the create result.
- `runtime/mainspace/manager.py`: owns finalization, ownership, reference accounting and namespace index; internal mutation is authoritative.
- `runtime/bench.py`, `runtime/supervisor.py`, `runtime/cli.py`: read object counts/status, not object payloads.
- `runtime/wine.py`: receives a Mainspace reference and calls the public Gate API; no direct object-table mutation found.

### Test compatibility consumers

`tests/mainspace/test_mainspace.py`, `test_concurrency.py`, `test_mem_accounting.py`, `test_mem.py`, `test_policy_gate.py`, `test_object_service_rights.py`, `test_fs_open_transaction.py`, `test_fs_limits.py`, `test_mem_concurrency.py`, and `tests/test_supervisor_lifecycle_contract.py` use public object APIs and/or inspect `objects`, `name_index`, `object_refs`, and finalization state. Most assertions are observation of object existence/count/identity; they should migrate to immutable snapshots/diagnostic views, not be treated as production mutation requirements.

## 3. HandleTable compatibility

### Public exports and methods

`runtime.contract.handle` exports `HandleState`, `HandleEntry`, `HandleView`, `HandleLease`, `HandleTable`, and rights constants. `runtime.contract.__init__` currently re-exports `HandleState`, `HandleEntry`, `HandleTable`, `RIGHT_READ`, and `RIGHT_WRITE`; `HandleView` and `HandleLease` are not in that package-level `__all__`.

`HandleTable.lookup(handle) -> HandleEntry | None` returns a live mutable entry. Its own implementation uses lookup internally for `inspect`, `close`, `revoke`, `acquire`, `release`, and rights checks. `inspect()` and `snapshot()` return frozen `HandleView` values; `all_entries()` returns a list of those immutable views. `HandleLease` contains a frozen view.

### Consumers

- Production Mainspace and services use `inspect()`, `snapshot()`/`all_entries()`, `acquire()`, `release()`, `close()` and `revoke()`; no production service call to mutable `lookup()` was found.
- `tests/contract/test_handle.py` directly calls `lookup()` and asserts legacy mutable-entry semantics. This is an explicit compatibility fixture, not grounds to silently change the return type.
- Mainspace service/test consumers directly access `ms.handle_tables[job]` and use immutable `inspect()` or `all_entries()`; the per-job table map itself remains a mutable escape.

A4.2 must first move internal transitions off the externally visible lookup path while retaining a documented compatibility adapter and frozen call-shape tests.

## 4. StickyCache and Metrics consumers

`StickyCache` currently keys entries by `(cookie, handle_generation)`. `lookup()` returns the stored mutable `StickyEntry`; `bind()` returns the same live entry; `stats` is a public mutable dictionary. `invalidate()` supports cookie and generation filters only.

Consumers:
- `runtime/mainspace/manager.py`: calls `lookup`, `bind`, and `invalidate`; `_handle_generation()` and `_live_handle_generation()` both currently read `call.args[0]` before/without using the registered method contract's `arg_index`.
- `runtime/metrics.py`: reads `snapshot_stats()` if present, otherwise copies `sticky_cache.stats`; reports `size()`.
- `runtime/bench.py`: reads hit/miss/evict counters and cache size for benchmark output.
- `tests/contract/test_sticky.py`: tests legacy `lookup`/`bind`/`invalidate`/`size` and mutable stats shape.
- `tests/mainspace/test_sticky_integration.py`: reads `ms.sticky.stats` and directly exercises `StickyCache`.

No handler dispatch, policy result, or rights decision is skipped on a sticky hit. A4.4 must scope the key and invalidation to trusted job/HandleTable identity and resolve the registered method contract before choosing the handle argument.

## 5. Mainspace mutable maps and observation consumers

Authoritative fields currently exposed as public mutable attributes include:

- object ownership: `objects`, `object_locks`, `object_refs`, `name_index`;
- finalization: `object_finalizers`, `finalizing_objects`, `finalization_errors`;
- jobs/lifecycle: `jobs`, `job_context`, `job_states`, `draining_jobs`, `_job_drain_events`, `active_gate_calls`, `job_pending_finalizers`, `reaping_jobs`;
- handles/services: `handle_tables`, `services`, `service_contracts`, `service_policy_points`, `service_methods`;
- cache/metrics attachment: `sticky`, `metrics`.

Production direct observers:
- `runtime/supervisor.py`: `status()` reads `len(objects)`, service IDs and job IDs; startup registers built-in services and creates the boot job; stop/drain uses lifecycle methods.
- `runtime/cli.py`: readiness/demo/bootstrap reads `services` and `jobs`, registers services and creates jobs; this is a compatibility-facing application entry point.
- `runtime/bench.py`: reads object counts, per-job HandleTable views and sticky stats/size.
- `runtime/services/fs.py`, `mem.py`, `objects.py`: use `handle_tables.get(job_id)` and public object methods. These are trusted built-in services and are the primary A4.3 service-port migration targets.
- `runtime/wire/identity.py`: uses public lifecycle methods (`create_job`, `begin_job_drain`, `destroy_job`), not internal maps for mutation.
- `runtime/wire/host.py`: calls `mainspace.gate()`; it does not inspect internal maps.
- `runtime/l5/translator.py`: prior static audit identified direct HandleTable access. This remains inventory-only; no L5 source execution or tests are authorized.

Test compatibility:
- `tests/mainspace/*` directly observes object/handle/job/finalizer maps and lifecycle ledgers, especially `test_mainspace.py`, `test_concurrency.py`, `test_job_gate_drain_hardening.py`, `test_mem_accounting.py`, `test_object_service_rights.py`, `test_fs_open_transaction.py`, and `test_policy_gate.py`.
- `tests/test_supervisor_lifecycle_contract.py` inspects handle tables, jobs, draining state and sticky state.
- `tests/test_bench.py` asserts benchmark-visible object/handle counts.
- `tests/integration/test_wire_peer_identity_socket.py` inspects trusted job context/jobs in its integration assertion.

The maps are not a stable external API contract merely because they are public Python attributes, but existing in-repository callers are real compatibility obligations until migrated. A4 must provide observation snapshots and owner-only operations before removing direct access.

## 6. Gate handler context and service construction

`Mainspace._dispatch_gate()` constructs a context dictionary with `job_id`, trusted `tenant_id`, trusted `persona`, and `mainspace: self`; when a method has a handle contract it also includes `handle_lease`. The full Mainspace object is therefore exposed to every registered handler through `ctx["mainspace"]`.

Built-in services are currently constructed as closures: `make_handler(ms)` in `runtime/services/fs.py`, `mem.py`, and `objects.py` captures the full Mainspace instance. They use that closure reference rather than `ctx["mainspace"]`. This means removing only the context key would not encapsulate their authority; A4.3 must migrate both handler construction and dispatch context to a scoped service port.

Registered Python handlers remain trusted in-process code. A service port is a coupling/least-authority API improvement, not a sandbox or protection against arbitrary Python reflection.

## 7. Policy-check bypass callsites

`Mainspace.close_handle(handle, job_id, *, policy_checked=False)` publicly allows callers to skip `PO_HANDLE_CLOSE` when passing `True`.

Current production `policy_checked=True` callsites:
- `runtime/services/fs.py` internal close path around line 120;
- `runtime/services/fs.py` Gate CLOSE handler around line 287;
- `runtime/services/objects.py` Gate CLOSE handler around line 86.

These calls occur from handlers whose Gate method policy point is `PO_HANDLE_CLOSE`; Mainspace dispatch evaluates that policy before invoking the handler. `runtime/services/mem.py` calls `close_handle()` without bypass and therefore performs the direct policy check.

No other production `policy_checked=True` caller was found in the scanned runtime tree. A4.3 must replace this boolean with an unforgeable-in-normal-API checked-operation token or a private trusted service operation; preserve policy exactly once and fail closed on misuse. The Gate ABI and policy point identifiers remain frozen.

## 8. Job tombstones and reuse semantics

`reap_job()` removes the active job, HandleTable and trusted job context, but retains `job_states[job_id] = "DESTROYED"` and `_job_drain_events[job_id]`. `FINALIZATION_FAILED` and `DESTROYED` are observable through `job_states`; drain Events wake waiters in destroy/reap paths.

`create_job(job_id=...)` rejects IDs currently in `draining_jobs`, but after successful reap the ID is absent from `jobs` and `draining_jobs`; `create_job()` then overwrites the state with `ACTIVE`, reuses the existing Event via `setdefault`, and can create a new HandleTable under the same textual ID. This can make an old job ID indistinguishable from a new owner generation. No bounded tombstone/event retention policy exists.

Direct production use of lifecycle APIs is concentrated in `runtime/supervisor.py`, `runtime/wire/identity.py`, CLI/bootstrap, and built-in test fixtures. No production consumer currently relies on deleting old tombstones/events. A4.5 must decide permanent non-reuse versus explicit generation/epoch before bounding retained state; waiter completion and duplicate destroy semantics must remain deterministic.

## 9. Compatibility fixtures and frozen boundaries

The following are explicit compatibility anchors for A4:

- Gate ABI: `MS_GATE_ABI_MAJOR == 2`, `MS_GATE_ABI_MINOR == 1`; GateCall/GateResult wire layouts and golden bytes remain frozen by `tests/contract/test_abi_golden.py` and the selected ABI contract suite.
- Gate IDs, service method IDs, rights bits, and all MsError numeric codes remain frozen by the ABI golden fixtures.
- Public exports: `runtime.mainspace.__all__` currently exports `MsObject`, `ObjectType`, `Namespace`, `ObjectTraits`, `Intent`, `Mainspace`; `runtime.contract.__all__` currently exports the names listed in section 3.
- Legacy call shapes: positional and keyword GateCall construction/dispatch, `Mainspace` construction, `create_job`, `create_object`, `get_object`, `find_object`, `close_handle`, `register_service`, HandleTable `lookup`/`inspect`/`snapshot`/`all_entries`, and StickyCache `lookup`/`bind`/`invalidate`/`size` are compatibility candidates. Exact signatures must be captured before A4.1–A4.5 change them.
- Dynamic import inventory: the repository uses `importlib.import_module()` in `runtime/catalog.py`; graph-package compatibility facades and their dynamic-import checks are covered by `tests/test_graph_importer_compatibility.py`. No dynamic Mainspace/HandleTable/StickyCache loader was found. Generic `getattr()` occurrences elsewhere are not by themselves evidence of dynamic Mainspace API use.

A4 does not move or rename `runtime/mainspace`, `runtime/contract`, or service modules. No broad module extraction is included.

## 9A. Captured public method signatures (pre-A4 baseline)

The following signatures were read from the current source definitions (decorated methods are listed from their source declarations, not wrapper `*args/**kwargs` signatures):

```python
Mainspace(policy: Any = None, metrics: Any = None) -> None
Mainspace.create_job(job_id: str | None = None, *, tenant_id: str | None = None, persona_id: str | None = None) -> str
Mainspace.begin_job_drain(job_id: str) -> bool
Mainspace.destroy_job(job_id: str, timeout_s: float = 0.0) -> bool
Mainspace.reap_job(job_id: str) -> bool
Mainspace.create_object(obj_type: ObjectType, namespace: Namespace, name: str, traits: ObjectTraits | None = None, data: dict | None = None, job_id: str = "", tenant_id: str = "", persona_id: str = "") -> MsObject
Mainspace.get_object(obj_id: str) -> MsObject | None
Mainspace.find_object(namespace: Namespace, name: str, *, job_id: str = "", tenant_id: str = "", persona_id: str = "") -> MsObject | None
Mainspace.grant_handle(obj_id: str, job_id: str, rights: int) -> int
Mainspace.register_service(gate_id: int, handler, method_contracts: dict[int, tuple[int, int]] | None = None, policy_points: dict[int, tuple[str, str, int]] | None = None) -> None
Mainspace.gate(call: GateCall, job_id: str = "", persona: str = "") -> GateResult
Mainspace.close_handle(handle: int, job_id: str, *, policy_checked: bool = False) -> GateResult
HandleTable.grant(object_ref: str, rights: int, scope: int = 0) -> int
HandleTable.lookup(handle: int) -> HandleEntry | None
HandleTable.inspect(handle: int) -> HandleView | None
HandleTable.snapshot() -> tuple[HandleView, ...]
HandleTable.close(handle: int) -> tuple[bool, MsError | None]
HandleTable.revoke(handle: int) -> tuple[bool, MsError | None]
HandleTable.acquire(handle: int, required_rights: int = 0) -> tuple[HandleLease | None, MsError | None]
HandleTable.release(lease: HandleLease) -> bool
HandleTable.check_rights(handle: int, required: int) -> bool
HandleTable.all_entries() -> list[HandleView]
StickyCache(max_entries: int = 4096)
StickyCache.lookup(cookie: int, handle_generation: int) -> StickyEntry | None
StickyCache.bind(cookie: int, handle_generation: int, gate_id: int, method: int) -> StickyEntry
StickyCache.invalidate(cookie: int | None = None, handle_generation: int | None = None) -> int
StickyCache.size() -> int
```

`Mainspace`'s lock decorator currently does not preserve `__wrapped__`; therefore `inspect.signature()` on decorated methods reports wrapper `*args/**kwargs`. The source declaration is the authoritative baseline here. A4 must not infer a public signature change from wrapper introspection alone.

## 10. Migration classification

| Surface | Current in-repo role | A4 disposition |
|---|---|---|
| Mainspace object store / refs / locks / name index | authoritative owner state | owner-only internal operations; detached read-only diagnostics |
| `MsObject` payload/traits | service-owned mutable state plus metadata | A4.1 snapshot + explicit service data operations; define per-field owner/lock |
| `create_object` return | built-in services/tests consume object ID/name | preserve via compatibility adapter; migrate callers to ID/result or snapshot |
| `get_object` / `find_object` | built-in service payload reads and FS cursor mutation | split metadata snapshot from explicit mutable service data access |
| `HandleTable.lookup` | internal transition helper + contract-test legacy API | private internal lookup; keep legacy adapter until deprecation gate |
| HandleTable `inspect`/`snapshot` | read-only observations | retain immutable views |
| `StickyEntry` / stats | cache implementation + metrics/bench/test observation | immutable snapshots; scoped key; copied metrics |
| Mainspace maps | trusted internal/service and diagnostic/test access | service port + observation facade; compatibility views during migration |
| `policy_checked=True` | built-in trusted service post-policy close | replace with private checked-operation capability |
| job tombstones/events | lifecycle and waiter coordination | explicit non-reuse/generation contract before bounded retention |
| Gate ABI / IDs / rights / errors | external contract | frozen; no change |

## 11. A4.0 acceptance checklist

- [x] Current working tree and sources inspected before edits.
- [x] Production consumers and relevant tests inventoried by source location.
- [x] Object aliasing, mutation and object-identity behavior documented.
- [x] HandleTable mutable lookup and immutable view distinction documented.
- [x] StickyCache key, return values, stats and argument-index defect documented.
- [x] Mainspace maps, service closures/context and observation consumers documented.
- [x] `policy_checked=True` production callsites enumerated.
- [x] Job tombstone/event retention and destroyed-ID reuse behavior traced.
- [x] Gate ABI, public exports and compatibility call shapes identified.
- [x] Dynamic import compatibility surface reviewed.
- [x] Staged migration and no-broad-privatization boundary recorded.
- [ ] Runtime tests: not run in A4.0 (static audit slice only).

**A4.0 result: ACCEPTED as a source/static inventory only.** This is not implementation acceptance and does not authorize A4.1–A4.5 changes without their own scoped implementation and test evidence.

## 12. Next work package

**NEXT: B2-A4.1 — Immutable object views and ownership of input data.** First define the object snapshot and service-owned mutable payload contract, then implement defensive publication and compatibility adapters. Preserve FS cursor semantics, MemService slot metadata, finalizer ownership, object refs, namespace ownership and public legacy call shapes. Daily-host testing remains pure/fake/in-memory only.
