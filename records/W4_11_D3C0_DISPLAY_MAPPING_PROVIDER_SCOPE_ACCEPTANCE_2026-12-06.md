# W4.11-D3C0 — DisplayMapping Provider Scope Acceptance

**Date:** 2026-12-06
**Result:** ACCEPTED — exact pure-software D3C1 scope
**Next:** W4.11-D3C1 — DisplayMapping provider pure software owner
**Backend/hardware:** NOT AUTHORIZED

## 1. Static review

Reviewed shared DisplayMappingRef/LogicalRect, WindowManager mapping snapshot validation and geometry fencing, legacy DisplayBroker and X11/XWD bridge, A1 coordinate/safe-area contract, canonical owner matrix, component contracts and WindowManager architecture contract.

Findings:
- No canonical DisplayMapping provider exists.
- DisplayBroker is a mutable Surface/frame/focus broker, not a mapping owner.
- The X11/XWD bridge is a legacy capture path using subprocess; it is not a trusted mapping source and was not executed.
- WindowManager consumes immutable DisplayMappingRef snapshots and rejects stale/foreign mappings; it does not own mapping generation or safe insets.

## 2. Accepted D3C1 design

- OS DisplayMapping Provider owns mapping identity/generation, logical space/viewport, rational scale, orientation, safe insets, availability and immutable snapshots.
- Reuse shared DisplayMappingRef and LogicalRect; no shared type changes.
- Accept only typed descriptors from one configured OS DisplayCapabilitySource owner/generation.
- Publish/invalidate mapping with deterministic per-display generation and provider revision; retain source owner/generation/revision.
- Identical publish is an idempotent duplicate; invalidation fences old refs.
- Keep logical units separate from physical pixels. No output pixel dimensions, DPI, EDID or hardware handles.
- WindowManager geometry is never rewritten by the provider; stale geometry must be re-resolved by its owner before composition.
- D3C1 is a bounded pure in-memory provider only.

Exact contract and source/test allowlist: docs/DISPLAY_MAPPING_PROVIDER_SCOPE.md.

## 3. Exact D3C1 allowlist

Allowed source: new runtime/display_mapping.py.
Allowed tests: new tests/test_display_mapping.py.
Read-only dependencies: runtime/spatial_contracts.py (DisplayMappingRef/LogicalRect), runtime/window_manager_model.py, runtime/window_manager.py, runtime/display.py (static only), and selected WindowManager regression tests.

No changes to runtime/display.py, runtime/winedisplay.py, spatial_contracts.py, WindowManager source/tests, InputRouter, FocusPolicy, Shell or Presentation. No subprocess, X11/XWD, EDID/DPI, DRM/GPU, display probing or hardware.

## 4. Safety

D3C0 is documentation/static-source review only. No code or tests were added/executed for DisplayMapping. No display probe, device, filesystem, process, network, compositor, GPU, kernel, VM/Guest/KVM or hardware operation. Local Codebuff automation created commit 1f3e0dd for this package. The local branch is 11 commits ahead of origin/master; no push, reset, rebase or history rewrite was performed in this work session. A-grade daily-host protection preserved.
