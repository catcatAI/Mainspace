# W4.15-A3.12.19 — Neutral AppInstance Frame-Source Capability & Gate Lifecycle Protocol Schema

**Disposition:** ACCEPTED — documentation-only schema and cross-contract reconciliation; Runtime remains NOT READY.  
**Date:** 2026-12-08

## Completed
- Added docs/APP_INSTANCE_FRAME_SOURCE_CAPABILITY_AND_GATE_PROTOCOL.md.
- Froze source identity, immutable capability identity, INACTIVE/ACTIVE/REVOKED state, lifecycle revision, exact handle identity, canonical AppInstanceRef retention and fail-closed rules.
- Reconciled mint wording: reserve inactive handle with STARTING; activate same handle only at RUNNING finalization; revoke on STOPPING/FAILED/close_all.
- Defined OwnerMutationGateProtocol v2: hold(), mandatory(intent), deadline_exceeded(), matching concrete Gate implementation.
- Froze Graph phases, stable mandatory intent keys, 32+1 capacity, FramePublicationAuthority publication/currentness oracle, lock/callback exclusions and six-dimensional dependency directions.
- Identified a concrete source prerequisite: Graph currently reconstructs AppInstanceRef in lifecycle publication/snapshot paths; future implementation must retain one canonical object per instance generation.

## Evidence reviewed
runtime/graph/application_supervisor.py; runtime/spatial_contracts.py; runtime/owner_mutation.py; docs/FRAME_PUBLICATION_AUTHORITY_CONTRACT.md; docs/GRAPH_APPLICATION_LIFECYCLE_GATE_PHASE_CONTRACT.md; docs/OWNER_MUTATION_GATE_PROTOCOL.md; records/W4_15_A3_12_17_GRAPH_APPLICATION_LIFECYCLE_GATE_PHASE_CONTRACT_2026-12-08.md; records/W4_15_A3_12_18_GRAPH_FRAME_PUBLICATION_GATE_READINESS_REVIEW_2026-12-08.md.

## Validation and boundary
- Documentation-only; no Runtime/tests changed.
- No pytest or py_compile run by design.
- git diff --check: PASS; changed Markdown relative-link audit: 0 broken links.
- No E0, host stress, VM, kernel, device, driver, firmware, display, GPU, audio or hardware.
- No commit/push/reset/rebase/checkout/clean/history rewrite.

## Next
**W4.15-A3.12.20 — Graph Capability/Gate Schema-to-Source Mapping & Implementation Readiness Review (static source review).** Map every schema operation to current Graph/Gate source locations, verify operation-token/lock/callback/close_all phases, identify the smallest exact file/test allowlist, and decide READY/NOT READY. No Runtime change until that review accepts an exact allowlist.
