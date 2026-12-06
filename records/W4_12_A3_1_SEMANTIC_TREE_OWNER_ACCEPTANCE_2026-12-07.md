# W4.12-A3.1 — Semantic Tree Owner and Typed Provider Adapter Acceptance

**Date:** 2026-12-07  
**Decision:** ACCEPTED — bounded synchronous in-process owner

## Exact A3.1 allowlist

- `runtime/accessibility_tree_owner.py` (new)
- `tests/test_accessibility_tree_owner.py` (new)
- `docs/ACCESSIBILITY_TREE_OWNER_ARCHITECTURE.md` (new)
- this acceptance record
- `plans/MAINSPACE_ACCESSIBILITY_PLAN.md`
- `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`
- `PROJECT_STATUS.md`
- `docs/README.md`
- `records/README.md`

No edits to A2 model, shared contracts, existing canonical owners, existing tests or unrelated modules.

## Implementation

- Immutable `SemanticSourceFragment`, typed `SemanticSourceProvider`, trusted constructor-injected `SemanticSourceBinding` and immutable sorted `SemanticSourceRegistry`.
- Narrow `SemanticProjectionAdapter`; no generic owner scraping or raw payload reads.
- `SemanticTreeOwner` with serialized refresh, separate state lock, provider reads outside state lock and atomic full-candidate promotion through A2 model.
- Exact source owner/generation/revision checks, duplicate refresh, stale/rejected/unavailable/backpressure outcomes and failure-preserving previous snapshot.
- Static-public binding gate, allowlisted redacted generic labels, OS-critical trust binding; all privacy-filtered/dynamic content blocked until a real Privacy/Consent owner exists.
- Multi-provider deterministic merge and independent source-revision provenance; no cross-owner atomicity.

## Focused test command

```bash
python3 -m pytest -q tests/test_accessibility_tree_owner.py
```

Result: **25 passed in 0.06s**.

## Expanded selected regression

Exact 24-file command: the E1 frozen 22-file set plus `tests/test_accessibility_semantic_tree.py` and `tests/test_accessibility_tree_owner.py`.

Result: **634 passed in 1.45s**. `py_compile` passed for the new runtime and test modules.

## Acceptance boundaries

- No actual component source adapters or raw owner snapshot scraping.
- No real Privacy/Consent receipt verification; all `PRIVACY_FILTERED` nodes are rejected.
- No accessibility cursor/navigation, target action dispatch, FocusPolicy mutation, InputRouter/device, Audio/screen reader or assistive API.
- No filesystem/user data, process/IPC/network, persistence, wire format, kernel/VM/GPU/display/hardware.
- No cross-owner atomicity, production content publication, privacy isolation or WCAG/platform conformance claim.
- `git diff --check`, Markdown link audit and exact changed-file allowlist audit passed.
- No commit/push.

**Acceptance:** A3.1 is ACCEPTED. Next is W4.12-A4.0 — Accessibility navigation cursor owner scope review (static only), with strict separation from W4.11 FocusPolicy and W4.13 InputRouter.
