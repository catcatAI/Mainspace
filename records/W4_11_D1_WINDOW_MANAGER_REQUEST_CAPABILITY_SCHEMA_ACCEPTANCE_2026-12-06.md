# W4.11-D1 — WindowManager Request, Capability and Owner-generation Schema Acceptance

**Date:** 2026-12-06  
**Result:** ACCEPTED — MODEL-TESTED (pure in-memory schema/reducer only)  
**Next:** W4.11-D2A — exact bounded software-runtime scope review  
**Runtime:** NOT IMPLEMENTED / NOT AUTHORIZED

## 1. Delivered

Updated `runtime/window_manager_model.py` and its explicit tests to implement the D0 schema-hardening requirements:

- `RequestRef` contract `wm-model/2`, with source owner/generation, target owner/generation, idempotency key, fingerprint and positive request sequence.
- `WindowManagerState.window_owner_generation` and monotonic owner-generation update; old target-generation requests are fenced.
- Stable `CapabilityId` enum (`PO_WINDOW_CREATE`, `PO_WINDOW_ACTIVATE`, `PO_WINDOW_MOVE`, `PO_WINDOW_VISIBILITY_SET`, `PO_WINDOW_CLOSE`, `PO_WINDOW_RESTORE`, `PO_WINDOW_QUERY`).
- `CapabilityDecisionKind` tri-state ALLOW/DENY/DEFER.
- Immutable `CapabilityDecision` binds issuer owner/generation, decision ID, exact request ID/fingerprint, requester owner/generation, stable capability ID, exact subject owner/identity/generation, outcome and reason code.
- `RequestCursor` tracks highest committed request sequence per source owner generation. Cursor capacity is bounded by `ModelLimits.max_requesters`; a stale request remains rejected even after its idempotency receipt has aged out of the bounded receipt ring.
- Capability Policy generation and FocusPolicy generation remain separate and independently advanceable.
- Preparation completion/cancellation are owner-origin events, not fake caller-supplied capability booleans; completion validates the exact AppInstanceRef and App runtime owner.

## 2. Test evidence

Exact selected commands:

```bash
python3 -m pytest -q tests/test_window_manager_model.py
python3 -m pytest -q tests/test_window_manager_replay.py
python3 -m pytest -q tests/test_window_manager_model.py tests/test_window_manager_replay.py
```

Results:

- G1/model + D1 schema suite: **71 passed in 0.11s**.
- G2 fake-owner replay regression: **27 passed in 0.05s**.
- Combined explicit regression: **98 passed in 0.08s**.

D1-specific coverage includes typed Presentation outcome validation, exact request ID/fingerprint binding, stable capability ID mismatch, subject generation mismatch, DENY/DEFER fail-closed behavior, source/target owner-generation fencing, request sequence replay after receipt eviction, source-generation replacement, bounded requester cursor admission and owner-origin preparation events.

## 3. Static and execution boundary

- Selected `py_compile` for both model/replay modules and both explicit test files: PASS.
- AST scan found no file open, subprocess/process launch, sleep, fork/unshare, socket or device API calls in the four source/test files.
- `git diff --check`: PASS.
- Only the two explicitly named pure/in-memory test files were executed; no broad test discovery or filesystem-backed fixtures.

## 4. Evidence boundary

D1 is `MODEL-TESTED` schema/reducer evidence only. It does not implement PolicyModule `PO_WINDOW_*` rules, a real Capability Policy service, a FocusPolicy service, Workspace service, DisplayMapping provider, Shell Composition runtime, actual AppInstance lifecycle adapter, IPC/wire serialization, persistence, concurrency/thread safety, compositor/display output or hardware behavior.

W4.11-D2A must re-review the exact software-runtime source/test allowlist and all remaining dependencies before D2B runtime implementation. D2B remains blocked until that separate scope review is accepted.

## 5. Safety

A-grade daily-host protection preserved. No existing PolicyModule/Graph Registry/GraphApplicationSupervisor/InputRouter/DisplayBroker/PresentationSupervisor integration, filesystem access, process launch, VM/Guest/KVM, kernel, namespace, mount, L5, GPU/display/audio/input hardware, device node/ioctl, firmware/driver, DMA/VFIO/PCIe passthrough or physical storage operation. No commit/push/reset/history rewrite.
