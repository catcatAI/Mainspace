# App Lifecycle Owner Export and WindowManager Adapter

**Work package:** W4.11-D3G1
**Status:** ACCEPTED — bounded pure-software in-process implementation
**Date:** 2026-12-07

## 1. Responsibility

GraphApplicationSupervisor remains the canonical owner of in-process App instance lifecycle. Its new lifecycle export is a narrow, read-only fact interface. AppLifecycleAdapter converts those facts to the shared WindowManager AppRuntimeState vocabulary. The adapter does not own App execution, catalog resolution, WindowManager state, or process management.

The existing diagnostic GraphApplicationSupervisor.snapshot() is deliberately not used. It reads runtime node details and process-global RSS. Lifecycle export reads only Supervisor-owned metadata and never traverses application.runtime, calls _process_rss_kb(), or returns application/dispatcher/factory handles.

## 2. Public lifecycle values

Implemented in runtime/graph/application_supervisor.py:

- AppLifecycleRecord: exact AppInstanceRef, InstanceState, last transition revision.
- AppLifecycleSnapshot: owner ID, owner generation, global source revision, deterministic immutable tuple of retained records.
- AppLifecycleEvent: owner ID/generation, exact AppInstanceRef, typed state, globally monotonic revision.
- AppLifecycleCursor: owner ID/generation/revision fence.
- AppLifecycleEventBatch: cursor revision, latest revision, explicit OK/GAP/STALE, immutable event tuple.
- lifecycle_snapshot() and lifecycle_events_since(cursor_or_revision).

AppInstanceRef uses Supervisor owner ID, UUID instance ID, generation 1 (IDs are not reused), immutable application ID and application version. An absent version is represented by the explicit "unversioned" sentinel because the shared reference requires a non-empty version string. Owner ID is generated once per Supervisor instance unless injected; a replacement using a persistent owner ID must be constructed with a strictly newer owner generation.

## 3. Revision and state publication

A source revision is incremented under the Supervisor condition lock at the same time each externally visible lifecycle transition is published:

- instance reservation: STARTING
- successful factory completion: RUNNING
- factory failure: FAILED
- dispatcher failure: FAILED
- explicit stop: STOPPING then STOPPED
- close-during-start: STOPPING then STOPPED
- close failure: FAILED

FAILED remains FAILED after deferred runtime close; no synthetic STOPPED event is emitted. For explicit stop, application close executes outside the Supervisor lock, and STOPPED is published only after close returns successfully. A close exception is represented as FAILED. No callbacks are called under the owner lock.

## 4. Bounded history and recovery

- Active instance count remains bounded by configured max_instances (1–32).
- Total retained lifecycle records are capped at 256. No terminal identity is silently evicted; a new start at capacity fails with explicit backpressure.
- Event journal retains at most 256 events.
- A cursor older than retained contiguous history returns GAP with no partial events.
- A cursor ahead of source revision or from another owner generation returns STALE.
- The consumer recovers GAP/STALE by obtaining a full immutable snapshot; it must not apply a partial batch.
- No persistence, process restart recovery, or durable event log is claimed.

## 5. Adapter behavior

Implemented in runtime/app_lifecycle_adapter.py:

- Maps STARTING/RUNNING/STOPPING/FAILED/STOPPED to the same-named AppRuntimeState.
- Does not synthesize SUSPENDED.
- Requires an initial complete snapshot and pins one owner ID/generation.
- Validates immutable tuple inputs, exact AppInstanceRef owner, record/event revisions, state types, event ordering and replay identity.
- Applies only contiguous revisions. Exact retained event replay is idempotent; conflicting, unknown, malformed, foreign or unrecognized stale replay fails closed.
- GAP/STALE batches return RESET_REQUIRED; caller must replace state from a fresh authoritative snapshot.
- Retains at most 256 records and 256 recent event receipts.
- Owner-generation replacement requires a new adapter instance and a full snapshot. Adapter mutation calls are single-consumer operations; callers must serialize concurrent snapshot/event application.

The adapter emits immutable AdaptedAppLifecycle values. It does not call WindowManager. A trusted caller may pass a value to the existing boundary:

    WindowManager.update_app_runtime(source_owner=..., app_instance=..., runtime_state=...)

That call remains explicit and owner-authorized. WindowManager still requires exact AppInstanceRef identity, updates matching nonterminal windows, and does not create/delete windows from lifecycle facts. An App with no windows creates no WindowRecord.

## 6. Authority and non-goals

Forbidden: adapter access to Supervisor _instances/_Instance, application runtime, dispatcher/factory, start/stop/invoke/close_all, Registry storage, Graph plans, process RSS/PID/procfs, OS process table, environment, command line, process tree, file descriptors, sockets, IPC, filesystem, network or hardware.

This implementation does not provide process isolation, sandboxing, kernel enforcement, OS scheduling, per-App resource attribution, cross-owner atomicity, persistent replay, or real WindowManager/OS integration. GraphApplicationSupervisor remains an in-process application lifecycle manager.

## 7. Verification

Focused and owner regression command:

    python3 -m pytest -q tests/test_supervisor_lifecycle_export.py tests/test_app_lifecycle_adapter.py tests/test_supervisor.py tests/test_spatial_contracts.py tests/test_window_manager_model.py tests/test_window_manager_runtime.py tests/test_window_manager_replay.py tests/test_workspace_service.py tests/test_display_mapping.py tests/test_policy_capability.py tests/test_focus_policy.py tests/test_shell_composition.py

Result: **381 passed**. Selected py_compile and git diff --check also pass. This is pure in-memory software evidence only.
