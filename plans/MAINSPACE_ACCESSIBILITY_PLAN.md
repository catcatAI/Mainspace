# Mainspace Accessibility — W4.12 專項計畫

**Work package:** W4.12  
**Status:** W4.12-A0/A1/A2/A3.0/A3.1/A4.0/A4.1/A5.0/A5.1/A5.2/A5.3/A6.0/A6.1/A7.0/A7.1/A7.2 ACCEPTED（bounded in-process software reference maturity）；A3.2 BLOCKED；後續依主計畫 W4.13 InputRouter
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`  
**Prerequisites:** W4.10a-E accessibility/privacy semantics; W4.11 WindowManager/Workspace/Focus/Shell bounded software owners; W4.13 Input and W4.14 Audio remain separate owners.


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-UX-005；R-UX-006；R-UX-002（Spatial Shell）**。
- **階段對應：** W4.12-A0–A7：A0/A3/A5 查 InteractionScene target 與 visual/input 分界；A1/A2/A4 查 semantic/accessibility；A6/A7 查 announcement、privacy 與 presentation feedback。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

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

Implemented `runtime/accessibility_navigation.py` and `tests/test_accessibility_navigation.py`; **32 focused tests passed** and the explicit 7-file navigation/tree/focus/theme/spatial regression set passed **194 tests in 0.33s**. Independent cursor identity/revision, full-snapshot rebase, deterministic traversal, exact reachable OS anchors, hidden-ancestor fail-closed validation, deterministic fallback, bounded replay and no focus/input/action/audio side effects. See `docs/ACCESSIBILITY_NAVIGATION_ARCHITECTURE.md` and `records/W4_12_A4_1_ACCESSIBILITY_NAVIGATION_ACCEPTANCE_2026-12-07.md`.

### W4.12-A5.0 — Semantic action/target-owner revalidation scope review (ACCEPTED; static only)

Inspected A2 action descriptors and actual WindowManager, WorkspaceService, PolicyCapabilityAdapter and FocusPolicy request/ack APIs. Confirmed owner-side exact requester/target generations, policy generation, capability subject binding, fingerprint/idempotency, sequence high-water and bounded receipts. Found that A2 has no implemented action request/ack envelope or trusted action-target resolver; only ACTIVATE has a plausible current endpoint (WindowManager.activate_window), while SET_VALUE/EXPAND/COLLAPSE/SCROLL/DISMISS have no generic target APIs. Frozen the independent Workspace prerequisite and FocusPolicy transfer, the fail-closed capability rule, no cross-owner atomicity and exact A5.1 allowlist. See docs/ACCESSIBILITY_ASSISTIVE_ACTION_SCOPE.md and records/W4_12_A5_0_ACCESSIBILITY_ACTION_SCOPE_ACCEPTANCE_2026-12-07.md.

### W4.12-A5.1 — Typed assistive action bridge (ACCEPTED — protocol/reference only)

Implemented runtime/accessibility_action_bridge.py and tests/test_accessibility_action_bridge.py; **13 focused tests passed**. The bridge binds the canonical A3.1 SemanticTreeOwner, reads/rechecks its current snapshot, validates exact node/action membership, binds session requester/generation, fingerprint/idempotency/sequence, bounded receipts/in-flight reservations, exact typed WindowRef target shape, exact PO_WINDOW_ACTIVATE policy-decision binding and target acknowledgement pass-through. Port calls execute outside bridge locks; absent ports, DENY/DEFER, stale tree/target, unsupported actions and malformed acknowledgements fail closed. No production resolver or WindowManager adapter exists, so live ACTIVATE is NOT implemented; test ports are fixtures only. Other action kinds remain UNAVAILABLE. No existing owner/shared contracts were modified. See docs/ACCESSIBILITY_ASSISTIVE_ACTION_ARCHITECTURE.md and records/W4_12_A5_1_ACCESSIBILITY_ACTION_BRIDGE_ACCEPTANCE_2026-12-07.md.

### W4.12-A5.2 — Trusted WindowRef resolver and WindowManager activation adapter scope review (ACCEPTED; static only)

Confirmed that WindowManagerService.snapshot() exposes the canonical immutable WindowManagerState, whose existing WindowRecord.ref values and WindowManagerState.window(ref) support exact owner/object/per-window-generation resolution without synthesizing refs or changing owner/shared APIs. PolicyCapabilityAdapter.decide_window() and WindowManagerService.activate_window() are sufficient for the narrow ACTIVATE path; the target reducer remains final authority. Frozen the important distinction between WindowRef.generation and WindowManagerState.window_owner_generation, the A5.1 policy metadata and typed Workspace/Focus acknowledgement gaps, trusted requester composition boundary, restart/sequence constraint and exact A5.3 allowlist. Static only; no runtime/tests changed. See docs/ACCESSIBILITY_WINDOW_ACTIVATION_ADAPTER_SCOPE.md and records/W4_12_A5_2_WINDOW_ACTIVATION_ADAPTER_SCOPE_ACCEPTANCE_2026-12-07.md.

### W4.12-A5.3 — Bounded WindowManager ACTIVATE adapter implementation (ACCEPTED)

Implemented runtime/accessibility_window_activation.py and tests/test_accessibility_window_activation.py. The exact resolver returns only an existing WindowRef from the canonical immutable WindowManager snapshot; no descriptor-to-ref synthesis. The policy adapter uses the canonical PolicyCapabilityAdapter and preserves the exact WindowManager owner generation plus Policy reason code in the assistive-action/2 decision. The target adapter reconstructs the same wm-model/2 RequestRef/CapabilityDecision pair and calls WindowManagerService.activate_window; the target reducer independently revalidates all current state and policy/replay fences. Typed ActionTargetAck now preserves WorkspaceSelectionRequest on DEFERRED and FocusRequest on ACCEPTED, plus target revision. Workspace selection and FocusPolicy remain separate; no automatic follow-up, retry or cross-owner atomicity. Parameterized ACTIVATE descriptors are rejected rather than ignored. Trusted requester identity is explicit in-process composition only; no OS-level session authentication or durable replay claim. No existing WindowManager/Policy/Workspace/Focus/spatial owner contract was modified. **10 A5.3 tests passed; 23 combined A5.1/A5.3 focused tests and 296 selected cross-owner/accessibility regression tests passed.** See docs/ACCESSIBILITY_ASSISTIVE_ACTION_ARCHITECTURE.md and records/W4_12_A5_3_WINDOW_ACTIVATION_ADAPTER_ACCEPTANCE_2026-12-07.md.

### W4.12-A6.0 — Assistive output intent scope review (ACCEPTED; static only)

Confirmed AnnouncementIntent exists only in the A1 design contract; no runtime type, queue, receipt ledger or consumer adapter exists. Theme announce/severity is presentation metadata, AudioCue is asset-backed and AudioMixer uses MockAudioSink only; neither is TTS or a physical output service. A6.1 is restricted to exact current STATIC_PUBLIC semantic node names, fixed SemanticLivePolicy severity, trusted OS source for OS_CRITICAL, exact-node progress/status coalescing and bounded intent/receipt storage. REDACTED/PRIVACY_FILTERED/dynamic user-derived content remains blocked pending a real Privacy/Consent owner. Frozen 128/256 pending and 256/512 receipt quotas, no silent eviction, read/ack semantics, Audio authority and exact A6.1 allowlist. Static only; no runtime/tests changed. See docs/ACCESSIBILITY_ASSISTIVE_OUTPUT_SCOPE.md and records/W4_12_A6_0_ASSISTIVE_OUTPUT_SCOPE_ACCEPTANCE_2026-12-07.md.

### W4.12-A6.1 — Bounded AnnouncementIntent queue and publication adapter (ACCEPTED)

Implemented runtime/accessibility_announcements.py and tests/test_accessibility_announcements.py. The queue reads/rechecks the exact current SemanticTreeOwner snapshot, accepts only STATIC_PUBLIC nodes with non-NONE live policy, derives text exclusively from node.name (256 chars), binds tree/node/source generations/revision and disclosure provenance, and requires trusted OS source for OS_CRITICAL. Severity is fixed by SemanticLivePolicy. Exact replay is deduplicated; PROGRESS/POLITE_STATUS coalesce only for the same exact node at a newer revision; ACTION_REQUIRED/OS_CRITICAL are never silently replaced. Pending intents are bounded at 128/256, receipts at 256/512 and tracked high-water keys at 4096/8192; read batches revalidate current source eligibility, stale POLITE_STATUS/PROGRESS text is retired, ACTION_REQUIRED/OS_CRITICAL history remains only while the exact source stays public; explicit acknowledgements are bounded and capacity returns BACKPRESSURE without silent eviction. **20 focused tests and 316 selected cross-owner/accessibility regression tests passed.** No AudioMixer/TTS/screen reader/device output, dynamic/user-derived text, Privacy/Consent bypass, durable queue or cross-process delivery. See docs/ACCESSIBILITY_ANNOUNCEMENT_ARCHITECTURE.md and records/W4_12_A6_1_ANNOUNCEMENT_INTENT_ACCEPTANCE_2026-12-07.md.

### W4.12-A7.0 — Bounded accessibility integration acceptance scope review (ACCEPTED; static only)

Confirmed that A0–A6.1 can be exercised together in a test-only composition without a new runtime orchestrator or shared contract. Frozen 13 deterministic scenarios across SemanticTreeOwner/model, NavigationOwner, ActionBridge/WindowManager/Policy, separate Workspace/Focus follow-up outputs and AnnouncementQueue. Identified that WorkspaceSelectionRequest is not yet a WorkspaceService request/decision and FocusRequest is not yet a FocusTransitionRequest; neither has a production handoff adapter, and A7.1 verified they remain separate and are not auto-executed. A3.2 dynamic components remain blocked on typed source APIs and Privacy/Consent. Audio, InputRouter, platform AT/WCAG and hardware remain excluded. Static only. See docs/ACCESSIBILITY_INTEGRATION_ACCEPTANCE_SCOPE.md and records/W4_12_A7_0_ACCESSIBILITY_INTEGRATION_SCOPE_ACCEPTANCE_2026-12-07.md.

### W4.12-A7.1 — Deterministic in-process integration acceptance tests (ACCEPTED)

新增 `tests/test_accessibility_integration_acceptance.py`，以既有真實 in-process owners 與 synthetic fixtures 驗證 SemanticTreeOwner/model、獨立 NavigationOwner、source revision promotion、exact ACTIVATE → WindowRef resolver → PolicyCapabilityAdapter → WindowManager、exact replay、Workspace DEFERRED typed output、FocusRequest 分離、AnnouncementIntent name-only/freshness、REDACTED/PRIVACY_FILTERED fail-closed。**5 focused integration tests、321 selected cross-owner/accessibility regression tests passed**。未修改任何 runtime/shared owner contract/既有 test module；無 production orchestrator。詳見 `docs/ACCESSIBILITY_INTEGRATION_ACCEPTANCE_ARCHITECTURE.md` 與 A7.1 acceptance record。

### W4.12-A7.2 — Final accessibility readiness and residual-gap review (ACCEPTED; static only)

W4.12 accepted at bounded in-process software reference maturity. The complete maturity matrix, owner boundaries, G1–G10 residual gates, A7.1 evidence caveats and recommended dependency order are in `docs/ACCESSIBILITY_READINESS_AND_GAPS.md` and `records/W4_12_A7_2_ACCESSIBILITY_READINESS_ACCEPTANCE_2026-12-07.md`. This does not close A3.2 or claim production/platform/WCAG conformance. Next W4 package recommendation: W4.13 InputRouter scope/contract review, with the master plan remaining the sole global ordering authority.

The A7.2 review was static-only: no runtime/test changes and no platform/WCAG conformance claim. The accepted maturity and all residual gates are enumerated in the readiness architecture and acceptance record linked above.

### W4.12-A6/A7 — Implementation sequence completed

A6.1 bounded announcement-intent queue and A7.1 test-only multi-owner integration acceptance are complete. Their maturity limits and outstanding gates are recorded in the corresponding architecture and acceptance documents.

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

## 7. W4.12 final readiness

W4.12-A7.2 has accepted the W4.12 reference pipeline at bounded in-process software maturity. A3.2 live component adapters remain blocked by missing typed source APIs and Privacy/Consent authority. No production OS accessibility, platform AT/WCAG, dynamic/user-derived content, real input/audio output, cross-process, durable replay or hardware claim is made. See `docs/ACCESSIBILITY_READINESS_AND_GAPS.md`.
