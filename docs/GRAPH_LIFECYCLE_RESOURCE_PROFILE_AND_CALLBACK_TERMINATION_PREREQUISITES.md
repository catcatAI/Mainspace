# Graph Lifecycle Resource Profile / Callback Termination — Evidence Prerequisites

**Work package:** W4.15-A3.12.38  
**Status:** ACCEPTED — documentation-only prerequisite review; Graph Runtime and measurement NOT READY  
**Date:** 2026-12-09  
**Inputs:** A3.12.25, A3.12.31–A3.12.37, E0 probe design, current Graph supervisor/Gate source

## 1. Decision

A3.12.38 determines what must be true before the Graph lifecycle resource profile or callback termination measurements can begin.

**No valid measurement target is currently established. No measured GraphLifecycleResourceProfile exists. No callback cancellation/termination contract is implemented. Graph Runtime remains NOT READY.**

The currently connected Linux development host is a source-inspection environment only. It is not approved for stress, memory-pressure, concurrency, callback-hang, or benchmark workloads. This review does not provision a runner, start a container/VM, install packages, run experiments, choose numeric capacities, or change Runtime/tests.

## 2. Source and environment findings

### 2.1 Current Graph callback boundaries

Current runtime/graph/application_supervisor.py invokes synchronous user/application callbacks outside the Graph Condition:

| Boundary | Current source path | Current behavior | Missing evidence/contract |
|---|---|---|---|
| FACTORY | start() | One direct factory() call; then reads application.runtime, .plan, .plan_hash | No cancellation token/checkpoint, no factory attempt rollback receipt, no termination acknowledgement |
| DISPATCHER | invoke() | One direct dispatcher(application, operation, *args, **kwargs) call | No per-call cancellation token/checkpoint, no bounded completion acknowledgement |
| CLOSE-A | START cancellation / late factory success | Direct application.close() | No shared close wrapper/receipt or explicit resource-handoff proof |
| CLOSE-B | INVOKE exception cleanup | Direct close_application.close() | Close exception can mask primary dispatcher exception; no exact shared close receipt |
| CLOSE-C | INVOKE success cleanup after FAILED state | Direct close_application.close() | Same close lifecycle lacks a shared owner receipt |
| CLOSE-D | stop() | Direct application.close() | Close claim is a boolean, not a lifecycle state/receipt |

The four CLOSE call sites must converge on one Graph-owned close execution/receipt path before callback observation or resource-profile measurements can be trusted. The wrapper is evidence instrumentation only; it cannot own lifecycle state or mint Graph receipts.

The source has no callback protocol requiring cancellation/checkpoints, no callback deadline semantics, no resource handoff acknowledgement, no shared close wrapper, and no supported way to terminate an arbitrary synchronous Python callback.

### 2.2 Failure before a factory returns

A3.12.37 correctly requires a returned Application object to be attached and uniquely closed if subsequent metadata validation fails. One additional boundary must be frozen before implementation:

If FACTORY allocates resources and then raises before returning an Application object, Graph has no object reference on which to call close(). Therefore the factory contract must provide one of these explicit guarantees:

1. **Transactional factory guarantee:** factory owns all provisional allocations and rolls them back before raising; the rollback/cleanup completion is part of the factory's return/raise contract; or
2. **Pre-reserved factory resource scope:** Graph supplies a bounded, owner-issued attempt scope before factory execution. The factory may acquire only resources registered to that scope, and Graph can close/settle that scope after a failed or cancelled attempt.

A factory that can leak unregistered resources and then raise is not eligible for the measured lifecycle contract. A post-hoc best-effort cleanup scan is not a substitute. The choice between the two guarantees is still an implementation design decision and requires a source/API review.

### 2.3 Current target is not an approved isolation boundary

Observed on the connected development host:
- CPython 3.12.3, GCC 13.3.0;
- Linux x86_64, kernel 7.0.0-44-generic, glibc 2.39;
- 12 logical CPUs reported to the process;
- process cgroup path is under the interactive user GNOME Terminal scope;
- /sys/fs/cgroup/memory.max, cpu.max, and pids.max were not readable at the queried paths;
- repository search found only root pyproject.toml; no project CI workflow, Dockerfile/compose definition, tox/nox/Makefile runner or existing E0 target manifest was found.

These are observations about this development session, not a target suitability assessment or a guarantee that no external CI service exists. The host has no evidenced disposable boundary, enforced quotas, independent teardown authority or frozen runner image. It remains excluded from stress/hang measurements.

## 3. Isolated measurement target admission checklist

A later target-readiness gate must provide a frozen, disposable software-only target. It may be an isolated CI runner or a disposable E0 environment. A local container/VM is not automatically isolated merely because it has a separate filesystem or process namespace.

All conditions below are mandatory before any workload is run:

### 3.1 Identity and reproducibility
- Unique target/run ID and owner accountable for creation and teardown.
- Immutable image digest or reproducible runner image definition.
- Exact OS/kernel, architecture, libc, Python implementation/version/build/SOABI, allocator, GC, compiler/build tools and dependency lock.
- Exact Mainspace source revision and hashes of Graph, Gate, neutral contracts, probe and workload manifests.
- Explicit CPU, memory, process/thread, file-descriptor, disk/artifact and wall-clock quotas; quotas must be enforced by the target owner, not merely documented.
- Resource limits and actual effective values captured from inside and outside the target before and after each run.
- No shared writable project/home directory, credentials, SSH agent, desktop session, production data or unrelated user process access.
- No real hardware device passthrough, kernel module, driver, firmware, physical I/O or host boot modification.

### 3.2 Isolation and containment
- Dedicated process/container/VM boundary with a verified process tree and independent target teardown mechanism.
- CPU/memory/PID limits and temporary filesystem/storage quota; OOM and quota events observable.
- No network by default. If artifact export requires network, use a narrowly scoped, audited post-run export path after the workload is stopped.
- Read-only source/image where possible; run outputs in a separate bounded scratch/artifact volume.
- No host filesystem mounts beyond explicitly enumerated read-only inputs and bounded output destination.
- Target cannot write to the daily working tree or other user data.
- A hung callback/process must be containable by disposing of the entire target from an independent controller. Target destruction is a failed/incomplete experiment, never a callback-completion receipt.
- Target teardown must verify that all target processes and resources are gone; a timed-out shutdown request alone is not proof.

### 3.3 Operational acceptance
- Dry-run only the target lifecycle and quota/teardown controls before workload approval; do not run Graph stress workloads during target admission.
- Prove that a deliberately disposable no-op test process can be stopped and its resources reclaimed without affecting the development host. This is a separate target-control check, not a Graph callback-hang test.
- Capture raw target-control evidence and independent review.
- Any missing quota, escape path, shared writable mount, ambiguous process ownership or unverifiable teardown means target NOT READY.

No numeric quota values are selected in A3.12.38. They must be proposed by the target owner from workload needs and approved before provisioning.

## 4. Callback cancellation and termination contract prerequisites

### 4.1 Separate cancellation request, checkpoint, return and termination

These are distinct facts:
1. Cancellation requested: Graph publishes a cancellation request for the exact operation token.
2. Cancellation observed: callback reaches a defined checkpoint and observes that request.
3. Callback returned/raised: callback invocation has actually left the executing call frame.
4. Resource handoff complete: callback-owned resources are released or transferred to their canonical owner, with exact acknowledgement.
5. Graph completion acknowledged: Graph drain consumes the completion fact and settles the exact token/receipt.

Only steps 3 and 4 permit a callback-terminal fact. Step 2 alone does not. A deadline expiry or thread liveness sample proves none of these.

### 4.2 Cooperative in-process callback contract

For a callback allowed to execute in-process, the API must specify:
- an immutable operation-scoped cancellation token, not a global boolean;
- whether cancellation may be requested before callback entry, during execution and while cleanup is running;
- explicit callback checkpoint semantics and the allowed work between checkpoints;
- behavior when cancellation is requested concurrently with normal return or exception;
- callback exception precedence and bounded secondary cleanup failure reporting;
- a rule that callback code must not retain or use application/runtime resources after its terminal handoff acknowledgement;
- how callbacks register resource leases/handles acquired during execution;
- a defined resource owner that validates final release/transfer;
- a rule that callback code cannot publish Graph receipts, change lifecycle state or close the shared Gate.

Cancellation request delivery is not guaranteed termination. In-process Python cannot safely force-kill an arbitrary thread. A callback that ignores cancellation or blocks forever remains pending and retains its operation/resource reservations.

Measured checkpoint/return latency distributions are observations, not hard real-time guarantees. Any hard upper bound must follow from an enforceable execution model and an explicit contract, not a finite sample.

### 4.3 Hard termination boundary

If the product later requires a guaranteed upper bound for arbitrary/untrusted or non-cooperative callbacks, an in-process Python callback is insufficient. The callback must execute behind a separately designed process boundary with:
- explicit IPC request/result and operation-token correlation;
- bounded request/result payloads and backpressure;
- process-owned resource handles/leases and a handoff/recovery protocol;
- independent process supervisor and verified termination;
- rules for resources that survive process exit (shared memory, files, sockets, external services);
- replay/idempotency and partial-side-effect semantics.

This process-isolation path is not authorized or designed in A3.12.38. It would introduce IPC and process supervision, so it must be planned as a separate later architecture gate rather than smuggled into Graph lifecycle implementation. Until then, arbitrary callbacks have no guaranteed termination deadline.

### 4.4 Per-kind contract requirements

| Callback | Required terminal proof | Special concern |
|---|---|---|
| FACTORY | factory returned/raised; all provisional factory resources rolled back or transferred; if Application returned, exact object attached and any required unique CLOSE completed | cancellation cannot assume factory stops; late result cannot become RUNNING |
| DISPATCHER | dispatcher returned/raised; no later application/runtime access; every operation-scoped lease released/transferred | result/exception delivery is separate from immutable receipt; timeout cannot decrement inflight |
| CLOSE | close returned/raised; all owned resources released/transferred; resource owner acknowledges final handoff | close itself may hang/fail; duplicate callers join one claim and cannot call twice |

For all callback kinds, the Graph owner owns terminal receipts. The observer wrapper only records BEGIN/END evidence and returns; the Graph receipt must follow callback return/raise, resource handoff, observer END attempt and mandatory drain acknowledgement.

## 5. Resource handoff proof requirements

A callback returning is necessary but not sufficient if it can leave resources live.

The later resource API must define:
- resource owner identity and generation;
- resource/lease identity and generation;
- operation token that acquired or used the resource;
- acquisition reservation and byte/count charge before allocation/attachment;
- ownership transfer or release operation;
- exact-once release/transfer acknowledgement;
- stale/double release rejection;
- behavior when callback fails midway through transfer;
- retained/retired resource accounting until the last external lease is released;
- bounded diagnostics for unresolved resources;
- shutdown behavior while any lease/handoff remains pending.

The callback wrapper cannot infer release by inspecting Python object reachability, garbage collection, thread termination or close() return alone. The canonical resource owner must issue the handoff acknowledgement. If no resource lease was acquired, the owner must provide an explicit empty-handoff acknowledgement for that operation.

For factory failure before Application return, the factory's transactional rollback or pre-reserved resource scope must provide this acknowledgement. Without it, START cannot be terminal and the profile cannot treat provisional resources as reclaimed.

## 6. Evidence-only probe ordering

The accepted A3.12.35 proof remains the only callback producer quiescence proof; A3.12.38 adds prerequisites, not a second callback census.

For complete observation:
1. The isolated workload owner requests Graph admission closure and obtains the exact close_all barrier token/receipt.
2. Graph settles every accepted START, INVOKE and unique CLOSE callback; every covered instance has a terminal receipt.
3. The close_all barrier becomes QUIESCENT only after all per-instance terminal receipts and resource handoffs.
4. Probe closes observer admission.
5. Probe waits for its separate observer-call lifetime guard to reach zero.
6. Probe drains/reconciles the ring and BEGIN/END pairs.
7. Probe reads final native loss snapshot after quiescence.
8. Probe releases references and closes provider.
9. Target owner freezes artifacts and tears down the disposable target.

The probe must not wait inside Graph shutdown, Gate or callback code. If any Graph receipt remains pending, the probe cannot claim complete callback coverage. If target disposal is required, run evidence is incomplete.

## 7. GraphLifecycleResourceProfile evidence prerequisites

A profile candidate is not just a table of observed peaks. It must bind all limits to one immutable target/build/workload envelope and include raw evidence, uncertainty, independent review and aggregate-budget compatibility.

| Class | Required evidence | Invalid shortcut |
|---|---|---|
| Graph ledger | per-instance/owner retained bytes, active tokens, reserved slots, receipt/diagnostic occupancy and retirement lifetime | multiplying shallow object sizes or using current constants |
| INVOKE/drain | accepted concurrency, completion burst, batch work, Gate wait/hold distributions and exact-once settlement | average throughput only |
| Lifecycle records | retained record/event counts and bytes, GAP behavior, retirement/backpressure | treating deque maxlen as total memory bound |
| Callback resources | pending callback count, application/native allocation attribution, operation-scoped leases and close handoff | process RSS divided by instance count |
| Diagnostics | maximum schema-bounded entries and bytes, failure storms and primary/secondary precedence | unbounded exception message samples |
| Gate | ordinary/mandatory capacity, duplicate intent behavior, pending age and close quiescence | private queue inspection or test-only Gate |
| Aggregate | simultaneous Graph + Gate + shared owner charges, shared identity proof and unknown residuals | summing unrelated peaks or double-counting shared backing |
| Instrumentation | ring/probe/native overhead, loss and sequence reconciliation, observer-call lifetime | treating probe memory and dropped events as zero |

Profile acceptance requires complete scenario coverage for the declared maximum envelope; exact target/source identity; raw samples and artifact hashes; allocator/process cross-check and unexplained residual report; conservative margin with explicit uncertainty rationale; no unknown unbounded callback/resource class hidden as zero; Gate Protocol v2 compatibility and aggregate capacity reconciliation; and independent reviewer acceptance.

If any of these are missing, profile state is NOT READY and Graph admission remains unavailable/fail-closed. A3.12.38 chooses no numeric capacities, durations or margins.

## 8. Gate and probe blockers remain separate

The concrete Gate has mandatory(intent), but the structural OwnerMutationGateProtocol omitted it at the time of this A3.12.38 review. This specific source/API gap was subsequently resolved by A3.12.41: the Protocol now declares the caller-facing hold()/mandatory()/deadline_exceeded() surface, and mandatory admission/context close-quiescence is implemented. Independent review and Graph integration boundary reconciliation were completed in A3.12.42. The Gate still does not provide Graph durable per-intent receipts or public historical wait/hold metrics; Graph must recheck its own exact receipt when mandatory() returns execute=False.

The A3.12.38 Gate row below is a historical snapshot, superseded by A3.12.41/A3.12.42. Probe/native API and native object-lifetime review remain separate; Graph terminal receipts do not by themselves solve native producer object lifetime.

## 9. Readiness matrix

| Prerequisite | Current disposition | Evidence needed to clear |
|---|---|---|
| Disposable isolated target | NOT READY | frozen image/runner, enforced quotas, containment and teardown proof |
| Callback operation tokens/receipts | NOT IMPLEMENTED | A3.12.37 schema mapped to exact Graph methods and ledger |
| Factory rollback on pre-return failure | UNSPECIFIED | transactional factory contract or pre-reserved resource scope |
| Cooperative cancellation API | NOT IMPLEMENTED | per-operation token/checkpoints and race semantics |
| Arbitrary callback hard termination | NOT SUPPORTED | separate process isolation architecture if required |
| Resource handoff acknowledgement | NOT IMPLEMENTED | canonical resource-owner lease/transfer/release contract |
| Shared close wrapper | NOT IMPLEMENTED | one Graph-owned close path across all four current call sites |
| Probe observer-call lifetime | NOT IMPLEMENTED | safe bounded admission/close handshake and native object lifetime proof |
| Graph resource profile | NO MEASURED PROFILE | isolated workload evidence, aggregate reconciliation and independent review |
| Gate Protocol v2 | ACCEPTED — A3.12.41/A3.12.42 | neutral Protocol/source semantics accepted; Graph consumer integration remains separate |
| E0 stress authorization | NOT GRANTED | separate target readiness and explicit workload approval |

## 10. Future sequence and non-goals

The next independent dependency is **W4.15-A3.12.43 — Disposable E0 Measurement Target Availability and No-op Control-Plane Readiness Review (documentation-only/static discovery)**. It will inspect whether an existing isolated runner can satisfy the target admission checklist and define the evidence needed for a no-op teardown proof. It does not provision a target or authorize workload execution.

After target readiness, callback contract implementation, measured Graph resource profile, Graph receipt integration, native observer lifetime and E0 workload approval remain distinct gates.

No Runtime/test/native/build changes, tests, py_compile, package installation, container/VM provisioning, stress/benchmark/memory-pressure/hung-callback experiments, numeric capacity selection, production assembly, IPC implementation, kernel/device/driver/firmware/GPU/display/audio hardware work, commit or push occurred in A3.12.38.
