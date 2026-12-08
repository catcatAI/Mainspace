# B2 — Mainspace Object / Handle / Gate Contract


> **計畫治理：** 本文件是專項技術計畫；全專案排序、依賴裁決與唯一 NEXT 以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。本文件不得自行改變跨子系統執行順序。

**Status:** Design proposal; not yet implemented  
**Date:** 2026-12-05  
**Compatibility:** Preserve Gate IDs, Method IDs, rights bit values, GateCall/GateResult wire layout and existing MsError numeric values.


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-GOV-001；R-APP-001（條件式：Graph Handle/Capability）**。
- **階段對應：** B2.1–B2.12：每個 owner/handle/gate slice 對照 capability identity、generation、revocation 與六類依賴。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

## 1. Core separation

Mainspace must represent three independent lifecycles:

1. **Object lifecycle** — whether the object exists, accepts new handles and may be finalized.
2. **Handle lifecycle** — whether one job/tenant/persona holds a valid authority to the object.
3. **Operation lifecycle** — whether an already-admitted Gate operation is still using that handle.

Closing one handle must not destroy an object still referenced by another handle. Object finalization is allowed only when the object is not accepting new handles and its live-handle count and in-flight operation count are both zero.

## 2. Object ownership and namespace

Every object has an immutable ownership key, assigned at creation:

| Namespace | Ownership key | Visibility |
|---|---|---|
| PER_JOB | job_id | only that job |
| PER_TENANT | tenant_id | jobs belonging to that tenant |
| PERSONA_PRIVATE | persona_id | jobs running as that persona |
| GLOBAL_RO | global | all jobs, read-only grants only |

Rules:
- create_object(..., job_id=...) must not ignore its owner.
- PER_TENANT requires a non-empty tenant_id. Never infer a shared tenant from a missing value.
- PERSONA_PRIVATE requires a non-empty persona_id.
- GLOBAL_RO rejects WRITE, EXEC, MAP, GRANT, ADMIN, PIN and other mutating rights. Its grant ceiling is an explicit read-only mask.
- The index key is (namespace, ownership_key, name), not merely (namespace, name).
- find_object must receive the caller scope for scoped namespaces. A global-only lookup API must not accidentally return another job's private object.
- Duplicate names in the same ownership key are rejected or resolved by an explicit replace operation; silent overwrite is forbidden.
- Object owner and namespace are immutable after publication. Moving ownership is an explicit capability-checked operation, not a field edit.

Compatibility:
- Existing create_job(job_id) remains valid. New optional tenant_id and persona_id metadata may be added without changing existing callers.
- Existing create_object call shape remains valid, but PER_TENANT/PERSONA_PRIVATE creation without required ownership metadata returns a typed failure; do not silently weaken scope.
- Existing Gate ABI does not gain new fields in B2. Caller identity comes from the trusted server-side job context, never GateCall.persona_tag.

## 3. Handle references and object finalization

Mainspace maintains an authoritative object-reference ledger:
- object_id -> live handle references
- each reference is uniquely identified by (job_id, handle_index, generation).
- each Gate operation obtains an operation lease against a VALID handle before the handler reads object data.
- the lease increments in-flight count and is released in finally, including handler exceptions.
- closing a handle prevents new acquisitions immediately.
- existing leases may finish; the final release transitions CLOSING/REVOKING to FREED.
- only the transition to FREED removes that handle reference from the object ledger.
- object finalization occurs only when accepting_handles == false, live handle refs == 0 and in-flight ops == 0.
- object finalization removes the object and only its own namespace index entry; it invokes service-specific finalizers exactly once.
- a shared object remains alive when any other valid handle exists, including handles in another authorized job.
- stale (index,generation) references never attach to a reused HandleTable slot.

HandleTable public API (no Mainspace access to _entries):
- inspect(handle) — immutable view containing object_ref, rights, scope, state and generation.
- acquire(handle, required_rights=0) — returns an operation lease or typed error; checks generation, state and rights atomically.
- close(handle) — denies future acquire; existing leases drain.
- revoke(handle) — force-denies future acquire; existing admitted operations drain unless policy explicitly defines cancellation.
- release(lease) — idempotence is not assumed; double release must be detected or safely rejected.
- snapshot()/all_entries() returns immutable copies, never mutable internal entries.
- check_rights must return false unless state is VALID and the rights mask matches.

## 4. Job destruction and revocation barrier

Job state is explicit: ACTIVE -> DRAINING -> DESTROYED.

Destroy protocol:
1. Atomically mark job DRAINING; reject new Gate calls and handle grants.
2. Revoke all handles owned by the job.
3. Invalidate sticky bindings for each revoked handle generation and the job's connection cookies.
4. Wait for admitted operations to drain, with a bounded deadline.
5. If drain completes, detach handle refs, finalize now-unreferenced objects, release service-owned resources, then remove job metadata.
6. If deadline expires, return BUSY/DEFERRED and keep a tombstone in DRAINING. Never delete objects while operations may still use them.
7. Retry/finalize after the last operation lease releases.
8. Repeated destroy requests are idempotent.

Cross-job references are not revoked merely because one job is destroyed. An object is finalized only when its policy/lifecycle says it is no longer retained and no references remain.

## 5. Gate dispatch and policy

Gate dispatch must become a single enforcement boundary:
1. Validate job exists and is ACTIVE.
2. Resolve handler and method's declared handle argument contract.
3. Acquire a handle operation lease (when required) and validate required rights.
4. Query policy for the operation using trusted context (job, tenant, persona, object type, requested rights, subject).
5. Enforce explicit decision semantics.
6. Invoke handler with a scoped context/lease, not raw unrestricted Mainspace access.
7. Release lease in finally.
8. Update metrics and sticky routing only after outcome is known.

Policy decision mapping:
- ALLOW: proceed.
- DENY: return MS_E_POLICY (or MS_E_RIGHTS only for a pure rights-mask failure).
- ALLOW_ONCE: proceed for this exact operation only; do not persist as a reusable trust grant.
- DEFER: fail closed as MS_E_POLICY until an explicit policy broker/resolution path exists.
- unknown decision strings and policy exceptions: fail closed.
- Unknown policy points must never inherit PolicyModule's generic unknown-point ALLOW behavior. Gate must use an explicit allowlisted policy-point registry.

Required points (initial contract):
- PO_OPEN / PO_OBJECT_CREATE
- PO_HANDLE_GRANT
- PO_HANDLE_USE
- PO_HANDLE_CLOSE
- PO_OBJECT_REVOKE
- PO_MEM_ALLOC / PO_MEM_FREE
- PO_JOB_DESTROY

No policy decision may be derived from untrusted GateCall.persona_tag. Persona identity is supplied by the authenticated server-side job context.

## 6. Rights and service contracts

- Object grants use least privilege; remove ObjectsService's 0xFFFFFFFF grant.
- Gate method metadata declares handle argument index and required rights. Do not infer it by assuming args[0] is always a handle (OPEN/ALLOC have no input handle).
- ObjectService OPEN checks policy, creates scoped object and grants only the declared rights.
- ObjectService LOOKUP acquires a lease and returns only metadata allowed by the method contract.
- ObjectService CLOSE delegates to the lifecycle manager; it does not directly remove objects.
- MemService MAP/READ/WRITE/FREE acquire operation leases and check MAP/READ/WRITE rights before touching slots.
- MemService FREE is an object finalizer request, not immediate slot deletion while other handles or operations exist.
- MemService slot accounting is connected through MemoryAccountingPort; Supervisor injects ResMgrMemoryAccountingPort, which records bytearray allocations in ResMgr regenerable X and releases through reclaim. Standalone MemService without a port reports only its local max_total.
- Service finalizers are registered by object type/service owner and must be idempotent.

## 7. Concurrency contract

Initial safe implementation target:
- Mainspace owns a metadata lock for job/object/index/reference-ledger transitions.
- Each HandleTable protects generation/state/refcount atomically.
- Operation leases hold references but do not hold the global metadata lock during potentially long service work.
- Object finalization is claimed atomically once; callbacks run outside metadata lock with a FINALIZING state, then commit removal or record failure.
- Gate handlers may execute concurrently. No reliance on the GIL for correctness.
- Lock order is fixed: Mainspace metadata -> HandleTable metadata; service locks are not acquired while holding Mainspace metadata lock.
- No user callback or policy query runs while holding the global metadata lock.
- Job destruction uses a condition/event for drain and never busy-waits.

The first implementation may serialize metadata operations more strongly, but must preserve the above observable semantics and include concurrency tests.

## 8. Compatibility and migration

- Do not change Gate IDs, Method IDs, GateCall/GateResult binary layout, existing rights bit values or existing MsError codes.
- New internal typed errors may map to existing MS_E_POLICY / MS_E_BUSY / MS_E_STALE_HANDLE / MS_E_REVOKING.
- Preserve existing public Mainspace method signatures where possible; add explicit scoped variants and deprecate ambiguous global lookup.
- Keep a compatibility adapter for old callers, but it must fail closed when scope is ambiguous.
- Do not move files into new packages until this contract's regression suite passes.
- Do not connect this work to L5 hardware isolation. Mainspace object/handle semantics are an in-process capability model, not a kernel sandbox.

## 9. Implementation batches

- B2.1: HandleTable state correctness and public inspection API; no Mainspace object lifecycle change.
- B2.2: object ownership keys and namespace-aware index; explicit tenant/persona context.
- B2.3: object reference ledger and finalizer ownership.
- B2.4: Gate operation leases and exception-safe release.
- B2.5: job DRAINING/revocation barrier.
- B2.6: policy allowlist and fail-closed decision mapping.
- B2.7: ObjectService/MemService rights and finalization integration.
- B2.8: concurrency, fault injection and compatibility regression.


## B2.10 implementation note — Object Service least privilege

- Existing METHOD_OPEN remains a compatibility entry point and grants only RIGHT_READ.
- METHOD_OPEN_WITH_RIGHTS uses new method ID 3 and args[2] for an explicit requested-rights mask; no existing GateCall/GateResult wire field or method ID was reinterpreted.
- Rights are constrained by ObjectType ceilings; RIGHT_GRANT, RIGHT_ADMIN and RIGHT_PIN are excluded from this API.
- Invalid enum values fail with MS_E_NOTSUP; invalid rights fail with MS_E_RIGHTS before object creation.
- UUID names replace unsynchronized object-table length-derived names.
- This does not constitute kernel isolation or device authorization. GPU_CONTEXT remains a software-only placeholder.
