# W7.10-D2.2 — Secure Single-Threaded Localhost HTTP Adapter Acceptance

**Date:** 2026-12-09  
**Disposition:** ACCEPTED — temporary browser presentation adapter; no production Shell claim  
**Files:** ui/server.py, ui/index.html, ui/README.md, tests/test_demo_server.py  
**Compatibility prerequisite:** records/W7_10_D2_2_0_GRAPH_PRODUCTION_IMPORTER_INVENTORY_RECONCILIATION_2026-12-09.md

## 1. Implemented

- Replaced per-request Runtime Supervisor reconstruction with one injected MainspaceDemoHost for the entire server process.
- Replaced ThreadingHTTPServer with a single-threaded HTTPServer loop. Runtime/app lifecycle requests execute on the same owner thread that started the host.
- Exact 127.0.0.1 bind only; non-loopback binds rejected.
- Exact Host validation and same-origin Origin validation for every mutation.
- Per-server random CSRF token from a same-origin session endpoint; required custom header for POST.
- JSON-only POST, exact Content-Length required, request cap 2 MiB, no Transfer-Encoding, duplicate JSON keys rejected, top-level object required, exact per-route field allowlists.
- Reject absolute-form request targets and query parameters.
- Fixed routes for status, apps, workspace, diagnostics, app launch/invoke/stop, and explicit shutdown request.
- Workspace operations use component arrays and DemoWorkspacePath; no host path or arbitrary path route.
- Static HTML with per-response CSP nonce; restrictive CSP, no inline event handlers, no style attributes, no CORS, no shell/dynamic import/upload-and-run endpoints.
- HTML renders user/file/app values through textContent; application/runtime errors are reduced to typed public error codes.
- Workspace UI supports nested list/navigation, create file/folder, UTF-8 text open/edit/save, rename and delete. Recursive directory deletion is not exposed.
- Shutdown request only marks the server loop to exit; main thread closes Graph apps, Workspace, then Runtime Supervisor through MainspaceDemoHost.

## 2. Product limitations

- Bundled app catalog is still empty; actual calculator/editor/file-manager Graph app registration is D3.
- Current editor is a basic UTF-8 workspace text surface, not the completed standalone Text Editor app.
- Browser UI is a temporary presentation/input adapter, not the production Mainspace Shell, Window Manager, Focus, Input, Accessibility or Audio integration.
- No autosave/checkpoint publication yet; D4 is still required.
- No hostile third-party app sandbox or per-app OS CPU/RAM/PID isolation.
- No real server process or Runtime Supervisor was started during this implementation phase.

## 3. Importer inventory reconciliation

The first test run found the expected production importer inventory mismatch. D2.2.0 separately updated tests/test_graph_importer_compatibility.py to add runtime/demo_host.py and remove obsolete ui/server.py direct Runtime/CLI imports. The compatibility gate now passes without weakening its inventory check.

## 4. Validation

- py_compile: all changed Demo Runtime, UI and selected test files — PASS.
- Exact selected tests:
  - tests/test_demo_server.py
  - tests/test_demo_host.py
  - tests/test_demo_contracts.py
  - tests/test_demo_workspace.py
  - tests/test_supervisor_compat.py
  - tests/test_graph_importer_compatibility.py
  - **77 passed**.
- HTMLParser audit: no inline event handlers or style attributes; script/style blocks carry nonce placeholders — PASS.
- Node JavaScript syntax check — PASS.
- git diff --check — PASS.
- New relevant Markdown relative links — 0 broken.
- Master Plan and PROJECT_STATUS sole NEXT counts — 1 each.

Tests used only ephemeral loopback test servers and fake hosts; no persistent listener or real Mainspace runtime was started. No cloud, VM, Guest, kernel, driver, device, hardware, stress or benchmark operation. No commit/push.

## 5. Next

**W7.10-D3.0 — First-Party Bundled Application Registration / Graph Adapter Source Readiness Review (PROPOSED; documentation-only/static).** Review the existing Engineering Calculator Graph fixture, Graph catalog/Registry/CAS contracts, app factory/dispatcher API, and the accepted Demo descriptor/capability/workspace contracts. Freeze the exact registration, capability enforcement, app workspace namespace and UI invocation contracts for the first three bundled apps. No arbitrary loader or third-party code execution.
