# Mainspace FS Capability Boundary Plan


> **計畫治理：** 本文件是專項技術計畫；全專案排序、依賴裁決與唯一 NEXT 以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。本文件不得自行改變跨子系統執行順序。

**Date:** 2026-12-05  
**Status:** FS-C0 contract plan; FS-C1 pure in-memory backend implemented. No kernel integration or real dirfd/openat2 experiment performed.


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-GOV-001；R-APP-001（條件式：CAS artifact provenance）**。
- **階段對應：** FS-C0–C5：先核對 capability/lock/finalizer 與 host safety；Graph/CAS 僅用於 artifact identity/pinning 整合。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

## 1. Why B2.12 is not the final FS boundary

B2.12 bounds memory and individual operations, but the current service still stores an absolute path in Mainspace object data and reopens that path on each READ/WRITE/STAT-like operation. The global FsService RLock serializes calls only inside one process. It does not pin the target inode, prevent another process from replacing a path component, or establish a stable file description.

Therefore:
- B2.12 is a resource-bounding improvement, not a security boundary.
- Path confinement via Path.resolve() is vulnerable to TOCTOU after resolution.
- Per-file 64 MiB cap is not a total sandbox quota.
- Directory entry cap bounds returned metadata, not total directory size or enumeration time against hostile concurrent mutation.
- No cross-process path lock exists.

## 2. Target object model

Separate three identities:

1. **RootCapability** — an opaque reference to a pinned sandbox root directory. It is created by a trusted host adapter and never represented as a guest-controlled absolute path.
2. **FileDescription** — an open-file-description object owning a stable backend handle, current offset, access mode, append policy and lifecycle state.
3. **DirectoryDescription** — a bounded directory stream/cursor with explicit entry and byte budgets.

Mainspace FILE/DIR objects should store opaque capability references, not absolute host path strings. Guest-visible names are relative logical paths and are resolved only by the trusted backend.

## 3. Backend contract

Define a narrow injected interface before implementing Linux syscalls:

- open(root_cap, relative_path, flags) -> backend_handle
- read(backend_handle, length) -> bytes
- write(backend_handle, data, append) -> count
- seek(backend_handle, offset, whence) -> offset
- fstat(backend_handle) -> bounded metadata
- listdir(directory_handle, max_entries, max_bytes) -> bounded entries
- close(backend_handle) -> None

All calls must return typed errors. No backend method accepts an arbitrary absolute host path.

Implementations:
- MockFsBackend: deterministic in-memory model for daily-host tests; no OS filesystem calls.
- LinuxOpenAt2Backend: future isolated-VM implementation only. Uses a pinned root directory FD and descriptor-relative operations. No real syscall validation on the daily-use host.
- A temporary PathBasedFsBackend may remain only as a compatibility adapter, explicitly marked non-secure and not eligible for Hardware-Safe profile.

## 4. Linux backend policy (future disposable VM only)

- Pin root directory FD once.
- Resolve relative paths beneath that FD.
- Require RESOLVE_BENEATH | RESOLVE_NO_MAGICLINKS | RESOLVE_NO_SYMLINKS; consider RESOLVE_NO_XDEV when the intended filesystem layout permits it.
- Never use AT_FDCWD as the security anchor.
- Open file once and retain the backend handle for the life of FileDescription; READ/WRITE must not reopen by path.
- Close exactly once through Mainspace object finalization; finalizer failure must remain observable/retryable.
- Do not expose raw FDs or root capabilities to guest code.
- Do not grant device nodes, procfs, sysfs, sockets or arbitrary host mounts through this interface.

openat2 resolution flags do not by themselves solve every hard-link or mount-namespace concern. The VM/mount layout and host adapter remain part of the security boundary.

## 5. Quota and accounting contract

Introduce a separate quota owner; do not infer total usage from a path walk on every WRITE.

- max_read_chunk, max_write_chunk, max_file_size, max_directory_entries, max_directory_response_bytes remain operation-level limits.
- sandbox_capacity_bytes is an aggregate quota across files owned by one sandbox.
- Reserve positive file growth before write; commit actual growth after successful write; release unused reservation.
- Overwrite within existing EOF consumes no extra quota.
- Truncate releases accounted bytes only after successful truncation.
- Creation reserves metadata/entry budget before publication.
- Each reservation has a unique ID, owner/sandbox ID, expected version and idempotent release.
- External modifications invalidate accounting assumptions; reconcile only through a bounded, trusted maintenance operation, not an unbounded guest-triggered scan.
- Do not claim exact aggregate quota until all writes are routed through the backend and external mutation is excluded or detected.

## 6. Lifecycle and concurrency

- FileDescription is the unit of offset and append state; two OPEN calls on the same file get independent descriptions.
- Backend handle close is tied to Mainspace object finalization.
- Per-description lock protects offset and operations on one open description.
- Root quota lock protects reservation/commit accounting.
- Do not hold global Mainspace or ResMgr locks while performing potentially blocking backend I/O.
- Define lock order before adding per-description/quota locks.
- Cross-process coordination requires a separate protocol; Python RLock is process-local only.

## 7. Migration sequence

| Batch | Work | Acceptance |
|---|---|---|
| FS-C0 | Freeze backend and object-lifecycle contracts | Interface, error map, ownership table, lock order reviewed |
| FS-C1 | Implement MockFsBackend and FileDescription | Implemented: pure in-memory backend; 9 focused tests passed. No host filesystem calls. |
| FS-C2 | Route FsService through backend interface | No path string reopen in service logic; compatibility adapter isolated |
| FS-C3 | Add quota reservation ledger | Concurrent mock tests for growth, overwrite, truncate, failure rollback and idempotent release |
| FS-C4 | Add LinuxOpenAt2Backend | Static review and mocked syscall tests on daily host only |
| FS-C5 | Validate real kernel behavior in disposable VM | Separate approval, resource caps, disposable image, no passthrough |

Do not begin FS-C5 on the daily-use host. VM integration remains a separate future approval and is not implied by unit-test success.

## 8. Current acceptance boundary

B2.12 can be accepted only as bounded in-process path-based FS:
- READ/WRITE chunks capped at 1 MiB by default.
- Individual file growth capped at 64 MiB by default.
- LISTDIR bounded to 4096 entries and response bytes.
- Path length/components bounded.
- No aggregate sandbox quota, pinned root FD, stable backend file handle or TOCTOU guarantee.

The existing L5 Hardware-Safe Translator remains a distinct security layer; this FS service is not a substitute.


## 9. FS-C1 implementation notes

Implemented in `runtime/services/fs_backend.py` with `RootCapability`, `FileDescription`, `DirectoryDescription`, `DirectoryEntry`, `FsBackendError`, and `MockFsBackend`. The backend uses only in-memory dictionaries/bytearrays. Per-open offsets and rights are independent; append chooses the current in-memory EOF; close is idempotent; path, chunk, file, entry-count, and directory-response budgets are enforced. See `records/FS_C1_MOCK_BACKEND_2026-12-05.md`.

The capability token is a software contract, not a security boundary against hostile Python code. FS-C1 is not connected to `FsService`; FS-C2 remains blocked on explicit finalizer ownership and backend-injection design.
