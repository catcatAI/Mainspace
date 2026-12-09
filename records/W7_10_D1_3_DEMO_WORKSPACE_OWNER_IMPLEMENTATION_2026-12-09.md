# W7.10-D1.3 — Dedicated DemoWorkspace Owner Acceptance

**Date:** 2026-12-09  
**Disposition:** ACCEPTED — bounded local workspace owner; same-user safety boundary only  
**Files:** runtime/demo_workspace.py; tests/test_demo_workspace.py

## 1. Implemented

- Retained root directory file descriptor; absolute root path is walked component-by-component from filesystem root with O_DIRECTORY + O_NOFOLLOW.
- Root must be a real directory owned by current user and private (no group/world permissions); new root is created mode 0700.
- Every app path is a DemoWorkspacePath bound to the exact DemoWorkspaceRef; no host absolute path is exposed by the public API.
- Parent traversal uses descriptor-relative open with O_DIRECTORY/O_NOFOLLOW; final file reads use O_NOFOLLOW and O_NONBLOCK, then fstat regular-file validation.
- Bounded list/stat/read/create-file/create-directory/atomic-write/rename/delete operations.
- Symlinks and special files are never followed; listings label them UNSUPPORTED.
- Atomic file replacement uses unique same-directory temporary file, bounded write, file fsync, descriptor-relative replace and parent-directory fsync.
- Directory mutations fsync parent directory; post-mutation sync failures raise DemoWorkspaceCommitUncertainError rather than claiming rollback.
- Rename does not replace an existing target through the owner API; recursive directory deletion is disabled.
- Root cannot be renamed/deleted; cross-workspace references fail closed; close is idempotent.

## 2. Explicit limits and security boundary

Defaults are Demo-local conservative caps: read/write 1 MiB, file 16 MiB, directory entries 1024. They are not measured OS-wide profiles.

This owner protects against bundled-app path mistakes and traversal. It is **not** a security boundary against a malicious process running under the same OS user. Hostile app isolation remains out of scope.

## 3. Test-driven corrections

The initial focused run exposed:
- opening a FIFO without O_NONBLOCK could hang before fstat; final reads now use O_NONBLOCK and verify regular-file type;
- O_NOFOLLOW + O_DIRECTORY may report ENOTDIR rather than ELOOP for a symlinked intermediate component; the owner now lstat-checks that component relative to its parent FD and reports a typed unsupported-entry error;
- a test attempted to write beyond its configured write cap; the fixture was corrected to distinguish write and read caps.

The corrected exact suite passes.

## 4. Validation

- python3 -m py_compile runtime/demo_contracts.py runtime/demo_workspace.py — PASS.
- pytest -q tests/test_demo_contracts.py tests/test_demo_workspace.py — **36 passed**.
- AST import audit: only standard-library modules plus runtime.demo_contracts.
- git diff --check — PASS.
- No existing FsService, UI, Graph Supervisor, journal, host configuration or cloud files changed.
- No Guest/VM, kernel, driver, device, hardware, stress or benchmark operation.

## 5. Next

**W7.10-D2.0 — Local Demo Composition Root / Localhost Presentation Adapter Source Readiness Review (PROPOSED; documentation-only/static).** Inspect Graph Registry/CAS construction, GraphApplicationSupervisor lifecycle constraints, runtime Supervisor startup/shutdown, existing UI request handling and W4 owner adapter APIs. Freeze the minimal composition root, serialized command flow, static app catalog integration and bounded HTTP security/test allowlist before changing UI or Graph owners.
