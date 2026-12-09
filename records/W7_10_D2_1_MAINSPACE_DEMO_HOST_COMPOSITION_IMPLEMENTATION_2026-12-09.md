# W7.10-D2.1 — MainspaceDemoHost Composition Root Acceptance

**Date:** 2026-12-09  
**Disposition:** ACCEPTED — injected, single-thread-affine composition root; no HTTP server or real app bundle  
**Files:** runtime/demo_host.py; tests/test_demo_host.py

## 1. Implemented

- MainspaceDemoHost with explicit NEW/STARTING/READY/STOPPING/STOPPED/FAILED states.
- One process-lifetime Runtime Supervisor, GraphApplicationSupervisor, CASStore, ApplicationRegistry and DemoWorkspace.
- Dedicated path layout under a private host root: runtime, application-store/Registry pointer and workspace are separate.
- Host root is created/verified by walking from filesystem root with O_DIRECTORY/O_NOFOLLOW; final root must be current-user-owned and private.
- Fixed, immutable DemoFactoryKey → BundledFactoryBinding table; descriptor identity must match the static artifact digest.
- Optional immutable descriptor table; startup verifies Registry catalog hash/root node/plan hash and closes the temporary opened catalog object after verification.
- Launch uses exact Registry version and GraphApplicationSupervisor.start_registered(); invoke/stop are routed through the Graph owner.
- Runtime status is projected without exposing absolute host paths.
- Host command API is thread-affine to the thread that starts it. This enforces the first-Demo serialized lifecycle constraint without holding a composition lock across app callbacks.
- Startup failure unwinds created owners in reverse order; shutdown closes Graph apps, then DemoWorkspace, then drains Runtime Supervisor.
- Shutdown failures are sticky and cannot become a false clean result on a repeated close.
- Runtime startup exceptions that leave the underlying Supervisor in a non-stoppable BOOTING state are reported as incomplete cleanup; the host does not access private lock internals or unlink a runtime lock.

## 2. Explicit limitations

- No actual bundled application descriptors/factories are registered in this slice.
- No HTTP server/UI integration.
- No per-app OS process, CPU/RAM/PID isolation or hostile-code sandbox.
- GraphApplicationSupervisor concurrent lifecycle races remain; host thread affinity is a first-Demo serialization constraint, not a Graph lifecycle fix.
- App capability enforcement at invocation/workspace facade level is a D3 integration gate.
- CAS publication/Registry pin handoff is verified when descriptors are supplied; actual app graph publication and registration are D3 work.
- CASStore/Registry have no close API; host does not invent one.
- Runtime Supervisor startup exception in BOOTING has no public abort API; the host reports it and does not manually release/unlink its lock.

## 3. Test feedback and corrections

The first focused run exposed an inconsistent fake-runtime test fixture: it reported start failure while its state remained READY. The fixture now models OFFLINE on lock/start rejection. Further hardening added:
- owner-thread affinity enforcement;
- explicit cleanup attempt only when Runtime Supervisor is in a public stoppable state;
- sticky startup/shutdown failure reporting to prevent repeated close from reporting false success.

## 4. Validation

- python3 -m py_compile runtime/demo_host.py — PASS.
- pytest -q tests/test_demo_host.py tests/test_demo_contracts.py tests/test_demo_workspace.py — **52 passed**.
- git diff --check — PASS.
- No existing Runtime Supervisor, GraphApplicationSupervisor, FsService, UI or W4 owner changed.
- No HTTP listener/server launch, real runtime start, cloud, VM, Guest, kernel, driver, device, hardware, stress or benchmark operation.

## 5. Next

**W7.10-D2.2 — Secure Single-Threaded Localhost HTTP Adapter Implementation (PROPOSED; exact UI/test allowlist).** Modify ui/server.py, ui/index.html, ui/README.md and add tests/test_demo_server.py. Use one MainspaceDemoHost instance for the entire server lifetime; enforce exact 127.0.0.1 bind, Host/Origin/CSRF/content-type/content-length/JSON schema limits, fixed routes and escaped output. No Graph/Runtime Supervisor/FsService/W4 owner changes.
