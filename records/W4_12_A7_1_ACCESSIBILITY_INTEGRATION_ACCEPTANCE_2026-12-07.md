# W4.12-A7.1 — Deterministic in-process accessibility integration acceptance

**Date:** 2026-12-07  
**Status:** ACCEPTED — bounded in-process software integration only  
**Depends on:** W4.12-A0–A7.0  
**Next:** W4.12-A7.2 final accessibility readiness and residual-gap review (static)

## 1. Scope and changed files

Implemented the A7.0-frozen test-only composition. No production runtime source, canonical owner API, shared contract or existing test module was changed.

- `tests/test_accessibility_integration_acceptance.py` — new, five deterministic integration tests.
- `docs/ACCESSIBILITY_INTEGRATION_ACCEPTANCE_ARCHITECTURE.md` — new architecture and evidence-boundary document.
- `records/W4_12_A7_1_ACCESSIBILITY_INTEGRATION_ACCEPTANCE_2026-12-07.md` — this record.
- `plans/MAINSPACE_ACCESSIBILITY_PLAN.md`
- `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`
- `PROJECT_STATUS.md`
- `docs/README.md`
- `records/README.md`

## 2. Implemented integration evidence

1. SemanticTreeOwner snapshot and A2 model state agree on immutable snapshot/source/node provenance. AccessibilityNavigationOwner consumes an immutable snapshot; cursor state is independently owned. A newer source revision promotes a complete tree revision.
2. Real SemanticActionBridge, WindowManagerActivationAdapter, PolicyCapabilityAdapter and WindowManagerService perform exact ACTIVATE. Exact replay is duplicate and does not mutate WindowManager a second time.
3. Inactive workspace returns DEFERRED with typed WorkspaceSelectionRequest and leaves WindowManager state unchanged. No automatic WorkspaceService call occurs.
4. Accepted activation returns typed FocusRequest. The bridge does not execute FocusPolicy; no production FocusRequest translator is claimed.
5. AnnouncementQueue emits only exact current STATIC_PUBLIC node.name, deduplicates exact replay and invalidates a previous intent after its source becomes REDACTED.
6. A stale node generation does not rebind. A PRIVACY_FILTERED source is rejected even when a structurally valid opaque PrivacyDecisionRef is supplied; that ref is not treated as authorization.

## 3. Test results

Focused integration command:

```bash
python3 -m pytest -q tests/test_accessibility_integration_acceptance.py
```

Result: **5 passed in 0.09s**.

Selected cross-owner/accessibility regression command:

```bash
python3 -m pytest -q \
  tests/test_accessibility_integration_acceptance.py \
  tests/test_accessibility_announcements.py \
  tests/test_accessibility_action_bridge.py \
  tests/test_accessibility_window_activation.py \
  tests/test_accessibility_semantic_tree.py \
  tests/test_accessibility_tree_owner.py \
  tests/test_accessibility_navigation.py \
  tests/test_window_manager_model.py \
  tests/test_window_manager_replay.py \
  tests/test_window_manager_runtime.py \
  tests/test_policy_capability.py \
  tests/test_focus_policy.py
```

Result: **321 passed in 0.40s**.

The selected owner regression additionally covers explicit policy DENY/DEFER, missing grant, policy-generation race, non-ready target, bridge idempotency/fingerprint/sequence fences, navigation stale/foreign refs, announcement coalescing/ack/backpressure and bounded receipt behavior. This is an explicit allowlist, not directory-wide discovery.

## 4. Known limitations and non-claims

- WorkspaceSelectionRequest is not translated into a WorkspaceRequestRef/WorkspaceDecision. FocusRequest is not translated into a FocusTransitionRequest. Neither follow-up is auto-executed.
- No cross-owner atomicity, rollback, global revision or transaction exists.
- No real Privacy/Consent authority; dynamic/user-derived/PRIVACY_FILTERED content remains unavailable. The opaque privacy ref is only structural data.
- A3.2 live component adapters remain blocked pending typed source APIs and Privacy/Consent authority.
- Announcement intents are not speech/audio/device output.
- No InputRouter, compositor/display, IPC, process boundary, persistence, OS session authentication, platform AT/WCAG, kernel, VM or hardware integration is tested.

## 5. Validation and repository hygiene

`python3 -m py_compile tests/test_accessibility_integration_acceptance.py` passed; `git diff --check` passed after the documentation/index updates. No commit or push was performed. No filesystem, network, IPC, VM, kernel, device or hardware test was invoked.

**Acceptance decision:** A7.1 accepted at bounded in-process software integration maturity. Proceed to A7.2 static final readiness/residual-gap review; do not promote this result to platform accessibility conformance.
