# W4.15-A3.12.20 — Graph Capability/Gate Schema-to-Source Mapping & Implementation Readiness Review

**Disposition:** ACCEPTED — static source/API review complete; implementation readiness NOT READY; no Runtime/test allowlist issued.  
**Date:** 2026-12-08

## 1. Scope and sources inspected

Static review only:
- runtime/graph/application_supervisor.py
- runtime/spatial_contracts.py
- runtime/owner_mutation.py
- tests/test_supervisor.py
- tests/test_supervisor_lifecycle_export.py
- tests/test_app_lifecycle_adapter.py
- tests/test_owner_mutation.py
- docs/APP_INSTANCE_FRAME_SOURCE_CAPABILITY_AND_GATE_PROTOCOL.md
- docs/GRAPH_APPLICATION_LIFECYCLE_GATE_PHASE_CONTRACT.md
- docs/OWNER_MUTATION_GATE_PROTOCOL.md

No Runtime/test files were changed and no tests/py_compile were run.

## 2. Exact schema-to-source mapping

| Schema requirement | Current source location | Finding |
|---|---|---|
| Exact AppInstanceRef retained once | application_supervisor.py: _Instance, _publish_lifecycle_locked(), lifecycle_snapshot(); spatial_contracts.py: AppInstanceRef | _Instance stores fields, not AppInstanceRef. Lifecycle publisher and snapshot reconstruct AppInstanceRef objects. Must add one canonical retained ref per instance generation. |
| Capability handle/state/revision | application_supervisor.py: _Instance and lifecycle transitions | No AppInstanceFrameSource handle, capability state, lifecycle revision binding or host-only delivery path exists. |
| Gate constructor injection | GraphApplicationSupervisor.__init__ | Constructor accepts max_instances/owner_id/owner_generation only; no freshness_gate. |
| START ordinary reservation | start() | STARTING record is created under Condition only; no ordinary Gate admission, operation token or inactive capability reservation. |
| START external factory | start() | Factory/plan validation already runs outside Condition; preserve this boundary. |
| START mandatory finalization | start() success/failure branches | RUNNING/FAILED/STOPPING finalization uses Condition only; no mandatory Gate, token revalidation or capability activation/revocation. |
| INVOKE admission | invoke() | RUNNING check/inflight increment under Condition only; no ordinary Gate admission or invocation receipt/token. |
| INVOKE completion/failure | invoke() success/exception branches | Completion decrements inflight under Condition only. Failure publishes FAILED, but no capability revocation or mandatory completion protocol. |
| STOP revocation | stop() | STOPPING transition under Condition only. Condition waits release the Condition lock but occur inside stop orchestration; no Gate-protected revocation phase exists. |
| Close claim/callback | _claim_close_locked(), stop(), invoke() | Claim is Condition-protected; application.close executes outside Condition. Preserve callback-outside-lock; move claim/finalize to exact mandatory phases. |
| close_all atomic barrier | close_all() | Only sets _closed, snapshots IDs, then calls stop sequentially. It does not atomically mark every RUNNING instance STOPPING/revoke all sources under one owner-wide Gate barrier. |
| Lifecycle revision uint64 | _publish_lifecycle_locked() | Python integer increments without uint64 exhaustion guard; lifecycle events and records are not fenced by operation tokens. |
| Mandatory Gate protocol | owner_mutation.py: OwnerMutationGateProtocol | Concrete Gate implements mandatory(), but Protocol declares only hold() and deadline_exceeded(). |
| Frame publication/currentness | repository runtime search | No FramePublicationAuthority, FramePublicationEnvelope or per-AppInstance frame_source_revision owner exists. |
| Composition root injection | repository architecture/source | No production assembly root injects the exact same Gate into Graph and FramePublicationAuthority. |

## 3. Confirmed source behavior to preserve

- Factory and registry resolution are already outside Graph Condition; do not move them under Gate/Condition.
- Dispatcher is already outside Graph Condition.
- application.close is already invoked outside Graph Condition.
- Graph caps active instances at 32 and retained lifecycle records at 256.
- AppInstanceRef is an immutable frozen value type; it can be retained once per instance generation.
- OwnerMutationGate concrete implementation already supplies ordinary hold(), mandatory(intent), cooperative deadline_exceeded(), duplicate intent coalescing and DRAINING behavior.

These are existing bounded behaviors, not evidence that canonical Gate integration is implemented.

## 4. New blocker — coalesced mandatory intent cannot discard distinct INVOKE completions

A3.12.17 correctly prohibits one mandatory Gate intent per arbitrary invocation because Gate capacity is 33 and app in-flight count is not currently bounded. However, a single coalesced per-instance mandatory intent cannot simply treat duplicate INVOKE completion callers as no-ops: every admitted dispatcher call must decrement inflight exactly once, and each failure/result may carry distinct completion facts.

The current Gate's duplicate mandatory caller waits for the first ticket and receives execute=False. If Graph maps each invocation completion directly to that result without a separate receipt/mailbox protocol, later completions can be lost and STOP may wait forever or close while inflight accounting is wrong.

Required next design:
- unique bounded invocation admission receipt/token for each accepted invoke;
- explicit per-instance in-flight/completion capacity (profile-defined, not guessed);
- bounded per-instance completion mailbox/ledger preserving each exact completion receipt;
- one coalesced per-instance mandatory drain intent that applies every queued receipt exactly once;
- duplicate callers retry/observe their exact receipt until acknowledged; execute=False must never mean the caller's completion was discarded;
- STOP/close_all/failure interleavings prove no completion can be stranded behind a coalesced intent;
- callback and wait boundaries remain outside Gate/Condition.

Do not solve this by increasing Gate mandatory capacity per invocation or creating an unbounded second queue.

## 5. Readiness decision

**NOT READY.** The neutral capability schema is defined, but the existing Graph implementation cannot be safely connected by a constructor-only Gate injection or a blanket decorator.

Blocking items:
1. Canonical AppInstanceRef retention and immutable source identity.
2. LifecycleOperationToken sequencing and exact START/INVOKE/STOP/close finalizer fencing.
3. Correct bounded per-instance INVOKE completion receipt/drain protocol (new blocker above).
4. Atomic close_all admission/revocation barrier before per-instance drain.
5. Capability handle state transitions under the exact shared Gate.
6. OwnerMutationGateProtocol mandatory() declaration.
7. FramePublicationAuthority implementation and exact consumer currentness API.
8. Production assembly root and exact Gate object injection.

No Runtime/test allowlist is issued. In particular, do not modify GraphApplicationSupervisor or OwnerMutationGateProtocol yet: doing so before the completion mailbox and close_all barrier contracts are frozen would create a patch stack and race-prone partial integration.

## 6. Candidate future test scope (not authorized)

When a later readiness review accepts an exact implementation allowlist, likely focused test candidates include:
- tests/test_supervisor.py
- tests/test_supervisor_lifecycle_export.py
- tests/test_app_lifecycle_adapter.py
- tests/test_owner_mutation.py
- a new narrowly scoped Graph capability/Gate integration test file, only if separately allowlisted.

Required race cases include: multiple simultaneous invokes completing while one mandatory intent is outstanding; duplicate completion replay; STOP during STARTING/INVOKE; close_all with all 32 active sources; close_all while START factory is blocked; dispatcher failure concurrent with STOP; DRAINING while completion receipts remain; owner-generation replacement; uint64 exhaustion; exact AppInstanceRef object retention; and no callback/wait under Gate.

## 7. Validation and boundary

- Static source/API review only.
- No Runtime/test changes; no pytest or py_compile.
- git diff --check and documentation link audit performed after record/index update.
- No E0, host stress, VM, kernel, device, driver, firmware, display, GPU, audio or hardware.
- No commit/push/reset/rebase/checkout/clean/history rewrite.

## Next

**W4.15-A3.12.21 — Bounded Per-Instance INVOKE Completion Receipt & Coalesced Mandatory Drain Protocol Design (documentation-only).** Define exact invocation receipt identity, per-instance in-flight bound/profile input, bounded completion mailbox, retry/acknowledgement semantics, and STOP/close_all/failure race ordering. Reconcile A3.12.17 mandatory coalescing with OwnerMutationGate semantics. No Runtime/tests until accepted.
