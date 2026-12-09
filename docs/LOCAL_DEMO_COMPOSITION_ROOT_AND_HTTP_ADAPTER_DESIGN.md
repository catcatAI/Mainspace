# Local Demo Composition Root and HTTP Adapter Design

**Work package:** W7.10-D2.0  
**Date:** 2026-12-09  
**Status:** ACCEPTED — D2.1 composition root and D2.2 localhost adapter implemented; D3.1 calculator registered

## 1. Decision

The first Demo uses one long-lived in-process composition root for the lifetime of the local UI server. The current pattern of constructing a fresh Runtime Supervisor for every HTTP request is not an application host and cannot retain Graph app instances across requests.

The composition root owns wiring and shutdown order only. It is not a second owner for app identity, app lifecycle, workspace files or checkpoint data.

The initial HTTP adapter is single-threaded and loopback-only. It translates a fixed set of browser requests into typed composition-root calls. It is not the canonical Shell, Window Manager, Focus, Input or Accessibility owner.

## 2. Source-backed findings

### 2.1 Current UI request lifecycle is not persistent

ui/server.py currently:
- uses ThreadingHTTPServer;
- constructs a new runtime.supervisor.Supervisor for every GET/POST request;
- calls _restore_state() on each new Supervisor, which restores only state/status and re-registers in-memory services/jobs;
- stores only Handler.root as class-level configuration;
- has no persistent GraphApplicationSupervisor, CAS/Registry owner, DemoWorkspace, app catalog or app-instance table;
- parses POST Content-Length without a maximum, does not validate Host/Origin/CSRF and has no HTTP route tests;
- has only runtime status/doctor/metrics/events/start/stop/restart and a filesystem round-trip endpoint.

Therefore app runtime objects cannot safely be retained in the current request pattern. Reconstructing a new Supervisor per request also means status/stop calls do not share the same live in-process Mainspace object as the request that started it.

### 2.2 Runtime Supervisor ownership

runtime.supervisor.Supervisor is the existing system Runtime lifecycle owner:
- start() obtains an exclusive runtime lock, replays local journal/checkpoint state, self-checks, creates Mainspace services/jobs/session and starts a same-UID Unix WireHost where available;
- stop() closes Mainspace job admission, stops WireHost, drains the boot job, closes sessions, writes shutdown outcome records, transitions state and releases the runtime lock only after a clean drain;
- it does not own GraphApplicationSupervisor and does not automatically close Graph application instances.

Composition-root shutdown must therefore close Graph app instances before calling Runtime Supervisor stop. A clean Runtime stop is not evidence of Graph app close unless the composition root performs that order.

### 2.3 Graph app lifecycle and Registry

- ApplicationRegistry is backed by CASStore and CASGraphCatalog; versions are immutable, active/previous versions are explicit, and resolve() verifies the registered plan hash.
- CASGraphCatalog.publish() returns a publication lease. Registration must establish Registry pin ownership before closing that temporary publication lease.
- GraphApplicationSupervisor.start_registered() resolves an exact Registry version and passes catalog/plan to a fixed factory. It remains in-process only.
- Known concurrent START/STOP/CLOSE races remain open in A3.12.36. First Demo must serialize all app lifecycle operations through one HTTPServer thread. This does not repair the general supervisor.
- Static first-party factory key → pre-imported factory mapping remains mandatory. Never derive an import path from a browser request or descriptor.

### 2.4 W4 integration maturity

W4.11 WindowManager/Workspace/Focus, W4.12 Accessibility, W4.13 synthetic Input and W4.14 fake Audio have bounded accepted software models. There is no production Mainspace desktop composition root that wires them into ui/server.py. The browser Demo must not pretend those owners are already integrated.

For the first visible Demo:
- the browser page is a temporary presentation/input adapter;
- app switching is an app-host command, not yet a WindowManager claim;
- mouse/keyboard interaction is browser input, not W4.13 production input;
- semantic HTML is a basic web accessibility surface, not W4.12 OS accessibility integration;
- no real audio is claimed.

W4 owner integration may be added later only through their existing canonical APIs and acceptance gates.

## 3. Composition root ownership

Introduce one MainspaceDemoHost with these owned references:
- one runtime.supervisor.Supervisor instance;
- one GraphApplicationSupervisor instance;
- one CASStore and one ApplicationRegistry instance;
- one static first-party bundled-app factory table;
- one DemoWorkspace instance per declared workspace namespace (initially one user workspace plus app-private namespaces as required);
- one immutable app descriptor table derived from the accepted build-time allowlist;
- D4 ACCEPTED: one DemoCheckpointStore/autosave owner with schema-v2 Workspace manifest binding, previous-generation pointer, 30-minute default periodic tick and immediate important-commit publication; see records/W7_10_D4_CHECKPOINT_AUTOSAVE_ACCEPTANCE_2026-12-09.md.
- a closed/admission state and serialized request dispatcher.

The composition root:
- constructs and injects owners;
- starts them in dependency order;
- routes typed operations;
- collects detached snapshots;
- shuts them down in reverse dependency order.

It does not:
- assign application IDs/versions outside Registry;
- mutate Graph lifecycle records;
- access workspace files except through DemoWorkspace;
- own checkpoint payloads or rewrite app state;
- invent Window/Focus/Input state;
- invoke app code while holding a composition lock.

## 4. Startup and shutdown order

### Startup
1. Validate the configured Demo data root and create private subdirectories without scanning the user's home or repository.
2. Construct one Runtime Supervisor for the process lifetime.
3. Start the Runtime Supervisor once; reject requests if it fails or enters an unsupported state.
4. Construct CASStore/ApplicationRegistry at the dedicated Demo application-store root.
5. Construct DemoWorkspace at the dedicated workspace root.
6. Construct GraphApplicationSupervisor with the explicit first-Demo active instance cap.
7. Verify/register the fixed bundled app descriptors against immutable CAS graph catalogs and Registry versions.
8. Publish host readiness only after all required app descriptors and workspace owners validate.

If any step fails, unwind already-created owners in reverse order. Do not expose a partially ready UI.

### Request processing
- Single-threaded HTTPServer; one request handler executes at a time.
- A fixed command dispatcher validates request schema and capability before invoking an owner.
- App start/invoke/stop/close and Registry activation/rollback are serialized.
- No timer thread in the first Demo. Autosave is later polled by the server loop between requests.
- No owner lock is held while executing an application callback, file I/O, checkpoint serialization, rendering or waiting.

### Shutdown
1. Stop accepting new HTTP requests and close host admission.
2. Complete the current bounded request.
3. D4 checkpoint owner: request a final logical checkpoint if safe; if it fails, preserve last successful generation and report it. This is local publication/read-back integrity only, not power-loss durability or cross-process recovery.
4. GraphApplicationSupervisor.close_all() and verify terminal app lifecycle states. Because general close receipts are not yet implemented, the first adapter's serialized execution is required.
5. Close DemoWorkspace and CAS/catalog transient publication leases.
6. Runtime Supervisor.stop(mode="drain") to drain Mainspace/WireHost and release runtime lock.
7. Close HTTP server socket and return final shutdown report.

If app close or Runtime drain fails, report unclean shutdown and do not claim a successful clean restart.

## 5. Registry and bundled app bootstrap

The initial app registration flow:
1. Build a fixed first-party ApplicationGraph from the bundled app definition.
2. Store exact executable/source artifact bytes in CAS and record their digest.
3. Publish the immutable graph through CASGraphCatalog.
4. Register the exact catalog hash/root node/version through ApplicationRegistry.
5. Verify Registry-resolved catalog hash, root node and plan hash match the immutable DemoAppDescriptor.
6. Close the catalog publication lease only after Registry has acquired its persistent pin.
7. Resolve the closed DemoFactoryKey through the static factory table and launch via GraphApplicationSupervisor.start_registered().

No arbitrary code bytes are imported or executed from CAS. The CAS bytes are identity/provenance evidence for already shipped, pre-imported trusted factories. A future arbitrary loader is a separate W3.6 project and not part of Demo.

## 6. HTTP server contract

### Listener
- Default bind is exactly 127.0.0.1.
- Reject non-loopback host values at startup.
- No LAN/public bind option in the first Demo.
- Single-threaded HTTPServer only; no ThreadingHTTPServer.

### Request validation
- Validate Host against the actual loopback address and selected port.
- Validate Origin on every mutating request; require same-origin HTTP origin.
- Issue a random per-server CSRF token through a same-origin session endpoint; require it in a custom header for POST.
- Require JSON content type for POST.
- Require a valid, non-negative Content-Length under the explicit request-body cap; reject oversized, malformed or unsupported transfer encoding.
- Parse only JSON objects with exact per-route allowlisted fields and types.
- Reject unknown paths/methods and malformed identifiers.
- Bound response bytes and redact host absolute paths/secrets.
- Escape all app/user strings in HTML. Never insert application output as raw HTML or JavaScript.

### Fixed route families
- session/health/status;
- application catalog and lifecycle (list/start/invoke/stop);
- workspace list/stat/read/create/write/rename/delete using component arrays, never host paths;
- D4 checkpoint status/save/autosave policy is implemented and accepted; the UI exposes status, manual save and interval configuration.
- system stop/restart only through explicit UI confirmation and the single host object.

No shell, command execution, dynamic module import, arbitrary upload-and-run, remote administration, arbitrary path, environment variable or network proxy endpoints.

## 7. Initial command schemas

All request bodies are bounded JSON objects. Example schemas are normative field shapes, not actual endpoints yet:

- launch: application_id, optional version;
- invoke: instance_id, fixed operation_id, bounded operation payload;
- stop_app: instance_id;
- workspace_list: namespace_id, components[];
- workspace_read: namespace_id, components[];
- workspace_write: namespace_id, components[], UTF-8 payload within per-operation cap;
- workspace_rename: namespace_id, source_components[], target_components[];
- workspace_delete: namespace_id, components[].

The server resolves namespace_id to a DemoWorkspaceRef from its static host-owned namespace table. The browser cannot submit an absolute root path or choose another workspace's generation.

## 8. Runtime state and error reporting

- The Runtime Supervisor object is process-lifetime state; do not reconstruct it per request.
- status must report the same live object that handled start.
- App lifecycle is read from GraphApplicationSupervisor snapshots; do not infer it from browser state.
- App errors are bounded, typed and escaped; no traceback, host path, secret or arbitrary object repr is returned to the browser.
- Unknown app, inactive version, descriptor mismatch, unsupported operation, missing capability, workspace escape and lifecycle busy are distinct error categories.
- The host does not claim per-app CPU/RAM/PID enforcement; GraphApplicationSupervisor.snapshot() reports process-global RSS only.

## 9. Exact implementation slices

### D2.1 — MainspaceDemoHost composition root (ACCEPTED; 16 focused host tests)
- New runtime/demo_host.py
- New tests/test_demo_host.py
- Injected root paths and owners; one runtime Supervisor; one GraphApplicationSupervisor; CASStore/Registry; DemoWorkspace; fixed factory map; serialized command API; deterministic startup unwind/shutdown order.
- Use fake runtime/app factories in tests; no HTTP server, no real app bundle yet.

### D2.2 — Secure localhost HTTP adapter (ACCEPTED; 77 selected tests across Demo and compatibility gates)
- Modify ui/server.py and ui/index.html
- New tests/test_demo_server.py
- Replace per-request Supervisor creation with one injected MainspaceDemoHost; single-thread HTTPServer; Host/Origin/CSRF/content-length/body/route validation; static HTML escaping; fixed app/workspace routes.
- Do not change existing Runtime Supervisor, GraphApplicationSupervisor, FsService or W4 owner implementations in D2.2.

### D3 — first-party app bundle registration and surfaces
- D3.1 ACCEPTED: descriptor v2, static Engineering Calculator bundle, persistent CAS/Registry, per-instance context/capability view and calculator UI.
- D3.2 ACCEPTED: static Text Editor and File Manager Graph apps share the canonical user workspace through separate capabilities; all three app panels have launch/invoke/stop wiring.
- Use Graph Registry/CAS and GraphApplicationSupervisor; do not dynamically import app code from descriptors.

## 10. Test requirements

D2.1:
- one Runtime Supervisor object across host lifetime;
- start once, repeated start idempotence policy;
- dependency-order startup and reverse-order unwind under injected failure at each step;
- app lifecycle calls serialized and never concurrent;
- app close before Runtime Supervisor stop;
- Registry/CAS pin handoff and descriptor mismatch rejection;
- workspace root remains isolated from runtime FS sandbox and repository/home.

D2.2:
- loopback bind validation and non-loopback rejection;
- Host/Origin/CSRF rejection;
- missing/invalid/oversized Content-Length and malformed JSON;
- exact route field allowlists, unknown routes/methods;
- escaped HTML for app/user strings;
- one shared host object across requests;
- sequential lifecycle calls;
- no shell/path/upload/dynamic import endpoints;
- bounded response size and error redaction.

No tests/l5, VM, Guest, KVM, kernel isolation, device, hardware, cloud or stress test.

## 11. Current disposition

This design is accepted as the D2 target. No D2 Runtime/UI implementation has occurred yet. The first browser Demo will remain explicitly a temporary local presentation adapter, not the production Mainspace desktop or an integration acceptance of W4.11–W4.14.
