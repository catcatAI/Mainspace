# W4.11-D2A — Exact Bounded WindowManager Runtime Scope Acceptance

**Date:** 2026-12-06  
**Result:** ACCEPTED — exact software-only scope  
**Next:** W4.11-D2B — bounded in-process WindowManager runtime façade  
**Hardware/platform:** NOT AUTHORIZED

## 1. Review basis

Re-reviewed the accepted W4.11-A contract, G1 model, G2 fake-owner replay, D0 source boundary, D1 `wm-model/2` request/capability/owner-generation schema, and the actual existing Graph, Policy, InputRouter, DisplayBroker and PresentationSupervisor source boundaries.

Added `docs/WINDOW_MANAGER_D2_RUNTIME_SCOPE.md` with the exact implementation and test allowlist, API shape, serialization rules, owner boundary, resource/privacy boundary and acceptance criteria.

## 2. Exact authorization

D2B may modify only:

- New `runtime/window_manager.py`.
- New `tests/test_window_manager_runtime.py`.
- Related documentation, plan, status and acceptance record/index entries.

`runtime/window_manager_model.py` and `runtime/window_manager_replay.py` are read-only dependencies. Any need to change another runtime module, schema, external owner or test allowlist stops D2B and requires a new scope review.

The façade is synchronous, in-process and bounded. A process-local `threading.RLock` protects state commits; no external owner callback is made under the lock. No worker, queue, timer, persistence, IPC, process launch, policy query or hardware/backend call is allowed.

## 3. Owner and data boundary

D2B consumes caller-supplied immutable owner snapshots, capability decisions and owner outcomes. It returns typed requests/projections for the caller to route. It does not instantiate Workspace, DisplayMapping, Capability Policy, FocusPolicy, Shell Composition, Presentation, Graph Registry or App runtime owners. It does not call PolicyModule, Graph Registry/CAS, GraphApplicationSupervisor, InputRouter, DisplayBroker or PresentationSupervisor.

## 4. Acceptance requirements

D2B must cover immutable snapshots, serialized commits, exact request/capability/owner-generation checks, no-mutation failure paths, Workspace/DisplayMapping fencing, separate Focus/Shell/Presentation results, owner-origin App lifecycle events, bounded replay cursors, rollback and cancellation/failure ordering. The only executable tests are explicit pure in-memory tests in `tests/test_window_manager_runtime.py`, plus already accepted G1/G2 regression files.

## 5. Safety

No code or tests were executed for D2A. Static review only. A-grade daily-host protection remains unchanged. No VM/Guest/KVM, kernel, namespace, mount, L5, filesystem-backed tests, host telemetry, GPU/display/audio/input hardware, device node/ioctl, firmware/driver, DMA/VFIO/PCIe passthrough or physical storage operations. No commit/push/reset/history rewrite.
