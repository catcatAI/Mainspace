# FS-C1 MockFsBackend and FileDescription

**Date:** 2026-12-05  
**Status:** Implemented as a pure in-memory behavioral model; no host filesystem or kernel integration.

## Delivered

- Added `runtime/services/fs_backend.py`.
- Added opaque-per-instance `RootCapability` token checked on every root-scoped operation.
- Added `MockFsBackend` with an in-memory directory/file namespace backed only by Python dictionaries and bytearrays.
- Added `FileDescription` with independent offset, read/write rights, seek, fstat, append-at-current-EOF, and idempotent close.
- Added `DirectoryDescription` as a distinct directory-open-description type.
- Added deterministic typed backend errors: invalid root/path/argument, missing entry, rights, directory-type mismatch, limits, no-space, and closed description.
- Bounded read/write chunks, file size, path bytes/components, directory entries, and directory response estimate.
- Parent directories must exist for create; explicit mkdir supports controlled directory creation.
- No absolute host path is accepted. Parent traversal and absolute paths are rejected.

## Tests

`tests/mainspace/test_fs_backend_memory.py` uses only the in-memory backend. It covers independent OPEN offsets, rights, append behavior, sparse writes, fstat, bounded directory listing, path/root validation, idempotent close/use-after-close, create/truncate rules, and read/write caps.

Focused result: **9 passed**.

Static checks:
- Python compile passed for backend and test module.
- `git diff --check` passed.
- Backend source contains no `os` or `pathlib` import and no host filesystem call.

## Deliberate non-claims

- This is not a secure capability against hostile Python code; the token/object model is an application-level contract.
- This does not prove Linux `openat2`, dirfd, symlink, mount, hard-link, or TOCTOU behavior.
- This does not exercise Mainspace object finalizers or Gate ABI; FsService integration remains FS-C2.
- No real filesystem, kernel, VM, device, or hardware operation was performed.
- The in-memory backend is not yet wired into existing FsService; the path-based compatibility implementation remains unchanged.

## Next

FS-C2 must route FsService operations through an injected backend while preserving Gate method numbers and policy checks. Before doing so, finalize ownership: each Mainspace FILE/DIR object must own exactly one description, and its registered finalizer must close that description once. No Mainspace/ResMgr global lock may be held across backend I/O.
