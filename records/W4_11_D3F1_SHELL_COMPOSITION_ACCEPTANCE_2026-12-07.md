# W4.11-D3F1 — Shell Composition Coordinator acceptance

**Status: ACCEPTED — bounded pure-software, in-process owner**

## Scope delivered

- Added `runtime/shell_composition.py` with `ShellCompositionCoordinator`, bounded limits, immutable Shell policy input, immutable display/composition snapshots and typed fail-closed errors.
- The owner consumes immutable `WindowManagerState` and exact `DisplayMappingSnapshot`; it does not consume `RuntimeUpdateResult.projections` or caller-supplied projection tuples as a complete candidate.
- Derives the complete per-display projection set from every WindowRecord using the exact DisplayMappingRef, includes ineligible/hidden windows, recomputes `composition_eligible`, sorts deterministically and accepts an empty candidate.
- Validates source owner/generation/revision, active Workspace, canonical workspace membership, App runtime owner, exact mapping membership/provider generation/revision/availability, Shell owner/generation and catalog/policy revisions.
- Computes canonical UTF-8 JSON/SHA-256 fingerprints from the complete candidate and independently recomputes them on submit.
- Implements one global per-Shell-owner-generation transaction sequence, retained exact duplicate receipts, conflicting ID/idempotency rejection, bounded 256 receipts, persistent in-memory sequence high-water, and WM/DisplayMapping revision/generation fencing.
- Atomically promotes immutable per-display state under an in-process lock and increments one global composition revision. Failure outcomes preserve the prior committed snapshot/revision.
- Publishes the trusted Shell `FocusScopeSnapshot` supplied through the accepted Shell policy/catalog adapter. FocusPolicy remains the sole keyboard-focus arbiter.
- Added `docs/SHELL_COMPOSITION_ARCHITECTURE.md` with API, fingerprint, replay, freshness, atomicity, failure and explicit maturity boundaries.

## Verification

- `python3 -m pytest -q tests/test_shell_composition.py` — **30 passed**.
- Expanded owner regression: `python3 -m pytest -q tests/test_shell_composition.py tests/test_spatial_contracts.py tests/test_focus_policy.py tests/test_workspace_service.py tests/test_display_mapping.py tests/test_policy_capability.py` — **229 passed**.
- `python3 -m py_compile` across the six owner modules and their test modules — passed.
- `git diff --check` — passed.

Tests cover complete/sorted candidate derivation, hidden/ineligible windows, empty revision-zero state, exact replay, conflicting transaction/idempotency identities, receipt eviction/high-water, cross-display sequence/revision domains, unavailable mapping, malformed/foreign mapping, fingerprint/source binding, policy freshness, focus-scope publication, 64-window bound, WM and mapping generation/revision fencing, provider-generation rotation, global composition revision, display capacity, duplicate WindowRefs and bounded receipts.

## Explicit limits and exclusions

- The current shared contracts do not define typed OS-surface layout geometry or numeric z-order classes. This slice does not fabricate SystemRail/SystemTray/SystemRecovery placement; it coordinates complete App-window projections per display and binds the accepted Shell catalog/policy revisions.
- `FocusScopeSnapshot` is supplied by a trusted in-process Shell policy/catalog adapter; this owner publishes it but does not arbitrate focus.
- No render, hit-test, Accessibility semantic-tree, privacy/consent, PresentationSupervisor frame/LKG, physical visibility or cross-owner atomicity claim.
- No WindowManager/Workspace/DisplayMapping/CapabilityPolicy/FocusPolicy/Presentation/Scene/InputRouter/DisplayBroker/Accessibility source changes; no persistence, IPC, process/network, compositor, rasterizer, GPU, DRM/KMS, driver, kernel, VM/Guest or hardware changes.
- No commit or push was performed.

## Next

D3F1 is accepted. The next unique item must be selected from `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`; D3G App lifecycle adapter and D3H cross-owner integration remain gated by their explicit scope/prerequisite reviews. No automatic cross-owner integration is implied by this acceptance.
