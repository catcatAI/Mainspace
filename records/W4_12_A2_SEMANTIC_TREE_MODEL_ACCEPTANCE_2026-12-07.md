# W4.12-A2 — Pure In-memory Semantic Tree Model Acceptance

**Date:** 2026-12-07  
**Decision:** ACCEPTED — pure immutable in-memory model  
**Next:** W4.12-A3.1 — bounded in-process Semantic Tree owner and typed provider adapter

## Exact implementation allowlist

- `runtime/accessibility_semantic_tree.py` (new)
- `tests/test_accessibility_semantic_tree.py` (new)
- `docs/ACCESSIBILITY_SEMANTIC_TREE_MODEL.md` (new)
- this acceptance record
- `docs/ACCESSIBILITY_SEMANTIC_TREE_CONTRACT.md` (one additive A1 disclosure-kind clarification, recorded in the A1 acceptance amendment)
- `plans/MAINSPACE_ACCESSIBILITY_PLAN.md`
- `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`
- `PROJECT_STATUS.md`
- `docs/README.md`
- `records/README.md`

No existing runtime owner or existing test module was modified. The only shared-contract change is the additive disclosure-kind clarification documented in the A1 acceptance record.

## Implemented model

- Stable owner-scoped SemanticTreeRef/SemanticNodeRef/SemanticSourceRef and opaque PrivacyDecisionRef.
- Typed roles, states, actions, relations, disclosure kinds and live-announcement policy.
- Immutable SemanticNodeSnapshot, SemanticTreeSnapshot and bounded SemanticTreeModelState.
- Source provenance, deterministic logical order, unique identity, root/child/relation validation, reachability and cycle detection.
- Finite node/source/depth/action/relation/child/text/event/receipt limits with hard maxima.
- Atomic immutable snapshot promotion, generation/revision fencing, contiguous event upsert/remove reducer, duplicate/conflict/GAP/STALE behavior, bounded event journal/receipts and high-water eviction fencing.
- Fail-closed disclosure envelope shape: PRIVACY_FILTERED requires opaque receipt; REDACTED carries no value/description/actions/announcement; actual receipt authenticity/freshness is not validated.

The model deliberately does not implement a live semantic tree owner, navigation cursor, action dispatch, announcement output or Privacy/Consent authority.

## Focused test command

```bash
python3 -m pytest -q tests/test_accessibility_semantic_tree.py
```

Result: **30 passed in 0.06s**.

## Expanded compatibility regression

The exact 23-file command was the W4.11-E1 frozen 22-file regression set plus `tests/test_accessibility_semantic_tree.py`.

Result: **609 passed in 1.42s**. `py_compile` passed for the new runtime and test modules. No full-suite discovery or filtering was used.

## Verification and boundaries

- No real content reads, filesystem/user data, IPC/network, process, device, kernel, VM/Guest, compositor or hardware access.
- No cursor/navigation, FocusPolicy ownership, InputRouter/device, target action execution, Audio/screen-reader or assistive device integration.
- No wire format/IPC/persistence/cryptographic fingerprint or physical display.
- A2 is pure in-memory model maturity only; `PrivacyDecisionRef` is an opaque structural reference, not verified authorization.
- `git diff --check`, Markdown link audit and exact changed-file allowlist audit passed.
- No commit/push.

**Acceptance:** A2 is ACCEPTED. W4.12-A3.0 owner/source projection scope review is also ACCEPTED; the next work package is **W4.12-A3.1 — bounded in-process Semantic Tree owner and typed provider adapter**, under the exact allowlist frozen in `docs/ACCESSIBILITY_TREE_OWNER_SCOPE.md`.
