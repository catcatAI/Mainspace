# Mainspace Accessibility — W4.12 專項計畫

**Work package:** W4.12  
**Status:** W4.12-A0/A1/A2/A3.0/A3.1/A4.0/A4.1 ACCEPTED；唯一 NEXT：W4.12-A5.0 semantic action/target-owner revalidation scope review  
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`  
**Prerequisites:** W4.10a-E accessibility/privacy semantics; W4.11 WindowManager/Workspace/Focus/Shell bounded software owners; W4.13 Input and W4.14 Audio remain separate owners.

## 1. Goal

建立獨立、版本化、可回放且具資源上限的 Accessibility semantic tree/navigation owner。它將各 canonical component owner 提供的已授權語意投影組成穩定的語意樹，維護獨立的 accessibility navigation cursor，並把 assistive activation 轉成目標 Owner 可重新驗證的 typed request。

Accessibility is a user-facing semantic/navigation authority, **not** a data owner, focus owner, input device owner, content permission broker, presentation renderer or application action executor.

## 2. Canonical owner boundaries

| Domain | Canonical owner | W4.12 responsibility / limit |
|---|---|---|
| Semantic source data and component state | Each component/service owner | W4.12 consumes immutable, policy-filtered semantic fragments; never reads raw business payload by itself |
| Global semantic tree identity/snapshot/revision | Accessibility Semantic Tree owner (W4.12) | Composes versioned semantic projections; rejects malformed, duplicate, cyclic, foreign-generation and over-budget trees |
| Accessibility navigation cursor and traversal | Accessibility Navigation owner (W4.12) | Owns semantic exploration position independently of keyboard focus, hover, selection and visual attention |
| Keyboard focus | FocusPolicy (W4.11) | W4.12 may request an explicit focus transfer through a typed request; it cannot commit focus |
| Pointer/keyboard/touch normalization, capture and device identity | InputRouter (W4.13) | W4.12 consumes normalized semantic navigation intents; no raw device ownership |
| Target action/state mutation | Target canonical owner (WindowManager, Workspace, Conversation, Notification, etc.) | W4.12 emits request only; target revalidates identity, generation, capability and current state |
| Theme labels, visual cues and local scene semantics | Theme / component / Presentation | W4.12 consumes safe semantic hints; these are not a global semantic tree or action authority |
| Speech/audio playback and device output | Audio subsystem (W4.14) | W4.12 may publish bounded announcement intents; Audio owns synthesis/stream/device behavior |
| Content classification, consent, revocation and redaction | Separate Privacy/Consent runtime owner — not yet assigned/implemented | Must filter semantic names/values/announcements before W4.12 publication; unknown classification/consent fails closed |

## 3. Planned slices (provisional until each scope review)

### W4.12-A0 — Accessibility semantic owner and privacy-runtime boundary scope review (ACCEPTED)

Static inspection of W4.10a-E, canonical owner matrix, W4.11 and existing Presentation/Theme semantic primitives. Freeze the owner matrix, privacy dependency and A1 exact allowlist. No runtime/tests changes.

### W4.12-A1 — Semantic tree contract and snapshot schema (ACCEPTED)

Delivered `docs/ACCESSIBILITY_SEMANTIC_TREE_CONTRACT.md` and acceptance record. Frozen semantic-tree/1 identity/provenance, immutable snapshots, typed roles/states/actions/relations, source revisions, independent cursor, action ack, GAP/STALE reset, announcement intent, privacy-filtered publication envelope and finite quotas. A2 pure model allowlist was frozen and accepted; A3.0 scope review is next.

### W4.12-A2 — Pure in-memory semantic tree model (ACCEPTED)

Implemented `runtime/accessibility_semantic_tree.py` with immutable identity/provenance, typed nodes/actions/relations/disclosure envelopes, bounded snapshot validation, reachability/cycle checks, atomic immutable snapshot/event reduction, replay/GAP/STALE handling and bounded receipt/event retention. **30 focused tests; 609 selected compatibility regression tests passed**; see `records/W4_12_A2_SEMANTIC_TREE_MODEL_ACCEPTANCE_2026-12-07.md`. No real privacy authority, source adapters, navigation cursor, action execution, audio or device integration.

### W4.12-A3.0 — Semantic Tree owner/source-projection scope review (ACCEPTED; static only)

Inspected current WindowManager, Workspace, DisplayMapping, FocusPolicy, Shell, App lifecycle, Theme and Presentation source APIs. Existing owners expose domain snapshots but not general privacy-filtered semantic fragments; A2 privacy receipts are opaque and not authenticated. Exact A3.1 allowlist and acceptance matrix are frozen in `docs/ACCESSIBILITY_TREE_OWNER_SCOPE.md`.

### W4.12-A3.1 — Semantic Tree owner and source projection adapters (ACCEPTED)

Implemented `runtime/accessibility_tree_owner.py` with immutable typed provider fragments, immutable trusted source registry, explicit static-public trust, safe redacted-label allowlist, privacy-filtered publication rejection, source-generation/revision freshness checks, deterministic multi-provider composition and atomic A2 snapshot/event promotion. **25 focused tests and 634 selected W4.11/E1/A2/A3.1 regression tests passed**; see `docs/ACCESSIBILITY_TREE_OWNER_ARCHITECTURE.md` and `records/W4_12_A3_1_SEMANTIC_TREE_OWNER_ACCEPTANCE_2026-12-07.md`. No live component adapters, dynamic/user-derived content, privacy authority, navigation, action, focus, input or audio authority.

### W4.12-A3.2 — Real component source adapters (BLOCKED / separately gated)

Requires canonical component owners to expose typed immutable semantic fragments and a real Privacy/Consent authority for dynamic/user-derived values. Existing snapshots are not accessibility fragments; no raw owner scraping is permitted. This package must not be marked accepted until source contracts and privacy verification are implemented and separately reviewed.

### W4.12-A4.0 — Accessibility Navigation cursor scope review (ACCEPTED; static only)

Inspected A2/A3.1 snapshots and FocusPolicy/InputRouter boundaries. Froze independent cursor identity/revision, deterministic logical traversal, node disappearance fallback, generation reset, full-snapshot rebase, bounded replay, required OS landmark refs and no focus/input/action/audio side effects. Scope: `docs/ACCESSIBILITY_NAVIGATION_CURSOR_SCOPE.md`; acceptance: `records/W4_12_A4_0_ACCESSIBILITY_NAVIGATION_CURSOR_SCOPE_ACCEPTANCE_2026-12-07.md`.

### W4.12-A4.1 — Accessibility Navigation cursor owner (ACCEPTED)

Implemented `runtime/accessibility_navigation.py`; 25 focused tests and 659 selected regression tests passed. Independent cursor identity/revision, full-snapshot rebase, deterministic traversal, exact OS anchors, fallback, bounded replay and no focus/input/action side effects.

### W4.12-A5.0 — Semantic action/target-owner revalidation scope review (NEXT; static only)

Inspect target-owner request/ack APIs and freeze action identity, requester/capability context, stale generation handling, idempotency, focus-transfer separation and failure behavior. No runtime/tests changes.

### W4.12-A5.1 — Assistive action request bridge

Translate semantic activation/value/scroll requests to target-owner typed requests. Target owner remains authoritative and revalidates. Focus transfer is a separate FocusPolicy request. No direct mutation.

### W4.12-A6 — Assistive output intent adapter

Publish bounded, deduplicated announcement intents with severity, event identity and privacy-filtered text. Audio output remains W4.14; tests use in-memory fake output only.

### W4.12-A7 — Bounded accessibility integration acceptance

Use real software owners and deterministic fake providers. Verify tree generation, cursor replay/reset, action-owner revalidation, focus separation, privacy fail-closed dependency, resource bounds and assistive output deduplication. No platform conformance claim.

## 4. Non-negotiable invariants

1. Semantic tree is an immutable projection, never canonical business state.
2. Every semantic node/action has stable owner-scoped identity and source generation; no label/path/index rebinding.
3. Accessibility cursor is independent from keyboard focus, pointer capture, hover, selection and visual attention.
4. Only target owner commits an action; semantic action is not a capability grant.
5. Stale/malformed/foreign-generation tree fragments or actions fail closed; GAP/STALE event cursors require authoritative snapshot reset.
6. Semantic labels/values/announcements must already be filtered by an authorized privacy policy; W4.12 cannot infer consent or downgrade classification.
7. Unknown/unavailable privacy decision means no sensitive value or announcement publication; safe generic/redacted label only.
8. OS SystemRail/SystemTray/recovery landmarks remain reachable even if App, AI, audio or semantic provider fails.
9. Resource bounds/backpressure apply to node count, depth, relation count, event journal, cursor history and announcement queue.
10. Reduced Motion/Transparency, high contrast, locale and text scaling cannot change semantic identity, logical order or action availability.

## 5. Explicit non-goals

- Content classification, consent grants/expiry/revocation, redaction engine, AI-context inclusion/submission enforcement or durable privacy audit; these require a separately assigned canonical Privacy/Consent owner.
- Keyboard focus arbitration (W4.11 FocusPolicy), raw input normalization/device identity/pointer capture/IME (W4.13).
- Speech synthesis, audio mixing, audio device loss or physical output (W4.14).
- Real screen reader/OS accessibility API conformance or platform-specific accessibility bridge until separately reviewed.
- Filesystem/user-data access, network/external AI, process telemetry, VM/Guest, kernel, GPU/display/hardware.

## 6. Safety and maturity

A0 is static only. All A2+ implementation slices require an exact allowlist and deterministic offline tests before execution. No runtime, test, filesystem, process, IPC, network, VM, kernel, device or hardware access is authorized by this plan alone.
