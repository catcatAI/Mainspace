# W4.11-D3B0 — Workspace Service Owner Scope Acceptance

**Date:** 2026-12-06  
**Result:** ACCEPTED — exact pure-software owner scope  
**Next:** W4.11-D3B1 — Workspace service pure in-memory owner  
**Window close/delete:** EXCLUDED pending membership-drain protocol

## 1. Review basis

Reviewed `runtime/spatial_contracts.py`, `runtime/window_manager_model.py`, `runtime/window_manager.py`, `runtime/graph/model.py`, `runtime/presentation.py`, Spatial owner contracts and the D2C owner-readiness audit. Confirmed that the shared WorkspaceRef value exists, but no canonical Workspace service/catalog/active-selection runtime exists. `NodeKind.WORKSPACE` and `WindowSpec.workspace_id` are not a Workspace owner; L5 filesystem workspace is unrelated.

Added `docs/WORKSPACE_SERVICE_SCOPE.md` with ownership, feature boundary, typed model baseline, exact allowlist and acceptance matrix.

## 2. Accepted decisions

- Workspace service alone owns WorkspaceRef catalog, labels, ordering and active selection.
- WindowManager alone owns WindowRecord workspace membership and geometry.
- D3B1 supports create/select/reorder and immutable snapshots/selection acknowledgements.
- Close/delete is excluded until a two-phase WindowManager membership-drain protocol prevents new assignments and acknowledges zero remaining membership with exact generation/revision fencing.
- D3B1 uses the existing shared WorkspaceRef from `runtime.spatial_contracts`; no duplicate WorkspaceRef type.

## 3. Exact implementation/test allowlist

New `runtime/workspace_service.py` and `tests/test_workspace_service.py`, plus docs/plan/status/record/index updates. `runtime/spatial_contracts.py`, WindowManager model/runtime/replay and all external owner modules are read-only.

## 4. Safety

D3B0 is static review only; no code or tests were executed. No filesystem/L5, persistence, process, VM/Guest/KVM, kernel, namespace, mount, input/display hardware, device node/ioctl, firmware/driver, DMA/VFIO/PCIe passthrough or physical storage operations. A-grade daily-host protection preserved. No commit/push/reset/history rewrite.
