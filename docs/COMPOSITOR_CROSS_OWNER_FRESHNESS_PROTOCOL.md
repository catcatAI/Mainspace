# Compositor Cross-owner Freshness / Serialization Protocol — W4.15-A2.4 / A2.5

**Date:** 2026-12-08
**Status:** IMPLEMENTED AND ACCEPTED BY W4.15-A2.6 — bounded in-process software reference only
**Scope:** single-display, single-eligible-window, synchronous in-process CPU compositor first slice
**Parent contract:** docs/COMPOSITOR_INTEGRATION_CONTRACT.md
**Global order authority:** plans/MAINSPACE_MASTER_EXECUTION_PLAN.md

## 1. Decision summary

A2.4 proposes one shared, bounded, exclusive **Composition Freshness Gate** injected by the composition assembly root into the exact four owner instances consumed by the compositor:

1. WindowManagerService
2. ShellCompositionCoordinator
3. DisplayMappingProvider
4. PresentationSupervisor

The gate is a synchronization primitive, not a fifth canonical state owner, transaction coordinator, shared revision counter or replacement for the owners' existing identity/generation/revision domains. It stores no semantic owner state. It exists only to serialize public state mutations against a compositor capture-to-publish interval.

Every relevant public mutator in those four owners must acquire the same gate **before** its local owner lock and release it after the state mutation is complete. The compositor acquires that same gate before the first source snapshot and holds it through source validation, CPU rasterization, output validation and atomic Software Output LKG publication or discard.

This makes the compositor transaction linearizable with respect to the four captured owner states, provided all public mutation paths participate and the exact same gate instance is injected. It does not make upstream source owners globally atomic, does not make propagation rollback-capable, and does not imply physical display presentation.

**Implementation status:** W4.15-A2.6 implemented the shared Gate, exact owner injection, Presentation local RLock/reservation protocol, AssetAsyncCoordinator lock and single-window SoftwareCompositor. The accepted scope is in-process CPU software only. Implementation evidence and explicit limits: records/W4_15_A2_6_COMPOSITION_FRESHNESS_AND_SOFTWARE_COMPOSITOR_ACCEPTANCE_2026-12-08.md.

## 2. Source-backed owner inventory

### 2.1 WindowManagerService

Source: runtime/window_manager.py. It owns one immutable WindowManagerState reference and currently protects it with a process-local RLock.

| Public method | State effect | Gate participation |
|---|---|---|
| create_window | May adopt reducer state and create a projection | Required |
| complete_prepare, cancel_prepare | Replace state / lifecycle | Required |
| activate_window, set_visibility, move_window | Replace state / active, visibility or geometry | Required |
| begin_close, complete_close, mark_window_failed | Replace lifecycle/window state | Required |
| update_app_runtime | Replace app runtime state | Required |
| update_workspace_snapshot, update_display_snapshot | Replace canonical source catalogs and affected projection state | Required |
| update_window_owner_generation | Replace owner generation | Required |
| update_capability_policy_generation, update_focus_policy_generation | Replace policy-generation fences | Required |

Read-only: snapshot, validate_focus_outcome, validate_window_projection, validate_presentation_outcome. These need the existing owner lock for a coherent local read, but do not independently mutate state. When called by the compositor while it holds the shared gate, no participating writer can advance the state between its capture reads.

Private _adopt_transition, _projection, and _update_result are reached only from public operations; they must execute within the already-acquired gate and owner lock. No owner-to-owner calls occur under the WindowManager lock.

### 2.2 ShellCompositionCoordinator

Source: runtime/shell_composition.py. It owns policy, the accepted composition snapshot, composition revision, replay receipts and freshness high-water marks under its own RLock.

| Public method | State effect | Gate participation |
|---|---|---|
| update_policy | Replaces Shell policy snapshot after monotonic validation | Required |
| submit | May atomically promote a complete ShellCompositionSnapshot and advance revision/replay/freshness state | Required |

Read-only: snapshot, make_transaction_ref. The latter derives a transaction envelope from caller-supplied immutable WM/mapping snapshots and a locally captured policy; its eventual submit must revalidate current bindings while holding the shared gate. Existing local Shell lock remains nested inside the gate for writes and local snapshots.

Private candidate derivation, replay and freshness helpers are covered by the public mutator's gate/owner-lock scope.

### 2.3 DisplayMappingProvider

Source: runtime/display_mapping.py. It owns a bounded immutable provider-state reference under its own RLock.

| Public method | State effect | Gate participation |
|---|---|---|
| publish | May replace one mapping snapshot and advance provider revision/generation | Required |
| invalidate | Replaces mapping with a newer unavailable generation | Required |
| update_owner_generation | Advances provider owner generation and rewrites retained snapshot owner-generation/revision bindings | Required |
| update_trusted_source_generation | Advances trusted source generation and provider revision | Required |

Read-only: snapshot, get_mapping. Private _commit and _reject are covered by the public mutation call. Mapping geometry is caller-supplied logical capability data; this protocol adds no physical display enumeration or hardware access.

### 2.4 PresentationSupervisor

Source: runtime/presentation_supervisor.py. Unlike the other three owners, it currently has **no local lock** and its public methods directly mutate application, pending-frame, prepared-resource, system-shell and generation state.

| Public method | State effect | Gate participation |
|---|---|---|
| set_policy, set_system_message | Changes presentation mode/system-shell surface and may clear pending work | Required |
| submit_frame, submit_prepared_frame | Changes pending submissions, counters and prepared-candidate state | Required for state reservation/commit |
| poll_prepared_frames | Changes candidate status, pending state and failure diagnostics | Required for state reservation/commit |
| close_application | Removes app state and active/pending resource references | Required |
| present_pending | Promotes last-known-good frames and advances generation | Required |
| mark_stalled, mark_failed, resume_app | Changes app status/fallback and generation | Required |

Read-only: snapshot, active_prepared_frame, pending_prepared_frame. A local owner lock must be added before concurrent use is claimed. All reads of mutable dictionaries/counters must use that lock.

Private _record_preparation_failure, _mark_unhealthy, pending-state helpers and generation changes must only run inside their owning public operation's gate and local-lock section.

## 3. Shared gate ownership and injection

### 3.1 Composition-root ownership

The composition assembly root creates exactly one gate object and injects that exact object into the four owner instances and the compositor. The owners do not create private fallback gates when attached to this compositor domain.

A compositor constructor/assembly check must fail closed unless:
- all four owner instances expose a non-null gate;
- all four gate references are object-identical to the compositor's gate;
- the gate belongs to the same in-process composition domain;
- the gate is not closed, revoked or associated with a replaced owner instance.

An owner replacement/restart requires reassembly and fresh owner identities/generations. A stale compositor may not silently keep using the previous gate or owner object.

For compatibility, unrelated standalone tests/tools may continue constructing owners without a gate, but such instances are **not eligible** for compositor attachment and cannot be described as freshness-protected.

### 3.2 Gate is not canonical ownership

The gate does not own or merge:
- WindowManager revision / window-owner generation;
- Shell composition revision / policy revisions;
- DisplayMapping provider revision / mapping generation;
- PresentationSupervisor generation / frame generation.

Receipts and candidate fingerprints retain every exact owner identity, generation and revision independently. Never compare unrelated revision integers or invent one global revision.

The existing SpatialIntegrationHarness remains caller-mediated orchestration and not a canonical owner. It may validate that its four participating instances share the same gate, but it must not move canonical state into the gate or pretend its existing sequential propagation is a global atomic commit.

## 4. Locking protocol

### 4.1 One lock order

The only permitted order is:

1. Composition Freshness Gate
2. At most one owner-local lock at a time (WindowManager, Shell, DisplayMapping or PresentationSupervisor)
3. Compositor Software Output LKG pointer lock, only after every owner-local lock has been released

Rules:
- Never acquire the gate while holding an owner-local lock.
- Never hold two owner-local locks simultaneously.
- Never call another owner while holding an owner-local lock.
- Never call the Asset Preparer or another external callback while holding the gate or any owner-local lock.
- The compositor releases each owner-local snapshot lock before reading the next owner.
- Rasterization runs with the gate held but with no owner-local lock held.
- LKG readers may use the compositor LKG lock alone. No code path may acquire the gate while holding that LKG lock.

The gate is deliberately coarse-grained: a compositor transaction blocks mutations to unrelated apps/displays in these four owners as well. This is the simplest proof boundary for the first slice, not a claim of optimal concurrency. Do not shard it until a later review proves the exact per-display/per-app dependency sets and cross-domain lock ordering. Callers must not pre-acquire this non-reentrant gate and then call a public mutator; each owner mutator acquires it itself. The current WindowManager, Shell and DisplayMapping local RLocks can remain as local state protection, nested under the gate. PresentationSupervisor requires a local RLock for its dictionaries, counters and snapshots (or a private snapshot-under-lock helper with equivalent reentrant-safe call structure). A non-reentrant shared gate is preferred; internal helpers must not reacquire it through public-method recursion.

### 4.2 Writer operation

Every participating mutator follows this shape:

1. Validate pure argument shape that does not read mutable owner state.
2. Acquire the shared gate within the configured bounded wait.
3. If acquisition fails, return the owner's typed busy/backpressure result (or raise one documented FreshnessGateBusy before any mutation for APIs without a result type).
4. Acquire that owner's local lock.
5. Revalidate all state-dependent preconditions against current owner state.
6. Commit the complete local immutable state replacement/counter update.
7. Release the owner lock.
8. Release the gate in finally.

A writer must not partially mutate before gate acquisition. An exception before commit leaves the owner state unchanged. Once commit occurs, the owner retains its existing owner-specific acknowledgement/replay semantics; the shared gate does not provide cross-owner rollback.

### 4.3 Compositor capture-to-publish operation

1. Acquire the same gate within a configured bounded wait. If unavailable, return BACKPRESSURE and preserve the old Software Output LKG.
2. Capture WindowManager, Shell, DisplayMapping and Presentation immutable snapshots sequentially. Each owner-local read lock is acquired and released independently.
3. Validate exact cross-owner identity/generation/revision joins, including Shell composition source revision against the captured WM revision, exact DisplayMappingRef membership in the WM mapping catalog and projection geometry; exact mapping owner generation/revision binding between the selected ShellDisplayComposition and current DisplayMappingSnapshot; and the Presentation snapshot generation plus the application-ID-keyed AppPresentationState/last_known_good frame selected by that key. WindowManagerState does not carry the DisplayMapping provider revision, so do not pretend to compare that revision against WM. This remains only an application-ID join; it does not prove exact AppInstanceRef identity.
4. Validate the one-window predicate, explicit scene extent and raster target/limits.
5. Rasterize synchronously under the gate, without holding owner-local locks.
6. Revalidate the captured immutable bindings against the transaction receipt/fingerprint. This is an internal integrity check; freshness is provided by the still-held gate, not by a second snapshot read.
7. Validate the completed PixelSurface.
8. Acquire the compositor LKG pointer lock, atomically replace the active Software Output LKG, release the pointer lock.
9. Release the shared gate in finally.

On any rejection, exception, timeout or candidate failure, release the gate and preserve the previous LKG. A failed candidate never evicts the active LKG.

The gate acquisition is the serialization boundary. Once acquired, the captured owner states cannot be changed through participating public mutators until publication/discard. The successful publication is the transaction's linearization point.

## 5. Presentation asset-preparation boundary

PresentationSupervisor's asset operations are the main reason the protocol cannot be implemented as a blanket lock around existing methods. Current submit_prepared_frame, poll_prepared_frames, present_pending, close_application and policy changes can call PresentationAssetPreparer.begin_frame/poll_frame/release_frame while mutating supervisor state.

The future implementation must use a two-phase pattern:

- **Reserve:** under gate + PresentationSupervisor local lock, record a bounded operation/reservation token and the exact app/frame/pending identity.
- **External work:** release both locks; call begin_frame or poll_frame outside the gate and all owner locks.
- **Revalidate/commit:** reacquire gate + local lock; confirm the reservation token and expected pending/frame identity are still current; only then apply the result to supervisor state.
- **Stale result:** if superseded/closed/policy-revoked while external work ran, do not apply it; release any resulting lease outside gate/owner locks.
- **Release:** state transitions detach leases under locks, then call release_frame only after releasing gate and owner lock.

Specific implications:
- submit_prepared_frame must not call public submit_frame recursively while holding the gate. Factor a private state-transition helper or use a reservation token.
- poll_prepared_frames snapshots candidates under lock, polls outside, then conditionally adopts each result after token revalidation.
- present_pending atomically promotes supervisor state under gate/local lock, collects superseded leases, then releases them after both locks are dropped.
- set_policy, close_application, frame coalescing and unhealthy-state transitions similarly detach resource references under lock and release externally afterward.

Prepared assets/glyphs remain excluded from the first compositor slice. This section exists to ensure the gate does not accidentally turn resource preparation/release into an unbounded critical section or introduce callback lock inversion.

## 6. Bounded wait, hold budget and backpressure

The gate exposes configured finite acquisition waits for both writers and compositor transactions. Values must be selected from a later measured in-process CPU workload and owner latency budget; A2.4 does not invent milliseconds.

- Gate acquisition timeout occurs before mutation/capture and maps to typed BACKPRESSURE/BUSY. No state changes and old LKG remains.
- A compositor transaction has a cooperative hold deadline. It checks the deadline before raster admission, after rasterization and immediately before LKG publication. If expired, discard the candidate and preserve old LKG.
- The gate is never force-released while the owning thread is still executing. A hold deadline is not a hard real-time preemption guarantee.
- Raster work is bounded by the existing RasterLimits; the actual configured limits must be included in the transaction admission estimate.
- The queueing policy must be documented (FIFO ticketing is preferred if starvation is observed/required). A plain mutex does not by itself prove fairness.
- Owner-specific bounded queues remain authoritative. The gate adds no deferred-work queue and never silently drops an accepted mutation; callers wait synchronously only up to the configured acquisition timeout. If a maximum concurrent waiter count is required, it must be configured and tested separately.
- If a writer cannot acquire the gate, it returns before commit and the caller may retry using the existing idempotency/request identity semantics.

## 7. Freshness semantics and upstream propagation boundary

This gate guarantees stability only for the four captured owner states. It does **not** claim an atomic transaction across every upstream canonical owner.

WorkspaceService, PolicyModule, GraphApplicationSupervisor, AppLifecycleAdapter, DisplayCapability/trusted source and other source owners can advance independently. Their changes become compositor-visible only when the corresponding participating target owner accepts a propagated update (e.g. WindowManager snapshot/generation update, Shell policy update or DisplayMapping publication). Until propagation is accepted, the previous target-owner snapshot remains the target owner's committed state.

The gate therefore defines freshness as: **the exact four target-owner snapshots captured by this transaction remain unchanged through its publication/discard interval, and their cross-owner bindings are mutually consistent at capture.** It does not promise that no upstream source has an unpropagated newer event.

If product requirements later demand global freshness against upstream sources, that is a larger cross-owner transaction involving those source owners and propagation adapters. It is not silently included in this A2.4 gate.

## 8. Failure, cancellation and lifecycle rules

| Condition | Required behavior |
|---|---|
| Gate acquisition timeout | Return BACKPRESSURE/BUSY before capture or mutation; preserve LKG |
| Owner replaced/restarted | Reject stale assembly; rebuild with new owner identities/generations and same new gate |
| Shell ↔ WM revision mismatch | Reject candidate; do not publish |
| Shell/WM ↔ mapping ref/generation/revision mismatch | Reject candidate; do not publish |
| Presentation state changes while external asset work runs | Reservation token mismatch; discard stale result and release lease outside locks |
| Owner method raises before local commit | No state mutation; release local lock and gate |
| Candidate validation/rasterization fails | Discard candidate; preserve LKG |
| Hold deadline expires before publish | Discard candidate; preserve LKG |
| Process crashes | No durability/recovery claim; in-memory gate disappears with process |
| Gate owner is abandoned while process remains alive | Treat as fatal domain fault; do not steal/release another thread's lock; rebuild domain only after controlled quiescence |

Cancellation is cooperative. Once rasterization begins, no owner mutation may enter until the transaction exits. Do not forcibly revoke a live lease.

## 9. Required future implementation and acceptance matrix

A2.4 was design-only. A2.5 has since derived the exact implementation files and selected tests. Minimum implementation evidence:

1. All four owners reject compositor attachment unless injected with the exact same gate object.
2. Every public mutator in §2 is covered; a source audit/test fails if a new public mutator is added without gate participation.
3. All writers acquire gate before owner lock; no inverse acquisition path exists.
4. PresentationSupervisor local-lock coverage for every mutable collection/counter and snapshot.
5. Presentation asset callbacks run outside gate and owner locks; reservation-token revalidation prevents stale callback results from being adopted.
6. Concurrent tests pause a compositor after each owner snapshot and prove every relevant writer blocks or returns BUSY until publish/discard.
7. A writer that wins the gate first commits before capture; compositor then sees and validates the new state.
8. Gate timeout on compositor preserves old LKG and performs no raster work.
9. Gate timeout on each writer leaves owner state/revisions/counters unchanged.
10. Exceptions at capture, binding, rasterization, PixelSurface validation and publication release gate and preserve old LKG.
11. Lock-order/deadlock tests cover all four owners, compositor LKG readers and Presentation asset callback/release paths.
12. Hold-deadline expiry discards candidate; no forced unlock or stale publish.
13. Exact independent owner identities/generations/revisions remain in receipts/fingerprints; no shared revision is introduced.
14. Existing owner-level replay/idempotency/backpressure semantics remain intact.
15. No physical display, backend, GPU, DRM/KMS, device, driver, VM or hardware operations.

Exact proposed regression list and authorization boundary are in records/W4_15_A2_5_COMPOSITOR_FRESHNESS_IMPLEMENTATION_READINESS_REVIEW_2026-12-08.md. The A2.5 list supersedes this earlier candidate list; no tests are authorized by the protocol document.

## 10. A2.5 implementation-readiness resolution

A2.5 resolves the previously open design choices:
- Non-reentrant FIFO Gate with explicit finite acquisition timeout, cooperative hold deadline and finite waiter cap.
- One pre-mutation CompositionFreshnessBusy exception for Gate contention; do not change existing owner result enums.
- Exact object-identity injection into all four owners.
- Bounded per-application Presentation reservation table; all Asset Preparer begin/poll/release callbacks outside Gate and owner locks. AssetAsyncCoordinator also requires its own non-reentrant lock around shared queue/job/lease state and pump; nested public operations must be refactored into private locked helpers.
- Add non-canonical CompositorDomain wiring validator and SoftwareCompositor transaction owner; neither exists in current source.

Acquisition timeout, hold deadline and waiter capacity remain required explicit finite configuration values. Do not guess milliseconds; calibrate with software-only measurements during implementation acceptance.

Historical A2.5 record: the exact proposed Runtime/test allowlist and acceptance matrix are in records/W4_15_A2_5_COMPOSITOR_FRESHNESS_IMPLEMENTATION_READINESS_REVIEW_2026-12-08.md. A2.5 itself was review only; the user subsequently authorized A2.6, which is now implemented and accepted within the bounded scope in the implementation note below.


## W4.15-A2.6 implementation note

The proposed protocol is now implemented within its bounded allowlist. Presentation begin/poll/release callbacks execute outside Gate and owner lock. Per-app tokens, in-flight poll tracking and exact post-callback validation prevent stale callbacks from resurrecting candidates or releasing a lease while its poll callback is using it. Failed new preparation restores the prior pending frame/lease when its reservation is still current. AssetAsyncCoordinator owns a separate non-reentrant lock; worker callbacks under that lock must not re-enter it or Presentation/owner APIs.

The Gate's hold deadline remains cooperative: SoftwareCompositor checks it before publication; no thread forcibly releases a live Gate owner. The Gate serializes only the four target owners, not every upstream source authority. Multi-window order, exact AppInstanceRef frame identity, system surface composition, assets/text, Accessibility/InteractionScene revision coherence and physical backend completion remain deferred.
