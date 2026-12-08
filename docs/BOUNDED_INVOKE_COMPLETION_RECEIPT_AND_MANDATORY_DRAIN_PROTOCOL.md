# Bounded Per-Instance INVOKE Completion Receipt & Coalesced Mandatory Drain Protocol

**Work package:** W4.15-A3.12.21  
**Status:** ACCEPTED — documentation-only concurrency protocol; Runtime implementation NOT READY  
**Date:** 2026-12-08

## 1. Decision

A per-instance mandatory Gate intent is a serialized drain wake-up, not a one-operation ticket and not permission to discard duplicate callers' work.

Every accepted INVOKE receives a unique immutable admission receipt. Every dispatcher completion publishes one immutable completion receipt into the same per-instance bounded inbox. All per-instance mandatory callers (INVOKE completion, STOP, failure, close request) request service of that inbox through the same stable mandatory intent. The current Gate's execute=False means only that another drain leader completed while this caller waited; it never means that this caller's own receipt or lifecycle obligation was applied.

The caller must re-check its exact receipt/obligation after every mandatory return and re-enter the same intent until acknowledged. This makes coalescing safe without one Gate intent per invocation and without a second unbounded queue.

## 2. Identities and receipt schema

### 2.1 Invocation admission receipt

Conceptual immutable InvokeAdmissionReceipt:
- contract_version = invoke-admission/1;
- exact supervisor owner_id + owner_generation;
- exact canonical AppInstanceRef and exact capability/source identity when enabled;
- monotonically increasing positive uint64 invoke_sequence, scoped to that AppInstanceRef generation;
- opaque host-created invoke_id (at least 128 bits uniqueness);
- immutable operation label/provenance digest only; never retain arbitrary mutable args/results in the receipt;
- state is held by the supervisor's bounded ledger, not mutated on the receipt value.

The token is minted only after ordinary Gate admission and the Graph Condition confirms exact RUNNING state. The same critical section reserves one in-flight slot, increments inflight, inserts the token into the active-invocation ledger, and advances the sequence. If capacity or sequence exhaustion occurs, reject before dispatcher execution. No sequence wrap/reuse.

The dispatcher receives no authority to mint, replace or settle a receipt. The trusted host wrapper retains it across the callback.

### 2.2 Completion receipt

Conceptual immutable InvokeCompletionReceipt:
- exact InvokeAdmissionReceipt identity (object identity plus all scope fields);
- terminal outcome: SUCCEEDED or FAILED;
- bounded error classification/string digest for failure; no arbitrary exception object/traceback retained;
- opaque completion nonce or one-shot host wrapper identity.

Exactly one terminal completion fact may be accepted per admission token. A duplicate submission with the same exact token and same outcome is idempotently recognized; a conflicting second outcome is rejected as protocol violation and cannot decrement inflight again.

The original application result/exception is delivered to the waiting caller separately. It is not stored in the lifecycle receipt mailbox.

## 3. One bounded per-instance inbox and accounting

There is exactly one per-instance transition inbox/ledger, owned by GraphApplicationSupervisor. It contains:
- active invocation admission tokens;
- pending completion receipts;
- completion acknowledgement state;
- pending STOP/revoke/close obligations and their acknowledgement state;
- one coalesced drain-needed marker.

This is not a second independent work queue. It is the single bounded owner ledger through which all per-instance mandatory transitions are serialized.

### 3.1 Capacity contract

max_inflight_per_instance and max_completion_drain_batch are mandatory inputs from the versioned aggregate resource profile. No numeric default is inferred from current tests or the existing 32-instance limit.

- Admission is rejected/backpressured before dispatcher execution when active invocation slots reach max_inflight_per_instance.
- The active-token ledger and completion inbox are each bounded by that same per-instance in-flight reservation count; a completion cannot exist without a previously reserved token.
- Pending STOP/revoke/close obligations have a fixed finite number of typed slots per instance, not an append-only list.
- Total invocation token/completion bound is max_instances × max_inflight_per_instance plus finite typed lifecycle slots. Aggregate bytes, retained outcomes and drain cost belong in the same measured resource profile.
- If the profile does not define and validate these limits, Gate-integrated INVOKE is unavailable/fail-closed; do not silently fall back to unbounded inflight or invent a cap.

max_completion_drain_batch is a finite profile value chosen from measured Gate hold budget and worst-case bounded ledger processing. A drain handles at most that many completion receipts per Gate acquisition. A larger pending inbox is processed in later drain turns. This bounds Gate hold time without dropping receipts.

### 3.2 Exact accounting invariant

inflight == count(active admission tokens not yet acknowledged)

The transition PENDING_COMPLETION → ACKNOWLEDGED and matching inflight -= 1 happen atomically under the exact shared Gate and Graph Condition, once only.

Admission increments inflight and inserts the token atomically under ordinary Gate + Graph Condition. Completion ingress only publishes an immutable fact into its pre-reserved slot; it does not decrement inflight, change lifecycle state, close the application or acknowledge the receipt.

A token's reservation guarantees a completion slot before dispatcher execution starts. When a completion is acknowledged, its active token/slot is retired; the sequence high-water remains and prevents reuse. A late duplicate for a retired token is stale and cannot mutate accounting.

## 4. Completion ingress and drain algorithm

### 4.1 Ingress (no Gate held)

After dispatcher returns or raises:
1. Build one immutable terminal completion receipt from the exact admission token.
2. Under Graph Condition only, verify the token is active and its reserved slot is empty; publish the receipt as PENDING. This is an inbox fact-ingress operation only: it cannot mutate lifecycle state, inflight, capability state, close ownership or terminal status.
3. Release Graph Condition completely.
4. Request the stable per-instance mandatory intent.
5. Never acquire Gate while holding Graph Condition.

The ingress write is deliberately a bounded fact handoff outside Gate so concurrent completions can publish distinct receipts while one mandatory intent is outstanding. It is not a lifecycle transition and is not externally observable as a settled completion.

### 4.2 Mandatory drain service

Stable key:
("graph-instance", owner_id, owner_generation, instance_id, instance_generation).

Every per-instance mandatory caller uses the same drain service. When execute=True, the leader:
1. Acquires Graph Condition after Gate.
2. Selects at most max_completion_drain_batch PENDING completion receipts in stable invoke_sequence order.
3. Applies each receipt exactly once: marks token settled, decrements inflight once, records its bounded acknowledgement, and if outcome is FAILED while state is RUNNING, transitions lifecycle to FAILED and revokes capability in this same Gate-protected phase.
4. Services any pending STOP/revoke/close obligation in the same owner transaction: revocation/STOPPING has priority over normal completion; it cannot be postponed behind an unbounded stream of new completions.
5. Claims application.close only when lifecycle state requires close and inflight is zero; close callback itself is never called here.
6. Notifies waiters and releases Graph Condition, then Gate.

The leader must not process more than the profile batch bound. A drain may finish with PENDING receipts remaining; this is not success for those callers.

When execute=False, the caller performs no mutation. It checks its exact receipt/obligation under Graph Condition:
- if ACKNOWLEDGED, return/continue;
- if still PENDING, retry the same mandatory intent;
- if token is unknown, retired, mismatched or has conflicting outcome, fail closed without decrementing inflight.

This retry loop is mandatory. A caller must never interpret execute=False alone as acknowledgement.

### 4.3 Preventing a lost wake-up

The receipt is inserted before the caller requests Gate. Therefore:
- if it arrives before a leader's bounded snapshot, the leader may drain it;
- if it arrives after the leader's snapshot, it remains PENDING; its caller coalesces with the active intent, receives execute=False, observes PENDING, then re-enters after the old intent is removed;
- if it arrives after the prior intent is removed, it becomes the next leader directly.

No completion depends on being included in an earlier leader's snapshot. The caller retains its exact receipt/token until acknowledgement. A retry is not a second completion submission.

### 4.4 Gate BUSY / DRAINING

Ordinary Gate BUSY applies only to new START/INVOKE admission; no dispatcher is run if admission did not acquire Gate.

Completion, STOP, failure and close finalization use mandatory lane, which remains admitted in DRAINING. If mandatory acquisition is blocked by capacity of distinct outstanding intents, the caller waits/retries without allocating another intent or dropping its receipt. CLOSED is legal only after every per-instance inbox, token, callback and mandatory intent is quiescent. A completion arriving after CLOSED indicates a violated shutdown invariant; report a fatal protocol error and do not mutate closed owners.

## 5. STOP, failure and close interaction

### 5.1 STOP

STOP publishes a fixed typed STOP obligation for the exact instance generation, then requests the same per-instance mandatory drain intent.

The drain leader:
- atomically transitions RUNNING → STOPPING and revokes capability immediately, before waits/callbacks;
- marks STARTING as stop_requested/non-accepting without activating a capability;
- continues draining all accepted completion receipts in bounded turns;
- does not admit new INVOKE after STOPPING;
- claims close exactly once only after inflight reaches zero.

STOP caller waits outside Gate for its exact STOP obligation and terminal receipt. If it received execute=False, it checks acknowledgement and retries the same intent while pending. It never treats another caller's drain as proof its STOP request was applied.

### 5.2 Dispatcher failure

A FAILED completion is a receipt like any other and consumes its reserved slot. The drain leader applies it exactly once. If lifecycle is still RUNNING, it transitions to FAILED and revokes capability before Gate release. If STOPPING already won, the failure is retained as bounded diagnostic outcome but cannot restore RUNNING or reverse STOPPING. In either case, inflight decrements once. Close is claimable only when inflight becomes zero.

Multiple simultaneous dispatcher failures each retain their own completion receipt; only the first eligible one establishes lifecycle FAILED. All accepted invocation tokens still settle exactly once.

### 5.3 close_all

close_all uses the distinct owner-wide mandatory barrier key:
("graph-close-all", owner_id, owner_generation).

The barrier atomically:
- closes new START/INVOKE admission;
- marks STARTING instances stop_requested;
- transitions every RUNNING instance to STOPPING and revokes each active capability;
- publishes one fixed per-instance STOP obligation for each retained live instance.

After releasing the close_all Gate, orchestration requests per-instance drain intents. It does not hold the owner-wide barrier while acquiring per-instance intents, waiting or invoking close callbacks.

The close_all completion condition requires:
- no active admission token;
- no PENDING completion receipt;
- every completion receipt acknowledged and inflight == 0;
- all STOP obligations acknowledged;
- every application close callback completed exactly once;
- every retained instance terminal;
- no per-instance mandatory drain still outstanding.

Only then may assembly move the shared Gate to final CLOSED after all other owners also report quiescence.

## 6. Race matrix

| Race | Required ordering | Required result |
|---|---|---|
| Two INVOKEs complete together | Both ingress distinct receipts; one drain leader | Both inflight slots decrement exactly once |
| Completion arrives during drain snapshot | If after snapshot, remains PENDING | Caller sees execute=False, retries; no lost completion |
| Many completions exceed one batch | Bounded batches under repeated same intent | All eventually ACK; Gate hold remains bounded |
| STOP races successful completion | STOPPING/revoke has priority if present in same drain transaction | Completion settles but cannot restore RUNNING |
| STOP races dispatcher failure | First serialized lifecycle transition wins; failure receipt still settles | Capability revoked no later than FAILED/STOPPING commit |
| STOP while INVOKE callback runs | STOP revokes immediately; callback publishes receipt later | Close waits until receipts ACK and inflight=0 |
| close_all races completion | Barrier revokes/closes admission; mandatory completion still admitted | No new INVOKE; old receipts drain before close |
| close_all races START factory | Barrier sets stop_requested; factory remains outside Gate | Factory result closed once; no ACTIVE capability |
| DRAINING with pending completions | Mandatory drain remains admitted | Receipts settle; no new ordinary admissions |
| Duplicate completion submission | Exact token/outcome maps to existing pending/acked receipt | No second decrement |
| Conflicting duplicate outcome | Reject protocol violation | No overwrite or second decrement |
| Mandatory duplicate returns False | Caller rechecks own receipt/obligation | Retry if pending; never discard |
| close callback fails | Terminal FAILED diagnostic | No duplicate close claim; no inflight underflow |
| Gate deadline expires during drain | Stop at bounded safe boundary; release Gate | Remaining receipts stay PENDING for next turn |

## 7. Locking and atomicity

- Admission: Gate → Graph Condition; reserve token/slot and increment inflight atomically.
- Completion ingress: Graph Condition only; publish pre-reserved immutable fact; release before mandatory acquisition.
- Drain: Gate → Graph Condition; apply receipts, decrement inflight, lifecycle transition/revocation and close claim atomically.
- Waits and callbacks: no Gate and no Graph Condition.
- Never hold Graph Condition while acquiring Gate.
- Never call public methods that reacquire Gate from inside a drain leader.
- No simultaneous Graph Condition + separate mailbox lock; Graph Condition owns the single inbox/ledger.
- No unbounded result/exception retention in the ledger.

## 8. Acceptance invariants and focused tests required later

1. Every accepted admission has exactly one reserved completion slot before dispatcher invocation.
2. No rejected admission invokes dispatcher.
3. Every accepted admission produces one terminal receipt, even when STOP/close_all has revoked publication.
4. Each receipt decrements inflight exactly once; duplicate receipt never decrements again.
5. inflight equals unsettled admitted-token count at every Gate-protected observation.
6. execute=False never implies receipt acknowledgement; pending caller retries.
7. Per-instance mandatory intent count remains one regardless of concurrent INVOKE count.
8. Active tokens and pending receipts never exceed profile-derived per-instance capacity.
9. Each drain turn respects profile batch and Gate hold deadline.
10. STOP/FAILED revocation precedes external close callback and cannot be reversed by late completion.
11. close_all revokes all sources before waits/callbacks and returns only after all receipt/callback obligations settle.
12. Gate CLOSED cannot coexist with active tokens, pending receipts, outstanding per-instance drain, or callback.
13. Sequence exhaustion/owner-generation mismatch/token mismatch fail closed.

Future focused tests: concurrent successes/failures; completion arriving after drain snapshot; batch overflow; duplicate/conflicting completion; STOP concurrent with completions; close_all at max active instances and max per-instance inflight; blocked dispatcher plus DRAINING; callback failure; deadline-limited multi-turn drain; sequence exhaustion; no callback/wait under Gate/Condition. Exact test files remain unauthorized until later readiness review.

## 9. Unresolved profile inputs / implementation blockers

Implementation remains NOT READY until the aggregate resource profile provides:
- max_inflight_per_instance;
- max_completion_drain_batch;
- per-token/receipt/acknowledgement memory bound;
- aggregate 32-instance worst-case memory bound;
- bounded drain worst-case work/time under Gate;
- policy for dispatcher calls that never return.

A host timeout cannot safely decrement inflight or fabricate a terminal receipt while the dispatcher still runs. Cancellation requires an explicit cooperative cancellation/termination contract; until then STOP/close_all may remain pending and must fail visibly rather than pretend quiescence.

Also unresolved: exact immutable receipt API and result delivery; per-instance STOP/close obligation representation; lifecycle token and canonical AppInstanceRef integration; exact shared Gate root; atomic close_all barrier; FramePublicationAuthority. No numeric concurrency limits are invented and no Runtime/test allowlist is issued.

## 10. Explicit exclusions

No Runtime/tests/py_compile, Gate implementation changes, Graph capability plumbing, FramePublicationAuthority, host adapter, E0, persistence, IPC, VM, kernel, device, driver, firmware, display, GPU, audio or hardware.
