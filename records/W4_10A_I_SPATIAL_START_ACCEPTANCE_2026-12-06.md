# W4.10a-I — Spatial Start / Application Navigator Acceptance

**Date:** 2026-12-06
**Status:** ACCEPTED — semantic/interaction contract only
**Contract:** `docs/SPATIAL_START_NAVIGATOR_CONTRACT.md`
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`

## Scope completed

Created the Spatial Start contract covering:

- Exactly two X axes (`\\` and `/`); four branch hit regions map to two parent axis identities.
- Center/outside-X neutral state; whole-axis depth response; stable hit geometry and mapping-generation coherence.
- Wheel routing, axis ordering, end behavior, preview/selection/activation separation and owner-acknowledged app activation.
- Keyboard, touch, screen-reader, semantic-list/search and constrained-layout equivalence.
- Start Folder as a separate content container, not a third axis; isolated scroll/input routing and existing attachment handoff rules.
- SystemRail/SystemTray as separate OS surfaces with independent identity, focus and lifecycle; NotificationService remains canonical notification owner.
- Bounded catalog projections, stale identity/generation safety, privacy, provider failure and resource-pressure degradation.
- 12 invariants and 20 deterministic synthetic replay/fault scenarios.

## Conversational help entry finding

Confirmed and extended the existing W4.10b proposal: the Conversation surface can be a natural-language system-help entry. The assistant should retrieve relevant canonical documentation sections on demand, then explain at the requested Ordinary User / Expert / Engineer depth with source/version/section and maturity. The system prompt governs retrieval/citation policy; it must not embed the full manual corpus. Help retrieval is separate from personal-file access, diagnostics, history ingestion and AI-context consent. W4.10b owns the full contract and runtime; this is a requirement seed, not implementation or a new global NEXT.

## Cross-contract review

- A1: uses logical coordinate/mapping generation and OS Shell ownership; depth never mutates hit geometry.
- B: hover, preview, committed selection, keyboard focus and accessibility cursor remain orthogonal.
- C: SpatialStart/StartFolder OS Shell ownership, catalog/provider ownership, WindowManager activation boundary and notification owner preserved.
- D: depth/animation/opacity are presentation-only; Reduced Motion/Transparency alternatives preserve semantics.
- E: non-spatial navigation, semantic-list/search, classification/redaction and consent boundaries preserved.
- F: bounded projections, OS critical/recovery continuity, stale-generation rejection and staged degradation preserved.
- G: adds deterministic pure-data scenarios; no runtime test claim.
- H: History/Composer/Folder/Spatial Start scroll and input owners remain isolated.

## Validation and limitations

- Documentation-only changes; no runtime/source/test code changed or executed.
- Numeric X geometry, responsive thresholds, physical wheel mapping, exact key/gesture bindings, typed APIs, app lifecycle and runtime remain OPEN.
- No pytest, py_compile, VM/Guest, kernel, namespace, mount, L5, filesystem-backed fixture, host metrics, hardware/device access, real app launch or external AI submission.
- No claim of a working navigator or conversational help retrieval runtime.
- Markdown relative-link audit: 17 links checked, 0 missing.
- I contract structure audit: 12 invariants, 20 scenarios, 32 unique IDs; no duplicate IDs.
- Master Plan audit: exactly one `**NEXT = ...**` declaration; it points to W4.10a-FULL-GATE-REVIEW.
- Whitespace/final-newline audit: 11 synchronized files, 0 issues; `git diff --check` passed.
- No commit/push.

**Acceptance:** W4.10a-I is ACCEPTED at semantic/interaction specification maturity only. W4.10a A1/B/C/D/E/F/G/H/I contracts are now complete for design review; the Master Plan now sets W4.10a-FULL-GATE-REVIEW as the sole NEXT before any W4.11 release decision. W4.10b remains PROPOSAL and does not replace the next implementation priority.
