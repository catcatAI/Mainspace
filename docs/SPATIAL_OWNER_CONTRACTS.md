# Shared Spatial Owner Contracts

**Contract version:** `spatial/1`  
**Implementation:** `runtime/spatial_contracts.py`  
**Extraction:** W4.11-D3A1  
**Acceptance:** `records/W4_11_D3A1_SPATIAL_OWNER_CONTRACTS_ACCEPTANCE_2026-12-06.md`

## 1. Purpose

`runtime/spatial_contracts.py` contains immutable values shared across spatial OS owners. It is a neutral contract module, not a service and not an owner of mutable state. It imports only Python standard-library modules and does not import WindowManager, Graph, Policy, Input, Display or Presentation implementations.

## 2. Shared values

| Domain | Shared types |
|---|---|
| App identity/lifecycle reference | `AppDefinitionRef`, `AppInstanceRef`, `AppRuntimeState` |
| Window identity/state vocabulary | `WindowRef`, `WindowLifecycle`, `WindowVisibility` |
| Workspace identity | `WorkspaceRef` |
| Display mapping identity | `DisplayMappingRef` |
| Logical geometry | `LogicalRect` |
| Focus handoff | `FocusRequest`, `FocusOutcomeKind`, `FocusOutcome` |
| Workspace selection handoff | `WorkspaceSelectionRequest` |
| Presentation result | `PresentationOutcomeKind`, `PresentationOutcome` |
| Window-to-Shell projection | `WindowProjection`, `WindowProjectionAck`, `WindowProjectionOutcome` |
| Shared validation | `SpatialContractError` |

`SPATIAL_CONTRACT_VERSION` is `spatial/1`. This is a Python value-contract version only; it does not define JSON, IPC, persistent serialization or wire compatibility.

## 3. Ownership remains separate

The shared module defines value shapes only:

- Graph/Registry remains authoritative for App definition identity.
- GraphApplicationSupervisor remains authoritative for App instance lifecycle.
- WindowManager remains authoritative for WindowRecord, geometry placement, window lifecycle and presentation visibility.
- Workspace service remains authoritative for Workspace catalog/lifecycle/order/active selection.
- DisplayMapping provider remains authoritative for mapping generations and safe insets.
- FocusPolicy remains authoritative for keyboard-focus decisions.
- Shell Composition remains authoritative for accepting/projecting windows into Shell scene state.
- PresentationSupervisor remains authoritative for App frame/LKG presentation outcomes.

No mutable service state is moved into `spatial_contracts.py`.

## 4. Compatibility

The existing public imports remain valid:

- Existing callers may continue importing the shared values from `runtime.window_manager_model`.
- Existing callers may continue importing `WindowProjection`, `WindowProjectionAck` and `WindowProjectionOutcome` from `runtime.window_manager`.
- G2 replay aliases `ShellProjection` and `ShellCompositionOutcomeKind` to the shared acknowledgement types; fake owner implementations remain in the replay module.
- `runtime.window_manager_model.ModelError` is an alias of `SpatialContractError`, so existing exception catches continue to work.

The moved dataclasses preserve field order, enum string values, frozen behavior and constructor compatibility. Tests verify that old/new import paths resolve to the exact same class objects, not duplicate definitions.

## 5. Boundaries

No service implementation, IPC, wire serializer, persistence, filesystem, process, hardware, compositor or real owner integration is provided by this module. Canonical owner services must consume these values through explicit APIs and retain their own mutable state authority.
