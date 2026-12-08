# Neutral Graph Lifecycle Runtime Schema / Source Contract Reconciliation

**Work package:** W4.15-A3.12.37  
**Status:** ACCEPTED — documentation-only schema reconciliation; Runtime implementation NOT READY  
**Date:** 2026-12-09

## 1. Decision and boundary

This review reconciles A3.12.19 capability/Gate contract, A3.12.21 completion-drain contract, A3.12.22 lifecycle state machine, A3.12.24 operation-token/receipt schema, A3.12.25 resource-profile measurement plan, A3.12.35 callback-terminal proof and A3.12.36 source/API findings against current AppInstanceRef, Graph supervisor and Gate source.

**Decision:** the conceptual schema is internally reconcilable, but Graph Runtime remains NOT READY. This freezes neutral type semantics and source contract only. It does not authorize implementation, tests, numeric capacities, Gate integration, callback cancellation experiments, native work or E0.

## 2. Exact source facts revalidated

- AppInstanceRef is frozen/slotted and validates non-empty owner/instance/application/version strings plus positive generation. It has no uint64 upper bound.
- _Instance stores optional application_version, lifecycle state, application/dispatcher, scalar inflight, boolean close_claimed, stop_requested, generation and lifecycle_revision. It does not retain AppInstanceRef.
- start() receives optional application_version. At reservation, it can freeze the supplied version or existing UNVERSIONED_APPLICATION_VERSION sentinel. Later factory metadata cannot rewrite identity.
- start() runs factory then reads application.runtime, application.plan and plan.plan_hash. If post-factory metadata access fails, current code publishes FAILED directly; if factory already returned an Application object, it does not first close it. This is an additional cleanup gap.
- _publish_lifecycle_locked() increments unbounded supervisor-wide _source_revision and reconstructs AppInstanceRef for each event. lifecycle_snapshot() reconstructs it again.
- AppLifecycleCursor accepts zero as initial cursor; this is not permission for a zero lifecycle source revision.
- Graph constructor max_instances is 1..32, default 8. Existing retained lifecycle record/event caps of 256 are implementation constants, not a measured GraphLifecycleResourceProfile.
- Graph owner_generation and AppInstanceRef generation are positive-only Python integers, not uint64-bounded.
- Concrete OwnerMutationGate implements hold(), mandatory(intent) and deadline_exceeded(); OwnerMutationGateProtocol omits mandatory().
- Current Graph source has no operation tokens, receipt ledger, terminal receipts, resource profile binding or callback termination protocol.

These are source observations, not capacity measurements. No tests or compilation were run.

## 3. Reconciled authority and canonical identity

### 3.1 Owner scope

GraphOwnerRef is the immutable pair (owner_id, owner_generation). owner_id is non-empty and bounded by the existing identity string contract. owner_generation is positive uint64. Replacement supervisor/domain uses a new owner_generation; no token, sequence, receipt, capability or canonical AppInstanceRef from the old generation is accepted by the replacement.

### 3.2 Canonical AppInstanceRef

One AppInstanceRef is created exactly once when START reservation is accepted and retained directly by the Graph instance record.

At reservation:
- owner_id = Graph owner_id;
- instance_id = host-generated opaque ID;
- generation = newly allocated positive uint64 instance generation;
- application_id = validated requested application ID;
- application_version = explicitly supplied version, otherwise existing UNVERSIONED_APPLICATION_VERSION sentinel.

Factory result, runtime metadata, plan hash, registry cursor, event cursor or SceneGraph generation cannot rewrite identity. Mismatch between requested identity and factory/registry evidence rejects START and follows created-object close protocol.

Exact same object identity is reused in lifecycle events, snapshots, operation tokens, receipts, capability handle and FramePublicationAuthority binding. Equal copied fields are not authority. Display serialization may copy scalar fields, but copies cannot be submitted as owner authority.

AppInstanceRef.generation and GraphOwnerRef.owner_generation are positive uint64. Validation rejects bool, non-int, zero, negative and values above 2^64-1. Exhaustion is checked before reservation; no wrap/reuse.

## 4. Reconciled sequence domains

Earlier schema required positive uint64 sequences but did not fully define operation sequence scope. Freeze these independent domains:

| Sequence | Scope | Advances when | Zero allowed |
|---|---|---|---|
| lifecycle_revision | one Graph owner generation | lifecycle event committed | No |
| instance_generation | one Graph owner generation + instance ID allocation domain | new instance generation reserved | No |
| operation_sequence | one exact canonical AppInstanceRef, shared across all operation kinds | START/INVOKE/STOP/INSTANCE_CLOSE token successfully reserved | No |
| close_all_sequence | one Graph owner generation | owner-wide close_all barrier successfully reserved | No |
| frame_source_revision | one exact AppInstanceRef, FramePublicationAuthority only | frame publication accepted | No |
| lifecycle event cursor | one Graph owner generation | caller's last observed lifecycle revision | Yes, initial cursor only |

Rules:
1. All counters are uint64; maximum is 2^64-1.
2. Reservation checks every required sequence and ledger slot before publishing anything. If any check fails, no operation is admitted and no partial receipt is exposed.
3. Failed reservation consumes no sequence. Once a token is externally observable, its sequence is permanently consumed even if operation later fails/cancels.
4. Per-instance operation_sequence is one shared monotonic domain across START, INVOKE, STOP and INSTANCE_CLOSE. operation_kind disambiguates meaning.
5. CLOSE_ALL has a separate owner-wide sequence and never borrows an instance sequence.
6. lifecycle_revision is supervisor-wide and independent of operation_sequence and frame_source_revision.
7. AppLifecycleCursor.revision == 0 is valid only as initial read cursor. Every committed lifecycle event revision is positive uint64.
8. Before incrementing a value at uint64 maximum, owning operation fails closed. No wrap, reset, reuse or silent rollover. Recovery requires new owner generation after old-generation quiescence.
9. Event journal truncation/GAP does not reset lifecycle_revision or invalidate retained operation receipts.

## 5. Neutral schema type inventory

All types are frozen, slotted, immutable, host-created data contracts in candidate module runtime/graph_lifecycle_contracts.py. That module must not import GraphApplicationSupervisor, OwnerMutationGate, Probe, application runtime, FramePublicationAuthority or compositor modules.

| Type | Required fields / constraints |
|---|---|
| GraphOwnerRef | contract_version graph-owner-ref/1; owner_id; owner_generation:uint64+ |
| GraphOperationKind | START, INVOKE, STOP, INSTANCE_CLOSE, CLOSE_ALL |
| GraphOperationToken | contract_version graph-operation-token/1; exact GraphOwnerRef; exact canonical AppInstanceRef except CLOSE_ALL; operation_kind; scoped operation_sequence:uint64+; opaque host operation_id with at least 128-bit uniqueness; optional causal parent_operation_id; exact resource_profile_id and revision |
| GraphReceiptOutcome | bounded enum only; no arbitrary string |
| GraphFailureSummary | bounded failure class enum and stable bounded digest/reference; no exception object, traceback or arbitrary message |
| GraphReceiptState | immutable published outcome; mutable pending/acknowledged state remains only in Graph ledger |

GraphOperationToken is an immutable fence, not a capability, cancellation primitive, permission or mutable status object. No application object, callback, dispatcher, args, result or exception is retained in it.

### 5.1 START receipts

- GraphStartAdmissionReceipt: contract version, exact START token, exact canonical AppInstanceRef, exact profile identity, reservation revision, reserved completion/diagnostic slot identity.
- GraphStartTerminalReceipt: exact same token/ref object, outcome STARTED | FAILED | CANCELLED, terminal lifecycle revision, optional bounded GraphFailureSummary, and exact close-completion receipt reference if a factory-created object required cleanup.

STARTED is published only after factory and metadata validation succeed, token is revalidated under mandatory Gate phase, and RUNNING plus capability ACTIVE are committed. Factory return is not STARTED.

If factory returns an object and later runtime/plan/plan_hash validation fails, Graph must attach that object and reserve its unique close claim before releasing the owner transition. START terminal receipt waits until close callback actually returns/raises and resource handoff completes. If factory raises before returning an object, no close callback is invented; START may settle FAILED after callback return/raise and fact drain.

If START cancellation wins while factory runs, late success cannot activate capability or publish RUNNING. Created object is closed under unique close-claim protocol. No timeout fabricates factory or close completion.

### 5.2 INVOKE receipts

- GraphInvokeAdmissionReceipt: exact INVOKE token, canonical AppInstanceRef, exact profile identity, reservation revision, pre-reserved completion slot ID.
- GraphInvokeCompletionReceipt: exact same token/ref/slot, outcome SUCCEEDED | FAILED | COOPERATIVELY_CANCELLED, completion lifecycle revision if lifecycle changes, bounded failure summary, one terminal acknowledgement sequence.

Original return value or exception is delivered separately to caller and never retained in receipt/ledger. COOPERATIVELY_CANCELLED is legal only when callback contract proves dispatcher has stopped accessing application/runtime resources; timeout or cancellation request alone cannot produce it.

inflight is a derived/accounted invariant: number of admitted INVOKE tokens whose completion receipt has not been acknowledged by mandatory drain. It is not independently incremented/decremented as authority. Each admitted token has exactly one pre-reserved completion slot and one acknowledgement.

### 5.3 STOP, CLOSE and instance terminal receipts

- GraphStopReceipt: exact STOP token/ref, STOP request lifecycle revision, capability revocation revision if applicable, exact close claim ID if any, terminal outcome STOPPED | FAILED, terminal lifecycle revision, bounded failure summary.
- GraphCloseClaim: exact INSTANCE_CLOSE token/ref, opaque unique claim ID, reason enum STOP | START_CANCELLED | START_VALIDATION_FAILED | INVOKE_FAILURE | CLOSE_ALL, application-object generation binding held privately by Graph (never serialized).
- GraphCloseCompletionReceipt: exact claim/token/ref, outcome COMPLETED | FAILED, completion observation sequence/revision, bounded failure summary.
- GraphInstanceTerminalReceipt: exact canonical AppInstanceRef, terminal lifecycle state STOPPED | FAILED, last lifecycle revision, all accepted START/INVOKE/STOP/CLOSE token IDs and terminal receipt references needed to prove no accepted obligation remains, exact final resource-handoff acknowledgement.

Ledger close state is NOT_REQUIRED | CLAIMED | RUNNING | COMPLETED | FAILED. A close claim is unique per application-object generation. STOP callers join it regardless of presentation state STOPPING or FAILED. Callback is invoked once only.

Important distinction: lifecycle state FAILED may be published when failure transition wins while cleanup is pending. FAILED is not proof of terminality. GraphInstanceTerminalReceipt does not exist until every accepted callback and required close has returned/raised, observer END attempt (if enabled) has returned, resource handoff is complete and all receipts are acknowledged. A permanently hung callback remains visibly pending and retains reservations.

### 5.4 Owner-wide close_all receipts

- GraphCloseAllBarrierToken: owner scope, close_all_sequence, opaque operation ID, exact profile identity, barrier reservation revision.
- GraphCloseAllBarrierReceipt: exact token, admission-closed revision, immutable tuple of exact canonical AppInstanceRef objects covered, immutable per-instance STOP obligation identities, state PUBLISHED | DRAINING | QUIESCENT | FAILED, final owner lifecycle revision and bounded failure summary.

Multiple close_all callers for same owner generation join the same barrier token/receipt. Barrier publication atomically closes START/INVOKE admission and snapshots every already-admitted canonical instance under the same Graph Condition linearization point. Every covered instance must reach its terminal receipt before barrier becomes QUIESCENT.

QUIESCENT additionally requires all accepted INVOKE completions acknowledged, every required close callback completed exactly once, no pending START factory/metadata validation, no pending observer END attempt, and no outstanding mandatory drain. Shared Gate CLOSED is a separate composition-root action after every participating owner is quiescent.

## 6. Mutable ledger vs immutable receipt

There is one bounded Graph-owned lifecycle ledger per instance plus one owner-wide barrier slot. It is the sole mutable authority for operation status.

- Immutable tokens/receipts are snapshots of accepted facts.
- Mutable pending/running/acknowledged bits, slot occupancy, coalescing marker and close-claim owner remain in private ledger.
- No receipt mutates after publication.
- No append-only callback/task list or unbounded future registry.
- One INVOKE admission reserves completion slot and required receipt/diagnostic capacity before dispatcher execution.
- Same exact token and same immutable fact is idempotent; conflicting duplicate is protocol violation.
- Gate mandatory(intent) returning False means another drain owns stable intent; it is not proof of completion. Caller re-reads its exact receipt and retries same key while pending.
- Primary terminal failure is selected by serialized Graph drain; bounded secondary summaries cannot replace it.
- Lifecycle event deque is a bounded projection. Journal GAP never affects ledger truth or receipt retrieval.

## 7. Versioned GraphLifecycleResourceProfile binding

### 7.1 Profile identity and required dimensions

GraphLifecycleResourceProfile is neutral and immutable:
- contract_version graph-lifecycle-resource-profile/1;
- opaque profile_id and positive profile_revision;
- compatible Graph owner/build class;
- target manifest: OS/runtime, Python implementation/version/build/ABI, architecture, allocator/build flags and relevant package revision;
- measurement provenance IDs, raw evidence manifest digest, workload matrix revision, tool revision, uncertainty/margin rationale and independent reviewer identity;
- max_instances constrained to 1..32 and no higher than existing Graph hard ceiling;
- max_inflight_per_instance and max_completion_drain_batch;
- derived maximum active-token, pending-receipt and reserved-slot counts;
- per-instance and owner-wide ledger/token/receipt/diagnostic byte budgets;
- maximum diagnostic entries/bytes/digest length and bounded classification vocabulary version;
- maximum retained lifecycle event/record count and bytes;
- maximum close_all snapshot entries/bytes;
- maximum mandatory drain work units and measured Gate hold-time budget;
- maximum simultaneously pending callback reservations and callback-resource accounting policy;
- compatibility requirements for shared Gate ordinary/mandatory capacity and aggregate owner budgets.

All numeric capacity fields are required in an accepted measured profile, but A3.12.37 selects no values. Existing max_instances=32, default 8 and retained-record/event 256 are source facts only; they are not measurement-derived capacities or proof a profile exists.

### 7.2 Reservation and accounting

Admission atomically reserves before external callback:
- operation token slot and unique sequence;
- immutable admission receipt slot;
- completion/terminal receipt slot appropriate to operation kind;
- diagnostic slot/byte allowance for maximum bounded failure summary;
- required per-instance and aggregate ledger bytes;
- one stable mandatory-drain marker/intent capacity (coalesced per instance, never per INVOKE);
- callback-resource reservation under profile accounting policy.

If any reservation fails, reject before factory/dispatcher execution. No partial admission receipt is published and no sequence is consumed. Reservations release only after exact terminal acknowledgement and resource handoff.

Profile cannot be absent, guessed, stale for target or silently replaced while reservations are live. Migration requires owner quiescence or new owner generation. Graph profile is one named component of shared aggregate profile, not an independent budget that double-counts shared objects or ignores callback-owned resources.

### 7.3 Measurement prerequisites

Profile values derive from A3.12.25 isolated-target workload and allocation inventory: exact target/build, workload hashes, concurrency, high-water and retained lifetime, allocator/native/process cross-check, instrumentation overhead, uncertainty and reproducibility. Process-global RSS is not per-instance attribution. Unknown application/native memory remains explicit exclusion/risk.

No stress, benchmark, memory pressure or hung-callback experiment is authorized in this phase. No profile numeric value is accepted.

## 8. Gate Protocol v2 reconciliation

Neutral structural protocol declares:
- hold() -> ContextManager[OwnerMutationGateProtocol];
- mandatory(intent: Hashable) -> ContextManager[bool];
- deadline_exceeded() -> bool for current holder only.

Concrete implementation already has these operations; current Protocol declaration omits mandatory(). Duplicate intent semantics remain as A3.12.19 defines. Graph does not own begin_draining() or close() for shared Gate; composition root coordinates shared Gate lifecycle.

A3.12.37 does not modify runtime/owner_mutation.py. Future Protocol edit needs separate exact Runtime allowlist and structural tests.

## 9. Lifecycle/lock-order proof obligations

1. START reservation and close_all admission closure share Graph Condition linearization point.
2. START allocates canonical AppInstanceRef and reserves START token/slots atomically before factory.
3. Factory, dispatcher, metadata property access, close callback, waits and external I/O execute without Gate or Graph Condition.
4. If factory returns an object, Graph attaches it and reserves required close claim before releasing transition to competing STOP/close_all.
5. Completion ingress publishes facts only into pre-reserved slots under Condition, then releases Condition before mandatory Gate acquisition.
6. Drain order is Gate mandatory -> Graph Condition. No Condition -> Gate acquisition.
7. Close claim is reserved once, callback runs once outside locks, completion receipt follows actual callback return/raise and resource handoff.
8. STOP joins close claims independent of presentation state STOPPING/FAILED.
9. FAILED lifecycle event is not terminal proof; terminal receipt only after accepted operations and cleanup obligations settle.
10. close_all QUIESCENT follows all covered per-instance terminal receipts and accepted operation acknowledgements.
11. No timeout, thread-liveness sample or cancellation request fabricates callback completion.
12. No callback, observer, FramePublicationAuthority or Probe can mint/acknowledge Graph lifecycle receipts.

## 10. Conflict resolution register

| Prior ambiguity | A3.12.37 resolution |
|---|---|
| Operation sequence scope unspecified across kinds | One shared per-instance sequence across START/INVOKE/STOP/INSTANCE_CLOSE; separate owner-wide close_all sequence |
| AppInstanceRef version unknown at START | Freeze supplied version or existing unversioned sentinel at reservation; factory metadata cannot rewrite identity |
| Positive-only generation vs uint64 sequence rules | Owner/instance generation and lifecycle/operation/close_all sequences are positive uint64; initial cursor zero is sole exception |
| FAILED conflated with terminal cleanup | FAILED is lifecycle presentation state; terminal receipt waits for callback/close/resource handoff |
| Factory returned object then metadata validation fails | Attach and reserve unique close claim; close before START terminal receipt |
| Existing constants mistaken for measured profile | max_instances/default/256 records/events are source facts only |
| Mutable state mixed into immutable receipts | Published receipts immutable; pending/ack state only in bounded Graph ledger |
| Repeated close_all calls could create multiple barriers | One shared barrier token/receipt per owner generation |
| Concrete mandatory() vs Protocol omission | Protocol v2 must declare it; no Runtime edit in this phase |

## 11. Implementation readiness decision

**A3.12.37 ACCEPTED — neutral schema/source contract reconciled. Graph lifecycle Runtime remains NOT READY.**

Remaining blockers:
1. Graph resource profile numeric values must be measured on disposable isolated target; no values inferred here.
2. Callback cancellation/termination and resource-handoff contract requires separately approved isolated evidence plan. Hung callbacks cannot be killed or treated as complete.
3. Gate Protocol v2 needs its own exact API/source review and structural test allowlist.
4. Later Graph Runtime design must map every token/receipt/ledger slot to exact methods, linearization points, close paths and race tests.
5. Existing AppLifecycleEvent/snapshot compatibility and public Graph facades require explicit migration compatibility plan.
6. Production assembly root, exact shared Gate injection, AppInstanceFrameSource Runtime, FramePublicationAuthority and Probe/native provider remain later independent gates.

No Runtime/test source changed, no tests or py_compile, no package install, no numeric capacity, no stress/benchmark/hung-callback experiment, no native build, no E0, no production assembly, persistence, IPC, VM, kernel, device, driver, firmware, GPU/display/audio hardware work. No commit/push.


## 2026-12-09 Gate Protocol v2 supersession note

The Gate Protocol v2 omission recorded in sections 2, 8 and 9 was accurate for the A3.12.37 source snapshot and is now superseded by A3.12.41/A3.12.42. The neutral Protocol declaration and Gate-owned mandatory admission/context quiescence are implemented and independently reviewed. All Graph lifecycle Runtime NOT READY findings in this document remain in force.
