# Neutral Graph Lifecycle Receipt, Operation-Token & Resource-Cancellation Schema

**Work package:** W4.15-A3.12.24  
**Status:** ACCEPTED — documentation-only schema freeze; Graph Runtime implementation NOT READY  
**Date:** 2026-12-08

## 1. Purpose and boundary

This document freezes the neutral identity and state model needed to make Graph lifecycle operations, asynchronous completion, STOP, close callbacks and owner-wide shutdown auditable and exactly-once. It reconciles:

- [AppInstance frame-source capability and Gate protocol](APP_INSTANCE_FRAME_SOURCE_CAPABILITY_AND_GATE_PROTOCOL.md)
- [Bounded INVOKE completion receipt and mandatory drain](BOUNDED_INVOKE_COMPLETION_RECEIPT_AND_MANDATORY_DRAIN_PROTOCOL.md)
- [Graph lifecycle Gate phase contract](GRAPH_APPLICATION_LIFECYCLE_GATE_PHASE_CONTRACT.md)
- [Graph lifecycle drain / STOP / close_all state machine](GRAPH_LIFECYCLE_DRAIN_STOP_CLOSE_ALL_STATE_MACHINE.md)
- [Compositor aggregate resource profile and measurement plan](COMPOSITOR_AGGREGATE_RESOURCE_PROFILE_AND_MEASUREMENT_PLAN.md)
- [Owner mutation Gate protocol](OWNER_MUTATION_GATE_PROTOCOL.md)

This is a neutral schema and contract only. It does not authorize Runtime changes, tests, numeric capacity defaults, a production assembly root, FramePublicationAuthority, persistence, IPC, VM, kernel, device, driver, firmware or hardware work.

## 2. Authority and identity ownership

| Concern | Sole owner | Other components may |
|---|---|---|
| Canonical AppInstanceRef and lifecycle state | GraphApplicationSupervisor | Read immutable snapshots |
| Lifecycle operation-token allocation and settlement | GraphApplicationSupervisor | Carry opaque token identity |
| INVOKE admission/completion ledger and inflight accounting | GraphApplicationSupervisor | Submit one completion fact for a reserved token |
| STOP/close callback claim and completion | GraphApplicationSupervisor | Execute the claimed callback outside locks |
| Owner-wide close_all barrier | GraphApplicationSupervisor | Observe its immutable receipt |
| AppInstanceFrameSource activation/revocation | GraphApplicationSupervisor | Frame authority reads under shared Gate |
| Per-source frame revision and publication envelope | FramePublicationAuthority | Consume immutable envelope |
| Gate admission/serialization | OwnerMutationGate | Use its structural protocol |
| Resource limits and profile version | Aggregate resource profile / composition root | Consume validated immutable profile |

No callback from Graph to FramePublicationAuthority or vice versa is permitted. Tokens and receipts are not capabilities. Gate admission is not domain authority. Application payloads and dispatchers cannot mint, replace, settle or inspect host operation tokens.

One canonical immutable AppInstanceRef object is created for each instance generation and retained by the Graph record. Events, snapshots, tokens, receipts and capability identity must refer to that same exact object. Never reconstruct identity from application_id, scene_id, generation numbers copied from a different owner, or lifecycle event cursors.

## 3. Common schema rules

All schema values are immutable, versioned, bounded, and host-created.

- Contract versions are explicit stable strings; incompatible field/semantic changes require a new major contract version.
- Owner scope is (owner_id, owner_generation). Instance scope adds the exact canonical AppInstanceRef.
- All monotonic sequence/revision values are positive uint64 unless explicitly described as a cursor that may be zero.
- Sequence exhaustion fails closed before accepting the operation. No wrap, reuse, reset or silent rollover.
- Opaque IDs are host-generated with at least 128 bits of uniqueness; callers cannot choose them.
- Identity comparisons use exact retained object identity plus scope fields where specified. Equal copied fields do not grant authority.
- State transitions are serialized under the shared Gate followed by the Graph Condition. External callbacks and waits execute without either held.
- Receipt values are immutable facts. Mutable pending/acknowledged state lives only in the bounded Graph-owned ledger.
- Arbitrary args, results, exception objects, tracebacks and application objects are never retained in receipts or diagnostic history.
- Duplicate submission of the same exact fact is idempotent. A conflicting duplicate is a protocol violation; it cannot overwrite the first accepted fact or settle accounting twice.

## 4. Neutral lifecycle operation token

Conceptual immutable **GraphLifecycleOperationToken**:

| Field | Meaning |
|---|---|
| contract_version | graph-lifecycle-operation/1 |
| owner_id, owner_generation | Exact supervisor owner scope |
| app_instance | Exact canonical AppInstanceRef; absent only for owner-wide operation |
| operation_kind | START, INVOKE, STOP, INSTANCE_CLOSE, CLOSE_ALL |
| operation_sequence | Positive uint64, monotonic in its declared owner/instance scope |
| operation_id | Opaque host-generated unique identity |
| parent_operation_id | Optional exact causal parent, e.g. close callback under STOP |
| admission_profile_id | Exact immutable resource-profile identity used at admission |

The token is an immutable fence, not a mutable status object and not a cancellation primitive. The ledger owns its state: RESERVED, RUNNING, COMPLETION_PENDING, ACKNOWLEDGED, CANCEL_REQUESTED, or TERMINAL. Only transitions allowed by the operation state machine may occur. A token from another owner generation, instance generation, operation kind, or already-terminal slot is rejected.

### 4.1 Scope and sequence domains

- START / INVOKE / STOP / INSTANCE_CLOSE sequences are per exact AppInstanceRef generation.
- CLOSE_ALL uses an owner-wide sequence scoped to (owner_id, owner_generation).
- Sequence allocation occurs atomically with reservation of the corresponding bounded ledger slot.
- A failed reservation consumes no sequence.
- Once a token is published externally, its sequence is never reused, even if the operation later fails.
- A replacement supervisor uses a new owner generation; it does not inherit or reset the prior generation's token domain.

## 5. Required immutable receipts

### 5.1 Start reservation / terminal receipt

**GraphStartReceipt** records:
- contract version graph-start-receipt/1;
- exact START token and canonical AppInstanceRef;
- immutable accepted outcome: STARTED, FAILED, or CANCELLED;
- final lifecycle revision and bounded failure classification/digest when applicable.

A reservation acknowledgement may be exposed separately from the terminal receipt, but a successful factory return is not STARTED until the exact token is revalidated and RUNNING is committed. A late factory result after cancellation must be closed by the unique close owner; it cannot activate a capability or publish RUNNING. The terminal receipt is not published until any application object created by that factory has been safely settled/closed.

### 5.2 INVOKE admission and completion receipts

InvokeAdmissionReceipt and InvokeCompletionReceipt follow the detailed schema in [the bounded INVOKE protocol](BOUNDED_INVOKE_COMPLETION_RECEIPT_AND_MANDATORY_DRAIN_PROTOCOL.md), with these normative additions:

- Admission receipt references the exact INVOKE token and pre-reserved completion slot.
- The receipt contains no arbitrary input/output payload.
- Completion outcome is exactly one of SUCCEEDED or FAILED; cancellation is represented by a bounded classified terminal outcome only if the dispatcher contract proves the callback has stopped.
- Original return value or exception is delivered to the waiting caller separately and is not retained in the lifecycle ledger.
- A completion fact is first published into its pre-reserved slot under Graph Condition; the publisher releases Condition before requesting the mandatory Gate drain.
- Every accepted admission is settled exactly once. inflight equals the number of accepted admission tokens not yet acknowledged by the drain.
- Duplicate mandatory-intent coalescing never discards a caller's receipt; a caller whose exact receipt remains pending retries the same stable intent.

### 5.3 STOP obligation and terminal receipt

**GraphStopReceipt** records:
- contract version graph-stop-receipt/1;
- exact STOP token and canonical AppInstanceRef;
- STOP request lifecycle revision;
- capability revocation revision, if a capability had been activated;
- close-claim identity, if this STOP owns the close callback;
- terminal outcome STOPPED or FAILED;
- terminal lifecycle revision and bounded diagnostic reference.

STOP request, capability revocation, and publication of STOPPING are one Gate-protected transition. The external close callback cannot begin until all accepted INVOKE receipts have settled and inflight == 0. The caller waits outside Gate/Condition for its own receipt. A competing STOP may coalesce onto the same per-instance drain but cannot manufacture the first caller's acknowledgement.

### 5.4 Close callback claim and completion receipt

**GraphCloseClaim** is a single-use immutable claim:
- contract version graph-close-claim/1;
- exact per-instance close token and canonical AppInstanceRef;
- unique claim_id;
- claim sequence and lifecycle revision;
- reason class: STOP, START_CANCELLED, INVOKE_FAILURE, CLOSE_ALL;
- exact application-object generation binding (host-side opaque identity; never serialized).

The ledger claim state is CLAIMED, RUNNING, COMPLETED or FAILED. Only one claim can exist for a given application object generation. The callback executes outside Gate and Condition. **GraphCloseCompletionReceipt** records the exact claim identity, COMPLETED/FAILED outcome, bounded error classification/digest, and completion observation. No caller may publish STOPPED while a close claim is CLAIMED or RUNNING.

This explicitly closes the A3.12.23 race: when a factory completes after START cancellation, the cancellation path must reserve/claim the close obligation before releasing the owner transition. A concurrent STOP observes the existing claim and waits for its exact completion receipt; it cannot independently publish STOPPED or invoke close a second time.

### 5.5 Owner-wide close_all barrier receipt

**GraphCloseAllBarrierReceipt** records:
- contract version graph-close-all-barrier/1;
- exact owner scope and owner-wide CLOSE_ALL token;
- barrier sequence and committed lifecycle revision;
- immutable set/snapshot of exact retained AppInstanceRef identities covered by the barrier;
- admission-closed fact;
- per-instance STOP obligation identities;
- barrier state: PUBLISHED, DRAINING, QUIESCENT, or FAILED.

The barrier atomically closes START/INVOKE admission, marks STARTING instances cancellation-pending, transitions RUNNING instances to STOPPING, and revokes every active capability before releasing Gate. It does not execute callbacks or wait while holding Gate. QUIESCENT requires all covered instance terminal receipts, all accepted INVOKE receipts acknowledged, every close callback completed exactly once, and no outstanding mandatory drain. Shared Gate CLOSED is a separate assembly-wide decision and is forbidden while any other owner remains non-quiescent.

## 6. Ledger state and idempotency

There is one Graph-owned bounded ledger/transition inbox per instance plus one owner-wide close_all barrier slot. It is not a second work queue.

Each per-instance ledger contains fixed typed slots for:
- the current lifecycle operation token(s) required by the state machine;
- active INVOKE admission tokens and their pre-reserved completion slots;
- pending/acknowledged completion receipts;
- one STOP obligation and one close claim/completion pair;
- bounded primary and secondary diagnostic references;
- one coalesced mandatory-drain marker.

The implementation may use compact internal records rather than one Python object per conceptual field, but the observable semantics and bounds are mandatory. No append-only callback/task list is allowed.

Idempotency keys are exact (owner scope, AppInstanceRef identity, operation kind, operation_sequence, operation_id). A retry must present the same key and same immutable payload. Same key/same payload returns the existing state/receipt; same key/conflicting payload fails closed. A new operation requires a new reserved slot and sequence. Receipt acknowledgement is monotonic and terminal; no re-open or re-settle.

A single primary terminal failure is chosen by the serialized drain. Further failures are retained only as bounded secondary diagnostic summaries under the profile's retention policy; they cannot reverse terminal state or overwrite the primary failure.

## 7. Resource profile contract — no guessed limits

A versioned immutable **GraphLifecycleResourceProfile** is required before Runtime integration. Its identity includes:
- contract_version;
- profile_id, profile_revision, measurement provenance and target runtime/build identity;
- max_instances (must remain compatible with the existing hard ceiling of 32);
- max_inflight_per_instance;
- max_completion_drain_batch;
- maximum active-token and pending-receipt count implied by the admission reservation model;
- maximum receipt/token/ledger bytes per instance;
- maximum aggregate lifecycle-ledger bytes across all instances;
- maximum retained diagnostic entries and bytes per instance and owner;
- maximum diagnostic string/digest length and classification vocabulary version;
- maximum work units and measured worst-case duration per drain turn;
- maximum Gate hold budget allocated to lifecycle drain;
- maximum pending callback count and callback execution budget/observation policy;
- maximum retained lifecycle records and event bytes;
- maximum close_all barrier snapshot size and bytes;
- profile compatibility requirements for the Gate capacity, owner count and other shared resource consumers.

All limits must be derived from measured object sizes, worst-case concurrency, retained lifetime and target budget. A measured profile records methodology, samples, workload, margin and reproducibility. No value may be inferred from max_instances=32, current tests, Python defaults, or a convenient round number.

Admission fails closed before external execution if the profile is absent, invalid, stale for the runtime/build, or unable to reserve all required slots/bytes. A profile change cannot shrink below live reservations; it requires a quiescent migration or a new owner generation. The Graph profile is a named component of the shared aggregate resource profile, not a parallel uncoordinated budget.

## 8. Cooperative cancellation and callback termination

A timeout is an observation, not proof of termination. It cannot fabricate a completion receipt, decrement inflight, release a close claim, or declare an instance quiescent while user code may still execute.

Before Runtime integration, the host callback contract must define:
- cancellation request identity and monotonic request state;
- cooperative cancellation signal delivery outside Graph locks;
- callback-visible cancellation checkpoints and maximum checkpoint latency, measured rather than assumed;
- whether cancellation is advisory or guaranteed at specified safe points;
- terminal acknowledgement emitted only after callback code has stopped accessing application/runtime resources;
- behavior for callbacks that ignore cancellation, block in foreign code, or never return;
- resource ownership while cancellation remains pending;
- operator-visible FAILED/PENDING outcome and recovery policy without unsafe forced thread termination.

If the callback cannot guarantee termination, the instance remains visibly pending and retains its resources/ledger reservations. The system must not pretend it is stopped. Forced thread termination is not part of this contract.

START factory and application.close callbacks need the same no-fabricated-completion rule. A factory timeout does not prove no application object was created. A close timeout does not prove resources were released. Callback completion receipts are published only by the trusted host wrapper after return/exception and resource handoff is complete.

## 9. Locking, phase and ordering invariants

1. Ordinary Gate admission reserves START/INVOKE capacity; no dispatcher/factory runs when admission fails.
2. Gate → Graph Condition is the only lifecycle mutation lock order.
3. No Graph Condition holder waits for Gate.
4. No Gate or Graph Condition is held across factory, dispatcher, close callback, blocking wait, provider callback, or external I/O.
5. Completion ingress publishes only into a pre-reserved slot under Condition, then releases Condition before mandatory Gate acquisition.
6. Mandatory drain applies lifecycle transition, receipt acknowledgement, inflight decrement and close claim atomically under Gate + Condition.
7. STOPPING/revocation wins over late success; terminal FAILED/STOPPED never returns to RUNNING.
8. A close claim is reserved before its callback starts and settled once after callback returns.
9. close_all barrier is committed before per-instance drains; it never nests per-instance Gate acquisitions.
10. Shared Gate reaches CLOSED only after every participating owner reports quiescence.

## 10. Minimal cycle cut / six-axis audit

| Axis | Neutral boundary |
|---|---|
| Import/module | Tokens, receipts and profile types live in a neutral contracts module; Graph and Gate implementation do not import FramePublicationAuthority |
| Call/control | Host wrapper transports immutable facts; no reverse callbacks between Graph and frame authority |
| Data/identity/revision | Exact retained AppInstanceRef + scoped monotonic operation sequence; no reconstructed identity |
| Lifecycle | Graph alone owns state, cancellation request, close claim and receipt acknowledgement |
| Resource/lease/lock | One bounded ledger, pre-reserved slots, Gate → Condition, callbacks outside locks |
| Security/authority | Host-created opaque tokens/receipts; app payload cannot mint or settle them |

Smallest implementation dependency order:
1. Neutral immutable schema types and structural protocol declaration.
2. Measured Graph resource profile and explicit callback cancellation/termination contract.
3. Gate Protocol v2 declaration/behavior reconciliation and observable intent/receipt semantics.
4. Graph canonical AppInstanceRef retention and operation-token/ledger phase integration.
5. Graph lifecycle/cancellation/close_all focused implementation and tests.
6. Production assembly root with exact shared Gate injection.
7. FramePublicationAuthority and host adapter; then consumer integration.

No layer of local patches may bypass this order. The A3.7 dependency-cycle policy still applies: identify the minimal cycle core and cut ownership, rather than adding reciprocal callbacks or duplicated state.

## 11. Readiness decision and exclusions

**Decision: schema accepted; Runtime NOT READY.** Before implementation, a separate source-readiness review must confirm:
- exact source seams and bounded Runtime/test allowlist;
- measured, versioned Graph and aggregate resource profile;
- cooperative factory/dispatcher/close termination contract;
- Gate Protocol v2 declaration plus duplicate-intent/receipt observability;
- canonical AppInstanceRef retention design;
- race-free START cancellation close claim;
- no unresolved lifecycle receipt, token, sequence, ledger, lock-order or close_all ambiguity.

No Runtime files, tests, py_compile, test execution, numeric capacity selection, production assembly root, FramePublicationAuthority, Shell/InteractionScene, persistence, IPC, VM, kernel, device, driver, firmware, GPU, display, audio or hardware work is authorized by this document.
