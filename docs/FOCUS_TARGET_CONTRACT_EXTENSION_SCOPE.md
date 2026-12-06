# FocusTarget / FocusScope Shared Contract Extension — W4.11-D3E0A

**Gate:** W4.11-D3E0A
**Decision:** ACCEPTED — exact additive D3E0B shared-contract scope
**Implementation:** W4.11-D3E0B (ACCEPTED)
**Next:** W4.11-D3E1 — FocusPolicy pure software owner
**Canonical shared module:** runtime/spatial_contracts.py
**Hardware/backend:** NOT AUTHORIZED

## 1. Problem and compatibility constraint

The existing shared FocusRequest/FocusOutcome target WindowRef only. Accepted Spatial State & Focus semantics require focus targets owned by both WindowManager and OS Shell, including SystemTray and an OS safe focus anchor. WindowRef is explicitly a WindowManager-owned identity and must not be fabricated for Shell surfaces.

The same semantic contract requires modal focus scope and bounded focus restoration tokens, but no shared typed values exist. D3E0A therefore authorizes an additive shared contract extension. Existing FocusRequest, FocusOutcome and FocusOutcomeKind remain unchanged and source-compatible.

## 2. Exact new shared value set

### 2.1 FocusTargetKind

Enum values:
- WINDOW
- SHELL_SURFACE

No process, device, file, AppDefinition or arbitrary resource target kind is introduced.

### 2.2 FocusTargetRef

Immutable fields:
- owner_id
- target_id
- generation
- kind: FocusTargetKind

Owner/id are non-empty and bounded to 256 UTF-8 bytes. Generation is a positive integer; bool is not accepted. WINDOW identities are WindowManager-owned; SHELL_SURFACE identities are OS Shell-owned. The value is identity only, not permission or proof of visibility.

Provide a lossless WindowRef adapter:
- WindowRef -> FocusTargetRef(kind=WINDOW, owner_id/window_id/generation).
- FocusTargetRef -> WindowRef is allowed only when kind is WINDOW.
- SHELL_SURFACE must never be coerced into WindowRef.

### 2.3 FocusScopeKind

Enum values:
- ROOT
- APP_MODAL
- OS_MODAL
- OS_CRITICAL

NON_MODAL presentation does not need its own focus scope kind; it is represented by the existing enclosing scope without blocking focus.

### 2.4 FocusScopeSnapshot

Immutable fields:
- owner_id and owner_generation;
- revision;
- scope_id and scope_generation;
- kind and blocks_background;
- shell_targets: tuple[FocusTargetRef, ...] identifying current Shell-owned surfaces;
- allowed_targets: tuple[FocusTargetRef, ...] for the current focus scope;
- preempt_target: FocusTargetRef | None;
- safe_anchor: FocusTargetRef.

Validation:
- all collections are immutable tuples with unique exact identities;
- every shell_targets entry is SHELL_SURFACE and owned by owner_id;
- safe_anchor and preempt_target (when present) are current members of shell_targets;
- a blocking APP_MODAL/OS_MODAL/OS_CRITICAL scope requires an explicit preempt_target included in allowed_targets;
- ROOT is non-blocking and has no preempt_target;
- no WindowManager state, Shell mutable object or UI component is embedded.

FocusScopeSnapshot is an immutable Shell-owned input. FocusPolicy validates its owner/generation/revision and does not mutate the Shell scope.

### 2.5 FocusTransitionIntent and FocusTransitionRequest

Intent enum:
- EXPLICIT
- RESTORE
- AUTOMATIC
- OS_PREEMPT

Immutable request fields:
- request_id;
- requester_owner and requester_generation;
- source_revision;
- target: FocusTargetRef;
- intent and reason;
- idempotency_key and fingerprint;
- scope_owner, scope_generation and scope_revision.

This request supports both WindowManager-origin activation and OS Shell-origin focus changes. It is a request, not a focus commit.

### 2.6 FocusTransitionOutcome

Immutable fields:
- policy_owner and focus_generation;
- exact request_id and request_fingerprint;
- requester_owner and requester_generation;
- target: FocusTargetRef;
- source_revision;
- scope_owner, scope_generation and scope_revision;
- existing FocusOutcomeKind outcome;
- reason.

Reusing FocusOutcomeKind preserves the established GRANTED/DENIED/DEFERRED/PREEMPTED/STALE semantic vocabulary. Generic outcome binding includes both source and scope freshness.

### 2.7 FocusRestorationToken

Immutable identifier-only fields:
- token_id;
- focus_owner and focus_generation;
- previous_target: FocusTargetRef;
- previous_workspace: WorkspaceRef | None;
- scope_owner, scope_id and scope_generation;
- source_revision.

The token is bounded navigation state, not a capability, bearer credential, content snapshot or permission grant. Restoration always revalidates the exact target and scope; invalid tokens resolve to the current OS safe anchor.

## 3. Compatibility adapter semantics

- Existing WindowManager activate_window continues emitting FocusRequest(WindowRef, reason, source_revision).
- FocusPolicy integration wraps that legacy request as FocusTransitionRequest with a WINDOW FocusTargetRef and the current trusted scope snapshot identity.
- A generic FocusTransitionOutcome targeting WINDOW may be projected to the existing FocusOutcome after exact request/source/scope validation. The generic outcome remains the authoritative richer receipt; the compatibility projection does not erase or replace its scope/request evidence.
- A SHELL_SURFACE outcome is consumed by the OS Shell focus adapter and is never passed to WindowManager.apply_focus_outcome.
- Existing FocusRequest/FocusOutcome APIs and tests remain unchanged.

## 4. Import and ownership direction

runtime.spatial_contracts remains neutral value-only code. New types may refer only to other neutral shared value types already in the same module (WindowRef, WorkspaceRef and FocusOutcomeKind). No imports from WindowManager, Shell, InputRouter, PolicyModule, Presentation, Graph or hardware modules.

FocusPolicy consumes immutable WindowManager state and FocusScopeSnapshot. Shell owns Shell surface identity/lifecycle/scope. WindowManager owns WindowRef/window state. InputRouter owns normalized event routing and pointer capture. FocusPolicy alone owns keyboard focus arbitration/current target.

## 5. Exact D3E0B source/test allowlist

Allowed:
- Modify runtime/spatial_contracts.py additively with exactly the types and adapters in §2.
- Modify tests/test_spatial_contracts.py with pure validation/immutability/compatibility tests.
- Documentation, plan, status, acceptance record and indexes.

Read-only:
- runtime/window_manager_model.py, runtime/window_manager.py, runtime/window_manager_replay.py;
- tests/test_window_manager_model.py, tests/test_window_manager_runtime.py, tests/test_window_manager_replay.py;
- docs/SPATIAL_STATE_AND_FOCUS_CONTRACT.md, docs/WINDOW_MANAGER_ARCHITECTURE_CONTRACT.md and canonical owner matrix.

Forbidden:
- edits to existing FocusRequest/FocusOutcome fields or WindowManager reducers;
- runtime/focus_policy.py implementation (D3E1);
- runtime/inputrouting.py, runtime/display.py or PresentationSupervisor;
- Shell surface lifecycle/composition implementation;
- W4.12 Accessibility, W4.13 Input device/runtime integration;
- filesystem, persistence, IPC, process, network, compositor, display probe, device, kernel, VM/Guest or hardware.

## 6. D3E0B acceptance matrix

- Exact new FocusTargetKind/FocusTargetRef and WindowRef conversion compatibility.
- Exact FocusScopeKind/FocusScopeSnapshot with bounded unique target tuples and safe/preempt target validation.
- FocusTransitionIntent/Request binds request, requester, target, source revision and scope identity.
- FocusTransitionOutcome binds exact request/source/scope/policy generations and reuses existing FocusOutcomeKind.
- FocusRestorationToken is immutable identifier-only navigation state and can optionally bind WorkspaceRef.
- Shell surface target can never be converted into WindowRef.
- Existing shared focus contracts and WindowManager consumers remain source-compatible.
- No implementation owner, I/O, device, display or hardware behavior is added.

## 7. Evidence boundary

D3E0A is documentation-only scope review. D3E0B is a pure shared-value extension with selected in-memory tests only. Neither implements focus arbitration, Shell modal state, InputRouter, pointer capture, IME, accessibility or hardware behavior.
