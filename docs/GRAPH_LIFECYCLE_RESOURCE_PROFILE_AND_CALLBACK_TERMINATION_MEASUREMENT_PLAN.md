# W4.15-A3.12.25 — Graph Lifecycle Resource Profile & Callback-Termination Evidence Plan

**Status:** ACCEPTED — documentation-only measurement/evidence plan; no measurements executed; Graph Runtime NOT READY  
**Date:** 2026-12-08  
**Normative inputs:**
- `GRAPH_LIFECYCLE_RECEIPT_OPERATION_TOKEN_AND_RESOURCE_CANCELLATION_SCHEMA.md`
- `BOUNDED_INVOKE_COMPLETION_RECEIPT_AND_MANDATORY_DRAIN_PROTOCOL.md`
- `GRAPH_LIFECYCLE_DRAIN_STOP_CLOSE_ALL_STATE_MACHINE.md`
- `GRAPH_APPLICATION_LIFECYCLE_GATE_PHASE_CONTRACT.md`
- `OWNER_MUTATION_GATE_PROTOCOL.md`
- `COMPOSITOR_AGGREGATE_RESOURCE_PROFILE_AND_MEASUREMENT_PLAN.md`
- `W4_15_SHORT_GATE_DEPENDENCY_CUT_AND_E0_PROBE_DESIGN.md`

## 1. Decision and boundary

This plan defines how to produce reproducible, target-specific evidence for:

1. Graph lifecycle token/receipt/ledger capacity and memory;
2. bounded INVOKE concurrency and drain work;
3. retained lifecycle records/events and diagnostic payloads;
4. factory, dispatcher and close callback duration, cancellation checkpoints and termination acknowledgement;
5. Gate mandatory admission/coalescing behavior and the observability gap;
6. the combined Graph + Gate + other-owner aggregate resource budget.

**No measurement is performed in A3.12.25.** No numeric capacity is selected. No Runtime/test file, benchmark harness, stress workload or host instrumentation is added. The daily development host is not a measurement target. A later separately reviewed disposable software target or isolated CI runner is required.

This plan does not authorize Graph/Gate Runtime integration, production assembly, FramePublicationAuthority, compositor ledger/leases, E0 compositor measurements, VM/kernel/device/driver/firmware/hardware work or restricted tests.

## 2. Source-grounded baseline and current observability

The following are source facts, not measured performance guarantees:

| Area | Current source fact | What it does NOT prove |
|---|---|---|
| Active instances | Constructor accepts `max_instances` from 1 through 32; default is 8 | Per-instance INVOKE capacity, memory or callback concurrency |
| Retained lifecycle records | `MAX_RETAINED_LIFECYCLE_RECORDS = 256`; admission backpressures at the cap | Record byte size, safe retirement or aggregate owner memory |
| Lifecycle event history | deque maxlen 256 | Event byte budget; older events are silently aged out by deque behavior |
| INVOKE | `inflight` increments/decrements under Condition; no per-instance cap or admission receipt | Bounded dispatcher concurrency, completion backlog or exact receipt memory |
| Diagnostics | `error` stores formatted exception type and message | Maximum string length, traceback exclusion policy or owner-wide diagnostic bytes |
| Process memory | `snapshot()` reports process-global `/proc/self/status` VmRSS when available | Per-instance attribution, peak RSS, Python/native allocation split or causal ownership |
| Factory/dispatcher/close | Synchronous callbacks invoked on caller threads outside Condition | Cancellation request delivery, bounded callback duration or guaranteed termination |
| Close ownership | `close_claimed: bool` | CLAIMED/RUNNING/COMPLETED/FAILED distinction or callback completion receipt |
| Gate ordinary lane | Finite timeout/waiter capacity in `OwnerMutationConfig` | Target-appropriate measured settings or end-to-end lifecycle budget |
| Gate mandatory lane | Concrete Gate has bounded intent capacity (default 33), priority and duplicate coalescing | A durable receipt query, pending age, queue wait, hold duration distribution or Graph completion acknowledgement |
| Gate protocol | Concrete class implements `mandatory(intent)`; `OwnerMutationGateProtocol` currently declares only `hold()` and `deadline_exceeded()` | Type-level v2 compatibility for Graph/Frame consumers |
| Gate telemetry | Public state, `is_held`, `mandatory_outstanding`, deadline query | Historical counters/histograms or per-intent completion evidence |

Source review also confirms `AppInstanceRef` is currently reconstructed in lifecycle events and snapshots, `_source_revision` is supervisor-wide Python integer without explicit uint64 exhaustion handling, and `close_all()` closes admission then calls `stop()` sequentially rather than publishing an atomic owner-wide barrier. These are implementation defects/readiness blockers, not values to be calibrated away.

## 3. Measurement authority and target isolation

### 3.1 Permitted future target

Measurements may run only after a separate readiness review approves one of:
- a disposable E0 software environment with a frozen image and explicit cleanup boundary; or
- an isolated CI runner whose machine identity, resource quota and lifecycle are recorded.

No stress, memory-pressure, callback-hang or concurrency experiment may run on the daily development host. Do not use real hardware devices, kernel/driver paths, VM guests or physical I/O in this Graph measurement slice.

### 3.2 Frozen run identity

Every run must record:
- target ID/class, architecture, OS/kernel build and relevant ABI;
- Python implementation/version/build/ABI, allocator configuration and GC configuration;
- CPU/memory quota and process/thread limits;
- Mainspace source revision plus hashes of Graph, Gate, spatial contracts and all contract documents;
- measurement harness version and exact dependency lock/environment image digest;
- Graph/Gate config values under test (clearly marked experimental, not accepted profile values);
- workload corpus and scenario manifest hashes;
- cold/warm state, repetitions, concurrency schedule and random seeds;
- instrumentation providers, coverage and blind spots;
- raw samples, event stream, logs, exit status and artifact hashes.

A profile is valid only for the exact target/build/config envelope. A change in interpreter, allocator, OS, source contract, callback adapter or workload requires remeasurement or a documented equivalence review.

## 4. Graph resource inventory and accounting model

The measurement model must count simultaneous live ownership, not sum unrelated component-local maxima.

| Allocation/lifetime class | Measure | Canonical accounting owner |
|---|---|---|
| Per-instance ledger | token, slot, admission receipt, completion receipt, STOP/close state and synchronization metadata | Graph lifecycle ledger |
| Active INVOKE reservation | fixed slot metadata per accepted invocation; payload must not be retained by ledger | Graph lifecycle ledger |
| Completion ingress | pre-reserved slot occupancy, pending receipt and drain marker | Graph lifecycle ledger |
| Lifecycle records/events | record and event object graph, retained identity references, deque/container overhead | Graph supervisor |
| Diagnostics | primary/secondary bounded summaries, classification, digest and retained bytes | Graph supervisor |
| AppInstanceRef/capability references | canonical object and references retained by events/receipts/frame authority | Graph + shared aggregate profile; no duplicate object charge if identity-sharing is proven |
| Gate tickets | ordinary waiters, mandatory intents, ticket objects and condition state | OwnerMutationGate |
| Callback execution | callback-owned application memory, thread stack/native allocations and external resources | callback/application owner; separately measured, included in system envelope where attributable |
| Close_all snapshot/barrier | retained instance identity set, STOP obligations and barrier receipt | Graph supervisor |
| Measurement instrumentation | tracemalloc/event buffers/log buffers/profiler overhead | probe itself, separately identified; subtract only with validated methodology |

Rules:
- Count Python object/container overhead using the exact target interpreter/build; shallow `sys.getsizeof` alone is insufficient.
- Preserve both logical payload bytes and measured retained/peak allocator/process bytes.
- Shared immutable object identity may be charged once only if the same backing object and lifetime are proven; otherwise charge copies.
- Probe instrumentation memory is not silently treated as zero. Bound it, isolate it or report it separately.
- Do not claim per-instance RSS from process-global RSS. Use explicit per-instance allocation ownership tags for attributable objects and process-level peak as an independent aggregate cross-check.
- Unknown native/provider allocations or unbounded application-owned memory must remain explicit profile exclusions/risks, not disappear from the sum.

## 5. Workload and measurement matrix

All scenarios run against a disposable isolated target, in a deterministic schedule, with raw event records.

| ID | Scenario | Required observations / acceptance evidence |
|---|---|---|
| G-M01 | Cold supervisor construction | baseline retained objects/bytes; initialization transient peak |
| G-M02 | Instance cardinality sweep | live instance records, canonical refs, lifecycle events, per-instance metadata; cap and backpressure behavior |
| G-M03 | Retained-record saturation | exact admission point, retained count/bytes, no mutation after rejection; behavior when terminal records cannot retire |
| G-M04 | INVOKE concurrency sweep | active slots, inflight count, dispatcher concurrency, admission latency, reject/backpressure before callback |
| G-M05 | Completion burst | completion facts arriving concurrently, pending slot high-water, mandatory drain wait/hold time, batch work and exact-once settlement |
| G-M06 | STOP during INVOKE | time to revoke, time waiting for inflight, callback completion, close claim/receipt and retained resources |
| G-M07 | START factory cancellation | factory return after cancellation, created object lifetime, unique close claim and no premature terminal receipt |
| G-M08 | Dispatcher failure | failure transition, receipt settlement, primary/secondary diagnostic retention, close callback and cleanup |
| G-M09 | Close callback duration | callback start/end, cancellation request/checkpoints, termination acknowledgement, retained bytes while pending |
| G-M10 | Callback ignores cancellation | remains visibly pending; no fabricated receipt, no inflight decrement, no resource release; bounded operator-visible state |
| G-M11 | close_all burst | barrier snapshot size, number of per-instance drains, total mandatory intents, callback overlap, final quiescence proof |
| G-M12 | Gate ordinary contention | queue wait distribution, timeout/rejection before owner mutation, ordinary capacity high-water |
| G-M13 | Gate mandatory contention/coalescing | intent capacity, duplicate callers, execute true/false, wait duration, no dropped receipt, DRAINING behavior |
| G-M14 | Diagnostic worst-case input | maximum allowed classification/digest/string bytes; reject or truncate according to frozen schema before retention |
| G-M15 | Repeated lifecycle churn | retained records/events, identity references, terminal retirement behavior, long-run memory trend |
| G-M16 | Failure injection at every phase | reservation rollback, callback exception, drain retry, stale token and shutdown behavior; exact-once resource release |
| G-M17 | Shutdown with pending callback | remains non-quiescent; no Gate CLOSED or false STOPPED while callback can still access resources |
| G-M18 | Instrumentation cross-check | tagged allocation totals versus Python allocator and process peak; unexplained residual reported |

A measurement run is invalid if it omits the maximum declared concurrency/lifetime envelope, uses only average workload, silently kills a callback, or reports only final retained memory without transient peak.

## 6. Callback termination evidence protocol

### 6.1 Trusted wrapper observations

A future host-owned wrapper (not application code) records immutable observation events with:
- operation token ID and exact AppInstanceRef scope;
- callback kind: FACTORY, DISPATCHER, CLOSE;
- callback invocation start/end monotonic timestamps;
- cancellation request ID/time and signal-delivery result;
- callback checkpoint sequence and timestamps, if the callback API supports checkpoints;
- callback return/exception classification (bounded, no traceback retention);
- terminal resource-handoff acknowledgement time;
- target/thread identity and instrumentation provenance.

These events are probe evidence, not lifecycle receipts and not permission for the wrapper to mutate Graph state. The Graph ledger remains sole owner of operation/terminal receipts.

### 6.2 Required cancellation experiments

For each callback kind, exercise:
1. immediate normal return;
2. bounded cooperative work with checkpoints;
3. cancellation requested before callback starts;
4. cancellation requested while callback is running;
5. cancellation at each supported checkpoint;
6. callback raises before/after cancellation;
7. callback blocks in a foreign/non-cooperative call;
8. callback ignores cancellation indefinitely (bounded observation window only; do not leave a live process behind);
9. callback returns after timeout observation;
10. cleanup/resource handoff fails or is delayed.

Record distributions and worst observed checkpoint/termination latency. Observed maxima are not automatically hard guarantees. Any guaranteed upper bound must come from a documented callback contract plus enforceable execution model, not from a finite sample.

### 6.3 Termination acceptance rule

A terminal completion receipt may be emitted only after the trusted wrapper proves the callback has returned/raised and no longer accesses application/runtime resources, and resource handoff is complete. Timeout, thread liveness sampling, cancellation request delivery, or elapsed wall time alone is insufficient.

If a callback does not terminate:
- preserve its pending operation and resource reservations;
- expose PENDING/FAILED-with-pending-cleanup according to the reviewed operator policy;
- do not decrement inflight or publish STOPPED/QUIESCENT;
- do not force-kill a Python thread;
- the isolated experiment must be terminated by disposing of the entire test target, with that teardown clearly distinguished from a successful application callback completion.

No measurement may convert a hung callback into a synthetic successful close.

## 7. Gate Protocol v2 evidence and known API gap

The current concrete Gate supports ordinary `hold()`, mandatory `mandatory(intent)`, `deadline_exceeded()`, `begin_draining()`, `close()`, and public state/held/outstanding observations. However:

- the structural `OwnerMutationGateProtocol` omits `mandatory()`;
- duplicate intent callers wait until the original intent disappears and receive `execute=False`;
- the Gate exposes no receipt lookup or per-intent terminal result;
- no public wait/hold histograms, per-intent age, queue high-water history or cancellation signal exists.

The future evidence adapter must therefore record caller-side timestamps and exact stable intent IDs around the public protocol, without reading private locks/queues or becoming a second Gate. It must prove:
- mandatory priority over ordinary waiters;
- intent capacity exhaustion blocks without allocating unbounded tickets;
- duplicate coalescing never causes a completion fact to be dropped;
- every execute=False caller checks its own Graph receipt and retries the same stable intent while pending;
- DRAINING rejects ordinary admission while mandatory lifecycle settlement remains possible;
- Gate close is impossible with holders, waiters or outstanding intents.

The protocol declaration mismatch and missing durable receipt observability are source/API blockers. Do not hide them with a test-only adapter or claim Protocol v2 complete from measurements alone.

## 8. Profile derivation and acceptance

A versioned immutable `GraphLifecycleResourceProfile` must be derived from:
- per-instance and owner-wide object/byte inventory;
- max instances and max inflight concurrency supported by the selected workload;
- completion slot reservation and bounded drain batch;
- maximum retained records/events/diagnostics and retirement lifetime;
- Gate mandatory/ordinary capacities and measured contention envelope;
- callback execution/termination behavior and maximum simultaneously pending callbacks;
- shared aggregate resource budget with FramePublicationAuthority, Shell, Presentation, compositor and other participating owners;
- target quotas, allocator overhead, native memory and justified conservative margin.

The profile records raw evidence references, workload hashes, instrumentation coverage, uncertainty/margin rationale, independent review and exact target/build compatibility.

No numeric cap is accepted merely because it fits current tests, current defaults, `max_instances=32`, a convenient round number or one successful run. No limit may exceed the shared aggregate budget by double-counting shared allocations or ignoring pending callback resources.

Missing measurement, unknown allocation class, unexplained peak residual, unsupported callback termination, stale profile or incompatible Gate capacity means Runtime admission remains unavailable/fail-closed.

## 9. Required evidence artifacts

A future measurement run must produce:
1. frozen target/build/config manifest;
2. workload/scenario manifest and hashes;
3. probe source revision and version;
4. raw allocation/lifecycle/Gate/callback event stream;
5. raw Python allocator and process-level memory samples;
6. per-scenario peak/retained/latency summaries with uncertainty;
7. callback cancellation/termination report, including non-cooperative outcomes;
8. per-class allocation ownership/lifetime table;
9. aggregate budget reconciliation and unexplained residual list;
10. immutable profile candidate and independent review record;
11. explicit pass/fail/NOT READY disposition.

Raw evidence must be retained in the project records/artifact location with stable hashes; the profile must not rely on a hand-copied summary.

## 10. Dependency order and next gate

1. **A3.12.25 (this work):** freeze measurement/evidence method; no probe or measurement.
2. **A3.12.26:** source-readiness review of exact measurement-only probe seam, callback wrapper observability, Gate adapter boundary, isolated target requirements and a narrow file/test allowlist. No runtime behavior changes.
3. **Future probe slice:** implement only the approved standalone measurement harness in the isolated target; no production ledger or Graph/Gate mutation.
4. **Profile review:** independently validate measurements, conservative limits and aggregate compatibility.
5. **Separate Runtime readiness review:** re-review exact Graph/Gate source seams, canonical AppInstanceRef, mandatory receipt observability, cancellation semantics and tests before any integration allowlist.
6. **Runtime implementation:** only after all prior gates pass; then repeat the frozen workload for conformance.

This preserves the acyclic direction: source inventory → evidence-only probe → measured immutable profile → production resource owner → conformance. The probe is not a second owner.

## 11. Acceptance and exclusions

A3.12.25 is accepted as a documentation-only plan when source facts are traceable, workload coverage is falsifiable, callback timeout semantics are explicit, the Gate observability gap is visible, and no guessed capacity is presented as measured.

**Current decision: Graph Runtime NOT READY; no measured GraphLifecycleResourceProfile exists.** No Runtime/test changes, tests, py_compile, benchmarks, memory stress, callback-hang experiments or host instrumentation were performed. No numeric capacity or duration limit is selected. No commit/push or hardware/low-level work occurred.
