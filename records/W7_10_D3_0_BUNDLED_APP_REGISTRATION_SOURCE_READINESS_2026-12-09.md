# W7.10-D3.0 — First-Party Bundled Application Registration / Graph Adapter Source Readiness

**Date:** 2026-12-09  
**Disposition:** ACCEPTED — source/API review and design; D3 implementation NOT STARTED  
**Design:** docs/LOCAL_DEMO_BUNDLED_APPLICATION_REGISTRATION_AND_CAPABILITY_DESIGN.md

## 1. Sources inspected

- examples/engineering_calculator/app.py, modules.py, README.md.
- tests/test_engineering_calculator.py, tests/test_examples.py.
- runtime/graph/application_graph.py, model.py, plan.py, runtime.py, catalog.py, registry.py, application_supervisor.py.
- runtime/cas.py, runtime/graph_codec.py, runtime/trust.py.
- runtime/demo_contracts.py, demo_workspace.py, demo_host.py.
- ui/server.py, ui/index.html.
- docs/GRAPH_NATIVE_APPLICATION_ARCHITECTURE.md and W7.10 D1/D2 contracts.

## 2. Confirmed source facts

### D3-G01 — existing calculator is a useful Graph fixture but not a persistent registered app
- build_calculator() creates a TemporaryDirectory CASStore for each calculator instance.
- It builds an ApplicationGraph, stores inspect.getsource() bytes for formula functions, resolves an ExecutionPlan and creates GraphRuntime.
- Formula nodes use GraphRuntime.bind_lazy() with CAS bounded reads and fixed pre-imported function closures.
- EngineeringCalculator.close() closes runtime and deletes its TemporaryDirectory.
- It is CLI/example code; it is not registered in ApplicationRegistry and has no GraphApplicationSupervisor factory/dispatcher adapter.
- It includes a separate concurrent thread-pool demo; the first MainspaceDemoHost remains single-thread-affine.

### D3-G02 — CAS/Registry/catalog publication chain is sufficient for first-party immutable versions
- CASGraphCatalog.publish() stores graph metadata and obtains a temporary publication lease.
- ApplicationRegistry.register_version() validates/resolves the graph plan, acquires a temporary root lease, pins a Registry snapshot and atomically publishes its pointer.
- Registry snapshots retain catalog roots; CAS GC recursively traverses Registry → catalog → shard → node content_hash, retaining app source artifacts.
- After successful Registry pin publication, the temporary catalog publication lease may close.
- Registry.resolve() returns a catalog + exact ExecutionPlan and verifies the stored plan_hash.
- GraphRuntime(plan) obtains a separate catalog root lease and releases it on close.

### D3-G03 — GraphApplicationSupervisor factory contract
- start_registered() calls registry.get(), resolves exact version, then calls factory(catalog, plan).
- The returned app must expose runtime and plan; Graph supervisor stores app + dispatcher.
- GraphApplicationSupervisor does not call application.start() automatically.
- Dispatcher receives (application, operation, *args, **kwargs).
- App close must release GraphRuntime lease. Factory must close a partially constructed GraphRuntime if later initialization fails.
- Existing concurrent lifecycle races remain; D2 single-threaded host is the first-Demo boundary.

### D3-G04 — no app capability context exists yet
- D1 descriptor has capabilities/workspace namespace but D2 host does not inject a per-instance context or capability-limited workspace view.
- Existing DemoWorkspace is the canonical file owner; app factories must not receive raw host paths/root FD.
- A DemoAppWorkspaceView is required to enforce each descriptor capability and exact workspace reference.

### D3-G05 — current trust helper is not a full security boundary
- runtime/trust.py TrustManifest is mutable.
- check_exec() only checks trust tier and optional path allowlist; it does not establish publisher signature, artifact integrity, capability policy or OS isolation.
- GraphRuntime does not import/eval CAS bytes. bind_lazy() verifies content hash and passes bytes to a fixed factory closure that returns a pre-imported callable.
- GraphNode trust metadata is descriptive, not a sandbox.

### D3-G06 — descriptor needs explicit entry node identity
D1 DemoAppDescriptor v1 has root_node_id and entry_interface but no entry_node_id. D3 must bump schema to v2 and bind the exact entry node ID before first app registration. No silent reinterpretation.

## 3. Decisions

- First-party bundled apps only: Engineering Calculator, Text Editor, File Manager.
- Static build-time definition/factory/dispatcher table; no dynamic import or arbitrary code loading.
- Startup builds graph, stores exact source artifacts in persistent CAS, publishes catalog, registers immutable version, verifies descriptor, then closes temporary catalog publication lease.
- Runtime instance factory creates a fresh GraphRuntime from exact resolved plan; close releases its runtime lease.
- A per-instance DemoAppContext and capability-limited workspace facade are injected by closing over context in the existing (catalog, plan) factory signature; no GraphApplicationSupervisor API change required.
- Host invokes the fixed start operation after GraphApplicationSupervisor marks instance RUNNING.
- Calculator has no workspace capability; Editor gets list/read/create/write; File Manager gets full bounded workspace mutation set. Both use shared user workspace.
- No CPU/RAM/PID isolation, hostile-code sandbox, third-party apps or native binaries.

## 4. Exact next implementation allowlist

D3.1 will propose a separate exact allowlist including:
- runtime/demo_contracts.py;
- runtime/demo_host.py;
- new first-party static bundle module;
- examples/engineering_calculator/app.py;
- tests/test_demo_contracts.py;
- tests/test_demo_host.py;
- new tests/test_demo_bundled_apps.py;
- tests/test_engineering_calculator.py;
- one acceptance record and docs/index updates.

D3.2 editor/file manager are not included in D3.1.

## 5. Validation and scope

Documentation/static review only. No app registration, CAS writes, Graph catalog publication, Registry pointer changes, app execution, new Runtime/tests code, tests, py_compile, cloud, VM, Guest, kernel, driver, device or hardware operation. No commit/push.

## 6. Next

**W7.10-D3.1 — Demo Descriptor v2 / Static Bundle Bootstrap / Persistent Graph Calculator Registration (PROPOSED; exact source/test allowlist to be frozen before implementation).** Add entry_node_id and schema v2; implement static bundle definitions, persistent CAS publication and Registry pin handoff; adapt Engineering Calculator to a fresh GraphRuntime factory and fixed dispatcher; add per-instance DemoAppContext and capability-limited workspace facade. No Editor/File Manager app code in this slice.
