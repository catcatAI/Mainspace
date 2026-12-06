# ShellComposition Transaction Contract — W4.11-D3F0A Scope Review

**Gate:** W4.11-D3F0A  
**Decision:** ACCEPTED — contract shape and exact D3F0B allowlist frozen  
**Next:** W4.11-D3F0B — neutral shared contract extension  
**Maturity:** design/scope only; no runtime implementation  
**Hardware/backend:** NOT AUTHORIZED

## 1. Review purpose

D3F0 established that WindowProjection is a per-window immutable value and WindowProjectionAck is a legacy per-window compatibility receipt. Neither value describes a complete, version-fenced Shell composition transaction.

D3F0A freezes the smallest additive neutral contract needed before implementing the Shell Composition Coordinator. The contract must bind one immutable WindowManager source snapshot, one exact DisplayMapping snapshot, one Shell owner generation/policy snapshot and one atomic in-memory composition commit.

The contract is not a permission, signature, compositor command, physical presentation acknowledgement or cross-process transaction protocol.

## 2. Canonical input model

### 2.1 Do not accept arbitrary projection tuples as complete snapshots

WindowManagerService._update_result can return only changed windows for some operations. Therefore a tuple of WindowProjection values is not inherently a complete source snapshot.

D3F1 must consume:
- one immutable WindowManagerState snapshot;
- one immutable DisplayMappingSnapshot for the exact target DisplayMappingRef;
- one current Shell Composition owner snapshot (Shell owner generation, surface-catalog revision and composition-policy revision).

From the complete WindowManagerState.windows tuple, D3F1 derives a deterministic projection tuple for exactly one DisplayMappingRef. Include every WindowRecord whose LogicalRect.mapping equals that mapping, including hidden, minimized, non-active-workspace, preparing and otherwise ineligible records. Sort deterministically by WindowRef identity. An empty per-display set is valid.

This makes the candidate complete relative to the supplied immutable WindowManagerState, rather than trusting a caller-supplied partial projection tuple. WindowManagerState and DisplayMappingSnapshot must arrive through a trusted in-process owner adapter; their owner IDs/generations are identity and freshness bindings, not authentication or capabilities. No signature or cryptographic provenance is claimed. The Shell owner still cannot prove that the supplied WindowManagerState is the latest live state; it can only fence its owner generation and non-regressing source revision. Cross-owner atomic locking is not claimed.

### 2.2 Single-display transaction

One transaction binds exactly one DisplayMappingRef and its matching DisplayMappingSnapshot:
- mapping owner ID must equal WindowManagerState.display_owner;
- the exact DisplayMappingRef must exist in WindowManagerState.mappings;
- DisplayMappingSnapshot.ref must equal that exact reference;
- DisplayMappingSnapshot.available must be true;
- transaction mapping-owner generation and provider revision must exactly equal the supplied DisplayMappingSnapshot values;
- every derived WindowProjection.geometry.mapping must equal the transaction mapping reference.

A candidate containing multiple mappings is never merged. A cross-display move is represented by separately staged per-display transactions and is not globally atomic in D3F1. Cross-display atomic handoff requires a later shared multi-display transaction contract.

### 2.3 Complete source projection rules

For each derived projection:
- Shell owner ID, WindowManager owner ID/generation and source revision must match the transaction reference and supplied WindowManagerState;
- WindowRef owner must equal WindowManager owner;
- AppInstanceRef and WorkspaceRef remain opaque exact identities from WindowManagerState;
- geometry must carry the exact transaction DisplayMappingRef;
- composition_eligible must be recomputed from WindowManagerState.is_composition_eligible(ref), never trusted from an external hint;
- no duplicate WindowRef is permitted.

All windows for the target mapping are included, even when composition_eligible is false. Shell may compose only eligible App surfaces, but hidden/inactive records remain represented in the source snapshot so omission cannot be confused with deletion.

The first D3F1 implementation has a fixed maximum of 64 per-display WindowProjection values, matching the default WindowManager model capacity. If a custom WindowManager state exceeds this limit, fail closed with a capacity result; do not truncate.

## 3. D3F0B neutral shared types

Add only the following values to runtime/spatial_contracts.py. The module remains standard-library-only and imports no owner implementation.

### 3.1 SHELL_COMPOSITION_CONTRACT_VERSION

Constant: shell-composition/1. This is additive and does not change SPATIAL_CONTRACT_VERSION (spatial/1).

### 3.2 ShellCompositionOutcome

Typed outcomes:
- COMMITTED — a new complete candidate was atomically promoted by the in-memory Shell owner;
- DUPLICATE — exact transaction retry; return the original committed composition revision;
- REJECTED — malformed, inconsistent, foreign or policy-invalid candidate;
- STALE — source, mapping, Shell policy, owner generation or transaction sequence regressed;
- UNAVAILABLE — exact DisplayMapping snapshot is unavailable or the owner cannot safely compose;
- BACKPRESSURE — bounded candidate/receipt capacity prevents admission.

No outcome claims that pixels were rendered or physically visible.

### 3.3 ShellCompositionTransactionRef

Frozen, slotted, positional fields in this exact order:

1. contract_version: str
2. transaction_id: str
3. transaction_sequence: int
4. idempotency_key: str
5. fingerprint: str
6. shell_owner: str
7. shell_owner_generation: int
8. window_owner: str
9. window_owner_generation: int
10. source_revision: int
11. display_mapping: DisplayMappingRef
12. display_mapping_owner_generation: int
13. display_mapping_revision: int
14. active_workspace: WorkspaceRef | None
15. surface_catalog_revision: int
16. composition_policy_revision: int

Validation:
- all identity strings are non-empty and within the shared 256-byte identifier limit;
- contract_version equals shell-composition/1;
- transaction_sequence, Shell/WindowManager/DisplayMapping owner generations, DisplayMapping provider revision, surface-catalog revision and composition-policy revision are positive integers (booleans rejected);
- source_revision is a non-negative integer (booleans rejected; initial empty WindowManager revision 0 is valid);
- fingerprint is exactly 64 lowercase hexadecimal characters (SHA-256);
- display_mapping is a DisplayMappingRef;
- active_workspace is WorkspaceRef or None.

transaction_sequence is a strictly increasing Shell-owner-generation sequence shared across all displays. Gaps are allowed. Shell owner generation changes require a new owner instance; generation hot-swap is not supported.

### 3.4 ShellCompositionAck

Frozen, slotted fields:
- transaction: ShellCompositionTransactionRef
- composition_revision: int
- outcome: ShellCompositionOutcome
- reason: str

composition_revision is a non-negative integer. COMMITTED and DUPLICATE require a positive revision; REJECTED, STALE, UNAVAILABLE and BACKPRESSURE may report zero for an owner with no committed composition yet, or the latest unchanged revision. The exact transaction reference is echoed unchanged.

This is a Shell transaction receipt. It is not yet accepted by WindowManagerService.validate_window_projection; that method only accepts the legacy WindowProjectionAck. A separately reviewed WindowManager consumer adapter is required before claiming bidirectional cross-owner acknowledgement.

### 3.5 Compatibility

Do not modify, reorder, rename or remove any existing field or positional constructor in:
- WindowProjection;
- WindowProjectionAck;
- WindowProjectionOutcome;
- DisplayMappingRef;
- LogicalRect;
- FocusScopeSnapshot.

Do not change SPATIAL_CONTRACT_VERSION. Preserve existing imports/re-exports in runtime/window_manager_model.py, runtime/window_manager.py and runtime/window_manager_replay.py. The new ShellComposition types are exported additively from runtime.spatial_contracts.__all__.

## 4. Fingerprint and replay semantics

D3F1 computes the fingerprint itself from the complete candidate; callers do not get to assert that a partial tuple is complete.

Canonical fingerprint input includes:
- contract version, transaction ID, sequence and idempotency key;
- Shell owner ID/generation, surface-catalog revision and composition-policy revision;
- WindowManager owner ID/generation/source revision and active WorkspaceRef;
- exact DisplayMappingRef, DisplayMapping owner generation and provider revision;
- the deterministically sorted complete per-display WindowProjection values, including AppInstanceRef, WorkspaceRef, logical geometry, lifecycle, visibility, App runtime state and recomputed composition_eligible.

Canonical encoding: UTF-8 JSON, sorted object keys, compact separators, ensure_ascii false, SHA-256 lowercase hexadecimal. No file, database, network or subprocess is used.

Replay rules:
1. Exact retained transaction identity/fingerprint returns DUPLICATE with the original composition_revision and performs no second promotion.
2. Reuse of a retained transaction_id or idempotency_key with a different fingerprint is REJECTED.
3. A sequence at or below the Shell owner-generation high-water mark without an exact retained receipt is STALE and never re-executed.
4. New sequences must be strictly greater than the high-water mark; gaps are allowed.
5. Receipts are bounded to 256. The high-water mark remains after old receipt eviction, so an evicted old sequence can never execute again. Idempotency-key collision detection applies within the retained receipt window; an expired key paired with a new higher sequence is a new transaction by definition.
6. Owner-generation rotation resets the sequence/replay domain and requires constructing a new Shell Composition owner. No persistence or restart recovery is claimed.

WindowManager source revision and DisplayMapping provider revision/generation must not regress relative to the last accepted snapshot for their owner generation. The same WindowManager source revision may be used for multiple different display transactions. A DisplayMapping generation change requires a fresh matching DisplayMappingSnapshot.

## 5. Atomicity, revisions and failure semantics

- ShellComposition owns one global monotonically increasing composition_revision across its committed display snapshots.
- A new accepted transaction stages the entire immutable candidate, validates every projection and owner/policy binding, then promotes the candidate and increments composition_revision exactly once under the Shell owner's in-process lock.
- Any failure leaves the previous committed composition snapshot and composition_revision unchanged.
- No per-window partial publication.
- No callbacks or external owner calls under the Shell owner lock.
- A committed result means only that the Shell Composition in-memory owner accepted that exact source snapshot and promoted it. It does not mean WindowManager remained unchanged during the operation, pixels were rendered, PresentationSupervisor promoted an App frame, or a physical display showed the result.
- A newer WindowManager state can exist immediately after a snapshot is supplied. The next transaction must supersede it; no cross-owner lock or distributed atomicity is implied.
- composition_revision is independent from WindowManager source revision, DisplayMapping provider revision/generation, FocusPolicy generation and PresentationSupervisor frame generation.
- D3F1 may publish a FocusScopeSnapshot derived from its accepted Shell surface/modal catalog, but FocusPolicy remains the sole keyboard-focus arbiter.

## 6. Shell policy and surface bindings

surface_catalog_revision binds the exact OS-owned Shell surface catalog used to stage the transaction. composition_policy_revision binds the exact semantic z-order/modal/clip policy used to stage it. Both must match the current Shell owner snapshot at commit.

SystemRail, SystemTray and SystemRecovery remain OS-owned surfaces. App projections cannot create, impersonate, rename or reorder OS surfaces. Numeric z-order values and geometry breakpoints remain OPEN; D3F1 uses typed semantic bands/classes only.

Accessibility semantic-tree identities, privacy/consent generations and content classification are not present in the current shared runtime schemas. D3F1 must not fabricate them or claim a render/hit/semantic/privacy atomic transaction. W4.12 and later privacy owner integration remain separate gates.

## 7. Exact work-package boundaries

### W4.11-D3F0A — contract scope review (ACCEPTED)

Documentation/static-source review only. No runtime or tests changed.

### W4.11-D3F0B — shared contract extension (NEXT)

Exact implementation allowlist:
- runtime/spatial_contracts.py: add only SHELL_COMPOSITION_CONTRACT_VERSION, ShellCompositionOutcome, ShellCompositionTransactionRef and ShellCompositionAck; update __all__;
- tests/test_spatial_contracts.py: add pure in-memory tests for exact field validation, enum stability, acknowledgement revision/outcome invariants, immutability, standard-library-only imports, additive exports and unchanged legacy positional constructors;
- docs/SPATIAL_OWNER_CONTRACTS.md: document the new neutral transaction/ack values and compatibility rules;
- plans/MAINSPACE_MASTER_EXECUTION_PLAN.md, plans/MAINSPACE_WINDOW_MANAGER_PLAN.md, PROJECT_STATUS.md, this acceptance record and relevant README indexes.

Explicitly read-only during D3F0B: runtime/window_manager.py, runtime/window_manager_model.py, runtime/window_manager_replay.py, runtime/display_mapping.py, runtime/focus_policy.py, runtime/presentation_supervisor.py, runtime/scene.py, runtime/presentation.py, runtime/display.py and runtime/inputrouting.py.

D3F0B must not implement ShellComposition runtime, candidate fingerprinting, replay owner state, WindowManager consumer validation or any integration.

### W4.11-D3F1 — Shell Composition Coordinator pure software owner (BLOCKED)

After D3F0B acceptance, add only:
- runtime/shell_composition.py;
- tests/test_shell_composition.py;
- docs/SHELL_COMPOSITION_ARCHITECTURE.md;
- D3F1 acceptance record and relevant plan/status/index updates.

D3F1 consumes immutable WindowManagerState and DisplayMappingSnapshot inputs, derives the complete per-display projection set, validates the transaction reference, computes the canonical fingerprint, performs bounded replay and atomic in-memory promotion, and publishes the Shell-owned FocusScopeSnapshot. It does not edit WindowManager, DisplayMapping, FocusPolicy, PresentationSupervisor, SceneGraph, InputRouter, DisplayBroker or Accessibility.

A separate future consumer-adapter scope is required before WindowManager can validate ShellCompositionAck. Cross-display atomic moves, Presentation handoff, semantic-tree publication, privacy generation enforcement, InputRouter integration and hardware/backend remain later gates.

## 8. Explicit exclusions

No filesystem/persistence, IPC, process, network, subprocess, timers, physical display probing, compositor, rasterizer, GPU, DRM/KMS, driver, kernel, VM/Guest, hardware, InputRouter, DisplayBroker, PresentationSupervisor or Accessibility implementation changes.

## 9. Acceptance evidence

D3F0A is a design/scope acceptance only. It freezes the exact additive contract shape and D3F0B/D3F1 allowlists. No code or tests changed/executed. No runtime behavior, cross-owner atomicity, rendering or physical visibility claim is made.
