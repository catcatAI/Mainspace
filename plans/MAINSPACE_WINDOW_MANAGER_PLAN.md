# Mainspace Window Manager — 專項計畫

**Work package:** W4.11
**Status:** W4.11-A ACCEPTED; W4.11-B G1 pure in-memory model ACCEPTED (57 tests); W4.11-C G2 fake-owner replay ACCEPTED (27 tests); W4.11-D0 runtime scope/schema gate ACCEPTED; W4.11-D1 request/capability schema hardening ACCEPTED (71 model tests); W4.11-D2A exact runtime scope review ACCEPTED; W4.11-D2B bounded runtime façade ACCEPTED (29 tests); W4.11-D2C owner integration readiness review ACCEPTED; W4.11-D3A0 shared spatial contract extraction scope review ACCEPTED; W4.11-D3A1 shared spatial contract extraction ACCEPTED (12 tests); W4.11-D3B0 Workspace service owner scope review ACCEPTED; W4.11-D3B1 Workspace service pure owner ACCEPTED (36 tests); W4.11-D3C0 DisplayMapping provider scope review ACCEPTED; W4.11-D3C1 DisplayMapping provider pure software owner ACCEPTED (53 tests); W4.11-D3D0 Capability Policy owner scope review ACCEPTED; W4.11-D3D1 Capability Policy adapter/rules ACCEPTED (30 tests); W4.11-D3E0 FocusPolicy owner scope review ACCEPTED (shared target gap found); W4.11-D3E0A FocusTarget/FocusScope shared contract scope review ACCEPTED; W4.11-D3E0B FocusTarget/FocusScope shared contract extension ACCEPTED (29 spatial tests); W4.11-D3E1 FocusPolicy pure software owner ACCEPTED (29 tests); W4.11-D3F0 Shell Composition Coordinator scope review ACCEPTED (static); W4.11-D3F0A ShellComposition transaction contract scope review ACCEPTED; W4.11-D3F0B neutral shared contract extension ACCEPTED (51 spatial tests); W4.11-D3F1 Shell Composition Coordinator pure software owner ACCEPTED (30 focused tests; 229 expanded owner regression); W4.11-D3G0 App lifecycle adapter scope review ACCEPTED; W4.11-D3G1 App lifecycle owner export and WindowManager adapter ACCEPTED (381 regression tests); W4.11-D3H0 cross-owner integration scope review ACCEPTED (static only); W4.11-D3H1 bounded integration replay ACCEPTED (16 focused; 425 selected regression); W4.11-E0 integrated acceptance readiness review ACCEPTED; W4.11-E1 bounded software integrated acceptance ACCEPTED (579 explicit tests passed)
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`
**Prerequisites:** W4.10a A1/B/C/D/E/F/G/H/I semantic contracts and accepted integrated gate
**Safety:** A-grade daily-host protection remains absolute; no device/kernel/VM/Guest/hardware work in this plan.


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-UX-002；R-UX-004；R-UX-005；R-UX-006；R-GOV-001**。
- **階段對應：** W4.11-A–E：Workspace/Spatial Start、input/focus、accessibility/privacy 各切片依對應參考；不可從 hit-test 順序推導 compositor visual order。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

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

### W4.11-D3B1 — Workspace service pure software owner (ACCEPTED)

Implemented runtime/workspace_service.py and tests/test_workspace_service.py within the D3B0 allowlist. The service owns WorkspaceRef catalog, labels, ordering and active selection; it consumes injected tri-state capability decisions, publishes immutable snapshots and revision-fenced selection acknowledgements, and uses bounded idempotency receipts/requester high-water cursors. Workspace suite 36 passed; combined spatial + G1/G2/D2B + Workspace regression 175 passed. Evidence: docs/WORKSPACE_SERVICE_ARCHITECTURE.md and records/W4_11_D3B1_WORKSPACE_SERVICE_ACCEPTANCE_2026-12-06.md.

Workspace close/delete remains deferred until a separate two-phase WindowManager membership-drain contract is accepted. No filesystem, persistence, display probe, App lifecycle or hardware operations.

### W4.11-D3B2 — Workspace close/delete membership-drain contract (BLOCKED)

Deferred until WindowManager can publish an exact generation/revision-fenced membership snapshot and accept a two-phase close intent/drain/finalize protocol. A caller-supplied empty boolean is never sufficient. This follow-up must receive its own source/test scope review; it is not part of D3B1.

### W4.11-D3C0 — DisplayMapping provider owner scope review (ACCEPTED)

Static source review found no canonical logical DisplayMapping provider. The exact owner boundary, shared type reuse, generation/invalidation semantics, trusted input, bounded model, D3C1 source/test allowlist and hardware exclusions are frozen in docs/DISPLAY_MAPPING_PROVIDER_SCOPE.md; acceptance: records/W4_11_D3C0_DISPLAY_MAPPING_PROVIDER_SCOPE_ACCEPTANCE_2026-12-06.md.

### W4.11-D3C1 — DisplayMapping provider pure software owner (ACCEPTED)

Implemented runtime/display_mapping.py and tests/test_display_mapping.py within the D3C0 allowlist. The provider reuses shared DisplayMappingRef/LogicalRect; publishes immutable logical viewport/safe-area snapshots; stores rational scale, rotation and source identity/revision; and implements bounded publish/invalidate, per-display generation, provider revision, canonical payload fingerprints, trusted-source fencing, source-revision monotonicity, request replay cursors and idempotency receipts. Provider suite 53 passed; combined DisplayMapping + spatial + G1/G2/D2B explicit regression 192 passed. Evidence: docs/DISPLAY_MAPPING_PROVIDER_ARCHITECTURE.md and records/W4_11_D3C1_DISPLAY_MAPPING_PROVIDER_ACCEPTANCE_2026-12-06.md.

No physical pixel/DPI/EDID, display probe, X11/XWD, subprocess, compositor, persistence, IPC or hardware operation.

### W4.11-D3D0 — Capability Policy owner scope review (ACCEPTED)

Static review confirmed PolicyModule is the only existing policy authority, but it lacks typed capability grants, owner/policy generation and consumer decision adapters. The accepted design preserves PolicyModule as sole authority, adds exact in-memory grants/denials and generation fencing, and introduces a narrow typed adapter for WindowManager/Workspace. Exact contract and D3D1 allowlist: docs/CAPABILITY_POLICY_OWNER_SCOPE.md; acceptance: records/W4_11_D3D0_CAPABILITY_POLICY_SCOPE_ACCEPTANCE_2026-12-06.md.

### W4.11-D3D1 — Capability Policy adapter/rules (ACCEPTED)

Extended runtime/policy.py with immutable exact capability grants/denials, a 1,024-entry bound, registered PO_WINDOW_*/PO_WORKSPACE_* point registry, monotonic policy generation and additive PolicyReply owner/generation/decision identity metadata while preserving its original four positional fields. Added runtime/policy_capability.py to convert typed WindowManager/Workspace requests into the exact existing consumer decision types. Only exact grant matches ALLOW/DENY; unknown/missing/malformed requests DEFER; ALLOW_ONCE fails closed. Policy suite 30 tests; selected existing pure PolicyModule compatibility 3 tests; combined Workspace + DisplayMapping + Spatial + G1/G2/D2B + Policy regression 261 passed. Evidence: docs/CAPABILITY_POLICY_OWNER_ARCHITECTURE.md and records/W4_11_D3D1_CAPABILITY_POLICY_ACCEPTANCE_2026-12-06.md.

No consumer schema/reducer changes, path-backed policy tests, persistent grants, IPC, filesystem, process, network or hardware work.

### W4.11-D3E0 — FocusPolicy owner scope review (ACCEPTED — IMPLEMENTATION BLOCKED)

Static review confirmed no canonical FocusPolicy runtime. Existing shared FocusRequest/FocusOutcome target only WindowRef, while accepted focus semantics require OS Shell targets such as SystemTray and the OS safe anchor. Focus restoration token and modal FocusScope also lack typed shared values. Exact findings and follow-up sequence: docs/FOCUS_POLICY_OWNER_SCOPE.md; acceptance: records/W4_11_D3E0_FOCUS_POLICY_SCOPE_REVIEW_2026-12-06.md.

### W4.11-D3E0A — FocusTarget / FocusScope shared contract extension scope review (ACCEPTED)

Documentation-only review to freeze neutral FocusTargetKind/FocusTargetRef, FocusScopeSnapshot, generic FocusTransitionRequest/Outcome, FocusRestorationToken and backward-compatible WindowRef adapter semantics. No code changes.

### W4.11-D3E0B — FocusTarget / FocusScope shared contract extension (ACCEPTED)

Added neutral FocusTargetKind/FocusTargetRef (WINDOW and SHELL_SURFACE), FocusScopeKind/FocusScopeSnapshot, FocusTransitionIntent/Request/Outcome and FocusRestorationToken to runtime/spatial_contracts.py. Existing FocusRequest/FocusOutcome remain unchanged; Shell targets cannot be coerced into WindowRef. Shared spatial suite 29 passed; combined explicit regression 278 passed. Evidence: docs/SPATIAL_OWNER_CONTRACTS.md and records/W4_11_D3E0B_FOCUS_TARGET_CONTRACT_ACCEPTANCE_2026-12-06.md.

No FocusPolicy arbitration, Shell lifecycle, InputRouter, pointer capture, IME, Accessibility, IPC or hardware behavior.

### W4.11-D3E1 — FocusPolicy pure software owner (ACCEPTED)

Implemented runtime/focus_policy.py and tests/test_focus_policy.py. FocusPolicy consumes immutable WindowManagerState and trusted Shell FocusScopeSnapshot inputs; owns one global keyboard-focus target; validates exact WindowRef/Shell target eligibility; applies explicit/automatic/OS-preempt/restore semantics; fences requester/source/scope/owner generations; and publishes bounded idempotent FocusTransitionOutcome receipts. WindowRef-only compatibility projection is retained; Shell targets cannot become WindowRef. FocusPolicy suite **29 passed**. Evidence: docs/FOCUS_POLICY_ARCHITECTURE.md and records/W4_11_D3E1_FOCUS_POLICY_ACCEPTANCE_2026-12-07.md.

No InputRouter or DisplayBroker edits, Shell lifecycle/composition integration, pointer capture, IME, Accessibility, IPC, persistence or hardware behavior.

### W4.11-D3F0 — Shell Composition Coordinator scope review (ACCEPTED)

Static source review accepted the canonical Shell composition owner boundary. WindowProjection is only per-window immutable input; WindowProjectionAck lacks Shell generation, composition revision, transaction identity and mapping binding. SceneGraph is a draw-list planner; PresentationSupervisor owns per-App frame/LKG; neither is the Shell composition owner. Full findings and exact allowlists: docs/SHELL_COMPOSITION_COORDINATOR_SCOPE.md and records/W4_11_D3F0_SHELL_COMPOSITION_SCOPE_ACCEPTANCE_2026-12-07.md.

### W4.11-D3F0A — ShellComposition transaction contract scope review (ACCEPTED)

Accepted the additive shell-composition/1 neutral transaction contract and exact D3F0B allowlist. D3F1 must derive a complete deterministic per-display projection set from one immutable WindowManagerState plus one exact available DisplayMappingSnapshot; arbitrary partial WindowProjection tuples are not complete candidates. The transaction binds Shell owner generation/catalog/policy revisions, WindowManager owner generation/source revision/active Workspace, and DisplayMappingRef plus provider owner generation/revision. SHA-256 fingerprint, monotonic Shell transaction sequence, bounded replay, independent composition_revision and no-cross-owner-atomicity limits are frozen. Full scope: docs/SHELL_COMPOSITION_TRANSACTION_CONTRACT_SCOPE.md; acceptance: records/W4_11_D3F0A_SHELL_COMPOSITION_TRANSACTION_SCOPE_ACCEPTANCE_2026-12-07.md.

### W4.11-D3F0B — ShellComposition shared contract extension (ACCEPTED)

Added the versioned transaction/ack values to runtime/spatial_contracts.py, preserving spatial/1 and all legacy WindowProjection/WindowProjectionAck constructors/imports. The 51-test spatial contract suite, py_compile and diff check passed. Evidence: records/W4_11_D3F0B_SHELL_COMPOSITION_SHARED_CONTRACT_ACCEPTANCE_2026-12-07.md. No runtime coordinator, fingerprint computation, replay ledger or consumer adapter was added.

### W4.11-D3F1 — Shell Composition Coordinator pure software owner (ACCEPTED)

Added runtime/shell_composition.py, tests/test_shell_composition.py and docs/SHELL_COMPOSITION_ARCHITECTURE.md. The owner derives complete per-display projections from immutable WindowManagerState plus exact DisplayMappingSnapshot, validates the D3F0B transaction envelope, computes canonical SHA-256 fingerprints, applies bounded replay/freshness fencing and atomically promotes immutable in-memory state. FocusScopeSnapshot is published from the accepted Shell policy/catalog adapter; FocusPolicy remains the sole keyboard-focus owner. **30 focused tests; 229 expanded owner regression tests passed.** No actual OS-surface geometry, WindowManager consumer adapter, PresentationSupervisor, InputRouter, Accessibility or hardware integration. Evidence: records/W4_11_D3F1_SHELL_COMPOSITION_ACCEPTANCE_2026-12-07.md.

### W4.11-D3G0 — App lifecycle adapter scope review (ACCEPTED)

Static source review accepted. GraphApplicationSupervisor.snapshot() is diagnostic and reads runtime node data plus process-global RSS; Supervisor has no lifecycle-only immutable snapshot, event cursor, source revision or owner generation. D3G1 must add a bounded lifecycle-only public export and a separate pure-software adapter. Exact AppInstanceRef identity, owner-generation fencing, revisioned bounded event journal, GAP/RESET/BACKPRESSURE, state mapping, authority boundary and D3G1 allowlist are frozen in docs/APP_LIFECYCLE_WINDOW_ADAPTER_SCOPE.md. No runtime/test changes and no tests run in D3G0.

### W4.11-D3G1 — App lifecycle owner export and WindowManager adapter (ACCEPTED)

Delivered lifecycle-only immutable Supervisor records/snapshots/events/cursors, owner-generation and monotonic source-revision fencing, 256-event journal, 256-record hard retention bound, explicit GAP/STALE/backpressure and a separate read-only AppLifecycleAdapter. Exact AppInstanceRef mapping, replay/reset and lifecycle close ordering are tested. **381 selected owner regression tests passed.** Evidence: docs/APP_LIFECYCLE_WINDOW_ADAPTER_ARCHITECTURE.md and records/W4_11_D3G1_APP_LIFECYCLE_ADAPTER_ACCEPTANCE_2026-12-07.md. No WindowManager direct mutation, App process authority, runtime inspection, persistence or platform integration.

### W4.11-D3H0 — Cross-owner integration scope/readiness review (ACCEPTED; static only)

Inventoried Workspace, DisplayMapping, Capability Policy, WindowManager, FocusPolicy, Shell Composition, App lifecycle and Presentation owner boundaries. Froze independent owner/generation/revision domains, immutable snapshot/event freshness, explicit caller sequencing, no nested owner locks, no cross-owner atomicity, owner-local rollback, GAP/RESET/backpressure, policy revocation propagation, modal focus and separate Presentation readiness. Confirmed privacy/consent and semantic accessibility remain specified but lack an end-to-end runtime owner in this slice. Exact D3H1 allowlist and 12-part acceptance matrix: `docs/CROSS_OWNER_INTEGRATION_SCOPE.md`; evidence: `records/W4_11_D3H0_CROSS_OWNER_INTEGRATION_SCOPE_ACCEPTANCE_2026-12-07.md`. No runtime/tests changes and no tests run.

### W4.11-D3H1 — Cross-owner integration replay (ACCEPTED; bounded in-memory only)

Implemented `runtime/spatial_integration_harness.py` and `tests/test_spatial_integration_harness.py` over actual canonical owners, without modifying owner implementations/shared contracts or existing owner tests. **16 focused integration tests; 425 selected owner/integration regression tests passed.** Verified policy revocation propagation and partial retry, Workspace mutation propagation, DisplayMapping publish/invalidate and stale geometry fencing, lifecycle GAP/reset/STOPPED propagation, full-state Shell composition/replay, FocusPolicy modal preemption, Presentation handoff identity/mapping binding, and downstream failure reconciliation. No global transaction coordinator or privacy/semantic/input/hardware claim. Architecture: `docs/SPATIAL_CROSS_OWNER_INTEGRATION_ARCHITECTURE.md`; acceptance: `records/W4_11_D3H1_CROSS_OWNER_INTEGRATION_ACCEPTANCE_2026-12-07.md`.


### W4.11-E0 — Integrated acceptance readiness and residual-gap review (ACCEPTED; static/test inventory only)

Reconciled W4.11-A through D3H1 against model/runtime parity, resource bounds, generation/policy freshness, lifecycle/replay/reset, privacy freshness, accessibility semantics and rollback. Inventory: `docs/WINDOW_MANAGER_INTEGRATED_ACCEPTANCE_READINESS.md`; acceptance: `records/W4_11_E0_INTEGRATED_ACCEPTANCE_READINESS_2026-12-07.md`. E0 is static-only; no owner/runtime/test changes or pytest execution. Confirmed privacy/consent and semantic accessibility lack canonical runtime owners; these cannot be claimed by E1. Froze exact 22-file E1 regression allowlist, AST count 517 top-level test functions (actual pytest collection may be higher due parametrization).

### W4.11-E1 — Bounded software integrated acceptance (ACCEPTED; explicit tests only)

Executed the exact 22-file regression command frozen by E0: **579 passed in 1.40s**. No runtime or existing test-source changes. Accepted only bounded software owner/model/integration evidence; privacy/consent runtime, semantic accessibility conformance, InputRouter, durable recovery, cross-owner atomicity and physical presentation remain explicitly unaccepted. Evidence: `records/W4_11_E1_INTEGRATED_SOFTWARE_ACCEPTANCE_2026-12-07.md`.

E1 is a bounded software evidence signoff, not a complete privacy/accessibility acceptance. Platform/backend testing is a separate future authorization gate.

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

W4.11-A may start because W4.10a's integrated semantic gate is accepted. W4.11-B cannot start until the WindowManager contract is accepted. W4.11-D2B is accepted only within D2A exact scope; D2C owner readiness review is ACCEPTED. D3A0–D3F1 prerequisite owner scopes and pure-software owners are now accepted as listed above; W4.11-E1 is ACCEPTED at bounded software maturity; handoff is W4.12-A0 Accessibility semantic owner and privacy-runtime boundary scope review. D3B2 close/delete remains deferred; D3G1 App lifecycle owner is accepted; D3H0 is accepted; D3H1 is ACCEPTED; W4.11-E0 is ACCEPTED; W4.11-E1 is ACCEPTED; W4.12-A0 is the next owner-boundary review. W4.15+ platform/backend work remains separately gated.

**Handoff:** W4.12-A4.0/A4.1 are ACCEPTED; W4.12-A5.0 — semantic action/target-owner revalidation scope review.
