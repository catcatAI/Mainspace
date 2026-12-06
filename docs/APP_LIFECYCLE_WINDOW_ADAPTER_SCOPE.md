# W4.11-D3G0 — App Lifecycle → WindowManager Adapter Scope

**Status:** ACCEPTED — static source/contract review only
**Date:** 2026-12-07
**Next:** W4.11-D3G1 — bounded App lifecycle owner export and WindowManager adapter

## 1. Decision

D3G1 is authorized only as a bounded, in-process, read-only lifecycle fact bridge from GraphApplicationSupervisor to WindowManager. It is not a process manager, App launcher, scheduler, runtime inspector, or authority broker.

The existing GraphApplicationSupervisor.snapshot() is explicitly unsuitable as the adapter source. It traverses each instance runtime to read active/loaded graph-node data and calls _process_rss_kb() for process-global /proc/self/status RSS. It also returns execution/process metadata unrelated to WindowManager. The adapter MUST NOT call or wrap this broad snapshot.

The Supervisor currently has no App instance generation, lifecycle revision, event cursor, immutable lifecycle-only snapshot, or bounded event history. D3G1 must add a narrow owner export before the adapter can be correct. Do not invent these APIs in the adapter by reading _instances or _Instance private fields.

## 2. Source audit

Audited:
- runtime/graph/application_supervisor.py
- runtime/application_registry.py
- runtime/spatial_contracts.py
- runtime/window_manager_model.py
- runtime/window_manager.py
- tests/test_supervisor.py
- tests/test_application_registry.py
- tests/test_window_manager_model.py
- tests/test_window_manager_runtime.py
- tests/test_window_manager_replay.py
- plans/MAINSPACE_WINDOW_MANAGER_PLAN.md

### GraphApplicationSupervisor

- InstanceState: STARTING, RUNNING, STOPPING, FAILED, STOPPED.
- start() allocates a UUID instance ID and stores an in-process _Instance; IDs are not intentionally reused.
- invoke() changes RUNNING to FAILED on dispatcher exception, decrements in-flight count, and closes the application when failed work drains.
- stop() moves RUNNING to STOPPING, waits for in-flight calls, closes the application, then publishes STOPPED.
- close_all() closes the supervisor and stops retained instances.
- snapshot() is a broad diagnostic API, not a lifecycle contract. It reads runtime active_node_ids and loaded_node_ids, plan hashes/counts, in-flight/error/timestamps and process-global RSS.
- Active count is bounded by max_instances (1–32), but _instances retains terminal instances and retained history is not bounded by this limit.
- The supervisor is explicitly in-process and does not spawn/manage OS processes.

### Existing spatial contract and WindowManager

- AppInstanceRef already carries owner_id, instance_id, positive generation, application_id, and application_version.
- AppRuntimeState includes STARTING, RUNNING, STOPPING, SUSPENDED, FAILED, STOPPED.
- Supervisor has no SUSPENDED state; D3G1 must not synthesize suspension from hidden/minimized windows or process pressure.
- WindowRecord binds an exact AppInstanceRef and AppRuntimeState.
- create_window accepts only STARTING/RUNNING; PREPARING maps from STARTING, READY maps from RUNNING.
- update_app_runtime accepts an owner-origin lifecycle fact for the exact AppInstanceRef and updates all matching nonterminal windows. Non-RUNNING state clears its active window.
- WindowManager does not own App catalog identity, App execution, start/stop, or process state.
- Existing tests cover generation mismatch and lifecycle updates; D3G1 adds adapter/export coverage, not a replacement WindowManager lifecycle model.

### Existing registry

runtime/application_registry.py is a compatibility facade for the Graph-native durable catalog. Catalog/version selection is not live instance lifecycle. D3G1 must not read Registry storage or resolve application plans to produce runtime facts.

## 3. Canonical identity and generation

The canonical outbound identity is the existing AppInstanceRef:

- owner_id: stable logical GraphApplicationSupervisor owner identity, distinct from a Python object address.
- instance_id: Supervisor-issued UUID for one instance lifetime.
- generation: positive per-instance generation, initially 1 for each never-reused UUID. If future implementations permit ID reuse, generation must monotonically increase and stale references must remain rejected.
- application_id and application_version: immutable catalog identity captured at start; absent version must be represented explicitly by a documented stable sentinel or the source contract must be extended before D3G1. Never silently substitute a currently active catalog version.

The adapter has its own explicit positive owner_generation. Restart/replacement of the Supervisor or adapter owner increments this generation. A new owner generation invalidates prior adapter cursors and requires a full snapshot. It must not be inferred from wall-clock time or Python object identity.

## 4. Lifecycle-only source contract required in D3G1

Add a narrow public immutable export to runtime/graph/application_supervisor.py (exact names are D3G1 implementation detail, semantics are fixed):

1. A frozen lifecycle record contains only AppInstanceRef-source identity fields and InstanceState equivalent, plus a monotonic lifecycle revision. It MUST NOT expose application/runtime/dispatcher/factory objects, graph nodes, loaded/active node IDs, plan internals, errors/tracebacks, timestamps, in-flight counters, RSS, PID, command line, environment, process tree, file descriptors, sockets, or OS handles.
2. A snapshot is a detached immutable tuple of lifecycle records plus owner_id, owner_generation, and source_revision. Records are deterministic and bounded. No mutable _Instance references escape.
3. State changes that affect externally visible lifecycle facts advance a strictly monotonic source revision under the Supervisor condition lock. A transition revision is assigned at the same point its state becomes visible.
4. A bounded event journal (maximum 256 retained events) supports events_since(cursor). Events carry exact AppInstanceRef, typed state, and source revision. No callbacks are invoked while holding the Supervisor lock.
5. If a cursor is older than retained history, belongs to another owner generation, or has a revision gap, return an explicit GAP/RESET result; the adapter must recover by taking a full immutable snapshot. Never silently skip events.
6. Total retained lifecycle records are hard-capped at 256 (including terminal instances); active instances remain capped by the existing 1–32 max_instances. D3G1 must reject a new start reservation with explicit BACKPRESSURE when the retained-record cap is reached. It must not silently evict terminal records: WindowManager may still hold windows bound to those exact AppInstanceRefs. Any future retirement/acknowledgement handshake requires its own scope review; D3G1 does not invent one.
7. Export reads only Supervisor-owned lifecycle metadata. It must not call snapshot(), inspect application.runtime, call _process_rss_kb(), or perform filesystem/process inspection.

FAILED is a lifecycle state even if runtime close is deferred until in-flight work drains. STOPPED is published only after the Supervisor's existing stop/close path reaches that state. Exporting a state does not initiate or accelerate cleanup.

## 5. Adapter semantics

The D3G1 adapter is a separate pure-software module. It consumes only the narrow immutable lifecycle snapshot/event results; it never reaches into Supervisor internals.

- Convert InstanceState to matching AppRuntimeState: STARTING/RUNNING/STOPPING/FAILED/STOPPED. No SUSPENDED mapping exists.
- Preserve exact AppInstanceRef identity and source revision. Do not key only by application_id; multiple concurrent instances of one App are valid.
- Events are ordered by source revision. Duplicate exact revision/event is idempotent; conflicting duplicate, out-of-order revision, foreign owner/generation, unknown state, malformed identity, or stale generation fails closed.
- On GAP/RESET, discard incremental assumptions and rebuild adapter state from one complete snapshot before emitting any subsequent event.
- Publish immutable adapter snapshots and typed lifecycle facts. No callbacks into WindowManager while holding adapter lock.
- WindowManager consumption remains an explicit caller/owner action using its existing update_app_runtime(source_owner, app_instance, runtime_state) boundary. Adapter does not mutate WindowManager directly and does not create/delete windows.
- Existing WindowManager behavior is preserved: exact AppInstanceRef match only; terminal WindowLifecycle records remain governed by WindowManager close/failure transitions. App STOPPED/FAILED updates runtime state; it does not silently delete or close window records.
- A lifecycle fact for an App with no retained WindowRecords is harmless and must not create one.

## 6. Failure, replay, and resource rules

- Full snapshot is authoritative only for the exact Supervisor owner ID/generation and source revision it carries.
- A source revision must never move backward within one owner generation.
- Event journal and retained lifecycle records (256 total) and adapter state are bounded; admission at capacity returns explicit backpressure/reset rather than unbounded growth. No terminal record is implicitly evicted; a future retirement handshake is separately gated.
- A restart/owner-generation change requires full snapshot; old events and cursors are STALE.
- No partial snapshot may be promoted as complete.
- No cross-owner atomicity is claimed between Supervisor, adapter, WindowManager, Workspace, Shell Composition, or FocusPolicy.
- No persistence/restart recovery is claimed. This is process-local state only.
- No external callback, filesystem access, process telemetry, network, IPC, or hardware operation occurs in the adapter path.

## 7. Security and authority boundaries

Allowed:
- Read-only lifecycle facts produced by the canonical Supervisor owner.
- Convert typed state and preserve generation/revision metadata.
- Return immutable snapshots, typed events, explicit stale/gap/backpressure results.

Forbidden:
- WindowManager calling start, stop, invoke, close_all, factory, dispatcher, or any application object.
- Adapter holding or exposing Supervisor private _Instance, runtime, dispatcher, factory, or application handles.
- App lifecycle adapter granting capabilities, resolving catalog versions, inspecting graph execution plans, or changing policy.
- Treating visibility/minimization as suspension or termination.
- Reading host process RSS/PID/procfs, command line, environment, process tree, OS process table or resource telemetry.
- Claiming process isolation, OS scheduling, sandboxing, kernel enforcement, or per-App resource attribution.

## 8. Exact D3G1 implementation allowlist

D3G1 may modify only:

1. runtime/graph/application_supervisor.py — additive lifecycle-only immutable record/snapshot/event export, owner generation/source revision, bounded event journal and explicit gap/backpressure semantics. Preserve existing public API and broad snapshot() compatibility.
2. runtime/app_lifecycle_adapter.py — new pure-software adapter consuming only the narrow public export; immutable state, exact AppInstanceRef conversion, revision/generation fencing, bounded replay/reset behavior.
3. tests/test_supervisor_lifecycle_export.py — new pure/in-memory Supervisor export tests.
4. tests/test_app_lifecycle_adapter.py — new pure/in-memory adapter tests.
5. docs/APP_LIFECYCLE_WINDOW_ADAPTER_ARCHITECTURE.md — implementation contract and usage boundary.
6. records/W4_11_D3G1_APP_LIFECYCLE_ADAPTER_ACCEPTANCE_2026-12-07.md — evidence and limitations.
7. Relevant plan/status/index files.

Do not modify runtime/window_manager_model.py, runtime/window_manager.py, runtime/spatial_contracts.py, runtime/application_registry.py, process/runtime execution, Graph catalog, Presentation, FocusPolicy, Shell Composition, InputRouter, OS launcher, or hardware/backend code. If D3G1 proves any of these changes necessary, stop and submit a new scope review.

## 9. D3G1 acceptance matrix

- Supervisor export returns immutable detached lifecycle-only data and never touches runtime/diagnostic/process telemetry.
- Source revision is monotonic across every externally visible state transition, including start success/failure, invoke failure, stop, and close_all.
- Exact AppInstanceRef includes stable owner identity and generation; owner-generation rotation invalidates old cursors.
- Event journal and 256-record total retention bounds, start backpressure at retention capacity, cursor gap detection and full-snapshot reset are tested; no implicit terminal eviction.
- Multiple instances of one application remain distinct.
- Exact event replay is idempotent; conflicting, stale, reordered, foreign-owner and malformed events fail closed.
- FAILED while in-flight work drains and STOPPED only after close path are represented without invented transitions.
- Adapter does not call Supervisor mutating methods or read private fields.
- Existing WindowManager lifecycle tests remain unchanged and pass as regression.
- Explicit test allowlist, py_compile and git diff --check pass.
- No filesystem/process/network/IPC/hardware test is included.

## 10. Review limitations

This review is based on static source and existing tests. No runtime or test files were changed and no test suite was run for D3G0. D3G1 remains a pure in-process software package; it does not make GraphApplicationSupervisor an OS process manager or establish process isolation.
