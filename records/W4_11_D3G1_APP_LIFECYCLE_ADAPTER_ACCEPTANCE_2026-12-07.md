# W4.11-D3G1 — App Lifecycle Owner Export and WindowManager Adapter Acceptance

**Date:** 2026-12-07
**Result:** ACCEPTED — bounded pure-software in-process implementation
**Next:** W4.11-D3H0 — cross-owner integration scope/readiness review (static)

## Delivered allowlist

- runtime/graph/application_supervisor.py: additive immutable lifecycle record/snapshot/event/cursor/batch types, owner identity/generation, monotonic source revision, 256-event journal, 256-record hard bound and explicit GAP/STALE/backpressure.
- runtime/app_lifecycle_adapter.py: separate read-only adapter, exact AppInstanceRef/state mapping, owner-generation fencing, contiguous revision/replay validation, immutable outputs and reset-required behavior.
- tests/test_supervisor_lifecycle_export.py
- tests/test_app_lifecycle_adapter.py
- docs/APP_LIFECYCLE_WINDOW_ADAPTER_ARCHITECTURE.md
- Plan/status/documentation/record indexes updated.

## Acceptance evidence

Focused plus selected owner regression:

    python3 -m pytest -q tests/test_supervisor_lifecycle_export.py tests/test_app_lifecycle_adapter.py tests/test_supervisor.py tests/test_spatial_contracts.py tests/test_window_manager_model.py tests/test_window_manager_runtime.py tests/test_window_manager_replay.py tests/test_workspace_service.py tests/test_display_mapping.py tests/test_policy_capability.py tests/test_focus_policy.py tests/test_shell_composition.py

**381 passed in 0.77s.**

The selected regression includes Supervisor compatibility, shared spatial contracts, WindowManager model/runtime/replay, Workspace, DisplayMapping, Capability Policy, FocusPolicy and Shell Composition.

- py_compile passed for Supervisor, compatibility facade and adapter.
- git diff --check passed.
- Source assignment audit confirms each externally visible lifecycle state transition is paired with revision publication.
- Tests cover STARTING/RUNNING/STOPPING/STOPPED, factory/invoke failure, deferred close, close completion ordering, cursor generation, journal gap, retention backpressure, exact replay, malformed/foreign values and adapter reset.
- No runtime/WindowManager/spatial shared contract changes were needed beyond the accepted allowlist.

## Boundaries retained

No WindowManager direct mutation/callback, App start/stop authority, Registry/Graph plan resolution, runtime inspection, process telemetry, filesystem/network/IPC, persistence, process isolation, OS scheduling, kernel, display/input hardware or device operations. No cross-owner atomicity is claimed. No commit or push.

## Next gate

Before real cross-owner replay, D3H0 must statically inventory each accepted owner's public snapshot/event/request/ack boundary, source generation and revision domains, freshness rules, lock/callback rules, failure/reset/backpressure semantics, and exact integration test allowlist. D3H0 is review-only; D3H1 may then implement a bounded in-memory integration harness without changing canonical owner modules unless separately authorized.
