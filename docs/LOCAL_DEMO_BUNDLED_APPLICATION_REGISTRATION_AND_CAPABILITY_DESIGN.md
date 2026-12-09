# Local Demo Bundled Application Registration and Capability Design

**Work package:** W7.10-D3.0  
**Date:** 2026-12-09  
**Status:** ACCEPTED — source-backed design; bundled app implementation NOT STARTED  
**Parents:** docs/LOCAL_DEMO_APPLICATION_AND_WORKSPACE_CONTRACT.md; docs/LOCAL_DEMO_COMPOSITION_ROOT_AND_HTTP_ADAPTER_DESIGN.md

## 1. First-Demo application set

The first three first-party apps are:
1. Engineering Calculator — existing Graph-native reference, adapted to persistent CAS/Registry registration.
2. Text Editor — UTF-8 document editing, open/save/new through a capability-limited workspace facade.
3. File Manager — workspace navigation/list/stat/read/create/write/rename/delete through the same canonical workspace owner.

The first Demo does not load third-party packages, arbitrary Python modules, uploaded code, shell commands, native binaries or external application processes. The app factory table is compiled into the shipped Mainspace package and imported normally at startup.

The D2 browser text surface remains a temporary workspace editor until the Graph Text Editor is registered. It is not counted as the final Text Editor app.

## 2. Canonical app registration flow

Separate static build definitions from resolved immutable descriptors.

### 2.1 Static BundledAppDefinition

A build-time static definition contains:
- fixed DemoFactoryKey;
- application_id and immutable version label;
- first-party Graph builder callable;
- first-party factory callable;
- fixed dispatcher callable;
- capability tuple;
- workspace namespace;
- data schema version;
- title/icon/category keys;
- deterministic source artifact manifest and expected artifact digest.

The definition is a Python object imported from a fixed module. The browser and persisted descriptor cannot name a module, import path, callable or file path.

### 2.2 Startup publication

After MainspaceDemoHost has created CASStore and ApplicationRegistry:

1. The static Graph builder creates a fresh ApplicationGraph and stores exact source artifacts as CAS blobs.
2. The builder returns graph root node ID, entry node identity and deterministic bundle artifact digest.
3. CASGraphCatalog.publish() publishes immutable graph metadata and returns a temporary publication lease.
4. ApplicationRegistry.register_version(app_id, version, catalog_hash, root_node_id) resolves the plan, acquires a temporary root lease, pins the new Registry snapshot and atomically publishes its pointer.
5. Only after successful Registry publication may the temporary catalog publication lease be closed.
6. Host resolves the exact Registry version and verifies catalog hash, root node, plan hash, entry interface and static artifact digest against the bundled definition.
7. Host creates an immutable DemoAppDescriptor from the resolved identity.
8. Only after every required bundle passes validation does the host expose READY and the UI list the apps.

If publication/registration fails, preserve any prior Registry active version and do not expose a partially registered app. No automatic version overwrite. Version labels are immutable.

### 2.3 CAS lifetime

- Registry snapshot pins the catalog root.
- CAS GC follows Registry → graph catalog → graph shard → every node content_hash, so code artifacts remain reachable from the Registry root.
- GraphRuntime acquires a separate lease on the catalog root for the app instance lifetime.
- App close closes GraphRuntime and releases its runtime lease.
- CASStore itself has no process close API; host must not invent one.
- A failed app factory must close any GraphRuntime it created before raising. Do not leak a catalog lease if binding or initialization fails.

## 3. Descriptor identity and entry binding

The resolved descriptor must bind:
- schema version;
- app ID/version;
- catalog hash;
- Graph application root node ID;
- exact entry node ID and entry interface version;
- resolved plan hash;
- aggregate artifact digest;
- closed factory key;
- immutable capabilities;
- workspace namespace and data schema version;
- presentation metadata keys.

D3.1 ACCEPTED: DemoAppDescriptor schema is now mainspace.demo-app/2 and binds explicit entry_node_id. There is no v1→v2 silent reinterpretation. The first registered Engineering Calculator descriptor is v2.

Artifact digest is an aggregate over a canonical source manifest: sorted relative package-resource identifiers and their SHA-256 digests. It is not a digital signature and does not establish publisher identity. For this first Demo, trust comes from the reviewed first-party package/factory allowlist plus CAS hash verification. Signed third-party packages remain out of scope.

## 4. Factory / dispatcher adapter

GraphApplicationSupervisor.start_registered() calls a factory with (catalog, plan), expects the returned application to expose runtime and plan, and stores the dispatcher. It does not call application.start() automatically.

Therefore:
- MainspaceDemoHost creates a per-instance immutable DemoAppContext from the exact descriptor and its capability set.
- It closes over that context when adapting the static factory to the existing (catalog, plan) signature.
- The factory creates a fresh GraphRuntime(plan), binds the entry node and static operation nodes, and returns a small app instance exposing runtime, plan and idempotent close().
- No app callback executes while the composition root holds an owner lock.
- After GraphApplicationSupervisor marks the instance RUNNING, host invokes the fixed "start" operation through its dispatcher. If start fails, GraphApplicationSupervisor records failure and closes the instance.
- Every later invoke uses a fixed per-app operation table. Browser input cannot select Python attributes, methods, module names or arbitrary callables.
- Dispatchers accept one bounded JSON payload object and validate exact fields/types, numeric finiteness, string lengths and operation-specific byte/count caps before invoking GraphRuntime.

The first Demo host remains single-thread-affine; no concurrent app lifecycle or background timer thread.

## 5. Capability-limited workspace facade

Do not pass the raw DemoWorkspace owner to an app.

Create a DemoAppWorkspaceView bound to:
- one exact DemoWorkspaceRef;
- one immutable descriptor capability tuple;
- a fixed operation set.

Each method checks its matching capability before calling the canonical DemoWorkspace:
- list_directory → workspace.list;
- read_file/stat → workspace.read;
- create_file/create_directory → workspace.create;
- write_file → workspace.write;
- rename → workspace.rename;
- delete → workspace.delete.

The view accepts only DemoWorkspacePath bound to its exact reference. It never exposes root Path, root FD, host absolute path or raw filesystem functions.

First Demo:
- Calculator: no workspace capabilities.
- Text Editor: list/read/create/write; no rename/delete.
- File Manager: list/read/create/write/rename/delete.
- Both Editor and File Manager use the same "user" workspace namespace so documents are shared. Private per-app namespaces are deferred.
- Browser-level file-manager UI is a user-facing system surface and uses the host workspace routes; it does not impersonate an app capability.

The current D2 host has one user workspace. D3 may add the capability view but must not create duplicate workspace owners for the same namespace.

## 6. First app Graph shapes

### Engineering Calculator

Reuse the existing graph architecture:
- application root;
- executable entry node;
- runtime node;
- SI unit conversion library;
- force, pressure, Ohm's law, electrical power, ideal-gas and molarity formula nodes;
- LOADS edges keep formula implementation lazy;
- formula calls produce CalculationRecord with node ID/version/content hash/active plan hash/inputs/result.

Refactor the current build_calculator() so it can:
- build/publish into a caller-owned persistent CASStore;
- return graph/root/node manifest without a TemporaryDirectory;
- create a fresh per-instance GraphRuntime from the Registry-resolved catalog/plan;
- close only that runtime, never delete the shared CAS store.

Do not use the existing CLI concurrent thread-pool demo in the first single-threaded host.

### Text Editor

Graph nodes expose fixed operations:
- document.new;
- document.open;
- document.save;
- document.count_words (pure);
- document.find_text (pure).

Open/save/new use DemoAppWorkspaceView. Documents are UTF-8 bounded text; binary editing, rich text, collaborative editing and arbitrary filesystem import/export are deferred.

### File Manager

Graph nodes expose fixed operations:
- workspace.list;
- workspace.stat;
- workspace.read;
- workspace.create_file;
- workspace.create_directory;
- workspace.write;
- workspace.rename;
- workspace.delete.

All operations delegate to DemoAppWorkspaceView. Recursive delete, symlink following, arbitrary host paths and cross-workspace moves are forbidden.

## 7. Trust boundary and known limitations

runtime/trust.py TrustManifest is mutable and its check_exec() checks trust tier/path membership; it does not verify package signatures, source artifact identity, capability grants or sandbox isolation. It must not be treated as the complete Demo trust boundary.

GraphNode trust metadata is descriptive; GraphRuntime executes only pre-imported functions bound by the first-party factory. CAS bytes are verified and supplied to a fixed loader closure, but are not imported/evaluated as code.

The apps remain in-process and run with the current user's OS privileges. The capability view constrains cooperating bundled apps at the Mainspace API boundary; it is not an OS sandbox against malicious code or same-UID processes. No per-app CPU/RAM/PID quota is claimed.

## 8. Checkpoint integration

D4 remains separate:
- app-owned logical state must be exported through a bounded schema;
- documents are already stored in DemoWorkspace; checkpoint records exact workspace revision/manifest rather than copying raw process memory;
- GraphRuntime objects, handles, leases, Python closures, thread state and process pointers are never serialized;
- autosave default remains 30 minutes, user range 10–60 minutes, and important commits save immediately;
- checkpoint publication preserves the previous valid generation and exposes last-success/error status.

## 9. Exact implementation sequence

### D3.1 — descriptor v2 + static bundle definition + persistent calculator registration (ACCEPTED; 94 selected tests)
- runtime/demo_contracts.py: entry_node_id and schema v2;
- runtime/demo_host.py: static bundle bootstrap, Registry publication, context injection and capability view;
- runtime/demo_bundled_apps.py: one static Engineering Calculator bundle;
- examples/engineering_calculator/app.py: persistent CAS graph builder/factory adapter, while preserving disposable CLI mode;
- ui/index.html: calculator invoke/result/provenance panel;
- tests/test_demo_contracts.py, tests/test_demo_host.py, tests/test_demo_server.py, tests/test_demo_bundled_apps.py, tests/test_engineering_calculator.py and importer inventory.
- Validated Registry idempotence/version immutability, CAS GC retention, app launch/invoke/close, per-instance GraphRuntime lease and provenance. Record: records/W7_10_D3_1_PERSISTENT_GRAPH_CALCULATOR_BUNDLE_ACCEPTANCE_2026-12-09.md.

### D3.2 — Text Editor and File Manager
- first-party graph builders/factories/dispatchers;
- capability-limited workspace view tests;
- app UI panels and app lifecycle integration;
- shared document visibility and denied capability tests.

### D4 — checkpoint/autosave
- DemoCheckpointStore, logical state participants, 30-minute default, 10–60-minute range, immediate important commits, save/reopen/failure recovery tests.

### D5 — Demo integration acceptance
- fresh local launch, app catalog, all three apps, workspace save/reopen, autosave, shutdown/restart, offline test and known limitations report.

## 10. Current disposition

D3.0 design, D3.1 Engineering Calculator and D3.2 Text Editor/File Manager are accepted. Three first-party Graph apps are registered through the persistent CAS/Graph/Registry path and callable through the local UI. Both workspace apps share one canonical user workspace through exact-reference capability views. D4 local checkpoint/autosave is accepted: schema v2 binds the exact workspace manifest, previous-generation pointer is retained, periodic tick is serialized through the HTTP loop, and important workspace/app commits checkpoint immediately. Three apps currently have no volatile model state beyond documents already stored in Workspace; app instances are not resurrected. This is local publication only, not power-loss durability or cross-process recovery. D5 fresh software launch, three-app loopback integration, clean shutdown/restart and workspace persistence are accepted. The local-first Demo is complete as a software-launched pilot; it is not a hardware-booted OS or general Windows/Linux compatibility layer.
