# W4.11-E0 — Integrated Acceptance Readiness Review

**Date:** 2026-12-07  
**Decision:** ACCEPTED — static source/test inventory only  
**Next:** W4.11-E1 — bounded software acceptance regression

## Reviewed evidence

- W4.11-A canonical contract and G1/G2 model/runtime/replay source/tests.
- D3A1–D3H1 shared contracts, Workspace, DisplayMapping, Capability Policy, FocusPolicy, Shell Composition, App lifecycle adapter and real-owner integration harness.
- PresentationSupervisor, PresentationAssetPreparer, ResourcePriorityArbiter, ResourceBudgetArbiter, ResourceDecisionPipeline and Theme adapters/CPU preview.
- `docs/SPATIAL_DESKTOP_TEST_AND_ACCEPTANCE_MODEL.md` and `docs/SPATIAL_ACCESSIBILITY_AND_PRIVACY_CONTRACT.md`.
- Exact test inventories for W4.11 owners and eight additional E1 resource/presentation/theme modules.

## Findings

1. Model/runtime parity has explicit pure reducer, service wrapper and replay evidence; D3H1 adds real-owner in-process orchestration.
2. Owner-local identity/generation/revision, replay, reset, backpressure and atomic candidate promotion have executable software evidence. Cross-owner atomicity does not exist.
3. ResourcePriority, ResourceBudget and ResourceDecision are deterministic synthetic software owners; PresentationSupervisor/asset pipeline enforce bounded queues, frame/asset limits, LKG and failure behavior. None is a real OS scheduler or enforced host quota.
4. `SemanticNode` and `ThemeStateSemantics` are local data descriptions only. No canonical semantic tree/navigation owner, assistive output bridge or accessibility action revalidation service was found.
5. No canonical content-classification owner, Consent Broker/lease, revocation runtime, redaction-before-fan-out pipeline or AI-session enforcement implementation was found. Capability Policy grants do not imply content consent.
6. Privacy/accessibility contract remains SPECIFIED only; it cannot be promoted by local semantic-value or capability-generation tests.
7. Presentation submit/pending/LKG is software continuity evidence only; it does not prove pixels rendered or physically visible.

## E1 exact acceptance allowlist

E1 is test execution/documentation only. It may run exactly these 22 files:

`tests/test_supervisor_lifecycle_export.py`, `tests/test_app_lifecycle_adapter.py`, `tests/test_supervisor.py`, `tests/test_spatial_contracts.py`, `tests/test_window_manager_model.py`, `tests/test_window_manager_runtime.py`, `tests/test_window_manager_replay.py`, `tests/test_workspace_service.py`, `tests/test_display_mapping.py`, `tests/test_policy_capability.py`, `tests/test_focus_policy.py`, `tests/test_shell_composition.py`, `tests/test_presentation_supervisor.py`, `tests/test_spatial_integration_harness.py`, `tests/test_resource_priority.py`, `tests/test_resource_budget.py`, `tests/test_resource_decision.py`, `tests/test_presentation_asset_pipeline.py`, `tests/test_presentation.py`, `tests/test_theme.py`, `tests/test_theme_adapters.py`, `tests/test_theme_preview.py`.

AST inventory found **517 top-level test functions** (387 in the D3H1 files + 130 additional resource/presentation/theme tests). D3H1 collected 425 pytest cases after parameter expansion; E1 must report its actual pytest collection/result. This is not a test result. E1 must run the exact command frozen in `docs/WINDOW_MANAGER_INTEGRATED_ACCEPTANCE_READINESS.md` and record actual pytest results.

No runtime/shared-contract changes or existing test-file modifications are authorized in E1. Privacy/consent enforcement, semantic accessibility conformance, InputRouter, persistence, cross-owner atomicity and physical display remain outside acceptance.

## E0 scope and verification

- Static review only; no runtime or test source edits.
- No pytest or py_compile executed.
- AST inspection of eight additional E1 candidate files found 130 top-level tests, no `tmp_path`/`tmpdir` fixtures and no direct open/Path write/subprocess/socket/os.system calls.
- `git diff --check` and Markdown link audit passed.
- No filesystem/device/process/IPC/network/VM/kernel/hardware operation; no commit/push.

**Acceptance:** E0 is ACCEPTED. E1 is unblocked only for the frozen explicit 22-file regression command. W4.11 is accepted at bounded software-reference maturity only; broader Spatial Desktop privacy/accessibility runtime remains unimplemented and separately gated.
