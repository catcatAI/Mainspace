# W4.15-A3.12.26 — Graph Lifecycle Measurement-Probe / Callback-Observation Source-Readiness Review

**Date:** 2026-12-08
**Status:** ACCEPTED — source-readiness review completed; measurement probe NOT READY; documentation-only

## Objective

Review whether A3.12.25's evidence plan can be implemented as a measurement-only probe without changing Graph lifecycle authority, bypassing callback ownership, reading Gate private state, creating a second Gate, or running on the daily development host.

## Sources inspected

- `runtime/graph/application_supervisor.py`
- `runtime/owner_mutation.py`
- `runtime/spatial_contracts.py`
- `tests/test_graph_runtime.py` (source-level fixture/call-site inspection only; no test execution)
- `docs/GRAPH_LIFECYCLE_RESOURCE_PROFILE_AND_CALLBACK_TERMINATION_MEASUREMENT_PLAN.md`
- `docs/GRAPH_LIFECYCLE_RECEIPT_OPERATION_TOKEN_AND_RESOURCE_CANCELLATION_SCHEMA.md`
- `docs/BOUNDED_INVOKE_COMPLETION_RECEIPT_AND_MANDATORY_DRAIN_PROTOCOL.md`
- `docs/GRAPH_LIFECYCLE_DRAIN_STOP_CLOSE_ALL_STATE_MACHINE.md`
- `docs/OWNER_MUTATION_GATE_PROTOCOL.md`
- `docs/W4_15_SHORT_GATE_DEPENDENCY_CUT_AND_E0_PROBE_DESIGN.md`
- `docs/PRE_DEMO_STANDING_AUTHORIZATION_POLICY.md`

## Findings

### F-01 — Factory and dispatcher are wrapper-accessible, but not sufficient

`GraphApplicationSupervisor.start()` accepts a factory and dispatcher callable. A caller can wrap these two callables and record bounded caller-side timestamps and outcomes without editing Graph internals. Such observations remain probe evidence only; they are not lifecycle receipts, operation tokens, or proof of resource handoff.

This seam alone is incomplete: it does not observe close callbacks, Graph's exact lifecycle transition boundaries, per-invocation admission/completion receipts (which do not yet exist), or callback-owned resource release.

### F-02 — No safe generic close-observation seam exists

The Supervisor invokes `application.close()` directly at three lifecycle paths in `runtime/graph/application_supervisor.py` (factory completion after cancellation, INVOKE-triggered FAILED cleanup, and STOP cleanup). There is no common injected close callable, observer protocol, or callback adapter boundary.

A generic proxy returned by the factory would replace the application object retained by Graph and passed to dispatchers. Even a delegating proxy can change identity/type checks, attribute behavior, slots, descriptor semantics, and ownership assumptions. Monkey-patching an arbitrary instance's `close` method is not generally supported (e.g. slotted/read-only objects) and mutates the application under observation. Neither is accepted as a trustworthy universal probe seam.

Python profiling hooks are not accepted as a substitute: they are interpreter/thread-sensitive, perturb callback timing, do not establish resource handoff, and cannot provide a portable contract for native/foreign blocking work. They may be considered only as separately characterized supplemental instrumentation, never as the authoritative callback-termination proof.

**Decision:** the current public Graph API cannot safely observe FACTORY + DISPATCHER + CLOSE as one complete, comparable callback set. No probe allowlist is issued.

### F-03 — Gate can be observed externally for a limited standalone slice

The concrete Gate exposes public `hold()` and `mandatory(intent)` context managers. A caller-side adapter can record:
- operation kind and a caller-supplied stable intent identifier;
- invocation and return timestamps using a monotonic clock;
- acquisition/total wait duration;
- whether the mandatory caller received `execute=True` or `False`;
- caller-side hold duration and exception outcome.

This does not require reading `_condition`, `_holder`, `_ordinary`, `_mandatory` or `_mandatory_intents`, and it does not create another Gate. It can measure a standalone Gate protocol experiment.

Limits:
- Public observations do not split capacity wait, duplicate-coalescing wait and queue wait into separate internal intervals.
- The Gate has no historical per-intent receipt/query API; caller-side execute=False is not a Graph completion receipt.
- `OwnerMutationGateProtocol` still omits `mandatory()`, while the concrete class implements it.
- GraphApplicationSupervisor has no Gate injection; therefore a standalone Gate probe cannot claim end-to-end Graph+Gate integration evidence.
- The adapter must not infer quiescence or successful lifecycle completion from disappearance of an intent.

**Decision:** a narrow standalone Gate adapter is technically feasible after its measurement-only schema and non-interference requirements are frozen. It does not unblock Graph callback measurement or Graph/Gate integration.

### F-04 — Graph's existing observations are insufficient for the planned evidence

Current source has no operation-token or callback-observation event sink, no per-instance INVOKE cap/receipt ledger, no close completion receipt, and no cooperative cancellation/checkpoint/termination acknowledgement. `snapshot()` exposes process-global RSS only. The current `close_claimed` boolean cannot distinguish claim, callback-running, completed and failed states.

These are source/readiness gaps, not measurement values. Instrumentation must not pretend to repair them or convert elapsed time into callback completion.

### F-05 — No approved isolated target is currently identified

The reviewed project documents require a disposable E0 software target or explicitly isolated CI runner, with frozen identity, quotas, artifact boundary and teardown. The reviewed sources/plans do not identify a concrete runner ID/image digest, resource quota, disposable workspace, teardown command, or retained artifact destination for this Graph measurement work.

The daily development host is explicitly excluded for stress, memory-pressure, callback-hang and concurrency experiments. No target can be inferred from the existence of a local development repository or remote desktop connection.

**Decision:** target readiness is NOT READY. No experiment, stress run, benchmark, memory measurement or callback-hang test is authorized by this review.

## Readiness matrix

| Area | Decision | Reason |
|---|---|---|
| Factory wrapper | PARTIAL | Caller-controlled wrapper possible; not a full lifecycle observation |
| Dispatcher wrapper | PARTIAL | Caller-controlled wrapper possible; no Graph receipt/handoff proof |
| Close callback | NOT READY | No safe common injection/observer seam; proxy/monkey-patch rejected |
| Gate public adapter | READY FOR DESIGN ONLY | Public context managers suffice for limited caller-side timings |
| Gate Protocol v2 | NOT READY | Structural Protocol omits mandatory API; no durable receipt observability |
| Graph + Gate combined probe | NOT READY | Graph has no Gate injection or operation/receipt runtime |
| Isolated measurement target | NOT READY | No frozen disposable target/quotas/teardown identity |
| Probe file/test allowlist | NONE | Critical close and target prerequisites remain unresolved |

## Minimal next dependency cut

1. Define a neutral, bounded callback-observation event contract and compare the smallest safe close-observation seam options. The observer must not own lifecycle state, alter callback results, block callbacks, or turn timeout into completion.
2. Decide whether Graph should expose an optional host-owned observer at its three callback invocation sites, or whether an explicit application close adapter contract can preserve application identity and behavior. Do not implement both or introduce a second lifecycle owner.
3. Define a public Gate measurement adapter contract using only `hold()`/`mandatory()`; separately close the structural Protocol v2 mismatch and receipt observability gap before any Graph integration claim.
4. Identify an actual disposable E0/CI target with machine/image identity, CPU/memory/process quotas, network/I/O restrictions, artifact retention and verified teardown.
5. Re-run a narrow source-readiness review and issue exact probe source/test allowlists only after items 1–4 pass.

The preferred direction for design evaluation is one optional, non-authoritative observer protocol at Graph's existing callback boundaries, with a no-op default and immutable bounded events. This is a design candidate, not an implementation decision. It must explicitly account for observer failure, observer backpressure, reentrancy, timestamp source, payload redaction, instrumentation overhead and event retention. No callback or lifecycle state may wait on an unbounded observer.

## Disposition

A3.12.26 is ACCEPTED as a source-readiness review. The measurement probe itself remains **NOT READY**. No Runtime/test files were changed; no tests, py_compile, benchmarks, stress, memory pressure, callback-hang experiments or host instrumentation were run. No numeric capacities/durations were selected. No isolated target was provisioned. No Graph/Gate integration, VM/kernel/device/driver/firmware/hardware operation, commit or push occurred.

**Next candidate:** W4.15-A3.12.27 — Neutral Callback-Observation Seam & Gate Measurement-Adapter Contract Design (documentation-only). It must resolve F-02/F-03 without introducing a second owner or silently modifying lifecycle semantics, and define the isolated-target acceptance checklist. No implementation/probe allowlist until a later source-readiness review.
