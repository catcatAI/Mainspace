# Spatial Cross-owner Integration Architecture — W4.11-D3H1

**Status:** IMPLEMENTED — bounded in-memory reference harness  
**Date:** 2026-12-07  
**Scope authority:** `docs/CROSS_OWNER_INTEGRATION_SCOPE.md` (D3H0 ACCEPTED)

## 1. Purpose

`runtime/spatial_integration_harness.py` provides a deterministic, single-caller orchestration seam across the accepted software owners. It does not become a canonical state owner, a transaction coordinator, a scheduler or an OS service. Every canonical owner remains independently authoritative. PolicyModule may still invoke its configured decision evidence sink as part of its own query behavior; the harness does not bypass or relocate that owner-controlled side effect. The harness holds references to those owners, captures their immutable public snapshots, calls one owner at a time and verifies the result before propagating state.

The harness is intentionally synchronous. `AppLifecycleAdapter` is single-consumer and `PresentationSupervisor` has no explicit concurrent-caller contract, so the integration harness serializes all operations from one caller thread. It does not create workers or locks around owner calls.

## 2. Topology

```mermaid
flowchart TD
    P[PolicyModule] -->|generation + decisions| W[WorkspaceService]
    P -->|generation + decisions| M[WindowManager]
    W -->|immutable catalog + active ref| M
    D[DisplayMappingProvider] -->|exact mapping refs| M
    G[GraphApplicationSupervisor] -->|snapshot / event batch| A[AppLifecycleAdapter]
    A -->|explicit runtime facts| M
    M -->|full immutable WindowManagerState| S[ShellCompositionCoordinator]
    D -->|exact DisplayMappingSnapshot| S
    S -->|FocusScopeSnapshot| F[FocusPolicy]
    M -->|fresh WindowManagerState| F
    F -->|window focus compatibility result| M
    S -->|accepted logical composition binding| H[Harness handoff]
    H -->|SceneFrame submission| R[PresentationSupervisor]
```

The diagram represents caller-mediated sequencing, not direct nested calls under another owner's lock. Shell composition consumes one full WM snapshot and one exact provider mapping snapshot. Focus consumes a fresh WM snapshot and the FocusScopeSnapshot published in the current Shell composition. Presentation handoff validates the Shell acknowledgement/mapping/source-revision pair before submitting the caller-supplied frame.

## 3. Implemented orchestration surface

| Method | Owner interactions | Result / boundary |
|---|---|---|
| `propagate_policy_generation()` | PolicyModule → WorkspaceService → WindowManager | Advances each consumer independently; remembers partial progress so retry does not reapply an already committed upstream generation. Constructor requires Workspace policy generation to have been initialized to the current PolicyModule generation because Workspace's public snapshot omits that field. |
| `create_workspace`, `select_workspace`, `reorder_workspace` | PolicyCapabilityAdapter → WorkspaceService → WindowManager | Uses exact typed decision/request binding, then propagates immutable ordered refs and active ref only after ACCEPTED/DUPLICATE. |
| `publish_mapping`, `invalidate_mapping`, `propagate_display_mappings()` | DisplayMappingProvider → WindowManager | Creates bounded deterministic source requests, validates provider status, propagates the complete immutable mapping-ref catalog. Geometry is not rewritten. |
| `apply_lifecycle_snapshot()` | Supervisor → Adapter → WindowManager | Requires authoritative full snapshot and explicitly propagates lifecycle facts. |
| `apply_lifecycle_events(cursor)` | Supervisor → Adapter → WindowManager | GAP/STALE is intercepted and returns RESET_REQUIRED before event application; caller must fetch a full snapshot. Only records newer than the supplied cursor are propagated. |
| `compose(display_id, ...)` | WindowManager + DisplayMapping → Shell | Captures one complete WM snapshot and exact mapping snapshot; rejects absent/stale refs; validates acknowledgement transaction identity. UNAVAILABLE remains an owner acknowledgement, not an exception or commit. |
| `refresh_focus_inputs()`, `transition_focus()` | Shell + WindowManager → FocusPolicy → WindowManager | Updates FocusPolicy with the latest WM and Shell scope. Only WINDOW focus outcomes are converted to WindowManager compatibility outcomes; Shell surface focus is never coerced to WindowRef. |
| `handoff_presentation(ack, mapping, frame, ...)` | Shell acknowledgement → PresentationSupervisor | Requires COMMITTED/DUPLICATE, matching mapping and retained source revision before frame submission. Returns submit result and Presentation snapshot; does not call `present_pending` or claim pixels are visible. |
| `validate_presentation_outcome(outcome)` | Caller-supplied outcome → WindowManager validator | Validates only an explicit typed outcome; never synthesizes one from a frame submission. |

## 4. Construction and sequencing invariants

The constructor checks canonical owner identity across Workspace, DisplayMapping, Policy, FocusPolicy and App lifecycle against WindowManager; checks Policy/Focus generations; and requires the initial Workspace and DisplayMapping snapshots to match the initial WindowManager state exactly. It cannot inspect Workspace's private policy-generation field; callers must initialize WorkspaceService with `policy.policy_generation` before constructing the harness.

All operations are sequential. The harness does not capture a globally atomic multi-owner snapshot. A source can advance between reads; the owner-level generation/revision fences remain authoritative. A downstream exception is surfaced as `SpatialIntegrationError` with completed upstream stages preserved. The harness does not claim global rollback.

Policy propagation tracks Workspace and WindowManager independently. If Workspace accepts a new generation and WindowManager fails, a retry skips Workspace and resumes at WindowManager. Workspace/display snapshot propagation similarly tracks source revisions and treats an exact already-propagated revision as DUPLICATE without causing another WindowManager revision.

Lifecycle GAP/STALE batches are recognized before calling the adapter because the existing adapter's strict batch-shape validator rejects a stale cursor whose `latest_revision` is below `since_revision`; the harness translates that source status into RESET_REQUIRED and does not partially apply events.

## 5. Failure and recovery behavior

- Policy revocation: caller revokes the canonical grant, calls `propagate_policy_generation`, and then obtains fresh decisions. A pre-revocation decision is rejected by Workspace/WindowManager generation fences.
- Display invalidation: provider publishes a new unavailable mapping generation; WindowManager receives the new ref; Shell returns UNAVAILABLE and retains its prior composition (if any). The harness does not reuse old mapping geometry.
- Mapping replacement: provider and WindowManager adopt the new ref, but existing WindowRecord geometry still references the old ref. `compose` fails closed until a separately authorized geometry update is made.
- Lifecycle GAP/STALE: no events are applied; `RESET_REQUIRED` instructs the caller to fetch `lifecycle_snapshot()` and reinitialize the adapter.
- Focus: only FocusPolicy selects keyboard focus; Shell OS modal scope preempts to its declared Shell target. WindowManager validation is separate and applies only to Window focus outcomes.
- Shell replay: exact duplicate returns the owner's original composition revision; the harness does not invent another receipt or promotion.
- Presentation: mismatched mapping/source binding is rejected before frame submission. Accepted submit remains pending until PresentationSupervisor independently presents it; no physical display guarantee exists.
- Partial propagation: completed upstream owner state remains authoritative. Retry/reconciliation begins from fresh snapshots; no fake cross-owner rollback.

## 6. Explicit non-goals and limits

- No global transaction coordinator, cross-owner atomic commit, common lock or common revision.
- No persistence, crash recovery, IPC, network, threads, background workers or process telemetry.
- No Workspace close/delete; membership-drain remains D3B2 prerequisite.
- No semantic accessibility tree, consent/privacy enforcement runtime or content redaction.
- No InputRouter, pointer capture, IME or device identity (W4.13).
- No compositor, GPU, DRM/KMS, monitor, physical display or hardware integration.
- No application process start/stop authority is added to the harness; lifecycle facts are read-only and WindowManager updates are explicit.
- No claim that Shell COMMITTED means Presentation READY or that Presentation submission means pixels are visible.

## 7. Verification

**Result:** 16 focused integration tests passed; 425 selected owner/integration regression tests passed. The runtime and test module also passed `py_compile`.

The new integration test module uses actual WorkspaceService, DisplayMappingProvider, PolicyModule/PolicyCapabilityAdapter, WindowManagerService, FocusPolicy, ShellCompositionCoordinator, GraphApplicationSupervisor/AppLifecycleAdapter and PresentationSupervisor instances. Fault injection is limited to test monkeypatching of an owner boundary. The focused integration suite passed 15 tests and the selected upstream regression set passed 424 tests; exact commands/results are recorded in `records/W4_11_D3H1_CROSS_OWNER_INTEGRATION_ACCEPTANCE_2026-12-07.md`.
