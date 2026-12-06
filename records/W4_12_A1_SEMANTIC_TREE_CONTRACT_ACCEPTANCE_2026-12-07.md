# W4.12-A1 — Semantic Tree Contract and Snapshot Schema Acceptance

**Date:** 2026-12-07  
**Decision:** ACCEPTED — schema/design contract only  
**Next:** W4.12-A2 — Pure in-memory semantic tree model

## Delivered

- `docs/ACCESSIBILITY_SEMANTIC_TREE_CONTRACT.md`
- Updated `plans/MAINSPACE_ACCESSIBILITY_PLAN.md`, `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`, `PROJECT_STATUS.md` and docs/records indexes.

## Frozen contract

- `semantic-tree/1` typed identity/provenance: SemanticTreeRef, SemanticNodeRef, SemanticSourceRef and opaque PrivacyDecisionRef.
- Typed role/state/action/relation/live-policy enums; stable logical order independent of pixels.
- Immutable SemanticNodeSnapshot and SemanticTreeSnapshot with exact source refs, revision and generation fencing.
- Independent AccessibilityCursorSnapshot; no implicit keyboard-focus, selection, hover or activation changes.
- Typed SemanticActionRequest/Ack; target owner alone revalidates and commits.
- SemanticTreeEventBatch OK/GAP/STALE/UNAVAILABLE/BACKPRESSURE; full authoritative reset after gap.
- Bounded AnnouncementIntent; Audio/W4.14 owns playback.
- Explicit quotas for node count/depth/source fragments/relations/actions/text/event receipts/announcement queues.
- Privacy-filtered publication boundary: missing/stale/unavailable PrivacyDecisionRef means safe generic/redacted projection only. Accessibility cannot mint or interpret consent.

## Additive schema clarification applied during A2 model design

A2 implementation required an explicit disclosure envelope to make the privacy-filtered publication rule structurally testable. `docs/ACCESSIBILITY_SEMANTIC_TREE_CONTRACT.md` was additively clarified with `SemanticDisclosureKind` (`STATIC_PUBLIC`, `PRIVACY_FILTERED`, `REDACTED`), required `disclosure_kind` on each node, and fail-closed redacted-field restrictions. This is a documentation-only schema refinement; it adds no privacy authority or runtime behavior. It is included in the exact A2 allowlist below.

## A2 exact implementation allowlist

New: `runtime/accessibility_semantic_tree.py`, `tests/test_accessibility_semantic_tree.py`, `docs/ACCESSIBILITY_SEMANTIC_TREE_MODEL.md`, `records/W4_12_A2_SEMANTIC_TREE_MODEL_ACCEPTANCE_2026-12-07.md`.

Documentation tracking only: `plans/MAINSPACE_ACCESSIBILITY_PLAN.md`, `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`, `PROJECT_STATUS.md`, `docs/README.md`, `records/README.md`.

A2 is pure in-memory tree validation/reducer only, with synthetic source fragments/privacy receipts. No real content reads, no real Privacy owner, no target owner mutation, no cursor/navigation runtime, no Input/Audio/assistive device, no filesystem/IPC/network/hardware.

## Verification

- Documentation/schema review only; no runtime/tests changes and no pytest/py_compile.
- `git diff --check` and Markdown link audit passed.
- No commit/push.

**Acceptance:** W4.12-A1 is ACCEPTED. W4.12-A2 is unblocked only within the exact allowlist above.
