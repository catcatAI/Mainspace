# OwnerMutationGate Protocol v2 — Source/API Readiness Review

**Work package:** W4.15-A3.12.39  
**Status:** ACCEPTED — static source/API review; Protocol v2 and Gate close-quiescence NOT READY  
**Date:** 2026-12-09

## 1. Decision

The review confirms the previously documented structural Protocol mismatch and identifies a separate concrete close-quiescence defect.

**The Protocol v2 signature is already frozen by the A3.12.19 contract, but the source declaration is incomplete. The concrete Gate's duplicate mandatory-waiter lifecycle also is not included in close() quiescence accounting. No Runtime/test change is authorized by this review.**

The minimum v2 surface remains exactly:
- hold() -> ContextManager[OwnerMutationGateProtocol]
- mandatory(intent: Hashable) -> ContextManager[bool]
- deadline_exceeded() -> bool

Do not add begin_draining(), close(), private acquire/release, waiter metrics, receipt registries or Graph lifecycle state to the structural consumer Protocol. The shared composition root, not Graph or FramePublicationAuthority, owns Gate drain and final close.

## 2. Source inventory

### 2.1 Canonical implementation and compatibility

- runtime/owner_mutation.py is the single concrete implementation.
- runtime/composition_freshness.py re-exports the exact same Gate/config/error/decorator objects; it does not create a second lock or subclass.
- OwnerMutationGateProtocol is declared only in runtime/owner_mutation.py. Repository Python-source search found no current Runtime or test consumer annotation/import of the Protocol. Graph and FramePublicationAuthority are future consumers described by normative docs, not implemented consumers.
- Existing compositor owners hold an injected Gate through their _freshness_gate field; CompositorDomain checks exact object identity. Those paths use the concrete object and are not evidence of Graph lifecycle integration.

### 2.2 Concrete public surface

OwnerMutationGate currently provides:
- ordinary: acquire(), release(), hold();
- mandatory: acquire_mandatory(intent), mandatory(intent);
- state/shutdown: state, is_closed, is_held, mandatory_outstanding, begin_draining(), close();
- cooperative deadline: deadline_exceeded().

OwnerMutationGateProtocol currently declares only untyped hold() and typed deadline_exceeded(). It omits mandatory() and does not express the v2 context-manager return contracts.

The concrete implementation already has the intended context-manager behavior:
- hold() is a context manager yielding the Gate object and releases in finally;
- mandatory() is a context manager yielding True to the unique executor or False to a duplicate joiner; only the executor releases the mandatory ticket in finally;
- deadline_exceeded() is valid only for the current holder and is cooperative.

The concrete methods are decorated generators (Iterator annotations) wrapped by contextmanager; the Protocol describes their caller-facing ContextManager types. These are intentionally different annotation shapes and should not be incorrectly forced to identical raw annotations.

## 3. Confirmed findings

### GATE-API-01 — Protocol v2 declaration is incomplete

**Classification:** Confirmed source/API defect; blocks future structural consumers.

The normative contract docs/APP_INSTANCE_FRAME_SOURCE_CAPABILITY_AND_GATE_PROTOCOL.md §5 declares all three v2 operations and exact caller-facing types. The current Protocol omits mandatory() and leaves hold() untyped.

Smallest correction when separately authorized:
- import/use ContextManager and Hashable in the Protocol declaration;
- declare the three exact v2 methods above;
- preserve the existing concrete implementation and legacy exact-object aliases;
- do not make Graph depend on OwnerMutationGate concrete type.

No current Runtime code imports the Protocol, so this mismatch has not yet produced a live consumer failure. It is nevertheless a real future-integration blocker.

### GATE-QUIESCE-01 — duplicate mandatory waiters are not included in close() quiescence

**Classification:** Confirmed concrete lifecycle/quiescence defect; higher priority than the annotation mismatch.

Current acquire_mandatory() behavior:
1. A duplicate stable intent finds the existing _mandatory_intents[intent] ticket.
2. It waits directly on the Gate Condition until that exact ticket is removed.
3. It returns False.

The duplicate waiter is not represented in _mandatory, _ordinary, _mandatory_intents as a distinct waiter, or any separate waiter/caller count. close() only rejects while a holder, ordinary queue entry, mandatory queue entry or outstanding intent exists.

Therefore the following interleaving is possible:
1. Leader owns mandatory intent K.
2. Duplicate caller waits for K to disappear.
3. Leader releases K, removing it from _mandatory_intents and notifying all.
4. Before the duplicate waiter reacquires the Condition, another thread calls close().
5. With no holder/queue/intent left, close() can set CLOSED and return.
6. The duplicate waiter then wakes; the duplicate branch does not re-check CLOSED and returns False.

The duplicate caller may still need to inspect its exact owner receipt and retry if pending. Returning False after the shared Gate has become CLOSED makes that required retry impossible. More fundamentally, close() has claimed quiescence while a mandatory waiter still exists.

### GATE-QUIESCE-02 — mandatory-capacity waiters are also not explicitly tracked

**Classification:** Confirmed source gap; related to GATE-QUIESCE-01.

Callers waiting because len(_mandatory_intents) reached mandatory_intent_capacity wait on the Condition without a separately tracked waiter identity/count. While capacity is full, the intent dictionary usually prevents close() from succeeding. When an intent is removed, however, the capacity waiter and a concurrent close() race to reacquire the Condition. The Gate has no explicit count/receipt for the sleeping admission caller.

The capacity waiter's loop does re-check CLOSED and raises OwnerMutationBusy; unlike the duplicate branch, it does not return a false success. Nevertheless, close/quiescence semantics currently depend on scheduling rather than an explicit waiter-drain invariant. A3.12.40 must settle whether all admitted mandatory-call attempts are tracked through admission outcome and whether close() must wait for them or reject until they exit.

### GATE-SEMANTICS-01 — execute=False is not a receipt

**Classification:** Accepted existing semantic; not a Gate bug by itself.

A duplicate caller receives False only to indicate it did not execute the coalesced intent. It does not prove that caller's own Graph operation, completion receipt or lifecycle obligation was applied.

The frozen Graph contracts correctly require:
- immutable per-operation receipt created before callback execution;
- exact receipt inspection after either True or False;
- retry of the same stable mandatory key while that exact receipt remains pending;
- no completion drop, inflight decrement or terminal publication based solely on False.

Do not add a Graph receipt store to the Gate. The Gate serializes; Graph owns lifecycle truth.

### GATE-KEY-01 — intent keys need stable hash/equality for their lifetime

**Classification:** Contract clarification required; no observed in-repository misuse.

The public method accepts Hashable. Its dictionary coalescing assumes the key's hash and equality remain stable while outstanding. The normative Graph keys are tuples of immutable strings/integers and satisfy this. The API contract should explicitly require stable hash/equality for the full outstanding lifetime; arbitrary mutable-hash user objects are unsupported.

## 4. Locking and state-machine review

Confirmed implementation behavior:
- ordinary acquisition is FIFO, bounded by max_waiters and acquisition timeout, and rejects while not OPEN;
- mandatory admission has priority over ordinary waiters and remains accepted in DRAINING;
- duplicate mandatory keys coalesce;
- mandatory distinct-key capacity is bounded; callers beyond capacity wait without allocating another ticket;
- the Gate is non-reentrant and releases the active ticket only from its owning thread;
- begin_draining() rejects no current holder but changes admission state and notifies waiters;
- close() requires DRAINING and checks current holder/ordinary queue/mandatory queue/outstanding intent dictionary;
- deadline is cooperative and never force-releases a holder.

No reverse owner lock, callback, Graph receipt or domain state exists in the Gate. No evidence supports adding a Gate-owned lifecycle receipt registry or making Graph own Gate shutdown.

The key missing invariant is not “Gate must know Graph receipts”; it is “Gate cannot claim its own CLOSED/quiescent state while its own mandatory callers are still waiting for admission/coalescing to settle.”

## 5. Existing tests and exact future test allowlist

Current tests/test_owner_mutation.py covers ordinary FIFO/exclusion, ordinary timeout/capacity, mandatory priority, duplicate coalescing, mandatory capacity waiting, DRAINING/CLOSED behavior, close rejection while held, reentrancy/wrong-thread release/deadline, compatibility identity, context-manager exception release and default capacity 33.

tests/test_composition_freshness.py covers the legacy facade's ordinary exclusion, non-reentrancy, timeout/capacity, cooperative deadline, close while held and FIFO/capacity behavior.

Missing focused cases:
1. Protocol v2 declaration includes hold, mandatory, deadline_exceeded with the exact caller-facing contract.
2. Concrete Gate structurally satisfies the Protocol without importing concrete Gate into future consumers.
3. A duplicate mandatory waiter is still outstanding after the leader removes its ticket; close must not succeed until the duplicate has exited its mandatory admission/context path.
4. Race duplicate wake-up against close deterministically; no duplicate may return False after CLOSED if the protocol requires owner retry.
5. Capacity waiter vs close race has deterministic, documented outcome and no falsely reported quiescence.
6. Multiple duplicate joiners and distinct capacity waiters drain without ticket leak or starvation.
7. DRAINING continues to accept and settle mandatory callers; CLOSED rejects new callers and is terminal.
8. Stable intent key semantics are documented and validated where practical.
9. Exception/cancellation while a caller is waiting leaves no stale waiter accounting and does not release another caller's ticket.
10. Preserve exact legacy alias identity and ordinary lane behavior.

**Narrow future implementation/test allowlist, only after A3.12.40 contract reconciliation:**
- Runtime: runtime/owner_mutation.py
- Tests: tests/test_owner_mutation.py, tests/test_composition_freshness.py
- Contract docs: docs/OWNER_MUTATION_GATE_PROTOCOL.md, docs/APP_INSTANCE_FRAME_SOURCE_CAPABILITY_AND_GATE_PROTOCOL.md
- Acceptance record: a new dated A3.12 implementation record.

No Graph supervisor, FramePublicationAuthority, compositor owner, production assembly, native probe or E0 workload is in this allowlist.

The duplicate/close race tests must be deterministic. Do not rely only on sleeps. A3.12.40 must choose a narrow synchronization seam for testing (for example, an internal waiter accounting invariant with observable state in a controlled unit-test harness); do not add public telemetry or a second queue merely to make tests convenient.

## 6. Readiness and non-goals

| Area | Status |
|---|---|
| Concrete ordinary/mandatory behavior | Implemented; focused tests exist |
| Protocol v2 declaration | NOT READY — missing mandatory and typed hold |
| Duplicate mandatory waiter close-quiescence | NOT READY — confirmed defect |
| Capacity waiter close-quiescence | NOT READY — explicit tracking/invariant unresolved |
| execute=False owner receipt semantics | Normative Graph responsibility; do not move into Gate |
| Stable intent key contract | Clarification required |
| Current Graph/Frame Protocol consumers | None in Runtime source |
| Graph lifecycle integration | NOT AUTHORIZED / NOT IMPLEMENTED |
| Isolated resource-profile target, callback termination, native observer lifetime, E0 | Separate blockers; unchanged |

This review is documentation-only. No tests, py_compile, Runtime edits, type-checker installation, package installation, benchmark, stress test, E0, hardware, commit or push occurred.

## 7. Next step

**W4.15-A3.12.40 — OwnerMutationGate Mandatory Waiter / Close Quiescence Contract Reconciliation (PROPOSED; documentation-only).**

Resolve the exact lifecycle of duplicate joiners and capacity waiters, the close linearization point, what constitutes a fully exited mandatory call, deterministic test synchronization, and stable intent-key rules. Then issue the smallest Runtime/test allowlist. Do not combine this with Graph integration or speculative public Gate observability.
