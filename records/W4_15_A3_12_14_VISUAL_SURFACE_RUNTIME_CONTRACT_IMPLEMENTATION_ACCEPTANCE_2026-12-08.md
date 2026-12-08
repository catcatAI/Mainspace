# W4.15-A3.12.14 — Neutral Visual Runtime Contract Module Implementation & Focused Acceptance

**Disposition:** IMPLEMENTED; pending source/API focused re-review A3.12.15.  
**Date:** 2026-12-08  
**Exact allowlist:** one new Runtime module + one new focused test file.

## Changes

- ADD `runtime/visual_surface_contracts.py`
- ADD `tests/test_visual_surface_contracts.py`

The module provides immutable typed values for VisualSurfaceRef, AppFrameContentRef, SystemVisualModelRef, DisplayMappingStamp, VisualCatalogLimits, VisualSurfaceDescriptor, ShellVisualPolicyValue, ShellRequiredSurfaceManifest, RequiredSurfaceEntry, ShellFailsafeModelRef, PreparedVisualCatalogCandidate, committed VisualSurfaceCatalogSnapshot, ActiveCriticalSurface and derived ShellCriticalSurfaceSnapshot.

Key safety properties:
- reuses existing AppInstanceRef, WindowRef, DisplayMappingRef, LogicalRect, ShellCompositionTransactionRef, FocusScopeSnapshot, InteractionTargetRef and SemanticSourceRef;
- fixed visual-bands-v1 registry and unique catalog-wide uint64 stack_sequence;
- Q16 integer opacity; no float opacity;
- exact APP/SHELL owner/content/kind/band/criticality separation;
- explicit profile-bound VisualCatalogLimits, no guessed capacity defaults;
- canonical SHA-256 candidate fingerprint with incremental bounded input accounting;
- exact mapping/revision, manifest, active-critical and failsafe binding validation;
- bounded iterative parent graph cycle/depth validation;
- PreparedVisualCatalogCandidate is separate from committed VisualSurfaceCatalogSnapshot;
- ShellCriticalSurfaceSnapshot is derived after commit and not embedded in the catalog it fingerprints, avoiding a fingerprint self-cycle;
- no owner state, Gate, callbacks, resource leases, I/O, rendering or hardware operations.

## Validation

- Exact `py_compile`: `runtime/visual_surface_contracts.py`, `tests/test_visual_surface_contracts.py` — PASS.
- Exact focused test: `pytest -q tests/test_visual_surface_contracts.py` — **27 passed in 0.09s**.
- `git diff --check` — PASS.
- AST source audit: 24 top-level classes, zero duplicate class definitions; no imports of Shell, InteractionScene, compositor, rasterizer, Presentation, WindowManager, DisplayMapping provider or assembly implementations.
- Worktree scope: only the two allowlisted new files under Runtime/tests.
- No broad pytest, tests/l5, E0 measurement, host stress, VM/kernel/device/driver/display/hardware.
- No commit/push/history rewrite.

## Residual boundary

This is a data-contract module only. It does not make any visual catalog current or trusted by itself. ShellCompositionSnapshot must later publish the exact committed catalog atomically. Production catalog activation remains unavailable until a validated target profile supplies the capacity limits and trusted Shell/failsafe lifecycle exists.

A3.12.15 must review exact source/API implementation against the frozen schema before acceptance.
