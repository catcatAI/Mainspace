# Mainspace Window Manager — Canonical Architecture & State Contract

**Work package:** W4.11-A  
**Version:** 0.1  
**Date:** 2026-12-06  
**Status:** ACCEPTED — semantic/contract specification only; runtime NOT IMPLEMENTED  
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`  
**Plan:** `plans/MAINSPACE_WINDOW_MANAGER_PLAN.md`  
**Prerequisites:** W4.10a integrated semantic gate ACCEPTED; canonical owner matrix and A1/B/C/E/F contracts

## 1. Purpose and boundary

WindowManager is the canonical OS service for **window identity, window state, window geometry, window-to-workspace membership and window lifecycle transitions**. It coordinates validated requests and publishes immutable window/workspace projections to OS Shell Composition Coordinator, PresentationSupervisor, Accessibility and Input/Focus Policy.

WindowManager is not:

- the application catalog, executable/runtime graph or process supervisor;
- the canonical owner of workspace identities or global keyboard focus;
- the Shell composition coordinator, compositor, frame scheduler or Presentation LKG owner;
- the input-device backend, pointer capture router or accessibility navigation owner;
- a resource arbiter, permission issuer, content resolver or persistence engine.

The contract freezes semantic state and authority boundaries. It does not choose concrete Python classes, IPC transport, numeric quotas, physical pixel geometry, display hardware behavior or production runtime implementation.

## 2. Canonical ownership and service relationships

| State domain | Canonical owner | WindowManager relationship |
|---|---|---|
| Window identity, lifecycle epoch, state revision, geometry, visibility and workspace membership | WindowManager | Sole mutable owner; publishes immutable snapshots |
| Workspace identity, name, ordering and workspace lifecycle | Workspace service | WindowManager references stable WorkspaceRef and owns only window membership/placement association |
| Application definition/version/catalog identity | ApplicationRegistry / Graph Registry | Consumes immutable AppDefinitionRef; never creates app identity from label/path |
| In-process application instance lifecycle | GraphApplicationSupervisor (current software reference) / future App Runtime Supervisor | Consumes AppInstanceRef and lifecycle events; requests start/stop only through this owner |
| Actual keyboard focus and restoration arbitration | OS Input/Focus Policy | Submits focus requests and consumes decisions; cannot commit focus itself |
| Physical/logical event normalization and pointer capture | OS InputRouter / W4.13 | Receives owner-validated semantic commands; no device/capture ownership |
| DisplayMapping generation and safe insets | OS display capability provider | Consumes mapping snapshots; never probes or infers physical dimensions |
| Shell surface composition and placement | OS Shell Composition Coordinator | Publishes window projections as composition inputs; no Shell ownership takeover |
| Semantic tree/navigation cursor | Accessibility subsystem / W4.12 | Publishes stable window semantics; target owner revalidates actions |
| Scene/frame leases and last-known-good presentation | PresentationSupervisor | Submits immutable scene candidates; does not own window lifecycle |
| Resource admission and protected budgets | Existing Resource Priority / Resource Decision services | Requests bounded service-class budget; cannot reserve or alter priority |
| Durable state bytes and snapshot storage | Existing storage/state services under their contracts | Requests bounded versioned persistence; no direct filesystem path ownership |

### 2.1 Window state is not application runtime state

WindowManager owns a window record. Application runtime lifecycle is a separate source-owned dimension. A window may exist while its App instance is starting, unavailable, failed or stopped; an App instance may remain running while its windows are hidden or minimized. No one-to-one mapping is assumed between App instance and window.

- One App instance may own zero, one or multiple windows, subject to owner policy.
- One window belongs to exactly one App instance generation at a time; reassignment is an explicit owner transaction, not a label-based rebind.
- Closing the last window does not implicitly terminate the App instance.
- Minimizing or hiding a window does not implicitly suspend the App instance.
- App instance termination does not authorize WindowManager to erase unrelated windows, Shell state or other Apps.

### 2.2 Workspace ownership split

Workspace service owns workspace identity, lifecycle, ordering and the active-workspace selection policy. WindowManager owns window records and their membership/placement association with a WorkspaceRef. The Shell owns Overview/WorkspaceNavigator presentation. Registry/Graph owns application definitions and dependency identity. No layer may duplicate another layer's catalog or canonical mutable state.

## 3. Stable identities and version envelope

All identities are opaque and owner-scoped. Human-readable title, application name, executable path, screen coordinate, array index or z-order position is never a substitute for identity.

| Semantic type | Required fields | Meaning |
|---|---|---|
| `WindowRef` | `window_id`, `owner_id`, `window_generation` | Identifies one WindowManager-owned window lifetime |
| `WindowSnapshotRef` | `WindowRef`, `state_revision` | Identifies one immutable committed state revision |
| `AppDefinitionRef` | `registry_owner`, `application_id`, `application_version`, `catalog_hash` | Pins an immutable application definition/version |
| `AppInstanceRef` | `runtime_owner`, `instance_id`, `instance_generation`, `application_id`, `application_version` | References one live or recently terminal App instance generation |
| `WorkspaceRef` | `workspace_owner`, `workspace_id`, `workspace_generation` | References one canonical workspace identity/lifetime |
| `DisplayMappingRef` | `display_id`, `mapping_generation` | References one published logical-to-output mapping |
| `RequestRef` | `request_id`, `source_owner`, `target_owner`, `contract_version`, `idempotency_key` | Supports authorization, deduplication and reconciliation |
| `RestoreRef` | `restore_key`, `owner_id`, `restore_schema_version`, `source_revision` | Persistent restoration hint; not a live WindowRef or capability |

Identity rules:

1. `window_id` is never reused for a different logical window. `window_generation` changes when the lifetime is replaced/recreated; `state_revision` advances for each committed immutable state revision.
2. A stale WindowRef is rejected even if a new window has the same title, App label or approximate geometry.
3. RestoreRef is a separate owner-scoped hint. Restoring creates or resolves a new live WindowRef after revalidating AppDefinitionRef/AppInstanceRef, WorkspaceRef, policy and current display mapping.
4. No serialized snapshot may contain live object pointers, Python handles, process IDs, kernel handles, capability tokens or arbitrary App payload.
5. Requests are idempotent by request/idempotency identity. A retry returns/reconciles the original outcome and cannot create duplicate windows or duplicate close effects.

## 4. Orthogonal window state model

Do not combine application runtime, window lifecycle, presentation visibility, workspace selection, keyboard focus and resource state into one enum.

### 4.1 Window lifecycle

| State | Meaning | Allowed next states |
|---|---|---|
| `preparing` | Owner has admitted a candidate; dependencies and initial geometry are being validated | `ready`, `failed`, `closing` |
| `ready` | Canonical WindowRecord exists and may be shown/hidden/minimized | `closing`, `failed` |
| `closing` | Explicit close transition is in progress; new ordinary mutations rejected | `closed`, `failed` |
| `closed` | Window lifetime ended; immutable terminal record may remain for bounded reconciliation | terminal |
| `failed` | Window record or required provider failed; no false active/visible claim | `preparing` only as a new generation, or `closing` |

`terminated` is not a WindowManager lifecycle state; it belongs to App runtime lifecycle. `suspended` is not a WindowManager lifecycle state; it belongs to the App runtime owner. `minimized` and `hidden` are presentation/placement states, not lifecycle termination.

### 4.2 Window presentation state

- `visible`: eligible for Shell composition subject to workspace/display/modal policy.
- `hidden`: intentionally not composed; retains geometry, workspace membership and restore route.
- `minimized`: not composed as ordinary content; retains a stable restore affordance/record and previous valid placement.

A visible window may be occluded by a higher eligible window; occlusion is derived presentation state, not a lifecycle transition. A window may be `ready` while hidden or minimized. A `closing`/`closed` window is not an activation target.

### 4.3 Active window and keyboard focus

WindowManager may publish a user-selected/raised `active_window_ref` as a window-navigation state. This is not keyboard focus. OS Input/Focus Policy alone decides the actual keyboard-focus target. A window activation request can yield separate outcomes:

- `window_state_result`: raised/visible/restored/denied/unavailable;
- `focus_result`: granted/denied/deferred/preempted/stale.

Do not report “focused” when only the window was raised, and do not roll back a valid window state solely because FocusPolicy denied focus.

### 4.4 Workspace state

WindowManager consumes a current WorkspaceRef and may own window membership in one or more workspace projections only if the Workspace service contract explicitly permits it. Baseline rule: each ordinary window has one primary workspace membership; multi-workspace/sticky windows require an explicit policy and cannot be inferred from pinning or always-on-top flags. Active workspace selection is owned by Workspace service; Shell renders the transition.

## 5. Geometry and placement contract

All window geometry is expressed in A1 logical coordinate spaces, never physical pixel/DPI values.

A committed `WindowGeometry` contains:

- `space_id` identifying WorkspaceLogicalSpace or DisplayLogicalSpace;
- logical `x`, `y`, `width`, `height` (all finite; width/height strictly positive);
- `display_id` and exact `mapping_generation` when resolved to a display;
- optional semantic anchor/placement intent and validated constraint profile;
- `geometry_revision` and source WindowRef generation.

Rules:

1. Bounds and transforms are resolved against one current DisplayMapping generation. Render, hit-test and semantic bounds must use the same generation as A1 §4.4.
2. No direct conversion from physical pixels, EDID, DPI or host display size occurs inside WindowManager. The display capability provider owns that mapping.
3. Geometry constraints are typed and bounded: minimum/maximum logical extents, aspect constraints if supported, and safe-area policy. Invalid or infeasible constraints reject the candidate; no silent negative, NaN, infinity or overflow geometry.
4. A move/resize is an immutable candidate. It does not mutate the active geometry until the owner validates policy, target WorkspaceRef, DisplayMappingRef and all affected projections.
5. Display mapping replacement invalidates old resolved output bounds. The logical window identity and workspace placement may be retained, but the geometry must be re-resolved against the new mapping before publication.
6. Display removal/hotplug is reported by the display capability provider. WindowManager may propose rehome to a valid remaining display/workspace anchor; it cannot invent a display or claim a physical output exists.
7. Numeric default sizes, minimum touch targets, breakpoint values, snapping distances, tiling ratios and multi-display placement preferences remain OPEN for fixture-based slices.

### 5.1 Layout and z-order domains

WindowManager may order ordinary App windows within its authorized workspace/window domain. It cannot set global OS surface z-order, cover SystemRail/SystemTray/SystemRecovery, register App content into trusted OS namespaces, or override OS modal scope. `always_on_top`, pinning, fullscreen or exclusive-display requests are policy-checked intents, never authority flags. Fullscreen intent does not imply direct scanout or exclusive hardware access.

Tiled, floating, maximized and fullscreen presentation modes require explicit versioned layout policy. The semantic distinction between these modes may be represented now; exact numeric layout algorithms and backend behavior remain OPEN until their own contract/fixture acceptance.

## 6. Request and transition protocol

Every mutating operation is a typed request to WindowManager. A request carries the applicable `RequestRef`, target `WindowRef`/`WorkspaceRef`/`AppInstanceRef`, immutable payload, capability context reference, source revision and bounded deadline/budget.

Minimum request families:

- `window.create` — request a new window for a validated AppInstanceRef and WorkspaceRef;
- `window.activate` — request visible/raised state; focus is a separate FocusPolicy request;
- `window.move` / `window.resize` — request geometry candidate update;
- `window.hide` / `window.show` / `window.minimize` / `window.restore` — change presentation state;
- `window.assign_workspace` — change primary workspace membership through validated transaction;
- `window.close` — request close of this window lifetime only;
- `window.query` / `window.snapshot` — read immutable owner snapshot;
- `workspace.enumerate` / `workspace.select` — delegated to Workspace service; WindowManager only consumes the selected WorkspaceRef and returns window projection.

Commit protocol:

1. Validate contract version, request identity/idempotency, source owner, target owner, capability and deadline.
2. Resolve the current WindowRef/WorkspaceRef/AppInstanceRef and compare exact generations/revisions.
3. Validate transition legality, runtime-owner state, workspace/display constraints, OS modal policy and bounded resource admission.
4. Prepare immutable candidate state without mutating the active snapshot.
5. Revalidate source/target generations and policy immediately before commit.
6. WindowManager atomically commits the canonical WindowSnapshot and increments `state_revision`.
7. Publish immutable events/projections to Shell Composition Coordinator, Accessibility and PresentationSupervisor. FocusPolicy receives a separate request only when user intent and policy require it.
8. If preparation/validation/commit fails, discard candidate and keep the prior committed snapshot. No projection may claim success before owner acknowledgement.

A request may be `accepted` by WindowManager while presentation is still `pending`; it must not be described as physically visible until Presentation reports a valid projection/frame outcome. Physical display output is never inferred by this contract.

## 7. Activation, focus and modal interaction

- Explicit user activation may request that a window become visible/raised and separately request keyboard focus through FocusPolicy.
- FocusPolicy evaluates current target identity/generation, visibility, input eligibility, OS modal scope and user intent. It may deny/defer/preempt without giving WindowManager authority to override it.
- WindowManager consumes focus decisions as immutable projections; it does not write `InputRouter._focus`, `DisplayBroker._focus` or any duplicate mutable focus field.
- OS critical/recovery and modal surfaces preempt incompatible App interactions according to B §5.1. WindowManager cannot dismiss, cover or reclassify them.
- Pointer capture and event routing remain with OS InputRouter. WindowManager can request cancellation on window close/owner loss but does not own capture state.
- Hover, visual elevation, z-order within an App domain, minimized restoration tokens and accessibility cursor do not themselves grant keyboard focus.

## 8. App runtime lifecycle integration

GraphApplicationSupervisor owns current in-process App instance lifecycle in the existing software reference. It is not an OS process manager and does not own windows. WindowManager consumes AppInstanceRef and lifecycle events but cannot fabricate an instance or equate a WindowRef with a Graph node/process.

- Creating a window requires a valid AppInstanceRef or an explicit higher-level activation workflow that first requests App start from its canonical runtime owner.
- App start/stop/restart is never an implicit side effect of move, resize, show, hide or minimize.
- Closing one window does not stop an App instance that owns other windows or background services.
- App instance failure marks affected windows unavailable/degraded through a new owner-validated window revision; it does not clear the desktop or mutate other App windows.
- App instance generation replacement does not inherit old WindowRefs automatically. An explicit owner-validated reattachment/recovery transaction is required.

## 9. State restoration and persistence

Restoration records are declarative hints, not live object serialization.

Allowed restore fields include stable restore key, AppDefinitionRef, optional prior AppInstanceRef as a non-authoritative hint, WorkspaceRef, logical geometry/anchor intent, presentation mode, visibility preference, schema version and source revision. The exact persistent store and retention policy remain owned by the relevant storage/state service.

Forbidden restore payload includes live Python objects, handles, PIDs, kernel resources, capability tokens, open file descriptors, raw App/document/conversation content, secrets, consent grants and stale policy snapshots.

Restore flow:

1. Load a bounded, versioned RestoreRef under storage policy.
2. Validate AppDefinitionRef/version and current application policy; request an AppInstanceRef from the canonical runtime owner if needed.
3. Revalidate WorkspaceRef and current DisplayMappingRef; re-resolve geometry/anchors.
4. Apply current privacy, classification, trust and capability policy; never restore old consent or revoked access.
5. Prepare a new WindowRef/generation and candidate state; commit atomically.
6. Request focus separately only if the user explicitly asked to restore/activate and FocusPolicy grants it.

Invalid/corrupt/stale restore data is quarantined or ignored with an explicit safe result; it must not bind to a same-name App/workspace/window.

## 10. Failure, cancellation and bounded resource behavior

| Failure | Required behavior |
|---|---|
| Stale WindowRef/AppInstanceRef/WorkspaceRef | Reject; never rebind by label/path/index |
| App runtime unavailable/failed | Keep window identity as unavailable/degraded if policy permits; isolate failure; do not clear Shell |
| FocusPolicy unavailable/denies request | Window state remains valid; report focus unavailable separately; retain OS safe focus route |
| DisplayMapping stale/unavailable | Do not publish mixed-generation geometry; retain last valid logical state and safe unavailable projection |
| Shell/Presentation provider unavailable | Keep canonical WindowSnapshot; report presentation pending/unavailable; never claim physical visibility |
| Resource admission/backpressure | Reject/defer before unbounded queueing; keep active snapshot and LKG unchanged |
| Close races move/resize/restore | Serialize by owner revision; closing fences later ordinary mutations; idempotent close result |
| Restore snapshot corrupt/unknown schema | Reject/quarantine candidate; do not mutate active windows |
| Cancellation races completion | Revalidate request, owner generation and policy before commit; cancellation is idempotent |

All request queues, pending candidates, windows/workspaces, restore records, events and diagnostics require explicit bounded quotas. Numeric limits remain OPEN until a dedicated resource profile is reviewed. Backpressure occurs before publication; no partial multi-owner state is exposed.

## 11. Privacy, trust and accessibility

- Window title, icon, preview and accessibility labels are classified/redacted before Shell render, semantic publication, search, notification or diagnostics fan-out.
- Window geometry, focus, visibility, workspace membership and RestoreRef are not content-read or AI-context consent.
- Shared-display/lock/privacy transitions fence stale sensitive previews before LKG can be reused, following E/F.
- Accessibility receives stable WindowRef-backed semantic nodes and action descriptors. An accessibility action is revalidated by WindowManager/target owner at execution; semantic tree membership is not capability.
- Keyboard, touch and screen-reader navigation must have equivalent activation/restore/close routes. Visual z-order or spatial position cannot be the sole navigation model.
- OS critical surfaces retain their own semantic identity and cannot be impersonated by an App window.

## 12. Existing implementation boundary and migration findings

Static source inspection found supporting software references, but **no canonical WindowManager implementation**:

| Existing source | What it currently does | W4.11 interpretation / required migration |
|---|---|---|
| `runtime/display.py::DisplayBroker` | Creates/destroys job-owned `Surface` objects, stores frame bytes/generation, exposes composite summary and a mutable `_focus` field | Legacy display/surface reference only; not WindowManager, not real compositor and not canonical focus owner. Future Shell projection consumes immutable window/scene snapshots; remove/delegate focus storage under W4.13 migration |
| `runtime/inputrouting.py::InputRouter` | Routes event queues using mutable `_focus` and `_grab` surface IDs | Legacy Phase-3 router prototype. Its focus field is not canonical under B; W4.13 must delegate keyboard focus to FocusPolicy and make capture owner/generation-scoped |
| `runtime/graph/application_supervisor.py::GraphApplicationSupervisor` | Bounded in-process App instance start/invoke/stop/failure lifecycle; instance IDs are unique per start but no separate generation field is currently exposed | App runtime owner, not WindowManager and not a real OS process manager. W4.11-B schema adapter must preserve instance identity/generation without claiming an existing explicit generation field |
| `runtime/graph/registry.py::ApplicationRegistry` | Immutable versioned App definitions/catalog snapshots and activation of a definition version | App definition identity owner, not live App instance or window registry |
| `runtime/graph/model.py::NodeKind.WINDOW/WORKSPACE` | Descriptive Graph node kinds exist | They are data/graph identities only; they do not implement live WindowManager records, Workspace service lifecycle or focus arbitration |
| `runtime/mainspace/manager.py::Mainspace` | Object namespace, per-job handles/rights, gate dispatch and object lifecycle | General object/capability authority; not window/workspace geometry or presentation state owner |
| `runtime/placement.py` | Pure storage tier placement decision | Unrelated to window placement; must not be reused as a window geometry engine |
| `runtime/presentation_supervisor.py` | Presentation candidate/frame/LKG/resource lease coordination | Retains frame continuity ownership; not window lifecycle/focus authority |

### 12.1 Explicit conflict ledger

1. `InputRouter._focus` and `DisplayBroker._focus` are two mutable focus fields in the legacy software prototype. They are not accepted as canonical owners by W4.10a-B/C. W4.13 must converge to one OS FocusPolicy authority and leave only read-only projections in Display/Input adapters.
2. `Surface.surface_id` is job/display-surface identity, not `WindowId`. It cannot be used as WindowRef or persisted as a stable window identity.
3. `GraphApplicationSupervisor.InstanceState` is App runtime state. It must not be extended with visible/minimized/window states; WindowManager state remains separate.
4. `ApplicationRegistry` version activation is definition selection, not window activation or App instance start.

No dedicated Workspace service runtime or canonical WindowManager module was located in the inspected source paths. `NodeKind.WINDOW`/`WORKSPACE` are descriptive graph kinds, not live state managers. No existing source was modified in W4.11-A. This ledger prevents accidental reuse of a nearby prototype as a complete WindowManager.

## 13. Deterministic acceptance model

These are future W4.11-B G1/G2 test oracles, not evidence of executable conformance.

### 13.1 Invariants

| ID | Invariant | Failure behavior |
|---|---|---|
| WM-INV-01 | Exactly one WindowManager owner controls each WindowRecord and state revision | Reject duplicate/foreign mutation |
| WM-INV-02 | WindowRef owner/id/generation is stable and never substituted by label/path/index | Reject stale identity |
| WM-INV-03 | Window lifecycle, presentation visibility, App runtime state, workspace selection and keyboard focus remain orthogonal | Reject implicit cross-domain transition |
| WM-INV-04 | Workspace identity is owned by Workspace service; WindowManager owns only window membership/placement association | Reject workspace record mutation from WindowManager |
| WM-INV-05 | AppDefinitionRef, AppInstanceRef and WindowRef are distinct identities | Reject identity coercion or stale instance rebind |
| WM-INV-06 | Geometry is finite logical-space data bound to a current DisplayMapping generation | Reject invalid/mixed-generation geometry |
| WM-INV-07 | Candidate move/resize/workspace/restore commits atomically by owner revision | Preserve prior committed snapshot on failure |
| WM-INV-08 | WindowManager requests focus; FocusPolicy alone grants/revokes keyboard focus | Do not claim focus on denial/unavailability |
| WM-INV-09 | App windows cannot cover/impersonate OS critical/modal surfaces or claim global z-order authority | Reject forbidden placement/action |
| WM-INV-10 | Hide/minimize/close do not implicitly suspend/terminate App runtime | Keep runtime lifecycle unchanged absent explicit owner request |
| WM-INV-11 | Closing one window does not terminate an App instance or other windows | Isolate close to target WindowRef |
| WM-INV-12 | RestoreRef is declarative and cannot restore live handles, capability, content or old consent | Reject unsafe/stale restore payload |
| WM-INV-13 | Privacy/classification/consent freshness outranks visual LKG and restore continuity | Redact/deny before publication |
| WM-INV-14 | App/provider/display/focus failures are isolated; Shell and unrelated windows remain valid | Keep canonical state; publish explicit unavailable result |
| WM-INV-15 | Requests, queues, candidates, restore records and events are bounded/idempotent/cancellable | Backpressure before partial publication |

### 13.2 Scenarios

| ID | Scenario | Required assertions |
|---|---|---|
| WM-S01 | Create window for valid AppInstanceRef and WorkspaceRef | New WindowRef owner/generation; no App catalog/runtime ownership transfer |
| WM-S02 | Create request races stale AppInstanceRef | Reject; no window bound to replacement instance by same label |
| WM-S03 | Two windows reference one App instance | Distinct WindowRefs; shared AppInstanceRef; independent geometry/visibility |
| WM-S04 | App instance runs while all windows minimized/hidden | Runtime state unchanged; restore affordance remains |
| WM-S05 | Last window closes while App instance has background work | Window closes only; App runtime owner unchanged |
| WM-S06 | App instance fails while multiple windows/other Apps exist | Affected windows become unavailable/degraded; unrelated windows/Shell unchanged |
| WM-S07 | Move/resize candidate has NaN/negative/overflow bounds | Reject before commit; prior geometry/revision unchanged |
| WM-S08 | DisplayMapping generation changes during resize | Reject stale candidate; re-resolve against new mapping before retry |
| WM-S09 | Display disappears while windows are visible | Display provider event; bounded rehome candidate or unavailable state; no invented output |
| WM-S10 | FocusPolicy denies activation focus | Window may be raised if allowed; focus result denied separately; no false focused claim |
| WM-S11 | OS modal/critical overlay appears during App activation | OS scope preempts; incompatible focus/capture cancelled; App cannot dismiss overlay |
| WM-S12 | App requests always-on-top over SystemRail/Recovery | Reject; no global OS z-order authority |
| WM-S13 | Close races move/resize/restore requests | Owner revision serializes; close idempotent; stale later mutation rejected |
| WM-S14 | RestoreRef contains stale App/workspace generation | Reject or require explicit re-resolution; never same-name substitute |
| WM-S15 | RestoreRef contains handle/capability/content payload | Schema rejects unsafe fields; no live authority restored |
| WM-S16 | Privacy revocation races restore/LKG publication | Redact first; old sensitive pixels/labels cannot return |
| WM-S17 | Shell/Presentation provider unavailable after WindowManager commit | Canonical WindowSnapshot remains; presentation marked pending/unavailable, no false visible claim |
| WM-S18 | Queue/resource budget exhausted during batch move/restore | Backpressure before partial publication; previous state intact |
| WM-S19 | Window owner generation replaced while async candidate is pending | Candidate fenced/stale; new owner must explicitly reattach under new WindowRef generation |
| WM-S20 | InputRouter/DisplayBroker legacy focus fields disagree | WindowManager reads neither as authority; FocusPolicy snapshot is sole decision input |

Each G1/G2 case uses immutable synthetic records, fake owners, fake DisplayMapping generations, fake FocusPolicy outcomes and deterministic replay. No real App launch, filesystem traversal, display probing, process creation or hardware input.

## 14. Explicit OPEN items for W4.11-B/C and later slices

- Concrete Python/wire schema types, canonical serialization and compatibility negotiation.
- Exact WindowId format, WorkspaceId format, generation allocation and restore-key namespace.
- Numeric window quotas, workspace quotas, queue/event/restore limits and memory budgets.
- Exact minimum/maximum window sizes, aspect-ratio policy, snapping/tiling algorithm and layout conflict resolution.
- Multi-display placement policy and display-removal recovery choices.
- Capability issuer/subject binding, exact capability identifiers, revocation propagation and audit retention.
- Durable snapshot store, encryption, retention/deletion/legal-hold and crash recovery details.
- Exact App instance start/stop orchestration and close-request protocol with GraphApplicationSupervisor.
- FocusPolicy and InputRouter migration implementation (W4.13), Accessibility integration (W4.12), compositor/backend integration (W4.15).

These OPEN items do not weaken the semantic invariants above. W4.11-B must freeze model-level schemas needed for G1; W4.11-D runtime cannot begin until required wire schemas/capability identifiers and owner dependencies are accepted.

## 15. Safety and maturity

- W4.11-A is documentation-only. No runtime/source/test code was modified or executed.
- Existing runtime files were read statically only; no import, test, py_compile, subprocess, filesystem content traversal, host metrics or user data access.
- No VM/Guest/KVM, kernel, namespace, mount, L5, GPU, DRM/KMS, display, audio, input hardware, device node, ioctl, firmware/driver, DMA/VFIO/PCIe passthrough or physical storage operation.
- The daily host remains A-grade protected. No commit/push.

**Acceptance maturity:** SPECIFIED semantic architecture and test-oracle contract only. No WindowManager runtime, G1 model test, G2 integration test, platform test or physical display behavior is claimed.


## 16. W4.11-B G1 reference model evidence (2026-12-06)

`runtime/window_manager_model.py` now provides the pure in-memory reference reducer specified by this contract. The explicit test file `tests/test_window_manager_model.py` passed **47 tests** (`python3 -m pytest -q tests/test_window_manager_model.py`). This is MODEL-TESTED evidence for the reducer only; it does not establish runtime, G2 multi-owner integration, persistence, concurrency, actual focus/input, compositor/display, platform or hardware behavior. Full record: `records/W4_11_B_WINDOW_MANAGER_G1_MODEL_ACCEPTANCE_2026-12-06.md`.

Reference-model limits (64 retained window records, 32 workspace refs, 16 display mappings, 256 idempotency receipts) are bounded test-model defaults, not production OS quotas. Terminal window records remain counted against the model window capacity; no persistence/garbage-collection policy is inferred.
