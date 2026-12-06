# W4.10a-E Accessibility & Privacy — Acceptance Record

**Date:** 2026-12-06  
**Status:** ACCEPTED — documentation/semantic contract only  
**Contract:** `docs/SPATIAL_ACCESSIBILITY_AND_PRIVACY_CONTRACT.md`

## Scope reviewed

Cross-reviewed W4.10a A1 coordinate/surface ownership, B state/focus, C component ownership/capabilities, D visibility/motion, Spatial Desktop Experience, Theme state semantics and Presentation resource/continuity boundaries.

## Delivered decisions

- Defined a versioned semantic-node envelope: stable owner/object/generation identity, role/name/description/value/state/actions/relations/order/live policy/sensitivity/redaction/locale and optional geometry reference.
- Semantic trees are immutable projections, not canonical data owners. Actions return to the target owner for generation/capability/state revalidation.
- Separated keyboard focus, accessibility navigation cursor, selection, hover and visual attention.
- Defined deterministic non-spatial traversal and equivalent keyboard/semantic routes for Spatial Start, StartFolder, ContextDock, ConversationHistory, attachments, notifications and pinning.
- Established localized labels, non-color cues, announcement severity/coalescing, safe focus restoration and stale-node behavior.
- Defined `public` / `private` / `sensitive` / `restricted` content classes; unknown content defaults to sensitive.
- Split data disclosure into reference → metadata → content read → AI-context inclusion → explicit submission.
- Defined consent identity/scope: exact source generation, target service/session, purpose, selected items/range, operation, expiry, revocation and audit event.
- Folder drop, keyboard share and assistive activation use the same handoff policy; no implicit read, recursion, AI inclusion or submit.
- History/search/notifications/semantic output/diagnostics redact before fan-out; draft restore cannot resurrect consent or auto-submit.
- Defined fail-closed behavior for unknown policy/consent, stale semantic nodes, provider failure and resource pressure.

## Cross-contract consistency

- Respects B's single OS keyboard-focus authority and generation-scoped restoration.
- Respects C's canonical owners, capability checks, ContentHandoffController and ConversationSessionAdapter boundaries.
- Respects D's High Contrast/Reduced Motion/Reduced Transparency and OS critical > Presentation continuity > Apps ordering.
- Does not make semantic exposure equivalent to payload read, capability grant or AI consent.
- Does not claim accessibility conformance, secure isolation, external-service deletion or runtime enforcement.

## Validation and safety

- Documentation-only; no runtime/source code changed.
- `git diff --check`: passed.
- Relative-link audit: 15 links checked, 0 missing; six explicitly registered contract/evidence paths checked, 0 missing.
- No pytest/py_compile, broad test discovery, VM/Guest/namespace/mount/L5/GPU/display/audio/input hardware/device access or external AI submission.
- Daily host A-grade protection retained; no commit/push.

## Explicit limitations / OPEN

Role/action interoperability, wire schema/IPC, exact key bindings, text-scale/target metrics, locale/pronunciation/braille, per-domain classification, consent UX, durable audit/retention/erasure, multi-user/shared-display policy and real assistive-technology validation remain OPEN.

**Decision:** W4.10a-E is ACCEPTED at semantic/privacy policy maturity only. W4.10a remains IN PROGRESS; W4.10a-F Resource & Continuity is the next slice. W4.11 remains gated until all W4.10a slices are complete and accepted.
