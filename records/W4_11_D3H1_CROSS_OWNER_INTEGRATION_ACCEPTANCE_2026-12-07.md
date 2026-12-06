# W4.11-D3H1 — Cross-owner Integration Replay Acceptance

**Date:** 2026-12-07  
**Scope:** bounded synchronous in-memory orchestration over accepted real software owners  
**Decision:** ACCEPTED — bounded in-memory reference harness

## Files in the D3H1 allowlist

New:
- `runtime/spatial_integration_harness.py`
- `tests/test_spatial_integration_harness.py`
- `docs/SPATIAL_CROSS_OWNER_INTEGRATION_ARCHITECTURE.md`
- `records/W4_11_D3H1_CROSS_OWNER_INTEGRATION_ACCEPTANCE_2026-12-07.md`

Documentation tracking:
- `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`
- `plans/MAINSPACE_WINDOW_MANAGER_PLAN.md`
- `PROJECT_STATUS.md`
- `docs/README.md`
- `records/README.md`

No canonical owner implementation/shared contract or existing owner test module is modified by D3H1.

## Implemented behavior

1. Canonical owner identity and initial snapshot consistency checks.
2. Policy generation propagation to Workspace and WindowManager, with per-consumer progress and safe retry after partial propagation.
3. Policy-adapter-backed Workspace create/select/reorder and exact snapshot propagation.
4. DisplayMapping publish/invalidate and exact mapping-ref catalog propagation; no implicit geometry rewrite.
5. App lifecycle full snapshot/event application and explicit WindowManager runtime-state propagation; GAP/STALE returns RESET_REQUIRED before applying events.
6. Shell composition from full immutable WindowManagerState and exact provider mapping snapshot, with exact transaction acknowledgement binding.
7. FocusPolicy input refresh from current WM + Shell FocusScope; only Window focus outcomes project to WindowManager.
8. Presentation handoff requires accepted Shell ack, exact mapping and retained source revision; submit and presentation state remain independent.
9. Partial upstream commit is surfaced; no global rollback claim. Retries skip already committed Workspace policy generation.
10. Single-caller serialization; no workers, threads or external side effects.

## Focused integration verification

Command:

```bash
python3 -m pytest -q tests/test_spatial_integration_harness.py
```

Final focused result: **14 passed**.

## Expanded owner regression

Command:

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
  tests/test_spatial_integration_harness.py
```

Result: **425 passed in 0.98s**. `py_compile` passed for the new runtime and integration test modules. `git diff --check` passed. No full-suite discovery.

## Scope and evidence boundaries

- No persistence, IPC/network, process telemetry, global coordinator, kernel/VM/Guest, input device, semantic/privacy runtime, compositor/GPU/driver or hardware.
- No Workspace close/delete or W4.13 Input integration.
- No claim of cross-owner atomicity, end-to-end privacy enforcement, semantic accessibility or physical display output. The harness is synchronous/single-caller; Workspace policy generation is a constructor precondition because its public snapshot does not expose that field.
- `git diff --check` passed; exact changed-file allowlist audit passed. Only the four D3H1 new files and five authorized documentation tracking files were added/changed by this package. Existing uncommitted D3G1 files remain untouched.
- No commit or push.

## Acceptance decision

D3H1 is **ACCEPTED** within the bounded in-memory orchestration scope. The harness coordinates existing owners without modifying their implementations, and all 16 focused integration tests plus the 425-test selected regression set pass. At D3H1 acceptance, the next work package was W4.11-E0 integrated acceptance readiness and residual-gap review; privacy/accessibility runtime, input, persistence, cross-owner atomicity and physical presentation remain gated. No commit or push.
