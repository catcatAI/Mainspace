# W4.11-D3E1 — FocusPolicy Pure Software Owner Acceptance

**Date:** 2026-12-07  
**Decision:** ACCEPTED — pure in-memory software reference owner  
**Implementation:** runtime/focus_policy.py  
**Tests:** tests/test_focus_policy.py  
**Architecture:** docs/FOCUS_POLICY_ARCHITECTURE.md  
**Shared contract prerequisite:** D3E0A and D3E0B ACCEPTED

## 1. Delivered

Implemented a bounded, serialized FocusPolicy owner consuming immutable WindowManagerState and trusted FocusScopeSnapshot inputs. It owns exactly one selected keyboard-focus target, an independent owner generation/state revision, bounded decision receipts and bounded identifier-only restoration tokens.

Implemented:
- exact WindowRef-backed target eligibility: READY, VISIBLE, RUNNING, active Workspace and current DisplayMapping generation;
- Shell surface target eligibility against the exact trusted Shell target catalog;
- explicit requester owner/generation allowlist;
- explicit, automatic, OS preemption and restoration intents;
- blocking-scope preemption and safe-anchor fallback;
- restoration-token validation and one-time consumption;
- WindowManager and Shell owner/generation/revision freshness checks;
- request ID/idempotency/fingerprint replay and conflicting-identity fail-closed behavior;
- bounded receipt admission before effects;
- WindowRef-only compatibility projection, with Shell targets never coerced into WindowRef.

Existing WindowManager reducers, FocusRequest/FocusOutcome shared compatibility types and all legacy input/display modules remain unchanged.

## 2. Focused test evidence

Exact command:

    python3 -m pytest -q tests/test_focus_policy.py

Result: **29 passed**.

Coverage includes target eligibility, Shell focus, requester trust, automatic-focus non-steal, modal scope preemption, OS-only preemption, stale scope/source fencing, idempotent replay, fingerprint conflict including cross-requester request-ID collision, capacity backpressure, owner-generation binding, restoration after modal dismissal, safe-anchor fallback after target invalidation and immutable WindowManager input behavior.

## 3. Combined regression

Exact command (307 passed in 0.61s):

    python3 -m pytest -q \
      tests/test_focus_policy.py \
      tests/test_policy_capability.py \
      tests/test_policy.py::test_unknown_policy_point_is_deferred_by_policy_module \
      tests/test_policy.py::test_explicit_mainspace_baseline_policy_points_allow_only_complete_context \
      tests/test_policy.py::test_no_decisions_path_no_crash \
      tests/test_workspace_service.py tests/test_display_mapping.py \
      tests/test_spatial_contracts.py tests/test_window_manager_model.py \
      tests/test_window_manager_replay.py tests/test_window_manager_runtime.py

This is the prior 278-test explicit spatial/Workspace/DisplayMapping/CapabilityPolicy/WindowManager baseline plus 29 FocusPolicy tests.

Selected py_compile passed for all touched runtime/test modules; FocusPolicy AST forbidden-API audit passed; git diff --check passed. No filesystem-backed policy test, integration test with real Shell/InputRouter/DisplayBroker, device test or hardware test is included.

## 4. Architecture and non-goals

FocusPolicy is the only keyboard-focus arbitration owner. It does not own pointer capture, normalized input events, Accessibility navigation, Shell lifecycle/composition, WindowManager lifecycle, Capability Policy grants or Presentation frame state.

The implementation is process-local and in-memory. It does not claim cross-process fencing, persistence, distributed atomicity or production OS integration. Focus decision, WindowManager activation, Shell composition and Presentation remain separate owner commits.

No edits to runtime/inputrouting.py or runtime/display.py. No filesystem, process, network, kernel, VM/Guest, physical display, GPU, driver or hardware operations.

## 5. Scope notes / limitations retained

- Requester allowlist is injected trust configuration, not a Capability Policy grant.
- FocusTransitionOutcome.target is the requested target; actual current target is exposed by FocusPolicySnapshot.current_target.
- When restoration-token capacity is exhausted, safe preemption still occurs but no restoration promise is made.
- No automatic background restoration occurs; a caller must submit a fresh RESTORE request with the retained token after the blocking scope has ended.
- No multi-owner transaction is claimed.

## 6. Repository and execution boundary

Only the D3E1 implementation/test files and its architecture/plan/status/index/acceptance documentation were in scope. No commit or push was performed by this work package. Existing repository history and any external automation behavior are not modified.

**Next:** W4.11-D3F0 — Shell Composition Coordinator scope review (documentation/static review only).

