# W4.11-D3A1 — Shared Spatial Owner-contract Extraction Acceptance

**Date:** 2026-12-06  
**Result:** ACCEPTED — IMPLEMENTED / MODEL-TESTED  
**Next:** W4.11-D3B0 — Workspace service owner scope review  
**External owner integration:** NOT IMPLEMENTED

## 1. Delivered

- New `runtime/spatial_contracts.py` with `SPATIAL_CONTRACT_VERSION = "spatial/1"`.
- Moved shared immutable App/window/workspace/display identity values, logical geometry, Focus/Workspace/Presentation handoff values, WindowProjection/acknowledgement values and `SpatialContractError` into the neutral module.
- `runtime/window_manager_model.py` imports and re-exports the shared types; `ModelError` remains a compatibility alias of `SpatialContractError`.
- `runtime/window_manager.py` imports and re-exports WindowProjection values from the neutral module.
- `runtime/window_manager_replay.py` uses shared WindowProjectionAck/Outcome values; `ShellProjection` and `ShellCompositionOutcomeKind` remain compatibility aliases for the fake-owner harness.
- New `tests/test_spatial_contracts.py` verifies exact class identity across import paths, positional constructor compatibility, enum values, frozen behavior, error alias, standard-library-only imports, unique shared type definitions and legacy projection validation behavior.
- New `docs/SPATIAL_OWNER_CONTRACTS.md` explains the neutral shared value contract and ownership boundaries.

## 2. Test evidence

Exact explicit commands:

```bash
python3 -m pytest -q tests/test_spatial_contracts.py
python3 -m pytest -q tests/test_window_manager_model.py
python3 -m pytest -q tests/test_window_manager_replay.py
python3 -m pytest -q tests/test_window_manager_runtime.py
python3 -m pytest -q tests/test_spatial_contracts.py tests/test_window_manager_model.py tests/test_window_manager_replay.py tests/test_window_manager_runtime.py
```

Results:

- Spatial contract tests: **12 passed**.
- G1/D1 model: **71 passed in 0.06s**.
- G2 fake-owner replay: **27 passed in 0.05s**.
- D2B runtime façade: **29 passed in 0.05s**.
- Combined explicit regression: **139 passed**.

## 3. Static checks

- `py_compile` for all eight source/test files: PASS.
- AST boundary audit found no file open, subprocess/process launch, sleep, fork/unshare, socket or device API calls.
- AST import-direction audit confirmed `runtime/spatial_contracts.py` imports no `runtime.*` implementation modules.
- `git diff --check`: PASS.
- Existing G1/G2/D2B test files were not modified; old public import paths remain compatible by exact class identity.

## 4. Evidence boundary

D3A1 is shared Python value-contract extraction only. It does not provide wire serialization, IPC, persistent compatibility, Workspace/DisplayMapping/FocusPolicy/Shell services, PolicyModule rules, Graph lifecycle adapters, compositor/display output or hardware/platform evidence.

Next is D3B0, a separate Workspace service owner scope review. Real external owner integration remains blocked until each canonical owner exists and passes its own gate.

## 5. Safety

Only the D3A1 exact source/test allowlist was modified. Tests were explicit pure in-memory files; no `tmp_path`/`tmpdir`, filesystem fixture, broad pytest discovery, process launch, VM/Guest/KVM, kernel, namespace, mount, L5, GPU/display/audio/input hardware, device node/ioctl, firmware/driver, DMA/VFIO/PCIe passthrough or physical storage operation. A-grade daily-host protection preserved. No commit/push/reset/history rewrite.
