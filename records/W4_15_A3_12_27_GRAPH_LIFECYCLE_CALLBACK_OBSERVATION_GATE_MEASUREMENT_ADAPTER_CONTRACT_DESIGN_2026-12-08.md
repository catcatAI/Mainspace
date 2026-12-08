# W4.15-A3.12.27 — Graph Lifecycle Callback-Observation & Gate Measurement-Adapter Contract Design

**Date:** 2026-12-08
**Status:** ACCEPTED — documentation/design only; no Runtime/probe implementation

## Objective

Resolve the A3.12.26 source-readiness findings with the smallest evidence-only design: observe all Graph callback boundaries without proxying application objects, measure Gate through its public API only, and specify a disposable target acceptance checklist.

## Work performed

Created docs/GRAPH_LIFECYCLE_CALLBACK_OBSERVATION_AND_GATE_MEASUREMENT_ADAPTER_CONTRACT.md, which freezes:

1. Graph remains lifecycle authority; application remains resource/close owner; Gate remains the sole mutation primitive; the observer owns only bounded lossy evidence.
2. One optional host-owned observer at the actual FACTORY, DISPATCHER and every CLOSE invocation boundary, with a no-op default; no application proxy, monkey-patch, callback executor or reverse owner dependency.
3. Immutable bounded begin/end/loss event schema with run-local observation IDs that are explicitly not AppInstanceRef, lifecycle operation tokens or authority.
4. Non-blocking try_record semantics, fail-open callback execution, fail-closed evidence claims, bounded loss accounting, and strict prohibition on treating timeout or an END event as resource-handoff proof.
5. A probe-side Gate adapter that calls the exact Gate instance's public hold() and mandatory() context managers; no private-state reads, second Gate, proxy injection or false quiescence claims.
6. A ten-item isolated target identity/quota/network/filesystem/artifact/teardown checklist.
7. Separate later gates for observer source-readiness, Gate Protocol v2, target approval, standalone Gate adapter, Graph observer implementation and actual measurement.

## Design decisions and remaining blockers

- Preferred seam is a single optional observer dependency at Graph's existing callback call sites, default no-op. It is not yet an implementation authorization; a later source-readiness review must confirm all close paths and exact allowlist.
- Observation IDs are evidence correlation only. They cannot replace missing Graph operation tokens or canonical AppInstanceRef retention.
- An observer event can prove a callback returned/raised to its caller only when a complete begin/end pair is present. It cannot prove resource handoff or authorize terminal receipts.
- Gate caller-side timing cannot decompose internal wait reasons or provide durable Graph receipt lookup. The concrete Gate / structural Protocol mismatch remains open.
- No disposable E0/CI target identity, image digest, quotas or teardown command was selected.

## Validation and exclusions

- Documentation-only changes; git diff --check and relative-link/whitespace audit required.
- No Runtime/test files changed; no tests/py_compile/benchmarks/stress/memory-pressure/callback-hang experiments or host instrumentation.
- No numeric capacity/duration, target provisioning, Graph/Gate integration, VM/kernel/device/driver/firmware/hardware operation, commit or push.

**Next candidate:** W4.15-A3.12.28 — Callback-Observation Contract / Graph Call-Site Source-Readiness Review (PROPOSED; documentation-only). Verify the observer contract against every actual Graph callback call site, no-op/default compatibility, lock boundaries, failure transparency and a precise future allowlist. Gate Protocol v2 and isolated target approval remain independent blockers; do not implement or measure before the review.
