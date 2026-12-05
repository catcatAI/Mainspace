# Mainspace Static Import Map — 2026-12-05

## Method and limits

- Parsed Python AST for every `*.py` under `runtime/` and `applications/`.
- Recorded direct `import` and `from ... import ...` references whose module names resolve to local modules.
- This is a static import snapshot, not a complete runtime dependency graph.
- It does not capture dynamic imports, plugin registration, entry-point discovery, string-based factory lookup, filesystem/CAS references, callbacks, subprocesses, IPC, configuration-driven dependencies, or data/lifecycle/resource/security edges.
- A missing edge means “not found by this AST scan”, not “does not exist”.

## Key direct-import clusters

- `runtime.cli` is the command entrypoint and imports the legacy `runtime.supervisor.Supervisor`; individual subcommands lazily import additional subsystems. `runtime.__main__` delegates to `runtime.cli`.
- `runtime.supervisor.Supervisor` composes State, Storage, Journal, diagnostics, SelfCheck, SessionManager, Policy, Metrics, ResMgr, PowerAdapter, Mainspace, WireHost and Object/FS/Mem services.
- `runtime.resmgr.ResMgr` composes MigrationScheduler, QuarantineZone, UpdateManager, SnapshotStore, Scrubber, GCManager, KeyRotationManager and EventManager; it also calls into placement and diagnostics.
- `runtime.mainspace.manager.Mainspace` owns object tables, per-job HandleTables, service registry, name index, jobs, Policy and StickyCache.
- `runtime.services.fs`, `mem`, `objects` are Gate adapters over Mainspace and its Handle/Object contracts.
- `runtime.l5.supervisor` composes namespace, Landlock and Translator; Translator depends on Mainspace, FS service and L5 policy.
- `runtime.wire.host` uses framing and Gate contracts, starts a listener thread and per-connection threads.
- `runtime.inputrouting` depends on `runtime.display.DisplayBroker`; `runtime.winedisplay` also depends on DisplayBroker and invokes external subprocesses.
- `runtime.graph_store` depends on CAS and Graph; `runtime.application_registry` depends on CAS, Graph and Graph Catalog.
- `runtime.graph_supervisor.GraphApplicationSupervisor` is separate from the legacy OS Runtime Supervisor; it receives Registry/factory/dispatcher by injection.
- `runtime.scene` and `runtime.audio` depend only on Presentation contracts.
- `applications.unified_ai.contracts` has no direct runtime imports in this scan; preserve this isolation.

## Mainspace import graph (local edges)

```text
runtime.__main__ -> runtime.cli
runtime.cli -> runtime.supervisor (legacy OS runtime) + command-specific modules
runtime.supervisor -> state/storage/journal/diag/selfcheck/session/policy/metrics/resmgr/power/mainspace/wire/services
runtime.resmgr -> migration/quarantine/update/snapshot/scrub/gc/keyrotation/events/diag/placement
runtime.mainspace.manager -> contract + objects + policy
runtime.services.{fs,mem,objects} -> Mainspace + Handle/Gate/Object contracts
runtime.l5.supervisor -> namespace + Landlock + Translator
runtime.l5.translator -> L5 policy + Mainspace + FS service + Gate contracts
runtime.wire.host -> wire framing + Gate contracts
runtime.inputrouting -> runtime.display
runtime.winedisplay -> runtime.display + subprocess boundary
runtime.graph_store -> CAS + Graph
runtime.application_registry -> CAS + Graph + Graph Catalog
runtime.graph_supervisor -> injected application/registry/runtime collaborators
runtime.scene/audio -> runtime.presentation
applications.unified_ai.contracts -> (no local runtime import found)
```

## Confirmed source-level lifecycle and resource edges

| Component | Owns/creates | External or persistent boundary | Notes |
|---|---|---|---|
| Legacy `Supervisor` | Runtime state, SessionManager, Policy, ResMgr, Mainspace, Metrics, WireHost | state root files, Unix socket, process lock | Boot creates FS sandbox and starts WireHost; stop drains sessions and stops WireHost |
| `ResMgr` | migration/update/snapshot/scrub/GC/quarantine/key-rotation/event managers | optional psutil host disk/memory observations; decision/event files | Constructor calls `psutil.disk_usage("/")` or `virtual_memory()` when available; read-only host observation |
| `Mainspace` | object table, handle tables, services, jobs, sticky cache | Gate calls and mutable object data | Service handlers close over Mainspace |
| `FsService` | path-based file objects and per-object cursor | host filesystem under configured root | Constructor `mkdir(parents=True)`; handler reads/writes files; not equivalent to L5 pinned-FD path mediation |
| `MemService` | bytearray slots and byte budget | process memory | Slot allocation is in-process; no physical shared-memory mapping |
| `WireHost` | listener and connection threads | Unix domain socket | Starts threads; must be shut down before owner lifecycle ends |
| `L5Supervisor` | guest process, seccomp notification loop, translator | kernel namespace/Landlock/seccomp/process APIs | Do not invoke on daily host; only static review/mock tests under current A-level boundary |
| `WineDisplayBridge` | external command process | X11 / subprocess | Not a pure software-only display contract; no execution during this audit |
| `GraphApplicationSupervisor` | app instances, dispatcher, inflight counts | injected GraphRuntime/Application and Registry | In-process only; no OS process isolation |

## Critical collision found and corrected

The Graph Application Supervisor had replaced the existing `runtime/supervisor.py` module. That file is a public legacy entrypoint imported by `runtime.cli`, `ui.server`, and `tests/wire/test_reconnect.py`. The replacement removed `Supervisor`, causing a confirmed ImportError in `runtime.cli`.

Correction:
- Restored `runtime/supervisor.py` from the current repository baseline, preserving the legacy OS Runtime Supervisor API.
- Moved Graph Application Supervisor to `runtime/graph_supervisor.py`.
- Updated Graph Supervisor tests and Registry tests to import the new module path.
- Updated Graph architecture specification.

This is a concrete example of a migration dependency missed by path-level planning: a single filename was serving as a stable public API for several consumers.

## Decomposition guidance

1. Keep `runtime.supervisor.Supervisor` as the legacy OS lifecycle facade until a separately versioned RuntimeCore contract and migration adapter exist.
2. Keep `runtime.graph_supervisor.GraphApplicationSupervisor` independent; do not merge its lifecycle state machine with OS boot/shutdown.
3. Treat `runtime.cli` as an adapter/entrypoint, not the owner of subsystem logic. Extract command groups only after command-level imports and public behavior are inventoried.
4. Split `ResMgr` by capability boundaries only after its callback and accounting contracts are explicit; its callbacks currently mutate the owning manager's capacity counters.
5. Split Mainspace core from Gate service adapters only after Handle/Object/Policy ownership and revocation semantics are frozen.
6. DisplayBroker, InputRouter and WineDisplayBridge must be three distinct layers: pure frame/surface state, input routing, and external window capture.
7. L5 is a separate high-risk boundary; do not reorganize it in the same batch as ordinary runtime modules.

## Next audit batch

- Map ResMgr callbacks and accounting ownership.
- Map Supervisor boot/shutdown state transitions and persistence files.
- Map Gate/Handle/Object revocation and service closure ownership.
- Map all filesystem state roots, CAS roots, lock files, journals, snapshots and event schemas.
- Map UI server lifecycle and command consumers.
- Then produce proposed package boundaries and compatibility adapters; do not move additional files before this review.


## Persistent data and filesystem boundary inventory

| Data / resource | Owner | Path or format | Consumers | Lifecycle / risk |
|---|---|---|---|---|
| Runtime root | `runtime.storage.paths()` | caller root or `.runtime-state/` | Legacy Supervisor, CLI, UI | `paths()` creates root directory; construction is not side-effect free |
| Runtime journal | Journal helpers | `journal.jsonl` append-only JSONL | Legacy Supervisor boot replay/stop | Replay tolerates unknown kinds; append currently no explicit fsync |
| Runtime checkpoint | Journal helpers | `checkpoint.json` JSON | Legacy Supervisor boot/stop | temp suffix + replace; no directory fsync in this older path |
| Decision records | `runtime.diag` / Policy / ResMgr | `decisions.jsonl` JSONL | Supervisor, ResMgr subcomponents | Shared file path passed into many components |
| Runtime events | `runtime.diag` and ResMgr EventManager | `events.jsonl` JSONL | CLI/UI event views | There are two event mechanisms with separate owners/contracts |
| Runtime lock | Legacy Supervisor | `runtime.lock` exclusive-create PID file | Multiple runtime processes | Stale-lock recovery policy needs separate audit |
| Status | Legacy Supervisor | `status.json` | CLI/UI restore/status | Written on state transition; schema/version contract not explicit |
| FS sandbox | FsService | `<root>/fs-sandbox/` | Mainspace Gate FS | Path-based operations; constructor creates directory; not pinned-FD isolation |
| CAS blobs/manifests | CASStore | CAS-specific shard/manifests | Graph Catalog, artifacts, Registry | Independent root/lease/GC protocol; do not merge with legacy journal |
| Registry pointer | ApplicationRegistry | `applications.json` + lock | Graph app launch | Separate versioned registry snapshot protocol |

## Call and ownership edges confirmed by source review

- Legacy Supervisor constructs ResMgr and Mainspace once in its constructor; boot installs three Gate service handlers (Object, FS, Mem) and creates the boot job/session.
- FS/Object/Mem handlers are closures over the owning Mainspace; they mutate Mainspace object/handle tables and, for MemService, a separate slot dictionary.
- `FsService` stores absolute path strings in Mainspace object data; READ/WRITE/STAT/FSTAT/SEEK/LISTDIR later reopen those paths. This path-string model is distinct from the L5 Translator pinned-directory-FD design.
- ResMgr injects callbacks into UpdateManager, SnapshotStore, Scrubber and GCManager. Those callbacks mutate ResMgr-owned reservation/accounting/signal fields. Moving these classes without preserving callback direction and owner identity can break accounting.
- WireHost owns listener and connection threads and the Unix socket pathname. Legacy Supervisor owns WireHost start/stop.
- UI server constructs a new Supervisor per HTTP request and uses the same runtime root; this means multiple short-lived Supervisor objects may each instantiate ResMgr and perform read-only psutil capacity observation. The HTTP server itself uses ThreadingHTTPServer and is a separate process lifecycle.
- `runtime.cli` and `ui.server` are public adapters around the legacy Supervisor; they must not import GraphApplicationSupervisor as a substitute.

## Resource and security observations

- ResMgr's optional psutil use reads host disk capacity (`disk_usage("/")`) and falls back to host memory capacity. This is read-only but is a host-observation boundary and should become an injected CapacityProvider before isolation or multi-tenant use.
- Legacy runtime FS service is a convenience Gate service, not the Hardware-Safe L5 filesystem boundary. Do not infer L5 security properties from its path normalization.
- WireHost uses Unix-domain sockets and daemon threads; no network socket API is needed for this path, but socket pathname permissions/ownership deserve a dedicated security audit.
- L5Supervisor/Translator/Namespace/Landlock are high-risk kernel boundary code. The current G0 work only inventories their dependency edges; it does not execute them.
- DisplayBroker and InputRouter are in-memory software components; WineDisplayBridge has subprocess/X11 boundaries and must remain isolated from pure Presentation contracts.

## Remaining unknown edges

- Dynamic imports and plugin-like behavior beyond the grep/AST scan.
- Full ResMgr callback mutation/ordering and all accounting invariants.
- All state schemas and migration compatibility for journal/checkpoint/status/decision/event files.
- Stale runtime lock recovery and concurrent UI/CLI lifecycle behavior.
- Complete UI API consumer map and authorization boundary.
- Complete security capability propagation from L5/Policy to Mainspace Gate service handlers.


## Import-cycle scan

- AST-derived local direct-import graph: **0 strongly connected components** found.
- This does not prove runtime acyclicity: dynamic imports, callbacks, event subscriptions and factory registries are outside the scan.
- Import-time native library binding: L5 modules call `ctypes.CDLL` at module import; this loads libc handles but does not itself invoke namespace, mount, Landlock or seccomp setup syscalls.

## G0-B: ResMgr ownership, callbacks and accounting

### Ownership model

ResMgr is not a thin facade over independent services. It is currently the composition root and accounting owner for:
- MigrationScheduler (job state is owned by scheduler; tier transition callback mutates ResMgr object ledger).
- QuarantineZone (owns quarantine entries/bytes; its bytes are included in system reserve R).
- UpdateManager (owns staged versions/root generations; ResMgr owns reservation P and committed-update U counters).
- SnapshotStore (owns snapshot records; ResMgr owns snapshot U counter).
- Scrubber (owns blob verification state; signal callback mutates ResMgr health signals).
- GCManager (owns blob/root/candidate graph; ResMgr owns GC U counter).
- KeyRotationManager (owns rotation jobs; callbacks append decisions).
- EventManager (owns event/dedup state and events log).

### Callback edge table

| Child | Injected callback | Mutated owner state | Lifecycle point |
|---|---|---|---|
| UpdateManager | reserve_fn | ResMgr _inflight (P) | stage |
| UpdateManager | release_fn | ResMgr _inflight (P) | verify failure, commit, rollback |
| UpdateManager | commit_fn | ResMgr _committed_update_bytes (U) | commit |
| UpdateManager | rollback_commit_fn (new) | ResMgr _committed_update_bytes (U) | committed rollback |
| SnapshotStore | add_used_fn/remove_used_fn | ResMgr _snapshot_bytes (U) | create/delete/prune |
| GCManager | add_used_fn/remove_used_fn | ResMgr _gc_bytes (U) | register/unregister/sweep/collect |
| Scrubber | signal_fn | ResMgr _signals | repair/isolate |
| MigrationScheduler | job.on_commit/on_rollback | ResMgr _objects[obj_id].tier and decision log | job completion/failure |
| KeyRotationManager | job.on_commit/on_rollback | decision log (objects/key IDs are owned by rotation jobs) | job completion/failure |

### Verified accounting bugs and correction

Two bugs were reproduced using temporary directories and synthetic capacity values:

1. Committed update rollback switched the root pointer but called release_fn against P, which was already zero; committed update U remained charged.
2. Verify failure released a reservation, but a later rollback of the failed version released it a second time. Since P was a single aggregate counter, this consumed capacity reserved by a different staged update.

Corrections:
- StagedVersion tracks reservation_released and committed_accounted.
- UpdateManager releases each version's reservation at most once.
- A distinct rollback_commit_fn reverses committed U accounting; it is not confused with release of in-flight P.
- ResMgr supplies a strict committed-byte underflow check.
- release_reservation now rejects over-release with MS_E_RESERVATION_UNDERFLOW and leaves P unchanged instead of silently clamping to zero.
- ResMgr's UpdateManager release adapter raises if reservation release reports failure, so UpdateManager does not mark a failed release as complete.
- Committed rollback reverses accounting before changing authoritative root/status; if accounting reversal is unavailable or fails, rollback returns failure without switching the pointer.

Regression tests:
- over-release does not consume another reservation;
- committed update rollback returns U to its previous value;
- rollback of a failed update does not release another staged version's reservation.

### Other boundaries / unresolved risks

- SnapshotStore and GCManager currently catch and suppress exceptions from accounting callbacks. Their internal state mutation can proceed even if a future injected accounting callback fails. Current ResMgr callbacks are simple integer updates, but this error policy must be explicit before extraction.
- ResMgr has no explicit synchronization around capacity check + mutation, object ledger, health signals or callback accounting. Wire/UI concurrency needs a separate race audit before making ResMgr multi-threaded or extracting independent workers.
- reserve(size, ttl, actor) accepts TTL and actor, but TTL is recorded only; there is no reservation identity or expiry scheduler. Reservations are currently aggregate bytes, not individually addressable leases.
- Migration/KeyRotation callback exceptions are caught by schedulers and trigger rollback; callback contracts differ from Snapshot/GC's swallowed accounting errors.
- Decision records and EventManager's events log are separate formats/owners. Event persistence append errors are swallowed; decision append errors may propagate from decision_record.
- ResMgr capacity observation uses psutil host-wide disk/memory values when no explicit raw capacity is supplied. Keep this as an injected read-only provider in any future extraction.
- ResMgr is a composition root plus a mutable accounting ledger. Split child managers from the facade only after the accounting port, callback failure policy, concurrency model and durable state ownership are formalized.


## G0-C: Legacy Supervisor lifecycle and persistence

### State ownership and transitions

- Legacy OS lifecycle state is owned by runtime.supervisor.Supervisor and constrained by runtime.state.TRANSITIONS.
- Boot sequence: acquire O_EXCL PID lock → BOOTING transition → read checkpoint/journal → replay → self-check → register Mainspace services/create boot job → open boot session → attempt WireHost start → READY or DEGRADED → checkpoint/event.
- Stop sequence: shutdown decision → DRAINING transition → simulated drain → close sessions → checkpoint → append runtime_stop journal entry → STOPPED/STOPPED_UNCLEAN transition → event → stop WireHost → release lock.
- restart calls stop, then directly assigns OFFLINE and replaces SessionManager before start.
- timeout_ms is accepted by stop but not used by the current drain implementation.
- start/stop do not consistently check the boolean result of _transition; illegal transitions can be followed by later teardown/persistence work.

### Persistence contracts actually present

| File | Writer | Reader | Format | Current behavior |
|---|---|---|---|---|
| runtime.lock | Supervisor._acquire_lock | O_EXCL existence check | PID text | No PID liveness/stale recovery; previously release could unlink without ownership (fixed in this pass) |
| status.json | Supervisor._persist_status | CLI/UI _restore_state | JSON state/pid/time/session IDs | Direct write_text, not atomic/fsynced; restore catches all errors and ignores corruption |
| checkpoint.json | journal.write_checkpoint | Supervisor.start/stop | JSON {state, booted_at?} | Fixed .tmp + replace; no file/directory fsync or schema version |
| journal.jsonl | Supervisor.stop only | Supervisor.start replay | JSONL | Reducers support session/job events, but no runtime producer for those events was found; runtime_stop is ignored by replay |
| decisions.jsonl | decision_record across modules | diagnostics/why | JSONL decision schema | Append-only; no fsync/locking/schema version |
| events.jsonl | diag.event and EventManager | Event views (EventManager currently in-memory for its own events) | Two distinct JSONL record shapes | Not one unified event source; EventManager persistence failures are swallowed |

### Recovery limitations

- The journal replay reducer supports session_open/session_close/job_start/job_end, but source search found no producers for these record kinds. The only Supervisor journal append is runtime_stop, which replay ignores.
- status.json restores only RuntimeState and session IDs. It does not restore original session type/quotas/display instance, Mainspace object/Handle tables, job tree, Gate state, MemService slots, metrics, ResMgr ledgers, child manager jobs, or WireHost connections.
- _restore_state catches every exception and silently leaves partial/default state; it is best-effort reconstruction, not authoritative recovery.
- For READY/DEGRADED state, _restore_state re-registers in-memory services and creates a boot job. FsService construction may create the fs-sandbox directory, so a nominally read-only status request can have a filesystem side effect if the directory is absent.
- UI endpoints create a fresh Supervisor for each request; status/events/why then query fresh in-memory managers plus selected persisted logs. They must not be interpreted as a live view of the original process's in-memory runtime.

### Lock and shutdown findings

- _release_lock previously unlinked runtime.lock even when this Supervisor had no lock FD. A read-only restored Supervisor could therefore remove another process's lock.
- Corrected: lock release requires an owned FD and matching (st_dev, st_ino) identity before unlinking. Two tmp_path tests protect non-owner and replaced-path cases.
- Stale lock recovery remains unresolved: O_EXCL PID file can remain after crash and there is no safe PID/start-time validation or advisory flock protocol.
- start has no encompassing exception cleanup after lock acquisition; exceptions during replay/service bootstrap/checkpoint can leave lock held until process exit.
- stop persists STOPPED before WireHost.stop; a failure/crash during wire shutdown can leave status inconsistent with active socket state.
- WireHost joins the accept thread but does not join each connection handler thread; closing sockets asks them to exit but does not prove all handlers have drained before stop returns.
- stop's timeout_ms is currently informational; no deadline is enforced for active sessions/requests.
- State transition legality is not consistently enforced at each step (transition return values are often ignored).

### Extraction decision

Keep Supervisor as the single lifecycle owner until a versioned RuntimeLifecycle contract exists. Persistence must be split into:
1. status snapshot (observational, atomic, schema-versioned);
2. event journal (authoritative transitions with sequence and reducer coverage);
3. process ownership lock (kernel advisory lock or robust lease protocol);
4. reconstructible service state (explicitly classified durable vs ephemeral).

Do not claim crash recovery or persistent OS runtime state based on current status/checkpoint files.


## G0-D: Mainspace Object / Handle / Gate ownership

### Ownership observed

- Mainspace owns the global object dictionary, name index, per-job HandleTables, service registry, job set, policy reference and StickyCache.
- HandleTable owns entries, generation/index allocation, rights bits, scope, refcount and lifecycle state.
- FsService and ObjectsService create MsObjects through Mainspace and grant per-job handles.
- MemService owns its own slot→bytearray map and used-byte counter; the MsObject stores only slot/size references.
- Gate handlers are closures over Mainspace (and for MemService, the MemService instance). They are not independent stateless adapters.

### Confirmed mismatches / missing contracts

1. create_object accepts job_id but ignores it. Namespace.PER_JOB is therefore not enforced by object creation.
2. name_index key is only (namespace, name), not job/tenant scope. Same-name per-job objects overwrite each other's index entry.
3. close_handle removes the MsObject immediately after closing one handle. If another job/handle references the same object, that other handle remains present but resolves to a missing object.
4. destroy_job removes objects referenced by its handles but does not remove corresponding name_index entries. It also has no cross-job reference check.
5. HandleTable.acquire/release and refcount grace semantics are not wired into Mainspace.gate dispatch. Mainspace.close_handle can remove an object while an acquired reference would theoretically still be active.
6. Mainspace accesses HandleTable private _entries for generation checks; this couples manager to table implementation.
7. HandleTable.check_rights checks only rights bits and does not reject FREED/CLOSING/REVOKING states. Callers must currently check state separately.
8. Mainspace.gate does not call PolicyModule.query; a source search found no policy query/trust/deny use in Mainspace or Gate services. The comment says PO_OPEN is allowed in this minimum implementation. Policy integration is therefore not an enforced gate boundary.
9. Gate handlers execute on WireHost connection threads, while Mainspace maps, HandleTables and MemService slots have no shared synchronization contract.
10. MemService owns allocation accounting independently from ResMgr; there is no AccountingPort link from its slot allocation to the system-wide capacity ledger.

### Safe reproduction (in-memory only)

A pure Python reproduction can:
- create two jobs;
- create one PER_JOB object;
- grant a handle to each job;
- close one handle;
- observe that the other handle entry remains but Mainspace.get_object(object_id) returns None.

A second pure Python reproduction can create two PER_JOB objects with the same name and observe the global name index only returns the second object.

These are ownership/namespace contract defects, not evidence of kernel or hardware behavior.

### Extraction decision

Do not split Mainspace manager, HandleTable or Gate services yet. First define:
- object ownership scope (job/tenant/global) and namespace-key format;
- object reference/handle reference semantics and finalizer policy;
- acquire/release around every dispatched handle operation;
- job destroy as a revocation barrier with in-flight drain;
- public HandleTable API replacing private _entries access;
- policy decision points and default-deny/defer semantics;
- thread-safety/serialization owner;
- MemService allocation accounting integration.

Preserve Gate IDs, method IDs, rights bits and error codes as compatibility contracts during any later extraction.
