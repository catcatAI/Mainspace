# OwnerMutationGate Mandatory Waiter and Close Quiescence Contract

**Work package:** W4.15-A3.12.40  
**Status:** ACCEPTED — documentation-only contract reconciliation; Runtime/test implementation remains NOT READY  
**Date:** 2026-12-09

## 1. Purpose and decision

This contract resolves A3.12.39 without moving Graph lifecycle receipts into the Gate or widening the structural consumer Protocol.

The Gate owns its own admission and context lifetimes. The composition root owns final shutdown. Graph owns operation receipts and must settle them before the root closes the shared Gate.

**CLOSED is a linearized Gate state, not a best-effort observation. It may be committed only while holding the Gate Condition and only when no holder, queued waiter, outstanding intent, mandatory admission attempt, or active mandatory context remains.**

close() remains nonblocking and fail-closed: if any such work exists, it raises OwnerMutationError and leaves the state DRAINING. It does not wait while holding the Condition. The composition root retries only after owners independently prove quiescence.

## 2. Stable public consumer Protocol v2

The structural Protocol remains exactly:
- hold() -> ContextManager[OwnerMutationGateProtocol]
- mandatory(intent: Hashable) -> ContextManager[bool]
- deadline_exceeded() -> bool

No close(), begin_draining(), direct acquire()/release(), private lock, waiter counter, Graph receipt or quiescence telemetry is added to this consumer Protocol.

Concrete generator methods may retain Iterator annotations under contextmanager; the Protocol describes the caller-facing ContextManager result.

## 3. Terminology

- Mandatory admission attempt: a call accepted for consideration by acquire_mandatory(), from the moment it passes the CLOSED check under the Condition until it has atomically obtained a ticket/holder or atomically completed as a duplicate/rejection.
- Mandatory context scope: one call to the public mandatory() context manager, from before it begins acquisition until its finally has completed after the caller exits the yielded body. This includes duplicate callers whose yielded value is False.
- Mandatory ticket/intent: one distinct stable key represented in the intent map and, while queued, the mandatory queue; when executing, it is represented by the holder.
- Duplicate joiner: a mandatory context scope whose key already has an outstanding ticket. It waits for that exact ticket to disappear and receives False; it never executes that ticket's transition.
- Capacity waiter: a distinct-key mandatory admission attempt waiting for a free intent slot. It has no ticket until capacity is available.
- Gate quiescence: no Gate-owned caller can still acquire, hold, or use a mandatory context whose completion is part of Gate shutdown.

## 4. Required accounting and lifecycle

The concrete implementation needs two distinct internal counts, both guarded by the same Gate Condition:

1. mandatory_admissions: every accepted acquire_mandatory() attempt, including duplicate joiners, capacity waiters and queued ticket owners, until the admission outcome is linearized.
2. mandatory_contexts: every entered public mandatory() context scope, from before acquisition until after the yielded body exits and the context manager's finally completes.

These are internal invariants, not public telemetry, independent queues, or Graph receipt registries.

### 4.1 Admission attempt accounting

- The CLOSED check and increment of mandatory_admissions occur atomically under the Condition.
- Every success, duplicate outcome, CLOSED rejection after a wait, exception, interruption or cancellation path decrements exactly once under the same Condition and notifies waiters.
- For a unique ticket, the attempt count is decremented only after the ticket is represented by the mandatory queue or holder. There must be no unrepresented handoff interval.
- For a duplicate, the attempt remains counted until the exact original ticket has been removed and the duplicate outcome has been linearized under the Condition.
- For a capacity waiter, the attempt remains counted throughout all capacity waits and any subsequent duplicate-coalescing wait.
- No path may decrement another caller's count or ticket.

### 4.2 Context-scope accounting

- mandatory_contexts increments under the Condition after confirming the Gate is not CLOSED and before entering acquisition.
- It remains active across the entire yielded body for both execute=True and execute=False.
- In finally, a True executor releases its exact ticket first; then the context scope decrements exactly once under the Condition and notifies.
- A False duplicate caller does not release the leader's ticket; its own context scope remains counted until its receipt inspection/retry decision in the body has completed.
- Exceptions from acquisition or from the yielded body still settle the caller's own accounting exactly once.
- A context body must not call close() on the same Gate; the active scope correctly makes close fail.

This is deliberately scoped to mandatory(), the structural consumer API. acquire_mandatory() remains a low-level concrete primitive for compatibility/testing; a direct caller receiving False has completed its Gate admission call and must coordinate any later owner receipt inspection/retry with its owning subsystem's shutdown barrier. Future Graph/Frame consumers use mandatory(), not the low-level method.

### 4.3 Ticket ownership and release

- Exactly one caller owns each distinct intent ticket.
- Only the owning thread releases a held ticket.
- The intent map entry is removed only when the exact ticket is released or a failed acquisition removes its own unpromoted ticket.
- Duplicate callers never release, replace or mutate the leader's ticket.
- A stable intent key must preserve hash and equality for its entire outstanding lifetime. Immutable tuples of primitive values satisfy the Graph contract. Mutable-hash/equality keys are unsupported; do not attempt to repair mutated dictionary keys by scanning or rebuilding the map.

## 5. State transitions and close linearization

### OPEN → DRAINING

begin_draining() changes the state under the Condition and rejects future ordinary acquisitions. Mandatory work remains admissible while DRAINING, including work required to finish revocation and lifecycle drain.

### DRAINING → CLOSED

close() acquires the Condition and checks, in one atomic critical section:
- no current holder;
- no ordinary queue entries;
- no mandatory queue entries;
- no outstanding mandatory intent map entries;
- mandatory_admissions == 0;
- mandatory_contexts == 0.

Only if all predicates hold does it set CLOSED before releasing the Condition. This assignment is the close linearization point.

If any predicate fails, close() raises OwnerMutationError and leaves state DRAINING. It does not wait or spin. The composition root retries after the relevant owner receipts/callbacks/contexts have settled.

### Race outcomes

- If a new mandatory caller acquires the Condition first while DRAINING, it increments its accounting before releasing the Condition; close sees the count and fails.
- If close acquires the Condition first and commits CLOSED, the later mandatory caller observes CLOSED and is rejected before admission.
- A duplicate cannot be hidden between removal of the leader's intent and its own wake-up: its admission count remains nonzero until its duplicate outcome is linearized.
- A capacity waiter cannot be hidden between capacity release and its next admission decision: its admission count remains nonzero until it either owns a ticket/holder or rejects.
- A duplicate using mandatory() remains counted through its body. Therefore close cannot overtake its exact-receipt inspection while that context remains open.
- A caller may be scheduled to resume in Python after CLOSED even though its admission outcome linearized before CLOSED. Correctness is defined by the Condition-protected linearization order, not wall-clock scheduling of the caller's next instruction.

## 6. Graph receipt semantics remain separate

execute=False means only that this context did not execute the coalesced intent. It is never a Graph acknowledgement.

Graph must:
1. preserve its immutable exact operation receipt;
2. inspect that receipt inside the duplicate mandatory() context after the shared ticket completes;
3. if ACKNOWLEDGED, continue;
4. if PENDING, exit the current context and retry the same stable key in a new context;
5. never drop completion, decrement inflight or publish terminal state solely because execute was False.

The context-scope count protects the receipt inspection that occurs within that context. Graph's owner-wide close_all QUIESCENT receipt remains responsible for proving there are no pending Graph receipts or future retries before the composition root closes the Gate. The Gate does not infer that domain fact.

The root shutdown order remains:
Graph closes ordinary admission and settles accepted START/INVOKE/CLOSE work → Graph terminal receipts and close_all QUIESCENT receipt → all other participating owners quiesce → Gate enters DRAINING → mandatory shutdown obligations settle → Gate close succeeds → remaining providers/resources close in their separately specified order.

No Gate close may substitute for Graph terminal proof.

## 7. Deterministic structural-test strategy

Tests must not use sleeps as proof that a waiter has entered a Condition wait.

Use a test-local Condition proxy/wrapper around a real threading.Condition to signal a threading.Event when a selected worker reaches wait(). The wrapper delegates lock acquisition/release, wait, notify and notify_all to the real Condition; it adds no production API or public metrics. Coordinate the competing close call only after the event proves the target worker is parked. Keep leader release controlled by a separate Event.

Required deterministic scenarios:
1. Duplicate joiner parked on an existing intent; release leader; race close; close must fail while duplicate admission/context is active; duplicate returns False; after its context exits, close may succeed.
2. Duplicate joiner receives False and keeps its context body open; close must fail until body exits, even though the leader's ticket is gone.
3. Capacity waiter parked at full distinct-intent capacity; release one intent; race close; close must fail until waiter either receives a ticket and settles or is rejected by a documented state transition.
4. Multiple duplicate joiners all drain; no leaked counts/tickets; close succeeds only after every context exits.
5. DRAINING accepts mandatory admission; CLOSED rejects all later mandatory contexts before their scope is admitted.
6. Exceptions during acquisition/context body settle exactly the caller's own count once.
7. Direct low-level acquire_mandatory duplicate/capacity paths settle admission count and preserve legacy return/error semantics.
8. Repeated close after CLOSED follows the retained idempotency behavior; begin_draining after CLOSED remains an error.
9. Stable immutable keys coalesce; mutable-hash keys are documented as unsupported.
10. Ordinary FIFO, mandatory priority, legacy alias identity and existing bounded capacities remain unchanged.

The Condition proxy is test-local only. Do not expose waiter counters, callbacks, debug hooks or a second synchronization primitive in the production Gate merely to simplify tests.

## 8. Exact future implementation/test allowlist

After this contract is accepted, the smallest authorized implementation slice may be:
- runtime/owner_mutation.py: Protocol v2 declaration; internal admission/context accounting; close predicate; exact exception/finally balancing.
- tests/test_owner_mutation.py: Protocol structural conformance and deterministic duplicate/capacity/close tests.
- tests/test_composition_freshness.py: legacy alias and shutdown regression coverage.
- docs/OWNER_MUTATION_GATE_PROTOCOL.md: align v2 typing and close semantics.
- docs/APP_INSTANCE_FRAME_SOURCE_CAPABILITY_AND_GATE_PROTOCOL.md: keep exact v2 signature and clarify close/quiescence boundary.
- one dated acceptance record.

No Graph supervisor, FramePublicationAuthority, compositor owner, assembly root, native probe, E0 or hardware work is included. No numeric capacities are changed.

## 9. Readiness

| Concern | Decision |
|---|---|
| Protocol v2 shape | Resolved; source declaration still needs implementation |
| Duplicate waiter lifetime | Resolved by admission + context-scope accounting |
| Capacity waiter lifetime | Resolved by admission accounting |
| close() linearization | Resolved; atomic Condition predicate, fail-closed retry |
| execute=False | Graph receipt responsibility; receipt inspection occurs within mandatory context |
| Stable intent key | Immutable hash/equality required while outstanding |
| Deterministic tests | Test-local Condition proxy; no production test hook |
| Runtime implementation | Not performed in this documentation phase |
| Numeric capacity/profile | Unchanged; no new value selected |

This is a contract reconciliation only. It does not claim the source is fixed or the tests pass.
