# W4.11-D3E0B — FocusTarget / FocusScope Shared Contract Extension Acceptance

**Date:** 2026-12-06
**Result:** ACCEPTED — ADDITIVE SHARED VALUE CONTRACT / MODEL-TESTED
**Next:** W4.11-D3E1 — FocusPolicy pure software owner
**Hardware/backend:** NOT AUTHORIZED

## 1. Delivered

- Added FocusTargetKind and FocusTargetRef with WINDOW / SHELL_SURFACE identity separation.
- Added lossless WindowRef -> WINDOW FocusTargetRef conversion and guarded reverse conversion; SHELL_SURFACE cannot be coerced to WindowRef.
- Added FocusScopeKind and immutable FocusScopeSnapshot with Shell-owned shell target catalog, allowed target set, blocking/modal preemption target and OS safe anchor validation.
- Added FocusTransitionIntent, FocusTransitionRequest and FocusTransitionOutcome binding request identity, requester generation, source revision, exact target, Shell scope owner/generation/revision and FocusPolicy generation.
- Added FocusRestorationToken with identifier-only prior target, optional WorkspaceRef and scope/source generation binding; Shell targets cannot carry App Workspace identity.
- Existing FocusRequest, FocusOutcome and FocusOutcomeKind remain unchanged.
- Updated docs/SPATIAL_OWNER_CONTRACTS.md; exact scope: docs/FOCUS_TARGET_CONTRACT_EXTENSION_SCOPE.md.

## 2. Test evidence

- Shared spatial contract suite: **29 passed**.
- Workspace service: **36 passed**.
- DisplayMapping provider: **53 passed**.
- Policy capability/adapter: **30 passed**.
- Selected existing pure PolicyModule compatibility: **3 passed**.
- WindowManager G1/D1 model: **71 passed**.
- WindowManager G2 replay: **27 passed**.
- WindowManager D2B runtime: **29 passed**.
- Combined explicit regression: **278 passed**.

Selected command:
python3 -m pytest -q tests/test_policy_capability.py tests/test_policy.py::test_unknown_policy_point_is_deferred_by_policy_module tests/test_policy.py::test_explicit_mainspace_baseline_policy_points_allow_only_complete_context tests/test_policy.py::test_no_decisions_path_no_crash tests/test_workspace_service.py tests/test_display_mapping.py tests/test_spatial_contracts.py tests/test_window_manager_model.py tests/test_window_manager_replay.py tests/test_window_manager_runtime.py

## 3. Static checks

- py_compile for shared contracts and selected dependent modules/tests: PASS.
- AST import boundary: standard-library-only shared module PASS.
- AST forbidden-API boundary: PASS.
- git diff --check: PASS.
- Existing WindowManager consumer schemas/reducers and InputRouter/DisplayBroker remained read-only.

## 4. Evidence boundary

D3E0B adds shared immutable values only. It does not implement FocusPolicy arbitration, Shell surface lifecycle/modal stack, InputRouter, pointer capture, IME, Accessibility, IPC, persistence or hardware behavior.

## 5. Safety

Only the D3E0B exact shared-contract/test allowlist and documentation/plan/status/record/index files were changed. No filesystem/L5, process, network, display probe, device, kernel, VM/Guest/KVM, GPU/display/audio/input hardware, firmware/driver or physical storage operations. Local Codebuff automation created commit c71aaf0 for the shared-contract implementation; documentation/status sync is in b2dec94. The local branch is 11 commits ahead of origin/master; no push, reset, rebase or history rewrite was performed in this work session. A-grade daily-host protection preserved.
