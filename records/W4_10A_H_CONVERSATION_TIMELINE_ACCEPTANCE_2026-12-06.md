# W4.10a-H — Conversation Timeline Acceptance

**Date:** 2026-12-06
**Status:** ACCEPTED — documentation/design contract only
**Contract:** `docs/SPATIAL_CONVERSATION_TIMELINE_CONTRACT.md`
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`

## Scope completed

Created the H contract covering:

- Canonical ownership for conversation messages/event log, NotificationService records, OS events, Timeline projection, Composer editing, submit/delivery, pending attachments and AI-context consent.
- Stable per-conversation order and deterministic k-way cross-source merge that preserves each owner stream order without claiming a global causal order.
- Vertical Timeline sequence, semantic Timeline Rail, viewport fade boundary, scroll anchor and orthogonal focus/cursor/selection state.
- Independent persistent/recallable Composer lifecycle and immutable submit snapshots.
- Enter, Shift+Enter, IME composition precedence, commit-vs-submit, cancellation and fail-closed behavior when IME state is unknown.
- Virtualized cell identity/generation fencing, stale async completion rejection and sensitive-cell clearing.
- Attachment reference-only handoff, stage-specific privacy/consent, redaction-before-fan-out and revocation precedence.
- Keyboard, screen-reader, touch/pointer parity; continuity under reflow, resource pressure and provider failure.
- 12 H-specific invariants and 18 deterministic synthetic fault/replay scenarios, extending W4.10a-G without claiming executable tests.

## Cross-contract review

- A1: preserves Conversation/History service and NotificationService canonical owners; Timeline is a read-only projection.
- B: preserves orthogonal workspace/focus/hover/cursor/scroll/selection state and OS FocusPolicy authority.
- C: preserves OS Shell Composer ownership, Conversation service submit authority and OS Shell attachment handoff ownership.
- D: fade/reduced-transparency/reduced-motion are presentation-only and do not remove semantic reachability.
- E: History visibility, search, attachment read/preview, submit and AI-context inclusion remain separate authorization stages; redaction precedes fan-out.
- F: privacy freshness outranks LKG; bounded virtualization/prefetch and failure handling preserve active input and canonical history.
- G: H adds explicit invariants/scenarios using the same synthetic, deterministic, in-memory future test model.

## Validation and limitations

- Documentation-only changes; no runtime/source/test code was changed or executed.
- No pytest, py_compile, VM/Guest, kernel, namespace, mount, L5, filesystem-backed fixture, hardware/device access, host metrics or external AI submission.
- Numeric geometry/fade thresholds, typed API/wire schema, durable retention, exact platform IME protocol/key maps, virtualization quotas and runtime remain OPEN.
- No claim of working Timeline, Composer, IME, search, persistence, virtualization or accessibility runtime.
- Markdown relative-link audit: 16 links checked, 0 missing.
- H contract structure audit: 12 invariants, 18 scenarios, 30 unique IDs; no duplicate IDs.
- Master Plan audit: exactly one `**NEXT = ...**` declaration; it points to W4.10a-I.
- `git diff --check` passed. Whitespace/newline validation covers the new untracked H files as well as modified tracked documents.
- No commit/push.

**Acceptance:** W4.10a-H is ACCEPTED at semantic/design specification maturity only. The next and only W4.10a work package is W4.10a-I Spatial Start / Application Navigator. W4.11 remains NOT RELEASED until W4.10a-I and the full W4.10a gate are reviewed.
