# Mainspace Window Manager — 專項計畫

**Work package:** W4.11
**Status:** W4.11-A ACCEPTED; W4.11-B G1 pure in-memory model ACCEPTED (57 tests); W4.11-C G2 fake-owner replay ACCEPTED (27 tests); W4.11-D0 runtime scope/schema gate ACCEPTED; W4.11-D1 request/capability schema hardening ACCEPTED (71 model tests); W4.11-D2A exact runtime scope review ACCEPTED; W4.11-D2B bounded runtime façade ACCEPTED (29 tests); W4.11-D2C owner integration readiness review ACCEPTED; W4.11-D3A0 shared spatial contract extraction scope review ACCEPTED; W4.11-D3A1 shared spatial contract extraction ACCEPTED (12 tests); W4.11-D3B0 Workspace service owner scope review ACCEPTED; W4.11-D3B1 Workspace service pure owner NEXT
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`
**Prerequisites:** W4.10a A1/B/C/D/E/F/G/H/I semantic contracts and accepted integrated gate
**Safety:** A-grade daily-host protection remains absolute; no device/kernel/VM/Guest/hardware work in this plan.

## 1. Goal

Define and then implement one canonical WindowManager authority for window identity, geometry, visibility/lifecycle, window-to-workspace membership, activation requests and state restoration. Workspace service retains workspace identity/lifecycle/order/active selection. It must integrate with the accepted Spatial Desktop contracts without taking over Shell composition, source-service records, global input normalization, keyboard-focus policy, accessibility navigation or Presentation frame/LKG ownership.

WindowManager is not the application runtime, process supervisor, executable registry, compositor, input device backend or hardware resource arbiter. It owns window/workspace lifecycle state and validated transitions; it consumes other owners' immutable snapshots and submits explicit requests to their canonical owners.

## 2. Canonical owner boundaries

| Domain | Canonical owner | WindowManager relationship |
|---|---|---|
| App window identity, geometry, visibility, lifecycle and workspace membership | WindowManager | Owns canonical window state and transitions; does not own Workspace identity |
| Workspace identity/lifecycle/order/active selection | Workspace service | Consumes immutable WorkspaceRef; owns only window membership association |
| App definition/catalog identity | ApplicationRegistry / Graph Registry | Consumes immutable AppDefinitionRef; no duplicate catalog |
| Actual keyboard focus | OS Input/Focus Policy | Sends validated focus requests; never becomes second focus authority |
| Normalized pointer/keyboard/touch events and pointer capture | OS InputRouter / W4.13 | Consumes routed semantic requests; no physical-device ownership |
| Shell composition and surface placement | OS Shell Composition Coordinator | Publishes immutable window projection inputs; no Shell composition takeover |
| DisplayMapping and safe insets | OS display capability provider | Uses logical geometry and mapping generation; no hardware probing |
| Semantic tree and accessibility cursor | Accessibility subsystem / W4.12 | Publishes stable window semantics; target owner revalidates actions |
| Scene/frame/LKG continuity | PresentationSupervisor | Supplies window scene candidates; no canonical window lifecycle ownership |
| Global resource admission | Existing Resource Priority / Decision services | Submits bounded class/demand; cannot reserve or alter priority |

## 3. Planned work slices

### W4.11-A — WindowManager canonical contract (ACCEPTED)

Documentation/design only. The accepted contract now defines:

- Stable `WindowRef`/`WindowSnapshotRef`, `AppDefinitionRef`, `AppInstanceRef`, `WorkspaceRef`, `DisplayMappingRef`, `RequestRef` and declarative `RestoreRef` identities.
- Orthogonal WindowManager lifecycle (`preparing/ready/closing/closed/failed`), presentation visibility (`visible/hidden/minimized`), App runtime state, workspace selection and keyboard focus.
- Logical geometry tied to exact DisplayMapping generations; no physical pixel/DPI assumptions.
- Typed semantic request families for create/activate/move/resize/visibility/minimize/restore/close/query, with idempotency, capability freshness, cancellation and owner acknowledgement.
- FocusPolicy integration: WindowManager emits focus requests but cannot commit keyboard focus.
- Workspace service ownership of workspace identity/order/active selection; WindowManager owns window records and membership association only.
- Shell z-order/modal exclusion, App runtime separation, state restoration, privacy freshness, failure isolation and bounded resource behavior.
- Explicit legacy migration ledger for `InputRouter._focus`, `DisplayBroker._focus`, App runtime supervisor and descriptive Graph WINDOW/WORKSPACE node kinds.
Delivered: `docs/WINDOW_MANAGER_ARCHITECTURE_CONTRACT.md`, 15 invariants, 20 deterministic scenarios, legacy owner-conflict ledger and `records/W4_11_A_WINDOW_MANAGER_CONTRACT_ACCEPTANCE_2026-12-06.md`. Acceptance maturity: SPECIFIED only.

### W4.11-B — Pure in-memory reference state model (ACCEPTED)

Delivered `runtime/window_manager_model.py` and `tests/test_window_manager_model.py`. The model uses frozen dataclasses/tuples, pure owner-snapshot reducers, generation and policy fencing, idempotency receipts, explicit focus/workspace requests, logical geometry validation and bounded state. It performs no I/O, process management, display probing or hardware operations.

Exact selected command `python3 -m pytest -q tests/test_window_manager_model.py`: **57 passed in 0.09s** (55 test functions; one three-case parameterized geometry test). Full evidence and boundary: `records/W4_11_B_WINDOW_MANAGER_G1_MODEL_ACCEPTANCE_2026-12-06.md`. This is G1 MODEL-TESTED only; no G2, runtime or platform claim.

### W4.11-C — Mock-owner deterministic replay (ACCEPTED)

Delivered `runtime/window_manager_replay.py` and `tests/test_window_manager_replay.py`. Fake App runtime, Workspace, DisplayMapping, Capability Policy, FocusPolicy, Shell Composition and Presentation owners are distinct and validated against the canonical owner snapshot. Replay traces are deterministic and bounded. Owner validation precedes WindowManager commit; Workspace selection precedes FocusPolicy; focus and Presentation outcomes are separately revision-fenced; invalid owner snapshots stage/rollback without partial owner publication.

Exact selected command `python3 -m pytest -q tests/test_window_manager_replay.py`: **27 passed**. Combined G1+G2 explicit suite: **84 passed**. Selected `py_compile`, AST I/O-boundary audit and `git diff --check` pass. This is G2 fake-owner MODEL-TESTED evidence only; no real service integration or runtime claim.

### W4.11-D0 — Runtime scope, typed-schema and capability gate (ACCEPTED)

Documentation-only source boundary review. Existing PolicyModule/Graph NodeHandle are not Window capabilities; Workspace, DisplayMapping, FocusPolicy and Shell Composition runtime owners are not yet present; GraphApplicationSupervisor snapshot is not a narrow instance-state API; PresentationSupervisor is per-App frame/LKG, not WindowRef composition. Exact owner topology, capability IDs, required grant envelope, D runtime source allowlist and forbidden APIs are frozen in `docs/WINDOW_MANAGER_RUNTIME_RELEASE_GATE.md`. Runtime remains blocked.

### W4.11-D1 — Request/capability and owner-generation schema hardening (ACCEPTED)

Implemented `wm-model/2` RequestRef source/target owner generations, WindowManager owner generation, stable CapabilityId enum, tri-state CapabilityDecision, exact request/fingerprint/requester/subject/issuer binding, bounded RequestCursor high-water replay fencing, and independent capability/focus policy generations. Preparation complete/cancel are owner-origin events. Exact evidence: `records/W4_11_D1_WINDOW_MANAGER_REQUEST_CAPABILITY_SCHEMA_ACCEPTANCE_2026-12-06.md`; 71 model tests plus 27 G2 replay tests pass.

### W4.11-D2A — Exact bounded software-runtime scope review (ACCEPTED)

Documentation-only final pre-implementation review after D1. Exact allowlist, synchronous façade API, process-local RLock serialization, no-callback-under-lock rule, immutable owner snapshot handoff, failure semantics and forbidden APIs are frozen in `docs/WINDOW_MANAGER_D2_RUNTIME_SCOPE.md`. Runtime is now authorized only within this exact software-only scope.

### W4.11-D2B — Bounded software runtime implementation (ACCEPTED)

Implemented only `runtime/window_manager.py` and `tests/test_window_manager_runtime.py`. The façade owns one immutable WindowManagerState, serializes reducer commits with a process-local RLock, consumes caller-supplied capability/owner snapshots and returns typed requests/projections. Runtime suite 29 passed; combined G1/D1/G2/D2B explicit regression 127 passed. No external service instantiation, IPC, persistence, process launch, filesystem or hardware/backend calls. Evidence: `records/W4_11_D2B_WINDOW_MANAGER_RUNTIME_ACCEPTANCE_2026-12-06.md`.

### W4.11-D2C — External owner integration readiness and gap review (ACCEPTED)

Static source audit accepted. Workspace, DisplayMapping provider, FocusPolicy and Shell Composition runtime owners are missing; PolicyModule has no PO_WINDOW rules; GraphApplicationSupervisor lacks a narrow per-instance event API; PresentationSupervisor remains per-App frame/LKG. See `docs/WINDOW_MANAGER_OWNER_INTEGRATION_READINESS.md` and `records/W4_11_D2C_WINDOW_MANAGER_OWNER_READINESS_ACCEPTANCE_2026-12-06.md`.

### W4.11-D3A0 — Shared spatial owner-contract extraction scope review (ACCEPTED)

Exact pure-software source/test allowlist, type set, import direction, compatibility rules and regression matrix accepted in `docs/SPATIAL_OWNER_CONTRACT_EXTRACTION_SCOPE.md` and `records/W4_11_D3A0_SPATIAL_OWNER_CONTRACT_SCOPE_ACCEPTANCE_2026-12-06.md`.

### W4.11-D3A1 — Shared spatial owner-contract extraction (ACCEPTED)

Implemented `runtime/spatial_contracts.py` (`spatial/1`) and compatibility re-exports across WindowManager model/runtime/G2 replay. Twelve shared-contract tests; G1/D1 71, G2 27, D2B 29; combined explicit regression 139 passed. Canonical mutable owners remain separate. Evidence: `docs/SPATIAL_OWNER_CONTRACTS.md` and `records/W4_11_D3A1_SPATIAL_OWNER_CONTRACTS_ACCEPTANCE_2026-12-06.md`.

### W4.11-D3B0 — Workspace service owner scope review (ACCEPTED)

Exact pure-software owner scope accepted in `docs/WORKSPACE_SERVICE_SCOPE.md` and `records/W4_11_D3B0_WORKSPACE_SERVICE_SCOPE_ACCEPTANCE_2026-12-06.md`. Workspace service owns catalog/labels/order/active selection; WindowManager owns window membership. Close/delete is excluded until a two-phase membership-drain protocol exists.

### W4.11-D3B1 — Workspace service pure software owner (NEXT)

Implement only `runtime/workspace_service.py` and `tests/test_workspace_service.py` plus docs/plan/status/record/index. Use the shared `WorkspaceRef` from `runtime.spatial_contracts`; provide bounded capability-gated create/select/reorder, immutable snapshots and revision-fenced selection acknowledgements. No Workspace close/delete, filesystem/L5, persistence, display probing, App lifecycle or hardware operations.

### W4.11-D3B–D3G — Canonical owner prerequisites (BLOCKED)

Workspace service; logical DisplayMapping provider; Capability Policy adapter/rules; FocusPolicy + W4.13 normalized Input integration; Shell Composition Coordinator; and narrow GraphApplicationSupervisor lifecycle adapter. Each owner gets one canonical state authority and its own explicit contract/test gate. No direct hardware/backend integration.

### W4.11-D3H — Cross-owner integration replay (BLOCKED)

Only after D3B–D3G owner implementations are accepted. Use actual software owner adapters, not fake-only evidence, and verify rollback, generation fencing, privacy, focus/modal and presentation handoff. Platform/hardware remains separately gated.

### W4.11-E — Integration acceptance

Explicitly selected pure/in-memory test nodes only; verify model/runtime parity, resource bounds, privacy freshness, generation fencing, accessibility semantics and rollback. Platform/backend testing is a separate future authorization gate.

## 4. Cross-cutting non-negotiable invariants

1. One canonical WindowManager owner for mutable window/workspace lifecycle state.
2. Window visibility is not process liveness; minimize/suspend/terminate are distinct transitions.
3. WindowManager requests FocusPolicy; it does not own keyboard focus arbitration.
4. WindowManager does not own App catalog identity, executable/runtime authority, message/history records, notification state, attachment bytes or consent.
5. Render/hit/semantic geometry uses one DisplayMapping generation per committed composition.
6. OS critical/modal policy preempts incompatible App interaction and pointer capture; App windows cannot cover or impersonate OS surfaces.
7. Candidate state is prepared immutably and atomically committed by its canonical owner; stale/partial/cancelled candidates cannot replace active state.
8. Privacy/classification/consent freshness outranks visual LKG; recovery never rolls back a newer revocation.
9. App failure is isolated to its own window/projection; it cannot clear WorkspaceCanvas, SystemRail/Tray or other Apps.
10. Work and queues are bounded, cancellable and backpressured before unbounded admission.

## 5. Explicit non-goals

- Real process isolation, kernel namespaces, mount/Landlock/seccomp, device nodes, ioctl, firmware/driver, DMA/VFIO/PCIe passthrough.
- Real Guest/VM/KVM or hardware passthrough.
- GPU, DRM/KMS, compositor, physical display, monitor, audio or input hardware integration.
- Host CPU/RAM/IO reservation or real scheduler enforcement claims.
- Physical pixel/DPI/EDID discovery or probing the daily host.

## 6. Entry criteria and release boundaries

W4.11-A may start because W4.10a's integrated semantic gate is accepted. W4.11-B cannot start until the WindowManager contract is accepted. W4.11-D2B is accepted only within D2A exact scope; D2C owner readiness review is ACCEPTED. D3A0 shared spatial contract extraction scope review is NEXT; D3B–D3H owner integration remains blocked until canonical services and separate scope reviews exist. W4.15+ platform/backend work remains separately gated.

**Current NEXT:** W4.11-D3B1 — Workspace service pure in-memory owner.
