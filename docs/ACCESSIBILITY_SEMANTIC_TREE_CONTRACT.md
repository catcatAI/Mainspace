# Accessibility Semantic Tree Contract — W4.12-A1

**Status:** ACCEPTED — schema/design contract only  
**Date:** 2026-12-07  
**Owner:** W4.12 Accessibility Semantic Tree and Navigation subsystem  
**Prerequisites:** W4.12-A0 accepted owner boundaries; W4.10a-E semantic/privacy policy; W4.11 FocusPolicy/WindowManager; W4.13 Input and W4.14 Audio remain separate.

## 1. Purpose and authority

This contract defines the immutable semantic projection envelope, stable node identity, tree revision, source fragment provenance, typed relations/actions, bounded update events, accessibility cursor and announcement intent. It does not define component business data, content classification, consent policy, keyboard focus, physical input, speech synthesis or target action execution.

The Accessibility subsystem owns exactly two mutable state domains:

1. the global semantic tree projection assembled from immutable source-owner fragments;
2. the accessibility navigation cursor over one exact tree generation/revision.

Each source component retains its own business/content state. Each action target retains its own mutation authority. Privacy/classification/consent remains a separate canonical owner, not an Accessibility submodule.

## 2. Contract vocabulary

`SEMANTIC_TREE_CONTRACT_VERSION = "semantic-tree/1"`.

All identities are opaque, owner-scoped and generation-aware. Labels, paths, display names, array indices, pixel coordinates and order positions are never identity. Every public snapshot/event/request/ack is immutable; collections are tuples with deterministic ordering. No mutable mapping or caller-owned list may cross the owner boundary.

### 2.1 Identity and provenance

| Type | Required fields | Meaning |
|---|---|---|
| `SemanticTreeRef` | `owner_id`, `tree_id`, `generation` | One Accessibility-owned tree instance; replacement increments generation |
| `SemanticNodeRef` | `source_owner`, `node_id`, `generation` | Stable source-owner node identity; tree position is not identity |
| `SemanticSourceRef` | `owner_id`, `object_id`, `generation`, `revision`, `fragment_id` | Exact component snapshot that produced a fragment |
| `PrivacyDecisionRef` | `owner_id`, `decision_id`, `generation`, `source_revision` | Opaque reference to a future canonical Privacy/Consent decision; Accessibility cannot mint or reinterpret it |
| `SemanticActionRef` | `action_id`, `target_owner`, `target_object_id`, `target_generation`, `action_kind` | Typed action target; parameters are separately typed and bounded |

A source fragment must bind its source owner/object/generation/revision. A tree snapshot records the exact source refs it contains. Replacing a source owner generation invalidates fragments from the old generation; the tree owner must rebuild or publish an explicit unavailable state, never rebind by label.

### 2.2 Roles and state

`SemanticRole` is a versioned enum: `ROOT`, `LANDMARK`, `GROUP`, `HEADING`, `TEXT`, `BUTTON`, `CHECKBOX`, `RADIO`, `TEXTBOX`, `SLIDER`, `LIST`, `LIST_ITEM`, `MENU`, `MENU_ITEM`, `DIALOG`, `STATUS`, `PROGRESS`, `IMAGE`, `TABLE`, `ROW`, `CELL`, `SEPARATOR`, `GENERIC`.

`SemanticNodeState` is a typed immutable set/tuple over: `ENABLED`, `DISABLED`, `SELECTED`, `EXPANDED`, `COLLAPSED`, `CHECKED`, `UNCHECKED`, `BUSY`, `INVALID`, `REQUIRED`, `READ_ONLY`, `CURRENT`, `HIDDEN_FROM_NAVIGATION`.

Contradictory pairs (enabled/disabled, expanded/collapsed, checked/unchecked) are invalid. Unsupported future roles/states/actions are rejected or mapped to `GENERIC` with no activation; they are never guessed.

### 2.3 Relations and logical order

`SemanticRelationKind`: `LABELLED_BY`, `DESCRIBED_BY`, `CONTROLS`, `OWNS`, `CONTAINS`, `MEMBER_OF`, `FLOW_TO`.

Each `SemanticRelation` references two exact `SemanticNodeRef` values in the same tree generation. Dangling, duplicate, cross-generation or cyclic ownership/containment relations reject the candidate. Non-ownership relations may form cycles only where the schema explicitly permits it; A2 model will conservatively reject all cycles in `OWNS`/`CONTAINS` and validate all other refs.

`order_key` is a deterministic tuple of non-negative integer segments. Traversal order is semantic/logical, independent of pixel position, animation, z-depth or visual prominence. `bounds_ref` is optional advisory geometry and cannot define identity or sole navigation reachability.

## 3. Node and tree snapshot envelope

### 3.1 SemanticNodeSnapshot

Required:

- `ref: SemanticNodeRef`
- `role: SemanticRole`
- `name: str` — non-empty, localized accessible name
- `state: tuple[SemanticNodeState, ...]`
- `order_key: tuple[int, ...]`
- `actions: tuple[SemanticActionRef, ...]`
- `relations: tuple[SemanticRelation, ...]`
- `source: SemanticSourceRef`
- `privacy_decision: PrivacyDecisionRef | None`
- `disclosure_kind: SemanticDisclosureKind`

Optional:

- `description: str | None`
- `value: str | None`
- `landmark_id: str | None`
- `live_policy: SemanticLivePolicy` (default `NONE`)
- `bounds_ref: SemanticBoundsRef | None` (opaque mapping/source geometry reference)
- `children: tuple[SemanticNodeRef, ...]`

`SemanticLivePolicy`: `NONE`, `POLITE_STATUS`, `PROGRESS`, `ACTION_REQUIRED`, `OS_CRITICAL`. Only an OS-trusted source may assign `OS_CRITICAL`; Apps cannot elevate announcement severity.

`SemanticDisclosureKind`: `STATIC_PUBLIC`, `PRIVACY_FILTERED`, `REDACTED`. `PRIVACY_FILTERED` requires a non-null `PrivacyDecisionRef`; `STATIC_PUBLIC` is restricted to static non-user-derived OS/component labels and must not carry a privacy receipt; `REDACTED` carries no dynamic value and uses only a safe generic label. Duplicate child refs, malformed action targets and relations to foreign tree/source generations reject the candidate.

### 3.2 Privacy-filtered publication rule

Accessibility does not own classification or consent. A source fragment containing dynamic/user-derived names, descriptions, values, metadata or announcement text must carry a valid opaque `PrivacyDecisionRef` from the separately authorized privacy owner. The reference proves only that an external decision exists; it is not itself permission and Accessibility cannot mint it.

If the privacy decision is missing, stale, unavailable or cannot be validated, the tree owner must not publish the dynamic value. It must downgrade to `REDACTED` and publish only a safe generic label such as `Private item` / `Unavailable item`, with no sensitive description/value, no payload-derived action label and no announcement text. The pure model validates the envelope shape but cannot verify a real privacy receipt until the separate Privacy/Consent owner exists. Unknown classification defaults sensitive; unknown consent defaults not granted. Capability Policy grants are not content consent.

A1 defines this dependency envelope only. It does not implement the Privacy/Consent authority, redaction engine, audit store, content resolver or AI-session enforcement.

### 3.3 SemanticTreeSnapshot

Required:

- `contract_version`
- `tree: SemanticTreeRef`
- `revision: int` (strictly increasing within tree generation)
- `source_refs: tuple[SemanticSourceRef, ...]` (unique and deterministic)
- `roots: tuple[SemanticNodeRef, ...]`
- `nodes: tuple[SemanticNodeSnapshot, ...]` (unique by exact ref, sorted by `order_key` then owner/ref identity)
- `created_by_owner: str` (Accessibility owner identity)

Optional: `workspace_ref`, `surface_ref`, `display_mapping_ref` and a non-sensitive `unavailable_reason` enum. A snapshot is a semantic projection, not a serialized copy of source payloads.

## 4. Cursor, action and output contracts

### 4.1 AccessibilityCursorSnapshot

Required: `cursor_owner`, `cursor_generation`, `cursor_revision`, `tree_ref`, `tree_revision`, `current_node: SemanticNodeRef | None`, `anchor_node: SemanticNodeRef | None`.

The cursor is independent of keyboard focus, pointer capture, hover, selection and visual attention. Moving the cursor does not focus, activate, select or read underlying content. When the node disappears, the navigation owner resolves a deterministic owner-approved semantic anchor (valid parent, next logical sibling, then surface landmark); if none exists, it publishes a safe unavailable cursor state. It never silently rebinds to a same-label node.

### 4.2 SemanticActionRequest / Ack

A request binds: `request_id`, `idempotency_key`, `fingerprint`, `tree_ref`, `tree_revision`, `node_ref`, exact `SemanticActionRef`, requester identity/generation and the source node generation. The target owner independently revalidates current target identity/generation, capability, policy and current state.

`SemanticActionOutcome`: `ACCEPTED`, `DUPLICATE`, `REJECTED`, `STALE`, `UNAVAILABLE`, `BACKPRESSURE`.

The acknowledgement is the target owner's result. Accessibility must not synthesize success, mutate the target state or equate `ACCEPTED` with a downstream effect not confirmed by that owner. An explicit activation may separately request FocusPolicy to transfer keyboard focus; the focus acknowledgement remains independent.

### 4.3 Tree event cursor and reset

`SemanticTreeCursor` binds exact tree owner/generation/revision. `SemanticTreeEventBatch` statuses: `OK`, `GAP`, `STALE`, `UNAVAILABLE`, `BACKPRESSURE`.

Events must be contiguous and source-generation compatible. Exact replay is idempotent; conflicting replay rejects. GAP/STALE requires an authoritative full `SemanticTreeSnapshot` reset; no partial event application after a gap. Journal/receipt retention is bounded and high-water marks prevent old evicted events from being replayed as new.

### 4.4 AnnouncementIntent

`AnnouncementIntent` is an output request, not audio playback. It binds event ID, tree ref/revision, node ref, live policy, bounded privacy-filtered text, locale and deduplication key. Audio/W4.14 owns speech synthesis and device output. Duplicate event identity/version is suppressed; progress is coalesced; OS-critical classification cannot be assigned by an App. No announcement may bypass the privacy-filtered publication rule.

## 5. Default resource quotas

A2/A3 must enforce explicit finite limits before candidate promotion. Initial defaults (versioned and configurable only within hard maxima):

| Resource | Default | Hard maximum |
|---|---:|---:|
| Nodes per tree | 4,096 | 8,192 |
| Tree depth | 32 | 48 |
| Source fragments per snapshot | 128 | 256 |
| Relations per node | 16 | 32 |
| Actions per node | 16 | 32 |
| Child refs per node | 256 | 512 |
| Name length | 256 chars | 512 chars |
| Description length | 1,024 chars | 2,048 chars |
| Value length | 256 chars | 512 chars |
| Retained tree events | 256 | 512 |
| Retained action receipts | 256 | 512 |
| Pending announcement intents | 128 | 256 |

Exceeding a limit rejects/backpressures the candidate before publication; no silent truncation, partial tree or unbounded recursive traversal. Limits do not imply a real-time or platform memory guarantee.

## 6. Failure and recovery

- Foreign owner/tree generation, stale source revision, malformed relation or conflicting node identity: reject candidate; preserve previous valid tree snapshot.
- Source owner unavailable or privacy receipt stale/missing: publish safe unavailable/redacted projection only; do not preserve a stale sensitive value as LKG.
- Event GAP/STALE: fetch full authoritative source/tree snapshot and reset; never apply a partial tail.
- Cursor node removed: deterministic semantic anchor fallback; no keyboard-focus mutation unless explicit focus request is separately accepted.
- Target action stale/denied/unavailable: expose target acknowledgement; no synthetic success or automatic retry with a changed request identity.
- Announcement queue full: backpressure/coalesce according to live policy; preserve critical system navigation and consent review/cancel routes.
- Assistive output provider loss: retain semantic tree/cursor while source/privacy generations remain valid; reconnect requires fresh snapshot and privacy validation.

## 7. Conformance and non-goals

This contract is a typed software design target. It does not establish WCAG/AT conformance, native screen-reader integration, braille, speech synthesis, physical input, privacy isolation, consent enforcement, external AI retention/deletion, compositor output or production security.

## 8. A2 implementation gate

A2 may implement only a pure in-memory semantic tree model and deterministic validation/reducer, using synthetic privacy receipts and source fragments. It must not read real content, mint real privacy decisions, invoke assistive devices or mutate target owners. Exact A2 allowlist:

- `runtime/accessibility_semantic_tree.py` (new)
- `tests/test_accessibility_semantic_tree.py` (new)
- `docs/ACCESSIBILITY_SEMANTIC_TREE_MODEL.md` (new)
- `records/W4_12_A2_SEMANTIC_TREE_MODEL_ACCEPTANCE_2026-12-07.md` (new)
- `plans/MAINSPACE_ACCESSIBILITY_PLAN.md`
- `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`
- `PROJECT_STATUS.md`
- `docs/README.md`
- `records/README.md`

No existing runtime/shared contract/test file modifications are permitted in A2. A2 is not the navigation cursor owner; that is A4.
