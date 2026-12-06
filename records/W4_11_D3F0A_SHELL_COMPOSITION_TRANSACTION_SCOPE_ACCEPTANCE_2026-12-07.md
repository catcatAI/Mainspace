# W4.11-D3F0A — ShellComposition Transaction Contract Scope Acceptance

**Date:** 2026-12-07  
**Decision:** ACCEPTED — documentation/static-source review only  
**Next:** W4.11-D3F0B — neutral shared contract extension  
**Implementation status:** D3F0B authorized only within the exact allowlist

## 1. Result

Accepted the additive shell-composition/1 transaction/acknowledgement contract and exact implementation boundaries.

The key design decision is that D3F1 will not accept an arbitrary WindowProjection tuple as a complete snapshot. It will consume one immutable WindowManagerState and one exact DisplayMappingSnapshot, then derive the complete, deterministic per-display WindowProjection set itself. This avoids mistaking a partial WindowManagerService._update_result tuple for the full source state.

## 2. Frozen shared values

D3F0B may add only:
- SHELL_COMPOSITION_CONTRACT_VERSION = shell-composition/1;
- ShellCompositionOutcome;
- ShellCompositionTransactionRef;
- ShellCompositionAck.

The transaction reference binds transaction ID/sequence/idempotency/fingerprint; Shell owner generation, surface-catalog revision and composition-policy revision; WindowManager owner generation/source revision/active Workspace; and exact DisplayMappingRef plus DisplayMapping provider owner generation/revision.

The acknowledgement echoes the exact transaction reference and reports an independent Shell composition revision and typed outcome. Existing WindowProjection and WindowProjectionAck constructors remain unchanged. SPATIAL_CONTRACT_VERSION remains spatial/1.

## 3. Critical semantics

- One transaction = one DisplayMappingRef and one matching available DisplayMappingSnapshot.
- Complete per-display projection set is derived from all WindowManagerState.windows matching that mapping, including ineligible/hidden records; empty is valid; deterministic order; maximum 64.
- Fingerprint is computed by D3F1 from canonical UTF-8 JSON and SHA-256; it includes all source and Shell policy generations/revisions plus every derived projection.
- Shell transaction sequence is monotonic per Shell owner generation; exact retries replay; conflicting retained identity is rejected; stale sequences never re-execute; receipt history is bounded to 256.
- Atomicity is limited to one in-process Shell owner lock and one immutable candidate. WindowManagerState and DisplayMappingSnapshot require a trusted in-process owner adapter; IDs/generations are not authentication or capabilities. No cross-owner lock or physical presentation guarantee.
- DisplayMapping owner generation and provider revision are bound in addition to DisplayMappingRef generation.
- WindowManagerService.validate_window_projection does not accept ShellCompositionAck. A separate consumer adapter is required for bidirectional integration.

Full field order, validation rules, replay semantics, atomicity, failure behavior, source/test allowlists and exclusions are frozen in docs/SHELL_COMPOSITION_TRANSACTION_CONTRACT_SCOPE.md.

## 4. D3F0B exact allowlist

- runtime/spatial_contracts.py: only the constant, outcome enum, transaction reference and acknowledgement, plus additive exports;
- tests/test_spatial_contracts.py: pure in-memory contract/compatibility tests only;
- docs/SPATIAL_OWNER_CONTRACTS.md, plan/status, this record and README indexes.

No ShellComposition runtime, fingerprinting, replay state, WindowManager consumer adapter, Presentation, InputRouter, Accessibility or hardware integration is authorized in D3F0B.

## 5. Evidence boundary

Static-source/design review only. No runtime or test files changed/executed. No filesystem, IPC, process, network, compositor, display probe, GPU, driver, kernel, VM/Guest or hardware operation.

**唯一下一步：W4.11-D3F0B — neutral shared contract extension.**
