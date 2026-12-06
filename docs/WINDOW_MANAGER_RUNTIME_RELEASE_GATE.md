# WindowManager Runtime Release Gate — W4.11-D0

**Work package:** W4.11-D0  
**Result:** ACCEPTED — runtime boundary and schema-hardening requirements specified  
**Runtime release:** BLOCKED pending W4.11-D1 and a separate exact-scope review  
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`  
**Evidence:** `records/W4_11_D0_WINDOW_MANAGER_RUNTIME_RELEASE_GATE_2026-12-06.md`

## 1. Purpose and decision

D0 reviews the actual existing source boundaries and freezes the minimum contracts required before any WindowManager runtime wrapper is written. It does not implement runtime or claim the existing services already provide the required owners.

**Decision:** the WindowManager runtime may only be a bounded in-process state service around the accepted pure model, with all external-owner inputs supplied as immutable snapshots and all cross-owner work emitted as typed requests/projections. It must not instantiate or take over Workspace, DisplayMapping, FocusPolicy, Shell Composition, Presentation, Graph, Registry or Policy owners.

W4.11-D2B remains blocked until D1 hardens exact request/capability binding and owner-generation fencing (now ACCEPTED), then D2A separately approves the exact source/test allowlist.

## 2. Static source findings

| Existing component | Observed source boundary | D0 decision |
|---|---|---|
| `ApplicationRegistry` (`runtime/graph/registry.py`) | Durable CAS-backed version catalog; pointer/lock and snapshot operations perform filesystem work | WindowManager consumes an immutable `AppDefinitionRef`; it does not call Registry persistence or resolve paths |
| `GraphApplicationSupervisor` (`runtime/graph/application_supervisor.py`) | In-process App lifecycle owner, not OS process manager; `start_registered` resolves a version and starts an instance; `snapshot()` also reads `/proc/self/status` for process-global RSS and has no narrow generation-bound per-instance query | WindowManager never launches/stops Apps and must not use broad `snapshot()` as its per-window state API. A future adapter consumes owner-published immutable AppInstanceRef/lifecycle events |
| `PolicyModule` (`runtime/policy.py`) | `PolicyReply` uses string policy points; unknown `PO_*` points return DEFER; decision sink may be JSONL/filesystem-backed depending on construction | New `PO_WINDOW_*` points must remain fail-closed until explicit rules exist. WindowManager never writes decision logs or instantiates PolicyModule directly |
| Graph `NodeHandle` (`runtime/graph/runtime.py`) | In-process graph-node handle with `call`/`execute` rights and object token | Not an OS Window capability, user permission or FocusPolicy grant; never reuse as such |
| `InputRouter` (`runtime/inputrouting.py`) | Legacy mutable `_focus` and pointer-grab state | Not FocusPolicy; WindowManager must not read/write it |
| `DisplayBroker` (`runtime/display.py`) | Legacy mutable focus plus software Surface/frame broker | Not DisplayMapping owner, Shell composition owner or physical display proof |
| Workspace service | No canonical Workspace service implementation was found in the inspected runtime tree | D runtime accepts injected WorkspaceRef snapshots/selection acknowledgements only; does not invent a second workspace catalog |
| DisplayMapping provider | No canonical DisplayMapping service was found in the inspected runtime tree | D runtime accepts injected generation-bound mappings only; no host display probing |
| FocusPolicy | No dedicated FocusPolicy runtime was found | D runtime emits FocusRequest and validates a separately owned decision; no keyboard-focus authority |
| Shell Composition Coordinator | No dedicated window-to-Shell composition owner was found | D runtime publishes immutable WindowProjection only; no compositor or Shell takeover |
| `PresentationSupervisor` (`runtime/presentation_supervisor.py`) | Existing software owner accepts per-application `SceneFrame` submissions with explicit `now`; it is not a WindowRef/geometry manager and does not drive a physical display | Shell Composition owns window projection and translates to App presentation input. WindowManager must not call `submit_frame` directly or claim physical visibility |

## 3. Canonical owner topology

The following owners remain distinct:

1. WindowManager — WindowRef, WindowRecord, logical geometry, presentation visibility, window lifecycle and primary workspace membership.
2. ApplicationRegistry / Graph Registry — immutable AppDefinitionRef and version/catalog identity.
3. GraphApplicationSupervisor — AppInstanceRef and App runtime lifecycle events.
4. Workspace service — WorkspaceRef catalog, lifecycle/order and active selection.
5. DisplayMapping provider — logical-to-output mapping generation and safe insets.
6. Capability Policy — operation authorization and revocation generation.
7. FocusPolicy — keyboard-focus decision and its independent generation.
8. Shell Composition Coordinator — window-to-Shell projection and composition acceptance.
9. PresentationSupervisor — frame/LKG continuity after Shell composition handoff.
10. OS InputRouter — normalized input and pointer capture; not a WindowManager sub-owner.

Capability Policy and FocusPolicy have independent owner IDs and generation counters. Shell Composition and PresentationSupervisor are not one service. No mutable state may be copied into WindowManager merely because its canonical owner is not yet implemented.

## 4. Model-level schema baseline

The current G1 model types are the semantic baseline:

- `WindowRef(owner_id, window_id, generation)` — stable WindowManager identity.
- `AppDefinitionRef(owner_id, application_id, application_version, catalog_hash)` — immutable catalog identity.
- `AppInstanceRef(owner_id, instance_id, generation, application_id, application_version)` — live App instance identity.
- `WorkspaceRef(owner_id, workspace_id, generation)` — Workspace-owned identity.
- `DisplayMappingRef(owner_id, display_id, generation)` — DisplayMapping-owned identity.
- `LogicalRect(space_id, x, y, width, height, mapping)` — finite, positive, bounded logical geometry tied to one exact mapping generation.
- `WindowRecord` — WindowRef, AppInstanceRef, WorkspaceRef, geometry, orthogonal lifecycle/visibility/App-runtime state and state revision.
- `RestoreHint` — versioned declarative restore key, AppDefinitionRef, WorkspaceRef, logical geometry and visibility; no live handle, capability, payload or consent.
- `FocusOutcome` — FocusPolicy owner/generation, WindowRef, source WindowManager revision, outcome and reason.
- `ShellProjection` — Shell owner, WindowRef, source revision, composition result and reason.
- `PresentationOutcome` — Presentation owner, WindowRef, source revision, outcome and reason.

The model currently bounds windows/receipts/workspaces/displays and geometry values. Those are deterministic reference-model limits, not platform sizing, memory budgets, UI geometry defaults or performance claims. Durable restore storage, numeric window layout, resize algorithms, z-order policy and multi-display placement remain out of D runtime scope.

## 5. W4.11-D1 schema hardening — required before runtime

D1 has implemented the following G1 request/authorization envelope extensions; exact test evidence is in `records/W4_11_D1_WINDOW_MANAGER_REQUEST_CAPABILITY_SCHEMA_ACCEPTANCE_2026-12-06.md`:

### 5.1 Request envelope

`RequestRef` must bind:

- request ID and idempotency key;
- source owner ID **and source-owner generation**;
- target owner ID **and target-owner generation**;
- contract/schema version;
- canonical request fingerprint;
- bounded request sequence/epoch so an idempotency receipt evicted from the bounded ledger cannot make an arbitrarily old request appear new.

WindowManager owner generation must be explicit in the state snapshot. No fallback to title/path/index or same-name identity is permitted.

### 5.2 Capability identifiers

Use stable explicit operation IDs; do not use arbitrary strings or Graph node rights as authorization:

| Capability ID | Operation | Subject binding |
|---|---|---|
| `PO_WINDOW_CREATE` | Create a window | Exact AppInstanceRef and target WorkspaceRef; proposed WindowRef identity |
| `PO_WINDOW_ACTIVATE` | Raise/activate a window | Exact WindowRef generation and active workspace context |
| `PO_WINDOW_MOVE` | Move/assign workspace and geometry | Exact WindowRef, target WorkspaceRef and DisplayMappingRef generations |
| `PO_WINDOW_VISIBILITY_SET` | Show/hide/minimize/restore presentation state | Exact WindowRef generation |
| `PO_WINDOW_CLOSE` | Begin close | Exact WindowRef generation; close acknowledgement remains WindowManager-owner-controlled |
| `PO_WINDOW_RESTORE` | Restore from declarative hint | Exact AppDefinitionRef, WorkspaceRef and current policy context |
| `PO_WINDOW_QUERY` | Read an authorized window snapshot | Exact WindowRef or bounded owner-scoped query scope |

Focus grant/revocation is not a WindowManager capability. It is a FocusPolicy decision. Preparation completion/cancellation and close acknowledgement are authenticated owner-origin events, not caller-supplied booleans or user-grant substitutes.

### 5.3 Capability grant envelope

D1 must replace the current underspecified boolean-only `CapabilityDecision` with an immutable grant/decision envelope binding at least:

- issuer owner ID and capability-policy generation;
- decision/grant ID;
- exact request ID and request fingerprint;
- requester owner ID and source generation;
- stable capability ID;
- subject owner, identity and generation;
- any additional exact WorkspaceRef/DisplayMappingRef/AppInstanceRef scope required by that operation;
- ALLOW/DENY/DEFER outcome and stable reason code.

A grant is request-bound and generation-fenced; it is not a reusable bearer string. Missing, stale, mismatched, revoked or unknown `PO_WINDOW_*` decisions fail closed. Capability-policy generation and FocusPolicy generation remain independent.

## 6. Exact D runtime source boundary

After D1 and a separate scope review, the initial D runtime may add only:

- `runtime/window_manager.py` — bounded synchronous in-process façade around immutable G1 reducers, explicit owner snapshot injection, typed request dispatch, owner acknowledgement/projection records and bounded idempotency/reconciliation.
- `tests/test_window_manager_runtime.py` — explicit pure/in-memory tests using fake owner adapters and deterministic event sequences.
- the matching plan/docs/acceptance record/index entries.

The initial D runtime must not modify or call the following existing modules as an implementation shortcut:

- `runtime/graph/application_supervisor.py`, `runtime/graph/registry.py`, `runtime/graph/runtime.py`;
- `runtime/policy.py` or `runtime/resmgr_evidence.py` for direct logging;
- `runtime/inputrouting.py`, `runtime/display.py`, `runtime/winedisplay.py`;
- `runtime/presentation_supervisor.py` as a direct WindowRef compositor;
- `runtime/mainspace/manager.py`, L5, filesystem backends or host services.

No filesystem persistence, process launch, subprocess, timer, background worker, host telemetry, `/proc`/`/dev`, socket, kernel, namespace, mount, VM/Guest, display probing, GPU, audio/input hardware, device node, ioctl, firmware/driver, DMA/VFIO/PCIe passthrough or physical storage operation. No commit/push.

## 7. D runtime release checklist

D runtime cannot start until all are true:

1. D1 schema hardening accepted with exact request/source/target generation and capability binding tests.
2. Capability IDs and fail-closed policy mapping reviewed; no default-allow path.
3. Owner matrix and injected protocol boundaries reviewed; missing real services remain external dependencies, not duplicated owners.
4. Shell composition and Presentation are separate, revision-fenced handoffs.
5. FocusPolicy is separate from capability policy and InputRouter/DisplayBroker legacy focus fields.
6. Resource limits and idempotency-retention semantics are explicit; backpressure precedes state publication.
7. Exact runtime source/test allowlist and forbidden API scan accepted.
8. Privacy freshness, restore validation, cancellation, owner restart and rollback cases have deterministic acceptance oracles.
9. The exact implementation scope is independently approved before code changes.

Until D2A is accepted, W4.11-D2B remains BLOCKED. W4.11-D0/D1 acceptance is not runtime authorization.
