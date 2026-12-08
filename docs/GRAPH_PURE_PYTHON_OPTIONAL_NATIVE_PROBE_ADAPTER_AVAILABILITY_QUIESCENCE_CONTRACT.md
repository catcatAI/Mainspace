# Graph Pure-Python Optional Native Probe Adapter — Availability / Quiescence Contract

**Work item:** W4.15-A3.12.33  
**Status:** ACCEPTED — contract design only; Runtime/native implementation NOT READY  
**Date:** 2026-12-08

## 1. Purpose and boundary

Define the pure-Python host/probe adapter that may explicitly enable the optional native loss-accounting provider, report provider absence without affecting normal Mainspace operation, preserve evidence-incomplete status, and coordinate producer quiescence before final snapshot and native object close.

This adapter is measurement infrastructure. It is not part of Graph lifecycle authority, application execution semantics, OwnerMutationGate, FramePublicationAuthority, resource ownership, or production startup requirements.

Authority remains separated:

- Graph owns callback invocation and lifecycle state.
- The bounded observation ring owns event slots, sequence and drain cursors.
- The native counter owns only its two diagnostic atomic scalars.
- The pure-Python adapter owns provider selection, probe availability, run-level evidence status, drain orchestration and producer-quiescence coordination.
- The isolated probe/target owner owns workload, artifact persistence, target teardown and final run disposition.

No adapter state or event is a Graph lifecycle receipt, capability, cancellation acknowledgement, resource-handoff proof or permission.

## 2. Import and enablement policy

The base mainspace-runtime package remains pure Python and independent of the optional native distribution.

1. Importing runtime, runtime.graph, CLI modules, or normal Mainspace startup must not attempt to import mainspace_probe_native or its _atomic extension.
2. The optional adapter module itself must remain import-safe without the native distribution installed. It may use standard-library imports only at module import time.
3. Provider import is attempted only by an explicit probe-owner action (for example, enable_probe()), outside Graph Condition, OwnerMutationGate, application callbacks and normal application startup.
4. The probe owner supplies an explicit enable request and the expected provider contract/version. There is no automatic enablement merely because the optional package happens to be installed.
5. No environment-variable side channel, import hook, monkey-patching, implicit auto-discovery, or Graph facade import may activate observation.
6. A disabled probe has a no-op path. Normal runtime behavior must not depend on provider availability, provider build tools, compiler, ABI, or CI.
7. Provider loading and counter construction occur before observation is marked ACTIVE. Partially initialized providers are closed/discarded outside Graph locks and never exposed to callback producers.

The adapter must not install packages, invoke a compiler, access the network, or modify sys.path to locate a provider.

## 3. Typed availability and bounded failure reasons

The Python adapter exposes a stable, immutable availability result. Exact Python type names may be selected during implementation, but the semantic fields are fixed:

- availability: DISABLED, AVAILABLE, or UNAVAILABLE;
- reason: one bounded enum, never arbitrary exception text;
- provider_id and provider_contract_version, present only when validated;
- target_fingerprint, containing only approved bounded build/ABI identity fields;
- evidence_complete: initially false until the run has passed final reconciliation.

Required bounded reason codes:

| Reason | Meaning |
|---|---|
| NOT_REQUESTED | Probe was not explicitly enabled |
| PACKAGE_MISSING | Optional distribution/module is absent |
| IMPORT_FAILED | Import failed for a non-absence reason |
| ABI_MISMATCH | Interpreter, SOABI, architecture or provider ABI is incompatible |
| CONTRACT_MISMATCH | Required API/version/capability is absent |
| INITIALIZATION_FAILED | Counter creation or validation failed |
| ATOMIC_NOT_LOCK_FREE | Any required atomic field failed lock-free validation |
| PROVIDER_CLOSED | Provider was already closed or is unusable |
| PROVIDER_OPERATION_FAILED | Native operation failed or returned an invalid status |
| PRODUCER_QUIESCENCE_UNCONFIRMED | Final producer quiescence could not be established |
| LOSS_ACCOUNTING_INCOMPLETE | Counter reports loss, contention, saturation or sticky incomplete |
| OBSERVATION_DRAIN_INCOMPLETE | Ring could not be completely drained/reconciled |
| TARGET_TERMINATED_EARLY | Target ended before final drain/snapshot |

Exception messages, tracebacks, arbitrary repr(), paths, callback payloads and user data must not be retained as reason values. Internal diagnostic logs, if any, belong to the probe host and are subject to separate bounded redaction/retention rules.

The adapter catches optional-provider import/initialization/operation failures at its boundary. It never allows such a failure to escape into Graph callback execution or normal runtime startup.

## 4. Adapter surface and callback-path restrictions

The adapter has two distinct surfaces.

### 4.1 Host/probe control surface

Callable only from probe-owned control code, outside Graph Condition, Gate and application callbacks:

- enable_probe(expected_contract, target_manifest) — explicit provider import, validation and counter construction;
- availability() — immutable availability snapshot;
- drain_batch(max_items) — request one bounded ring drain batch;
- begin_quiescence() — close producer admission for finalization;
- wait_quiescent(deadline) — wait for exact producer-call count to reach zero, without holding Graph/Gate locks;
- finalize_snapshot() — only after quiescence; drain remaining slots and read final counter;
- close_provider() — only after final snapshot and all producer references have been relinquished;
- run_evidence() — immutable final status and bounded reason set.

These are orchestration operations, not callback APIs. They may allocate bounded host-side objects and perform artifact work only after ring locks are released.

### 4.2 Callback producer surface

Only the Graph-local observation producer may call a tiny, fixed adapter/native operation at the already-approved event-loss path. It must not call provider discovery, import machinery, availability formatting, snapshot, drain, close, logging, serialization or arbitrary Python callbacks.

The producer path is constrained to:
- check the already-published active/admission state using the ring's approved non-blocking producer protocol;
- write one fixed-shape preallocated event slot, or record one drop;
- on a dropped event, invoke the prevalidated native try_record_drop(counter) exactly once;
- return immediately to the original callback.

The callback producer must not create provider objects, acquire adapter lifecycle locks, wait for the host, retry a failed atomic operation, or inspect arbitrary exception objects. The exact Python-to-C call and return-value cost remains subject to native implementation review; no zero-allocation claim is made here.

If the native loss-accounting operation fails, the producer records only a pre-established bounded failure indication if that indication itself is safe and non-blocking; otherwise the host must conservatively mark the run incomplete through the ring/probe failure channel. It must never block or claim zero loss.

## 5. Evidence completeness is monotonic and independent of callback outcome

Run evidence begins incomplete and may become complete only after all required final checks pass. Once any incomplete condition is observed, the run cannot be upgraded back to complete.

The adapter maintains a bounded reason bitset/enum set, not an unbounded error list. At minimum, evidence is incomplete if:

- provider is absent, incompatible, not lock-free or fails initialization;
- any loss increment is non-zero;
- CAS contention, saturation or sticky incomplete is reported;
- provider call fails or yields an invalid result;
- producer quiescence is not established;
- ring drain is incomplete, sequence gaps remain, or BEGIN/END pairs cannot be reconciled;
- final snapshot is taken before quiescence;
- target/process terminates before final drain and final evidence capture;
- provider closes before final snapshot or producer release.

AVAILABLE means only that the optional provider initialized successfully. It does not mean the observation run is complete.

evidence_complete = true is permitted only after:
1. provider availability and target fingerprint are validated;
2. all callback producers are quiescent;
3. ring is fully drained and sequence/pair checks pass;
4. final native snapshot is read after quiescence;
5. loss count is zero and sticky incomplete is false;
6. target and artifact finalization checks pass.

A zero native loss count alone is never sufficient evidence.

## 6. Producer admission and quiescence protocol

Quiescence is an adapter/ring coordination fact, not a native counter feature and not a Graph lifecycle state.

### 6.1 Producer registration

The observation component has a fixed producer admission gate and a bounded active-producer count. A producer must obtain a non-blocking admission token before touching the ring or native counter. The token is released in a finally-equivalent path after its final observer operation.

- Admission is open only while the probe state is ACTIVE.
- No producer token is an AppInstanceRef, lifecycle token, capability or application resource lease.
- Token acquisition must be non-blocking. If admission is closed or cannot be obtained immediately, the event is omitted and the run is marked incomplete through a prevalidated bounded mechanism.
- Producer token accounting is internal to the observation subsystem and must not call Graph or Gate.

### 6.2 Begin quiescence

The probe host calls begin_quiescence() outside Graph/Gate locks:

1. Atomically transition adapter state from ACTIVE to QUIESCING and close new producer admission.
2. Ensure any producer that already obtained admission is allowed to finish its fixed bounded observer operation.
3. Do not cancel, interrupt, wait for, or alter the application callback itself.
4. New callback boundaries after admission closure are not observed; therefore the run is incomplete unless the workload contract proves no further callback can begin before this transition. The adapter must not infer that proof from its own admission gate.

This distinction is essential: closing observer admission prevents new telemetry writes; it does not stop Graph callbacks. The probe must coordinate workload stop and Graph-owned callback termination through separately accepted Graph lifecycle receipts before beginning final quiescence if complete callback coverage is required.

### 6.3 Wait and prove quiescence

wait_quiescent(deadline) runs only in the probe host:

- Wait until the exact active-producer count is zero and admission remains closed.
- No Graph Condition, Gate, ring producer lock or application callback lock may be held while waiting.
- A timeout does not fabricate quiescence, decrement producer count, cancel a callback, or authorize final snapshot/close.
- If the deadline expires, state remains QUIESCING, reason PRODUCER_QUIESCENCE_UNCONFIRMED is sticky, and final snapshot/close is forbidden.
- The probe may later retry the wait with the same run state. It may not reset counters or discard outstanding producer ownership.

A producer that never releases its observer admission token is an instrumentation defect. A callback that never returns is a separate Graph/target problem; the adapter cannot resolve it.

### 6.4 Final drain, snapshot and close order

After quiescence has been positively established:

1. Mark observation producer state QUIESCENT.
2. Drain all remaining ring slots in bounded batches, repeating from host control code until empty and sequence reconciliation is complete.
3. Read the native loss counter and sticky incomplete flag exactly once for the final evidence snapshot (additional diagnostic snapshots are allowed before finalization but are provisional).
4. Freeze the final run evidence object and its provider/build fingerprint.
5. Release all references that could invoke the native counter.
6. Call idempotent close_counter() and transition adapter to CLOSED.

Never close the provider before the final snapshot. Never free native storage while a producer token/reference remains. A failed final drain or snapshot keeps evidence incomplete; it does not reopen admission.

## 7. State machine

Allowed adapter states and transitions:

| State | Meaning | Allowed next state |
|---|---|---|
| DISABLED | Not requested; normal runtime unaffected | ENABLING |
| ENABLING | Explicit host-side import/validation/creation | ACTIVE, UNAVAILABLE |
| ACTIVE | Provider ready; observation producers may be admitted | QUIESCING, FAILED |
| QUIESCING | Admission closed; waiting for admitted producers to finish | QUIESCENT, FAILED |
| QUIESCENT | No producers remain; final drain/snapshot may proceed | CLOSED, FAILED |
| UNAVAILABLE | Enablement failed; no callback dependency | terminal for this run |
| FAILED | Provider/adapter failed; evidence incomplete | CLOSED only after safe quiescence |
| CLOSED | Provider closed after finalization or safe teardown | terminal |

No transition from QUIESCING back to ACTIVE is allowed within the same run. A new run requires a new adapter instance, ring, counter and run identity. No reset/reuse may erase prior loss or sequence evidence.

## 8. Interaction with Graph lifecycle and target teardown

- The adapter does not own or call Graph start, invoke, stop, close_all, dispatcher, factory or application close.
- The adapter does not acquire OwnerMutationGate and does not alter Graph operation receipts, inflight accounting, AppInstanceRef, capability revocation or FramePublicationAuthority.
- For a complete experiment, the probe must first use the separately accepted Graph lifecycle protocol to stop ordinary admission and obtain proof that relevant callback invocations/close callbacks have terminated. Only then can observer admission be closed and final quiescence established.
- Graph close/shutdown must never wait for telemetry drain or provider close.
- If the target must be forcibly disposed because a callback or process is stuck, target destruction is not callback completion and cannot produce complete evidence. The adapter records TARGET_TERMINATED_EARLY / incomplete evidence where possible; the target owner independently verifies disposal.
- The daily development host is not an approved stress, memory-pressure or hung-callback target.

## 9. Failure matrix

| Failure | Normal Graph/runtime behavior | Probe result |
|---|---|---|
| Probe not requested | Unchanged | DISABLED / NOT_REQUESTED |
| Optional package absent | Unchanged | UNAVAILABLE / PACKAGE_MISSING |
| ABI or contract mismatch | Unchanged | UNAVAILABLE / corresponding reason |
| Atomic not lock-free | Unchanged | UNAVAILABLE / ATOMIC_NOT_LOCK_FREE |
| Event ring full/contention | Callback continues immediately | Drop counted; evidence incomplete |
| Native drop counter failure | Callback continues immediately | Evidence incomplete; no zero-loss claim |
| Host drainer failure | Graph continues | Drain incomplete |
| Quiescence deadline expires | Graph continues independently | Remains QUIESCING; no final snapshot/close |
| Target forcibly terminated | Target owner disposes target | Evidence incomplete |
| Final snapshot succeeds but loss > 0 | Graph unaffected | Evidence incomplete |
| Final snapshot succeeds, zero loss, all other checks pass | Graph unaffected | May mark evidence complete |

## 10. Implementation readiness gates

Before implementation, a later source-readiness review must freeze:
- exact Python adapter module/type names and import-isolation tests;
- producer admission implementation that is provably bounded/non-blocking on the approved target;
- exact ring integration and all six Graph callback call sites;
- the relationship between Graph lifecycle receipts and probe workload shutdown;
- C/Python object lifetime, call return representation and atomic memory orders;
- bounded reason/status representation and final evidence schema;
- exact isolated CI build target and artifact policy;
- exact Runtime/native/test allowlist.

No implementation is authorized by A3.12.33. In particular, this document does not authorize a Python lock as a substitute for the native loss counter, does not choose ring capacity or resource caps, and does not authorize Graph/Gate integration or E0 stress.

## 11. Validation and disposition

A3.12.33 accepts the pure-Python adapter, provider availability, monotonic evidence and quiescence contract as a design. Runtime/native implementation remains NOT READY.

No Runtime/test/native/build files changed; no package installation, native compilation, test/py_compile, stress/benchmark/hung-callback experiment, target provisioning, numeric capacity selection, Graph/Gate integration, hardware/device/kernel/VM operation, commit or push is authorized.

**Next candidate:** W4.15-A3.12.34 — Optional Probe Adapter / Producer Admission and Graph Lifecycle Shutdown Ordering Source-Readiness Review (documentation-only). Review the proposed producer admission/quiescence handshake against the actual ring and Graph lifecycle state machines, identify the minimum proof needed that no callback can begin after workload shutdown, and define a narrow future implementation/test allowlist. No Runtime/native/build implementation.
