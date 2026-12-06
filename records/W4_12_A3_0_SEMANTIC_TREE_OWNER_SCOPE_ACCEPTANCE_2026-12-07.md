# W4.12-A3.0 — Semantic Tree Owner / Source Projection Scope Acceptance

**Date:** 2026-12-07  
**Decision:** ACCEPTED — static source/API review only

## Inspected source boundaries

- `runtime/window_manager.py` / `runtime/window_manager_model.py`
- `runtime/workspace_service.py`
- `runtime/display_mapping.py`
- `runtime/focus_policy.py`
- `runtime/shell_composition.py`
- `runtime/graph/application_supervisor.py`
- `runtime/theme.py` / `runtime/theme_adapters.py`
- `runtime/presentation.py` / `runtime/presentation_supervisor.py`
- `runtime/accessibility_semantic_tree.py`
- `docs/ACCESSIBILITY_SEMANTIC_TREE_CONTRACT.md`
- `docs/ACCESSIBILITY_SEMANTIC_TREE_MODEL.md`

## Findings

1. Existing canonical owners expose typed domain snapshots, but no general privacy-filtered semantic-fragment API.
2. Theme/Scene semantic hints are local presentation metadata, not a canonical global semantic tree or trusted source projection.
3. `PrivacyDecisionRef` in A2 is an opaque structural reference only; runtime authenticity, scope, freshness and revocation checks do not exist.
4. FocusPolicy remains the sole keyboard-focus owner; the semantic tree owner cannot own cursor/navigation or target actions.
5. Provider reads and cross-owner source snapshots cannot be treated as one atomic transaction. A3.1 must capture immutable fragments outside its lock, validate the complete candidate, and atomically promote only its own tree state.
6. Dynamic/user-derived content remains blocked until a separate Privacy/Consent authority exists. Static-public and safe redacted generic projections are the only permitted A3.1 publication classes.

## A3.1 exact allowlist

See `docs/ACCESSIBILITY_TREE_OWNER_SCOPE.md`, section 6. The next implementation is limited to one in-process semantic tree owner, a typed trusted provider registry/protocol, a narrow projection adapter, deterministic tests, architecture/acceptance documentation and plan indexes. No existing owner/model/test modifications.

## Verification

- Static source/API inspection only.
- No runtime or test source modified by A3.0.
- No pytest or py_compile run because this package is documentation-only.
- `git diff --check`: PASS.
- No commit/push; no filesystem content scraping, process/device/IPC/network/VM/kernel/hardware access.

## Decision

A3.0 is accepted. The exact A3.1 allowlist and acceptance matrix are frozen. Production dynamic semantic publication remains blocked on a separately implemented and authorized Privacy/Consent owner; this is not waived by A2's structural receipt field.
