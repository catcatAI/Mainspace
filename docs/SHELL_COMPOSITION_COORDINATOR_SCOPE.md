# Shell Composition Coordinator — W4.11-D3F0 Static Scope Review

**Gate:** W4.11-D3F0  
**Decision:** REVIEW ACCEPTED — implementation remains BLOCKED by a shared transaction/acknowledgement contract gap  
**Next:** W4.11-D3F0B — neutral shared contract extension  
**Hardware/backend:** NOT AUTHORIZED

## 1. Static source findings

Reviewed the following source and contracts read-only:

- runtime/spatial_contracts.py: WindowProjection, WindowProjectionAck, WindowProjectionOutcome, DisplayMappingRef, FocusScopeSnapshot and shared owner identities;
- runtime/window_manager.py: WindowManagerService snapshot, per-operation projections, _update_result and validate_window_projection;
- runtime/window_manager_model.py: WindowManagerState, composition eligibility and projection source state;
- runtime/display_mapping.py: immutable logical mapping snapshots and mapping generations;
- runtime/focus_policy.py: sole keyboard-focus owner and Shell FocusScopeSnapshot input boundary;
- runtime/presentation_supervisor.py: per-App SceneFrame queue, last-known-good promotion, prepared asset leases and SystemShellSurface;
- runtime/scene.py and runtime/presentation.py: SceneGraph, SceneFrame, DrawCommand, Rect and semantic metadata;
- runtime/display.py and runtime/inputrouting.py: legacy DisplayBroker/Surface and InputRouter focus/capture state, read-only only;
- docs/SPATIAL_CANONICAL_OWNER_MATRIX.md, docs/SPATIAL_COMPOSITION_COORDINATE_AND_OWNERSHIP_CONTRACT.md, docs/SPATIAL_STATE_AND_FOCUS_CONTRACT.md, docs/SPATIAL_ACCESSIBILITY_AND_PRIVACY_CONTRACT.md, docs/SPATIAL_VISIBILITY_AND_MOTION_POLICY.md, docs/WINDOW_MANAGER_ARCHITECTURE_CONTRACT.md, docs/WINDOW_MANAGER_RUNTIME_RELEASE_GATE.md, docs/WINDOW_MANAGER_OWNER_INTEGRATION_READINESS.md and docs/WINDOW_MANAGER_G2_REPLAY_MODEL.md.

### Findings

1. No canonical Shell Composition Coordinator runtime exists. The accepted owner matrix assigns WorkspaceCanvas composition membership and Shell surface placement to OS Shell Composition Coordinator. SystemRail/SystemTray lifecycle and identity remain OS Shell-owned; source services retain their own canonical data.

2. WindowManager publishes immutable per-window WindowProjection values. A projection contains Shell owner ID, WindowManager owner ID/generation, exact WindowRef, WindowManager source revision, AppInstanceRef, WorkspaceRef, LogicalRect (which embeds DisplayMappingRef), lifecycle, visibility, App runtime state and a composition_eligible hint. It is an owner snapshot, not a compositor command and not a complete composition transaction.

3. WindowProjection has no transaction ID/fingerprint, no Shell owner generation, no composition revision, no batch boundary and no cross-owner freshness envelope. Per-window projections emitted by different WindowManager operations can therefore not, by themselves, prove that a complete multi-window candidate belongs to one atomic composition generation.

4. WindowProjectionAck contains only Shell owner ID, WindowRef, WindowManager source revision, outcome and reason. WindowManagerService.validate_window_projection checks Shell owner equality, exact current WindowManager state revision and that the WindowRef still exists. It does not validate Shell owner generation, composition revision, transaction identity/fingerprint, mapping generation, the full projection payload or an atomic multi-window commit. The current acknowledgement is a compatibility check, not a complete Shell transaction receipt.

5. WindowManagerService._update_result may return only the changed WindowRef projections for a single-window operation; some owner-snapshot updates return all current windows. A Shell candidate must not assume that an arbitrary returned tuple is a complete composition snapshot. It must stage a coherent set from one immutable WindowManager source revision and reject missing/stale/mixed-revision entries.

6. DisplayMappingRef is embedded in each LogicalRect, so exact mapping generation can be checked per projection. The canonical spatial contract nevertheless requires render/layout, hit bounds and semantic bounds to publish against one compatible mapping generation. The current projection/ack types do not bind the complete candidate to that generation. The first Shell owner slice must be explicitly single-display/single-mapping per transaction; cross-display atomic moves require a later contract.

7. SceneGraph is a bounded deterministic scene-tree planner. It emits SceneFrame/DrawCommand with local z_index, opacity, visibility, clipping and optional semantic metadata. It does not own Shell placement, global z-order bands, hit-test routing, DisplayMapping transactions, modal scope or cross-owner semantic publication. SceneGraph compilation is not a Shell composition commit.

8. PresentationSupervisor owns per-Application SceneFrame submission queues, asset preparation, last-known-good frames, fallback state and frame promotion. Its SystemShellSurface is a generic system status/recovery message surface, not SystemRail/SystemTray or a Shell composition owner. PresentationSupervisor does not own WindowRef placement, global z-order, keyboard focus, Shell modal state or semantic navigation. Shell composition and frame/LKG promotion must remain separate commits.

9. FocusPolicy remains the sole keyboard-focus arbitration owner. Shell may own its surface catalog and publish a trusted FocusScopeSnapshot; it may not write keyboard focus itself. Accessibility owns semantic tree/navigation cursor. Shell may coordinate geometry/bounds references but must not become a second semantic-tree or accessibility-cursor owner.

10. DisplayBroker has legacy mutable focus and Surface/frame queues; InputRouter has legacy focus and pointer-grab state. Neither is accepted as Shell Composition, DisplayMapping or FocusPolicy authority. Both remain read-only and excluded from this work package.

## 2. Canonical ownership decision

Shell Composition Coordinator is the sole owner of the composed OS Shell projection for a committed composition revision:

- WorkspaceCanvas membership and placement of WindowRef-backed App surfaces;
- OS-owned SystemRail/SystemTray/SystemRecovery surface placement and visibility/composition state;
- semantic z-order bands and modal occlusion/clip policy within the Shell composition domain;
- immutable composed layout/hit-bound references tied to exact DisplayMapping generation;
- publication of a trusted Shell focus-scope snapshot to FocusPolicy;
- transaction staging, freshness validation, atomic composition publication and rollback to the prior valid composition snapshot.

It does NOT own:

- WindowRecord, App lifecycle, WindowRef identity, Workspace identity or DisplayMapping identity;
- actual keyboard focus (FocusPolicy);
- pointer capture or normalized event routing (InputRouter / W4.13);
- Accessibility semantic tree, navigation cursor or assistive action authority (W4.12);
- App SceneFrame/LKG/resource leases (PresentationSupervisor);
- Notification records, Conversation records, file content, capability grants or privacy consent;
- physical display, compositor backend, GPU, driver, kernel or device lifecycle.

## 3. Required transaction model

The first software owner must treat a Shell composition update as one immutable candidate, not as a sequence of independently visible per-window mutations.

Minimum candidate bindings:

- unique transaction ID and canonical fingerprint;
- Shell owner ID and Shell owner generation;
- WindowManager owner ID and WindowManager owner generation;
- exact WindowManager source revision;
- exact DisplayMappingRef for the single-display transaction;
- immutable, bounded WindowProjection tuple from that same source revision and mapping;
- explicit semantic composition policy version and modal/surface catalog revision;
- no untrusted App-supplied z-order priority or OS-surface identity.

Before publication, validate every projection against the same source owner/generation/revision, exact WindowRef and AppInstanceRef generation, WorkspaceRef membership, mapping identity/generation, lifecycle/visibility/runtime eligibility and the Shell owner's accepted surface/modal policy. Reject the whole candidate on stale, missing, duplicate, mixed-revision, mixed-mapping, unauthorized or over-capacity input. Never publish a partially accepted window set.

A committed Shell composition revision is independent from WindowManager source revision, DisplayMapping generation, FocusPolicy generation and PresentationSupervisor frame generation.

### 3.1 Z-order, modal and clip policy

- Use semantic owner-controlled bands/classes, not arbitrary App-controlled global z_index.
- OS critical/recovery surfaces remain OS-owned, non-coverable and policy-controlled.
- SystemRail and SystemTray remain distinct OS surfaces. Tray placement/visibility may change without destroying Rail identity.
- Ordinary App windows may be ordered within the permitted App/workspace domain; they cannot cover or impersonate OS-owned surfaces.
- Modal scopes are validated against OS Shell policy and published as FocusScopeSnapshot. FocusPolicy performs actual keyboard-focus preemption; InputRouter independently applies modal pointer-routing/capture cancellation under W4.13.
- Clip and hit-bound geometry are computed from logical layout and exact mapping generation. Animation, opacity, parallax and visual depth never move authoritative hit regions.
- Ambiguous overlap, stale mapping or unknown surface ownership rejects the candidate or retains the prior composition; it must not guess by render order.

Exact numeric band values, z-order tokens, geometry breakpoints and modal timeout values remain OPEN. The implementation must use typed semantic categories, not invented numeric defaults.

### 3.2 Accessibility and privacy boundary

Shell owns composition geometry and may carry opaque semantic projection references/version metadata. Accessibility owns the semantic tree and navigation cursor. Until W4.12 publishes a typed semantic projection contract, D3F1 must not fabricate semantic node identities, labels or action authority.

D3F1 may carry only non-content structural metadata. It must not read App content, notification payloads, conversation messages or attachment bytes. Privacy/classification/consent generation is not currently supplied as a typed runtime owner snapshot; therefore D3F1 must not claim privacy transaction enforcement. The full atomic render/hit/semantic/privacy transaction remains blocked for later owner integration.

### 3.3 Presentation handoff

Shell Composition publishes an immutable committed composition snapshot and an explicit handoff reference. It does not call PresentationSupervisor.submit_frame directly and does not claim physical visibility. PresentationSupervisor continues to accept per-App SceneFrame candidates and owns LKG/resource promotion. A later integration package must define the adapter that translates a committed Shell projection into Presentation inputs without merging the two owners.

## 4. Shared-contract prerequisite

D3F0A has accepted and frozen the additive neutral values in docs/SHELL_COMPOSITION_TRANSACTION_CONTRACT_SCOPE.md and records/W4_11_D3F0A_SHELL_COMPOSITION_TRANSACTION_SCOPE_ACCEPTANCE_2026-12-07.md while preserving WindowProjection and WindowProjectionAck positional compatibility.

The D3F0B shared contract is limited to:
- SHELL_COMPOSITION_CONTRACT_VERSION = shell-composition/1;
- ShellCompositionOutcome;
- ShellCompositionTransactionRef;
- ShellCompositionAck.

The transaction reference binds Shell owner generation, surface-catalog and composition-policy revisions; WindowManager owner generation/source revision/active Workspace; and exact DisplayMappingRef plus DisplayMapping provider owner generation/revision. D3F1 derives the complete deterministic per-display projection set from one immutable WindowManagerState and one exact available DisplayMappingSnapshot; arbitrary partial WindowProjection tuples are not accepted as complete input.

The transaction fingerprint uses canonical SHA-256; Shell transaction sequence is monotonic per Shell owner generation; bounded replay prevents stale re-execution; composition_revision is independent from source and mapping revisions. Full field order, validation and replay semantics are frozen in the D3F0A contract scope.

This shared contract is not a capability, semantic tree, compositor command or cross-process protocol. Existing WindowProjectionAck remains a compatibility acknowledgement. WindowManagerService.validate_window_projection does not accept ShellCompositionAck; a separately reviewed WindowManager consumer adapter is required before bidirectional integration.

## 5. Exact sequencing

### W4.11-D3F0 — Shell Composition Coordinator scope review (ACCEPTED)

Documentation/static-source review only. No code or tests changed. This review identifies the missing transaction/ack contract and freezes the owner boundary above.

### W4.11-D3F0A — ShellComposition transaction contract scope review (ACCEPTED)

Accepted the exact transaction/ack fields, complete per-display projection derivation from WindowManagerState, exact DisplayMappingSnapshot binding, SHA-256 fingerprint, replay/atomicity semantics, legacy compatibility and D3F0B allowlist. Full scope: docs/SHELL_COMPOSITION_TRANSACTION_CONTRACT_SCOPE.md; acceptance: records/W4_11_D3F0A_SHELL_COMPOSITION_TRANSACTION_SCOPE_ACCEPTANCE_2026-12-07.md.

### W4.11-D3F0B — ShellComposition shared contract extension (NEXT)

Add only SHELL_COMPOSITION_CONTRACT_VERSION, ShellCompositionOutcome, ShellCompositionTransactionRef and ShellCompositionAck to runtime/spatial_contracts.py plus selected pure spatial-contract tests. Preserve existing WindowProjection and WindowProjectionAck constructors/import compatibility.

### W4.11-D3F1 — Shell Composition Coordinator pure software owner (BLOCKED)

After D3F0B acceptance, add runtime/shell_composition.py, tests/test_shell_composition.py and docs/SHELL_COMPOSITION_ARCHITECTURE.md. Consume immutable WindowManagerState and DisplayMappingSnapshot, derive the complete per-display projection set, validate the D3F0B transaction reference, compute its canonical fingerprint, apply bounded replay and atomically promote in-memory state. No WindowManager consumer adapter, PresentationSupervisor, InputRouter, Accessibility or hardware integration.

### W4.11-D3G — App lifecycle adapter (BLOCKED)

Separate scope review for a narrow generation-bound GraphApplicationSupervisor instance snapshot/event adapter. Do not use broad snapshot paths that read host process telemetry; WindowManager must not start/stop Apps.

### W4.11-D3H — Cross-owner integration replay (BLOCKED)

Only after Workspace, DisplayMapping, Capability Policy, FocusPolicy, Shell Composition and App lifecycle owners are accepted. W4.12 Accessibility and W4.13 Input remain separately gated. Use actual software owner adapters and verify rollback, generation fencing, privacy, focus/modal and presentation handoff. Platform/hardware remains separately gated.

## 6. Exact D3F0A / D3F0B / D3F1 boundary

D3F0A review allowlist (completed):
- read-only runtime/spatial_contracts.py, runtime/window_manager.py, runtime/window_manager_model.py;
- read-only runtime/display_mapping.py, runtime/focus_policy.py, runtime/presentation_supervisor.py, runtime/scene.py, runtime/presentation.py;
- read-only runtime/display.py and runtime/inputrouting.py for legacy conflict verification;
- the architecture/owner/focus/accessibility/visibility contracts listed in §1;
- plans/MAINSPACE_MASTER_EXECUTION_PLAN.md and plans/MAINSPACE_WINDOW_MANAGER_PLAN.md;
- docs/README.md and records/README.md.

D3F0B implementation candidate allowlist (authorized after D3F0A acceptance):
- runtime/spatial_contracts.py additive neutral types only;
- tests/test_spatial_contracts.py selected pure in-memory cases;
- docs/SPATIAL_OWNER_CONTRACTS.md and relevant plan/status/acceptance/index records.

D3F1 implementation candidate allowlist after D3F0B acceptance:
- new runtime/shell_composition.py;
- new tests/test_shell_composition.py;
- read-only runtime/spatial_contracts.py, runtime/window_manager.py, runtime/window_manager_model.py, runtime/display_mapping.py, runtime/focus_policy.py, runtime/scene.py;
- architecture, plan, status and acceptance records.

Explicit exclusions for all three slices:
- runtime/inputrouting.py, runtime/display.py, runtime/presentation_supervisor.py are read-only; no edits or direct wiring;
- no WindowManager reducer/schema mutation beyond a separately reviewed consumer adapter;
- no Accessibility runtime, semantic-tree ownership, IME, notification/content service, privacy/consent authority or App process lifecycle integration;
- no compositor, rasterizer integration, physical display, GPU, DRM/KMS, driver, kernel, VM/Guest, filesystem, IPC, process, network or hardware operations.

Any need to change the accepted A1/B/C/F semantics, shared owner schemas or exact allowlist requires a new scope review before implementation.

## 7. Evidence boundary

D3F0 is documentation/static-source review only. D3F0A is an additional documentation/static-source contract scope review. No Shell Composition runtime or tests were added/executed. No real Shell surface lifecycle was migrated. PresentationSupervisor, SceneGraph, DisplayBroker and InputRouter were not modified. The transaction/ack gap is a deliberate D3F1 blocker, not a claim that the existing per-window projection is already an atomic Shell composition protocol.
