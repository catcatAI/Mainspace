# W4.11-D3C1 — DisplayMapping Provider Pure Software Owner Acceptance

**Date:** 2026-12-06
**Result:** ACCEPTED — IMPLEMENTED / MODEL-TESTED
**Next:** W4.11-D3D0 — Capability Policy owner scope review
**Hardware/backend:** NOT AUTHORIZED

## 1. Delivered

- New runtime/display_mapping.py: bounded in-memory canonical logical DisplayMapping owner.
- Reuses exact shared DisplayMappingRef and LogicalRect from runtime.spatial_contracts.
- Immutable DisplaySafeInsets, DisplayMappingDescriptor, DisplayMappingSnapshot, request/cursor/receipt, provider state and update result values.
- Publishes logical viewport and derived safe-area bounds with exact mapping identity.
- Stores rational output scale, rotation and source owner/generation/revision without physical display metadata.
- Implements deterministic per-display generation, provider revision, idempotent duplicate publication, invalidation and re-publication fencing.
- Accepts only one configured trusted DisplayCapabilitySource owner/generation.
- Canonical payload fingerprint, target/source generation fencing, source snapshot revision monotonicity, request sequence replay protection, bounded receipts and high-water cursor.
- Provider owner/source generation changes are explicit owner-origin operations.
- Architecture and exact evidence boundary: docs/DISPLAY_MAPPING_PROVIDER_ARCHITECTURE.md.

## 2. Test evidence

- DisplayMapping provider: **53 passed**.
- Shared spatial contracts: **12 passed**.
- WindowManager G1/D1 model: **71 passed**.
- WindowManager G2 fake-owner replay: **27 passed**.
- WindowManager D2B runtime façade: **29 passed**.
- Combined explicit regression: **192 passed**.

Selected command:
python3 -m pytest -q tests/test_display_mapping.py tests/test_spatial_contracts.py tests/test_window_manager_model.py tests/test_window_manager_replay.py tests/test_window_manager_runtime.py

## 3. Static checks

- py_compile for the new runtime/test files: PASS.
- AST import and forbidden-API boundary audit: PASS.
- git diff --check: PASS.
- Existing shared spatial and WindowManager implementation/tests were read-only.
- No broad pytest discovery or filesystem-backed fixtures.

## 4. Evidence boundary

D3C1 is a pure in-memory Python reference owner. It does not implement persistence, IPC, cross-process atomicity, real DisplayCapabilitySource integration, WindowManager integration, display probing/enumeration, physical pixel transforms, EDID/DPI, X11/XWD, compositor, GPU/DRM or hardware behavior.

## 5. Safety

Only the D3C1 exact source/test allowlist and documentation/plan/status/record/index files were changed. No filesystem/L5, process, network, display probe, device, kernel, VM/Guest/KVM, GPU/display/audio/input hardware, firmware/driver or physical storage operations. Local Codebuff automation created commit de45256 for this package. The local branch is 11 commits ahead of origin/master; no push, reset, rebase or history rewrite was performed in this work session. A-grade daily-host protection preserved.
