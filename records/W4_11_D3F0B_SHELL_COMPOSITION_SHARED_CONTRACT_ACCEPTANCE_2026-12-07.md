# W4.11-D3F0B — ShellComposition shared contract extension acceptance

**Status: ACCEPTED — additive neutral data contracts and pure in-memory tests only**

## Scope delivered

- Added `SHELL_COMPOSITION_CONTRACT_VERSION = "shell-composition/1"` without changing `SPATIAL_CONTRACT_VERSION`.
- Added `ShellCompositionOutcome` with COMMITTED, DUPLICATE, REJECTED, STALE, UNAVAILABLE and BACKPRESSURE.
- Added frozen/slotted `ShellCompositionTransactionRef` with the D3F0A field order, 256-byte bounded required identifiers, positive sequence/generation/revision validation, non-negative WindowManager source revision, exact `DisplayMappingRef`/optional `WorkspaceRef` typing, and lowercase 64-character SHA-256 hex shape validation.
- Added frozen/slotted `ShellCompositionAck` with exact transaction echo, non-negative composition revision, typed outcome and positive revision requirement for COMMITTED/DUPLICATE.
- Exported the new values additively through `__all__`; existing `spatial/1`, WindowProjection and WindowProjectionAck constructors/imports remain unchanged.
- Documented the new neutral contract in `docs/SPATIAL_OWNER_CONTRACTS.md`.

## Verification

- `python3 -m pytest -q tests/test_spatial_contracts.py` — **51 passed**.
- Expanded owner regression: `python3 -m pytest -q tests/test_spatial_contracts.py tests/test_focus_policy.py tests/test_workspace_service.py tests/test_display_mapping.py tests/test_policy_capability.py` — **199 passed**.
- `python3 -m py_compile` across the five owner modules and their test modules — passed.
- `git diff --check` — passed.
- Tests cover enum values, exact dataclass field order, immutability, valid optional workspace and source revision zero, malformed identities/types/fingerprint, bool/negative/zero integer rejection, acknowledgement invariants, additive exports, stdlib-only imports and legacy positional compatibility.

## Boundaries

No ShellComposition runtime, fingerprint computation, replay ledger, candidate derivation, atomic promotion, WindowManager consumer adapter, cross-owner integration, filesystem/persistence, IPC, process/network, compositor, rasterizer, GPU, DRM/KMS, driver, kernel, VM/Guest or hardware changes. `ShellCompositionAck` is not interchangeable with `WindowProjectionAck` and does not claim physical presentation. No commit or push was performed.

## Next

The unique next package is **W4.11-D3F1 — Shell Composition Coordinator pure software owner**, under the exact D3F1 scope in `docs/SHELL_COMPOSITION_TRANSACTION_CONTRACT_SCOPE.md`. D3F1 must derive complete per-display projections from an immutable WindowManagerState and exact available DisplayMappingSnapshot; it must not accept caller-supplied partial projection tuples as a complete candidate.
