# W4.12-A0 — Accessibility Semantic Owner and Privacy Boundary Scope Acceptance

**Date:** 2026-12-07  
**Decision:** ACCEPTED — static owner-boundary review only  
**Next:** W4.12-A1 — Semantic tree contract and snapshot schema

## Findings

1. W4.12 owns the immutable global semantic tree projection and independent accessibility navigation cursor.
2. Source component owners retain business/content state. W4.12 consumes immutable semantic fragments; it does not read raw content or mutate source state.
3. FocusPolicy remains the sole keyboard-focus authority. Accessibility cursor movement is independent; an explicit semantic activation may request a separate FocusPolicy transfer.
4. InputRouter/device identity/normalized events/pointer capture/IME remain W4.13. W4.12 consumes semantic intents, not physical device streams.
5. Target owners remain the action authority. Semantic action requests carry stable owner/object/generation and must be revalidated by the target owner.
6. Audio owns speech synthesis/stream/device output (W4.14). W4.12 may publish bounded announcement intents only.
7. `SemanticNode`, Scene semantic annotations and `ThemeStateSemantics` are local data descriptions, not a canonical tree, navigation cursor or assistive output runtime.
8. No runtime Consent Broker, content classification owner, revocation/expiry lease, redaction-before-fan-out pipeline or AI-session enforcement was found. Capability Policy grants are not content consent.
9. Semantic tree publication must consume privacy-filtered source values. Unknown/unavailable privacy decision fails closed to safe generic/redacted labels. Privacy authority must remain a separate canonical owner, not be embedded in W4.12.

## Deliverables

- `plans/MAINSPACE_ACCESSIBILITY_PLAN.md`
- `docs/ACCESSIBILITY_RUNTIME_SCOPE.md`
- this acceptance record
- Main plan/status and docs/records index updates

## Scope and verification

- Static source/document review only.
- No runtime/test implementation changes; no pytest or py_compile.
- `git diff --check` and Markdown link audit passed.
- No filesystem/user-data/process/IPC/network/VM/kernel/device/hardware operations.
- No commit or push.

## A1 exact allowlist

New: `docs/ACCESSIBILITY_SEMANTIC_TREE_CONTRACT.md`, `records/W4_12_A1_SEMANTIC_TREE_CONTRACT_ACCEPTANCE_2026-12-07.md`.

Documentation tracking only: `plans/MAINSPACE_ACCESSIBILITY_PLAN.md`, `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`, `PROJECT_STATUS.md`, `docs/README.md`, `records/README.md`.

No runtime/test implementation is authorized. A1 freezes immutable semantic identity/tree/snapshot/action/relation/event schemas, quotas and privacy-filtered input boundary. If privacy runtime remains unavailable, use only an opaque dependency reference and fail-closed rule; do not invent a Privacy owner.

**Acceptance:** W4.12-A0 is ACCEPTED. W4.12-A1 is unblocked only within the exact documentation allowlist above.
