# FocusPolicy Owner — W4.11-D3E0 Static Scope Review

**Gate:** W4.11-D3E0
**Decision:** REVIEW ACCEPTED — FocusPolicy implementation remains BLOCKED by shared target-contract gap
**Next:** W4.11-D3E1 — FocusPolicy pure software owner
**Legacy input migration:** W4.13, separate owner package
**Hardware/backend:** NOT AUTHORIZED

## 1. Static source findings

Reviewed:
- runtime/spatial_contracts.py FocusRequest, FocusOutcome and FocusOutcomeKind;
- runtime/window_manager_model.py activate_window, update_focus_policy_generation and apply_focus_outcome;
- runtime/window_manager.py focus request/outcome façade;
- runtime/window_manager_replay.py FakeFocusPolicy;
- runtime/inputrouting.py InputRouter;
- runtime/display.py DisplayBroker focus field;
- docs/SPATIAL_STATE_AND_FOCUS_CONTRACT.md, docs/SPATIAL_CANONICAL_OWNER_MATRIX.md, docs/SPATIAL_COMPONENT_CONTRACTS.md, docs/WINDOW_MANAGER_ARCHITECTURE_CONTRACT.md and docs/WINDOW_MANAGER_OWNER_INTEGRATION_READINESS.md;
- selected existing WindowManager focus tests.

Findings:
1. No canonical FocusPolicy runtime owner exists. Only a fake replay owner and shared FocusRequest/FocusOutcome value contracts exist.
2. WindowManager correctly separates window activation from keyboard focus. Activation emits a FocusRequest; apply_focus_outcome validates FocusPolicy owner, independent generation, exact target WindowRef and exact WindowManager source revision without mutating WindowManager state.
3. Existing shared FocusRequest/FocusOutcome target only WindowRef, which represents a WindowManager-owned window lifetime.
4. The accepted Spatial State & Focus contract explicitly requires keyboard focus to move to OS Shell surfaces such as SystemTray and to an OS safe focus anchor. SystemRail/SystemTray identities are owned by OS Shell, not WindowManager. The current FocusRequest/FocusOutcome cannot represent these targets without misusing WindowRef.
5. The accepted state contract specifies a bounded restoration token, modal focus scope and safe-anchor fallback, but runtime/spatial_contracts.py has no typed FocusTargetRef, FocusScopeSnapshot or FocusRestorationToken.
6. FocusRequest lacks a request ID/fingerprint/requester generation; source_revision alone does not provide a general cross-owner request identity for Shell-origin focus changes.
7. runtime/inputrouting.py is a legacy prototype with mutable _focus and _grab, and directly calls DisplayBroker.set_focus. DisplayBroker also retains mutable focus. Neither is accepted as canonical FocusPolicy.
8. Existing FocusOutcomeKind already distinguishes GRANTED, DENIED, DEFERRED, PREEMPTED and STALE. This enum is sufficient as a starting semantic set; the missing part is cross-owner target and scope identity.

## 2. Canonical ownership decision

FocusPolicy is the sole owner of actual global keyboard-focus arbitration and current keyboard-focus target.

It does NOT own:
- WindowRecord, window lifecycle, visibility, geometry or workspace membership (WindowManager);
- SystemRail/SystemTray/SystemRecovery surface identity, lifecycle or composition (OS Shell);
- pointer capture, pointer-stream leases, normalized keyboard/pointer/touch events or event queues (W4.13 InputRouter);
- Accessibility navigation cursor or semantic tree (W4.12);
- frame/LKG continuity or presentation attention (PresentationSupervisor).

FocusPolicy consumes immutable WindowManager target state and a trusted OS Shell focus-scope snapshot. It returns typed focus decisions; it never mutates WindowManager, Shell or InputRouter state.

## 3. Required D3E0A shared-contract prerequisite

D3E1 must not implement the FocusPolicy owner against WindowRef-only target identity. First add neutral shared focus-target contracts in a separate, explicitly reviewed spatial-contract extension.

D3E0A must review and freeze at least:
- FocusTargetKind: WINDOW and SHELL_SURFACE (the safe anchor is a Shell-owned focus target, not a fabricated WindowRef);
- FocusTargetRef: owner/id/generation/kind, with exact owner-scoped identity;
- FocusScopeKind and immutable FocusScopeSnapshot: scope owner/generation/revision, scope identity, eligible targets, allowed targets, blocking/modal state, preemption target and OS safe anchor;
- FocusTransitionRequest: request ID/fingerprint, requester owner/generation, source revision, exact FocusTargetRef, intent/reason and bounded replay identity;
- FocusTransitionOutcome: FocusPolicy owner/generation, exact request binding, source owner/generation/revision, target, outcome and reason;
- FocusRestorationToken: previous FocusTargetRef, prior scope identity/generation and source revision; identifier-only and never a capability;
- explicit adapter semantics for mapping WindowRef-backed FocusRequest/FocusOutcome to/from the new generic focus transition values without breaking existing W4.11 consumers.

The shared contract must preserve existing FocusRequest, FocusOutcome and FocusOutcomeKind compatibility. It must not import WindowManager, Shell, InputRouter or Policy implementations.

## 4. D3E1 arbitration semantics to freeze after D3E0A

- Exactly one active keyboard-focus target globally.
- Explicit user activation may request focus; hover, visual depth, opacity, attention and automatic prediction cannot steal a still-valid user focus.
- Target must be current-generation, visible/operable and owned by a trusted target owner.
- Window targets are validated against an immutable WindowManager snapshot: exact WindowRef, READY lifecycle, VISIBLE state, RUNNING App, active Workspace and current DisplayMapping.
- Shell targets are validated against the exact trusted Shell focus-scope snapshot.
- A blocking OS modal/critical scope preempts incompatible App focus to its declared preemption target. App modal scope cannot escape its authorized App scope or claim OS-global priority.
- Dismissing a scope restores the exact still-valid restoration target; otherwise fall back to the current OS safe focus anchor.
- FocusPolicy generation and internal state revision are distinct. Stale request, scope generation, owner generation or source revision must fail closed.
- Pointer capture remains InputRouter-owned and is never represented as keyboard focus.
- Focus decision, WindowManager activation, Shell composition and Presentation outcome remain separate commits.

## 5. Exact D3E0A / D3E0B / D3E1 sequencing

### W4.11-D3E1 — FocusPolicy pure software owner (NEXT)

Documentation-only design review. Freeze exact new spatial value types, import direction, backward compatibility and pure test allowlist. No code changes.

### W4.11-D3E1 — FocusPolicy pure software owner (BLOCKED)

After D3E0A acceptance, add only the accepted neutral types to runtime/spatial_contracts.py and selected tests/test_spatial_contracts.py coverage. Existing FocusRequest/FocusOutcome remain compatible.

### W4.11-D3E1 — FocusPolicy pure software owner (BLOCKED)

After D3E0B acceptance, implement runtime/focus_policy.py and tests/test_focus_policy.py. Consume immutable WindowManager and trusted Shell focus-scope snapshots; publish generic focus transition outcomes and compatibility projection for WindowManager. No InputRouter or DisplayBroker edits.

## 6. Exact future D3E1 boundary

Candidate allowlist after D3E0A/D3E0B acceptance:
- new runtime/focus_policy.py;
- new tests/test_focus_policy.py;
- read-only runtime/spatial_contracts.py, runtime/window_manager_model.py, runtime/window_manager.py, runtime/workspace_service.py;
- selected WindowManager focus tests;
- architecture, plan, status and acceptance records.

Explicitly excluded:
- runtime/inputrouting.py and runtime/display.py;
- Shell surface lifecycle/composition implementation;
- W4.12 Accessibility;
- W4.13 normalized input/device identity/replay and pointer capture;
- PolicyModule/capability policy changes;
- PresentationSupervisor, compositor, display devices, filesystem, IPC, process, kernel, VM/Guest or hardware.

Any need to alter WindowManager consumer schemas/reducers or the accepted A1/B focus semantics requires a separate scope review.

## 7. Evidence boundary

D3E0 is documentation/static-source review only. No FocusPolicy runtime or tests were added/executed. No legacy focus state was migrated. The D3E0A shared-contract gap is a deliberate implementation blocker, not a claim that the current WindowRef-only model already supports Shell focus targets.

## 8. D3E0B / D3E1 sequencing correction

The historical sections above describe the state at the time of the D3E0 review. The prerequisite sequence is now complete:

- D3E0A shared FocusTarget/FocusScope contract scope review: ACCEPTED.
- D3E0B neutral FocusTarget/FocusScope/FocusTransition/FocusRestorationToken implementation: ACCEPTED.
- D3E1 FocusPolicy pure software owner: implemented and accepted separately; see docs/FOCUS_POLICY_ARCHITECTURE.md and records/W4_11_D3E1_FOCUS_POLICY_ACCEPTANCE_2026-12-07.md.

The D3E1 owner does not edit InputRouter or DisplayBroker, does not integrate Shell lifecycle/composition, and does not claim cross-process or hardware behavior.
