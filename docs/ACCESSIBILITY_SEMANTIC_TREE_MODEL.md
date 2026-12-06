# Accessibility Semantic Tree Model — W4.12-A2

**Status:** IMPLEMENTED — pure immutable in-memory model  
**Date:** 2026-12-07  
**Contract:** `docs/ACCESSIBILITY_SEMANTIC_TREE_CONTRACT.md` (`semantic-tree/1`)

## 1. Scope

`runtime/accessibility_semantic_tree.py` implements the pure data model and deterministic validation/reducer for immutable semantic-tree snapshots and bounded event replay. It is not a live Accessibility owner service. It does not enumerate components, read content, validate real privacy decisions, own the navigation cursor, dispatch actions, emit announcements or call Input/Focus/Audio.

## 2. Implemented types

- Identity/provenance: `SemanticTreeRef`, `SemanticNodeRef`, `SemanticSourceRef`, `PrivacyDecisionRef`, `SemanticBoundsRef`.
- Typed values: `SemanticRole`, `SemanticNodeState`, `SemanticRelationKind`, `SemanticLivePolicy`, `SemanticDisclosureKind`, `SemanticActionKind`, `SemanticActionParameter`, `SemanticActionRef`, `SemanticRelation`.
- Immutable state: `SemanticNodeSnapshot`, `SemanticTreeSnapshot`, `SemanticTreeLimits`, `SemanticTreeModelState`.
- Replay: `SemanticTreeEvent`, `SemanticEventReceipt`, `SemanticApplyStatus`, `SemanticTreeApplyResult`.
- Pure operations: `validate_snapshot`, `apply_snapshot`, `apply_event`.

No class starts a thread, opens a file, queries a service or mutates a canonical source owner.

## 3. Validation guarantees

`validate_snapshot` checks:

1. Exact `semantic-tree/1` contract and canonical tree creator identity.
2. Unique node/source/root identities and deterministic source/node/root order.
3. Every node's identity matches its exact source owner/generation and every source is present in `source_refs`.
4. Typed roles/states/actions/relations/live policy; contradictory state pairs and duplicate entries are rejected.
5. Privacy disclosure envelope shape: `PRIVACY_FILTERED` requires opaque `PrivacyDecisionRef`; `REDACTED` cannot carry value/description/actions/announcement; only that enum carries a privacy receipt.
6. Logical child/root/relation references resolve within the snapshot; every node is reachable from a root; child and OWNS/CONTAINS cycles reject.
7. Deterministic logical ordering independent of geometry and visual position.
8. Node/source/depth/relationship/action/child/text quotas are enforced before promotion.

The model cannot verify the authenticity, freshness, scope or revocation state of a `PrivacyDecisionRef`; it is an opaque structural reference only. Likewise, `OS_CRITICAL` structural validation checks the declared source-owner identifier string; a future live owner must authenticate source identity through its trusted owner registry. Neither check is a security boundary in A2.

## 4. Snapshot and event reducer

- `apply_snapshot(None, snapshot)` creates the initial immutable state and sets event high-water to the snapshot revision.
- Exact same-generation/same-revision replay is `DUPLICATE`; same revision with different content is `REJECTED`; revision regression is `STALE`.
- A higher tree generation or a higher same-generation authoritative snapshot atomically replaces the previous snapshot and clears retained events/receipts. Event high-water advances to the authoritative snapshot revision, fencing older event tails.
- `apply_event` requires exact tree identity and contiguous `base_revision → revision`. It validates the complete candidate before returning a new state; malformed candidates preserve the prior state.
- Exact retained event replay is `DUPLICATE`; a retained event ID with different payload is `REJECTED`; an event below the high-water after eviction is `STALE`; a future non-contiguous event is `GAP`.
- Event journal and receipt retention are independently bounded. High-water persists after eviction.
- Event fingerprints use deterministic in-process `repr` of frozen values for this model only. This is not a wire-format, cross-language fingerprint or cryptographic integrity scheme.

## 5. Default quotas and hard maxima

| Resource | Default | Hard maximum |
|---|---:|---:|
| Nodes per tree | 4,096 | 8,192 |
| Tree depth | 32 | 48 |
| Source fragments | 128 | 256 |
| Relations per node | 16 | 32 |
| Actions per node | 16 | 32 |
| Child refs per node | 256 | 512 |
| Name length | 256 | 512 |
| Description length | 1,024 | 2,048 |
| Value length | 256 | 512 |
| Retained events | 256 | 512 |
| Retained receipts | 256 | 512 |

All limits are immutable configuration values. Values outside the hard maximum are rejected. No silent truncation or partial promotion occurs.

## 6. Privacy boundary

`SemanticDisclosureKind` provides a structural envelope:

- `STATIC_PUBLIC`: static non-user-derived labels only; no privacy receipt.
- `PRIVACY_FILTERED`: requires an opaque external `PrivacyDecisionRef`; actual validation belongs to the future Privacy/Consent owner.
- `REDACTED`: no value, description, actions or announcement; caller supplies a safe generic name.

The pure model does not determine whether a source value is truly static or public. It does not create consent, classify content or read source data. Until a canonical Privacy/Consent owner exists, production publication of dynamic/user-derived values remains blocked.

## 7. Tests

`tests/test_accessibility_semantic_tree.py` contains 30 deterministic tests for immutable schema, source identity/provenance, disclosure rules, role/state/action/relation validation, tree reachability/cycles/order, node/depth/source/text bounds, snapshot duplicate/conflict/stale/generation reset, contiguous event replay/GAP/foreign generation, removal/upsert atomicity, receipt/event eviction and high-water fencing.

**Verification:** 30 focused tests passed; the 23-file selected compatibility regression passed 609 tests in 1.42s. `py_compile` passed for the new runtime and test modules.

## 8. Explicit non-goals

- No global semantic tree owner service or source component adapters.
- No accessibility cursor/navigation runtime.
- No target action request/dispatch bridge or FocusPolicy mutation.
- No announcement queue, screen reader, TTS, Audio or device output.
- No real Privacy/Consent authority, content resolver, redaction pipeline or AI-session enforcement.
- No wire serialization, IPC, persistence, cross-process recovery or cryptographic fingerprint.
- No filesystem, real user content, input device, kernel, VM/Guest, compositor, display or hardware.

A2 is pure in-memory model maturity only. W4.12-A3/A4/A5/A6 remain separate owner packages.
