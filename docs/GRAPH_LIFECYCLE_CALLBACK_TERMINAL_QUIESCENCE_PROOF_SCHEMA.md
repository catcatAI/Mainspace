# Graph Lifecycle Callback-Terminal / Probe-Quiescence Proof Schema

**Work package:** W4.15-A3.12.35  
**Status:** ACCEPTED — documentation-only proof-schema reconciliation; Graph Runtime / Probe implementation NOT READY  
**Date:** 2026-12-08  
**Normative parents:**
- [Graph lifecycle receipt / operation-token / resource-cancellation schema](GRAPH_LIFECYCLE_RECEIPT_OPERATION_TOKEN_AND_RESOURCE_CANCELLATION_SCHEMA.md)
- [Bounded INVOKE completion receipt and mandatory drain protocol](BOUNDED_INVOKE_COMPLETION_RECEIPT_AND_MANDATORY_DRAIN_PROTOCOL.md)
- [Graph lifecycle drain / STOP / close_all state machine](GRAPH_LIFECYCLE_DRAIN_STOP_CLOSE_ALL_STATE_MACHINE.md)
- [Pure-Python optional native Probe adapter availability / quiescence contract](GRAPH_PURE_PYTHON_OPTIONAL_NATIVE_PROBE_ADAPTER_AVAILABILITY_QUIESCENCE_CONTRACT.md)
- [Graph callback observation and Gate measurement adapter contract](GRAPH_LIFECYCLE_CALLBACK_OBSERVATION_AND_GATE_MEASUREMENT_ADAPTER_CONTRACT.md)
- [Graph lifecycle resource profile and callback-termination measurement plan](GRAPH_LIFECYCLE_RESOURCE_PROFILE_AND_CALLBACK_TERMINATION_MEASUREMENT_PLAN.md)
- [Producer admission / Graph shutdown source-readiness review](GRAPH_PROBE_PRODUCER_ADMISSION_AND_LIFECYCLE_SHUTDOWN_SOURCE_READINESS_REVIEW.md)

## 1. Decision

This document defines one proof surface for the proposition:

> For a particular Graph owner generation and a particular Probe run, no callback belonging to the stopped workload can still begin, execute, or publish an observation after the Probe closes observer admission and finalizes its evidence.

The primary proof is **Graph-owned lifecycle terminality**, not an independently counted Probe producer population. Graph must first close ordinary admission, settle every accepted START and INVOKE, settle every unique CLOSE callback, and publish immutable per-instance terminal receipts plus the owner-wide close_all barrier receipt. Only then may the Probe close observer admission, drain/reconcile its bounded ring, take its final native snapshot, release provider references and close the provider.

**A3.12.35 decision:** the independent Probe active-producer count proposed by A3.12.33 is redundant as a second proof of *Graph callback termination* if and only if the ordering invariants in this schema are implemented and proven. It is not redundant as a check that the Probe's own bounded observer operation has returned before ring drain/provider destruction. A minimal in-flight observer-operation guard may remain inside the ring/provider lifetime boundary, but it must not be represented as an independent callback census or used as a substitute for Graph receipts.

This is a contract reconciliation only. It does not implement Graph tokens/receipts, callback wrappers, observer ring, producer guard, native atomics, Gate Protocol v2, assembly root, FramePublicationAuthority, measurement profile, tests or CI.

## 2. Authority and proof ownership

| Fact | Canonical owner | Proof artifact |
|---|---|---|
| START/INVOKE admission closed | GraphApplicationSupervisor | Owner-wide close_all barrier receipt |
| Every accepted START settled | GraphApplicationSupervisor | Per-instance start terminal receipt |
| Every accepted INVOKE settled | GraphApplicationSupervisor | Exact admission/completion receipts acknowledged; inflight = 0 |
| Every unique application.close callback settled | GraphApplicationSupervisor | Exact close claim + close completion receipt |
| Instance has no remaining lifecycle obligation | GraphApplicationSupervisor | Immutable per-instance terminal receipt |
| All retained instances covered by shutdown are terminal | GraphApplicationSupervisor | Immutable owner-wide close_all barrier receipt |
| Observer event BEGIN/END ordering | Trusted host callback wrapper + Probe adapter | Bounded observation records and sequence reconciliation |
| No admitted observer write remains in progress | Probe ring/provider lifetime boundary | Internal operation guard reaches zero after observer calls return |
| Ring drained and loss accounted | Probe host | Final drain/reconciliation result + native loss/incomplete snapshot |
| Native provider safe to destroy | Probe host | Final snapshot frozen and all native references released |

Graph alone owns lifecycle truth. The Probe does not own or infer Graph state; it consumes immutable receipts supplied by Graph. The observer does not own lifecycle state, cannot acknowledge Graph receipts, and cannot make a pending callback terminal.

Tokens and receipts remain host-created opaque values. Callback arguments/results, exception objects, tracebacks, application objects and provider handles are excluded from lifecycle receipts.

## 3. Canonical callback boundary protocol

Every external callback boundary is wrapped by trusted host code. The reviewed current Graph source has six callback call sites: FACTORY ×1, DISPATCHER ×1, CLOSE ×4. The conceptual callback kinds remain three; each individual callback is bound to one exact operation token and AppInstanceRef where applicable.

For each callback that has a reserved Graph operation:

1. Graph reserves the operation token and all bounded ledger/receipt capacity before external execution.
2. The host wrapper attempts to publish an observer BEGIN event using the exact operation token, callback kind and AppInstanceRef scope.
3. The wrapper invokes the callback outside Graph Condition and OwnerMutationGate.
4. After callback return/raise, and after the wrapper has completed the defined resource handoff, it attempts to publish the matching observer END event.
5. Only after END publication attempt has returned does the wrapper publish the Graph completion fact into its pre-reserved receipt slot.
6. The wrapper releases all callback-local references that could keep the provider alive before Graph terminal proof can be considered complete.

Observer BEGIN/END are telemetry, not lifecycle receipts. Failure to record either event must not change callback behavior or Graph settlement. It monotonically marks that Probe run evidence-incomplete. The wrapper must never block waiting for ring capacity, Gate, Graph drain, logging, file I/O, or provider shutdown.

The critical happens-before relation is:

`callback return/raise + resource handoff` → `observer END attempt returns` → `Graph completion fact publication` → `mandatory drain acknowledgement` → `Graph terminal receipt`.

The END attempt must finish before the Graph completion fact is published. This ensures that observing all Graph terminal receipts proves that no corresponding callback can still write a later END event.

### 3.1 START / FACTORY

- START token and completion slot are reserved before factory invocation.
- FACTORY BEGIN is attempted after reservation and immediately before calling the factory.
- FACTORY END is attempted after factory return/raise and before the start completion fact is published.
- If STOP/close_all wins while factory is running, a late-created application is never activated. The cancellation path reserves the unique CLOSE claim before releasing the owner transition.
- The factory's START terminal receipt is not published until the late-created application has either been closed by that exact claim and its close completion acknowledged, or factory failure proves no application object was produced and close is NOT_REQUIRED.
- A concurrent STOP joins the exact START/CLOSE receipts. It cannot publish STOPPED while factory or cleanup close remains pending.

### 3.2 INVOKE / DISPATCHER

- Admission receipt and completion slot are reserved before dispatcher invocation.
- DISPATCHER BEGIN/END bracket the external dispatcher callback.
- END attempt returns before the immutable completion fact is placed in the reserved slot.
- Completion ingress is fact transport only; it does not decrement inflight or mutate lifecycle.
- The bounded mandatory drain acknowledges the exact receipt and decrements inflight exactly once under Gate → Graph Condition.
- Each accepted INVOKE remains unsettled until its own receipt is acknowledged, even when mandatory-intent callers coalesce or receive execute=False.
- STOP/revocation has priority over successful late completion. Dispatcher failure is still settled and recorded; it cannot restore RUNNING.

### 3.3 CLOSE

- One unique close claim is reserved before invoking application.close().
- CLOSE BEGIN/END bracket the actual close callback, including factory-cancellation and dispatcher-failure cleanup paths.
- END attempt returns before close completion fact publication.
- The exact close completion receipt is acknowledged by the same per-instance mandatory drain.
- No caller may publish STOPPED or a terminal receipt while the close claim is CLAIMED/RUNNING or its completion receipt is pending.
- A close callback is invoked at most once per application-object generation. Failure is terminal cleanup failure; it does not authorize an automatic second invocation.

## 4. Required immutable Graph proof receipts

This schema reuses the exact identity and sequence rules from A3.12.24; it does not introduce a parallel token namespace.

### 4.1 Per-instance terminal receipt

One immutable terminal receipt is published once per canonical AppInstanceRef generation, after all applicable conditions hold:

- START factory outcome is terminal; any late-created application has been closed and that close receipt acknowledged, or close is explicitly NOT_REQUIRED.
- Every accepted INVOKE admission has one acknowledged completion receipt.
- inflight is exactly zero and equals the number of active admission tokens not yet acknowledged (therefore the active token set is empty).
- STOP/revocation obligation, when requested, is acknowledged.
- The unique close claim is NOT_REQUIRED or its exact close completion receipt is acknowledged.
- No per-instance mandatory drain, completion ingress, close completion fact or other lifecycle obligation remains pending.
- All callback END publication attempts for this instance have returned before their corresponding Graph completion facts were published.

The receipt carries exact owner scope, exact canonical AppInstanceRef identity, final lifecycle state/revision, START outcome, close outcome, completion sequence and bounded failure classification/digest. It contains no callback, application, dispatcher, arbitrary result, exception object, traceback or provider reference.

A terminal FAILED instance may still be terminal for callback-quiescence purposes only if every callback and cleanup obligation has actually settled. FAILED does not mean resources were successfully released; the receipt must preserve close/resource-handoff failure classification. A permanently hung callback remains visibly pending and prevents terminal receipt publication.

### 4.2 Owner-wide close_all barrier receipt

One immutable owner-wide receipt is shared by all repeated close_all callers for the same owner generation and barrier operation.

Its PUBLISHED/QUIESCENT proof requires:

- Ordinary START/INVOKE admission is atomically closed.
- The barrier's exact snapshot covers every retained canonical AppInstanceRef generation in scope.
- Every accepted START operation in the snapshot has a terminal start receipt.
- Every accepted INVOKE token is acknowledged; no active token or pending completion remains.
- Every unique CLOSE claim is NOT_REQUIRED or has one acknowledged close completion receipt.
- Every covered instance has its immutable terminal receipt.
- Every per-instance mandatory drain and the owner-wide barrier drain is settled.
- No callback belonging to the covered workload can still execute or begin.

The barrier receipt is not equivalent to shared OwnerMutationGate CLOSED. Only the production assembly root may close the shared Gate after Graph and every other participating owner prove quiescence.

## 5. Probe shutdown protocol — normative order

The following order is mandatory for a complete measurement run:

| Phase | Owner/action | Required evidence / exit condition |
|---|---|---|
| P0 | Probe host freezes run identity and enables the optional provider explicitly | Provider/build/target identity validated; otherwise run is UNAVAILABLE and normal Graph behavior is unchanged |
| P1 | Workload controller requests Graph close_all | Exact owner-wide barrier token/receipt returned; new ordinary admissions rejected |
| P2 | Graph lifecycle owner drains accepted work | All START/INVOKE/CLOSE operations settle; every per-instance terminal receipt and close_all QUIESCENT receipt acknowledged |
| P3 | Probe host closes observer admission | No new observer operation may begin; Graph proof guarantees no future callback BEGIN/END attempts |
| P4 | Probe host waits for already-admitted observer operations | Internal observer-operation guard is zero; this is ring/provider call lifetime only, not Graph callback count |
| P5 | Probe host drains ring to empty and reconciles sequence/loss state | All retained events drained in bounded batches; no unexplained sequence gaps; ring/provider reports no in-progress observer operation |
| P6 | Probe host takes final native snapshot | loss_count == 0 and sticky incomplete == false, plus all non-native evidence checks pass |
| P7 | Probe host freezes evidence and releases provider references | No wrapper/ring/native counter references remain |
| P8 | Probe host closes native provider | Idempotent close after final snapshot and reference release |

P1–P2 are Graph lifecycle work and must not wait for Probe drain/provider shutdown. P3–P8 are Probe host work and must not hold Graph Condition or OwnerMutationGate. Graph shutdown never calls into the Probe and never waits for telemetry.

A Probe run that was enabled after callbacks had already begun, missed a callback boundary, lost an event, or lacks exact Graph terminal receipts cannot claim complete callback coverage. It may still produce explicitly incomplete diagnostic evidence if safe to do so.

## 6. Is an independent producer count necessary?

**Not as a second Graph callback count.** The six callback wrappers are nested within accepted Graph lifecycle operations. If every wrapper follows §3, and Graph only acknowledges/publishes terminal receipts after wrapper END publication attempt and callback resource handoff, then the conjunction of all covered Graph terminal receipts proves that no callback producer remains and no later callback event can be emitted for that workload.

**A narrower observer-operation guard remains necessary unless the ring/provider API itself supplies an equivalent lifetime proof.** This guard protects the observer implementation from being drained or destroyed while an already-admitted observer method is still writing to the ring/native counter. It counts in-progress observer calls, not callbacks that Graph may later start. It is closed only after Graph terminal receipts are obtained, and its zero condition is checked before final ring drain/provider snapshot/close.

The A3.12.33 proposal's generic active-producer admission token must therefore be split into:
- **Graph callback admission/termination:** exclusively Graph tokens, completion receipts, close claims and terminal receipts.
- **Probe observer-call lifetime:** a minimal non-blocking in-progress call guard or equivalent ring/provider synchronization, local to the Probe.

Do not add a second independent per-callback counter, a second lifecycle queue, a Python lock that can block callbacks, or a provider-level shutdown callback into Graph. The exact implementation primitive remains unselected until the native lifetime/API review is complete. If a safe non-blocking observer-call guard cannot be proven on the approved target, the provider remains unavailable for complete evidence; do not weaken Graph proof.

## 7. Failure and incomplete-evidence semantics

| Condition | Graph lifecycle result | Probe result |
|---|---|---|
| Observer provider absent/disabled | Unchanged | DISABLED / UNAVAILABLE; no callback dependency |
| BEGIN or END event dropped/contention/loss | Callback continues; Graph receipt still settles | Evidence-incomplete sticky |
| Graph callback returns after a timeout observation | Receipt only after actual return and handoff | Remains pending until exact Graph receipt |
| Callback ignores cancellation or never returns | Instance/barrier remains pending; resources retained | No P3 finalization, no final snapshot/close |
| Factory returns after STOP wins | No RUNNING/capability; exact close claim required | Wait for factory and close receipts |
| Close callback is still running | No STOPPED/terminal receipt | No finalization |
| Duplicate mandatory intent returns execute=False | Caller checks exact receipt and retries while pending | No inference from coalescing result |
| Graph receipts terminal but observer call still active | Graph proof stands; Probe observer guard not quiescent | Wait; no drain/snapshot/close |
| Observer guard deadline expires | Graph unaffected | Remains QUIESCING; no fabricated zero or final snapshot |
| Ring drain/sequence reconciliation fails | Graph unaffected | Evidence-incomplete; provider teardown only after safe reference quiescence |
| Native loss count > 0 or sticky incomplete | Graph unaffected | Evidence-incomplete |
| Target must be forcibly disposed | Target disposal is not callback completion | Evidence incomplete; no synthetic Graph receipt |

No timeout, thread-liveness sample, cancellation request, elapsed duration, target kill or zero native loss counter may fabricate Graph callback termination.

## 8. Resource-profile implications

The proof schema introduces no numeric capacity. Before implementation, the versioned Graph/aggregate resource profile must still bound:

- max_instances (compatible with the existing hard ceiling of 32);
- max_inflight_per_instance and completion drain batch;
- token, receipt, acknowledgement, close claim and terminal receipt slots/bytes;
- per-instance and owner-wide diagnostics;
- close_all barrier snapshot identity/receipt bytes;
- observer ring capacity, event bytes, observer-operation guard and native counter lifetime;
- maximum simultaneously pending factory/dispatcher/close callbacks and their retained resources;
- Gate ordinary/mandatory capacity and bounded drain work/hold time;
- target/build-specific memory and callback termination evidence.

No cap is inferred from current defaults, existing test counts, max_instances, or a convenient round number. If callback termination cannot be guaranteed, pending callbacks retain their slots/resources and the Graph owner remains non-quiescent. If Probe observer lifetime cannot be proven, provider close is unavailable. The daily development host remains excluded from stress, memory-pressure and hung-callback measurements; isolated CI/E0 requires a separate readiness and authorization gate.

## 9. Six-axis minimal-cut audit

| Axis | Reconciled rule | Cycle/duplication avoided |
|---|---|---|
| Import/module | Neutral token/receipt schemas; Probe consumes receipts without Graph imports from Probe | No Graph ↔ Probe import cycle |
| Call/control | Graph invokes wrapper; wrapper emits observer facts then Graph completion; Probe host shuts down only after Graph receipts | No Probe callback into Graph or shutdown inversion |
| Data/identity/revision | Exact canonical AppInstanceRef and operation token; observer event references token identity | No reconstructed identity or parallel sequence authority |
| Lifecycle | Graph exclusively owns callback admission, termination, close claims and terminal receipts | No second producer census masquerading as lifecycle |
| Resource/lease/lock | One bounded Graph ledger; one Probe ring; narrow observer-call lifetime guard; Gate → Condition; callbacks and waits outside locks | No second unbounded queue, lock inversion or premature native free |
| Security/authority | Host-created receipts; app callback cannot mint/acknowledge lifecycle facts or close provider | No application-controlled terminality |

## 10. Required future focused acceptance matrix

These are required test scenarios for a later exact source-readiness review; they are **not** an implementation allowlist:

1. FACTORY END publication attempt precedes START completion ingress and START terminal receipt.
2. Factory cancellation races STOP; no STOPPED before late-created application close completion.
3. Factory failure races STOP/close_all; exact START terminal receipt and no stranded waiter.
4. Multiple INVOKE completions race one drain; each END precedes its own completion ingress and exact acknowledgement.
5. Completion arrives after drain snapshot; execute=False caller retries same intent until its own receipt is acknowledged.
6. STOP/close_all races dispatcher success/failure; no late RUNNING and no premature terminal receipt.
7. Each of four CLOSE call paths emits one BEGIN/END pair and exactly one close completion receipt.
8. Dispatcher-failure close races STOP; STOP joins the exact close claim/completion receipt.
9. Multiple STOP and close_all callers join one exact owner barrier and per-instance receipts.
10. Observer BEGIN/END loss marks evidence incomplete without delaying or changing Graph callback result.
11. Graph terminal receipts are all present while a deliberately blocked observer operation remains active; Probe must not drain/snapshot/close until observer guard reaches zero.
12. A callback that never returns prevents Graph terminal receipt and Probe finalization; no timeout fabricates completion.
13. Final ring drain, native snapshot, reference release and provider close occur in the exact P3–P8 order.
14. No callback, wait, Probe drain or provider close occurs under Gate or Graph Condition; no Graph Condition → Gate acquisition.
15. Shared Gate CLOSED is not inferred from Graph close_all QUIESCENT alone.

## 11. Readiness decision and explicit exclusions

**Decision: A3.12.35 schema reconciliation ACCEPTED; Graph lifecycle Runtime and Probe implementation remain NOT READY.**

The following blockers remain independent and must be closed in dependency order:

1. Neutral Runtime receipt/token types and structural protocol readiness.
2. Versioned measured Graph + aggregate resource profile.
3. Explicit cooperative cancellation/termination and resource-handoff contract for FACTORY, DISPATCHER and CLOSE.
4. Gate Protocol v2 declaration and public mandatory intent/receipt/quiescence semantics.
5. Canonical AppInstanceRef retention and Graph operation/receipt/close_all implementation readiness.
6. Optional native probe C/Python object lifetime, atomic semantics, observer-operation guard and isolated CI build/artifact policy.
7. Exact Graph wrapper/Probe source seams and focused test allowlist.
8. Separate production assembly root, shared Gate injection, FramePublicationAuthority and consumer integration.

No Runtime/native/build/test file changes, tests, py_compile, package installation, native compilation, E0/stress/benchmark/hung-callback experiment, numeric capacity selection, Graph/Gate integration, persistence, IPC, VM, kernel, device, driver, firmware, GPU, display, audio or hardware work occurred or is authorized by this schema. No commit/push.
