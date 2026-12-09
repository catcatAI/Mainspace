# Local Demo Application and Workspace Contract

**Work package:** W7.10-D1  
**Date:** 2026-12-09  
**Status:** ACCEPTED — source-backed contract design; Runtime implementation NOT STARTED  
**Parent:** docs/LOCAL_RUNNABLE_DEMO_SCOPE_AND_EXECUTION_REBASELINE.md

## 1. Purpose

Define the smallest truthful and safe application/workspace boundary for the first Local Runnable Software Demo. This contract admits only reviewed Mainspace-bundled trusted applications. It is not a general package manager, arbitrary Python plugin loader, Linux/Windows binary loader, OS process manager or hostile-code sandbox.

The first bundled applications are:
- engineering/general calculator;
- text/document editor;
- Demo-workspace file/resource manager.

## 2. Canonical owners and no duplicate authority

| Concern | Canonical owner | Demo adapter may do |
|---|---|---|
| Application identity, immutable versions, active version, graph root/plan | Graph Application Registry + CAS catalog | Resolve and display the exact selected registered version |
| Dependency closure and plan hash | ApplicationGraph / ExecutionPlan | Validate and retain exact plan identity |
| Bundled executable implementation | Static, code-reviewed first-party factory table | Resolve only a fixed app ID/version to a pre-imported factory |
| App instance lifecycle | GraphApplicationSupervisor | Request start/invoke/stop and project accepted lifecycle facts |
| System runtime lifecycle | Existing runtime.supervisor.Supervisor | Start/stop/status of Mainspace software runtime |
| Workspace files | One new DemoWorkspace owner | Expose bounded operations through opaque workspace-relative references |
| Checkpoint publication | One new DemoCheckpointStore owner for Demo app state | Ask each app/owner for a bounded logical snapshot; never persist runtime objects |
| Window/focus/input/accessibility | Existing W4 owners within their accepted scope | Adapt user actions; must not invent a competing canonical visual/input owner |
| HTTP/bootstrap | Localhost presentation adapter | Translate bounded browser requests to typed owner calls; not a data or app-lifecycle owner |

Do not make the composition root or UI server the canonical owner of app state or file data.

## 3. Bundled application descriptor

The neutral immutable descriptor must carry at least:

- schema version;
- application_id and version;
- Graph catalog hash and root_node_id;
- exact entry_node_id and entry interface version;
- resolved plan_hash;
- immutable artifact/source digest;
- declared entry/interface identifier;
- fixed factory key (an enum/string from a compile-time allowlist, not an import path);
- declared capability set;
- workspace namespace/data schema version;
- presentation metadata (title/icon key/category), bounded and non-executable.

Validation:
1. All identity strings are non-empty, length-bounded and normalized.
2. Digests are lowercase SHA-256 hex.
3. Version labels are immutable once registered.
4. Descriptor identity must match the selected ApplicationRegistry version and resolved catalog/plan.
5. The factory key must resolve to exactly one pre-imported first-party factory in a static allowlist.
6. Unknown app IDs, versions, factory keys, capabilities, descriptor fields or schema versions fail closed.
7. UI labels and metadata are data only; never eval/import/execute them.
8. No descriptor field may supply a Python module name, file path, shell command, executable path or arbitrary callable.

The static factory table is an implementation allowlist, not a second application identity registry. Graph Registry remains authoritative for version and dependency identity.

## 4. Application runtime adapter

Each bundled app factory creates a fresh in-process application instance from a verified descriptor and resolved immutable plan.

The instance adapter must satisfy the existing GraphApplicationSupervisor expectations:
- expose a GraphRuntime and immutable ExecutionPlan;
- expose close() with idempotent bounded cleanup;
- accept only a fixed operation vocabulary per app;
- receive a typed per-instance DemoAppContext containing the immutable DemoAppDescriptor and a capability-limited workspace view bound to one exact DemoWorkspaceRef;
- do not synthesize or persist AppInstanceRef: the current GraphApplicationSupervisor factory(catalog, plan) API does not pass it to the app factory. The first Demo apps do not need it; any future app requirement must be added through a separately reviewed owner-issued context contract.
- return bounded, schema-validated data, never arbitrary HTML/JavaScript or host paths.

The dispatcher must be a fixed per-app operation table. Browser input cannot select a Python attribute, method name, module, import or arbitrary function.

App close and save callbacks execute outside owner locks/Gate. No app callback may directly mutate Registry, GraphApplicationSupervisor lifecycle state, system runtime state or another app's workspace namespace.

## 5. Capability model

First-Demo capabilities are limited to workspace-scoped operations:
- workspace.list;
- workspace.read;
- workspace.create;
- workspace.write;
- workspace.rename;
- workspace.delete;
- app.checkpoint.read;
- app.checkpoint.write.

Grant only the operations each app requires. Calculator should not need file delete/rename. Text editor needs read/create/write. File manager may receive the workspace mutation set.

Not granted:
- arbitrary host filesystem paths;
- process spawn, shell, terminal, arbitrary network, device access, kernel APIs, environment secrets;
- access to another app's private namespace unless an explicit shared-document reference is granted;
- access to the repository source tree or user home directory.

Capabilities are immutable per app instance for the first Demo. Dynamic delegation/revocation is deferred until a canonical policy owner is integrated.

## 6. DemoWorkspace API and confinement

The workspace is rooted at a dedicated, explicitly configured Demo data directory, not the repository root and not the user's home directory. The service exposes opaque workspace-relative references, never absolute host paths.

Required operations:
- list directory (bounded entries and response bytes);
- stat metadata (no special-file contents);
- read file (bounded size);
- create file/directory;
- write/replace file (bounded size);
- rename/move within the same workspace;
- delete file/directory under explicit empty/non-empty policy;
- optional bounded copy if needed by the file manager.

Input normalization rejects:
- absolute paths, drive prefixes and UNC forms;
- empty, dot-dot, NUL, overlong or excessive components;
- encoded traversal after decoding;
- symlinks and any traversal through symlinked components;
- sockets, FIFOs, block/character devices and other special files;
- cross-workspace references and unknown namespace IDs.

Implementation requirement:
- Use a root directory file descriptor and descriptor-relative operations where supported; open each component with no-follow/directory constraints. Do not rely solely on Path.resolve() followed by a later open.
- Reject symlinks rather than following them, including final components.
- Mutations must revalidate the opened parent/target identity and operate relative to the retained directory descriptor to avoid path replacement races.
- Use exclusive creation for new files, bounded streaming for copy/read/write, and explicit regular-file checks.
- File writes use same-directory temporary objects, bounded bytes, file flush/fsync, atomic replacement and parent-directory fsync where supported. Preserve previous valid content if publication fails.
- Do not expose arbitrary recursive delete. Directory deletion is bounded and explicit.
- Use private directory/file permissions and reject a workspace root that is a symlink or not a directory.
- The service is a safety boundary against application mistakes and path traversal; it is not a security boundary against a malicious process running under the same OS user.

Existing runtime/services/fs.py is not sufficient as the DemoWorkspace implementation:
- FsService._resolve() uses Path.resolve() and explicitly notes it is not TOCTOU-safe.
- Its current gate API offers open/read/write/stat/seek/fstat/listdir/close but not a complete safe rename/delete/create-directory file-manager API.
- Reuse its concepts and existing bounded I/O tests where appropriate, but do not silently claim it already satisfies this contract.

## 7. Localhost presentation adapter

The existing ui/server.py and ui/index.html are a useful bootstrap surface, but current server uses ThreadingHTTPServer and exposes runtime status/start/stop/restart plus a small FS round-trip. It has no app catalog, multi-app workspace, editor or file manager.

For the first Demo:
- bind to 127.0.0.1 by default; reject non-loopback bind unless a later explicit security review approves it;
- use a single-threaded HTTPServer / serialized command dispatcher initially. This deliberately avoids concurrent GraphApplicationSupervisor lifecycle calls while the supervisor's known concurrent START/STOP/CLOSE races remain unresolved;
- all app start/invoke/stop and autosave/checkpoint actions are serialized through this dispatcher;
- no background app lifecycle worker or timer thread in this initial slice;
- validate Host and Origin on mutating requests, use a per-server CSRF token, cap request body bytes, reject unknown routes/methods and return bounded JSON schemas;
- do not provide shell, arbitrary path, upload-and-run, dynamic import, plugin installation or remote administration endpoints;
- HTML/JS is static reviewed UI; application output is escaped data, never executable markup;
- shut down by stopping admission, finishing the current bounded request, saving a checkpoint if safe, closing app instances and then the runtime.

The single-threaded adapter is a first-Demo limitation, not the long-term concurrency design. Do not weaken Graph lifecycle semantics to make concurrent UI calls appear to work.

## 8. App data and checkpoint contract

App data belongs to each app's workspace namespace and is separate from executable artifacts. User documents and settings are logical data, not Graph code nodes.

A checkpoint envelope must include:
- format/schema version;
- owner/system identity and generation;
- monotonically increasing checkpoint generation;
- creation timestamp;
- app ID/version and app data schema version;
- workspace data revision or exact immutable file references;
- bounded app logical state snapshots;
- SHA-256 integrity digest over canonical payload;
- previous known-good generation reference.

It must not serialize:
- GraphRuntime objects, Python object graphs, callbacks or module objects;
- AppInstanceRef as a way to resurrect a running instance;
- handles, file descriptors, locks, conditions, threads, stacks, pointers or device state;
- unvalidated absolute paths.

Publication:
1. collect immutable app logical snapshots through each app's bounded checkpoint method;
2. validate schema, identity, revision, payload size and references;
3. write a unique temporary generation in the same Demo data filesystem;
4. flush and fsync the file;
5. atomically publish the new generation pointer;
6. fsync the parent directory where supported;
7. retain the previous valid generation until the new one has been read-back and validated;
8. expose last-success timestamp, generation, failure reason and pending status.

The current runtime/journal.py is not sufficient as-is:
- append() does not fsync or serialize writers;
- write_checkpoint() uses one fixed .tmp name, no digest/schema envelope, no file or directory fsync and no cross-process lock;
- therefore it cannot be treated as the Demo's complete checkpoint publication authority.

The Demo checkpoint store may provide bounded local-process serialization and read-back integrity. It must be labelled **local checkpoint publication**, not proven power-loss durable, cross-process safe or system-wide crash recovery, until W1.11-G2/W2.16 gates are accepted.

## 9. Autosave policy

- Default enabled, 30-minute interval.
- Ordinary UI allows 10–60 minutes.
- Important user commits (e.g. explicit save, accepted document mutation, completed workspace operation) persist immediately; never wait for the periodic timer.
- Periodic save captures a consistent revision vector and skips/retries if a save is already in progress.
- The first single-threaded server checks the monotonic deadline between requests/serve-loop wakeups; no timer thread.
- Failure preserves the previous successful generation and does not advance last-success time.
- UI shows enabled/disabled, interval, last successful checkpoint, pending state and last error.
- Expert custom intervals outside 10–60 minutes remain deferred until a validated platform resource profile exists.

## 10. Known lifecycle constraint

GraphApplicationSupervisor currently:
- is explicitly in-process and not an OS process manager;
- invokes factory/dispatcher/close outside its Condition;
- uses a scalar inflight count and boolean close_claimed;
- has known factory-cancellation and dispatcher-failure close races documented in records/W4_15_A3_12_36_GRAPH_CALLBACK_TERMINAL_PROOF_SOURCE_API_CONSISTENCY_REVIEW_2026-12-09.md;
- does not provide immutable per-operation or terminal receipts.

The first Demo therefore serializes all app lifecycle operations through one HTTPServer thread and does not expose concurrent invoke/stop/close. This is a bounded product constraint, not a fix to the Graph supervisor. A later concurrent app host must first complete the Graph lifecycle receipt/token work and its deterministic race tests.

## 11. Exact implementation sequence

### D1.2 — neutral app descriptor/capability contracts (ACCEPTED; 20 focused tests)
- New runtime/demo_contracts.py
- New tests/test_demo_contracts.py
- Immutable bounded descriptor, capability enum, static factory-key type, workspace-relative reference and checkpoint envelope schemas.
- No imports from UI, Graph owner, filesystem or cloud modules; neutral data-only contract.

### D1.3 — DemoWorkspace owner (ACCEPTED; 16 workspace tests)
- New runtime/demo_workspace.py
- New tests/test_demo_workspace.py
- Root-dirfd confinement, no-follow path traversal rejection, bounded read/write/list/create/rename/delete, atomic local file replacement and explicit error types.
- No arbitrary host path exposure; no reuse of unsafe path resolution as the authority.

### D2 — composition and localhost adapter (ACCEPTED)
- One process-lifetime MainspaceDemoHost, single-thread loopback HTTPServer, bounded Host/Origin/CSRF/request/route validation and temporary workspace UI.
- D2.2 exact tests: 77 selected tests passed.

### D3.1 — descriptor v2 and Engineering Calculator (ACCEPTED)
- Static bundle table, persistent CAS/Registry publication, exact artifact manifest identity, per-instance GraphRuntime factory/context, capability-limited workspace view and calculator UI.
- 94 selected tests passed across D3.1 and its prerequisites.

### D3.2/D4 — remaining app surfaces and checkpoint
- Register Text Editor and File Manager through fixed adapters and shared user workspace.
- Add a Demo-specific checkpoint owner and autosave policy integrated with the serialized request loop.
- Reuse existing Graph/CAS/Registry as canonical authorities; do not create parallel registries.

## 12. Acceptance tests

D1.2:
- immutable descriptor validation, unknown schema/fields, invalid hash, invalid capability, mutable metadata rejection;
- exact application identity/version/catalog/plan/artifact binding;
- factory key cannot encode import path or command.

D1.3:
- path traversal, absolute/UNC/drive path, NUL, symlink at every component, symlink swap, special file, overlong path, excessive depth, byte/count limits;
- create/read/write/replace/rename/delete inside workspace;
- cross-workspace denial;
- failed atomic replace preserves previous content;
- no operation escapes root under concurrent filesystem mutation by the same test process where deterministic injection is possible.

D2:
- loopback-only bind, hostile Host/Origin rejection, CSRF, oversized/malformed body, unknown routes/methods, static content escaping, serialized lifecycle calls, bounded responses.

D4:
- canonical checkpoint hash/schema, previous-generation preservation, failed publication does not advance last-success, save/reopen, 30-minute default, 10–60-minute validation, important commit immediate save, monotonic clock replay, overlapping save rejection.

## 13. Current acceptance status

- D1.2 neutral contracts and D1.3 DemoWorkspace are accepted.
- D2.1 composition root and D2.2 localhost adapter are accepted.
- D3.1 Engineering Calculator is registered and callable; descriptor schema v2 includes entry_node_id.
- D3.2 Text Editor/File Manager accepted: two additional static Graph apps share one user workspace through exact-reference capability views; 100 combined selected tests passed.
- D4 local checkpoint publication/autosave accepted: schema v2 binds exact workspace manifest digest, bounded generation store preserves previous pointer, HTTP loop handles 30-minute default/10–60 minute settings and immediate important commits. 120 combined selected tests passed.
- D4 explicitly does not establish power-loss durability, cross-process fencing or W1.11-G2/W2.16 recovery.

## 14. Source/reference consultation

- R-APP-001 / docs/GRAPH_NATIVE_APPLICATION_ARCHITECTURE.md: adopt Graph identity, CAS, Registry, immutable plan, lease and in-process supervisor; reject arbitrary loader/process-isolation claims.
- R-UX-002/R-UX-005/R-UX-006 and W4.11–W4.14 accepted records: preserve bounded window/workspace/focus/input/accessibility/audio ownership; localhost UI remains an adapter.
- docs/PRE_DEMO_STANDING_AUTHORIZATION_POLICY.md: no Guest, VM, kernel, hardware, paid cloud or external side effects.
- docs/SYSTEM_AUTOSAVE_AND_CHECKPOINT_POLICY.md: default 30 minutes, ordinary 10–60 minutes and immediate important commits.
- Unified-AI-Project / R-AI-001 and IDE/Office/creative product comparisons are not triggered by this non-AI first pilot; consult them when those app classes are scheduled.

## 14. Current disposition

The contract is accepted as the design target. No Runtime/tests implementation has occurred in D1. No claim is made that the current UI, FsService or journal already meets it. The first source implementation must remain within the exact D1.2/D1.3 allowlists and their focused tests.
