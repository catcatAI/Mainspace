# W4.11-D2B — Bounded In-process WindowManager Runtime Acceptance

**Date:** 2026-12-06  
**Result:** ACCEPTED — IMPLEMENTED / MODEL-TESTED within D2A scope  
**Next:** W4.11-D2C — external owner integration readiness and gap review  
**External integration/platform:** NOT IMPLEMENTED / NOT AUTHORIZED

## 1. Delivered

- New `runtime/window_manager.py` with `WindowManagerService`.
- New `tests/test_window_manager_runtime.py` with explicit pure/in-memory acceptance tests.
- The service owns one immutable `WindowManagerState` reference and protects state commits/snapshots with a process-local `threading.RLock`.
- Methods wrap only the accepted pure reducers; rejected/deferred requests do not replace the current state.
- Immutable `WindowProjection` values are returned to the caller for Shell handoff. `WindowProjectionAck`, FocusOutcome and PresentationOutcome are validated as separate owner results against exact owner identity and source revision.
- WorkspaceSelectionRequest and FocusRequest are returned to the caller; the service does not call owner services.
- App lifecycle, prepare/cancel, close acknowledgement, workspace/display snapshots and independent owner-generation updates are explicit owner-origin inputs.

## 2. Test evidence

Exact selected commands:

```bash
python3 -m pytest -q tests/test_window_manager_model.py
python3 -m pytest -q tests/test_window_manager_replay.py
python3 -m pytest -q tests/test_window_manager_runtime.py
python3 -m pytest -q tests/test_window_manager_model.py tests/test_window_manager_replay.py tests/test_window_manager_runtime.py
```

Results:

- G1/D1 model: **71 passed in 0.06s**.
- G2 fake-owner replay: **27 passed in 0.05s**.
- D2B runtime façade: **29 passed in 0.04s**.
- Combined explicit regression: **127 passed in 0.11s**.

Runtime coverage includes immutable snapshot access, RLock reentrant serialization, create/activate/deferred workspace selection/move/visibility/close/restore, App failure and prepare lifecycle, owner snapshot rollback, DisplayMapping generation fencing, independent policy generations, capability revocation, Shell ack and Presentation outcome freshness, WindowManager owner restart and replay-after-receipt-eviction fencing.

## 3. Static and boundary evidence

- `py_compile` for model, replay, runtime and all three explicit test files: PASS.
- AST audit of six source/test files found no file open, subprocess/process launch, sleep, fork/unshare, socket or device API calls.
- `git diff --check`: PASS.
- D2A exact allowlist honored: only new `runtime/window_manager.py`, new `tests/test_window_manager_runtime.py`, and associated docs/plan/status/records/index updates. G1 model and G2 replay files were read-only during D2B.
- No broad pytest discovery or filesystem-backed test fixture.

## 4. Evidence boundary

D2B is a bounded in-process software façade, not a full OS WindowManager. It has no IPC, persistence, external owner clients, Workspace/DisplayMapping/FocusPolicy/Shell implementations, Graph Registry/Supervisor integration, PolicyModule adapter, PresentationSupervisor submission, compositor, physical display, platform, kernel, VM/Guest or hardware evidence. RLock is process-local and does not provide cross-process fencing or OS isolation.

W4.11-D2C must re-audit real owner readiness and produce an explicit integration dependency/acceptance matrix. Do not claim end-to-end desktop behavior until the missing canonical owners and adapters exist and are independently tested.

## 5. Safety

A-grade daily-host protection preserved. No filesystem access, process launch, subprocess, VM/Guest/KVM, kernel, namespace, mount, L5, host telemetry, GPU/display/audio/input hardware, device node/ioctl, firmware/driver, DMA/VFIO/PCIe passthrough or physical storage operation. No commit/push/reset/history rewrite.
