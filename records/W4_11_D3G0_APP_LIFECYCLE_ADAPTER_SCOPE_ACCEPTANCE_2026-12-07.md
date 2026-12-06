# W4.11-D3G0 — App Lifecycle Adapter Scope Review Acceptance

**Date:** 2026-12-07
**Result:** ACCEPTED — documentation/static-source review only
**Next:** W4.11-D3G1 — App lifecycle owner export and WindowManager adapter

## Inspected sources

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

## Findings

1. GraphApplicationSupervisor.snapshot() is diagnostic and too broad for WindowManager: it traverses runtime active/loaded node state and reads process-global RSS via /proc/self/status.
2. Supervisor currently exposes no immutable lifecycle-only snapshot, event stream/cursor, source revision or owner generation. Its retained _instances registry is private and terminal retention is not bounded by max_instances.
3. Existing AppInstanceRef already provides owner ID, instance ID, positive generation, application ID and version. Supervisor currently issues UUID instance IDs but does not publish this shared identity.
4. Existing WindowManager already accepts exact owner-origin AppRuntimeState events and updates all matching nonterminal windows. It does not start/stop Apps or create windows from lifecycle events.
5. Supervisor states map directly to STARTING/RUNNING/STOPPING/FAILED/STOPPED. SUSPENDED is not present and must not be synthesized.
6. Existing lifecycle state changes include start success/failure, invoke failure, stop, and close_all; a reliable event bridge requires revisions assigned atomically with state publication.

## Accepted decision

D3G1 is limited to a new bounded lifecycle-only Supervisor export and a separate pure-software adapter. The adapter consumes immutable public values only; no private _Instance access, broad diagnostic snapshot, runtime inspection, process telemetry, or process authority. Full snapshot and bounded revisioned event journal are required, with explicit GAP/RESET/BACKPRESSURE and generation fencing. Total retained lifecycle records are capped at 256; capacity rejects new starts rather than evicting terminal identities that WindowManager may still reference. Retirement acknowledgement is deferred to a separately reviewed contract. WindowManager consumption remains caller-driven through its existing exact AppInstanceRef lifecycle update boundary.

Exact identity, revision, replay, retention, security, failure and implementation allowlist are frozen in docs/APP_LIFECYCLE_WINDOW_ADAPTER_SCOPE.md.

## D3G0 change boundary

- Added only the D3G0 scope document and this acceptance record.
- Updated execution plans, project status and documentation/record indexes.
- No runtime source or test file changed.
- No tests were run; this was a static-source review package.
- git diff --check and working-tree scope audit are required before acceptance is finalized.
- No commit or push.
