# Short-Gate Software Compositor Transaction Contract

- Status: Normative design; W4.15-A3.12.3 documentation-only normative correction.
- Scope: Migrate the accepted A2.6 single-window in-process CPU compositor from one long Gate hold to two short Gate sections.
- Authority: MAINSPACE_MASTER_EXECUTION_PLAN.md is the sole global ordering authority. No Runtime/test changes are authorized.

## 1. Root cause and minimal cut

A2.6 holds the shared freshness Gate while capturing four owners, validating/translating commands, allocating/rasterizing pixels and publishing Software Output LKG. This couples owner mutation latency to pixel work. Releasing Gate without a reservation permits concurrent/out-of-order candidates and stale publication.

Minimal cycle core: compositor needs stable owner state through publication; owner mutations need the same Gate to invalidate it; compositor holds Gate during expensive raster work; releasing without a reservation permits overlapping candidates. Minimal cut: **capture + reserve → compute outside Gate → final revalidate + publish**. Gate remains neutral infrastructure. Do not add duplicate owner counters, callbacks, a second Gate or a central semantic coordinator.

## 2. Invariants

1. Exact same Gate object is injected into WindowManager, ShellCompositionCoordinator, DisplayMappingProvider, PresentationSupervisor and compositor root.
2. Capture immutable snapshots under Gate, one owner at a time; never hold two owner-local locks simultaneously.
3. Lock order: Gate → at most one owner-local lock → release. Compositor-local lock is brief bookkeeping only; never hold it while acquiring Gate, reading owners, waiting or rasterizing.
4. No Gate/owner lock during coordinate conversion, command expansion, raster allocation/pixel work, callbacks or backend work.
5. Gate only covers phase 1 capture/reservation and phase 3 final revalidation/publication/retirement bookkeeping.
6. One active candidate per compositor; no queue or implicit replacement.
7. Admit resources before raster allocation. Prior LKG remains charged during candidate computation.
8. Publish only if exact reservation token and every captured owner identity/revision/value remain current.
9. Ordinary failure/stale/cancel/backpressure discards candidate and preserves LKG. Newly active critical security/recovery state follows A3.3 fail-closed invalidation and trusted Shell failsafe; never preserve known-unsafe pixels.
10. No physical display, hardware blanking, backend completion, IPC or multi-display atomicity claim.

## 3. Exact owner revision vector

Capture under Gate; revisions from different owners are never compared numerically.

| Owner | Required identity and freshness evidence |
|---|---|
| WindowManager | Exact object identity; owner ID/generation/state revision; exact selected WindowRef and AppInstanceRef; projection eligibility/lifecycle/visibility/geometry/mapping/source revision. |
| Shell | Exact coordinator object; owner ID/generation; atomic read-only Shell freshness token containing the exact complete immutable current policy value, existing catalog/composition-policy/FocusScope owner-generation-revision tuples, accepted composition revision and exact selected ShellDisplayComposition/projections. Do not add a duplicate policy-state counter. |
| DisplayMapping | Exact provider object; owner ID/generation/provider revision; exact DisplayMappingRef owner/display/generation; mapping revision; descriptor, viewport, safe area and availability. |
| Presentation | Exact supervisor object; snapshot generation; complete SystemShellSurface value; selected application state/frame; fallback/critical-surface facts used by admission. No separate Presentation owner ID/generation exists; do not invent one. |
| Compositor | Exact compositor object; monotonic non-reused candidate token; reservation state; captured LKG sequence/reference and aggregate budget reservation. |

These app/window/frame values describe only the A2.6 compatibility path. They do not establish canonical AppInstanceRef-bound FramePublicationEnvelope identity.

### 3.1 Shell policy freshness gap

Current ShellCompositionSnapshot exposes accepted composition revision and FocusScope, but not the current policy. update_policy() can change policy without changing the token A2.6 rechecks. Add a read-only Shell freshness token captured atomically under the Shell local lock. It contains Shell owner ID/generation, the exact complete immutable current policy value, existing catalog/composition-policy/FocusScope owner-generation-revision tuples, and the accepted composition snapshot reference/revision. Compare the complete policy value as well as all existing source revisions. A semantic no-op changes nothing. A changed policy must advance the existing revision of the source fact it changes; reject a changed value that reuses that source revision. Do not add policy_state_revision: it would duplicate facts already represented by the policy value and existing owner revisions unless later evidence proves a distinct unrepresented mutable fact.

### 3.2 Presentation system-message freshness gap

SystemShellSurface is part of Presentation snapshot and consulted by compositor admission. Include its complete immutable value. Both set_policy() and set_system_message() must advance the existing PresentationSnapshot.generation exactly once when they change an output-relevant SystemShellSurface field or presentation mode. Semantic no-op leaves generation unchanged. No second counter is permitted. This does not claim the status surface is rasterized.

## 4. Transaction

### Phase 0 — pure validation
Validate scalar inputs not requiring owner state (display ID, positive raster dimensions, finite explicit scene extent). No allocation or state mutation.

### Phase 1 — short Gate: capture and reserve
1. Acquire shared Gate ordinary bounded lane; BUSY/timeout returns BUSY before candidate allocation and preserves LKG.
2. Acquire compositor-local lock only long enough to reject an existing candidate, allocate a strictly increasing positive non-reused candidate token, reserve an empty candidate placeholder, reserve the profile-bounded peak for captured metadata/commands, candidate output, raster bytearray plus immutable copy, scratch, the new LKG lease and any requested caller output lease, and capture the current LKG reference/sequence. This admission occurs before Owner snapshot copies or raster allocation. Release the compositor lock.
3. Still under Gate, capture immutable WM, Shell freshness, DisplayMapping and Presentation snapshots one owner at a time. Never hold the compositor lock while reading an Owner. Build the exact owner vector and immutable captured inputs within the already reserved metadata allowance; verify exact domain-injected owner identities. Snapshot access/copying may not exceed the reservation.
4. Reacquire compositor-local lock briefly; verify the exact placeholder token is still active and attach the immutable owner vector, prior LKG reference/sequence and admitted budget, completing the RESERVED record. Release compositor lock, then Gate.
5. Any failure between placeholder reservation and completion retires that exact placeholder once. No partial reservation survives.

No raster allocation in phase 1. Partial failure releases partial reservation exactly once.

### Phase 2 — compute outside Gate/owner locks
Transition exact reservation to COMPUTING under compositor-local lock, then release it. Perform eligibility, transforms, command validation, clipping, raster-limit checks and CPU rasterization from immutable captured values. No owner snapshots/mutators, callbacks, Gate, mutable owner reads or live LKG reads. Enforce reserved budget before every allocation/copy. A second compose returns BUSY before raster allocation.

### Phase 3 — short Gate: revalidate and publish/discard
1. Reacquire same Gate. If BUSY, discard candidate and release reservation.
2. Recapture exact freshness tokens one owner at a time; compare full vector including object identity, Shell policy token, SystemShellSurface and selected frame/projection values.
3. Under compositor-local lock verify exact active token and prior LKG sequence/reference. A stale token cannot clear/replace a newer reservation.
4. If current and within budget, atomically advance output sequence and replace LKG. Retire old LKG charge only after final reference release; transfer candidate accounting to new LKG.
5. Ordinary mismatch marks STALE, discards candidate, preserves current LKG and releases candidate resources.
6. Critical security/recovery transition invalidating old pixels invokes A3.3 typed invalidation/failsafe, not ordinary preservation. Without trusted Shell failsafe, report output unavailable; do not claim physical blanking.
7. Retire exact reservation once; release local lock then Gate. External resource disposal occurs after Gate/owner locks release.

## 5. Candidate lifecycle and aggregate resources

Reservation identity is (SoftwareCompositor object identity, candidate_token). One active candidate, no queue. Token is monotonic/non-reused. Allowed transitions: RESERVED → COMPUTING → READY → PUBLISHED; or RESERVED/COMPUTING/READY → DISCARDED/STALE/FAILED/CANCELLED. Terminal states are immutable. One idempotent retirement operation detaches exact token and releases candidate budget once. Late completion cannot clear another token or mutate LKG. Synchronous first migration need not expose public cancellation; any future cancellation must target exact token and be cooperative/bounded.

No numeric aggregate cap is guessed. A measured, versioned platform compositor resource profile is a hard prerequisite to implementation acceptance and publication. The profile must name platform/configuration identity, measurement method, allocator/ownership boundaries, conservative peak values, limits, concurrency assumptions and evidence record; validate it at composition-root construction and keep it immutable for the compositor lifetime. Account simultaneous peak: current LKG; all externally leased outputs including retired outputs; candidate output; raster bytearray and immutable bytes copy (both coexist during conversion); raster scratch/temporary buffers; captured metadata and copied commands/transforms; reservation/lease metadata; future prepared image/glyph copies and provider leases. Each allocation has one explicit accounting owner and exact release event. Count shared backing once only with enforceable immutable shared-lifetime proof; otherwise count each allocation. Reserve the full conservative peak before each allocation and reject missing/unknown profile fields, unknown size, overflow or cap excess before allocation. Existing RasterLimits (4096 dimensions, 4M pixels, 16 MiB output, 32 MiB working) are per-render ceilings only, not this aggregate profile. A3.12.3 invents no measured values: until a platform profile is produced and reviewed, short-Gate publication is unavailable/fail-closed. Never silently evict old LKG or truncate content.


### 5.1 Output leases and exact retirement

A raw SoftwareOutput or PixelSurface reference is not a lifetime protocol. The current API exposes LKG and result outputs directly, so callers may retain immutable pixel bytes after LKG replacement. Python reference counting, garbage collection timing, or replacing the LKG pointer is not an enforceable release event.

The migrated API must expose an explicit OutputLease handle, not an untracked raw output. The lease identifies one immutable output allocation and its byte charge; it provides read-only access while ACTIVE and an idempotent explicit release operation. The compositor owns exactly one LKG lease. A caller receiving output must receive a separately accounted lease (or a documented borrowed view whose access is strictly scoped and cannot escape the call); it must not receive an untracked owning reference.

On LKG replacement, the compositor releases only its old LKG lease. If external leases remain, the allocation becomes RETIRED and stays charged. It retires only when the final exact lease is explicitly released. Double release is harmless and cannot decrement accounting twice; stale handles cannot release another allocation. Lease creation is admitted against a finite profile-defined outstanding lease count and byte budget before exposing the handle; any caller output lease requested by compose() is included in the phase-1 reservation, so lease exhaustion is known before candidate allocation/publication. Exhaustion returns typed BACKPRESSURE and does not publish a candidate. Shutdown must wait boundedly for leases to drain or report outstanding leases and remain non-CLOSED; it must not silently free memory still exposed to callers.

The accounting owner maintains the allocation registry and total charged bytes under one local lock. It invokes no external callback under that lock. Final release detaches the exact allocation under lock; disposal callbacks run after lock release. Candidate-to-LKG transfer, LKG-to-retired transition and external lease creation are explicit state transitions. Each actual backing allocation is charged once and released exactly once. Readiness review must identify every API returning SoftwareOutput/PixelSurface and convert it to a lease or prove a non-escaping borrowed lifetime.

### 5.2 Critical Shell authority prerequisite

A3.5 found no canonical Shell visual catalog, required critical-surface manifest, typed security/recovery activation authority or trusted Shell failsafe model. Presentation SystemShellSurface metadata and application-keyed SystemFallbackSurface are not substitutes; they cannot prove that no critical surface is active or authorize invalidation/failsafe behavior.

Short-Gate migration is unavailable until trusted Shell-owned typed critical-surface snapshot/manifest and failsafe authority exist, are included in the freshness vector and can be revalidated at final publication. If authority cannot affirm candidate safety for the current critical-surface state, reject publication as OUTPUT_UNAVAILABLE and fail closed. Do not infer critical state from message string, presentation mode, application fallback or missing metadata. Do not claim physical blanking or hardware display control. A2.6 remains unchanged and this clause does not retroactively claim it provides critical-output safety.

## 6. Failure semantics

| Condition | Result | LKG |
|---|---|---|
| Gate BUSY/timeout or active candidate | BUSY | Preserve |
| Invalid input/unsupported command/raster error | REJECTED | Preserve |
| Missing/exceeded aggregate profile | Typed BACKPRESSURE/REJECTED_RESOURCE, frozen at readiness | Preserve |
| Owner revision/value changed | STALE | Preserve |
| Exception at any phase | FAILED after exact cleanup | Preserve unless critical fail-closed |
| Late/stale token | STALE/FAILED | Cannot affect newer token or LKG |
| Critical security/recovery invalidation | CRITICAL_INVALIDATED / OUTPUT_UNAVAILABLE | Invalidate unsafe LKG; trusted failsafe |

Failed paths never advance published output sequence. Candidate token may be consumed once reservation commits; output sequence advances only on successful publication.

## 7. Dependency direction and non-goals

Neutral OwnerMutationGate serializes; WM, Shell, DisplayMapping and Presentation own their state and expose immutable snapshots; SoftwareCompositor consumes snapshots and owns only Software Output LKG. No owner imports compositor or depends on LKG; compositor never calls back into owners. No duplicate owner revision counters. Lock direction is Gate → one owner lock at a time; Gate → compositor lock only for short bookkeeping; no compositor-lock → Gate edge; no locks during raster/callbacks; one candidate and explicit budget.

No CompositionBundle, multi-window/Shell visual catalog, exact FramePublicationEnvelope, asset/glyph, shaped text, system-surface rendering, Accessibility/InteractionScene/Privacy, async backend/fences, DRM/KMS/GPU/physical display, persistence, IPC or crash recovery. A2.6 remains accepted bounded single-window CPU reference until migration is separately authorized and accepted.

## 8. Falsifiable A3.12.2 matrix

1. Blocking rasterizer proves all four owner mutation paths acquire Gate while pixel work is paused.
2. Each WM, Shell composition, DisplayMapping and Presentation mutation during raster invalidates candidate.
3. update_policy() changes policy token and invalidates paused candidate even if accepted composition revision is unchanged.
4. Exact current policy value and existing source revisions are compared atomically; changed policy without its corresponding source revision advance is rejected; semantic no-op changes no revision.
5. set_policy() and set_system_message() each advance existing Presentation generation exactly once for output-relevant changes; no-op changes nothing.
6. Concurrent compose returns BUSY before raster allocation; no second queue/allocation.
7. Old LKG remains charged/readable during compute; ordinary failures preserve exact LKG lease and output sequence. Retired bytes remain charged while any explicit output lease exists; double/stale release cannot corrupt accounting.
8. Successful publish rechecks full vector and advances output sequence exactly once.
9. Late completion cannot clear newer reservation, replace LKG or double-release budget.
10. RasterError and arbitrary exceptions at capture/compute/revalidation/publication each retire exact reservation once.
11. Gate BUSY in phase 1/3 causes no publication or leaked reservation.
12. Aggregate rejection occurs before raster allocation; tests account for old LKG + externally leased retired outputs + candidate + raster bytearray and immutable copy + scratch + metadata. Missing/unmeasured profile blocks publication.
13. Output lease count/byte exhaustion backpressures before publication; exact final release retires allocation once; shutdown cannot claim CLOSED with outstanding leases.
14. Missing/untrusted critical-surface authority or failsafe returns OUTPUT_UNAVAILABLE; no message/mode/fallback heuristic or physical blanking claim.
15. No owner lock during rasterization; no compositor lock while acquiring Gate.
16. Critical security/recovery transition invalidates unsafe LKG and invokes typed Shell failsafe; absent authority/failsafe reports unavailable without claiming blanking.
17. Six-dimensional review finds no reverse import/callback, duplicate authority/revision, unbounded queue or retained allocation.

Readiness review inspects every mutation entrypoint, early-return/exception path, exact-once cleanup, aggregate profile evidence and A2.6 compatibility tests. No broad pytest or restricted tests/l5.
