# Accessibility Multi-owner Integration Acceptance — W4.12-A7.1

**Status:** ACCEPTED — bounded deterministic in-process software acceptance  
**Date:** 2026-12-07  
**Test module:** `tests/test_accessibility_integration_acceptance.py`  
**Depends on:** W4.12-A0–A7.0; W4.11 WindowManager/Policy/Workspace/Focus owners

## 1. Purpose and maturity

A7.1 verifies that the accepted semantic-tree, navigation, action and announcement owners can coexist in one deterministic offline test run. It uses existing canonical in-process owners and test fixtures. The test module is not a production orchestrator, scheduler, transaction manager or security principal.

The evidence is limited to in-process software behavior. Each owner keeps its own state, revision, replay ledger and authority. Test sequencing does not create cross-owner atomicity or rollback.

## 2. Composition and scenarios

| Area | Integration assertion | Evidence |
|---|---|---|
| Tree/model | SemanticTreeOwner commits one immutable snapshot; model state, source refs and node provenance agree | `test_tree_model_navigation_and_source_revision_are_composed_without_focus_or_wm_mutation` |
| Navigation | NavigationOwner consumes an immutable full snapshot; cursor revision changes independently; old snapshot replay is duplicate and not rebound | same test; existing `tests/test_accessibility_navigation.py` |
| Source freshness | New source revision promotes a complete new tree revision; stale exact refs do not resolve by label or index | tree refresh and announcement stale-ref integration tests |
| ACTIVATE | SemanticActionBridge → exact WindowRef resolver → PolicyCapabilityAdapter → WindowManagerService; owner state is final authority | `test_exact_window_activation_and_replay_use_real_target_owner` and `tests/test_accessibility_window_activation.py` |
| Replay | Exact duplicate activation does not mutate WindowManager a second time | same test; bridge and WindowManager replay suites |
| Workspace follow-up | Inactive-workspace activation returns DEFERRED and typed WorkspaceSelectionRequest; WindowManager state remains unchanged | `test_inactive_workspace_is_deferred_and_followup_is_not_implicitly_executed` |
| Focus follow-up | Accepted activation returns typed FocusRequest; bridge does not execute FocusPolicy. FocusPolicy remains a separate owner and its typed-request validation remains in its own regression suite | ACTIVATE integration plus `tests/test_focus_policy.py`; no production translator is claimed |
| Announcements | Only exact STATIC_PUBLIC node.name is used; duplicate publication is deterministic; `is_current` rejects superseded provenance | `test_announcement_intents_are_current_name_only_and_fail_closed_after_redaction` |
| Privacy fail-closed | REDACTED source replacement invalidates historical intent; PRIVACY_FILTERED fragment is rejected even with an opaque structural receipt | announcement and privacy integration tests |
| Resource bounds | Queue limits are set explicitly in the integration fixture; full announcement suite verifies pending/receipt/tracked-key bounds and BACKPRESSURE | `tests/test_accessibility_announcements.py` |
| Deny/defer/stale target/policy race/non-ready target | No false success; final target owner revalidates | `tests/test_accessibility_window_activation.py` and `tests/test_accessibility_action_bridge.py` |

## 3. Privacy and output boundary

The integration uses only synthetic static-public fixtures. A structurally valid `PrivacyDecisionRef` is opaque data, not proof of an authorized Privacy/Consent decision. Dynamic/user-derived and PRIVACY_FILTERED publication remains blocked. REDACTED labels are not announcement sources.

AnnouncementQueue creates intents only. No TTS, AudioMixer, AudioCue, screen reader, captions UI, braille device, OS accessibility API or physical output is invoked.

## 4. Explicit exclusions

- No production cross-owner coordinator, global lock, transaction, rollback or automatic follow-up execution.
- No WorkspaceSelectionRequest-to-WorkspaceRequestRef translator and no FocusRequest-to-FocusTransitionRequest translator.
- No real Privacy/Consent classification, consent, revocation or redaction authority.
- No dynamic component source adapters (A3.2 remains blocked on typed source contracts and Privacy/Consent).
- No InputRouter, pointer/keyboard device path, Audio/W4.14, compositor, display, IPC, process boundary, persistence, OS session authentication, platform AT/WCAG conformance, kernel, VM or hardware.

## 5. Verification

Focused integration: **5 passed**.  
Selected cross-owner/accessibility regression: **321 passed**.

The selected regression command is recorded in `records/W4_12_A7_1_ACCESSIBILITY_INTEGRATION_ACCEPTANCE_2026-12-07.md`. These counts are bounded test evidence, not full repository test coverage or platform conformance.
