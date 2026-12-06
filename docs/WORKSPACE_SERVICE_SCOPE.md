# Workspace Service Owner — W4.11-D3B0 Scope Review

**Gate:** W4.11-D3B0
**Decision:** ACCEPTED — exact pure-software Workspace owner scope
**Implementation:** W4.11-D3B1 (ACCEPTED)
**Next:** W4.11-D3E1 — FocusPolicy pure software owner
**Window membership/close integration:** NOT INCLUDED

## 1. Canonical ownership

The Workspace service is the sole owner of:

- WorkspaceRef catalog and stable identity generations;
- user-facing workspace labels (labels are mutable presentation metadata, never identity);
- workspace ordering;
- active workspace selection;
- immutable Workspace snapshots and selection acknowledgements.

WindowManager remains the sole owner of window-to-workspace membership and geometry. The Workspace service must not own, enumerate or mutate WindowRecord state. A WorkspaceRef tuple supplied to WindowManager is a read-only owner snapshot, not a second catalog.

`Graph NodeKind.WORKSPACE` and `WindowSpec.workspace_id` are value vocabulary only. L5 filesystem/sandbox workspace concepts are a separate security boundary and must not be reused as desktop Workspace state.

## 2. Initial D3B1 feature boundary

D3B1 implements only:

- create a Workspace with a new stable WorkspaceRef and display label;
- select an existing WorkspaceRef as active;
- reorder a Workspace relative to another stable WorkspaceRef (not by using an index as identity);
- publish an immutable snapshot containing owner ID/generation, revision, ordered WorkspaceRefs and active WorkspaceRef;
- return an immutable selection acknowledgement bound to the exact WorkspaceRef and snapshot revision.

**Workspace deletion/close is deliberately excluded.** WindowManager owns membership; a safe close requires a two-phase membership-drain protocol that prevents new assignments, migrates/closes existing windows and returns a generation/revision-fenced zero-membership acknowledgement. The current WindowManager model has no Workspace closing state or bulk membership transaction. D3B1 must not pretend a caller-supplied `empty=True` boolean is sufficient.

No display affinity, monitor layout, App placement, keyboard focus, Shell z-order, folder/filesystem path or persistence is included.

## 3. Typed model baseline for D3B1

- `WorkspaceRef` is imported from `runtime.spatial_contracts`; do not define a duplicate.
- `WorkspaceRecord(ref, display_name)` stores identity separately from mutable label metadata.
- `WorkspaceServiceState` stores service owner ID/generation, ordered records, active WorkspaceRef, monotonic revision, bounded request receipts/cursors and limits.
- `WorkspaceSnapshot` is immutable and provides exactly the ordered WorkspaceRef tuple and active WorkspaceRef needed by `WindowManagerService.update_workspace_snapshot`.
- `WorkspaceRequestRef` binds request ID, source owner/generation, Workspace owner/generation, idempotency key, fingerprint, positive source sequence and `workspace-model/1` version.
- `WorkspaceCapabilityId` is limited to `PO_WORKSPACE_CREATE`, `PO_WORKSPACE_SELECT`, `PO_WORKSPACE_REORDER`. Internal immutable snapshot access is an owner API, not a user query capability in this first slice.
- `WorkspaceDecision` is a tri-state, request/fingerprint/requester/subject/issuer-generation-bound decision. Missing, stale, mismatched, DENY or DEFER decisions fail closed. No direct PolicyModule call is made.
- `WorkspaceSelectionAck` carries Workspace owner, exact target ref, source snapshot revision and typed outcome/reason.

Initial reference limits: 32 workspaces, 256 retained receipts, 64 requester cursors and 128 UTF-8 bytes per display label. These are deterministic software-model bounds, not product UX or platform resource guarantees.

## 4. Exact D3B1 source/test allowlist

Allowed:

- New `runtime/workspace_service.py`.
- New `tests/test_workspace_service.py`.
- `docs/WORKSPACE_SERVICE_ARCHITECTURE.md`, WindowManager plan/status, acceptance record and indexes.

Read-only shared dependencies:

- `runtime/spatial_contracts.py` (`WorkspaceRef` only).
- `runtime/window_manager.py` and `runtime/window_manager_model.py` (consume the resulting snapshot; no changes).

No changes to WindowManager model/runtime/replay, Graph Registry/Supervisor, PolicyModule, L5, InputRouter, DisplayBroker, PresentationSupervisor, filesystem, compositor or hardware modules. Any need to change a frozen shared type or add files requires a new scope review.

## 5. D3B1 acceptance matrix

- One canonical Workspace owner; no duplicate catalog in WindowManager.
- Stable owner/workspace generations; stale references fail closed.
- Create/select/reorder operations are capability-gated, idempotent and bounded.
- Request sequence high-water fencing remains effective after receipt eviction.
- Active workspace must always refer to an existing WorkspaceRecord; no operation may leave an invalid active reference.
- Reorder uses stable WorkspaceRefs, not display labels or numeric indices as identity.
- Invalid/foreign owner updates roll back without partial state publication.
- WindowManager can consume the immutable snapshot without importing WorkspaceService implementation.
- Explicit pure in-memory tests only; no filesystem-backed fixtures or broad discovery.

## 6. Exclusions and safety

No Workspace close/delete until a separate cross-owner membership-drain contract is accepted. No filesystem or L5 path, persistence, App lifecycle, DisplayMapping, FocusPolicy, Shell, Presentation, IPC, process, kernel, VM/Guest, device, display probing or hardware operation.
