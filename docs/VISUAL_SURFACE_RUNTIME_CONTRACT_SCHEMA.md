# Visual Surface Runtime Contract Schema

**Contract:** visual-surface/1  
**Work package:** W4.15-A3.12.13  
**Status:** ACCEPTED — schema/API freeze; one neutral Runtime contract module is implementation-ready  
**Date:** 2026-12-08  
**Parents:** docs/COMPOSITOR_CROSS_DOMAIN_BINDING_CONTRACT.md §§12–19; docs/SHELL_VISUAL_CATALOG_AND_CRITICAL_MANIFEST_API_CONTRACT.md; docs/W4_15_SHELL_VISUAL_CONTRACT_AND_ASSEMBLY_LIFECYCLE_DESIGN.md.

## 1. Module and dependency boundary

Implement exactly one new module: `runtime/visual_surface_contracts.py`.

Allowed imports:
- Python standard library;
- existing immutable identities/geometry from `runtime.spatial_contracts`;
- existing pure semantic source schema `SemanticSourceRef` from `runtime.accessibility_semantic_tree`.

Forbidden imports:
- Shell/WindowManager/DisplayMapping/Presentation/Graph supervisor implementations;
- InteractionScene owner or projection adapter;
- compositor/rasterizer/resource ledger;
- filesystem/CAS/network/display/device APIs;
- MainspaceRuntimeAssembly.

The module is a pure immutable schema/validator. It owns no current state, revision allocation, Gate, resource lease, callback, I/O or lifecycle.

The existing `InteractionTargetRef` and `InteractionTargetKind` are already neutral values in `runtime.spatial_contracts`; reuse them. Do not import them from `runtime.interaction_scene`.

## 2. Shared identity types

### 2.1 VisualSurfaceRef

Fields:
- `owner_id: str`
- `owner_generation: uint64-positive`
- `surface_id: str`
- `generation: uint64-positive`

The full identity is all four fields. No field is inferred from application_id, WindowRef or insertion order. The surface generation never wraps/reuses within its owner generation. String identifiers follow the existing 256 UTF-8-byte shared spatial identity bound.

### 2.2 VisualSurfaceOwnerBinding

A descriptor binds exactly one owner form:
- App-owned: exact `AppInstanceRef`;
- Shell-owned: exact `VisualSurfaceRef.owner_id/owner_generation` plus Shell owner identity.

For App-owned entries, `VisualSurfaceRef.owner_id` and owner_generation must match AppInstanceRef.owner_id/generation. For Shell-owned entries, AppInstanceRef is absent. App-owned entries may not declare system kind/band/criticality/failsafe/action authority.

### 2.3 Existing shared references (reuse unchanged)

- optional `WindowRef` for window-bound app surfaces;
- exact `DisplayMappingRef`, mapping provider owner generation and mapping revision;
- `LogicalRect` for bounds and clips;
- `ShellCompositionTransactionRef` for the exact upstream source transaction;
- `FocusScopeSnapshot` for exact Shell focus scope;
- `InteractionTargetRef` for input projection binding;
- `SemanticSourceRef` for semantic provenance.

No duplicate AppInstanceRef, WindowRef, DisplayMappingRef, Shell transaction or SemanticSourceRef type is introduced.

## 3. Enums and fixed policy values

### 3.1 VisualSurfaceKind

Exactly:
- BACKDROP
- APP_WINDOW
- APP_NONWINDOW
- APP_POPUP
- SYSTEM_CHROME
- SYSTEM_STATUS
- SYSTEM_MODAL
- SYSTEM_RECOVERY
- SYSTEM_SECURITY

Kind/band/owner combinations follow A3.3 visual-bands-v1. No caller-defined rank.

### 3.2 VisualBand

Exactly:
- BACKDROP (rank 0)
- APP_CONTENT (rank 100)
- APP_FLOATING (rank 200)
- SYSTEM_CHROME (rank 300)
- SYSTEM_MODAL (rank 400)
- SYSTEM_RECOVERY (rank 500)
- SYSTEM_SECURITY (rank 600)

The registry is a module constant `VISUAL_BAND_REGISTRY_VERSION = "visual-bands-v1"`; rank values are immutable constants. Runtime policy cannot override them.

### 3.3 Other enums

- `VisualOwnerDomain`: APP, SHELL
- `VisualCriticality`: OPTIONAL, REQUIRED_WHEN_ACTIVE, ALWAYS_REQUIRED
- `VisualFailureAction`: REJECT_CANDIDATE, INVALIDATE_OUTPUT, SHELL_FAILSAFE
- `VisualVisibility`: VISIBLE, HIDDEN, MINIMIZED
- `VisualBlendMode`: SOURCE_OVER, SOURCE, MULTIPLY, SCREEN (initial schema identifiers; actual compositor support is a separate capability check)
- `RequiredSurfaceState`: ALWAYS, WHEN_ACTIVE
- `VisualCatalogStatus`: VALID, UNAVAILABLE (validation receipt vocabulary only; no runtime owner state)

Unknown enum values reject; no string-to-enum permissive fallback.

## 4. Immutable content references

### 4.1 AppFrameContentRef

Fields:
- exact `AppInstanceRef`;
- positive uint64 `frame_source_revision`;
- non-empty bounded `frame_id`;
- lowercase SHA-256 `content_fingerprint`;
- positive finite logical extent width/height;
- exact coordinate-space ID.

It does not embed a mutable SceneFrame, path, callback or decoded buffer. FramePublicationAuthority owns the immutable SceneFrame and exact publication envelope. The visual surface only references that publication.

### 4.2 SystemVisualModelRef

Fields:
- exact Shell owner ID/generation;
- non-empty model ID;
- positive model revision;
- lowercase SHA-256 content fingerprint;
- non-empty resource bundle ID and positive generation;
- non-negative measured byte total;
- semantic model version.

This is a reference to a separately immutable, prevalidated model. It does not embed raw strings, images, glyphs or callback providers.

### 4.3 Surface content union

A descriptor contains exactly one of:
- AppFrameContentRef for APP-owned kinds;
- SystemVisualModelRef for Shell-owned system kinds;
- a typed immutable backdrop model reference for BACKDROP.

No app content may masquerade as system content. A content hash is integrity evidence, not identity or revision.

## 5. VisualSurfaceDescriptor

Required fields:
- `ref: VisualSurfaceRef`;
- `owner_domain: VisualOwnerDomain`;
- `app_instance: AppInstanceRef | None`;
- `window: WindowRef | None`;
- `kind: VisualSurfaceKind`;
- `source_owner_revision: uint64-nonnegative`;
- `display_mapping: DisplayMappingRef`;
- `display_mapping_owner_generation: uint64-positive`;
- `display_mapping_revision: uint64-positive`;
- `coordinate_space_id: str`;
- `bounds: LogicalRect`;
- `parent: VisualSurfaceRef | None`;
- `clips: tuple[LogicalRect, ...]`;
- `visibility: VisualVisibility`;
- `composition_eligible: bool`;
- `band: VisualBand`;
- `stack_sequence: uint64-positive`;
- `opacity_q16: int` in [0, 65535] (no float opacity);
- `blend_mode: VisualBlendMode`;
- `content: AppFrameContentRef | SystemVisualModelRef`;
- `semantic_source: SemanticSourceRef | None`;
- `interaction_target: InteractionTargetRef | None`;
- `active: bool`;
- `criticality: VisualCriticality`;
- `activation_revision: uint64-positive`;
- `failure_action: VisualFailureAction`.

Validation:
- all rectangles use the exact same DisplayMappingRef and coordinate_space_id;
- bounds are finite and positive; clips are finite, non-empty and within the descriptor's own bounds after parent/clip validation;
- parent refs resolve within the same candidate and owner generation; parent graph is acyclic and bounded by supplied limits;
- `stack_sequence` is unique across the complete candidate and never reused by the Shell owner;
- canonical order is ascending (fixed band rank, stack_sequence);
- AppInstanceRef/WindowRef/source revision/content ref must agree exactly with the matching WindowProjection where a window exists;
- APP_WINDOW and APP_NONWINDOW use APP_CONTENT; APP_POPUP uses APP_FLOATING; Shell domain only permits BACKDROP/SYSTEM_* kinds and their exact corresponding SYSTEM bands;
- APP domain must have OPTIONAL criticality and REJECT_CANDIDATE failure action; no OS failsafe or privileged action target;
- Shell critical entries require typed semantic and interaction requirements as declared by the required manifest;
- hidden/minimized surfaces remain in the tuple but do not contribute pixels; visibility is not deletion;
- manifest entries bind exact VisualSurfaceRef, expected kind, required state and active flag; active required entries must resolve to visible, composition-eligible descriptors;
- no duplicate VisualSurfaceRef or stack_sequence anywhere in the catalog (not merely within one band);
- inactive or hidden/minimized surfaces cannot be composition-eligible;
- every non-OPTIONAL Shell surface appears in the manifest; ALWAYS_REQUIRED entries cannot be inactive.

## 6. Manifest, policy, critical and failsafe values

### 6.1 RequiredSurfaceEntry / ShellRequiredSurfaceManifest

Each entry binds:
- stable manifest entry ID;
- exact VisualSurfaceKind;
- `RequiredSurfaceState`;
- semantic role/requirement ID;
- whether a semantic source is mandatory;
- whether an InteractionTargetRef is mandatory;
- expected criticality and failure action.

Manifest binds Shell mode ID, manifest version and an immutable tuple of entries. It is sorted canonically by stable entry ID; duplicate IDs/kinds under a conflicting requirement reject.

### 6.2 ShellVisualPolicyValue

Immutable complete value:
- Shell mode ID and policy profile ID/version;
- manifest version;
- fixed band registry version;
- safe-area/layout policy ID/version;
- accessibility/semantic policy ID/version;
- input reachability policy ID/version;
- critical failure/LKG invalidation policy ID/version;
- failsafe policy ID/version;
- target visual catalog capacity-profile ID/version.

It contains stable typed identifiers and bounded scalar values, not mutable callbacks or arbitrary executable policy objects. Its canonical fingerprint is computed from the complete field set.

### 6.3 ShellFailsafeModelRef

Binds:
- exact Shell owner ID/generation;
- exact triggering VisualSurfaceRef and activation revision;
- exact catalog/policy revisions;
- exact DisplayMappingRef/provider generation/revision;
- immutable SystemVisualModelRef;
- semantic source and authorized InteractionTargetRef where required;
- exact resource bundle identity, hash and measured byte total;
- failsafe policy ID/version.

Failsafe resource bytes are charged to the same future aggregate CompositorResourceLedger. This schema does not create a second budget.

### 6.4 ShellCriticalSurfaceSnapshot

A derived immutable projection created from a committed catalog snapshot (not embedded in the catalog whose fingerprint it references):
- exact parent Shell owner/generation, composition revision and catalog revision;
- exact parent Shell owner/generation, composition revision and catalog revision;
- parent catalog fingerprint;
- exact required manifest;
- sorted tuple of active critical surface refs + activation revisions;
- exact failsafe ref;
- validation result and reason code.

It is not embedded back into the catalog whose fingerprint it references. This avoids the identity cycle `catalog fingerprint → critical projection → parent catalog fingerprint`. The committed catalog itself contains the active critical entries, manifest and failsafe ref; the projection is derived after commit and cannot be independently mutated/published.

## 7. Prepared candidate and committed snapshot

### 7.1 PreparedVisualCatalogCandidate

Contains:
- exact Shell owner ID/generation;
- exact ShellCompositionTransactionRef;
- exact ShellVisualPolicyValue and its fingerprint;
- existing surface_catalog_revision and composition_policy_revision intended for commit;
- exact FocusScope owner/generation/revision;
- immutable tuple of DisplayMapping stamps;
- immutable ordered descriptor tuple;
- exact required manifest, critical member and failsafe reference;
- candidate canonical fingerprint.

It does not contain the assigned accepted Shell composition_revision.

### 7.2 VisualSurfaceCatalogSnapshot

Committed form contains:
- all candidate identity/data above;
- exact accepted Shell composition_revision;
- exact committed ShellCompositionTransactionRef;
- final catalog fingerprint including the accepted revision and candidate fingerprint.

Only ShellCompositionCoordinator may publish it as current at the same atomic publication point as ShellCompositionSnapshot. Constructing a value in isolation does not grant publication/current-state authority; consumers must accept it only as the exact catalog embedded in the trusted ShellCompositionSnapshot.

## 8. Explicit bounded limits

Define `VisualCatalogLimits` as a required immutable value supplied from a validated target/platform capacity profile:
- max_descriptors;
- max_manifest_entries;
- max_parent_depth;
- max_clips_per_surface;
- max_total_clip_regions;
- max_canonical_fingerprint_input_bytes;
- max_identifier_bytes.

Every limit is a positive integer within uint32 range. No default or guessed platform capacity is provided. The pure contract validator requires the limits explicitly and rejects any candidate exceeding any limit; it never truncates.

This makes the schema structurally bounded while correctly leaving actual numeric values to the independently measured target profile. The profile ID/version must exactly match ShellVisualPolicyValue.capacity_profile_id/version. Until that profile exists, production catalog activation remains unavailable. Unit tests may use small explicit test-only limits.

## 9. Canonical encoding and fingerprint

- UTF-8 strings use exact bounded bytes and Unicode normalization policy version explicitly identified by contract (initial policy: reject non-NFC rather than silently normalize identity).
- Enums encode by fixed stable string values.
- integers encode as unsigned decimal with explicit field names/types.
- finite geometry floats encode using canonical `float.hex()`; NaN/Infinity/negative zero reject or canonicalize only as explicitly specified (initial: reject negative zero).
- tuples preserve semantic order only where order is defined; otherwise sort by exact stable identity.
- maps/dicts are not accepted in canonical contract values.
- fingerprints use SHA-256 over versioned, field-tagged canonical bytes with exact length prefixes.
- fingerprint calculation is pure CPU work before Shell's short commit lock; it does not call owners.

A content fingerprint is not a substitute for exact owner/ref/revision bindings.

## 10. Exact first implementation boundary

A3.12.13 freezes one neutral data-contract module only:
- new `runtime/visual_surface_contracts.py`;
- new `tests/test_visual_surface_contracts.py`.

No modifications to ShellCompositionCoordinator, InteractionScene, Presentation, compositor, assembly, resource ledger or existing tests in this slice.

Focused test obligations:
- every enum/identity/type constructor and invalid field;
- owner domain/content kind/criticality/failure action compatibility;
- exact AppInstanceRef/WindowRef/DisplayMapping/transaction bindings;
- immutable tuple enforcement and duplicate identities/order keys;
- parent cycle/depth and clip/mapping/coordinate mismatch;
- manifest duplicate/missing required entry checks;
- required limits and each independent cap;
- canonical fingerprint determinism, field sensitivity, order semantics and malformed values;
- prepared candidate cannot masquerade as committed snapshot;
- no mutable mappings, callbacks or owner implementation imports.

## 11. Readiness decision

The neutral type module is implementable without the production composition root because it owns no lifecycle/current state and does not publish anything. It can be tested with explicit small test-only limits. The measured target profile is required only before production catalog activation, not to validate the data schema.

**READY for the exact one-module + one-test-file implementation slice in §10.** No other Runtime/test files are included. The next separate review must check the actual module imports/fields and selected focused tests before proceeding to the assembly owner.
