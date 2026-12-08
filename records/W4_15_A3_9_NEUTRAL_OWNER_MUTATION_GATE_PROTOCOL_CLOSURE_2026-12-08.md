# W4.15-A3.9 — Neutral OwnerMutationGate Protocol Closure

- Date: 2026-12-08
- Status: ACCEPTED — documentation-only protocol closure
- Scope: close A3.8 mandatory lifecycle revocation vs finite ordinary Gate admission conflict and neutralize import boundary.
- Authorization: user said “是，照計畫繼續”.
- No Runtime/test allowlist is issued.

## 1. Root cause and minimal cut

A3.8 did not find a domain dependency cycle. It found a liveness/safety conflict: ordinary compositor freshness admission can return BUSY, but lifecycle capability revocation must not be dropped.

The smallest cut is one neutral infrastructure Gate with two admission lanes, not a second Gate and not a new lifecycle owner:
- bounded FIFO ordinary lane; finite timeout/capacity; BUSY before mutation is valid;
- mandatory lifecycle lane; priority admission, reserved bounded ticket capacity, no ordinary timeout/capacity rejection; callers beyond ticket reservation wait without allocating more tickets and are never silently dropped;
- one exact shared Gate instance injected by composition root;
- DRAINING blocks ordinary work but still admits mandatory revocation; CLOSED only after every participating owner is quiescent.

Mandatory lane is safety-first. It can wait if a current holder does not progress; no forced unlock/watchdog is claimed. Critical sections must be short. Deep copy, hashing, asset/glyph preparation, composition and rasterization run outside the Gate.

## 2. Neutral import boundary

Canonical module: runtime/owner_mutation.py.

It owns only Gate mechanics/configuration/errors/protocol/decorator, not domain state.

- GraphApplicationSupervisor imports only neutral OwnerMutationGate infrastructure.
- FramePublicationAuthority imports neutral infrastructure and neutral frame contracts.
- compositor owners import the same neutral infrastructure.
- runtime.composition_freshness may remain a compatibility re-export of the exact same objects; it must not wrap/create a second lock or be imported by Graph.
- Composition root injects exact same object; object identity is checked.

This preserves the one-Gate minimal cut and avoids Graph→Compositor import.

## 3. Lifecycle protocol closure

All lifecycle/capability mutations use Gate→Supervisor condition. No two owner-local locks simultaneously.

- start admission: ordinary Gate; STARTING + minted INACTIVE capability.
- factory executes outside Gate/condition.
- factory success/failure: mandatory Gate; atomically publish RUNNING+ACTIVE or FAILED+REVOKED after rechecking _closed and stop_requested.
- stop during STARTING: mandatory Gate sets stop_requested; release before waiting.
- RUNNING→STOPPING: mandatory Gate atomically publishes STOPPING and REVOKED before waiting for in-flight calls or invoking close.
- dispatcher failure: dispatcher outside Gate; mandatory Gate atomically publishes FAILED and REVOKED before exception returns.
- close callback and in-flight waits outside Gate; terminal STOPPED/FAILED event published under mandatory Gate.
- close_all: one mandatory Gate→condition operation closes admission, sets stop_requested for STARTING and revokes all ACTIVE sources/marks RUNNING instances STOPPING before per-instance drain/callbacks.

invoke entry/completion remains condition-only and never tries to acquire Gate while holding condition; this avoids lock inversion. It checks RUNNING and updates in-flight atomically with stop's Gate→condition transition.

## 4. Gate hold boundary correction

A2.6 SoftwareCompositor currently holds its compositor Gate across synchronous rasterization. It remains accepted in its legacy single-window bounded scope, but cannot share the canonical lifecycle Gate while retaining that long critical section.

A later explicitly authorized implementation slice must:
1. capture/reserve immutable inputs under Gate;
2. release Gate for expensive validation/canonicalization/copy/asset preparation/composition/rasterization;
3. reacquire Gate for exact currentness validation and bounded LKG publication;
4. reject stale candidate without mutating old LKG.

A3.9 does not alter A2.6 source or accepted evidence.

## 5. Boundedness and retirement

- Existing GraphApplicationSupervisor cap: max 32 active instances; 256 retained lifecycle records; start admission backpressures at 256.
- Capability and frame high-water retention align to 256 exact lifecycle source records. No independent inconsistent limit and no silent eviction.
- Terminal state alone is not proof that no FramePublicationEnvelope/resource/bundle reference remains.
- Any later retirement requires explicit cross-reference accounting; no LRU/reset/reuse/wrap.
- Owner-wide close_all revocation is one bounded operation over at most 256 retained records, with at most 32 active instances.

## 6. Six-dimensional review

| Dimension | A3.9 result |
|---|---|
| Import | neutral runtime/owner_mutation; no Graph→Compositor |
| Call/control | no callbacks between Supervisor and FrameAuthority; downstream consumers only |
| Data/identity | exact AppInstanceRef + capability identity + immutable envelope |
| Lifecycle | mandatory lane for activation/terminalization/revocation; close_all revokes before drain |
| Resource/lock | one Gate then one owner lock; no waits/callbacks/heavy work under Gate; reference-safe retention |
| Security/authority | host-only capability; exact object identity and ACTIVE state; same-process is not a sandbox |

The domain graph remains acyclic. The resolved issue is a protocol admission/liveness conflict, not a newly invented owner cycle.

## 7. Remaining blockers for A3.10

A3.10 must statically verify:
- exact neutral module/import plan against all consumers;
- whether mandatory ticket reservation and caller admission are concretely bounded;
- all lifecycle transition paths, including start_registered, factory/dispatcher/close failures, concurrent stop and close_all;
- current invoke in-flight admission/completion lock order;
- owner-wide close_all one-shot revocation;
- A2.6 compositor's long Gate hold and required narrow critical-section refactor;
- exact capability handoff and same-process trust boundary;
- 256-record/reference retirement semantics;
- explicit test allowlist for Gate contention, lifecycle races, late frames and rasterization outside Gate.

A3.10 may issue an exact Runtime/test allowlist only if all are implementable without another synchronization authority or callback cycle. Otherwise return to docs design with the minimal blocker.

## 8. W5.0 reference research lane

User requested continued reference to https://github.com/catcatAI/Unified-AI-Project.git, with debugging and selective adaptation rather than direct reuse.

Added records/W5_0_UNIFIED_AI_PROJECT_REFERENCE_REVIEW_2026-12-08.md. The reference repository provides useful patterns for per-request identity propagation, explicit state schema/integrity, per-session writer serialization and evidence/status gates. It also explicitly documents single-user limitations and gaps between session-scoped state and stable per-user PersonalAI identity. W5.0 contract remains Mainspace authority; no reference code is copied or adopted.

## 9. Validation and exclusions

- git diff --check passed.
- Docs-only: no Runtime/test files changed.
- No tests/py_compile/hardware/device/driver/kernel/VM.
- Existing A2.6 uncommitted Runtime/test changes preserved.
- No commit/push/reset/rebase/checkout/clean/history rewrite.

A3.9 closure: ACCEPTED. Next candidate: W4.15-A3.10 static implementation-readiness review, pending separate authorization.
