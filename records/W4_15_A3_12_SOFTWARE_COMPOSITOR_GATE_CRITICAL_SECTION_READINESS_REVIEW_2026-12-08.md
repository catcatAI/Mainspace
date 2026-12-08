# W4.15-A3.12 — SoftwareCompositor Gate Critical-Section Migration Readiness Static Review

- Date: 2026-12-08
- Status: ACCEPTED static review; **implementation readiness NOT READY**
- Scope: source-based static inspection only. No Runtime/test implementation.
- Authorization: user continued the sole NEXT candidate A3.12 from the Master Execution Plan.
- Reference use:
  - **R-GOV-001 — required and read:** docs/DEPENDENCY_CYCLE_MINIMAL_CUT_POLICY.md; applied six-dimensional dependency review, root-cause/minimal-cut analysis, lock ordering, callback/resource bounds and test boundary.
  - **R-UX-002 / R-UX-005 / R-UX-006 — not newly required in this slice:** this task is an internal Gate transaction boundary, not Shell visual authority, hit-testing or semantic/accessibility projection. Their prior A3.5/A3.3 contracts remain upstream constraints and must be revisited when the corresponding owner joins a multi-surface bundle.
  - **R-APP-001 — not required for this slice:** lifecycle capacity and capability ownership were checked in A3.11; A3.12 does not change Graph lifecycle.
  - Mainspace contracts inspected: docs/COMPOSITOR_INTEGRATION_CONTRACT.md, docs/COMPOSITOR_CROSS_DOMAIN_BINDING_CONTRACT.md, docs/OWNER_MUTATION_GATE_PROTOCOL.md, A2.6/A3.11 acceptance records.
- Source inspected: runtime/software_compositor.py, runtime/compositor_domain.py, runtime/owner_mutation.py, runtime/composition_freshness.py, runtime/window_manager.py, runtime/shell_composition.py, runtime/display_mapping.py, runtime/presentation_supervisor.py, runtime/rasterizer.py, tests/test_software_compositor.py.

## 1. Decision

A2.6 is a valid bounded single-window CPU reference, but it is **not ready to share the canonical lifecycle Gate**. The immediate root cause is that SoftwareCompositor.compose() uses one Gate hold for both owner snapshot capture and the entire candidate construction/rasterization/LKG publication. Simply deleting the outer hold or taking snapshots independently would permit stale candidates to overwrite current output.

No Runtime/test allowlist is issued by this static review.

## 2. Current source facts

1. SoftwareCompositor.compose() acquires domain.gate.hold() before reading WindowManager, Shell, DisplayMapping and Presentation snapshots.
2. The same hold continues through Shell/display/projection selection and validation; exact mapping and geometry checks; per-command validation and coordinate transformation; SoftwareRasterizer.render() (pixel buffer allocation, sorting and pixel operations); deadline check, sequence allocation and LKG pointer replacement.
3. SoftwareRasterizer has bounded local limits: max width/height 4096, max pixels 4 Mi, max output bytes 16 MiB, max working bytes 32 MiB, max commands 4096 and max pixel operations 16 Mi. The compositor's presentation source is additionally capped at 2048 commands.
4. The rasterizer's local working-memory cap does not account for the retained prior LKG, simultaneous candidate output, other immutable snapshots or future prepared resources. At maximum dimensions, old LKG and candidate working/output allocations coexist. This is not a platform-wide aggregate resource admission contract.
5. Owner mutators for WindowManager, ShellCompositionCoordinator, DisplayMappingProvider and PresentationSupervisor acquire the same Gate before their respective local locks. Their snapshots are immutable values captured under one local lock at a time.
6. WindowManager exposes a monotonic WindowManagerState.revision; DisplayMapping exposes provider state revision and per-mapping owner generation/revision; Presentation exposes PresentationSnapshot.generation.
7. Shell exposes ShellCompositionSnapshot.composition_revision, but update_policy() mutates _policy without advancing that composition revision or publishing a snapshot that contains the current policy. snapshot() returns only _snapshot; it does not expose an exact current owner/policy revision token. Therefore a final recheck using only ShellCompositionSnapshot.composition_revision cannot prove the Shell policy/catalog state is unchanged.
8. SoftwareOutput records some revisions but omits a complete owner-specific source vector and exact owner generations. It is a reference output record, not a canonical CompositionBundle.
9. _last_known_good has its own compositor-local RLock. Today the shared Gate serializes all compose() calls, incidentally serializing _sequence and LKG replacement. Once rasterization is moved outside the Gate, that incidental single-flight property disappears.
10. compose() catches CompositionFreshnessBusy and RasterError; a future two-phase reservation must still release reservations on every exception path, including unexpected exceptions.

## 3. Root cause and minimal acyclic cut

### Root cause

The current critical section conflates two responsibilities:
- Coherence: atomically capture a consistent set of owner snapshots and later authorize publication against their currentness.
- Expensive computation: transform bounded immutable frame data and rasterize pixels.

The first needs shared serialization; the second must not hold the lifecycle Gate. There is also a Shell revision visibility gap and a concurrency gap that appears after splitting the critical section.

### Minimal cut

Do not add a second Gate, compositor-to-owner callback, central mutable registry or per-owner ad hoc stale flag. Use the existing exact shared Gate in two short phases and one immutable compositor-owned reservation:

1. **Capture/reserve under Gate:** acquire Gate; capture one immutable owner-specific revision vector and exact immutable input references; reserve one bounded compositor candidate slot/token under the compositor-local lock; release local lock, then Gate.
2. **Compute outside Gate:** validate/transform captured immutable data and rasterize outside Gate and outside every owner-local lock. No provider callbacks, owner calls or mutable owner reads.
3. **Final validate/publish under Gate:** reacquire Gate; recapture/revalidate each exact source revision/identity; require the same reservation token to remain active; then take only the compositor-local lock and atomically replace LKG pointer/sequence. Release local lock, then Gate.
4. **Failure/stale/cancel:** discard candidate and release exact reservation once. Preserve prior LKG for ordinary failures. A future critical security/recovery transition must follow A3.3 fail-closed invalidation/failsafe semantics, not blindly preserve an unsafe LKG.

The compositor-local reservation lock is not held while rasterizing or waiting to acquire Gate. The only nested order is Gate → compositor-local lock. No two owner-local locks are held simultaneously.

## 4. Required immutable freshness vector

The future transaction binds independent revisions without comparing their numeric values:

| Owner | Required currentness evidence |
|---|---|
| WindowManager | exact owner ID/generation and WindowManagerState.revision; selected exact WindowRef/AppInstanceRef and projection content |
| Shell | exact Shell owner ID/generation, current policy/catalog/focus revisions, ShellCompositionSnapshot.composition_revision, exact display/projection content |
| DisplayMapping | provider owner ID/generation/revision plus exact mapping ref, mapping owner generation/revision and descriptor/viewport/safe area |
| Presentation | owner generation/identity where available, PresentationSnapshot.generation, exact selected AppPresentationState and exact immutable frame object/content identity |
| Compositor reservation | exact transaction token/generation, active state and bounded candidate slot |

**Shell blocker:** add a read-only immutable Shell owner snapshot/token containing both current policy/catalog revisions and accepted composition snapshot revision. update_policy() must advance owner-state revision (or publish a new explicit owner token) even if no display composition has yet been resubmitted. Final recheck compares that token. Do not infer current policy from the old composition snapshot.

The current Presentation generation is a usable coarse invalidation token for this bounded slice only if every mutation affecting selected pixels or fallback policy advances it. set_system_message() currently changes Shell presentation metadata without incrementing _generation; explicitly decide whether it affects pixels/criticality. If it does, it must advance the output-relevant revision or be represented in a separate exact token.

## 5. Concurrency and reservation requirements

A2.6 relies on the shared Gate to serialize complete compose() calls. After the split, multiple candidates could rasterize concurrently and complete out of order.

The smallest safe first slice is **one active candidate reservation per SoftwareCompositor**:
- reserve under Gate → compositor lock;
- if occupied, return typed BUSY before raster allocation;
- token is monotonic/non-reused within owner generation;
- reservation records exact captured revision vector and request identity;
- no waiter queue or unbounded candidate accumulation;
- final commit requires exact still-active token;
- all terminal paths (published, stale, raster error, unexpected exception, explicit cancellation) retire token exactly once;
- no local lock is held across rasterization or Gate acquisition;
- LKG pointer and output sequence update atomically under compositor lock while Gate is held.

This is a first-slice serialization choice, not a final multi-display scheduler.

## 6. Resource and LKG accounting

Existing RasterLimits remain the per-candidate rasterizer limit. Before implementation, define a bounded aggregate profile for at least:
- prior retained LKG bytes;
- candidate raster working buffer and immutable output bytes;
- bounded captured command/metadata snapshot;
- one active candidate reservation;
- any future prepared assets/glyphs and pending retirement (not in this slice).

No numeric aggregate cap is guessed in A3.12. A3.3 §19 remains normative. Candidate must be admitted before allocation; failure preserves old LKG. If candidate would exceed aggregate budget, return backpressure without allocating raster buffer.

Do not claim RasterLimits alone account for prior LKG or future resources.

## 7. Failure and safety semantics

- Ordinary BUSY, stale source, malformed frame, raster error, deadline or aggregate-capacity failure: discard candidate, retire reservation once, preserve old LKG.
- Unexpected exception: same cleanup guarantee, then propagate or map through explicit typed failure policy; never leak reservation.
- If a newly active critical security/recovery surface makes old LKG unsafe, A3.3 requires invalidating/suppressing unsafe LKG and invoking trusted Shell failsafe. Current A2.6 compositor does not implement that system-surface authority. This remains outside A3.12 and blocks any claim of general compositor safety.
- No physical blanking, scanout, backend completion or display safety guarantee is implied.

## 8. Six-dimensional dependency/cycle check

| Dimension | A3.12 conclusion |
|---|---|
| Import/module | Neutral Gate remains below all owners. Compositor consumes owner snapshots; no new reverse imports or compositor-specific Gate in Graph. |
| Call/control | Capture and final validation are caller-driven; no Gate-held callbacks or calls back into owners during rasterization. |
| Data/identity/revision | Immutable captured vector plus exact source identities; Shell policy token gap must be closed. No cross-owner revision arithmetic. |
| Lifecycle/init/shutdown | Candidate reservation must be invalidated by owner-generation change; lifecycle revocation must not wait for rasterization. |
| Resource/lease/lock/retirement | One candidate, bounded output, explicit old-LKG/candidate coexistence accounting; Gate→one compositor lock only. |
| Security/authority/capability | A3.12 does not mint or validate AppInstanceFrameSource; future AppInstance/frame envelope integration remains later work. Do not treat application_id as identity. |

No new cycle is required. The minimal cut is two short Gate sections around immutable compute plus a single bounded reservation and a complete owner revision vector.

## 9. Future falsifiable acceptance matrix

Before implementation readiness can be accepted, require:
1. A blocking fake rasterizer proves lifecycle/owner mutators can acquire Gate while rasterization is paused.
2. Every captured owner mutation during rasterization causes final validation to reject the candidate.
3. Shell update_policy() during rasterization invalidates candidate even when no new Shell display snapshot is submitted.
4. Presentation changes relevant to visible output invalidate candidate; irrelevant diagnostics are explicitly classified.
5. Two concurrent compose calls cannot allocate two candidates; second call receives bounded BUSY and no rasterizer call.
6. Candidate completion after reservation invalidation cannot publish or clear a newer reservation.
7. RasterError and arbitrary injected exception both retire reservation and preserve LKG.
8. LKG replacement and output sequence are atomic and monotonic under concurrent callers.
9. Old LKG plus candidate plus raster scratch are admitted against one aggregate budget; capacity rejection happens before pixel allocation.
10. Stale, BUSY, unsupported, deadline and budget failures preserve prior LKG except explicitly typed critical-surface invalidation.
11. No owner-local lock is held during rasterization or while acquiring Gate.
12. Six-dimensional import/call/data/lifecycle/resource/security graph remains acyclic.

## 10. Explicit scope exclusions

No Runtime/test files changed; no tests or py_compile run because this is static-only. No multi-window/visual catalog/system-surface renderer, AppInstanceFrameSource/FramePublicationAuthority, asset/glyph preparation, CompositionBundle/Privacy/Consent/Accessibility integration, physical display/GPU/DRM/KMS/driver/kernel/VM/device, IPC/persistence/crash recovery or async backend.

## 11. Closure and next step

A3.12 is ACCEPTED as a static review, **NOT READY for implementation**. The next minimal step is **W4.15-A3.12.1 — Documentation-only Short-Gate Compositor Transaction Contract Design**. It should normatively specify the exact owner revision vector, Shell policy snapshot/token, one-candidate reservation, Gate→compositor-lock order, aggregate budget profile input and failure/retirement state machine. After that, perform A3.12.2 static implementation-readiness review and issue an exact Runtime/test allowlist only if all blockers close. Graph lifecycle integration and FramePublicationAuthority remain later dependent stages; do not skip the compositor critical-section migration.
