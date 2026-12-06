# W4.12-A7.0 — Bounded Accessibility Integration Acceptance Scope

**Date:** 2026-12-07  
**Status:** ACCEPTED — static/API review only  
**Depends on:** W4.12-A0–A6.1; W4.11-D3B1/D3D1/D3E1/E1 bounded software owners  
**Next:** W4.12-A7.1 deterministic in-process integration acceptance tests

## 1. Decision

A7.1 can verify the existing accessibility pipeline with real in-process software owners and deterministic static-public fixtures, without adding a new production orchestrator or modifying any canonical owner/shared contract.

The acceptance must be described as a **multi-owner software integration test**, not a single atomic transaction. Each owner remains independent and receives only its own typed request. A7.1 test helpers may sequence calls to demonstrate handoff boundaries, but must not be packaged as a production cross-owner coordinator.

A7.1 exact allowlist:
- tests/test_accessibility_integration_acceptance.py (new)
- docs/ACCESSIBILITY_INTEGRATION_ACCEPTANCE_ARCHITECTURE.md (new)
- records/W4_12_A7_1_ACCESSIBILITY_INTEGRATION_ACCEPTANCE_2026-12-07.md (new)
- plans/MAINSPACE_ACCESSIBILITY_PLAN.md
- plans/MAINSPACE_MASTER_EXECUTION_PLAN.md
- PROJECT_STATUS.md
- docs/README.md
- records/README.md

No runtime source is required for A7.1. If an integration adapter or new owner API proves necessary, stop and create a separate scope review rather than expanding this allowlist.

## 2. Existing owner composition

### 2.1 Semantic source and model

SemanticTreeOwner owns provider registration, source generation/revision freshness, STATIC_PUBLIC/REDACTED/PRIVACY_FILTERED/OS_CRITICAL publication gates, deterministic multi-provider projection and atomic promotion of a complete immutable SemanticTreeSnapshot. Its model_state() and snapshot() are read-only exports.

The A7.1 fixture may publish only synthetic STATIC_PUBLIC nodes. Dynamic/user-derived content and PRIVACY_FILTERED publication remain blocked. REDACTED fixtures may be used only to prove no value/description/action/announcement leaks.

### 2.2 Navigation cursor

AccessibilityNavigationOwner.update_tree(snapshot) consumes a complete immutable SemanticTreeSnapshot. navigate(NavigationRequest) changes only its own AccessibilityCursorSnapshot. It does not mutate WindowManager, FocusPolicy, pointer, selection or announcements.

A7.1 must prove that cursor navigation/rebase is independent of keyboard focus and that a stale/foreign tree or cursor revision cannot be treated as a successful move.

### 2.3 Assistive action

SemanticActionBridge reads the canonical SemanticTreeOwner, validates exact current node/action membership and dispatches only a registered typed target port. WindowManagerActivationAdapter resolves an existing WindowRef from the canonical WindowManager snapshot, queries PolicyCapabilityAdapter and calls WindowManagerService.activate_window.

Only parameter-free ACTIVATE is executable. WorkspaceSelectionRequest on DEFERRED and FocusRequest on ACCEPTED are returned as typed independent outputs. The bridge does not invoke WorkspaceService or FocusPolicy.

### 2.4 Workspace and focus

WorkspaceService is a separate canonical owner with WorkspaceRequestRef/WorkspaceDecision and its own requester/policy/replay checks. The activation adapter's WorkspaceSelectionRequest is not itself a WorkspaceService request/decision pair; no canonical production translation adapter is currently registered.

FocusPolicy is a separate canonical focus arbiter requiring FocusTransitionRequest, current WindowManagerState and FocusScopeSnapshot. The activation adapter's FocusRequest is not itself a FocusTransitionRequest; requester, intent, scope identity and idempotency must be supplied by a separately trusted caller.

Therefore A7.1 may assert typed follow-up outputs and prove no implicit owner mutation. It must not claim automatic Workspace selection or FocusPolicy integration. A7.1 may separately exercise each owner using explicit test-owned typed requests, but those are independent owner tests, not production handoff adapters.

### 2.5 Announcement output

AccessibilityAnnouncementQueue publishes bounded STATIC_PUBLIC node-name intents, fixed severity, trusted OS_CRITICAL provenance, deterministic dedup/coalescing and read/ack. read_batch revalidates current source eligibility; a consumer must call is_current before any later output fan-out.

No AudioMixer, AudioCue, TTS, screen reader, captions UI, device or physical output is called. Audio/W4.14 remains separate.

## 3. Frozen A7.1 integration scenarios

1. A single trusted static-public fixture publishes through SemanticTreeOwner; A2 model state and snapshot agree on exact tree/source/node identity.
2. The same immutable snapshot is accepted by AccessibilityNavigationOwner; cursor navigation changes cursor revision only and does not mutate FocusPolicy/WindowManager state.
3. A newer source/tree revision is promoted atomically; navigation receives the complete new snapshot and deterministically rebases.
4. Stale/foreign node/action/tree/cursor refs are rejected or stale; no label/path/index rebinding.
5. Exact ACTIVATE passes through SemanticActionBridge → exact WindowRef resolver → PolicyCapabilityAdapter → WindowManagerService; WindowManager state is the final action result.
6. Exact replay is duplicate; conflicting idempotency, missing grant/DEFER, explicit DENY, stale policy generation and non-ready target do not synthesize success.
7. An inactive-Workspace target returns DEFERRED plus typed WorkspaceSelectionRequest; WorkspaceService remains unchanged until a separate explicit typed Workspace request is issued by the test.
8. An accepted activation returns FocusRequest; FocusPolicy is not mutated by the bridge. Any explicit FocusPolicy test request is a separate test action with its own requester/scope/request identity.
9. AnnouncementQueue publishes only exact current STATIC_PUBLIC node.name; duplicate/coalescing/ack/backpressure are deterministic.
10. A source change to REDACTED, removal or generation change prevents stale POLITE_STATUS/PROGRESS readout; ACTION_REQUIRED/OS_CRITICAL historical text remains eligible only while the exact source remains public/trusted and under the same live policy.
11. PRIVACY_FILTERED and dynamic/user-derived sources remain unavailable; no fake PrivacyDecisionRef is treated as authorization.
12. All queue/receipt/session limits remain bounded; no silent eviction, automatic retries, cross-owner rollback or implicit follow-up execution.
13. Test suite proves only in-process software behavior; no OS session authentication, IPC, process, persistence, platform AT/WCAG conformance, Audio, InputRouter, compositor/display or hardware behavior.

## 4. Explicit blockers and exclusions

- A3.2 live component adapters remain blocked pending typed component source APIs and a real Privacy/Consent owner.
- No canonical Privacy/Consent classification, scope, expiry, revocation or redaction-before-fan-out runtime exists.
- No production WorkspaceSelectionRequest → WorkspaceService adapter.
- No production FocusRequest → FocusPolicy adapter.
- No TTS, Audio announcement consumer, screen reader, braille, captions UI or device backend.
- No durable announcement/action/cursor replay or cross-process transport.
- No atomic transaction across SemanticTreeOwner, NavigationOwner, WindowManager, WorkspaceService, FocusPolicy and AnnouncementQueue.
- No platform accessibility or WCAG conformance claim.

## 5. Verification boundary

A7.1 runs an explicit allowlisted pure/in-process test set only. It may reuse existing test fixtures conceptually but must not edit existing owner test files or run broad filesystem/device/VM/hardware tests as evidence. All existing owners remain the final authorities for their state domains.

## 6. Static review result

**ACCEPTED.** A7.1 can be implemented as a new test-only integration acceptance module plus architecture/acceptance records and plan indexes. No production runtime orchestrator, shared contract change or canonical owner extension is required for the frozen scenarios. Workspace and Focus handoffs remain typed outputs, not automatically integrated actions.
