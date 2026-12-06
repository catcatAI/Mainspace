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
| Focus handoff (WindowManager compatibility) | FocusRequest, FocusOutcomeKind, FocusOutcome |
| Cross-owner focus target/scope | FocusTargetKind, FocusTargetRef, FocusScopeKind, FocusScopeSnapshot |
| Generic focus transition | FocusTransitionIntent, FocusTransitionRequest, FocusTransitionOutcome |
| Focus restoration | FocusRestorationToken |
| Workspace selection handoff | `WorkspaceSelectionRequest` |
| Presentation result | `PresentationOutcomeKind`, `PresentationOutcome` |
| Window-to-Shell projection | `WindowProjection`, `WindowProjectionAck`, `WindowProjectionOutcome` |
| Shared validation | `SpatialContractError` |

`SPATIAL_CONTRACT_VERSION` is `spatial/1`. This is a Python value-contract version only; it does not define JSON, IPC, persistent serialization or wire compatibility.

### 2.1 Focus target extension (W4.11-D3E0B)

The focus target extension is additive to spatial/1. Existing FocusRequest/FocusOutcome remain WindowRef-based for WindowManager compatibility. FocusTargetRef distinguishes WindowManager WINDOW targets from OS Shell SHELL_SURFACE targets; only WINDOW targets can project to WindowRef. FocusScopeSnapshot is an immutable Shell-owned scope input, not FocusPolicy state. FocusTransitionRequest/Outcome bind requester, request, source revision, scope generation and policy generation. FocusRestorationToken stores identifiers only and is never a capability.

The generic focus contract permits SystemTray and OS safe-anchor focus without fabricating WindowRef identities. It does not implement arbitration, Shell lifecycle, InputRouter or pointer capture.

### 2.2 Shell composition transaction extension (W4.11-D3F0B)

`SHELL_COMPOSITION_CONTRACT_VERSION` is `shell-composition/1`; it is additive and does not change `SPATIAL_CONTRACT_VERSION` (`spatial/1`). The extension adds only immutable transaction vocabulary:

- `ShellCompositionOutcome`: `COMMITTED`, `DUPLICATE`, `REJECTED`, `STALE`, `UNAVAILABLE`, `BACKPRESSURE`.
- `ShellCompositionTransactionRef`: transaction ID and monotonically increasing owner-local sequence; idempotency key and lowercase 64-character SHA-256 fingerprint; Shell owner/generation; WindowManager owner/generation/source revision; exact `DisplayMappingRef` plus provider owner generation/revision; optional active `WorkspaceRef`; surface-catalog and composition-policy revisions.
- `ShellCompositionAck`: exact transaction reference, Shell composition revision, typed outcome and non-empty reason. COMMITTED/DUPLICATE require a positive composition revision; other outcomes may use zero or the unchanged latest revision.

Transaction identifiers use the shared 256-byte string bound. Transaction sequence, owner generations, DisplayMapping revision, surface-catalog revision and composition-policy revision are positive integers; WindowManager source revision is a non-negative integer so the initial empty state can be represented. Boolean values are rejected as integers. Fingerprints must be exactly 64 lowercase hexadecimal characters. The transaction reference validates shape only; it does not compute or authenticate a fingerprint, prove snapshot provenance, or authorize an operation.

The acknowledgement is a Shell in-memory transaction receipt, not a WindowManager `WindowProjectionAck`. It does not prove that pixels were rendered or physically displayed. No consumer adapter or runtime coordinator is introduced by this shared contract extension.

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

The moved dataclasses preserve field order, enum string values, frozen behavior and constructor compatibility. Tests verify that old/new import paths resolve to the exact same class objects, not duplicate definitions. The D3E0B focus values are new additive classes; existing FocusRequest/FocusOutcome constructors and WindowManager compatibility projections remain unchanged.

## 5. Boundaries

No service implementation, IPC, wire serializer, persistence, filesystem, process, hardware, compositor or real owner integration is provided by this module. Canonical owner services must consume these values through explicit APIs and retain their own mutable state authority.
