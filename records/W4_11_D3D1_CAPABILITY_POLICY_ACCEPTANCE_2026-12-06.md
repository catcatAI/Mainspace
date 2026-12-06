# W4.11-D3D1 — Capability Policy Adapter and Rules Acceptance

**Date:** 2026-12-06
**Result:** ACCEPTED — IMPLEMENTED / MODEL-TESTED
**Next:** W4.11-D3E1 — FocusPolicy pure software owner
**Hardware/backend:** NOT AUTHORIZED

## 1. Delivered

- Extended runtime/policy.py while preserving PolicyReply's original four positional fields and existing legacy policy-point behavior.
- Added immutable CapabilityGrant and PolicyGrantOutcome, exact registered PO_WINDOW_*/PO_WORKSPACE_* point registry, bounded grant storage (maximum 1,024) and monotonic policy_generation.
- Effective grant add/change/revoke and execution trust/deny state changes advance policy generation exactly once; identical/no-op changes do not.
- Exact grant key binds requester owner/generation, capability ID and subject owner/ID/generation. Missing/unregistered/malformed context returns DEFER.
- Added runtime/policy_capability.py, a narrow typed adapter returning exact WindowManager CapabilityDecision and WorkspaceDecision values.
- Adapter binds exact request/fingerprint/requester/subject/issuer generation; query exceptions, ALLOW_ONCE and unknown outcomes fail closed as DEFER.
- Revocation is propagated explicitly using existing consumer generation update APIs; adapter does not mutate WindowManager or Workspace.
- Architecture and evidence boundary: docs/CAPABILITY_POLICY_OWNER_ARCHITECTURE.md.

## 2. Test evidence

- Policy capability/grant/adapter tests: **30 passed**.
- Selected existing pure PolicyModule compatibility tests: **3 passed**.
- Workspace service: **36 passed**.
- DisplayMapping provider: **53 passed**.
- Shared spatial contracts: **12 passed**.
- WindowManager G1/D1 model: **71 passed**.
- WindowManager G2 fake-owner replay: **27 passed**.
- WindowManager D2B runtime façade: **29 passed**.
- Combined explicit regression: **261 passed**.

Exact selected command:
python3 -m pytest -q tests/test_policy_capability.py tests/test_policy.py::test_unknown_policy_point_is_deferred_by_policy_module tests/test_policy.py::test_explicit_mainspace_baseline_policy_points_allow_only_complete_context tests/test_policy.py::test_no_decisions_path_no_crash tests/test_workspace_service.py tests/test_display_mapping.py tests/test_spatial_contracts.py tests/test_window_manager_model.py tests/test_window_manager_replay.py tests/test_window_manager_runtime.py

## 3. Static checks

- py_compile for changed/new runtime and test files: PASS.
- AST import and forbidden-API boundary audit: PASS.
- git diff --check: PASS.
- Existing WindowManager/Workspace consumer schemas, reducers and tests remained read-only.
- Existing path-backed tests/test_policy.py was not run as a whole; only three explicitly selected PolicyModule(None) tests ran.

## 4. Evidence boundary

D3D1 is a bounded in-memory PolicyModule extension and typed adapter. It does not implement persistent grants, signed grants, external identity authentication, IPC, cross-process atomicity, policy expiry leases, single-use ALLOW_ONCE consumption, kernel authorization, filesystem/device access control or hardware enforcement.

## 5. Safety

Only the D3D1 exact source/test allowlist and documentation/plan/status/record/index files were changed. PolicyModule tests used PolicyModule(None); no path-backed JSONL decision logging or filesystem-backed policy tests were run. No filesystem/L5, process, network, display probe, device, kernel, VM/Guest/KVM, GPU/display/audio/input hardware, firmware/driver or physical storage operations. Local Codebuff automation created commit baed092 for this package. The local branch is 11 commits ahead of origin/master; no push, reset, rebase or history rewrite was performed in this work session. A-grade daily-host protection preserved.
