# WindowManager External Owner Integration Readiness — W4.11-D2C

**Work package:** W4.11-D2C  
**Maturity:** STATIC SOURCE AUDIT / INTEGRATION GAP REVIEW  
**Decision:** D2B runtime remains software-only; end-to-end owner integration is BLOCKED  
**Next:** W4.11-D3A0 — shared spatial owner-contract extraction scope review

## 1. Readiness decision

The D2B `WindowManagerService` is a valid bounded in-process state façade, but the real external owner graph is not ready for end-to-end integration. Fake-owner G2 replay is not evidence that corresponding runtime services exist.

No direct wiring to legacy `InputRouter`, `DisplayBroker`, `PresentationSupervisor`, `GraphApplicationSupervisor` or `PolicyModule` is authorized by this review.

## 2. Owner readiness matrix

| Canonical owner | Current evidence | Readiness | Required integration work |
|---|---|---|---|
| WindowManager | `runtime/window_manager_model.py`, `runtime/window_manager.py`; G1/D1/D2B accepted pure/in-process suites | IMPLEMENTED / MODEL-TESTED | Keep single owner; no external service ownership creep |
| AppDefinition Registry | `runtime/graph/registry.py`, catalog/resolver and CAS-backed graph records | IMPLEMENTED (Graph domain) | Define a narrow immutable AppDefinitionRef handoff; no path/CAS work in WindowManager |
| App runtime / GraphApplicationSupervisor | `runtime/graph/application_supervisor.py`; in-process App lifecycle owner | PARTIAL FOR WM | Add a narrow generation-bound per-instance snapshot/event API. Do not use broad `snapshot()` as it reads `/proc/self/status` RSS; WindowManager must not start/stop Apps |
| Workspace service | `Graph NodeKind.WORKSPACE` and presentation `WindowSpec.workspace_id` exist as data vocabulary only; no canonical Workspace service/catalog/active-selection runtime found | MISSING | Implement one Workspace owner for WorkspaceRef catalog, lifecycle/order and active selection; filesystem/L5 “workspace” is unrelated and must not be reused |
| DisplayMapping provider | `DisplayMappingRef` exists in the WindowManager model; no canonical mapping owner/provider found | MISSING | Implement logical mapping snapshots, generation and safe-inset data. No host display probing or hardware access |
| Capability Policy | `runtime/policy.py` generic PolicyModule and `PolicyReply`/decision sink | PARTIAL FOR WM | Add explicit `PO_WINDOW_*` policy rules and typed grant adapter. Unknown `PO_*` currently DEFER; keep fail-closed. Policy owner, not WindowManager, owns decision evidence/logging |
| FocusPolicy | No dedicated runtime owner found | MISSING | Implement separate focus arbiter with independent generation and modal/preemption semantics; must not inherit duplicated legacy focus fields |
| Input normalization | `runtime/inputrouting.py::InputRouter` has mutable focus and pointer-grab state | PARTIAL / LEGACY | W4.13 must route normalized input and pointer capture without becoming a second keyboard-focus authority |
| Display surface broker | `runtime/display.py::DisplayBroker` has mutable focus, Surface/frame queues and software composition | LEGACY / NOT DISPLAY MAPPING | Do not use as DisplayMapping owner or FocusPolicy. No physical display proof |
| Shell Composition Coordinator | No dedicated WindowProjection-to-Shell scene owner found; `PresentationSupervisor.SystemShellSurface` is only a system status/recovery surface | MISSING | Implement separate Shell composition owner that accepts WindowProjection and resolves z-order/modal/clip/semantic projections |
| PresentationSupervisor | `runtime/presentation_supervisor.py` accepts per-App SceneFrame submissions with explicit `now`, LKG and fallback state | IMPLEMENTED (App-frame software model) | Shell owns WindowRef-to-scene translation; do not call `submit_frame` directly from WindowManager or infer physical visibility |
| SystemRail / SystemTray | Defined in Spatial contracts only; no corresponding runtime surfaces found | SPECIFIED ONLY | Implement later as OS-owned surfaces; do not let App/WindowManager own their lifecycle or z-order |

## 3. Shared-contract dependency

Several cross-owner identity/value types currently live in `runtime/window_manager_model.py`: `WorkspaceRef`, `DisplayMappingRef`, `CapabilityId`, `FocusOutcome` and `PresentationOutcome`. D2B's `WindowProjection` lives in `runtime/window_manager.py`; G2's `ShellProjection` is a fake-owner test value.

Before multiple real owner services import these values, extract the shared spatial identity and owner-event contracts into a neutral module (proposed `runtime/spatial_contracts.py`) with stable versioning. This is a separate D3A scope; do not perform the extraction opportunistically during a Workspace/Display/Focus implementation.

`Graph NodeKind.WORKSPACE` and `WindowSpec.workspace_id` do not provide the lifecycle/order/selection owner. L5 filesystem workspace helpers are a different security boundary and must not be adapted into desktop Workspace state.

## 4. Dependency and implementation order

1. **D3A — Shared spatial owner-contract extraction:** neutral identity/request/projection value types, import direction and version policy. Pure software; exact scope review required because it changes the currently frozen model imports.
2. **D3B — Workspace service owner:** WorkspaceRef catalog, create/close/order/select, immutable snapshots and selection acknowledgements. WindowManager retains only window-to-workspace membership.
3. **D3C — DisplayMapping provider:** logical mapping generation, coordinate spaces and safe insets; no hardware probing. Real display backend remains W4.15 and separately gated.
4. **D3D — Capability Policy adapter:** explicit `PO_WINDOW_*` rules, typed CapabilityDecision creation and bounded/in-memory test evidence; no default allow.
5. **D3E — FocusPolicy/Input integration:** W4.13 normalized events feed one FocusPolicy owner; InputRouter/DisplayBroker legacy focus fields are retired or reduced to projections under a separate scope.
6. **D3F — Shell Composition owner:** WindowProjection acceptance, z-order/modal/clip/semantic projection and independent handoff to PresentationSupervisor.
7. **D3G — App lifecycle adapter:** narrow GraphApplicationSupervisor instance generation/state events, no broad `/proc` snapshot in the WindowManager path.
8. **D3H — Cross-owner integration replay:** actual owner implementations behind explicit adapters; deterministic ordering, rollback, generation fencing and fault matrix before any end-to-end claim.

Items 2–7 may be developed in parallel only after D3A establishes neutral contracts. Dependencies must be reflected in the unique master plan; no parallel private mini-roadmaps.

## 5. Integration acceptance requirements

- Every mutable state has exactly one canonical owner; WindowManager stores immutable projections only.
- Owner ID and generation are validated at every request/ack boundary.
- Capability Policy, FocusPolicy, Workspace, DisplayMapping, Shell and Presentation are distinct owners.
- Workspace selection acknowledgement precedes activation retry; FocusPolicy outcome and Shell/Presentation acknowledgements are separate and source-revision-fenced.
- No use of InputRouter._focus or DisplayBroker._focus as authoritative focus.
- No WindowManager-to-PolicyModule direct logging or WindowManager-to-PresentationSupervisor direct frame submission.
- App runtime lookup uses narrow instance events; no `/proc`/host telemetry.
- No physical display, GPU, device, kernel, VM/Guest or hardware tests on the daily host.

## 6. Scope and safety

D2C is documentation/static-source review only. No runtime service, owner adapter, policy rule, graph registry, input/display/presentation module or test file was changed or executed. D3A must receive its own exact source/test allowlist before code changes.
