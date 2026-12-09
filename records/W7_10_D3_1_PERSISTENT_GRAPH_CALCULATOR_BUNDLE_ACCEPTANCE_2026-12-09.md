# W7.10-D3.1 — Descriptor v2 / Persistent Graph Calculator Bundle Acceptance

**Date:** 2026-12-09  
**Disposition:** ACCEPTED — one first-party Graph app registered and executable through local Demo host  
**Frozen scope:** records/W7_10_D3_1_IMPLEMENTATION_ALLOWLIST_2026-12-09.md

## 1. Implemented

### Descriptor and static bundle
- DemoAppDescriptor schema is now mainspace.demo-app/2 and includes explicit entry_node_id.
- New DemoAppGraphBuild and DemoAppBundleDefinition separate static build/factory definitions from resolved immutable descriptors.
- New runtime/demo_bundled_apps.py contains one static first-party Engineering Calculator bundle. No descriptor-supplied import path or dynamic loader.
- Startup builds graph artifacts in the host-owned persistent CASStore, publishes CASGraphCatalog, registers exact app/version in ApplicationRegistry, verifies catalog/root/entry/interface/plan/artifact identities, then closes the temporary catalog publication lease.
- Graph root content_hash binds the canonical source artifact manifest digest. The manifest covers app.py, modules.py and the static bundle module. A code change under the same app version changes catalog identity and Registry rejects silent version replacement.
- Registry pins the catalog root; CAS GC recursively retains the manifest and formula artifacts. Each running GraphRuntime acquires its own catalog root lease.

### Factory/context/capability
- Host closes a per-instance immutable DemoAppContext over the existing Graph factory(catalog, plan) signature.
- DemoAppWorkspaceView exposes only exact-reference workspace methods whose matching capability is present; it never exposes raw DemoWorkspace owner, absolute root or directory FD.
- Calculator has no workspace capabilities.
- Host invokes fixed dispatcher operation "start" after GraphApplicationSupervisor marks the instance RUNNING.
- GraphApplicationSupervisor and Registry implementation files remain unchanged.

### Engineering Calculator
- Existing CLI builder still uses a disposable TemporaryDirectory CAS and retains its original cleanup behavior.
- New build_calculator_graph() accepts a caller-owned persistent CAS and does not own/delete it.
- Registered factory creates a fresh GraphRuntime from exact Registry plan and binds pre-imported formula functions through hash-verified CAS lazy loaders.
- App close releases its GraphRuntime lease and never deletes shared CAS.
- Dispatcher exposes only fixed calculate/start operations and a closed formula table; validates exact fields, argument count, finite numbers, bounded unit strings and finite result.
- Provenance response includes formula node ID/version/content hash and active plan hash.

### UI
- ui/server.py supplies the static bundle table to MainspaceDemoHost at startup.
- ui/index.html displays the registered calculator, supports formula invocation, displays result/provenance, restores an existing running instance from host status and provides explicit stop.
- Existing workspace browser/text surface remains; it is not yet the standalone Graph Text Editor.

## 2. Test feedback and corrections

- First bundle startup test found that ExecutionPlan node metadata is represented as an immutable tuple of pairs, not a dict. Host and calculator factory now read it through dict(metadata), preserving the immutable plan representation.
- Source artifact identity was strengthened after review: descriptor artifact_digest alone was not sufficient if it did not affect catalog identity. The canonical manifest is now stored as a CAS blob and bound as the application root node content_hash/metadata, making same-version code changes conflict in ApplicationRegistry.
- Invalid dispatcher input causes GraphApplicationSupervisor to mark that app instance FAILED and close it; tests use a fresh instance for each negative case rather than assuming a failed instance remains invokable.

## 3. Validation

Exact selected tests:
- tests/test_demo_contracts.py
- tests/test_demo_host.py
- tests/test_demo_server.py
- tests/test_engineering_calculator.py
- tests/test_demo_bundled_apps.py
- tests/test_demo_workspace.py
- tests/test_graph_importer_compatibility.py
- tests/test_supervisor_compat.py

**94 passed.**

Additional checks:
- py_compile on exact changed Python Runtime/app/UI/test files — PASS.
- HTMLParser audit: no inline event handlers or style attributes; nonce-bound style/script blocks — PASS.
- Node --check for the inline UI script — PASS.
- git diff --check — PASS.
- New relevant relative Markdown links — 0 broken.
- Master Plan and PROJECT_STATUS each have exactly one NEXT.
- W1.13-B1 production importer inventory updated explicitly for runtime.demo_host.py's new CASGraphCatalog import.

Integration tests used a fake Runtime Supervisor but real CASStore, ApplicationRegistry, GraphApplicationSupervisor, GraphRuntime and DemoWorkspace. No real Mainspace Runtime Supervisor or persistent HTTP server was launched.

## 4. Limitations

- Only Engineering Calculator is a registered first-party app.
- Text Editor and File Manager Graph apps remain D3.2.
- Current browser workspace text surface is not the standalone Text Editor app.
- No checkpoint/autosave yet; D4 remains required.
- Apps are in-process and share the current OS user's privileges. Capability view is a Mainspace API boundary, not a hostile-code OS sandbox.
- No per-app CPU/RAM/PID quotas or third-party app loading.
- No cloud/E0 VM/Guest/kernel/driver/device/hardware operation.

## 5. Next

**W7.10-D3.2 — First-Party Text Editor and File Manager Graph Applications (PROPOSED; exact allowlist to be frozen before implementation).** Add two static first-party bundle definitions using the shared user workspace and DemoAppWorkspaceView; Text Editor gets list/read/create/write, File Manager gets list/read/create/write/rename/delete. Add fixed dispatchers, Graph app panels and capability-denial/shared-document tests. No checkpoint/autosave in D3.2.
