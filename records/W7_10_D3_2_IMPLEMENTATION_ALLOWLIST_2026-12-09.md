# W7.10-D3.2 — Text Editor and File Manager Implementation Allowlist

**Date:** 2026-12-09  
**Status:** FROZEN BEFORE IMPLEMENTATION  
**Parent:** records/W7_10_D3_1_PERSISTENT_GRAPH_CALCULATOR_BUNDLE_ACCEPTANCE_2026-12-09.md

## Goal
Register two additional first-party applications through the existing static Demo bundle → CASGraphCatalog → ApplicationRegistry → GraphApplicationSupervisor path. Both use the one existing user DemoWorkspace. No new workspace owner, registry, CAS, dynamic loader or app process.

## Exact allowlist
- runtime/demo_host.py — add a safe public path-construction method to the capability facade only if needed; no lifecycle/Registry semantics change.
- examples/demo_file_apps.py — new fixed Graph builders, app factories, immutable app state, and dispatchers for Text Editor and File Manager.
- runtime/demo_bundled_apps_v2.py — new static table combining the unchanged calculator bundle with the two new bundles. Keep runtime/demo_bundled_apps.py unchanged so the accepted calculator 1.0.0 artifact identity remains stable.
- ui/server.py — use the three-app static table; prefer existing /api/apps/invoke route.
- ui/index.html — add Text Editor and File Manager panels and app invoke/stop wiring.
- tests/test_demo_file_apps.py — Graph, CRUD, cross-app visibility, denied capability, input-bound, immutable version tests.
- docs/LOCAL_DEMO_BUNDLED_APPLICATION_REGISTRATION_AND_CAPABILITY_DESIGN.md
- docs/README.md
- records/README.md
- plans/MAINSPACE_MASTER_EXECUTION_PLAN.md
- PROJECT_STATUS.md
- one dated D3.2 acceptance record.

## App contract
- Text Editor org.mainspace.text-editor v1.0.0; factory key TEXT_EDITOR_V1; capabilities exactly sorted unique workspace.create, workspace.list, workspace.read, workspace.write. Operations: start, document.new, document.open, document.save, document.count_words, document.find_text. UTF-8 only; no binary/rich text/collaboration.
- File Manager org.mainspace.file-manager v1.0.0; factory key FILE_MANAGER_V1; capabilities exactly sorted unique workspace.create, workspace.delete, workspace.list, workspace.read, workspace.rename, workspace.write. Operations: start, workspace.list, workspace.stat, workspace.read, workspace.create_file, workspace.create_directory, workspace.write, workspace.rename, workspace.delete. No recursive delete, symlink following, arbitrary host paths or cross-workspace moves.
- Both share the exact same workspace reference. A file saved by Text Editor must be readable/renamable by File Manager and vice versa.
- App code receives only DemoAppContext and DemoAppWorkspaceView. Add a typed path(components) facade method; no raw DemoWorkspace/root/FD/path exposure.
- Fixed dispatcher operation allowlists only; exact payload fields, bounded UTF-8 text and paths, no dynamic attribute dispatch.
- Graph root content_hash and metadata bind deterministic artifact manifest digest; manifest source files are the new app module and new static bundle table. Do not modify calculator bundle source manifest.
- GraphRuntime is per-instance and closed on factory failure/app close; shared CAS remains owned by host.

## Validation
- Exact py_compile changed Python files.
- Exact tests: D3.1 app/host/contract/server/workspace tests plus new D3.2 tests; no broad pytest.
- Test cross-app shared workspace, exact capability denial for every ungranted operation, invalid UTF-8/oversize/path rejection, no recursive delete, and app stop/host restart persistence.
- git diff --check; HTML no inline handlers/style attributes and CSP nonce audit; Node --check if installed; Markdown relative links; one NEXT in Master Plan and PROJECT_STATUS.
- No cloud, AWS, VM, kernel, hardware, real devices, commit or push.
