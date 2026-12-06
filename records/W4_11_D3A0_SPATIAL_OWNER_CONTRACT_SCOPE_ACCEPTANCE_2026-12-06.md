# W4.11-D3A0 — Shared Spatial Owner-contract Extraction Scope Acceptance

**Date:** 2026-12-06  
**Result:** ACCEPTED — exact pure-software extraction scope  
**Next:** W4.11-D3A1 — shared spatial contract extraction  
**Owner integration:** NOT AUTHORIZED

## 1. Review

Reviewed the actual shared type definitions and import sites in `runtime/window_manager_model.py`, `runtime/window_manager.py` and `runtime/window_manager_replay.py`, plus the D2C canonical owner readiness matrix.

The same immutable identities/projections are required by WindowManager, Workspace, DisplayMapping, FocusPolicy, Shell and Presentation owners. Keeping them defined inside the WindowManager implementation module would create an undesirable import direction and encourage duplicate value classes.

Added `docs/SPATIAL_OWNER_CONTRACT_EXTRACTION_SCOPE.md` with the exact type set, import direction, compatibility requirements, source/test allowlist and acceptance matrix.

## 2. Accepted decision

D3A1 creates only `runtime/spatial_contracts.py` for shared immutable value contracts and relocates/re-exports the listed types from the WindowManager modules. Existing import paths and positional constructor semantics must remain compatible. Canonical mutable state stays with its existing owner. No service owner implementation is added.

Exact D3A1 allowed source files: new `runtime/spatial_contracts.py`, plus `runtime/window_manager_model.py`, `runtime/window_manager.py` and `runtime/window_manager_replay.py` for type imports/re-exports only. Tests: new `tests/test_spatial_contracts.py` and explicit G1/G2/D2B regression files.

## 3. Safety

D3A0 is static review only. No runtime code or tests were executed. No service integration, filesystem, process, VM/Guest/KVM, kernel, namespace, mount, L5, GPU/display/audio/input hardware, device node/ioctl, firmware/driver, DMA/VFIO/PCIe passthrough or physical storage operation. A-grade daily-host protection preserved. No commit/push/reset/history rewrite.
