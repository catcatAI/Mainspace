# W4.11-E1 — Bounded Software Integrated Acceptance

**Date:** 2026-12-07  
**Decision:** ACCEPTED — bounded in-process software owner path  
**Test scope:** exact 22-file E0 allowlist; no runtime/test-source changes

## Exact command executed

```bash
python3 -m pytest -q \
  tests/test_supervisor_lifecycle_export.py \
  tests/test_app_lifecycle_adapter.py \
  tests/test_supervisor.py \
  tests/test_spatial_contracts.py \
  tests/test_window_manager_model.py \
  tests/test_window_manager_runtime.py \
  tests/test_window_manager_replay.py \
  tests/test_workspace_service.py \
  tests/test_display_mapping.py \
  tests/test_policy_capability.py \
  tests/test_focus_policy.py \
  tests/test_shell_composition.py \
  tests/test_presentation_supervisor.py \
  tests/test_spatial_integration_harness.py \
  tests/test_resource_priority.py \
  tests/test_resource_budget.py \
  tests/test_resource_decision.py \
  tests/test_presentation_asset_pipeline.py \
  tests/test_presentation.py \
  tests/test_theme.py \
  tests/test_theme_adapters.py \
  tests/test_theme_preview.py
```

**579 passed in 1.40s**

The 22-file AST inventory contained 517 top-level test functions; pytest collected 579 cases after parametrization. No directory discovery, `-k` filtering or unlisted test files were used.

## Accepted bounded software evidence

- WindowManager pure reducer/service/replay behavior and state/ack parity.
- Workspace catalog/create/select/reorder and explicit WM propagation.
- DisplayMapping generation, availability, invalidation and stale-geometry fencing.
- Capability grant/revocation generation and stale-decision rejection.
- FocusPolicy explicit/modal focus arbitration and Shell scope integration.
- Shell complete-state composition, exact mapping binding, replay, bounded receipts and owner-local atomic promotion.
- Supervisor lifecycle snapshots/events, adapter reset/replay, STOPPED ordering and explicit WM runtime propagation.
- ResourcePriority/ResourceBudget/ResourceDecision synthetic policy, protected-class ordering, infeasible allocation failure, bounded trace/replay.
- Presentation queue/app/frame/asset bounds, LKG/fallback, asset leases, stale-generation rejection, Theme adapters and CPU preview.
- D3H1 single-caller real-owner orchestration and failure-between-owners reconciliation.

## Explicit exclusions — not accepted by this record

- Content classification, purpose-scoped consent, consent expiry/revocation, redaction-before-fan-out, AI-context/submission enforcement and privacy isolation.
- Canonical semantic tree/navigation owner, accessibility cursor/action revalidation service, assistive-technology bridge or accessibility conformance.
- Real OS scheduler/quota enforcement, host telemetry or hardware resource guarantees.
- Durable persistence/restart recovery, IPC, cross-process generation fencing or cross-owner atomic commit.
- InputRouter/device/IME integration, compositor/GPU/DRM/KMS, physical display or pixel visibility.

`SemanticNode` and `ThemeStateSemantics` remain local data contracts only. Capability Policy generation is not content consent. These exclusions remain assigned to later owner packages and are not implied by the 579 passing tests.

## Scope and verification

- Exact 22-file E0 allowlist only: **579 passed**.
- No runtime implementation changes; no existing test source changes.
- E0 had already completed AST audit; E1 ran only the frozen command.
- `git diff --check` and Markdown link audit passed.
- No filesystem/device/process/IPC/network/VM/kernel/hardware operation; no commit/push.

## Acceptance and handoff

W4.11-E1 is **ACCEPTED** for the bounded in-process software reference owner path. W4.11 is complete at that maturity only; this does not mean the complete Spatial Desktop or its privacy/accessibility contracts are implemented. Next is **W4.12-A0 — Accessibility semantic owner and privacy-runtime boundary scope review (static only)**, which must separate the semantic tree/navigation/assistive API from the still-missing classification/consent/redaction enforcement owner. Platform/Input remain separately gated.
