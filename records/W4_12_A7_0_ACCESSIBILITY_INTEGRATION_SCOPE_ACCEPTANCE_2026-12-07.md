# W4.12-A7.0 — Bounded Accessibility Integration Acceptance Scope

**Date:** 2026-12-07  
**Status:** ACCEPTED — static/API review only  
**Scope:** docs/ACCESSIBILITY_INTEGRATION_ACCEPTANCE_SCOPE.md  
**Next:** W4.12-A7.1 deterministic in-process integration acceptance tests

## Reviewed

- SemanticTreeOwner snapshot/model-state/provider/publication gates.
- AccessibilityNavigationOwner full-snapshot update, independent cursor state and replay.
- SemanticActionBridge + WindowManagerActivationAdapter + PolicyCapabilityAdapter + WindowManagerService ACTIVATE path.
- WorkspaceService independent request/decision/replay API.
- FocusPolicy independent FocusTransitionRequest/scope/current-WindowManager validation.
- AccessibilityAnnouncementQueue static-public name-only intent, dedup/coalescing/read/ack and read-time source revalidation.
- Existing Privacy/Consent, Audio, InputRouter and platform accessibility boundaries.

## Findings

1. A7.1 can use the existing canonical software owners without adding a runtime orchestrator.
2. Semantic tree publication, navigation cursor, WindowManager activation and announcement queue can be exercised in one deterministic test fixture, but each owner remains independently authoritative.
3. WorkspaceSelectionRequest is not a WorkspaceRequestRef/WorkspaceDecision; no production adapter exists.
4. FocusRequest is not a FocusTransitionRequest; no production adapter exists. Neither follow-up may be automatically executed by the action bridge.
5. A3.2 dynamic component adapters remain privacy-gated. No Privacy/Consent runtime exists.
6. AnnouncementQueue is intent-only; AudioMixer/MockAudioSink is not TTS or physical output.
7. A7.1 must be test-only and must not imply cross-owner atomicity, platform conformance, OS session authentication or hardware integration.

## Acceptance

- A7.1 exact allowlist and 13-item scenario matrix frozen.
- No runtime/shared-contract/owner/test source changes in A7.0.
- Static/API review only; no tests were run.
- No commit/push/reset/rebase/history rewrite.

## Next

**W4.12-A7.1 — Deterministic in-process integration acceptance tests.** Add only the new test module and its architecture/acceptance/plan files. Exercise real in-process owners with synthetic static-public fixtures. Keep Workspace and Focus follow-ups explicit and separate; no Privacy/Consent, Audio, platform or hardware bypass.
