# Neutral AppInstance Frame-Source Capability & Gate Lifecycle Protocol

**Work package:** W4.15-A3.12.19  
**Status:** ACCEPTED — documentation-only schema and cross-contract reconciliation; Runtime implementation NOT READY  
**Date:** 2026-12-08

## 1. Purpose and authority

Freeze the neutral capability identity/state/revision schema, mandatory Gate protocol, lifecycle transitions and exact FramePublicationAuthority consumer oracle before Runtime implementation.

Ownership remains one-way:
- GraphApplicationSupervisor solely owns AppInstanceRef lifecycle and capability mint/activation/revocation.
- FramePublicationAuthority solely owns per-source frame_source_revision, frame_id, immutable FramePublicationEnvelope and publication currentness.
- OwnerMutationGate owns synchronization/admission only.
- The composition root injects the exact same Gate object into Graph and FramePublicationAuthority. Neither authority creates a private Gate or calls the other.

The capability is a trusted in-process authority handle, not a sandbox against hostile Python code. It is delivered only to trusted host-side publication wiring, never app payloads or dispatchers.

## 2. Canonical identity and capability schema

The source key is (supervisor_owner_id, supervisor_owner_generation, exact AppInstanceRef). AppInstanceRef.owner_id must equal supervisor_owner_id. Supervisor generation is separate because the existing AppInstanceRef schema does not contain it. Replacement domains use a new owner generation.

application_id, application_version, scene_id, SceneGraph.generation, dictionary keys and lifecycle event cursors are descriptive/local metadata, never identity substitutes.

Neutral conceptual handle: AppInstanceFrameSource.

Immutable identity fields:
- contract_version = app-instance-frame-source/1;
- exact canonical AppInstanceRef;
- supervisor_owner_id and positive supervisor_owner_generation;
- opaque host-generated capability_id with at least 128 bits of uniqueness; app payload cannot choose it.

Controlled state fields, writable only by GraphApplicationSupervisor while holding the exact shared Gate:
- state: INACTIVE | ACTIVE | REVOKED;
- lifecycle_revision: positive uint64 revision of the lifecycle event that most recently established this capability state;
- accepting_frames: derived only; true iff state is ACTIVE.

The handle identity never changes. State is exposed through an immutable read-only snapshot while the caller holds the shared Gate. No per-capability lock. Graph is the only writer; FramePublicationAuthority is a reader under Gate.

Capability object identity is authoritative. FramePublicationAuthority binds the first accepted publication to the exact handle object identity; all later publications/currentness checks require that same object. Equal copied fields, a reconstructed AppInstanceRef or capability_id string alone grants no authority.

### Canonical AppInstanceRef retention

One AppInstanceRef object is created for one instance generation and retained by its Graph lifecycle record. The same exact immutable object is used by lifecycle events/snapshots, capability and FramePublicationAuthority source binding. Graph must not reconstruct a fresh AppInstanceRef on every event.

This is an implementation invariant, not current behavior: runtime/graph/application_supervisor.py currently reconstructs AppInstanceRef in _publish_lifecycle_locked() and lifecycle_snapshot(). The next source-readiness gate must address this explicitly.

## 3. Capability state machine

| Graph lifecycle state/event | Capability | Publication |
|---|---|---|
| START reservation / STARTING | INACTIVE | Reject |
| Factory/plan validation outside Gate | INACTIVE | Reject |
| Successful RUNNING finalization | ACTIVE | Accept |
| Factory failure / FAILED | REVOKED | Reject |
| STOP requested during STARTING | INACTIVE until terminal resolution, then REVOKED | Reject |
| RUNNING → STOPPING | REVOKED in same Gate transition | Reject immediately |
| Dispatcher failure → FAILED | REVOKED before Gate release | Reject |
| STOPPED / terminal FAILED | REVOKED | Reject |
| close_all barrier | All ACTIVE revoked before Gate release; STARTING remains non-accepting | Reject |
| Owner-generation replacement | Old handles remain REVOKED forever | Reject |

REVOKED is terminal. Restart creates a new AppInstanceRef generation and capability.

### Resolve mint-versus-activation wording

Normative interpretation:
1. Graph reserves/creates the opaque capability handle in INACTIVE state in the same ordinary-Gate/Condition phase that publishes STARTING.
2. Only the mandatory-Gate finalization that successfully publishes RUNNING activates that same handle, with lifecycle_revision equal to the RUNNING event revision.
3. Failed/cancelled start becomes REVOKED without ever becoming ACTIVE.
4. STOPPING/FAILED/close_all revokes the exact handle in the same Gate-protected owner transition, before waits or external close callbacks.

Thus, “capability exists” does not mean “frame source is authorized”. “Mint after RUNNING” means activation/acceptance after RUNNING, not allocating a second handle. No FramePublicationAuthority callback occurs inside Graph's Condition.

## 4. Lifecycle and revision rules

- Graph lifecycle source_revision is the monotonic ordering source for lifecycle events and capability state transitions; positive uint64, strictly increasing, never reused/wrapped.
- A capability state change records the exact lifecycle event revision that committed it.
- Unrelated lifecycle events may advance the supervisor-wide revision without changing this capability's lifecycle_revision.
- Exhaustion fails closed; recovery requires a new supervisor owner generation after old-domain drain.
- ACTIVE is valid only while the exact lifecycle record is RUNNING.
- Graph operation tokens fence asynchronous START/INVOKE/STOP/close finalizers. They are not capabilities and are not passed to FramePublicationAuthority.
- Lifecycle event cursors are projections, not final publication-currentness oracles.

## 5. Neutral OwnerMutationGate protocol v2

The structural protocol consumed by Graph and FramePublicationAuthority declares all required operations:

    hold() -> ContextManager[OwnerMutationGateProtocol]
    mandatory(intent: Hashable) -> ContextManager[bool]
    deadline_exceeded() -> bool

Semantics:
- hold() enters finite FIFO ordinary admission and may fail typed BUSY before mutation.
- mandatory(intent) enters the priority mandatory lane. Yielded True means this caller owns the coalesced intent and executes; False means duplicate and must not repeat mutation.
- Stable per-instance key: ("graph-instance", supervisor_owner_id, supervisor_owner_generation, instance_id, instance_generation).
- Owner-wide key: ("graph-close-all", supervisor_owner_id, supervisor_owner_generation).
- deadline_exceeded() is valid only for the current Gate holder; cooperative, never forced release.
- Caller-facing Protocol v2 signatures are exactly hold() -> ContextManager[OwnerMutationGateProtocol], mandatory(intent: Hashable) -> ContextManager[bool], and deadline_exceeded() -> bool. Concrete generator implementations may retain Iterator annotations under @contextmanager.
- Protocol exposes no concrete Gate internals, private locks, direct acquire/release, close/drain operations or compositor modules.
- No nested Gate acquisition; no public Gate-taking method called while Gate is held.
- mandatory() counts its full context body, including duplicate False receipt inspection. close() can commit CLOSED only when its Condition-protected holder/queue/intent and mandatory admission/context counts are all quiescent; otherwise it fails immediately and remains DRAINING.

Capacity remains max 32 active AppInstanceRefs plus one close_all barrier = 33 outstanding distinct mandatory intents. Duplicate per-instance transitions coalesce. Never allocate one intent per invoke/callback.

## 6. Exact lifecycle phases

| Operation | Gate | Owner-local phase | Capability effect |
|---|---|---|---|
| START reserve | ordinary | Graph Condition: allocate generation, canonical AppInstanceRef, operation token, STARTING record | Create INACTIVE |
| Factory/plan validation | none | External callback only | No change |
| START finalize success | mandatory per-instance | Graph Condition: revalidate token/generation/stop flags; publish RUNNING | INACTIVE → ACTIVE |
| START failure/cancel | mandatory per-instance | Graph Condition: exact token; publish terminal transition | INACTIVE → REVOKED |
| INVOKE admission | ordinary | Graph Condition: require RUNNING, increment inflight, capture runtime/dispatcher | No change |
| Dispatcher execution | none | External callback only | No change |
| INVOKE completion/failure | mandatory per-instance | Graph Condition: decrement once; publish FAILED if applicable | Failure revokes before Gate release |
| STOP request | mandatory per-instance | Graph Condition: publish STOPPING | ACTIVE → REVOKED |
| Wait/close callback | none | Wait/callback outside Gate and owner lock | Remains REVOKED |
| Terminal finalize | mandatory per-instance | Graph Condition: exact token; publish terminal state once | Remains REVOKED |
| close_all barrier | mandatory owner-wide | Graph Condition: close admission, mark STARTING stop_requested, mark RUNNING STOPPING, revoke all ACTIVE | All revoked before Gate release |
| Per-instance drain | mandatory per-instance | Wait/callback outside Gate; exact terminal finalize | Remains REVOKED |

Lock order is Gate → Graph Condition or Gate → FramePublicationAuthority local lock, one owner-local lock at a time. Never hold Graph Condition while waiting for Gate. Never hold Gate across factory, dispatcher, close, condition/inflight waits, provider callbacks, SceneFrame canonicalization/fingerprinting, asset/glyph work, shaping, rasterization or backend I/O.

close_all must publish its owner-wide barrier, release Gate, then drain instances through per-instance mandatory intents. It must not call a Gate-taking public stop() while holding the barrier.

## 7. FramePublicationAuthority consumer contract

Inputs: exact capability handle, immutable SceneFrame, trusted neutral FrameCoordinateSpaceSnapshot and bounded trusted producer provenance. It never imports/calls Graph and receives no callback querying Graph.

Publication:
1. Outside Gate, validate/deep-copy bounded SceneFrame and coordinate-space snapshot; canonicalize and fingerprint.
2. Acquire exact shared Gate.
3. Require exact handle identity, exact supervisor generation/AppInstanceRef, ACTIVE state and positive lifecycle_revision.
4. Under only its own local lock, bind/verify exact handle object and allocate next positive uint64 frame_source_revision for that exact AppInstanceRef.
5. Atomically commit immutable envelope and matching high-water. Failed validation/deadline consumes no revision.
6. Release local lock and Gate; no Graph/provider callback.

Envelope records exact AppInstanceRef, capability identity binding, lifecycle_revision, frame_source_revision, opaque frame_id, immutable SceneFrame, coordinate-space identity/snapshot, explicit finite extent, producer provenance and versioned SHA-256 fingerprint.

Currentness under the same Gate requires:
- same exact capability handle remains ACTIVE;
- owner generation and AppInstanceRef still match;
- capability lifecycle_revision equals envelope's recorded lifecycle_revision;
- envelope frame_source_revision is latest committed for that source;
- envelope is not revoked/superseded.

STOPPING/FAILED changes capability state/revision under Gate; pending frames then fail currentness. New publication advances frame high-water and makes older envelope non-current. Event cursor alone is insufficient.

Consumer final promotion remains Gate → FrameAuthority local validation (release) → consumer local lock → bounded commit. No simultaneous owner-local locks; consumer never holds its local lock while acquiring Gate.

## 8. Boundedness and failure

- Reuse Graph's existing 256 retained lifecycle-record bound for capability/source/high-water identities; no contradictory independent cap.
- Retain one capability with its lifecycle record while any lifecycle/frame/resource/bundle/output lease can identify it.
- Current Graph source does not retire terminal records; terminal state alone does not prove references are gone.
- Capacity exhaustion backpressures new START before publishing a new instance/capability. No silent eviction, reset or identity reuse.
- Unknown handle, owner-generation mismatch, non-ACTIVE state, stale lifecycle revision, malformed frame, missing coordinate authority or revision exhaustion fail closed.
- No durable sequence recovery, IPC identity, cross-process authority, sandbox or crash recovery is claimed.

## 9. Six-dimensional dependency audit

| Dimension | Required rule |
|---|---|
| Import/module | Graph and FrameAuthority import neutral contracts only; neither imports the other's implementation |
| Call/control | No Graph→FrameAuthority or FrameAuthority→Graph callback |
| Data/identity/revision | Graph owns AppInstanceRef/capability lifecycle revision; FrameAuthority owns frame revision/id/envelope |
| Lifecycle | Graph alone activates/revokes; FrameAuthority only reads under Gate |
| Resource/lease/lock | Gate → one owner lock; callbacks/waits/expensive work outside Gate; retention follows lifecycle record |
| Security/authority | Host-only opaque handle; app payload cannot mint/copy/choose/reactivate it |

The Gate is infrastructure, not domain authority; it cannot repair a cyclic ownership graph.

## 10. Cross-contract reconciliation and blockers

- FRAME_PUBLICATION_AUTHORITY_CONTRACT: reserve inactive identity at STARTING; activate at RUNNING; revoke at STOPPING/FAILED/close_all.
- GRAPH_APPLICATION_LIFECYCLE_GATE_PHASE_CONTRACT: “mint after RUNNING” means activate/authorize after RUNNING, not allocate a second handle.

Current blockers:
1. No AppInstanceFrameSource Runtime type/state owner.
2. Graph has no Gate injection, operation-token phases or capability state.
3. Graph reconstructs AppInstanceRef rather than retaining one canonical object per instance generation.
4. No FramePublicationAuthority or per-AppInstance frame_source_revision owner.
5. No production composition root / exact shared Gate injection.

The neutral Gate Protocol v2 declaration and mandatory close-quiescence accounting are implemented in W4.15-A3.12.41. Graph/Frame capability and lifecycle integration remain separate, unauthorized work items.

## 11. Explicit exclusions

No Graph Gate injection, capability implementation, FramePublicationAuthority, host adapter, Shell/InteractionScene, Presentation/Asset/Glyph migration, E0, persistence, IPC, VM, kernel, device, driver, firmware, display, GPU, audio or hardware work. The neutral Gate Protocol v2 implementation is tracked separately under A3.12.41.
