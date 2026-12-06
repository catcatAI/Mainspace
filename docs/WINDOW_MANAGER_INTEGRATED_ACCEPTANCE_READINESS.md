# WindowManager Integrated Acceptance Readiness — W4.11-E0

**Status:** ACCEPTED — static source/test inventory only  
**Date:** 2026-12-07  
**Next:** W4.11-E1 — bounded software acceptance regression (explicit tests only)

## 1. Decision and maturity

E0 reconciles W4.11-A through D3H1 against the planned W4.11-E criteria. The bounded WindowManager/Workspace/DisplayMapping/Policy/Focus/Shell/App-lifecycle/Presentation software path is ready for a selected regression acceptance run. This is not full Spatial Desktop acceptance.

The decisive boundary is that **privacy freshness and accessibility semantics are only partially represented by local data contracts**. No runtime semantic tree provider, accessibility cursor/navigation owner, assistive-technology bridge, consent broker, content-classification owner, redaction pipeline or AI-session enforcement runtime was found in the inspected `runtime/` source. Those criteria cannot be upgraded to MODEL-TESTED or INTEGRATION-TESTED by running local `SemanticNode` or capability-policy tests.

E0 is static-only: no source/test implementation changes and no pytest/py_compile execution.

## 2. Evidence inventory

### 2.1 Canonical state and model/runtime parity

| Domain | Implemented source seam | Existing explicit evidence | E1 treatment |
|---|---|---|---|
| WindowManager model/runtime | `runtime/window_manager_model.py` pure reducers; `runtime/window_manager.py` serialized service wrapper; `runtime/window_manager_replay.py` fake-owner ordering | `tests/test_window_manager_model.py` (69), `tests/test_window_manager_runtime.py` (29), `tests/test_window_manager_replay.py` (27) | Run all exact files; compare immutable state, operation ack, idempotence, owner ordering and no-mutation rejection |
| Workspace | `WorkspaceService` owns refs/order/active selection; WM owns window membership | `tests/test_workspace_service.py` (36), D3H1 real-owner propagation tests | Run; close/delete remains deferred |
| DisplayMapping | provider owns exact refs/generation/availability; WM adopts ref catalog; Shell consumes exact snapshot | `tests/test_display_mapping.py` (41), `tests/test_shell_composition.py` (30), D3H1 mapping integration | Run; geometry is never implicitly rewritten |
| Capability policy | `PolicyModule` typed grant/revoke and policy generation; adapter translates decisions | `tests/test_policy_capability.py` (26), D3H1 stale-decision propagation tests | Run; capability freshness only, not content consent |
| Focus | sole `FocusPolicy`, immutable WM + Shell scope, typed transition receipts | `tests/test_focus_policy.py` (24), D3H1 modal integration | Run; keyboard focus only |
| Shell composition | complete WM snapshot + exact mapping; bounded candidate, fingerprint, replay and owner-local promotion | `tests/test_shell_composition.py` (30), D3H1 composition tests | Run; logical publication only |
| App lifecycle | Supervisor lifecycle snapshot/event journal; read-only adapter; explicit WM update | `tests/test_supervisor_lifecycle_export.py` (9), `tests/test_app_lifecycle_adapter.py` (8), D3H1 reset/STOPPED/replay tests | Run; no process telemetry or lifecycle authority added |
| Presentation | bounded pending frames, LKG, failure fallback, asset lease preparation | `tests/test_presentation_supervisor.py` (28), `tests/test_presentation_asset_pipeline.py` (19), D3H1 handoff tests | Run; submit/pending/LKG is not physical display output |

### 2.2 Resource and continuity evidence

| Owner | Source | Exact candidate tests | What is actually established |
|---|---|---|---|
| Priority arbiter | `runtime/resource_priority.py` | `tests/test_resource_priority.py` (17) | Synthetic pressure classification, protected service-class order, hysteresis and staged recovery |
| Multi-domain budget | `runtime/resource_budget.py` | `tests/test_resource_budget.py` (8) | Synthetic CPU/memory/bandwidth/storage/network allocations, minima-first order and infeasible-budget failure |
| Resource decision pipeline | `runtime/resource_decision.py` | `tests/test_resource_decision.py` (13) | One synthetic snapshot through priority, allocation, presentation and bounded replay trace |
| Presentation/asset continuity | `runtime/presentation_supervisor.py`, `runtime/presentation_asset_pipeline.py` | `tests/test_presentation_supervisor.py` (28), `tests/test_presentation_asset_pipeline.py` (19) | Queue/app/frame/asset bounds, stale rejection, leases, fallback, LKG and owner-local failure behavior |
| Theme/CPU preview | `runtime/theme_adapters.py`, Theme CPU preview | `tests/test_theme.py` (31), `tests/test_theme_adapters.py` (22), `tests/test_theme_preview.py` (12) | Token schema/adapters, contrast fixtures, reduced-motion geometry and CPU preview/LKG; not Spatial runtime or native display |

The eight additional E1 candidate files above were AST-audited: 130 top-level test functions in the eight additional files; no `tmp_path`/`tmpdir` test fixtures and no direct `open`, `Path.open/write_*`, subprocess, socket or `os.system` calls were found in the audited source. The explicit E1 command is frozen below; broad discovery is forbidden.

### 2.3 Privacy and accessibility — partial foundations only

- `runtime/presentation.py::SemanticNode` is an immutable nested label/role/value/action description with local child-ID uniqueness checks. It is not a versioned canonical semantic tree service: no owner generation/revision cursor, navigation/action dispatch owner, stale-action revalidation pipeline or assistive provider lifecycle is implemented.
- `runtime/scene.py` carries an optional `SemanticNode` per scene/draw command. This is a local scene annotation, not a global semantic tree or privacy-filtered fan-out service.
- `runtime/theme_adapters.py::ThemeStateSemantics` maps a token to a label key, visual cues, severity and announce flag. It does not perform screen-reader delivery or accessibility navigation.
- `PolicyModule` grants/revokes registered capabilities and increments a policy generation. It does not classify content, track purpose-scoped consent, expire/revoke consent leases, redact content or authorize AI-context inclusion/submission.
- Static search of `runtime/` found no canonical `ConsentBroker`, `SemanticTree`, accessibility cursor owner, content-classification generation, redaction pipeline or AI-session enforcement implementation. The exact terms `consent`, `classification`, `redact`, `SemanticTree`, and `accessibility_cursor` occur only in unrelated scheduling/theme/local semantic descriptions or not at all.
- The accepted `docs/SPATIAL_ACCESSIBILITY_AND_PRIVACY_CONTRACT.md` remains SPECIFIED policy/semantic contract only; its own OPEN list explicitly retains the missing runtime providers and bridges.

**E0 ruling:** E1 may verify local semantic-node shape, accessible labels, theme state descriptions and upstream CPU-preview behavior. It may not claim semantic navigation, assistive conformance, privacy isolation, consent enforcement, redaction-before-fan-out, data erasure or AI submission safety. These remain explicit blockers for the corresponding later owner packages.

## 3. Rollback, freshness and resource-bound acceptance mapping

| Acceptance criterion | Evidence seam | E0 assessment |
|---|---|---|
| Model/runtime parity | Pure reducers + WindowManager service/replay | Executable selected evidence exists; E1 can accept bounded in-process parity only |
| Owner/generation/policy freshness | Policy, Workspace, DisplayMapping, Focus, Shell and App lifecycle owner tests | Executable per-owner fencing and D3H1 propagation evidence exists; no cross-owner atomic snapshot |
| Replay/reset/backpressure | Bounded receipts, high-water marks, lifecycle GAP/STALE, queue limits | Executable in-memory evidence exists; no durable replay/restart recovery |
| Resource bounds | Workspace/DisplayMapping/Focus/Shell/Supervisor caps; Presentation queues/assets; ResourceBudget synthetic capacity | Executable bounds exist in software; no host scheduler or real quota enforcement |
| Owner-local rollback | Reducer/service tests preserve canonical snapshots on rejected candidate; Shell atomic candidate promotion | Executable within each owner |
| Cross-owner failure | D3H1 injected downstream propagation failure and retry from authoritative upstream snapshot | Executable orchestration recovery; no global rollback/atomicity |
| Privacy freshness | Capability policy generation/revocation only | **Partial** — no content classification/consent/redaction runtime |
| Accessibility semantics | `SemanticNode`, ThemeStateSemantics, local scene annotations | **Partial** — no canonical tree/navigation/assistive bridge |
| Presentation readiness | PresentationSupervisor submit/pending/LKG/fallback | **Software-only** — no compositor/pixels/physical visibility |

## 4. W4.11-E1 exact allowlist

E1 is authorized for **explicit test execution and acceptance documentation only**. No runtime implementation, shared contract or test source modification is authorized in E1.

**Exact test files:**

- `tests/test_supervisor_lifecycle_export.py`
- `tests/test_app_lifecycle_adapter.py`
- `tests/test_supervisor.py`
- `tests/test_spatial_contracts.py`
- `tests/test_window_manager_model.py`
- `tests/test_window_manager_runtime.py`
- `tests/test_window_manager_replay.py`
- `tests/test_workspace_service.py`
- `tests/test_display_mapping.py`
- `tests/test_policy_capability.py`
- `tests/test_focus_policy.py`
- `tests/test_shell_composition.py`
- `tests/test_presentation_supervisor.py`
- `tests/test_spatial_integration_harness.py`
- `tests/test_resource_priority.py`
- `tests/test_resource_budget.py`
- `tests/test_resource_decision.py`
- `tests/test_presentation_asset_pipeline.py`
- `tests/test_presentation.py`
- `tests/test_theme.py`
- `tests/test_theme_adapters.py`
- `tests/test_theme_preview.py`

The exact command is:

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

AST inventory found **517 top-level test functions** across the 22 frozen files: 387 in the 14-file D3H1 regression set and 130 in the eight additional resource/presentation/theme files. The D3H1 pytest run collected 425 cases after parameter expansion; E1 must report its own actual collected/passed count rather than infer it from AST function totals. No `pytest`, directory discovery, `-k` filtering or temporary filesystem fixtures are allowed outside this exact list.

**Documentation tracking files only:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`, `plans/MAINSPACE_WINDOW_MANAGER_PLAN.md`, `PROJECT_STATUS.md`, `docs/README.md`, `records/README.md`, and new `records/W4_11_E1_INTEGRATED_SOFTWARE_ACCEPTANCE_2026-12-07.md`.

**Forbidden in E1:** any runtime/shared-contract changes; any modifications to existing test modules; any other test files; filesystem/device/process/IPC/network/VM/kernel/hardware access; privacy/consent or accessibility runtime claims; compositor/pixel/physical display claims.

## 5. E1 acceptance gates

1. Run exactly the frozen 22-file command and record exact count/time; fail if any selected test fails.
2. Preserve separate maturity labels: model-tested, owner-tested, integration-tested (bounded in-process), upstream component-tested and specified-only.
3. Report resource caps as software bounds, not OS-enforced quotas.
4. Report privacy freshness only at the capability-policy generation layer; do not infer consent/classification/redaction.
5. Report accessibility only at local semantic value/theme adapter level; do not infer a semantic tree/navigation/screen-reader service.
6. Report rollback as owner-local or explicit harness reconciliation; no global transaction rollback.
7. Run `git diff --check`, Markdown link audit and exact changed-file allowlist audit. No commit/push.

## 6. Retained blockers

- Runtime semantic tree provider, accessibility cursor/navigation owner, assistive output bridge and action revalidation: W4.12.
- Content classification, consent broker/lease, revocation, redaction-before-fan-out and AI-session submission enforcement: separate privacy runtime owner; remains unimplemented and must be scheduled explicitly.
- InputRouter/device/IME: W4.13.
- Durable replay, cross-process generations, persistence and cross-owner atomicity: later architecture/runtime gates.
- Compositor/GPU/DRM/KMS/physical display/hardware: W4.15+ separate authorization.
- Workspace close/delete: D3B2 remains deferred until membership-drain contract.

## 7. E0 verification and decision

- Read-only inspection of W4.11 plan, W4.10a test model/privacy contract, D3A–D3H owner architecture/acceptance records, current runtime source and exact candidate test files.
- AST inventory of the eight additional E1 test files: 130 top-level tests; no detected forbidden fixtures/calls described above.
- No runtime or test source changes; no pytest or py_compile run in E0.
- `git diff --check` and Markdown link audit are required for E0 acceptance.

**Decision:** E0 ACCEPTED. E1 is unblocked only for the exact 22-file explicit regression command and documentation record. W4.11 may be accepted at bounded software-reference maturity only; the broader Spatial Desktop remains incomplete until privacy/accessibility runtime owners and later platform gates are separately accepted.
