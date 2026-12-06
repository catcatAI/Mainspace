# W4.11-C — WindowManager G2 Fake-owner Deterministic Replay Acceptance

**Date:** 2026-12-06  
**Result:** ACCEPTED — MODEL-TESTED (fake-owner replay only)  
**Next:** W4.11-D0 — runtime scope, typed-schema and capability gate review  
**Runtime:** NOT IMPLEMENTED / NOT RELEASED

## 1. Delivered

- `runtime/window_manager_replay.py` — deterministic fake-owner coordinator around the pure W4.11-B reducers.
- `tests/test_window_manager_replay.py` — explicit G2 replay suite.
- Owner doubles: App runtime/GraphApplicationSupervisor, Workspace service, DisplayMapping provider, Capability Policy, FocusPolicy and PresentationSupervisor. Capability Policy and FocusPolicy use distinct canonical owner identities.
- Bounded deterministic trace records include sequence, owner, action, status, committed state revision and correlation ID.
- Create/move/activate/close replay, workspace selection, App runtime owner events and DisplayMapping/Workspace snapshot refresh.

## 2. G2 evidence

Exact command:

```bash
python3 -m pytest -q tests/test_window_manager_replay.py
```

**27 passed in 0.05s.** The explicit G1+G2 suite was also run:

```bash
python3 -m pytest -q tests/test_window_manager_model.py tests/test_window_manager_replay.py
```

**84 passed in 0.08s** (G1: 57; G2: 27).

Coverage:

- Owner topology uniqueness and exact owner-snapshot matching.
- App/Workspace/DisplayMapping validation before WindowManager mutation.
- Workspace selection acknowledgement before activation retry, FocusPolicy decision, Shell composition acceptance and Presentation outcome.
- Capability denial, stale App/Workspace/DisplayMapping references and policy-generation mismatch fail closed.
- Focus denied/preempted, Shell unavailable and Presentation pending/unavailable are separate outcomes; no false focus/physical-visibility claim.
- Idempotent create/close replay; no duplicate WindowRecord or repeated Presentation submission.
- Close fences late move; display/workspace generation replacement never rebinds by name.
- Invalid Workspace/DisplayMapping/App-runtime owner updates roll back both fake owner and WindowManager snapshots; Shell rejection prevents Presentation submission.
- Bounded trace and identical replay determinism.

## 3. Static and execution boundary

- `python3 -m py_compile runtime/window_manager_model.py runtime/window_manager_replay.py tests/test_window_manager_model.py tests/test_window_manager_replay.py`: PASS.
- AST scan of all four source/test files found no calls to file open, subprocess/process launch, sleep, fork/unshare, socket or device APIs.
- No `tmp_path`/`tmpdir`, filesystem-backed fixtures, host telemetry, wall-clock dependency or broad pytest discovery.
- `git diff --check`: PASS.

## 4. Evidence boundary and remaining work

This is G2 fake-owner **MODEL-TESTED** evidence only. It is not actual cross-service integration, IPC, thread/concurrency safety, persistent transaction recovery, durable replay, real App lifecycle, real FocusPolicy/InputRouter integration, compositor/display output, platform or hardware evidence.

W4.11-D0 must freeze wire/value schemas, capability identifiers and subject/requester binding, owner dependency/acknowledgement ordering, resource budgets, exact runtime source/test allowlist and rollback scope. W4.11-D runtime remains BLOCKED until D0 and a separate exact software-runtime scope review are accepted.

## 5. Safety

A-grade daily-host protection preserved. Only explicitly named pure/in-memory test files were run. No VM/Guest/KVM, kernel, namespace, mount, L5, GPU, DRM/KMS, display, audio, input hardware, device node, ioctl, firmware/driver, DMA/VFIO/PCIe passthrough or physical storage operations. No commit/push/reset/history rewrite.
