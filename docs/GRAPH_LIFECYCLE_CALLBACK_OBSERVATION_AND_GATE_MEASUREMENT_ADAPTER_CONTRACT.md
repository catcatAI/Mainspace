# Graph Lifecycle Callback Observation & Gate Measurement-Adapter Contract

**Work item:** W4.15-A3.12.27
**Status:** ACCEPTED — documentation/design only; no Runtime or probe implementation
**Date:** 2026-12-08

## 1. Purpose and authority boundary

This contract defines an evidence-only observation channel for the future Graph lifecycle measurement probe. It does not implement lifecycle tokens, receipts, cancellation, callback termination, resource accounting, Gate ownership or Graph/Gate integration.

The authority split is strict:

- GraphApplicationSupervisor remains the only owner of application lifecycle state and any future operation/terminal receipts.
- The application remains the owner of its runtime resources and its close implementation.
- OwnerMutationGate remains the one shared mutation serialization primitive; a measurement adapter never creates or substitutes a Gate.
- The observation sink owns only bounded, lossy diagnostic events and its own instrumentation counters.
- The isolated probe owns the run manifest, workload schedule, raw artifact collection and evidence completeness assessment.
- The isolated target owner owns target creation, quota enforcement and final disposal.

Observation events are never lifecycle receipts, proof of resource handoff, permission grants, capability state, or evidence that a callback can no longer access resources.

## 2. Callback observation seam decision

A3.12.26 rejected generic application proxies, arbitrary instance monkey-patching and interpreter profiling hooks as authoritative close observation. The smallest design candidate is one optional, host-owned observer dependency on GraphApplicationSupervisor, defaulting to a no-op observer.

The observer is invoked at the existing Graph-owned callback boundaries for:
- FACTORY: the factory call made by start();
- DISPATCHER: each dispatcher call made by invoke();
- CLOSE: each direct application.close() call, including factory-cancellation cleanup, INVOKE-triggered FAILED cleanup and STOP cleanup.

This places observation at the actual invocation boundary without replacing the application object, changing dispatcher arguments, wrapping the application, or moving callback execution under Graph Condition / OwnerMutationGate. The same close observation helper must cover every close call site; missing one call site invalidates callback coverage.

This is an optional instrumentation seam, not a new callback executor or lifecycle owner. It must not alter callback ordering, return values, exception propagation, state transitions, close claims, resource ownership or cancellation semantics. It must not run while Graph Condition or OwnerMutationGate is held.

### 2.1 Event model

A future implementation may define immutable bounded event records with:
- schema version and event kind (CALLBACK_BEGIN, CALLBACK_END, OBSERVATION_LOSS);
- run-local opaque observation ID, not an AppInstanceRef or lifecycle operation token;
- callback kind (FACTORY, DISPATCHER, CLOSE);
- opaque owner/instance correlation fields when already available at the call site;
- monotonic timestamp and target/thread identity;
- bounded outcome class (RETURNED, RAISED, UNKNOWN);
- bounded exception type/classification only; never traceback, exception message, callback arguments, result payloads or application data;
- observer sequence/drop counters and instrumentation version.

The observation ID is solely an evidence correlation key. It has no authority, ordering, idempotency or lifecycle meaning, and must never be consumed by FramePublicationAuthority or application authorization.

Factory callbacks happen before a successful start result is returned. Therefore the event schema must permit an opaque start-attempt correlation value without pretending that a canonical AppInstanceRef or capability already exists. A later association to the returned instance ID is optional evidence metadata only; failed/cancelled starts remain representable without manufacturing an AppInstanceRef.

### 2.2 Non-interference and loss semantics

The observer API must be a non-blocking, bounded try_record(event) operation. It must not call application code, wait for capacity, perform I/O, serialize arbitrary objects, acquire Graph/Gate locks, or invoke user callbacks.

- If the observer accepts an event, it reports acceptance only; it does not certify the observed callback's semantic correctness.
- If it is full, unavailable, raises, or rejects an event, Graph continues the original callback/lifecycle path unchanged.
- Observation loss is counted in a bounded observer-owned counter/summary. No unbounded retry queue is permitted.
- A missing BEGIN or END event makes that callback observation incomplete. It must not be reconstructed from elapsed time or neighboring events.
- Observer failure must never replace, mask or transform the callback's return value or exception.
- The implementation must separately measure and report observer overhead and dropped-event rate.
- A sink that cannot demonstrate bounded non-blocking behavior is not an acceptable implementation of this contract.

An END event with outcome RETURNED or RAISED proves only that the Python callback invocation returned to its caller. It does not by itself prove application resource handoff. A future terminal lifecycle receipt still requires the Graph-owned completion protocol and explicit resource-handoff acknowledgement.

### 2.3 Instrumentation failure policy

Instrumentation is fail-open with respect to application execution and fail-closed with respect to evidence claims:
- callback execution proceeds if observation fails;
- the run is marked incomplete if event coverage, ordering, or loss accounting is insufficient;
- incomplete evidence cannot be used to derive a production resource profile or callback termination guarantee;
- no observer timeout can cancel, complete or settle the callback.

No production default may retain raw arguments, results, exception messages, tracebacks or application memory references.

## 3. Gate measurement adapter

The Gate adapter is a probe-side helper, not a Gate implementation and not a proxy injected into production owners.

It calls the exact Gate instance's public context managers directly:
- with gate.hold() for ordinary acquisition/hold observations;
- with gate.mandatory(stable_intent_key) as execute for mandatory acquisition/coalescing observations.

The adapter records bounded caller-side events:
- run-local call ID and lane;
- stable caller-provided intent key digest/label (never arbitrary object repr);
- monotonic call-start, context-enter and context-exit timestamps;
- execute=True/False for mandatory calls;
- bounded exception class and adapter event-loss count.

The adapter must not inspect Gate private attributes, locks, queues, tickets or intent dictionaries; must not call acquire()/release() outside the documented context managers; must not create a second Gate; and must not infer Gate quiescence from a caller's return.

Interpretation limits:
- total call latency does not identify whether time was spent waiting for capacity, duplicate coalescing or ordinary queue priority;
- execute=False means this caller did not execute the coalesced intent; it does not prove the corresponding Graph completion receipt exists or is terminal;
- caller-side hold duration is an observation, not proof that all owner mutations were correctly protected;
- a standalone Gate experiment is not end-to-end Graph+Gate evidence.

The structural OwnerMutationGateProtocol omission of mandatory() remains a separate source/API blocker. This adapter does not repair it. Protocol v2 and receipt/query semantics require their own implementation/readiness gate before Graph injection.

## 4. Target isolation and teardown acceptance checklist

Before any future probe implementation or experiment, a specific target must be selected and reviewed. Required evidence:

1. Disposable E0 image or isolated CI runner ID, owner and immutable image/build digest.
2. OS/kernel, architecture, Python implementation/build/ABI, allocator and GC settings.
3. Enforced CPU, memory, process, thread, wall-clock and artifact-size quotas.
4. Network disabled or explicitly allowlisted; no user home, credential store, personal files, host sockets or sensitive mounts.
5. Dedicated scratch workspace and artifact directory with explicit size caps and stable retention policy.
6. Frozen Mainspace source revision, dependency lock, harness revision, scenario manifest and hashes.
7. A teardown operation that disposes the entire target, including processes that ignore cooperative cancellation; teardown must be independently verified and recorded.
8. A distinction between successful callback termination and forced disposal of the disposable target. Target destruction never counts as successful callback completion.
9. A cleanup verification report proving no child process, mount, scratch artifact or resource remains outside the disposable boundary.
10. Operator-visible failure handling for quota breach, target loss, artifact overflow and cleanup failure.

No exact target, image, quota or duration is selected by this design. The daily development host remains excluded from stress, memory-pressure, concurrency and callback-hang experiments.

## 5. Dependency order and implementation gates

1. A3.12.27 freezes this observation and adapter design only.
2. A later source-readiness review must inspect exact Graph callback sites and approve a narrow Runtime/test allowlist for the optional observer seam, if implementation is still justified.
3. Separately identify and approve a disposable E0/CI target; target approval cannot be inferred from observer implementation readiness.
4. Implement the standalone bounded Gate measurement adapter only under its own exact allowlist; it remains independent of Graph.
5. Implement the Graph callback observer only after the exact seam is approved; test observer full/failure/drop/reentrancy, callback exception/return transparency and all close paths.
6. Run probe workloads only on the approved disposable target and only after cleanup/quotas are verified.
7. Review evidence completeness and derive a target-specific profile; then perform a separate Graph/Gate Runtime readiness review.

No step may skip directly from this document to host stress, a numeric resource cap, Graph/Gate integration or production cancellation semantics.

## 6. Acceptance and exclusions

A3.12.27 is accepted as a documentation/design contract. It does not authorize or perform Runtime/test edits, py_compile, pytest, benchmark/stress/memory experiments, callback-hang tests, isolated target provisioning, numeric cap selection, Graph/Gate integration, FramePublicationAuthority, compositor ledger/leases, VM/kernel/device/driver/firmware/hardware work, commit or push.

The callback observer remains a design candidate pending a later source-readiness review. The Graph measurement probe remains NOT READY until the observer seam, Gate Protocol v2 prerequisites and disposable target are separately accepted.
