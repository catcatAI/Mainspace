# W4.15-A3.12.13 — Neutral Visual Runtime Contract API Static Readiness Review

**Disposition:** ACCEPTED — READY for one neutral schema module and one focused test file only.  
**Date:** 2026-12-08  
**Schema:** `docs/VISUAL_SURFACE_RUNTIME_CONTRACT_SCHEMA.md`

## Source reconciliation

Reviewed A3.3 §§12–19, A3.12.5 critical authority contract, A3.12.10 Shell visual catalog contract, A3.12.12 assembly/lifecycle design, `runtime/spatial_contracts.py`, `runtime/interaction_scene.py` and `runtime/accessibility_semantic_tree.py`.

## Findings and decisions

1. Existing shared refs to reuse: AppInstanceRef, WindowRef, DisplayMappingRef, LogicalRect, ShellCompositionTransactionRef, FocusScopeSnapshot, InteractionTargetRef and SemanticSourceRef. No aliases or parallel identity types.
2. InteractionTargetRef is already in `runtime.spatial_contracts`; import it there, never from InteractionScene.
3. SemanticSourceRef is a pure immutable schema in `runtime.accessibility_semantic_tree`; importing that schema is acyclic today. The visual contract module imports no semantic owner/provider.
4. Fixed visual-bands-v1 registry is explicit; caller-provided InteractionScene SurfaceBand/stack_order is not reused.
5. Use integer Q16 opacity instead of float opacity; preserve finite LogicalRect geometry and encode floats with canonical float.hex() for fingerprints.
6. Require VisualCatalogLimits explicitly. No guessed default capacity; test-only small limits are permitted. Production catalog remains unavailable until the independently measured target profile supplies validated limits.
7. Separate PreparedVisualCatalogCandidate from committed VisualSurfaceCatalogSnapshot to prevent transaction-fingerprint and commit-revision cycles.
8. Critical snapshot/manifest/failsafe are members of one catalog snapshot; no second owner/revision.
9. The module owns only immutable data/validation and can be implemented/tested without the missing composition root. Therefore the schema slice is READY while Shell owner/assembly integration remains NOT READY.

## Exact implementation allowlist

**Runtime:**
- ADD `runtime/visual_surface_contracts.py`

**Tests:**
- ADD `tests/test_visual_surface_contracts.py`

**Validation:**
- `python3 -m py_compile runtime/visual_surface_contracts.py tests/test_visual_surface_contracts.py`
- Run only `pytest -q tests/test_visual_surface_contracts.py`
- `git diff --check`

**Explicit exclusions:** no edits to `runtime/spatial_contracts.py`, `runtime/interaction_scene.py`, Shell, Presentation, compositor, Graph supervisor, assembly/root, resources/leases, E0 measurement, tests/l5, broad pytest, VM/kernel/device/driver/hardware.

## Six-dimensional cycle check

- Import/module: neutral schema leaf imports only shared data contracts.
- Call/control flow: no callbacks or owner calls.
- Data/identity/revision: exact existing refs; candidate/committed split.
- Lifecycle: no owner lifecycle in this module.
- Resource/lease/lock: no resource allocation or locks; explicit limits only.
- Security/authority: descriptors encode authority facts but cannot issue capabilities or publish trusted state.

## Next

**W4.15-A3.12.14 — Neutral Visual Runtime Contract Module Implementation & Focused Acceptance.** Implement exactly the two-file allowlist above; no assembly or owner integration.
