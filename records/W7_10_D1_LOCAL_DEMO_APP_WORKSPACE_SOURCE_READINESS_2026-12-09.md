# W7.10-D1 — Local Demo App / Workspace Source Readiness Review

**Date:** 2026-12-09  
**Disposition:** ACCEPTED — source/API review and contract design; implementation NOT STARTED  
**Contract:** docs/LOCAL_DEMO_APPLICATION_AND_WORKSPACE_CONTRACT.md

## 1. Sources inspected

- runtime/graph/application_graph.py
- runtime/graph/model.py, runtime/graph/plan.py, runtime/graph/runtime.py
- runtime/graph/registry.py and runtime/application_registry.py compatibility facade
- runtime/graph/application_supervisor.py and runtime/graph_supervisor.py facade
- runtime/cas.py, runtime/graph/catalog.py, runtime/graph_codec.py
- runtime/trust.py
- runtime/services/fs.py
- runtime/journal.py, runtime/snapshot.py, runtime/storage.py
- runtime/cli.py, runtime/__main__.py, pyproject.toml
- ui/server.py, ui/index.html, ui/README.md
- examples/engineering_calculator/app.py and its modules
- docs/GRAPH_NATIVE_APPLICATION_ARCHITECTURE.md
- docs/PRE_DEMO_STANDING_AUTHORIZATION_POLICY.md
- docs/SYSTEM_AUTOSAVE_AND_CHECKPOINT_POLICY.md
- docs/PERSISTENT_SYSTEM_INSTANCE_AND_VIRTUALIZED_RESIDENCY.md
- docs/MAINSPACE_REFERENCE_CATALOG.md (R-APP-001, R-UX-002, R-UX-005, R-UX-006)
- records/W4_15_A3_12_36_GRAPH_CALLBACK_TERMINAL_PROOF_SOURCE_API_CONSISTENCY_REVIEW_2026-12-09.md

## 2. Confirmed current capabilities

- ApplicationGraph provides mutable graph construction and immutable GraphSnapshot/ExecutionPlan resolution.
- GraphRuntime binds trusted Python callables/closures to plan nodes; it is in-process and does not load arbitrary CAS bytes as executable modules.
- CASStore and CASGraphCatalog provide content-addressed blobs/catalogs, root pinning and leases.
- ApplicationRegistry persists immutable app versions, active/previous version and resolves a registered catalog/root into an exact plan.
- GraphApplicationSupervisor supports start_registered(registry, app_id, factory, dispatcher, version), bounded max active instances, start/invoke/stop/close_all; it is explicitly in-process and does not enforce OS isolation/resource quotas.
- Existing Engineering Calculator is a real Graph-native reference fixture with CAS-backed lazy source blobs and a CLI interface.
- Existing UI is standard-library localhost web server bound to 127.0.0.1 by default, with runtime start/stop/status/doctor/metrics/events and one filesystem round-trip endpoint.

## 3. Confirmed blockers / source gaps

### D1-G01 — no bundled app catalog/manifest adapter
There is no current static first-party application factory allowlist, no typed descriptor binding app identity/version/catalog/plan/artifact hash/capabilities, and no app catalog/launcher UI. runtime/trust.py is a small TrustManifest/TrustTier/path allowlist check, not the complete chain.

### D1-G02 — GraphApplicationSupervisor concurrency races
The source still contains the races recorded in A3.12.36:
- factory cancellation can invoke application.close() without storing/claiming the close operation; concurrent STOP may publish STOPPED while close is running;
- dispatcher failure can invoke close() while a concurrent STOP does not wait for close in FAILED state;
- close_claimed is a bool, no exact operation/terminal receipts.
The initial Demo must serialize all lifecycle operations on one server thread and must not expose concurrent invoke/stop/close. This is a temporary bounded usage constraint, not a general fix.

### D1-G03 — current FsService not suitable as workspace authority
- FsService._resolve() uses Path.resolve() and source explicitly says it is not TOCTOU-safe.
- Existing API lacks the complete file manager mutation set (safe mkdir/rename/delete/copy).
- It exposes host Path values internally and uses path-based follow-up opens.
- Existing limits are useful starting points but do not establish symlink-race-safe root confinement.
Implement a dedicated DemoWorkspace owner using a retained root directory FD and descriptor-relative no-follow operations. The Demo is only a same-user safety boundary, not a hostile-process sandbox.

### D1-G04 — existing UI is an incomplete and concurrent adapter
- ui/server.py uses ThreadingHTTPServer; it permits concurrent request handlers.
- Current POST endpoints parse unbounded Content-Length, do not validate Host/Origin or CSRF, and include no app catalog/workspace operations.
- Existing routes do not expose arbitrary shell or dynamic app loading, which should remain true.
Use single-threaded HTTPServer for the first Demo, bounded JSON bodies, strict Host/Origin/CSRF checks, fixed routes and escaped data rendering. Default loopback bind is retained.

### D1-G05 — journal/checkpoint helper is not sufficient
runtime/journal.py append() has no writer serialization or fsync; write_checkpoint() uses a fixed .tmp filename, lacks schema/checksum/unique generation, file/directory fsync and cross-process locking. It is not an acceptable checkpoint authority for user-visible save/recovery claims.
A dedicated Demo checkpoint owner is required. Until W1.11-G2/W2.16, describe it as bounded local checkpoint publication only, not power-loss durable/cross-process recovery.

### D1-G06 — existing app UI surfaces absent
Engineering Calculator is CLI/reference only. No text editor, file/resource manager, app switcher, multi-app workspace or app-specific checkpoint participant exists.

## 4. Design decision

- NATIVE, bundled, first-party, reviewed apps only.
- Static factory key allowlist; no dynamic import path or arbitrary executable/script.
- Graph Registry/CAS/catalog remains canonical for immutable app version/dependency identity.
- GraphApplicationSupervisor remains app lifecycle owner; single-threaded localhost adapter serializes operations to stay within current lifecycle guarantees.
- Dedicated DemoWorkspace is the only app file authority; no direct host paths.
- Dedicated Demo checkpoint store; save/reopen and autosave UI, explicit local-only durability semantics.
- Localhost web UI is temporary display/input adapter, not final Shell/compositor.
- No cloud, external E0 VM, Guest, translated app, kernel, driver, device or hardware dependency.

## 5. Exact implementation allowlist

D1.2:
- runtime/demo_contracts.py (new)
- tests/test_demo_contracts.py (new)

D1.3:
- runtime/demo_workspace.py (new)
- tests/test_demo_workspace.py (new)

No other Runtime/Tests file is in the next implementation slice. UI integration, Graph supervisor modifications, checkpoint store and app surfaces are later slices.

## 6. Validation and authorization

This was a source/document review only:
- No Runtime/tests changed or executed.
- No py_compile or pytest.
- No filesystem mutation outside repository documentation.
- No host config, network exposure, Guest/VM, cloud account/resource, kernel/driver/device/hardware operation.
- No commit/push.

## 7. Next

**W7.10-D1.2 — Neutral Bundled Demo Application Descriptor and Capability Contract Implementation (PROPOSED; exact two-file Runtime/test allowlist).** Implement immutable bounded data-only descriptor, fixed factory key, capability vocabulary, workspace reference and checkpoint envelope schemas. No Graph owner imports, no UI integration, no dynamic code loading, no filesystem owner or cloud.
