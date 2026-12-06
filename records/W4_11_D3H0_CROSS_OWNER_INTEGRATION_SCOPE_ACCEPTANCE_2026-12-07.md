# W4.11-D3H0 — Cross-owner Integration Scope Acceptance

**Date:** 2026-12-07  
**Decision:** ACCEPTED — static source/contract review only  
**Next:** W4.11-D3H1 — bounded in-memory cross-owner integration replay

## Reviewed source and contract set

- `runtime/workspace_service.py`, `docs/WORKSPACE_SERVICE_ARCHITECTURE.md`
- `runtime/display_mapping.py`, `docs/DISPLAY_MAPPING_PROVIDER_ARCHITECTURE.md`
- `runtime/policy.py`, `runtime/policy_capability.py`, `docs/CAPABILITY_POLICY_OWNER_ARCHITECTURE.md`
- `runtime/window_manager.py`, `runtime/window_manager_model.py`, `docs/WINDOW_MANAGER_ARCHITECTURE_CONTRACT.md`, `docs/WINDOW_MANAGER_OWNER_INTEGRATION_READINESS.md`
- `runtime/focus_policy.py`, `docs/FOCUS_POLICY_ARCHITECTURE.md`
- `runtime/shell_composition.py`, `runtime/spatial_contracts.py`, `docs/SHELL_COMPOSITION_ARCHITECTURE.md`
- `runtime/graph/application_supervisor.py`, `runtime/app_lifecycle_adapter.py`, `docs/APP_LIFECYCLE_WINDOW_ADAPTER_ARCHITECTURE.md`
- `runtime/presentation_supervisor.py`
- Current W4.10a accessibility/privacy, resource/continuity and test/acceptance contracts were consulted for authority boundaries.

## Findings

1. All reviewed mutable owners are independent in-process authorities with independent revision/generation domains. WorkspaceService, DisplayMappingProvider, PolicyModule, WindowManagerService, FocusPolicy, ShellCompositionCoordinator and GraphApplicationSupervisor use owner-local locks; AppLifecycleAdapter is single-consumer without internal concurrency control, and PresentationSupervisor exposes no explicit lock/concurrent-caller contract. No global transaction coordinator, shared lock order, durable journal or cross-owner atomic commit exists. D3H1 therefore serializes adapter and Presentation calls on one harness thread.
2. WorkspaceService owns catalog/order/active selection; WindowManager owns membership. Close/delete remains correctly deferred pending membership drain.
3. DisplayMappingProvider owns logical mapping identity/availability; WindowManager consumes refs independently; exact mapping snapshot is mandatory for Shell composition.
4. PolicyModule is canonical grant authority; effective policy changes advance policy generation. Caller must explicitly propagate generation to both WindowManager and WorkspaceService; old decisions fail closed.
5. WindowManager's operation/update results may expose only affected-window projections. Shell Composition must consume the full immutable WindowManagerState, never deltas as complete state.
6. FocusPolicy is sole keyboard-focus arbiter and consumes WM + Shell scope snapshots. Its outcomes and WM compatibility validation remain separate owner operations.
7. ShellCompositionCoordinator validates exact WM/mapping/Shell bindings and performs bounded owner-local atomic promotion. Its ack does not imply physical rendering or presentation readiness.
8. AppLifecycleAdapter requires initial full snapshot, contiguous event revisions and reset on GAP/STALE; adapter is single-consumer/read-only and caller explicitly updates WindowManager.
9. PresentationSupervisor has independent presentation/frame generations and readiness/LKG state; Shell composition revision is not Presentation generation.
10. Privacy/consent and semantic accessibility are specified upstream but no end-to-end semantic/privacy runtime owner exists in this integration slice. W4.12/W4.13 and platform/display backend remain gated.

## D3H0 scope and verification

- Static source and documentation review only.
- No runtime code changes; no test code changes; no integration implementation.
- No pytest or py_compile executed because this is a static-only review package.
- Documentation consistency and changed-file scope were checked; `git diff --check` passed.
- No filesystem/device/process telemetry, IPC, network, kernel, VM/Guest, hardware or external service operation.
- No commit or push.

## D3H1 exact allowlist

New: `runtime/spatial_integration_harness.py`, `tests/test_spatial_integration_harness.py`, `docs/SPATIAL_CROSS_OWNER_INTEGRATION_ARCHITECTURE.md`, `records/W4_11_D3H1_CROSS_OWNER_INTEGRATION_ACCEPTANCE_2026-12-07.md`.

Documentation tracking only: `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`, `plans/MAINSPACE_WINDOW_MANAGER_PLAN.md`, `PROJECT_STATUS.md`, `docs/README.md`, `records/README.md`.

No canonical owner implementation/shared-contract modifications and no existing owner test modifications are permitted in D3H1. The exact scenario matrix and forbidden scope are frozen in `docs/CROSS_OWNER_INTEGRATION_SCOPE.md`.

## Acceptance

D3H0 is ACCEPTED. D3H1 is unblocked only within the exact bounded in-memory harness allowlist above. Cross-owner atomicity, privacy enforcement, semantic accessibility, input integration, durable recovery and physical presentation remain unclaimed and gated.
