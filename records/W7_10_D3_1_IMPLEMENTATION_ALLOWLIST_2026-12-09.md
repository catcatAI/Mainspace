# W7.10-D3.1 — Descriptor v2 / Persistent Graph Calculator Implementation Allowlist

**Date:** 2026-12-09  
**Status:** FROZEN — implementation may proceed only within this allowlist

## 1. Goal

Register exactly one first-party Engineering Calculator as an immutable CAS/Graph/Registry app, launch it through GraphApplicationSupervisor, invoke its fixed dispatcher through the local UI, and enforce app workspace capabilities through a per-instance view. This is the first real bundled Graph application; Text Editor and File Manager remain D3.2.

## 2. Exact source/test allowlist

Runtime/app:
- runtime/demo_contracts.py — bump DemoAppDescriptor schema v1→v2 and add entry_node_id.
- runtime/demo_host.py — static bundle definition/build types, persistent CAS/catalog/Registry bootstrap, per-instance DemoAppContext and capability-limited workspace view, start-operation handshake.
- runtime/demo_bundled_apps.py — new static first-party Engineering Calculator bundle definition only.
- examples/engineering_calculator/app.py — factor persistent-CAS graph builder and registered GraphRuntime factory/dispatcher while preserving disposable CLI example behavior.

Presentation:
- ui/index.html — add a fixed Engineering Calculator input/result panel using the existing generic app start/invoke routes. No server route changes.

Tests:
- tests/test_demo_contracts.py
- tests/test_demo_host.py
- tests/test_demo_server.py
- tests/test_engineering_calculator.py
- tests/test_graph_importer_compatibility.py
- tests/test_demo_bundled_apps.py (new)

Documentation:
- docs/LOCAL_DEMO_BUNDLED_APPLICATION_REGISTRATION_AND_CAPABILITY_DESIGN.md
- docs/README.md
- records/README.md
- plans/MAINSPACE_MASTER_EXECUTION_PLAN.md
- PROJECT_STATUS.md
- one dated D3.1 acceptance record.

## 3. Required behavior

- Exact descriptor v2 identity includes entry_node_id.
- Static bundle table only; no dynamic import, uploaded code or third-party packages.
- Persistent CASStore; no TemporaryDirectory deletion from the registered app.
- CASGraphCatalog publication lease remains until ApplicationRegistry has pinned the new Registry snapshot.
- Exact Registry version/catalog/root/entry/plan/artifact identity verified before exposing host READY.
- Per-instance context closes over the existing Graph factory (catalog, plan) signature.
- Workspace facade checks each descriptor capability and exact DemoWorkspaceRef; raw DemoWorkspace/root FD is never passed to the app.
- Calculator starts through a fixed dispatcher operation after GraphApplicationSupervisor marks the instance RUNNING.
- Calculator operations are a closed allowlist with finite numeric input and bounded argument count.
- App close releases GraphRuntime's catalog lease; it never closes/deletes the shared CASStore.
- UI can launch Calculator, run supported formulas and show bounded result/provenance.
- Existing CLI calculator remains usable with its disposable CAS owner.

## 4. Explicit exclusions

- No Text Editor/File Manager Graph apps (D3.2).
- No checkpoint/autosave (D4).
- No GraphApplicationSupervisor or Registry implementation changes.
- No general-purpose app loader, third-party app execution, arbitrary code import/eval, process sandbox, per-app CPU/RAM/PID limits.
- No ThreadingHTTPServer, background app lifecycle thread, cloud, VM, Guest, kernel, driver, device or hardware.
- No broad test suite.

## 5. Exact validation commands

- py_compile: exact changed Runtime/app/UI/test Python files.
- pytest exact:
  tests/test_demo_contracts.py
  tests/test_demo_host.py
  tests/test_demo_server.py
  tests/test_engineering_calculator.py
  tests/test_demo_bundled_apps.py
  tests/test_demo_workspace.py
  tests/test_graph_importer_compatibility.py
  tests/test_supervisor_compat.py
- git diff --check.
- HTML nonce/inline-handler audit and Node --check for the inline script.

No commit/push.
