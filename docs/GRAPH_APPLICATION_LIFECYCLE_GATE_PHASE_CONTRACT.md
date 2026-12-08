# Graph Application Lifecycle Gate Phase Contract

**Work package:** W4.15-A3.12.17  
**Status:** ACCEPTED — documentation-only phase/API contract; Runtime implementation NOT READY pending A3.12.18 source readiness review  
**Date:** 2026-12-08  
**Parents:** docs/OWNER_MUTATION_GATE_PROTOCOL.md; docs/FRAME_PUBLICATION_AUTHORITY_CONTRACT.md; docs/W4_15_SHELL_VISUAL_CONTRACT_AND_ASSEMBLY_LIFECYCLE_DESIGN.md; docs/DEPENDENCY_CYCLE_MINIMAL_CUT_POLICY.md.

## 1. Purpose and authority

GraphApplicationSupervisor is the canonical owner of AppInstanceRef lifecycle. Its lifecycle transitions must share the same exact OwnerMutationGate as frame publication and Shell/Presentation composition so that a stopped/revoked app cannot remain a current frame source.

The Gate protects short owner-state transitions only. It must never be held while executing an application factory, dispatcher, application.close(), waiting for in-flight calls, or running arbitrary user/provider code.

GraphApplicationSupervisor remains the lifecycle owner. The assembly only injects the Gate and orders startup/shutdown. FramePublicationAuthority consumes exact lifecycle facts/capability; it does not own app lifecycle or call GraphApplicationSupervisor.

## 2. Constructor/API boundary

Future constructor shape (conceptual):

```python
GraphApplicationSupervisor(
    *,
    max_instances=8,
    owner_id=None,
    owner_generation=1,
    freshness_gate: OwnerMutationGateProtocol | None = None,
)
```

- The assembly supplies one exact Gate instance; standalone legacy/test construction may retain `None` until migration is accepted.
- Store the exact object as `_freshness_gate` to align with the four existing compositor owners and CompositorDomain checks.
- Do not create a private Gate or global singleton inside GraphApplicationSupervisor.
- Lifecycle mutations use explicit phase contexts; do not decorate whole public methods with `owner_mutation_serialized`.

## 3. Lifecycle operation token

Add an immutable, monotonic, non-reused `LifecycleOperationToken` scoped to the exact Graph supervisor owner ID/generation and AppInstanceRef:
- operation sequence (positive uint64, no wrap/reuse);
- operation kind (START, INVOKE_COMPLETION, STOP, CLOSE_ALL, START_FINALIZE);
- exact AppInstanceRef (absent only for CLOSE_ALL);
- expected lifecycle revision/state before the phase;
- exact operation token revision.

A token is not an AppInstanceRef and does not replace lifecycle revision. It fences concurrent start/stop/failure/finalize paths.

If operation sequence exhausts, reject new operations and fail closed; never wrap.

## 4. Gate lanes and capacity

GraphApplicationSupervisor already caps active app instances at 32. The mandatory intent capacity in OwnerMutationGate is 33: up to one outstanding revocation/finalization intent per active AppInstanceRef plus one close_all barrier.

Use stable intent keys:
- per instance: `("graph-instance", owner_id, owner_generation, instance_id, instance_generation)`;
- global close: `("graph-close-all", owner_id, owner_generation)`.

No per-invocation mandatory key is allowed; many calls on one app coalesce through the per-instance transition queue/token. No second mandatory queue is created inside Graph without an explicit bounded contract.

Ordinary admission:
- START reservation;
- INVOKE admission;
- normal non-revoking state changes.

Mandatory lane:
- per-instance STOP/revocation;
- START/INVOKE completion needed to unwind an in-flight operation during DRAINING;
- close_all barrier;
- terminal callback completion.

The mandatory lane is required because a callback may finish after the assembly has moved the Gate to DRAINING. It must still be possible to decrement in-flight counts, revoke frame capabilities and publish terminal lifecycle state.

## 5. Phase protocols

### 5.1 START

1. **Reserve (ordinary Gate → Condition):**
   - validate supervisor not closed and capacity;
   - allocate exact instance ID/generation and operation token;
   - publish STARTING lifecycle event/revision;
   - retain factory/dispatcher references only as pending operation data.
2. **External work (no Gate, no Condition):**
   - call factory;
   - validate application.runtime/plan/plan_hash.
3. **Finalize (mandatory per-instance intent → Condition):**
   - revalidate exact instance generation/token and supervisor closed/stop_requested state;
   - if still eligible, attach application/dispatcher/plan and publish RUNNING lifecycle event/revision;
   - only after RUNNING is accepted may FramePublicationAuthority mint the exact frame-source capability;
   - if closed/stopped or stale, publish STOPPING/revocation and do not mint a frame capability.
4. **Cleanup (no Gate):**
   - close an application created by a now-stale/cancelled start.
5. **Terminal finalize (mandatory per-instance intent):**
   - publish STOPPED or FAILED exactly once.

Factory exceptions publish FAILED under a mandatory per-instance transition, not by acquiring an ordinary Gate after the system may be DRAINING.

### 5.2 INVOKE

1. **Admission (ordinary Gate → Condition):** require exact RUNNING AppInstanceRef; increment inflight; capture exact application/dispatcher/instance token.
2. **Dispatch (no Gate, no Condition):** call dispatcher.
3. **Completion (mandatory per-instance intent → Condition):** decrement inflight exactly once; if operation failed, publish FAILED and revoke frame capability before releasing Gate; decide whether one close callback is claimable.
4. **Cleanup (no Gate):** call application.close() only after no in-flight calls remain.
5. **Terminal finalize (mandatory per-instance intent):** publish STOPPED or FAILED exactly once.

A successful dispatcher return does not revive an instance already STOPPING/FAILED/CLOSED. The result may be returned to the caller, but lifecycle state is determined by the exact current token/state.

### 5.2.1 INVOKE completion coalescing

The per-instance mandatory key is a drain-service wake-up, not a one-callback ticket. Every accepted INVOKE has a unique pre-reserved admission/completion slot. Completion facts enter the single bounded per-instance owner ledger before requesting the shared mandatory intent. A duplicate mandatory caller receiving execute=False must inspect its exact receipt and retry the same intent until acknowledged; it must never drop its completion. The bounded drain batch, capacity, exact-once inflight accounting, STOP/failure priority and close_all ordering are normative in docs/BOUNDED_INVOKE_COMPLETION_RECEIPT_AND_MANDATORY_DRAIN_PROTOCOL.md. No Runtime change is authorized by this clarification.

## 5.3 STOP

1. **Revoke (mandatory per-instance intent → Condition):** mark STOPPING, publish lifecycle event/revision and revoke the exact frame-source capability before any external close callback.
2. **Wait (no Gate, Condition wait):** wait for STARTING/factory and inflight dispatcher work to settle. Gate must not be held while waiting.
3. **Claim close (mandatory per-instance intent → Condition):** atomically claim application.close exactly once if an application exists.
4. **Close (no Gate):** invoke application.close().
5. **Finalize (mandatory per-instance intent → Condition):** publish STOPPED or FAILED and terminal timestamp exactly once.

Concurrent STOP requests share the exact per-instance mandatory intent and operation token. Duplicate callers observe the existing operation/receipt; they do not claim a second close callback.

### 5.4 CLOSE_ALL

1. **Barrier (mandatory close_all intent → Condition):** set supervisor closed, mark STARTING instances stop_requested, transition RUNNING instances to STOPPING, publish lifecycle events and revoke every exact active frame-source capability.
2. **Release Gate.** No waits or callbacks occur under Gate.
3. **Drain each instance:** use the STOP phase protocol without holding the close_all barrier. Per-instance intents are bounded by the 32-instance cap.
4. **Finalize barrier:** revalidate that no instance remains STARTING/RUNNING/STOPPING and no close callback is outstanding; return a complete immutable close receipt.
5. Assembly may continue shutdown only after this receipt and FramePublicationAuthority revocation are confirmed.

Do not call a Gate-taking public stop() while holding the close_all Gate. The public close_all orchestration may invoke stop() only after its barrier context has exited.

### 5.5 START_REGISTERED

Registry get/resolve and catalog/plan lookup are external owner calls and occur outside Graph's Gate. Resolve the exact version and immutable plan first, then call the normal START protocol. Never hold Graph Gate while acquiring Registry locks or invoking factories.

## 6. Lock order and callbacks

- Gate → Graph Condition/RLock only.
- Never hold Graph Condition while acquiring Gate.
- Never hold Gate or Graph Condition while invoking factory/dispatcher/application.close().
- Never wait for inflight/factory completion while holding Gate.
- Do not call FramePublicationAuthority while holding Graph Condition if it acquires Gate. Capability mint/revoke must be an explicit phase under the same Gate using a no-callback internal publication primitive, or a same-Gate ordered lifecycle event consumed after release with currentness withheld until acknowledged. This exact API is a prerequisite for A3.12.18; no nested Gate call is allowed.
- Every state transition and lifecycle event is exact-token guarded and idempotent.

## 7.1 Capability identity reservation versus activation

Reserve one INACTIVE capability identity handle with STARTING. The successful mandatory-Gate RUNNING finalization activates that same handle and binds its lifecycle_revision to the RUNNING event. “Only after RUNNING may the frame source be minted” means only after RUNNING may the handle become ACTIVE/usable; it does not allocate a second handle. Failed/cancelled START remains non-accepting and ends REVOKED. See APP_INSTANCE_FRAME_SOURCE_CAPABILITY_AND_GATE_PROTOCOL.md.

## 7. FramePublicationAuthority ordering

- STARTING has no frame capability.
- RUNNING transition mints/activates capability for exact AppInstanceRef and owner lifecycle revision.
- STOPPING/FAILED/CLOSED transition revokes capability before the Graph transition releases Gate.
- A stale factory completion cannot mint capability after STOP/close_all.
- A stale frame submission after revocation is rejected by exact capability/generation/revision, even if its bytes remain retained.
- Capability state and lifecycle revision must be visible in one ordered freshness chain; no reverse callback from FramePublicationAuthority to Graph.

## 8. Required acceptance oracles

Focused tests must prove:
- factory runs outside Gate/Condition; Gate may be acquired by a competing owner while factory blocks;
- dispatcher runs outside Gate/Condition;
- application.close runs outside Gate/Condition and is claimed exactly once;
- STOP during STARTING prevents RUNNING/capability mint after factory returns;
- close_all during STARTING drains factory completion and closes the created app exactly once;
- STOP during INVOKE revokes capability immediately, waits outside Gate and closes only after inflight reaches zero;
- dispatcher failure revokes capability before another frame can publish;
- successful INVOKE completion after STOP does not restore RUNNING;
- duplicate STOP/close_all coalesce and produce one terminal transition;
- Gate DRAINING still permits mandatory completion/revocation while rejecting new START/INVOKE;
- mandatory capacity is bounded by max 32 instances + close_all barrier;
- no nested Gate acquisition on start_registered/start, close_all/stop or completion/close paths;
- operation token/revision never wraps/reuses and stale finalizers cannot mutate a replacement instance generation.

## 9. Maturity and exclusions

This contract is ACCEPTED as a phase/API design only. It does not implement Graph Gate injection, lifecycle tokens, FramePublicationAuthority capability plumbing, production assembly or any app process/VM/hardware path.

Before implementation, A3.12.18 must inspect FramePublicationAuthority's actual constructor/capability API and prove that mint/revoke can be ordered under the exact shared Gate without nested acquisition or reverse callback. No Runtime/test allowlist is issued here.
