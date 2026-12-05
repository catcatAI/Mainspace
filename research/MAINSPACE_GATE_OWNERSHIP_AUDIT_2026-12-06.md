# Mainspace / Gate Ownership Audit (B2-A0)

**Date:** 2026-12-06  
**Scope:** Static source/import/call/data/lifecycle/resource/security audit of `runtime/mainspace`, `runtime/contract`, `runtime/services`, `runtime/policy.py`, `runtime/wire`, and OS supervisor/service wiring.  
**Status:** AUDIT BASELINE COMPLETE — IMPLEMENTATION NOT AUTHORIZED BY THIS AUDIT  
**Schedule authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`. This note is supplemental; the authoritative follow-up sequence is B2-A1 Supervisor lifecycle, B2-A2 trusted namespace/memory bounds, then B2-A3 Wire ingress.

## 1. Executive assessment

The Mainspace/Gate subsystem has a useful and recognizable separation of concerns: `Mainspace` owns object/job/handle/reference tables and service dispatch; `HandleTable` owns handle generation and rights; Gate contracts define stable IDs and bounded request structures; services own their handler-local resources; `PolicyModule` provides policy-point decisions; `MemService` tracks allocation accounting; `FsService` delegates backend I/O through a service-owned backend boundary; the wire host maps framed requests into Gate calls.

The current implementation has meaningful protections already: trusted tenant/persona metadata is attached to jobs, spoofed tenant values are rejected when a trusted tenant binding exists, unknown `PO_` policy points return DEFER, and Mainspace denies a Gate call whose registered method has no policy-point specification. The audit nevertheless found two concrete gaps and several design boundaries that should be closed or explicitly specified before extraction:

1. **PER_TENANT fallback permits caller-asserted identity for unbound jobs.** `create_object(..., tenant_id=...)` falls back to the caller-supplied tenant label when the job has no trusted `tenant_id`; `find_object()` has the same fallback. A pure in-memory probe created a job without tenant metadata, created a PER_TENANT object by supplying an arbitrary tenant label, and retrieved it using that same caller-selected label. Jobs with a trusted tenant binding correctly reject a mismatching caller value. The gap is therefore specifically the fallback path for unbound jobs, not the normal trusted-job path.
2. **Memory WRITE accepts negative offsets.** A negative offset is accepted by Python bytearray slice assignment. An isolated in-memory probe showed a WRITE at offset `-1` returned success while the slot length grew from 8 to 9 bytes and accounting remained 8. This violates the bounded allocation/write contract.
3. **Policy default behavior needs a precise registry contract.** `PolicyModule.query()` returns DEFER for unknown `PO_...` points, and Mainspace rejects a Gate method without a registered policy specification. Unknown non-`PO_` labels still return ALLOW. This is not evidence that unknown Gate policy points currently fail open; rather, the policy API lacks an explicit typed namespace/registry boundary that prevents security-relevant callers from accidentally using an unprefixed point.
4. **Service construction/registration has a side effect and lifecycle convention.** `MemService.make_handler()` registers its Gate handler as part of handler construction; repeating it raises `ValueError` due to duplicate Gate registration. Duplicate rejection is deterministic, but the construction/registration/rollback/close ownership contract is not uniform across services and should be documented before modular extraction.

These findings were observed without filesystem, socket, namespace, kernel, VM, or hardware tests.

## 2. Audited ownership graph

### 2.1 Mainspace manager

`runtime/mainspace/manager.py` owns:

- object registry (`objects`) and name index (`name_index`);
- per-object reference ledger (`object_refs`);
- job contexts (`job_context`), job drain state, and in-flight operation accounting;
- handle tables (`handle_tables`) and handle-to-object rights validation;
- service handlers, Gate contracts and policy-point metadata;
- sticky handle cache and object cleanup/tombstone state.

`Mainspace` is therefore the central authority for object/job/handle lifecycle in the current in-process implementation. It is not a kernel service manager and does not itself provide process isolation.

### 2.2 HandleTable

`runtime/contract/handle.py` owns generated handle identity, rights checks and per-table handle records. `Mainspace` selects the table for a job and associates handles with object references. Handle rights are checked at the Gate/object service boundary; a handle is not an OS file descriptor or kernel capability.

### 2.3 Gate contracts and policy

`runtime/contract/gate.py` defines stable Gate/method identifiers, argument shape/limits and call/result structures. `runtime/policy.py` maps policy points to decisions. `Mainspace.gate()` combines job operation admission, policy evaluation, handle/object checks, service dispatch and operation completion.

The Gate ID/method ID/rights/MsError ABI is treated as stable and is covered by the existing ABI golden tests. The audit does not propose changing those identifiers as part of the ownership fixes.

### 2.4 Service-owned resources

- `MemService` owns its slot buffers and byte-accounting ledger; Mainspace owns Gate registration and the dispatch route.
- `FsService` owns the backend reference and open-description state; backend I/O is delegated to the injected backend contract. Path-based compatibility behavior remains a separate boundary and is not elevated to an OS isolation guarantee.
- `ObjectsService` resolves object handles and rights through Mainspace and provides least-privilege operations; it does not own the global object table.

The split is conceptually sound but the service construction/registration/lifecycle contract is not yet uniform.

### 2.5 Wire and OS supervisor

`runtime/wire/host.py` accepts framed connections and dispatches requests through the Mainspace Gate path. The current host uses a thread-per-connection model and no explicit bounded worker admission was found in the audited path. `runtime/wire/framing.py` has a frame-size ceiling, but a per-frame ceiling is not by itself a connection, concurrent-request, aggregate-memory or backpressure budget.

`runtime/supervisor.py` is the OS-level in-process supervisor/entrypoint owner. It constructs Mainspace and registers service handlers. It is distinct from the Graph application supervisor and does not imply kernel-level isolation or a complete service process lifecycle manager.

## 3. Findings and dispositions

### B2-A0-01 — Unbound jobs can assert a PER_TENANT owner

**Severity:** HIGH — tenant ownership must not be inferred from an untrusted Gate/service caller.  
**Evidence:** When a job has a trusted `tenant_id`, `_ownership_key()` correctly rejects a different caller-supplied value. However, when the job has no trusted tenant metadata, it falls back to the caller's `tenant_id`. In-memory probe: unbound job + caller-selected tenant label successfully creates and looks up a PER_TENANT object. Existing tests cover trusted-job spoof rejection and missing-tenant rejection, but not this unbound-job fallback.  
**Required correction:** Require a trusted tenant binding for PER_TENANT operations. Remove the `trusted_owner or tenant_id` fallback for a job-scoped operation; alternatively, permit caller values only in an explicitly privileged provisioning API unavailable to ordinary Gate/service callers. `find_object()` must use the same trusted identity rule. Keep trusted job tenant binding immutable.  
**Acceptance:** an unbound job cannot create or find PER_TENANT objects by supplying a tenant string; a trusted job can access only its bound tenant; trusted tenant spoof attempts remain rejected; cross-tenant sharing requires an explicit grant path.

### B2-A0-02 — Policy namespace needs explicit typing (no current unknown-PO fail-open finding)

**Severity:** MEDIUM — API ambiguity and future fail-open footgun; current Gate unknown-policy path is fail-closed.  
**Evidence:** `PolicyModule.query("PO_NOT_DECLARED", ...)` returns DEFER; `Mainspace.gate()` returns `MS_E_POLICY` when a method has no `service_policy_points` entry. Unknown non-`PO_` strings return ALLOW. Existing `test_unknown_gate_policy_point_is_fail_closed` covers the Gate path.  
**Required correction:** Define a typed/registered authorization policy-point namespace and reject unknown authorization identifiers independent of string naming convention. Keep any permissive non-security defaults in a separate explicitly typed API. Ensure service registration validates every method's policy point.  
**Acceptance:** every Gate method has a registered policy-point identity; unknown authorization IDs deny/defer; non-security policy queries cannot be accidentally used for authorization.

### B2-A0-03 — Memory WRITE accepts negative offsets

**Severity:** HIGH — write semantics can exceed intended slot bounds and desynchronize accounting.  
**Evidence:** `MemService` WRITE path checks the end against the slot length but does not reject `offset < 0`. Python negative-slice assignment inserts bytes rather than writing at an unsigned offset. In-memory probe: offset `-1`, one-byte payload, status success, buffer grew 8→9 while `used` remained 8.  
**Required correction:** Validate `offset` as an integer (excluding bool), `offset >= 0`, and use overflow-safe `length <= slot_size - offset` after checking `offset <= slot_size`. Define zero-length and end-exclusive semantics. Keep allocation accounting invariant under every write failure.  
**Acceptance:** negative, bool, non-integer, overflow, and end-past-bound offsets fail without changing bytes, slot length or accounting; valid boundary writes succeed.

### B2-A0-04 — Service construction and registration are coupled

**Severity:** LOW/MEDIUM — lifecycle contract is underspecified, not a demonstrated leak.  
**Evidence:** `MemService.make_handler()` registers its handler into Mainspace; a repeated call is rejected with `ValueError` due to duplicate Gate registration. This is deterministic duplicate protection. The audit did not establish a resource leak or incorrect duplicate acceptance.  
**Required correction:** Document the service construction/registration contract and define startup rollback/stop/close ownership uniformly. A later `ServiceRegistration` token may be appropriate, but should not be introduced unless the other service lifecycles need it.  
**Acceptance:** each service has one explicit owner; partial startup failure has a defined rollback path; repeated registration is predictably rejected or explicitly idempotent.

### B2-A0-05 — Wire host concurrency is not visibly bounded

**Severity:** MEDIUM — frame-size limits do not bound total accepted connections or aggregate in-flight work.  
**Evidence:** `runtime/wire/host.py` uses per-connection thread dispatch; audited path does not expose a bounded worker/admission budget. `framing.py` limits a single frame only.  
**Required correction:** Add explicit max concurrent connections, worker/admission queue, per-connection in-flight cap, read/write deadlines and aggregate byte budget; reject/backpressure before unbounded thread or buffer growth. Keep host and Gate operation cancellation/drain semantics consistent.  
**Acceptance:** deterministic overload behavior; bounded thread/queue/buffer counts; shutdown drains or cancels admitted work within a defined deadline.

### B2-A0-06 — Sticky cache ownership must remain subordinate to canonical handle state

**Severity:** MEDIUM — cached handles can become stale if lifecycle invalidation is not atomic with canonical handle revocation.  
**Evidence:** Sticky cache is a separate cache over handle identity; Mainspace has job drain and handle-table revocation paths. Existing sticky integration tests cover common invalidation but do not prove all concurrent revoke/lookup interleavings.  
**Required correction:** Keep HandleTable/Mainspace as source of truth. Sticky cache entries must carry generation/epoch and be invalidated by the same canonical lifecycle transition; cache hits must still be validated against current job/handle generation. Do not let cache entries hold an independent object ownership claim.

### B2-A0-07 — Object reference cleanup and draining tombstones are separate invariants

**Severity:** MEDIUM — cleanup must not race in-flight Gate leases or allow new admission after draining starts.  
**Evidence:** Mainspace has per-object refs, job drain state and in-flight operation accounting. The existing B2.3–B2.8 records document the intended reference ledger and drain barrier. This audit did not find grounds to replace those mechanisms, but their cross-product must remain one acceptance boundary.  
**Required correction:** Preserve the established order: stop admission → drain in-flight operations → revoke handles/detach refs → finalize service/object state → remove tombstone only after cleanup completion. Any module extraction must preserve this order and lock ownership.

### B2-A0-08 — Gate ABI and authorization semantics must be treated separately

**Severity:** HIGH — stable ABI does not prove safe authorization.  
**Evidence:** Gate/method identifiers, rights and MsError are golden-contract surfaces; policy lookup and owner binding are separate runtime semantics.  
**Required correction:** Preserve ABI IDs while tightening policy defaults, tenant identity, rights checks and ownership context. Version only when an externally visible ABI shape changes; do not silently repurpose an existing method/rights identifier.

### B2-A0-09 — Resource budget is multidimensional

**Severity:** MEDIUM — one max-frame or max-allocation setting does not bound aggregate resource use.  
**Evidence:** Frame-size and memory allocation limits exist in separate modules, while concurrent connections, queued work, total per-job memory, per-tenant quotas and service-wide buffers are not shown as one shared budget contract.  
**Required correction:** Define separate per-request, per-job, per-tenant, per-service and global limits, with explicit reservation/release ownership and overflow behavior. Do not claim a peak-memory bound from a logical artifact or payload size limit alone.

## 4. Non-findings / preserved constraints

- Existing Gate IDs, method IDs, rights and MsError golden ABI are not to be casually changed.
- Handle generation, job drain and in-flight operation leases are established mechanisms; this audit does not recommend replacing them.
- FS bounded I/O and backend injection work is a separate contract; no filesystem test was run for this audit.
- Callback-outside-global-lock work in B2.11 remains accepted; do not regress to invoking user-supplied callbacks while holding the ResMgr global lock.
- No evidence here supports claiming Mainspace is a kernel, microkernel, process-isolation or hardware protection boundary.
- This audit does not validate hostile concurrent filesystem behavior, network socket behavior, namespace isolation, L5, KVM, DMA or physical hardware.

## 5. Verification performed

- Read-only source review of Mainspace manager, object model, HandleTable, Gate contract, PolicyModule, Sticky cache, MemService, FsService, ObjectsService, wire host/framing and supervisor wiring.
- AST-based import inventory of audited modules across runtime/applications/ui/examples/tests.
- Pure in-memory probes for tenant ownership, unknown policy point behavior, negative memory offset and duplicate service registration.
- Selected pure/in-memory Mainspace/Gate/contract/wire regression suite: result recorded separately in `records/B2_A0_PURE_REGRESSION_2026-12-06.md`.
- No filesystem, socket, subprocess, namespace, mount, L5, KVM, VM or hardware tests were executed for this audit.

## 6. Extraction decision

**B2-A0 audit baseline complete; Mainspace/Gate module extraction is NOT AUTHORIZED.** Close B2-A0-01 and B2-A0-03 before extraction. B2-A0-02 is a policy API hardening/documentation gate (current Gate path already fails closed for unknown/missing policy specifications). B2-A0-04 is a lifecycle-contract design item. B2-A0-05 and B2-A0-09 require bounded-resource design and acceptance before network-facing or high-concurrency claims. B2-A0-06/07 must remain invariant-level tests through any future extraction.

The tenant/persona fallback and MemService range issues were subsequently closed in B2-A2; see `records/B2_A2_TRUSTED_SCOPE_MEMORY_BOUNDS_2026-12-06.md`. B2-A1 Supervisor lifecycle is accepted. The current NEXT is B2-A3 Wire ingress; no Mainspace/Gate module extraction is authorized.


## Source revalidation correction — 2026-12-06

The initial audit draft above is superseded by the accepted expanded audit `records/B2_A0_MAINSPACE_GATE_OWNERSHIP_AUDIT_2026-12-06.md`. Re-reading current source corrected these draft statements: (1) `runtime/wire/framing.py::recv_frame()` has **no** maximum frame-size guard; (2) `runtime/services/fs.py` currently uses path-string `Path.resolve()` operations directly and does **not** route through an injected `FsBackend`; the path model is explicitly not TOCTOU-safe; (3) unknown `PO_*` policy points return DEFER and missing service policy specifications fail closed, while unknown non-`PO_` strings return ALLOW; (4) the A0 snapshot had an incomplete Supervisor drain/restart ownership path; B2-A1 subsequently closed the Supervisor generation and worker-join boundary and added a supplemental Gate/finalizer drain barrier. The expanded record contains the verified call graph, source locations, in-memory reproductions and revised priority order.

The original draft's proposed B2-A1 tenant/memory work is retained as B2-A2, after the newly identified P0 Supervisor/Mainspace lifecycle barrier. The master plan remains the sole authority for NEXT.
