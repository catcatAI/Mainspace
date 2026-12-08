# W1.13-B2-A4 — Mainspace API Encapsulation and Ownership Surfaces

**Status:** A4.0–A4.6 ACCEPTED / CLOSED; no further A4 work
**Parent:** W1.13-B2 Mainspace/Gate ownership and lifecycle
**Predecessors:** B2-A0 audit, B2-A1 lifecycle, B2-A2 trusted namespace/memory bounds, B2-A3 Wire ingress — all scoped ACCEPTED
**Safety:** daily host may run only pure/fake in-memory tests; no tests/l5, namespace, mount, Landlock, seccomp, real Guest, device, or hardware tests.


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-GOV-001；R-APP-001（條件式：Graph API/identity）**。
- **階段對應：** A4.0–A4.6：逐階段對照 owner identity、immutable view、lifecycle 與 capability boundary。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

## 1. Purpose

Reduce accidental mutation and cross-owner coupling in the in-process Mainspace API while preserving the frozen Gate ABI and inventoried public/import compatibility. This is software API/ownership encapsulation, not an OS process boundary, plugin sandbox, kernel isolation mechanism, or authorization boundary against arbitrary trusted Python code.

A4 begins with an audit. Do not rename, privatize, move, or replace public attributes until all production consumers, tests, dynamic imports, benchmark/CLI/UI readers and compatibility obligations are inventoried.

## 2. Source-grounded initial findings

### A4-O1 — Live mutable object references escape

- Mainspace.create_object() stores an MsObject and returns that live object.
- Mainspace.get_object() returns the live mutable MsObject.
- MsObject.data and MsObject.traits are mutable; MsObject.create() retains caller-supplied non-empty data and traits references (data or {} / traits or ObjectTraits()), so the caller may mutate published state through an alias.
- Gate handler context includes the entire Mainspace instance (ctx["mainspace"]).
- Production Fs/Mem/Object services call get_object() and access handle_tables directly; Supervisor, bench, CLI and tests inspect Mainspace maps.

### A4-O2 — Mutable HandleEntry compatibility API

- HandleTable.inspect() and snapshot() return immutable HandleView snapshots.
- Historical A4.0 baseline: HandleTable.lookup() returned a live mutable HandleEntry. A4.2 now returns a detached mutable-shaped compatibility copy; internal transitions use private `_lookup_entry()`.
- Contract tests and possible legacy callers use lookup(). Do not silently change its return type before the compatibility inventory and migration strategy are accepted.

### A4-O3 — Sticky cache key is not owner-scoped

- StickyCache keys entries by (cookie, handle_generation), without job or HandleTable identity.
- Mainspace obtains handle generation from call.args[0] before looking up the service method contract, while service contracts already carry an arbitrary arg_index.
- Sticky results currently do not bypass policy or select the handler; the issue is cross-job cache collision/invalidation/telemetry correctness, not a demonstrated authorization bypass.
- StickyEntry and the stats dictionary are mutable objects exposed by the cache.

### A4-O4 — Mainspace internal maps are exposed

- objects, handle_tables, object_refs, object_locks, services, service_contracts, service_policy_points, service_methods, name_index, job_context, jobs, job_states, draining_jobs, and active-call/finalizer ledgers are public attributes.
- Existing consumers include runtime services, Supervisor status, benchmark code and tests. A4 must distinguish read-only observation from internal mutation and service operations.

### A4-O5 — Job tombstone/event retention and reuse semantics

- reap_job() removes active job/context/HandleTable state but retains job_states[job_id] = "DESTROYED" and _job_drain_events[job_id].
- No retention cap/compaction policy exists.
- create_job(job_id=...) can currently reactivate a previously destroyed identifier after it is no longer in draining_jobs; the intended ID reuse/tombstone semantics must be specified before bounded cleanup is implemented.
- Do not simply delete tombstones or events: preserve drain waiters, idempotency, stale-ID rejection and generation semantics.

### A4-O6 — Public policy-check bypass parameter

- Mainspace.close_handle() exposes policy_checked=True as a public boolean; callers can bypass the PO_HANDLE_CLOSE query.
- Built-in services use it after Gate policy evaluation, but arbitrary in-process callers can also supply it.
- A4.0 inventory is complete in `records/B2_A4_0_API_CONSUMER_COMPATIBILITY_AUDIT_2026-12-06.md`; A4.3 must implement a private checked-operation token or trusted service-context path without breaking legitimate service behavior.

## 3. Initial direct-consumer inventory (completed; detailed callsites in A4.0 record)

The following source consumers are already visible and are not a complete audit:

- runtime/services/fs.py, runtime/services/mem.py, runtime/services/objects.py: direct HandleTable lookup/inspection, object retrieval and mutable object data access.
- runtime/supervisor.py: Mainspace object count/status.
- runtime/bench.py: HandleTable/object counts and StickyCache counters.
- runtime/l5/translator.py: static direct HandleTable access only; this is an inventory item, not authorization to execute L5 code/tests.
- Tests under tests/mainspace/, tests/contract/, tests/test_supervisor_lifecycle_contract.py and tests/test_bench.py: direct compatibility use of maps, views and legacy HandleTable methods.

The A4.0 audit record documents these callsite groups:
1. object create/get/data/traits mutation and object identity comparisons;
2. direct map reads/writes and values()/items()/membership/length assumptions;
3. HandleTable.lookup() mutation and inspection consumers;
4. Gate handler context and policy_checked=True close path;
5. StickyCache key, entry, stats and metrics/benchmark consumers;
6. job_states, _job_drain_events, destroyed-ID queries and ID reuse.

## 4. Ordered work packages

### A4.0 — API surface, consumer and compatibility audit (ACCEPTED)

- Inspect the current source and working tree before editing.
- Build a source-grounded inventory of all direct consumers above, including dynamic imports and tests.
- Freeze Gate ABI 2.1, public export sets, Mainspace method signatures and existing HandleTable call shapes as compatibility fixtures.
- Classify each surface as internal mutation, trusted service operation, read-only observation, legacy compatibility, or unsupported external mutation.
- Define a staged migration with explicit deprecation/compatibility adapters; no broad privatization or file movement in A4.0.
- Acceptance: every direct production consumer is accounted for; every compatibility promise is named; no unknown consumer is silently broken; static import/API inventory is recorded. A4.0 is a static audit only; no runtime tests were run or claimed. See `records/B2_A4_0_API_CONSUMER_COMPATIBILITY_AUDIT_2026-12-06.md`.

### A4.1 — Immutable object views and ownership of input data (ACCEPTED)

- Introduce immutable object/trait snapshots for observation.
- Define explicit internal/service APIs for operations that genuinely mutate object-owned data; do not return live MsObject merely for metadata reads.
- Defensively copy or validate caller-supplied data/traits at object publication so external aliases cannot mutate Mainspace-owned state.
- Preserve service semantics for Fs/Mem/Object and define ownership/locking for each mutable payload.
- Keep object IDs, namespace rules, finalizer ownership and object-reference ledger semantics unchanged.
- Acceptance: alias-mutation probes, snapshot immutability, object-finalization/refcount regression, fake in-memory FS cursor compatibility, MemService in-memory compatibility and ABI golden fixtures passed (44 selected tests). See `records/B2_A4_1_IMMUTABLE_OBJECT_VIEWS_2026-12-06.md`. The public `objects` map and trusted finalizer callback remain live owner surfaces, deferred to A4.3.

### A4.2 — HandleTable mutable-entry containment (ACCEPTED)

- Keep HandleView, HandleLease, inspect() and snapshot() as the immutable observation surface.
- Inventory every legitimate state transition and route it through explicit HandleTable methods; internal transitions must not rely on callers mutating returned entries.
- Preserve the legacy lookup() contract through a documented compatibility adapter until all callers are migrated and the deprecation gate is accepted.
- Do not change handle encoding, generation semantics, rights bits, refcount behavior, stale-handle errors or Gate ABI.
- Acceptance: detached lookup mutation-isolation probes, lease/revoke/close/concurrency regression, legacy caller fixtures and ABI golden suite passed (52 selected pure/in-memory tests). See `records/B2_A4_2_HANDLE_ENTRY_CONTAINMENT_2026-12-06.md`. `handle_tables` remains a public map pending A4.3.

### A4.3 — Scoped service context and Mainspace observation facade (ACCEPTED)

- Replace implicit access to the entire Mainspace object in Gate handler context with a narrowly defined trusted service port/context.
- Specify the minimal operations required by built-in Fs/Mem/Object services: job identity, handle inspection/lease, object metadata/data operations, object creation/grant/close, finalizer registration and metrics hooks.
- Separate read-only observation snapshots from owner-only mutation methods.
- Preserve the current trust statement: registered Python handlers are trusted in-process code; this facade reduces coupling and accidental authority but is not a sandbox.
- Acceptance: Gate context excludes Mainspace; Fs/Mem/Object built-ins use job-bound service ports; port ownership checks, exact-handle close authorization, immutable observation facade, Gate policy/rights, finalizer, per-job drain, legacy `make_handler(ms)`/`register_service(...)` signatures and ABI golden tests passed (73 selected pure/in-memory tests). See `records/B2_A4_3_SCOPED_SERVICE_CONTEXT_2026-12-06.md`. Public owner maps and trusted finalizer callbacks remain legacy in-process surfaces; this is not a sandbox.

### A4.4 — Job-scoped StickyCache identity and argument indexing (ACCEPTED)

- Scope sticky keys by trusted job/HandleTable identity in addition to cookie and handle generation.
- Resolve the method contract before selecting the handle argument; use the declared arg_index, not hard-coded args[0].
- Scope invalidation to the correct job/table/handle identity.
- Expose immutable StickyEntry snapshots and a copied stats snapshot; update MetricsCollector and benchmark consumers.
- Preserve the fact that sticky state is only routing/telemetry metadata and never an authorization or policy bypass.
- Acceptance: same-cookie/same-generation cross-job/table isolation, nonzero declared arg_index, scoped invalidation, immutable entry/stats snapshots, MetricsCollector copied stats and ABI/policy/rights regressions passed (80 selected pure/in-memory tests). Benchmark consumer updated and compiled; filesystem-backed benchmark was deliberately not run. See `records/B2_A4_4_JOB_SCOPED_STICKY_CACHE_2026-12-06.md`.

### A4.5 — Bounded job tombstones and event lifecycle (ACCEPTED)

- Define job-ID generation/reuse semantics before retention.
- Define bounded retention for destroyed-job observations and explicit behavior after a tombstone expires.
- Ensure no waiter loses a drain completion signal; event objects may be removed only after all active waiters and reapers have completed.
- Ensure old IDs cannot be silently reactivated into a new owner generation; use an explicit generation/epoch or permanent non-reuse contract as justified by the API.
- Acceptance: permanent non-reuse within one Mainspace generation, bounded exact ID registry with fail-closed capacity, bounded diagnostic tombstones, explicit post-expiry state semantics, event/waiter cleanup, concurrent waiters, duplicate destroy and repeated drain/reap tests passed (89 selected pure/in-memory tests). See `records/B2_A4_5_BOUNDED_JOB_TOMBSTONES_2026-12-06.md`.

## 5. Global invariants and non-goals

- Gate ABI 2.1, GateCall/GateResult bytes, Gate/Method IDs, Rights bits and MsError numeric codes remain frozen.
- No Mainspace/Gate module extraction is included in A4.
- No service may infer tenant/persona from client GateCall fields.
- No object or HandleTable compatibility change without a named adapter and tests.
- No arbitrary Python plugin or process isolation claim.
- No tests/l5, namespace/unshare, mount, Landlock, seccomp, KVM Guest API, device node/ioctl, driver, firmware, DMA, VFIO/PCIe, GPU, physical storage or hardware testing.
- Any filesystem-backed test requiring a real host path remains excluded from daily-host acceptance and requires a separate explicit disposable-VM authorization.

## 6. A4 acceptance model

Each A4 slice must report separately:
1. implementation changed;
2. pure/fake contract tests;
3. selected compatibility/golden tests;
4. any separately authorized VM/kernel evidence (not expected for ordinary A4 slices);
5. known remaining compatibility and ownership boundaries.

A4 is not accepted as a whole until A4.0–A4.5 are individually accepted and the combined selected pure/in-memory regression is green.

No commit/push.

### A4.6 — Final compatibility review and closure (ACCEPTED)

- A4.0–A4.5 acceptance records reconciled; final selected integration suite 100 passed.
- Public imports, source signatures, Gate ABI golden fixtures, `make_handler(ms)` and `register_service(...)` compatibility verified.
- Built-in service direct owner-map access, Gate context Mainspace escape and boolean policy bypass absent.
- Deferred boundaries remain explicit; no Python sandbox, filesystem integration or kernel isolation claim.
- No broad pytest discovery, filesystem-backed tests, L5/kernel/VM/hardware tests. See `records/B2_A4_6_FINAL_COMPATIBILITY_REVIEW_2026-12-06.md`.

**W1.13-B2-A4 ACCEPTED / CLOSED (scoped API encapsulation and compatibility).** Next module-boundary package: B3 ResMgr decomposition, starting with a source-grounded ownership/callback/lock audit.
