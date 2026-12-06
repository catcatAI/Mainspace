# W4.11-D3B1 — Workspace Service Pure Software Owner Acceptance

**Date:** 2026-12-06
**Result:** ACCEPTED — IMPLEMENTED / MODEL-TESTED
**Next:** W4.11-D3C1 — DisplayMapping provider pure software owner
**Close/delete:** DEFERRED — separate WindowManager membership-drain gate required

## 1. Delivered

- New runtime/workspace_service.py: canonical bounded in-memory Workspace owner.
- Uses the exact shared WorkspaceRef class from runtime.spatial_contracts.
- WorkspaceRecord separates identity from display label.
- WorkspaceSnapshot is immutable and publishes owner/generation/revision, ordered records and active WorkspaceRef.
- WorkspaceRequestRef uses workspace-model/1 and binds source/target generations, sequence, idempotency key and fingerprint.
- WorkspaceDecision consumes a separate tri-state policy result; only exact ALLOW proceeds.
- WorkspaceSelectionAck is revision-fenced.
- Create/select/reorder are deterministic, bounded and serialized by a process-local RLock.
- Bounded receipts and requester high-water cursors preserve idempotency and replay protection.
- No WindowManager membership, close/delete, Graph catalog, filesystem, persistence or hardware ownership was added.
- Architecture and exact evidence boundary: docs/WORKSPACE_SERVICE_ARCHITECTURE.md.

## 2. Test evidence

Exact selected commands:

- python3 -m pytest -q tests/test_workspace_service.py
- python3 -m pytest -q tests/test_spatial_contracts.py
- python3 -m pytest -q tests/test_window_manager_model.py
- python3 -m pytest -q tests/test_window_manager_replay.py
- python3 -m pytest -q tests/test_window_manager_runtime.py
- python3 -m pytest -q tests/test_spatial_contracts.py tests/test_window_manager_model.py tests/test_window_manager_replay.py tests/test_window_manager_runtime.py tests/test_workspace_service.py

Results:
- Workspace service: **36 passed**.
- Shared spatial contracts: **12 passed**.
- WindowManager G1/D1 model: **71 passed**.
- WindowManager G2 fake-owner replay: **27 passed**.
- WindowManager D2B runtime façade: **29 passed**.
- Combined explicit regression: **175 passed**.

## 3. Static checks

- py_compile for the selected runtime/test files: PASS.
- AST boundary audit for WorkspaceService and its tests: PASS; no file open, subprocess/process launch, sleep, fork/unshare, socket or device API calls.
- git diff --check: PASS.
- Existing WindowManager model/runtime/replay files were read-only in D3B1.
- No broad pytest discovery or filesystem-backed fixtures.

## 4. Evidence boundary

D3B1 is a pure in-memory Python reference owner with a synchronous in-process façade. It does not implement persistence, IPC, cross-process atomicity, a real PolicyModule adapter, WindowManager membership integration, Workspace close/delete, App lifecycle, Shell UI, DisplayMapping, FocusPolicy, compositor, physical display or hardware behavior.

## 5. Safety

Only the D3B1 exact source/test allowlist and documentation/plan/status/index files were changed. No filesystem/L5, process, network, display probe, device, kernel, VM/Guest/KVM, GPU/display/audio/input hardware, firmware/driver or physical storage operations. A-grade daily-host protection preserved. Local Codebuff automation created commit d98fbea for this package. The local branch is 11 commits ahead of origin/master; no push, reset, rebase or history rewrite was performed in this work session.
