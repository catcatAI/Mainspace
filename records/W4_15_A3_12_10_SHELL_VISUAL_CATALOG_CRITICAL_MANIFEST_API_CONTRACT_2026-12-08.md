# W4.15-A3.12.10 — Shell Visual Catalog/Critical Manifest API Contract Freeze

**Disposition:** ACCEPTED — documentation-only API/authority freeze.  
**Date:** 2026-12-08  
**Contract:** `docs/SHELL_VISUAL_CATALOG_AND_CRITICAL_MANIFEST_API_CONTRACT.md`

## Source reconciliation

Reviewed:
- `runtime/shell_composition.py`: current Shell policy snapshot, composition snapshot, policy mutation and display projection publication.
- `runtime/interaction_scene.py`: InteractionSurfaceCatalogSnapshot and InteractionSurfaceDescriptor are input/hit-test projection data, not visual authority.
- `runtime/spatial_contracts.py`: existing WindowProjection, AppInstanceRef, WindowRef, ShellCompositionTransactionRef and interaction identity vocabulary.
- `docs/COMPOSITOR_CROSS_DOMAIN_BINDING_CONTRACT.md`: A3.3 VisualSurfaceRef/Descriptor, visual-bands-v1, Shell stack_sequence, total ordering and CompositionBundle.
- `docs/SHELL_CRITICAL_SURFACE_AUTHORITY_CONTRACT.md`: A3.12.5 critical manifest, failsafe, LKG invalidation and lock boundary.

## Decisions frozen

1. One Shell-owned VisualSurfaceCatalogSnapshot is the only canonical visual catalog.
2. CriticalSurfaceSnapshot, required manifest and failsafe binding are projections/members of that same immutable catalog transaction; no second registry or revision authority.
3. InteractionScene remains input/hit-test owner and receives a projection; it cannot author visual order, band, membership, geometry or visibility.
4. Reuse A3.3 VisualSurfaceRef/Descriptor, visual-bands-v1, Shell-issued uint64 stack_sequence, AppInstanceRef/WindowRef, DisplayMapping identity, OwnerMutationGate and existing revision domains.
5. Complete immutable ShellVisualPolicyValue is compared with existing surface_catalog_revision, composition_policy_revision and FocusScope revision. No critical_policy_revision/policy_state_revision is added.
6. SystemRail is initially ALWAYS_REQUIRED; Tray, Recovery and Security are REQUIRED_WHEN_ACTIVE; exact mode manifest remains Shell-owned.
7. Failsafe is independently validated but referenced by the same Shell snapshot and charged to the same aggregate resource profile/ledger.
8. Shell has no compositor callback/import; compositor consumes/revalidates the snapshot only.
9. A2.6 remains unchanged; no runtime or test allowlist is issued.

## Validation

- Documentation-only; no Runtime/test changes.
- No tests, py_compile, E0 measurement, host stress, VM/kernel/device/driver/display/hardware operation.
- `git diff --check`: PASS.
- Local Markdown links: PASS, zero broken links.
- Master plan contains exactly one NEXT.

## Residual blockers

- No canonical visual catalog producer or typed Shell critical/failsafe producer exists in Runtime.
- Existing Shell policy value/revision semantics and snapshot must be adapted to this contract.
- InteractionScene projection adapter is not implemented.
- Target-specific aggregate resource profile and one production output ledger/OutputLease do not exist.
- Short-Gate compositor remains NOT READY.

## Next

**W4.15-A3.12.11 — Shell Visual Catalog API Source Readiness & Minimal Implementation Slice Review (static source/API review).** Inspect exact source composition-root wiring, existing A3.3 neutral contract types, Shell owner lifecycle and InteractionScene projection consumption. Decide whether the first Shell catalog owner can be implemented as a bounded in-process pure-data owner without duplicating existing Shell/InteractionScene authority. Freeze exact Runtime/test allowlist only if READY; otherwise record the smallest missing contract cut. No implementation until that review.
