# W4.13-A3.3.2 — Interface Boundary Review & Design

**Date:** 2026-12-07  
**Disposition:** DESIGN BASELINE COMPLETE — implementation not authorized  
**Maturity:** Source/API review and contract/state-machine design; no runtime execution evidence added  
**Input evidence:** A3.3.1 closure audit (73 / 152 / 488), four finding dispositions, current owner/adapter/router/scene source inspection  
**Runtime/shared-contract/test modifications:** None

## 1. Purpose and boundary

A3.3.2 resolves the interface questions consolidated at A3.3.1 closure. It does not implement the answers. Its output is a design baseline for separately authorized implementation slices.

Reviewed source boundaries:

- `runtime/input_contracts.py`: `SeatRef`, `OwnerRevisionStamp`, `InputDecisionProvenance`, `InputEventEnvelopeV2`, and `InputRoutingDecisionV2`.
- `runtime/seat_input_state.py`: single-lock `SeatInputStateOwner`, retained exact event receipts, non-evictable `(DeviceRef, stream_id)` generation high-water, and ordered fence delivery/acknowledgement.
- `runtime/input_adapter_contracts.py`: `SpatialPointEvidence.state_owner` and the Input/2-to-Router projection boundary.
- `runtime/input_adapters.py`: `SyntheticInputAdapter.route()` receipt check → Scene prepare → `InputRouter.accept()` → Scene commit, plus retained cancellation retry.
- `runtime/input_router.py`: independently locked Router admission, stream high-water and cancellation-control ledgers.
- `runtime/interaction_scene.py`: independently locked prepare/commit and upstream state-fence reconciliation.

No production input-fence orchestration coordinator was found in the inspected runtime. Existing test code manually composes the owners; that is evidence harness code, not an existing production orchestration owner.

## 2. F-01 — Separate SeatRef identity from SeatInputStateOwner identity

### 2.1 Confirmed semantic collision

`InputDecisionProvenance.seat` is currently validated by `InputEventEnvelopeV2` and `InputRoutingDecisionV2` against the exact `SeatRef` carried by the envelope/decision. Its generation therefore means **SeatRef generation**.

The same stamp is also consumed as though it identified the `SeatInputStateOwner` instance:

- `SyntheticInputAdapter.route()` compares `provenance.seat.owner_id/generation` with `seat_state.owner_id/generation`.
- `SpatialPointEvidence.state_owner` is compared with `provenance.seat` in `InputRouterCompatibilityProjection`.

Those are different generation domains even when their owner IDs happen to match. The default tests use SeatRef generation 1 and SeatInputStateOwner generation 1, masking the collision. A replacement SeatRef generation 2 under the same still-live owner instance generation 1 is valid at the state owner but rejected at the Adapter boundary.

### 2.2 Design decision

Keep the SeatRef stamp bound exclusively to the exact `SeatRef`. Introduce a distinct, typed `SeatInputStateOwner` identity/lifecycle stamp for the state-owner instance. The stamp must bind at least owner ID and owner generation; revision may be included only if the contract needs a snapshot-specific freshness condition.

Bind all of the following independently:

1. `envelope.seat` ↔ `provenance.seat` (SeatRef identity/generation).
2. `provenance.seat_state_owner` (proposed name) ↔ the exact state-owner instance.
3. `SeatInputStateReceipt` ↔ the exact state-owner instance, device, event ID, sequence, SeatRef and APPLIED result.
4. `SpatialPointEvidence.state_owner` ↔ `provenance.seat_state_owner`, not the SeatRef stamp.

The exact receipt must not be transferable between two owner instances merely because their current receipt fields happen to compare equal. Prefer an owner identity stamp embedded in the receipt (or an equivalently unforgeable owner-bound receipt identity) and verify it against the provenance and the owner performing the retained-receipt lookup.

Do not remove generation validation. Preserve independent stale rejection for SeatRef, owner lifecycle, ProviderRef, DeviceRef and InputStreamRef.

### 2.3 Compatibility and acceptance direction

The field addition/version strategy is an implementation-slice decision, not silently fixed here. It must be additive or explicitly versioned, preserve existing Input/1 ABI and existing Input/2 meaning, and fail closed for new Adapter admission when the exact state-owner identity is absent or mismatched. All constructors/fixtures and projection consumers must be inventoried before choosing required versus optional-on-wire representation.

Acceptance cases:

- Owner generation 1 with SeatRef generation 1 routes successfully.
- Same owner generation 1 with SeatRef generation 2 routes successfully after valid replacement and complete baseline.
- Old SeatRef generation 1 receipt/projection is stale after replacement.
- Different SeatInputStateOwner instance/generation cannot reuse another owner's receipt, even if device/event/sequence/revision fields coincide.
- Mismatched state-owner stamp, SeatRef stamp, receipt SeatRef or owner lifecycle is rejected before Router statistics or Scene revision changes.
- Provider/device replacement remains independently stale and cannot be masked by SeatRef correctness.

## 3. F-02 — Adapter-visible stream-generation validation

### 3.1 Existing state

`SeatInputStateOwner` retains `_stream_generation_high[(DeviceRef, stream_id)]` as a non-evictable high-water. The map is private. `receipt(device, event_id)` proves that an exact receipt remains retained, but does not prove that its stream generation remains current. `snapshot()` exposes active aggregate state, not retired stream-generation high-water. Thus a fresh Adapter can replay a still-retained old BEGIN receipt after a newer BEGIN has superseded that stream identity.

### 3.2 Design decision

Add a bounded, read-only, typed stream-identity inspection/validation capability owned by `SeatInputStateOwner`, keyed by the exact `(DeviceRef, stream_id)`. It must not expose the mutable private dictionary or permit callers to advance/reset the high-water.

The result must distinguish at least:

- owner lifecycle unavailable/closed;
- exact DeviceRef active versus retired/stale;
- stream identity never observed (high-water absent);
- supplied generation is older than retained high-water (SUPERSEDED/STALE);
- supplied generation is the current retained generation and stream is active;
- supplied generation equals high-water but stream is retired/ended;
- BEGIN candidate is strictly newer than the retained high-water and may be considered for admission, subject to reservation;
- malformed or identity-mismatched request.

The Adapter must interpret the result by event phase: BEGIN requires a strictly advancing generation; UPDATE/END/CANCEL require the exact active generation. A still-retained receipt for a superseded BEGIN must be rejected before Router admission. Unknown identity must not be treated as current. The existing non-evictable high-water and bounded-capacity BACKPRESSURE semantics remain intact.

### 3.3 Concurrency limitation

A read-only query closes the already-superseded replay gap but does not close a query-to-admission race. The query must therefore be paired with F-03's reservation/commit protocol. Do not claim F-02 accepted merely because the query API exists.

Acceptance cases:

- old retained BEGIN receipt after newer BEGIN returns STALE before Router/Scene mutation;
- exact current UPDATE/END/CANCEL is allowed only while that stream generation remains active;
- ended current generation cannot be reopened as the same generation;
- unknown stream identity, retired DeviceRef and closed owner fail closed;
- a newer BEGIN candidate can advance only once, with duplicate/replay behavior remaining deterministic;
- high-water capacity exhaustion returns BACKPRESSURE without eviction or identity reuse.

## 4. F-03 — Linearize receipt validation and Router admission against revocation

### 4.1 Why a second lookup is insufficient

The owners have independent `RLock`s. `SyntheticInputAdapter.route()` currently obtains the retained APPLIED receipt, performs Scene preparation, then calls `InputRouter.accept()`. A DeviceRef, ProviderRef, SeatRef or InputStreamRef generation transition can occur after the receipt check and before Router admission. The deterministic A3.3.1 injections prove the old event can still be admitted and briefly publish downstream state; later fence/cancellation reconciliation only provides eventual cleanup.

### 4.2 Selected design direction: bounded admission reservation

Use an owner-issued, exact, bounded **input admission reservation** from `SeatInputStateOwner`. Reservation acquisition is the linearization point against state-owner revocation:

1. Under the SeatInputStateOwner lock, validate owner lifecycle, exact owner identity, exact SeatRef, DeviceRef/ProviderRef generations, exact retained APPLIED receipt, and stream-generation semantics.
2. In that same critical section, create a bounded reservation token bound to the exact event/receipt and every identity domain whose revocation would invalidate it.
3. Return the opaque immutable token. Do not hold the owner lock while calling Router or Scene.
4. While a conflicting reservation is active, every mutator that would revoke or supersede any bound identity must not pass it. The initial implementation should return typed BACKPRESSURE/RETRYABLE_BUSY rather than block while holding locks. Stream-affecting END/CANCEL and any event transition that would supersede the reserved stream identity must also serialize against the reservation; unrelated sibling identities remain independent. This includes provider/device/seat replacement, disconnect, shutdown, resync or mapping invalidation that fences a bound stream, and a newer BEGIN for the same `(DeviceRef, stream_id)`.
5. Adapter performs Scene prepare, Router admission, and exact Scene commit while retaining the reservation. It releases/consumes the reservation in a `finally`-equivalent path on success, rejection, compensation, or exception.
6. Once the reservation is released, a waiting/retried revocation may proceed and emit the normal exact fence. If revocation linearizes first, reservation acquisition returns STALE and Router is never called.

This establishes a serial order without holding the SeatInputStateOwner lock across downstream calls: either the reservation wins and the event transaction completes before conflicting revocation is permitted, or revocation wins and no reservation/event admission occurs. Reservation acquisition must revalidate the exact retained receipt and all relevant high-waters under the same owner lock that installs the reservation; there must be no check-then-register gap. A reservation is not proof of Scene/Router success; it is proof that the upstream identity cannot be revoked during the protected transaction.

### 4.3 Reservation contract requirements

- Exact owner instance/lifecycle identity and monotonically unique token identity.
- Exact receipt fingerprint or owner-bound receipt identity; DeviceRef; SeatRef; event ID/sequence; optional InputStreamRef; relevant ProviderRef/DeviceRef/SeatRef/stream generation high-waters.
- Single-use release; duplicate release returns a stable DUPLICATE/STALE result and cannot release another token.
- Bounded active-reservation capacity; exhaustion returns BACKPRESSURE before Router/Scene mutation.
- Conflict scope is hierarchical and precise: Provider replacement conflicts with all child devices; Device replacement/disconnect conflicts with that exact device; Seat replacement conflicts with all devices under that exact old SeatRef; stream generation advance conflicts with the exact DeviceRef + stream_id. Unrelated sibling Provider/Device/Seat/stream work should remain admissible.
- No silent timeout/expiry while Router admission may still be in flight. Expiry would reopen the TOCTOU window. If crash recovery is required later, it needs an explicit owner lifecycle/epoch recovery rule and a proven rule for reconciling possibly admitted Router state.
- Owner shutdown must not silently invalidate active tokens. It must return retryable busy/BACKPRESSURE or use a separately specified drain protocol.
- Token release must be guaranteed on all Adapter exits. No callback from the state owner into Adapter/Router/Scene while its lock is held.
- Lock order remains local: state owner lock only for reserve/release/mutator checks; Router and Scene keep their own locks. No nested cross-owner lock acquisition is introduced.

### 4.4 Failure and retry semantics

- Reservation BACKPRESSURE: no Router/Scene mutation; caller retries the same event and exact receipt. The API must document how the event source retains/retries the same event while its state receipt remains retained.
- Reservation STALE: no Router/Scene mutation; caller must obtain new state/projection evidence.
- Router BACKPRESSURE/REJECTED after reservation: release reservation; do not advance Router or Scene state beyond what Router guarantees.
- Router accepted but Scene commit fails: preserve current exact cancellation compensation, complete cancellation acknowledgement/reconciliation as applicable, then release reservation. Do not report the event as committed.
- Adapter exception after Router admission: retain enough exact cancellation state to compensate; reservation release must not erase the cancellation obligation.
- Upstream revocation attempted during a reservation: no partial high-water, receipt, device, seat, fence or downstream mutation; return retryable busy/BACKPRESSURE. Caller retries the same candidate generation after reservation release.
- Stream generation BEGIN race: old-generation route reservation wins → old route completes before next generation can apply; next generation then supersedes it. New-generation BEGIN wins → old reservation returns STALE. No synthetic SeatStateFence is fabricated solely for ordinary END/new-BEGIN generation transition.

### 4.5 Required deterministic race matrix

Inject both orderings (reservation first / revocation first) for ProviderRef, DeviceRef, SeatRef and InputStreamRef generation changes. Also inject reservation capacity exhaustion, owner shutdown, Router BACKPRESSURE, Scene commit failure, cancellation submission/acknowledgement BACKPRESSURE and exception/release paths. Assert exact final state, no untracked Router admission, no partial owner mutation, no token leak, and sibling identity isolation.

## 5. F-04 — Explicit fence reconciliation orchestrator

### 5.1 Responsibility boundary

`SeatInputStateOwner.acknowledge_fences()` correctly validates that the requested generation is within the delivered high-water and ends on an exact emitted fence. It does not know whether `InteractionSceneOwner` and `InputRouter` have completed their work. The Owner must remain a bounded fact ledger, not acquire knowledge of downstream owners.

No production coordinator currently owns this ordering. The test harness's manual calls do not establish a production lifecycle owner.

### 5.2 Design decision: one head-of-line state machine

Introduce a separately owned, bounded input-fence reconciliation coordinator (proposed name: `InputFenceReconciliationCoordinator`) that consumes immutable SeatStateFence facts and is the sole production caller responsible for upstream prefix acknowledgement for this pipeline.

For each exact fence, track the following monotonic states:

1. `DELIVERED`: exact immutable upstream fence read; not yet reconciled.
2. `SCENE_RECONCILED`: `InteractionSceneOwner.apply_upstream_state_fence()` returned APPLIED or exact DUPLICATE.
3. `ROUTER_SUBMITTED`: `InputRouter.cancel_stream_v2()` accepted the exact cancellation (ACCEPTED or exact DUPLICATE).
4. `ROUTER_ACKNOWLEDGED`: `InputRouter.acknowledge_cancellation_v2()` accepted/confirmed the exact cancellation acknowledgement.
5. `UPSTREAM_RECLAIMED`: only after states 2–4 are complete, the coordinator requests the contiguous upstream fence prefix acknowledgement and confirms APPLIED/DUPLICATE.

The coordinator processes fences strictly head-of-line by `fence_generation`. It must not start or acknowledge a later fence while an earlier fence is unresolved. Batching/read-ahead is allowed only if the coordinator retains exact immutable facts and still enforces strict ordered completion. It must never interpret Owner-level acknowledgement acceptance as evidence of downstream completion.

### 5.3 Retry rules

- Scene reconciliation retry: reapply the same exact fence; APPLIED/DUPLICATE are success, identity mismatch/rejection is terminal fail-closed pending operator/owner recovery.
- Router submission BACKPRESSURE: retain the same exact fence and cancellation; retry submission only. Scene replay may return DUPLICATE.
- Router acknowledgement BACKPRESSURE: Router has already accepted cancellation and removed live Router stream/delivery state; retry acknowledgement only. Do not resubmit a changed cancellation or assume the stream remains live.
- Upstream prefix acknowledgement BACKPRESSURE: downstream work is already complete; retry only the upstream acknowledgement. Scene/Router replays are not required, though exact duplicate replay remains safe if a recovery path restarts from persisted state.
- Any mismatch, stale generation, capacity exhaustion or unexpected status leaves the current head fact retained and blocks later-prefix reclamation.

### 5.4 Coordinator ownership and persistence boundary

The coordinator owns bounded orchestration progress, not Seat/Scene/Router truth. SeatInputStateOwner remains the source of upstream fence facts; SceneOwner and Router remain authoritative for their own reconciliation/ack states. Initially this is an in-process bounded software coordinator. Durable crash recovery, cross-process coordination and persistent orchestration journal are explicitly outside A3.3.2 and require a later maturity gate.

Acceptance cases:

- later delivered fence cannot be acknowledged while head fence is unresolved;
- every BACKPRESSURE boundary retries only the failed operation and retains the exact fact;
- Router submission and acknowledgement states are distinguished (submission failure leaves Router stream live; acknowledgement failure means cancellation was already accepted);
- upstream acknowledgement occurs only after Scene reconciliation + Router submission + Router acknowledgement;
- owner acceptance of a later delivered prefix cannot bypass coordinator head-of-line ordering;
- duplicate/restart replay is idempotent and cannot advance state out of order;
- bounded coordinator capacity returns BACKPRESSURE without dropping exact obligations.

## 6. Integrated contract model

The four findings form two coordinated paths:

**Event admission path:** exact SeatRef + owner identity + exact APPLIED receipt + stream validation → state-owner reservation → Scene prepare → Router accept → Scene commit → reservation release.

**Revocation/fence path:** state-owner revocation after conflicting reservations drain → immutable SeatStateFence delivery → Scene reconciliation → Router cancellation submission → Router cancellation acknowledgement → coordinator-authorized upstream contiguous prefix reclamation.

The two paths share the same identity/high-water and reservation semantics. Neither path may bypass the other by relying on a stale read, an unbound receipt, an owner-level acknowledgement alone, or an untracked Router admission.

## 7. Implementation slicing and dependency order

No implementation is authorized by this design record. Proposed isolated slices:

| Order | Slice | Contract/runtime boundary | Required evidence |
|---|---|---|---|
| 1 | F-01 identity-domain separation | Input/2 provenance/receipt and projection contracts; SeatInputStateOwner receipt construction; Adapter/SpatialPointEvidence validation | independent SeatRef/owner generations; cross-owner receipt substitution rejection; legacy Input/1 unchanged |
| 2 | F-02 stream inspection | SeatInputStateOwner typed read-only stream-generation inspection; Adapter pre-admission validation | superseded receipt early rejection; current/ended/unknown/retired/capacity cases |
| 3 | F-03 reservation | SeatInputStateOwner reservation ledger + conflicting mutator checks; Adapter reserve/use/release seam | both race orderings for four identity domains; all failure/exception/retry/capacity paths; no leaks |
| 4 | F-04 orchestration | new bounded coordinator module and explicit public API; no Owner downstream coupling | head-of-line state machine, each BACKPRESSURE stage, exact retry, prefix reclamation |
| 5 | Re-integration | tests only plus already authorized corrected interfaces | rerun all 73 A3.3.1 integration tests, 152 focused composition tests and 488 selected regressions; then separately review A4 readiness |

Each slice requires a static scope/allowlist review and explicit authorization before implementation. Shared-contract changes, runtime changes, tests and docs must be separately enumerated in that slice. A3.3.2 does not authorize any of them.

## 8. Non-goals and maturity limits

- No Input/1 ABI changes.
- No hardware, kernel, driver, device-node, physical display/input or Device Broker work.
- No W6.12 Device Broker or W8 hardware bring-up scope expansion.
- No cross-process, durable journal, persistence or crash-atomic guarantee.
- No claim of production desktop integration or hardware correctness.
- No commit or push.

## 9. A3.3.2 disposition

The source/API review and design baseline for F-01 through F-04 is complete. Key decisions are: separate SeatRef generation from SeatInputStateOwner instance identity; expose typed stream-generation state without exposing mutable ledgers; use bounded owner-issued admission reservations to serialize revocation against Router/Scene admission; and place downstream-before-upstream fence acknowledgement ordering in a dedicated head-of-line coordinator.

**A3.3.2 is DESIGN COMPLETE, IMPLEMENTATION NOT AUTHORIZED.** A3.3.1 remains test-matrix complete but end-to-end interface acceptance blocked until the separately authorized implementation slices pass their acceptance matrices. No runtime, shared-contract or test files were modified in A3.3.2.
