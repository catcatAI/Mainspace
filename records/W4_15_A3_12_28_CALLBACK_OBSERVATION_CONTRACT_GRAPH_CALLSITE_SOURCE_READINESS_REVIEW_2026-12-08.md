# W4.15-A3.12.28 — Callback-Observation Contract / Graph Call-Site Source-Readiness Review

**Date:** 2026-12-08
**Status:** ACCEPTED — source-readiness review completed; observer implementation NOT READY; documentation-only

## Objective

Verify A3.12.27's optional callback-observation seam against every GraphApplicationSupervisor callback call site, lock boundaries, public compatibility and observer failure transparency. Issue a narrow implementation allowlist only if the contract can be enforced without changing lifecycle semantics.

## Sources inspected

- runtime/graph/application_supervisor.py
- runtime/graph_supervisor.py
- runtime/graph/__init__.py
- runtime/owner_mutation.py
- docs/GRAPH_LIFECYCLE_CALLBACK_OBSERVATION_AND_GATE_MEASUREMENT_ADAPTER_CONTRACT.md
- docs/GRAPH_LIFECYCLE_RESOURCE_PROFILE_AND_CALLBACK_TERMINATION_MEASUREMENT_PLAN.md
- tests/test_graph_runtime.py (source-level inspection only; no test execution)

## Source call-site inventory

| Callback | Source location at review | Lock boundary | Observation feasibility |
|---|---|---|---|
| FACTORY | application_supervisor.py:238–246 | Called after Condition reservation block exits | Feasible at existing call boundary |
| CLOSE after START cancellation | application_supervisor.py:269–279, call at 271 | Called after finalization Condition block exits | Feasible at existing call boundary |
| DISPATCHER | application_supervisor.py:312–347, call at 323 | Called after inflight reservation Condition block exits | Feasible at existing call boundary |
| CLOSE after INVOKE failure | application_supervisor.py:324–337, call at 336 | Called after Condition decrement/claim block exits | Feasible at existing call boundary |
| CLOSE after INVOKE completion of FAILED instance | application_supervisor.py:338–347, call at 346 | Called after Condition decrement/claim block exits | Feasible at existing call boundary |
| CLOSE after STOP | application_supervisor.py:357–403, call at 388 | Called after STOP transition/wait/claim Condition block exits | Feasible at existing call boundary |

There are four syntactic application.close() call sites across three logical cleanup paths. All four must be routed through the same observation helper; missing even one invalidates CLOSE coverage. The Graph catalog/runtime close calls are separate resource/lease owners and are outside this Supervisor application-callback slice.

## Findings

### F-01 — Graph callback call boundaries are suitable for an additive observer hook

The inspected FACTORY, DISPATCHER and all four Supervisor CLOSE invocations execute outside Graph's Condition critical sections. The existing Gate is not injected into Graph, and none of these call sites currently holds OwnerMutationGate. An observation helper can therefore remain at the exact callback boundary without moving callback execution under either lock.

The constructor is keyword-only after self, so an optional keyword-only observer parameter can be additive without changing existing positional call forms. A missing observer can preserve legacy behavior through an explicit disabled/no-op branch. Existing facade exports do not require a new public top-level symbol if the observer contract stays in a Graph-local module.

### F-02 — The arbitrary injected observer API does not enforce non-blocking behavior

A3.12.27 requires try_record() to be bounded and non-blocking, but a Python Protocol or duck-typed object cannot enforce that promise. A supplied observer can block indefinitely, re-enter Graph, perform I/O, retain application references or raise BaseException. Catching exceptions does not solve blocking or reentrancy.

Directly invoking arbitrary host code at every callback boundary would therefore make the instrumentation capable of changing callback timing and lifecycle progress. This contradicts the stated non-interference requirement.

**Decision:** do not inject or invoke an arbitrary observer callback from Graph. First design a concrete bounded in-process observation buffer whose producer operation has a verifiable non-waiting path, fixed capacity and explicit drop accounting. The host/probe may drain it outside Graph callback execution.

### F-03 — No-op compatibility needs an explicit zero-instrumentation path

When observation is disabled, Graph must not allocate observation IDs/events, read clocks, acquire buffer locks or alter callback exception structure. The no-observer path should execute the original callback expression directly, preserving legacy behavior and avoiding measurement overhead in ordinary runs.

When enabled, instrumentation may add bounded work around callbacks, but that overhead must be measured separately and reported. It cannot be subtracted by assumption.

### F-04 — Event loss must be measurable even when the event channel is full

If the same bounded event queue is full, an OBSERVATION_LOSS event may itself be dropped. The design therefore needs an independently readable, bounded monotonic drop counter (or equivalent loss summary) that does not require successful event enqueue. Counter overflow behavior must be defined; no unbounded event history or retry queue is permitted.

### F-05 — Callback exception transparency requires a precise wrapper shape

The observer path must preserve the exact callback return value and exception object/propagation. It must not replace an application exception with an instrumentation exception. It must also avoid accidentally changing existing Graph exception handling, especially around invoke() inflight accounting and close failure precedence.

The source-readiness review does not approve a generic decorator until the exact try/finally structure, BaseException behavior, callback outcome classification and event emission order are specified and tested.

### F-06 — Scope and authority remain separate

The proposed observer may use the instance ID already allocated before factory execution as an opaque correlation field, but it must not mint or claim AppInstanceRef/capability authority. Its run-local event identity is not an operation token. Callback END proves only return/raise to the caller, not resource handoff or terminal lifecycle settlement.

Gate measurement remains a separate probe-side adapter over public hold()/mandatory() context managers. It does not depend on this Graph hook and cannot claim Graph+Gate end-to-end behavior. Gate Protocol v2 and receipt observability remain open blockers.

## Readiness matrix

| Area | Decision | Reason |
|---|---|---|
| FACTORY call-site placement | READY | Existing callback runs outside Condition |
| DISPATCHER call-site placement | READY | Existing callback runs outside Condition |
| All Supervisor CLOSE call sites | READY | Four direct sites identified; all outside Condition |
| Additive constructor seam | READY IN PRINCIPLE | Keyword-only parameter can preserve existing call forms |
| No-observer compatibility | DESIGN CLARIFICATION REQUIRED | Must bypass IDs, clocks, event allocation and buffer work |
| Arbitrary observer injection | REJECTED | Cannot enforce non-blocking, no-reentrancy or no-I/O |
| Concrete bounded buffer | NOT DESIGNED | Requires capacity, producer synchronization, drop counter and drain semantics |
| Exception transparency | NOT READY | Exact wrapper semantics and tests not yet frozen |
| Runtime/test allowlist | NONE | Buffer contract and failure semantics are prerequisites |

## Minimal next dependency cut

1. Design a Graph-local fixed-capacity observation ring/buffer with non-waiting producer admission, explicit overflow/drop accounting, and host-side drain outside callback execution.
2. Define synchronization so producer contention drops an event rather than waiting; ensure drain/read operations cannot hold a lock while invoking host callbacks or performing I/O.
3. Define monotonic drop-counter behavior, event identity, timestamp source, and what makes a run incomplete.
4. Specify the exact disabled fast path and callback wrapper exception/return transparency, including every close call site.
5. Only then re-run source-readiness review and issue a narrow Runtime/test allowlist for the buffer and Supervisor hook.
6. Keep Gate adapter, Gate Protocol v2 and isolated target approval as independent work gates.

## Disposition

A3.12.28 is ACCEPTED as a source-readiness review. Existing Graph callback locations are suitable for an additive observer hook, but the observer contract as written is not yet implementable without trusting arbitrary external code. No implementation allowlist is issued. The next work item is a documentation-only bounded-buffer design.

No Runtime/test files were changed; no tests, py_compile, benchmarks, stress, memory pressure, callback-hang experiments or host instrumentation were run. No numeric capacities/durations or isolated target were selected. No Graph/Gate integration, VM/kernel/device/driver/firmware/hardware operation, commit or push occurred.

**Next candidate:** W4.15-A3.12.29 — Bounded Non-Blocking Graph Callback Observation Buffer Design (PROPOSED; documentation-only).
