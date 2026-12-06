# W4.11-B — WindowManager G1 Pure In-Memory Model Acceptance

**Date:** 2026-12-06  
**Result:** ACCEPTED — MODEL-TESTED (pure in-memory reference only)  
**Next:** W4.11-C — G2 mock-owner deterministic replay  
**Runtime:** NOT IMPLEMENTED / NOT RELEASED

## 1. Delivered

- `runtime/window_manager_model.py` — immutable value types and deterministic reducers for WindowRef, AppInstanceRef, WorkspaceRef, DisplayMappingRef, logical geometry, request/capability decisions, WindowRecord, orthogonal lifecycle/visibility/App-runtime state, restore hints, focus requests, bounded receipts and owner snapshots.
- `tests/test_window_manager_model.py` — explicit pure in-memory G1 test file.

The model implements create/prepare/complete/cancel, activate with separate FocusRequest, cross-workspace activation deferral, visibility, move, begin/complete close, WindowManager-owned failure, App runtime owner events, Workspace/DisplayMapping snapshots, policy-generation fencing, restore-hint validation, idempotency and bounded capacity.

## 2. G1 test result

Exact command:

```bash
python3 -m pytest -q tests/test_window_manager_model.py
```

**57 passed in 0.09s** (55 test functions; one three-case parameterized geometry test).

Coverage includes:

- 15 WM invariants and the 20 deterministic scenarios defined by W4.11-A;
- stable owner/id/generation and stale reference rejection;
- separate window lifecycle, presentation visibility, App runtime state, workspace selection and keyboard-focus request;
- DisplayMapping generation replacement and geometry re-resolution;
- FocusPolicy denied/preempted/stale outcomes, separate from WindowManager active-window state, with independent policy generation and exact source-revision fencing;
- Presentation pending/unavailable outcomes and exact presentation-owner/revision validation;
- modal/capability denial and independent capability-policy and FocusPolicy generation fencing;
- idempotency conflict/replay, bounded receipts and capacity backpressure;
- close/prepare cancellation races, restore safety, policy-revocation fencing and App/window failure isolation;
- display removal, workspace generation replacement, bounded geometry/identity/snapshots and explicit absence of OS z-order/focus authority.

## 3. Test-boundary audit

- Only `tests/test_window_manager_model.py` was executed; no broad test discovery.
- Static scan found no `tmp_path`/`tmpdir`, file open/path operations, subprocess, process creation, `/proc`, `/dev`, wall-clock sleep or hardware/device calls in the model/test file.
- `python3 -m py_compile runtime/window_manager_model.py tests/test_window_manager_model.py`: PASS.
- Model imports only standard-library dataclasses/enums/math/typing; test imports pytest and the model.
- No `py_compile`, runtime host service, user data, VM/Guest, kernel, namespace, mount, L5, GPU/display/audio/input hardware or device operations.
- `git diff --check`: PASS.

## 4. Evidence boundary

This is G1 `MODEL-TESTED` evidence for the pure in-memory reference reducer, FocusPolicy decision projection and Presentation outcome validation only. It does not prove WindowManager runtime behavior, concurrency/thread safety, G2 multi-owner integration, persistence/crash recovery, actual FocusPolicy/InputRouter integration, scheduler/resource enforcement, accessibility conformance, compositor/display output or platform/hardware behavior.

W4.11-C G2 mock-owner replay is the next required step. W4.11-D runtime remains gated until G2 passes, typed schemas/capability IDs and owner dependencies are reviewed, and a separate exact software-runtime scope review is accepted.

## 5. Safety

A-grade daily-host protection preserved. No commit/push/reset/history rewrite.
