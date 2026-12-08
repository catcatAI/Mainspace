# Short-Gate Software Compositor Transaction Contract

- Status: Normative design; W4.15-A3.12.1 documentation-only closure.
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
| Shell | Exact coordinator object; owner ID/generation; complete current immutable ShellCompositionPolicySnapshot; monotonic policy-state revision; catalog, composition-policy and FocusScope owner/generation/revisions; accepted composition revision and exact selected ShellDisplayComposition/projections. |
| DisplayMapping | Exact provider object; owner ID/generation/provider revision; exact DisplayMappingRef owner/display/generation; mapping revision; descriptor, viewport, safe area and availability. |
| Presentation | Exact supervisor object; snapshot generation; complete SystemShellSurface value; selected application state/frame; fallback/critical-surface facts used by admission. No separate Presentation owner ID/generation exists; do not invent one. |
| Compositor | Exact compositor object; monotonic non-reused candidate token; reservation state; captured LKG sequence/reference and aggregate budget reservation. |

These app/window/frame values describe only the A2.6 compatibility path. They do not establish canonical AppInstanceRef-bound FramePublicationEnvelope identity.

### 3.1 Shell policy freshness gap

Current ShellCompositionSnapshot exposes accepted composition revision and FocusScope, but not current policy. update_policy() can change policy without changing the token A2.6 rechecks. Add a read-only Shell freshness token, captured atomically under the Shell lock, containing Shell owner ID/generation, complete current immutable policy snapshot, monotonic policy_state_revision, accepted composition snapshot reference and composition_revision. A semantic no-op does not advance policy_state_revision. Changed policy values must advance their corresponding source revision (catalog, composition policy or FocusScope); reject changed values reusing a source revision. Policy-state and accepted composition revisions are distinct facts.

### 3.2 Presentation system-message freshness gap

SystemShellSurface is part of Presentation snapshot and consulted by compositor admission. Include its complete immutable value. Changes to visible, message or presentation_mode must advance PresentationSnapshot.generation. Current set_system_message() changes message without incrementing _generation; migration must fix this. No-op need not advance generation. This does not claim the status surface is rasterized.

## 4. Transaction

### Phase 0 — pure validation
Validate scalar inputs not requiring owner state (display ID, positive raster dimensions, finite explicit scene extent). No allocation or state mutation.

### Phase 1 — short Gate: capture and reserve
1. Acquire shared Gate ordinary bounded lane; BUSY/timeout returns BUSY before candidate allocation and preserves LKG.
2. Acquire compositor-local lock. If a candidate exists, return BUSY; no queue.
3. Allocate strictly increasing positive candidate token, never reused during compositor lifetime.
4. Capture prior LKG reference/sequence and reserve one candidate slot plus aggregate budget; old LKG remains charged.
5. Capture immutable WM, Shell freshness, DisplayMapping and Presentation snapshots one owner at a time; build exact vector and immutable candidate inputs; verify exact domain-injected owner identities.
6. Publish reservation (token, vector, prior LKG, budget, RESERVED); release local lock then Gate.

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

No numeric aggregate cap is guessed. A measured platform resource profile is required before implementation acceptance. Account simultaneous peak: prior LKG bytes; candidate RGBA8 output (target pixels × 4); raster working/scratch and temporary buffers; immutable captured metadata and copied command/transform data; reservation metadata; future prepared image/glyph copies/provider leases; pending retirement bytes. Count shared backing once only with exact immutable lifetime proof; otherwise count each allocation. Missing profile, unknown size or cap excess rejects before allocation. Rasterizer per-surface limits are subordinate, not aggregate budgets. Never silently evict old LKG or truncate content.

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
4. Changed policy without source revision advance is rejected; semantic no-op does not advance token.
5. set_system_message() advances Presentation generation on change and invalidates paused candidate.
6. Concurrent compose returns BUSY before raster allocation; no second queue/allocation.
7. Old LKG remains charged/readable during compute; ordinary failures preserve exact LKG reference and output sequence.
8. Successful publish rechecks full vector and advances output sequence exactly once.
9. Late completion cannot clear newer reservation, replace LKG or double-release budget.
10. RasterError and arbitrary exceptions at capture/compute/revalidation/publication each retire exact reservation once.
11. Gate BUSY in phase 1/3 causes no publication or leaked reservation.
12. Aggregate rejection occurs before raster allocation; tests account for old LKG + candidate + scratch + metadata.
13. No owner lock during rasterization; no compositor lock while acquiring Gate.
14. Critical security/recovery transition invalidates unsafe LKG and invokes typed Shell failsafe; absent failsafe reports unavailable without claiming blanking.
15. Six-dimensional review finds no reverse import/callback, duplicate authority/revision, unbounded queue or retained allocation.

Readiness review inspects every mutation entrypoint, early-return/exception path, exact-once cleanup, aggregate profile evidence and A2.6 compatibility tests. No broad pytest or restricted tests/l5.
