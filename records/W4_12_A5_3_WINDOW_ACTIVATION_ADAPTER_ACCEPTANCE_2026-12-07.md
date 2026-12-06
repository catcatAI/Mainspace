# W4.12-A5.3 — Bounded WindowManager ACTIVATE Adapter Acceptance

**Date:** 2026-12-07  
**Status:** ACCEPTED — bounded in-process software integration  
**Runtime:** runtime/accessibility_action_bridge.py; runtime/accessibility_window_activation.py  
**Tests:** tests/test_accessibility_action_bridge.py; tests/test_accessibility_window_activation.py  
**Architecture:** docs/ACCESSIBILITY_ASSISTIVE_ACTION_ARCHITECTURE.md  
**Scope:** docs/ACCESSIBILITY_WINDOW_ACTIVATION_ADAPTER_SCOPE.md

## Delivered

Implemented WindowManagerActivationAdapter as the trusted in-process resolver, policy port and target port.

- Resolver reads the canonical immutable WindowManagerService snapshot and returns only an existing WindowRecord.ref whose owner, window ID and per-window generation exactly match the semantic action descriptor. It never constructs a WindowRef from descriptor strings.
- Policy port builds wm-model/2 RequestRef with the current WindowManager owner generation and calls PolicyCapabilityAdapter.decide_window() for each new request. Actual policy owner/generation/decision ID/outcome/reason code are preserved.
- Bridge contract advanced to assistive-action/2. ActionPolicyDecision requires WindowManager owner generation and canonical policy reason code, allowing the target adapter to reconstruct the exact same RequestRef/CapabilityDecision pair without an unbounded side cache.
- Target port calls WindowManagerService.activate_window(); the canonical WindowManager reducer independently checks all owner, policy, requester, request, capability, subject, replay, sequence and current-state fences.
- ActionTargetAck now carries optional typed WorkspaceSelectionRequest and FocusRequest plus target state revision. WindowManager DEFERRED is represented as DEFERRED with a typed Workspace prerequisite; ACCEPTED preserves its independent FocusRequest.
- The bridge never selects Workspace, mutates FocusPolicy, automatically retries, or claims cross-owner atomicity.
- ACTIVATE descriptors with non-empty parameters are rejected because WindowManager.activate_window has no parameter contract.

## Verification

- A5.3 focused tests: **10 passed**.
- Combined A5.1 bridge + A5.3 adapter tests: **23 passed**.
- Selected cross-owner/accessibility regression suite: **296 passed in 0.36s** across the bridge, activation adapter, semantic tree/owner, navigation, WindowManager model/replay/runtime, PolicyCapability and FocusPolicy tests.
- py_compile for both runtime modules and both test modules: passed.
- git diff --check: passed after final documentation/index update.

The tests use real in-process SemanticTreeOwner, WindowManagerService, PolicyModule and PolicyCapabilityAdapter objects. They cover exact resolver identity, successful activation, Workspace-deferred typed output, unsupported parameters, missing grant/DEFER, explicit DENY, separate WindowManager owner vs per-window generation, policy-generation race rejection, bridge replay and final target-owner rejection of a closing window.

## Boundaries and non-claims

This is bounded in-process software integration only. The requester identity is injected by trusted composition; there is no separate authenticated AssistiveSession owner or OS-level authentication. Bridge receipts and sequence are in-memory; durable replay/restart recovery is not implemented. FocusRequest is returned but not submitted to FocusPolicy here. WorkspaceSelectionRequest is returned but not submitted to WorkspaceService here. The bounded deadline budget is metadata only; cancellation, preemption and wall-clock deadline enforcement are not implemented. No automatic retry, cross-owner transaction, physical presentation, InputRouter, Audio, platform accessibility API, Privacy/Consent runtime, IPC, process, filesystem, persistence or hardware behavior is claimed.

Only parameter-free ACTIVATE is wired. SET_VALUE, EXPAND, COLLAPSE, SCROLL_FORWARD, SCROLL_BACKWARD and DISMISS remain unavailable.

## Scope and repository hygiene

Modified only the frozen A5.3 allowlist: new adapter and focused test; narrow A5.1 bridge protocol extension and corresponding test; architecture/acceptance documentation; accessibility/master plan, project status and docs/records indexes. No existing WindowManager, Policy, Workspace, FocusPolicy, spatial shared contract, semantic tree owner or navigation owner source was modified. No commit, push, reset, rebase or history rewrite.

## Next

**W4.12-A6.0 — Assistive output intent scope review (static/API review first).** Inspect existing announcement/audio/theme/privacy primitives and freeze a bounded, privacy-aware intent contract. Audio remains the only synthesis/mixing/device authority; do not add speech playback or bypass the Privacy/Consent gate.
