# Shared Spatial Owner Contracts — W4.11-D3A0 Scope Review

**Gate:** W4.11-D3A0
**Decision:** ACCEPTED — exact pure-software extraction scope
**Implementation:** W4.11-D3A1 (ACCEPTED)
**Next:** W4.11-D3E1 — FocusPolicy pure software owner
**External owner/runtime integration:** NOT AUTHORIZED by this slice

## 1. Purpose

Multiple canonical owners must exchange the same immutable identity and projection values without importing one another's implementation modules. Today several shared types live in `runtime/window_manager_model.py`, while `WindowProjection` lives in `runtime/window_manager.py` and the G2 fake Shell acknowledgement lives in `runtime/window_manager_replay.py`.

D3A1 extracts only the shared value contracts into a neutral module. It does not move canonical mutable state or service ownership.

## 2. Exact type extraction set

Create `runtime/spatial_contracts.py` containing these immutable shared values/enums, preserving field order, names, validation and positional-constructor compatibility:

- `AppDefinitionRef`, `AppInstanceRef`, `AppRuntimeState`;
- `WindowRef`, `WindowLifecycle`, `WindowVisibility`;
- `WorkspaceRef`, `DisplayMappingRef`, `LogicalRect`;
- `FocusRequest`, `FocusOutcomeKind`, `FocusOutcome`;
- `WorkspaceSelectionRequest`;
- `PresentationOutcomeKind`, `PresentationOutcome`;
- `WindowProjection`, `WindowProjectionAck`, `WindowProjectionOutcome`;
- `SpatialContractError` (shared value-validation exception; `ModelError` remains a compatibility alias in the WindowManager model).
- a module-level spatial contract version constant `SPATIAL_CONTRACT_VERSION = "spatial/1"`.

Keep WindowManager-specific types in `runtime/window_manager_model.py`:

- `RequestRef`, `RequestCursor`, `RequestReceipt`;
- `CapabilityId`, `CapabilityDecisionKind`, `CapabilityDecision`;
- `RestoreHint`, `WindowRecord`, `WindowManagerState`, `ModelLimits`, reducer functions, and WindowManager-specific helpers. `ModelError` is re-exported as an alias of `SpatialContractError` for compatibility.

The G2-only `ShellProjection` test value must be renamed/represented as the shared `WindowProjectionAck` shape in `runtime/window_manager_replay.py`; it remains a fake-owner test value, not a real Shell service.

## 3. Import direction and compatibility

- `runtime/spatial_contracts.py` imports only Python standard-library modules; it must not import WindowManager, Graph, Policy, Input, Display or Presentation implementations. Its `SpatialContractError` is the shared validation exception.
- `runtime/window_manager_model.py` imports shared values from `runtime.spatial_contracts` and re-exports them so existing imports from `runtime.window_manager_model` remain valid.
- `runtime/window_manager.py` imports shared projection values from `runtime.spatial_contracts`; existing public imports from `runtime.window_manager` remain valid through re-export.
- `runtime/window_manager_replay.py` imports shared projection/ack values; fake owners remain in the replay module.
- No owner service imports another owner's implementation. Shared contracts define values only; each service retains its own mutable state authority.
- Preserve every existing dataclass field order, enum value, validation rule and accepted public import path. No wire serializer or JSON format is introduced in D3A1.

## 4. Exact D3A1 source/test allowlist

Allowed source changes:

- New `runtime/spatial_contracts.py`.
- `runtime/window_manager_model.py` (move/re-export shared value types only; no reducer/state behavior changes).
- `runtime/window_manager.py` (imports/re-exports only; no runtime behavior changes).
- `runtime/window_manager_replay.py` (fake Shell projection/ack type alignment only).

Allowed tests:

- New `tests/test_spatial_contracts.py`.
- Existing explicit regression files: `tests/test_window_manager_model.py`, `tests/test_window_manager_replay.py`, `tests/test_window_manager_runtime.py` (read-only unless a public import compatibility adjustment is unavoidable; any such test change must be listed in the acceptance record).

Documentation/plan/status/records/index updates are allowed. Any other runtime module, owner service, schema behavior, file or test target requires a new scope review.

## 5. D3A1 acceptance matrix

- Import direction is acyclic and shared module imports no service implementation.
- Each extracted type has exactly one definition; old import paths re-export the same class object, not duplicate classes.
- Constructor positional compatibility and enum serialized values are unchanged.
- Frozen/validation behavior is unchanged.
- WindowManager state/reducer behavior is byte-for-byte semantically unchanged at the observable API level.
- G1/D1, G2 and D2B explicit regression suites remain green; new tests verify type identity and import compatibility.
- AST audit finds no filesystem/process/network/device APIs; no `tmp_path`/`tmpdir` or broad pytest discovery.

## 6. Excluded work

No Workspace service, DisplayMapping provider, Capability Policy rules/adapter, FocusPolicy, InputRouter refactor, Shell Composition Coordinator, Presentation adapter, GraphApplicationSupervisor adapter, IPC, wire serializer, persistence, filesystem, process, compositor, physical display, GPU, kernel, VM/Guest or hardware integration. Those are separate owner packages after D3A1.
