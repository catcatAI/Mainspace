# W4.11-D3B0 — Workspace Service Owner Scope Review

**Date:** 2026-12-06
**Result:** ACCEPTED — exact pure-software Workspace owner scope
**Next:** W4.11-D3B1 — Workspace service pure software owner
**Window membership/close integration:** NOT INCLUDED

## 1. Static source review

Reviewed runtime/spatial_contracts.py (WorkspaceRef), runtime/window_manager_model.py (caller-supplied WorkspaceRef snapshots and membership association), runtime/window_manager_replay.py (fake Workspace owner only), runtime/presentation.py (legacy WindowSpec.workspace_id string), runtime/graph/model.py (descriptive NodeKind.WORKSPACE), and the existing WindowManager owner/readiness contracts.

No canonical Workspace service/catalog/order/active-selection runtime existed. Graph vocabulary and legacy presentation strings do not provide canonical Workspace identity. L5/filesystem workspace helpers are unrelated and excluded.

## 2. Accepted decisions

- Workspace service owns WorkspaceRef catalog, display labels, ordering, active selection and immutable snapshots/selection acknowledgements.
- WindowManager retains sole ownership of window records and window-to-workspace membership.
- Shell/WorkspaceNavigator owns navigation/overview presentation only.
- D3B1 implements create/select/reorder only. Close/delete is excluded until a separate two-phase membership-drain contract prevents new assignments and safely drains existing WindowManager membership.
- No caller-supplied empty boolean can authorize close.
- Capability decisions are injected and bound to exact request/fingerprint/requester/subject/issuer generation; no direct PolicyModule call.
- Graph NodeKind.WORKSPACE and legacy WindowSpec.workspace_id are not treated as canonical identity or auto-migrated.

Authoritative scope: docs/WORKSPACE_SERVICE_SCOPE.md.

## 3. Exact D3B1 allowlist

Allowed source: new runtime/workspace_service.py only.
Allowed tests: new tests/test_workspace_service.py only.
Read-only dependencies/regression: runtime/spatial_contracts.py (WorkspaceRef), runtime/window_manager.py, runtime/window_manager_model.py, tests/test_spatial_contracts.py, tests/test_window_manager_model.py, tests/test_window_manager_replay.py and tests/test_window_manager_runtime.py.

No other runtime/service/test files are authorized. Documentation, plan, status, acceptance record and index updates are allowed.

## 4. Safety and maturity

D3B0 was documentation/static-source review only. No Workspace runtime or tests were added/executed in that slice. No filesystem, process, network, display probe, device, L5, VM/Guest/KVM, kernel, GPU/display/audio/input hardware, firmware/driver or physical storage operations. No commit/push/reset/history rewrite. A-grade daily-host protection preserved.

D3B1 remains a bounded pure in-memory model and synchronous in-process façade. It does not claim persistence, IPC, real WindowManager integration or platform/hardware behavior.
