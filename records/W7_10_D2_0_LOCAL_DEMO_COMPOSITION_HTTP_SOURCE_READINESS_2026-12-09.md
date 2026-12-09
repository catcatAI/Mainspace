# W7.10-D2.0 — Local Demo Composition Root / HTTP Adapter Source Readiness Review

**Date:** 2026-12-09  
**Disposition:** ACCEPTED — source/API review and integration design; D2 implementation NOT STARTED  
**Design:** docs/LOCAL_DEMO_COMPOSITION_ROOT_AND_HTTP_ADAPTER_DESIGN.md

## 1. Sources inspected

- runtime/supervisor.py: Supervisor.__init__, start, stop, restart, status, doctor.
- runtime/cli.py: _restore_state and existing demo command.
- runtime/cas.py: CASStore construction, blob publication, root pin/lease, write transaction.
- runtime/graph/catalog.py: CASGraphCatalog.publish/open/resolve/lease lifecycle.
- runtime/graph/registry.py: register_version/get/list/resolve/activate_version/rollback.
- runtime/graph/application_supervisor.py: start_registered/start/invoke/stop/close_all.
- runtime/demo_contracts.py and runtime/demo_workspace.py.
- ui/server.py, ui/index.html, ui/README.md.
- runtime/window_manager.py, workspace_service.py, focus_policy.py, accessibility_tree_owner.py, presentation_supervisor.py, software_compositor.py, shell_composition.py.
- tests/test_supervisor_compat.py and tests/test_supervisor.py.
- docs/LOCAL_DEMO_APPLICATION_AND_WORKSPACE_CONTRACT.md and accepted W4.11–W4.14 evidence.

## 2. Confirmed findings

### D2-G01 — current UI does not own a persistent runtime instance
Every request creates a new Supervisor and calls _restore_state(). That restores state/session markers and re-registers in-memory services/jobs but does not restore the same Mainspace object. A later request is therefore not using the object that handled the prior request. No persistent GraphApplicationSupervisor or app instances exist in UI.

### D2-G02 — runtime shutdown does not own Graph apps
Runtime Supervisor.stop() drains Mainspace/WireHost and releases the runtime lock after a clean drain, but it does not close GraphApplicationSupervisor. Composition root must close apps before stopping Runtime Supervisor.

### D2-G03 — CAS/Registry bootstrap has a defined pin handoff
CASGraphCatalog.publish() returns a temporary publication lease; ApplicationRegistry.register_version() acquires the catalog root lease and publishes a pinned Registry snapshot. Composition root must close the publication lease only after successful Registry pin publication. Registry.resolve() verifies plan_hash.

### D2-G04 — Graph supervisor still requires serialized first-Demo use
A3.12.36 concurrent lifecycle races remain. Use one single-threaded HTTPServer and a single command dispatcher; do not use ThreadingHTTPServer or background lifecycle threads. This is a temporary first-Demo constraint, not a general Graph lifecycle repair.

### D2-G05 — W4 owner models are not assembled into current UI
WindowManager/Workspace/Focus/Accessibility/Presentation APIs exist, but no production composition root wires them to ui/server.py. The browser is a temporary presentation/input adapter. No native Shell/window/focus/input/audio/accessibility integration claim.

### D2-G06 — HTTP security and request bounds absent
Current handler has no Host/Origin/CSRF validation, no POST body cap or exact schema validation, and no app/workspace routes. It uses ThreadingHTTPServer.

## 3. Design decisions

- One long-lived MainspaceDemoHost per server process.
- One Runtime Supervisor, one GraphApplicationSupervisor, one CASStore, one ApplicationRegistry, static factory table and DemoWorkspace owner(s).
- Composition root only wires owners; Registry owns app version identity, GraphApplicationSupervisor owns app lifecycle, DemoWorkspace owns files.
- Startup verifies runtime readiness, CAS/Registry, workspace, descriptors and static factories before exposing host readiness.
- Shutdown closes HTTP admission, finishes current bounded request, closes app instances, closes workspace/catalog transient leases, then drains Runtime Supervisor.
- Single-threaded localhost HTTPServer, exact loopback bind, Host/Origin/CSRF/body limits, exact routes and escaped data.
- First visible browser UI does not claim W4 production owner integration.
- CAS/Registry descriptors bind exact app/version/catalog/root/plan/artifact; code execution still comes only from pre-imported first-party factory keys.

## 4. Exact next implementation allowlist

D2.1:
- runtime/demo_host.py (new)
- tests/test_demo_host.py (new)

D2.2 later:
- ui/server.py
- ui/index.html
- tests/test_demo_server.py (new)
- ui/README.md

No Runtime Supervisor, GraphApplicationSupervisor, FsService or W4 owner modification in D2.1/D2.2 unless a separate source-backed blocker is recorded and scoped.

## 5. Validation and scope

Documentation/static review only. No D2 Runtime/UI implementation, tests, py_compile, server launch, network listener, cloud, VM, Guest, kernel, device or hardware operation. No commit/push.

## 6. Next

**W7.10-D2.1 — MainspaceDemoHost Composition Root Implementation (PROPOSED; exact two-file Runtime/test allowlist).** Implement one process-lifetime owner for Runtime Supervisor, GraphApplicationSupervisor, CAS/Registry and DemoWorkspace with deterministic startup unwind and reverse-order shutdown. Use injected fake app/runtime dependencies in focused tests. No HTTP server, no actual bundled app code and no W4 owner changes.
