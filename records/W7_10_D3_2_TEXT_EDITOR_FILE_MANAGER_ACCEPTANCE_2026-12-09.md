# W7.10-D3.2 — Text Editor and File Manager Graph Applications Acceptance

**Date:** 2026-12-09  
**Disposition:** ACCEPTED — both first-party Graph apps registered and callable through the local Demo host  
**Frozen scope:** records/W7_10_D3_2_IMPLEMENTATION_ALLOWLIST_2026-12-09.md

## 1. Implemented

- Added runtime/demo_bundled_apps_v2.py as a new closed static three-app table. Existing runtime/demo_bundled_apps.py and the accepted Engineering Calculator 1.0.0 source manifest remain unchanged, preserving its immutable identity.
- Added examples/demo_file_apps.py with independent first-party Graph application roots/entry nodes, fixed per-app factories, per-instance GraphRuntime and fixed dispatchers.
- Text Editor capabilities: workspace.create/list/read/write only. Operations: start, document.new/open/save/count_words/find_text. UTF-8 text only, 1 MiB cap, bounded paths and bounded find results.
- File Manager capabilities: workspace.create/delete/list/read/rename/write. Operations: start, workspace.list/stat/read/create_file/create_directory/write/rename/delete. Base64 binary read/write is bounded to 1 MiB; no recursive delete, arbitrary host paths or symlink following.
- Added DemoAppWorkspaceView.path(tuple) to create a DemoWorkspacePath bound to the exact workspace reference; app never receives raw DemoWorkspace owner, root path or FD.
- Both apps use the same user workspace owner/reference. Cross-app test creates/saves with Text Editor, reads/renames/deletes with File Manager.
- Expected user input/workspace errors return bounded structured error results and do not mark the app instance FAILED. Capability violations still raise at the facade boundary.
- UI now launches, restores, invokes and stops all three Graph apps. Text Editor has open/new/save/count; File Manager has list/create/rename/delete. Existing direct workspace browser remains a temporary system surface/fallback.

## 2. Corrections during implementation

- Initial negative tests showed GraphApplicationSupervisor treats an uncaught dispatcher exception as an application failure and closes that instance. User mistakes and normal workspace conflicts are now caught at the Text Editor/File Manager dispatcher boundary and returned as structured operation errors; this keeps a healthy app instance alive. Capability violations are not swallowed.
- The production Graph importer inventory was updated to include examples/demo_file_apps.py as a deliberate consumer of runtime.graph.
- Kept calculator bundle source and manifest module unchanged; new static table has a separate module to avoid silently changing calculator 1.0.0 identity.

## 3. Validation

- D3.2 focused tests: 6 passed.
- Combined exact selected tests:
  - tests/test_demo_file_apps.py
  - tests/test_demo_bundled_apps.py
  - tests/test_demo_host.py
  - tests/test_demo_server.py
  - tests/test_demo_workspace.py
  - tests/test_demo_contracts.py
  - tests/test_engineering_calculator.py
  - tests/test_graph_importer_compatibility.py
  - tests/test_supervisor_compat.py
- **100 passed.**
- py_compile on exact changed Python modules — PASS.
- HTML no-inline-handler/no-inline-style and CSP nonce audit — pending final D3.2 verification.
- Node inline JavaScript syntax audit — pending final D3.2 verification.
- git diff --check and relative Markdown links — pending final D3.2 verification.

## 4. Limitations

- App instances are in-process; capability facades are Mainspace API boundaries, not OS sandboxing.
- Text Editor is UTF-8 plain text only; no rich text, binary editor, collaborative editing, or unsaved draft recovery yet.
- File Manager does not recursively delete directories.
- Autosave/checkpoint is not implemented in D3.2; D4 remains mandatory.
- Existing direct workspace browser is still present as a system-level fallback, not counted as the File Manager Graph app.

## 5. Next

**W7.10-D4 — Local Demo Checkpoint Store, Workspace Manifest Binding and Serialized Autosave/Recovery (PROPOSED; exact allowlist to be frozen before implementation).** Implement bounded logical checkpoint publication, previous-generation preservation, restart read-back, workspace identity/revision binding, 30-minute default autosave with validated 10–60-minute interval, immediate important commits and visible status/error. Do not claim power-loss durability, cross-process fencing or W1.11-G2/W2.16 guarantees.
