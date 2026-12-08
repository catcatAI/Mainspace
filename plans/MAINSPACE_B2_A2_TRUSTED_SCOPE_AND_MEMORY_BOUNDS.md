# B2-A2 — Trusted Namespace Ownership and Memory Offset Bounds

**Status:** ACCEPTED — pure in-process ownership and MemService range bounds; see `records/B2_A2_TRUSTED_SCOPE_MEMORY_BOUNDS_2026-12-06.md`  
**Parent:** W1.13-B2-A0 Mainspace/Gate ownership audit  
**Scope:** Pure in-process Mainspace namespace ownership and MemService buffer index validation only.  
**Explicitly excluded:** filesystem, sockets, subprocesses, namespace/mount/Landlock, `tests/l5/`, KVM/VM, devices, hardware, module moves, Gate ABI changes.


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-GOV-001；R-AI-001（條件式：個人／session state ownership）**。
- **階段對應：** A2 namespace/tenant/memory bounds：涉及 AI/user memory 時，檢查 session-key collision 與 multi-user isolation 反例。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

## 1. Findings being closed

1. `_ownership_key()` currently falls back to caller-provided `tenant_id` / `persona_id` when a job has no trusted binding. `_job_can_access()` later prevents that unbound job from receiving a handle, but `create_object()` still publishes an object/name-index entry under a caller-selected tenant/persona namespace. This creates an object-namespace squatting / orphan-publication path and makes `find_object()` caller-assertable for unbound jobs.
2. MemService `WRITE` accepts negative offsets, and `READ` accepts negative offsets / malformed range values. Python bytearray slicing then applies negative-index semantics rather than the intended unsigned bounded-offset contract.

## 2. Required implementation

### A. Trusted namespace binding

- For `PER_TENANT`, require an existing job with non-empty trusted `job_context[job_id].tenant_id`.
- For `PERSONA_PRIVATE`, require an existing job with non-empty trusted `job_context[job_id].persona_id`.
- A caller-supplied tenant/persona argument may be omitted; if present, it must exactly match the trusted job binding.
- Never use a caller-supplied identity as fallback when trusted job metadata is absent.
- `find_object()` uses the same ownership resolver and returns `None` for unbound jobs.
- Preserve immutable job metadata and trusted cross-job same-tenant/same-persona sharing semantics.
- No Gate ABI or public method signature changes.

### B. Memory range validation

- For READ and WRITE, offset must be an `int` but not `bool`, and must be non-negative.
- READ max_len must be an `int` but not `bool`, and must be non-negative. Preserve `0 => existing default 65536` behavior.
- WRITE must enforce `offset <= len(buf)` and `len(data) <= len(buf) - offset`; invalid/out-of-range requests return existing `MS_E_NOSPACE` without changing bytes, buffer length, or accounting.
- READ uses validated non-negative offset and bounded end calculation; offsets beyond end return an empty payload.
- Preserve Gate IDs, method IDs, rights bits, MsError numeric ABI and accounting lifecycle.

## 3. Tests

Add pure/in-memory regression cases for:
- unbound tenant job cannot create or find PER_TENANT objects by supplying a tenant label;
- trusted tenant job still rejects mismatched tenant argument and can share with another job bound to the same tenant;
- unbound persona job cannot create/find PERSONA_PRIVATE objects by supplying a persona label;
- trusted persona job can access its private scope and other persona cannot;
- WRITE rejects negative, bool and non-integer offsets, and end-past-bound; slot bytes, slot length and `used` remain unchanged;
- WRITE accepts zero offset and exact end boundary for zero-length payload;
- READ rejects negative, bool and non-integer offsets/max_len; valid zero max_len preserves default; offset beyond end returns empty payload.

Run only the exact pure/in-memory Mainspace and MemService test nodes. No broad pytest discovery and no filesystem tests.

## 4. Acceptance

- Targeted tests pass.
- Existing Mainspace ownership, handle/refcount/drain, policy Gate, MemService accounting, ABI golden and memory-backend regression pass.
- `py_compile` and `git diff --check` pass.
- No change to Gate ABI, service IDs, rights, object lifecycle ordering, finalizer behavior or filesystem/kernel code.
- Report test count and scope exactly; this does not validate OS memory safety, kernel isolation or hardware behavior.
