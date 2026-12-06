# W4.11-D2C — WindowManager External Owner Readiness and Integration Gap Review

**Date:** 2026-12-06  
**Result:** ACCEPTED — STATIC SOURCE AUDIT / INTEGRATION GAP REVIEW  
**Next:** W4.11-D3A0 — shared spatial owner-contract extraction scope review  
**End-to-end integration:** BLOCKED

## 1. Reviewed source and contracts

Re-inspected the current W4.11-A contract, G1/D1 model, G2 fake-owner replay, D2B runtime and D0/D2A scope records. Static source inspection covered:

- `runtime/graph/registry.py`, `runtime/graph/application_supervisor.py`, `runtime/graph/model.py`;
- `runtime/policy.py` and decision-sink boundary;
- `runtime/inputrouting.py`, `runtime/display.py`, `runtime/winedisplay.py`;
- `runtime/presentation.py`, `runtime/presentation_supervisor.py`;
- `runtime/window_manager_model.py`, `runtime/window_manager_replay.py`, `runtime/window_manager.py`;
- master plan W4.11–W4.17 and Spatial owner/focus contracts.

Added `docs/WINDOW_MANAGER_OWNER_INTEGRATION_READINESS.md`.

## 2. Accepted findings

1. D2B WindowManager runtime is implemented as a bounded in-process façade, not a full desktop OS service mesh.
2. Workspace, DisplayMapping provider, FocusPolicy and Shell Composition Coordinator have no canonical runtime implementation in the inspected tree.
3. Graph NodeKind.WORKSPACE and Presentation WindowSpec.workspace_id are value vocabulary, not a Workspace lifecycle/selection owner. L5 filesystem workspace is unrelated.
4. InputRouter and DisplayBroker each expose mutable legacy focus state; neither is the canonical FocusPolicy.
5. PresentationSupervisor is an App-frame/LKG software model with explicit frame time; its SystemShellSurface is a status/recovery surface, not a WindowProjection compositor.
6. PolicyModule has generic policy points and decision sink; unknown PO_WINDOW points must fail closed until explicit rules/adapter exist.
7. GraphApplicationSupervisor is an in-process App lifecycle owner; broad snapshot reads `/proc/self/status` and is not a safe per-instance lookup interface.
8. Shared identity/projection types are currently located in WindowManager-specific modules; neutral spatial contract extraction is needed before several owner services import them.
9. SystemRail/SystemTray remain specified surfaces without corresponding runtime implementations.

## 3. Scheduling decision

W4.11-D2C is accepted as a static readiness review. End-to-end owner integration remains BLOCKED. The next package is W4.11-D3A, a separately scoped neutral spatial-contract extraction. Only after D3A may Workspace, DisplayMapping, Capability Policy, FocusPolicy/Input, Shell Composition and App lifecycle adapters be developed against one shared contract. Actual cross-owner replay is D3H and must not be claimed before those owners exist.

## 4. Evidence boundary and safety

- Static source review only; no pytest, py_compile, runtime invocation or owner integration was performed for D2C.
- No modifications to Graph, Policy, InputRouter, DisplayBroker, PresentationSupervisor, L5, registry or service implementations.
- No filesystem-backed tests, process launch, `/proc` telemetry, VM/Guest/KVM, kernel, namespace, mount, L5, GPU/display/audio/input hardware, device node/ioctl, firmware/driver, DMA/VFIO/PCIe passthrough or physical storage operation.
- A-grade daily-host protection preserved. No commit/push/reset/history rewrite.
