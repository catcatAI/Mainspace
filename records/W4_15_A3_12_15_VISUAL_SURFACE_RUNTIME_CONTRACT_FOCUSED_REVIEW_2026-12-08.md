# W4.15-A3.12.15 — Neutral Visual Runtime Contract Module Focused Re-review

**Disposition:** ACCEPTED — A3.12.14 implementation conforms to the frozen neutral schema at bounded data-contract maturity.  
**Date:** 2026-12-08  
**Reviewed:** `runtime/visual_surface_contracts.py`, `tests/test_visual_surface_contracts.py`, `docs/VISUAL_SURFACE_RUNTIME_CONTRACT_SCHEMA.md`.

## Review results

1. **Import DAG:** PASS. Runtime module imports standard library, existing `runtime.spatial_contracts` and pure `SemanticSourceRef` schema only. No Shell/InteractionScene/compositor/owner/assembly imports.
2. **Identity reuse:** PASS. Existing AppInstanceRef, WindowRef, DisplayMappingRef, LogicalRect, ShellCompositionTransactionRef, FocusScopeSnapshot, InteractionTargetRef and SemanticSourceRef are reused unchanged.
3. **Owner authority:** PASS. APP and SHELL owner/content/kind/band/criticality/failure action are validated separately; APP cannot claim Shell critical/failsafe authority.
4. **Ordering:** PASS. Fixed visual-bands-v1 ranks; positive uint64 stack_sequence is unique across the entire catalog; canonical back-to-front order is enforced.
5. **Geometry and immutability:** PASS. Exact DisplayMapping/coordinate space, bounded clips, Q16 opacity, immutable tuples, finite geometry and negative-zero rejection.
6. **Manifest/criticality:** PASS. Active required entries must resolve to exact visible/eligible descriptors; all non-OPTIONAL Shell surfaces must be in the manifest; ALWAYS_REQUIRED cannot be inactive.
7. **Resource profile:** PASS at schema boundary. VisualCatalogLimits requires exact profile ID/version matching ShellVisualPolicyValue and explicit positive bounded caps; no production default or guessed platform values.
8. **Fingerprint:** PASS. Canonical field-tagged SHA-256 candidate fingerprint is streamed with cumulative input cap; committed catalog fingerprint binds candidate fingerprint + accepted composition revision.
9. **Cycle cuts:** PASS. Prepared candidate and committed snapshot are distinct; ShellCriticalSurfaceSnapshot is derived after commit and references the parent fingerprint without being embedded back into it. Parent graph validation is iterative and bounded.
10. **Test coverage:** PASS. Explicit focused file **27 passed in 0.09s**; py_compile and git diff check pass.

## Acceptance boundary

A3.12.14 is ACCEPTED as a neutral immutable data-contract module only. It does not implement the Shell catalog owner, composition root, atomic Shell publication, InteractionScene projection, resource ledger, compositor or physical output. Constructing a committed-shaped value alone does not grant current/publication authority; only the exact catalog embedded in a trusted ShellCompositionSnapshot may be consumed as current.

## Next

**W4.15-A3.12.16 — Assembly/Owner Gate Injection Source Readiness Review (static source review).** Inspect exact constructor and mutation APIs for GraphApplicationSupervisor, WindowManager, DisplayMappingProvider, ShellCompositionCoordinator, PresentationSupervisor, InteractionSceneOwner and compositor publication. Determine the smallest exact API migration required for one Gate object by identity, non-nested serialized mutations and acyclic startup/shutdown. No implementation until READY and separate exact allowlist.
