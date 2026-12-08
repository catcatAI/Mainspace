# Neutral Owner Mutation Gate Protocol

- Contract version: owner-mutation-gate/2
- Status: W4.15-A3.11 — ACCEPTED standalone neutral infrastructure implementation; A3.12.19 freezes protocol v2 shape; Graph/Frame/Compositor integration remains unauthorized
- Global ordering authority: plans/MAINSPACE_MASTER_EXECUTION_PLAN.md

## 1. Purpose and ownership

The Gate is synchronization infrastructure, not a domain owner. It owns only admission, serialization, waiter state and shutdown state. It does not own AppInstanceRef, lifecycle state, frame revisions, presentation state, visual surfaces, assets, glyphs or output buffers.

Canonical owners remain:
- GraphApplicationSupervisor: AppInstanceRef and lifecycle/capability activation/revocation.
- FramePublicationAuthority: frame_source_revision, frame_id, immutable FramePublicationEnvelope and per-source high-water.
- Presentation/assets/Shell/compositor: their respective projections and resources.

The Gate prevents lifecycle transitions and frame publication/currentness commits from passing each other. It does not unify independent owner revisions or create distributed atomic commit.

## 2. Neutral module and compatibility

Canonical infrastructure module: runtime/owner_mutation.py. It contains OwnerMutationGate, the structural OwnerMutationGateProtocol, immutable configuration, typed errors, ordinary/mandatory acquisition context managers and an optional decorator. The configuration retains the historical acquisition_timeout_seconds / max_waiters names as compatibility spellings for ordinary_timeout_seconds / ordinary_waiter_capacity; mandatory_intent_capacity defaults to the protocol-derived 33.

GraphApplicationSupervisor and compositor owners import only this neutral module. They must not import runtime.composition_freshness, runtime.compositor_domain, runtime.software_compositor or Presentation/Scene implementations.

For compatibility, runtime.composition_freshness re-exports the exact same class/config/error objects under historical names (CompositionFreshnessGate = OwnerMutationGate). It does not wrap/subclass the implementation or create another lock. The legacy freshness_serialized decorator is an alias of owner_mutation_serialized. The composition root injects the exact same object into all participating owners. CompositorDomain validates object identity, not value equality.

## 2.1 Structural consumer protocol (v2)

GraphApplicationSupervisor and FramePublicationAuthority require the neutral structural protocol to declare all three operations already implemented by the concrete Gate:
- hold() — ordinary FIFO admission context manager;
- mandatory(intent) — priority, bounded, duplicate-coalescing lifecycle context manager yielding execute: bool;
- deadline_exceeded() — cooperative deadline query for the current holder.

The caller-facing Protocol signatures are hold() -> ContextManager[OwnerMutationGateProtocol], mandatory(intent: Hashable) -> ContextManager[bool], and deadline_exceeded() -> bool. Concrete @contextmanager generator implementations may retain Iterator annotations. The protocol exposes no concrete Gate internals, private locks, direct acquire/release, close/drain operations or compositor modules.

## 3. Gate state and acquisition lanes

The Gate has three monotonic states:

1. OPEN — ordinary and mandatory acquisitions accepted.
2. DRAINING — ordinary acquisitions rejected before mutation; mandatory lifecycle revocation remains accepted.
3. CLOSED — no acquisition accepted. CLOSED is legal only after the composition root has quiesced every participating writer and every active frame source has been revoked.

The Gate is non-reentrant. The only lock order is OwnerMutationGate → exactly one owner-local lock. No code may hold two owner-local locks simultaneously. A caller must never wait for the Gate while holding an owner-local lock.

### 3.1 Ordinary lane

- FIFO ordering.
- Explicit finite waiter capacity and finite acquisition timeout from the platform profile.
- Capacity exhaustion or timeout raises typed BUSY before owner mutation.
- BUSY is valid for optional composition capture, policy changes or start admission that has not published an instance.
- No caller may mutate first and then report BUSY. Implemented through acquire()/hold(); hold releases on normal return and exception.

### 3.2 Mandatory lifecycle lane

Lifecycle activation/terminalization and source revocation cannot be dropped because the ordinary lane is full or timed out.

- Mandatory acquisition has priority over ordinary waiters once the current holder releases.
- It does not use the ordinary timeout and never returns BUSY due to ordinary waiter capacity.
- Mandatory admission uses a separately reserved, explicitly configured bounded ticket capacity. Capacity must cover every simultaneously active application source plus the owner-wide close_all request; GraphApplicationSupervisor already caps active instances at 32.
- Repeated callers beyond reserved ticket capacity wait for admission without allocating additional Gate tickets; they are not rejected or silently discarded. Implemented through acquire_mandatory(intent), which allocates only after capacity is available.
- Mandatory transitions recheck owner state under the owner-local lock and are idempotent. Duplicate stop/failure/close requests do not create duplicate revocations or lifecycle revisions. Gate-level duplicate intent keys coalesce while outstanding: one caller receives execute=True; duplicates wait and receive execute=False.
- The current holder is never force-released. Hold deadline is cooperative, not a watchdog.
- If a holder fails to progress, mandatory callers remain pending and the system reports shutdown/revocation pending. It must not report successful stop, close_all or frame-source revocation before commit.
- The concrete Gate tracks two Condition-guarded internal lifetimes: mandatory_admissions counts every accepted low-level admission attempt through its ticket/duplicate/rejection linearization; mandatory_contexts counts each public mandatory() scope through completion of its yielded body, including execute=False receipt inspection. They are not public telemetry or Graph receipt storage.
- Duplicate joiners and capacity waiters remain admission-counted while parked. A unique admission is not uncounted until its ticket is represented in the queue or holder. The public context count remains active after a duplicate outcome until the caller exits the context.
- A True context releases its exact holder before decrementing its context count; a False context never releases the leader's ticket. Every exception path balances its own counts exactly once.

This is safety over availability. The design keeps critical sections short (§5); it does not claim a hard wall-clock upper bound under arbitrary thread starvation or process failure.

### 3.3 Shutdown

- begin_draining() changes OPEN→DRAINING and rejects new ordinary work.
- Mandatory lifecycle work remains admissible while DRAINING.
- The composition root calls close() only after all participating owners have stopped admitting work, GraphApplicationSupervisor has revoked every active capability, and no mandatory transition remains queued or held. begin_draining() implements OPEN→DRAINING. close() atomically checks the holder, ordinary/mandatory queues, intent map, mandatory admission-attempt count and mandatory context-scope count under the same Condition. It commits DRAINING→CLOSED only when all are empty/zero; otherwise it raises immediately and leaves DRAINING so the root can retry after owner quiescence.
- CLOSED is terminal. Reopening requires a new owner domain and new owner generations; never reset the old Gate in place.

## 4. Lifecycle capability protocol

GraphApplicationSupervisor mints one opaque host-side AppInstanceFrameSource capability for each exact AppInstanceRef when its STARTING record is admitted.

Capability states:
- INACTIVE: minted but cannot publish.
- ACTIVE: exact lifecycle record is RUNNING.
- REVOKED: terminal/non-accepting; irreversible for that capability.

The capability is an authority handle, not a security sandbox against hostile Python code in the same process. It is delivered only to trusted host-side publication wiring, never application payload or dispatcher arguments.

The capability object is bound by object identity on first accepted frame publication. Matching fields or a newly constructed equivalent object do not confer authority.

Capability state is read/written only while holding the exact shared OwnerMutationGate. It needs no second per-capability lock. Supervisor is the sole writer. FramePublicationAuthority reads capability state under the Gate, then takes only its own local lock to validate/update its high-water. It never calls Supervisor.

## 5. Exact lifecycle transition and lock table

Every lifecycle/capability mutation uses Gate→Supervisor condition. Factory, dispatcher, close callbacks and condition waits execute outside the Gate and outside owner locks.

| Entry/path | Gate lane and owner-local work | Capability result |
|---|---|---|
| start admission | ordinary lane → condition; validate capacity, create STARTING record and mint capability | INACTIVE |
| factory execution/validation | no Gate, no owner lock | INACTIVE |
| factory success | mandatory lane → condition; recheck _closed and stop_requested; publish RUNNING only if neither is set | ACTIVE iff RUNNING |
| factory failure | mandatory lane → condition; publish FAILED | REVOKED |
| stop during STARTING | mandatory lane → condition; set stop_requested; release Gate before waiting for factory | INACTIVE |
| RUNNING→STOPPING | mandatory lane → condition; publish STOPPING and revoke in same critical section | REVOKED before wait/close |
| dispatcher failure | dispatcher outside Gate; on exception mandatory lane → condition; if still RUNNING publish FAILED and revoke | REVOKED before failure returns |
| invoke admission/completion | condition only; atomically check RUNNING/increment or decrement in-flight; dispatcher and close callback outside locks | cannot activate; STOPPING/FAILED blocks new invoke |
| close callback result | callback outside Gate; mandatory lane → condition; publish STOPPED or FAILED | remains REVOKED |
| close_all admission | one mandatory lane → condition; set _closed, set stop_requested for STARTING, revoke all ACTIVE capabilities and mark RUNNING instances STOPPING in one owner-wide transition | all revoked before drain |
| per-instance drain | release Gate; wait for in-flight and close callback outside Gate; publish terminal state through mandatory lane | remains REVOKED |
| owner generation replacement | old Supervisor/domain drained and all capabilities revoked before new owner generation is wired | old capabilities permanently invalid |

No Gate may be held across:
- factory, dispatcher, application.close or external callbacks;
- condition waits, in-flight waits, thread joins or I/O;
- SceneFrame validation/canonicalization, deep copy, content fingerprinting or hashing;
- asset/glyph preparation, font shaping or provider calls;
- composition, rasterization, output conversion or backend work.

Future close_all implementation must close admission and revoke all active capabilities in one mandatory Gate→condition critical section, before per-instance drain/callback work.

## 6. Frame publication/currentness

- Candidate SceneFrame and neutral FrameCoordinateSpaceSnapshot are validated, copied, bounded and fingerprinted before Gate acquisition.
- FramePublicationAuthority acquires the shared Gate, validates exact capability object identity and ACTIVE state, takes its own local lock, allocates the next positive uint64 frame_source_revision, and atomically publishes immutable envelope/high-water.
- Currentness validation uses the same Gate and exact capability. A consumer never holds its own owner-local lock while acquiring the Gate.
- Expensive composition/rasterization runs against immutable captured inputs outside the Gate. Acquire the Gate only for final capability/bundle freshness validation and bounded LKG pointer publication.
- If any required owner revision changed, reject the candidate and preserve/replace LKG according to critical-surface policy.
- No callback or downstream owner call is made while the Gate is held.

A2.6 integration caveat: accepted legacy SoftwareCompositor currently holds CompositionFreshnessGate across synchronous capture-to-raster. It must not share the canonical lifecycle OwnerMutationGate while retaining that long hold. A later explicitly authorized implementation slice must narrow Gate critical sections to capture/reservation and final revalidation/publication, moving rasterization outside. A3.9 does not change accepted A2.6 implementation.

## 7. Boundedness and retirement

- GraphApplicationSupervisor retains at most 256 lifecycle records and admits at most 32 active instances. This existing record capacity is the authority bound for capabilities and per-source high-water references; do not introduce a conflicting independent limit.
- One capability is retained with its exact lifecycle record. It is not evicted while the record or any frame/resource/bundle reference can still identify it.
- FramePublicationAuthority high-water state is bounded by the same retained source set. New sources are backpressured before exceeding the shared profile.
- Current Supervisor does not evict retained terminal records; terminal state alone is not proof all references are retired.
- Future retirement requires explicit reference accounting across FramePublicationEnvelope, prepared resources, CompositionBundle and output retirement. No silent LRU, revision reset, counter reuse or wrap.
- frame_source_revision starts at 1, strictly increases per exact AppInstanceRef and never wraps. Exhaustion requires a new AppInstanceRef.

## 8. Six-dimensional acyclic dependency graph

~~~text
Neutral OwnerMutationGate (infrastructure)
        ↑ injected by composition root
        ├─────────────────────┐
        │                     │
GraphApplicationSupervisor   FramePublicationAuthority
  owns AppInstanceRef          owns frame revisions/envelopes
  lifecycle + capability       consumes exact capability
        │                     │
        └── immutable FramePublicationEnvelope ──→
             Presentation / Asset-Glyph / Shell / Compositor
~~~

- Import: Graph and compositor owners import neutral infrastructure; no Graph→Compositor import.
- Call/control: Supervisor never calls FramePublicationAuthority; FramePublicationAuthority never calls Supervisor; consumers never call upstream owners to reconstruct identity.
- Data: AppInstanceRef/capability flows downstream; immutable envelope flows downstream; no consumer-created replacement identity.
- Lifecycle: Supervisor alone activates/revokes capability; revocation and RUNNING/STOPPING/FAILED publication are one serialized owner transition.
- Resource/lock: Gate→one owner-local lock; no callbacks/waits/heavy work under Gate; frame/resource retirement follows exact references.
- Security/authority: capability delivered only to trusted host wiring; authorization is exact object + ACTIVE state + provenance, not application_id or display name.

No dependency cycle is moved into a callback, hidden registry, second counter, per-consumer revocation flag or reverse lookup.

## 9. Required future falsifiable tests

A future implementation readiness review must require explicit tests for:
1. ordinary lane timeout/capacity returns BUSY before mutation;
2. mandatory lifecycle lane succeeds under ordinary waiter-cap exhaustion and does not return BUSY;
3. mandatory admission is bounded and overflow callers wait without ticket allocation or dropped transitions;
4. DRAINING rejects ordinary work but accepts mandatory revocation; CLOSED rejects all only after full quiescence;
5. holder exceptions release Gate; reentrancy and wrong-thread release are rejected;
6. factory/dispatcher/close callbacks and in-flight waits are observed outside Gate ownership;
7. every transition in §5 activates/revokes exactly once and lifecycle event revisions remain contiguous;
8. concurrent factory-success/stop/close_all and dispatcher-failure/stop races never publish ACTIVE after STOPPING/FAILED;
9. close_all revokes all active sources before the first wait or close callback;
10. two AppInstanceRefs with the same application_id remain distinct;
11. exact capability object identity rejects equal-field impostors;
12. old owner generation and late frame submissions are rejected;
13. capacity 256 backpressures without evicting live references; frame revisions never reset/reuse;
14. expensive rasterization occurs outside Gate, while final LKG promotion is serialized;
15. six-dimensional import/call/data/lifecycle/resource/security graph remains acyclic.

A3.11 selected tests: tests/test_owner_mutation.py, tests/test_composition_freshness.py, tests/test_compositor_domain.py and tests/test_software_compositor.py. No broad pytest and no tests/l5.

## 10. Explicit exclusions

No Runtime/test implementation, no AppInstanceRef changes, no FramePublicationAuthority implementation, no Shell visual catalog, no asset/glyph integration, no multi-window composition, no physical display/GPU/DRM/KMS/driver/kernel/VM/device, no IPC/persistence/crash recovery. This contract defines an in-process synchronization boundary only.


## 11. A3.11 implementation boundary

Implemented standalone in-process primitive: runtime/owner_mutation.py. The historical runtime.composition_freshness names are exact object re-exports, not a second Gate. No GraphApplicationSupervisor, FramePublicationAuthority, Presentation, Shell, Asset/Glyph or SoftwareCompositor owner was wired to the canonical Gate in A3.11. A2.6 remains unchanged in behavior and still holds its legacy Gate through rasterization; it must not be injected with the canonical lifecycle Gate until the separately reviewed critical-section migration is complete.
