# Workspace Service Architecture — W4.11-D3B1

**Status:** ACCEPTED — bounded pure in-memory owner  
**Implementation:** runtime/workspace_service.py  
**Tests:** tests/test_workspace_service.py  
**Scope authority:** docs/WORKSPACE_SERVICE_SCOPE.md  
**Next:** W4.11-D3C1 — DisplayMapping provider pure software owner

## 1. Role

WorkspaceService is the canonical owner for desktop Workspace identity, display labels, ordering and active selection. It is a small OS service and not a filesystem/project directory, Graph catalog, App supervisor, WindowManager or UI surface.

The service consumes the shared WorkspaceRef type from runtime.spatial_contracts. It does not define a duplicate identity class.

## 2. Owner boundaries

- WorkspaceService owns WorkspaceRecord, ordered catalog, active WorkspaceRef, owner/policy generations, revision, bounded request receipts and requester cursors.
- WindowManager owns WindowRecord, window lifecycle/geometry/visibility and window-to-workspace membership. It consumes the immutable ordered WorkspaceRef projection.
- Graph Registry owns App definitions. GraphApplicationSupervisor owns App instance lifecycle.
- Policy remains a separate owner. WorkspaceService receives a typed WorkspaceDecision; it does not call PolicyModule.
- Shell/WorkspaceNavigator presents workspace navigation. Selection is not keyboard focus and does not move/close windows.
- DisplayMapping, FocusPolicy, Presentation and Input remain separate owners.

## 3. Immutable value model

- WorkspaceRecord stores WorkspaceRef and display_name. The label is presentation metadata, never identity.
- WorkspaceSnapshot contains owner_id, owner_generation, revision, ordered records and active_workspace. The records tuple is the sole order authority.
- WorkspaceRequestRef uses workspace-model/1 and binds request/source/target identity, generations, sequence, idempotency key and fingerprint.
- WorkspaceDecision is a tri-state policy envelope bound to issuer generation, request/fingerprint, requester generation, capability and exact subject identity.
- WorkspaceSelectionAck binds the Workspace owner generation, exact target WorkspaceRef and committed snapshot revision.
- WorkspaceServiceState is immutable; service transitions replace the state atomically under a process-local RLock.

## 4. Supported operations

1. Bootstrap one initial Workspace during service construction.
2. Create a new owner-scoped WorkspaceRef with a bounded display label. New workspaces append to the ordered catalog and do not silently become active.
3. Select an exact existing WorkspaceRef. The service publishes a new revision and a typed WorkspaceSelectionAck.
4. Reorder one exact WorkspaceRef before another exact WorkspaceRef, or to the end when the anchor is null.

All mutating operations require an exact ALLOW decision. Missing, stale, mismatched, DENY and DEFER decisions fail closed. Exact retries return the original bounded receipt. Idempotency-key reuse with a different request identity/fingerprint is rejected. Requester high-water cursors preserve replay fencing after receipt eviction.

Owner-generation and policy-generation updates are explicit owner-origin operations. Old target generations and revoked policy decisions cannot authorize new mutations.

## 5. Bounds

Default limits:
- 32 live Workspaces;
- 256 retained receipts;
- 64 requester cursors;
- 128 UTF-8 bytes per display label.

Capacity checks occur before publication. Request cursors are not silently evicted to admit a new requester. This is an in-memory software model, not a product UX limit or platform resource guarantee.

## 6. Close/delete is deliberately not implemented

WorkspaceService does not close/delete workspaces in D3B1. WindowManager owns membership and the current model does not yet provide a two-phase close-intent, drain and finalization transaction. A caller-supplied empty flag is not sufficient. The close/delete feature remains a separately gated follow-up after the canonical WindowManager membership-drain protocol is designed and tested.

## 7. Evidence boundary

The service is a synchronous in-process Python reference owner. It has no persistence, IPC, wire serializer, real PolicyModule adapter, real WindowManager integration, cross-process atomicity, filesystem, process, display probe, compositor, device, kernel, VM/Guest or hardware behavior.
