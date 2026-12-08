# W4.15-A3.7 — AppInstance-bound Frame Publication Authority Design

- Date: 2026-12-08
- Status: ACCEPTED — documentation/design only; implementation not authorized
- Authorization: user authorized A3.7 and requested root-cause/minimal-cycle analysis across engineering plans and stages.
- Scope: resolve A3.4's missing AppInstance-bound frame publication authority; identify and cut the minimal dependency cycle; specify lifecycle capability, frame revision, immutable envelope, coordinate-space binding and implementation gates.
- Exclusions: no Runtime/test changes, tests, py_compile, hardware/device/driver/kernel/VM work, commit/push or history-changing operation.

## 1. Decision

A3.4's causal root is a missing canonical frame publication authority. Downstream components reconstruct source identity from application_id, scene_id and SceneGraph generation. Those values are descriptive/local and cannot distinguish two live AppInstanceRefs that share an application_id or independently compile the same scene generation.

Do not patch AppInstanceRef into every consumer independently. Establish one lifecycle-issued frame-source capability and one frame publication authority. All consumers use the resulting immutable FramePublicationEnvelope.

The accepted design is in docs/FRAME_PUBLICATION_AUTHORITY_CONTRACT.md. The generic cycle/root-cause rule is in docs/DEPENDENCY_CYCLE_MINIMAL_CUT_POLICY.md.

## 2. Minimal cycle-core analysis

### 2.1 Smallest causal structure

The minimal structural problem is the missing edge that should connect trusted lifecycle identity to immutable frame publication:

Lifecycle owner has exact AppInstanceRef
  -> no trusted frame-publication handoff
  -> SceneGraph emits SceneFrame(scene_id, local generation)
  -> Presentation/assets infer owner from application_id + scene key
  -> cannot prove exact source instance or publication order

The circular pressure appears when each downstream subsystem is asked to repair the missing fact:
- Presentation needs AppInstanceRef to separate pending/LKG/reservations.
- Asset preparation needs Presentation/frame identity to isolate resource leases.
- The frame producer needs lifecycle status to reject stopped instances.
- Shell needs frame identity to bind a visual surface.
- Compositor needs Shell/frame/resource snapshots to publish a current output.

If each subsystem calls another to discover or repair the missing identity, the chain becomes a cycle. The minimal root is not five independent missing fields; it is one missing trusted publication authority and one-way contract.

### 2.2 Root cause

- AppInstanceRef is already issued by GraphApplicationSupervisor.
- SceneGraph compiles immutable-looking SceneFrame values, but those values carry only scene_id/local generation/commands.
- No authority binds the lifecycle-owned AppInstanceRef to the exact immutable SceneFrame publication and assigns per-instance frame_source_revision.
- Consumers therefore substitute application_id and scene-local generation, creating ambiguity and namespace collisions.

A3.3 already states that a separate frame_content_revision is unnecessary. Do not introduce a second content counter as a patch.

## 3. Minimal cut selected

Two domain authorities are sufficient:

1. GraphApplicationSupervisor owns AppInstanceRef and lifecycle activation/revocation. It mints one in-process AppInstanceFrameSource capability per exact AppInstanceRef and updates its accepting state on lifecycle transitions.
2. FramePublicationAuthority consumes that capability plus immutable SceneFrame and a trusted neutral coordinate-space snapshot. It assigns frame_source_revision, frame_id, content fingerprint and publication receipt.

One exact shared OwnerMutationGate instance is infrastructure only. GraphApplicationSupervisor and FramePublicationAuthority depend on a neutral Gate protocol, not the compositor-specific concrete implementation. The composition root injects the same concrete instance (the existing CompositionFreshnessGate may implement the protocol); if its module location creates a Graph → compositor import, extract/re-export the implementation through neutral infrastructure rather than adding a second Gate. It serializes lifecycle transitions and the final frame publication commit; it is not a third domain owner. Pure bounded frame canonicalization/fingerprinting occurs outside the Gate, followed by exact capability revalidation and atomic revision/envelope commit.

Critical cycle avoidance:
- GraphApplicationSupervisor does not import SceneFrame, Presentation, Shell or asset/glyph implementation.
- FramePublicationAuthority does not call back into GraphApplicationSupervisor; it validates the lifecycle-issued capability while holding the shared Gate.
- Shell later supplies a neutral immutable coordinate-space snapshot; FramePublicationAuthority does not call Shell to ask for geometry.
- Presentation, assets/glyphs and compositor consume the canonical envelope; none reconstructs identity.
- No two owner-local locks are held simultaneously; callbacks and expensive work are outside the Gate.

## 4. Lifecycle and publication semantics

- STARTING capability is non-accepting.
- RUNNING activates it.
- STOPPING revokes acceptance immediately before waiting for in-flight app calls or closing the app.
- FAILED/STOPPED remain revoked.
- close_all revokes all accepting frame-source capabilities atomically with closing lifecycle admission, before per-instance close work.
- A Supervisor without the shared Gate remains legacy-lifecycle-capable but cannot issue an accepting canonical frame-source capability; the canonical path fails closed without exact Gate identity.
- New runtime receives a new AppInstanceRef and capability; no old frame/lease transfer.
- frame_source_revision starts at 1, is strictly increasing positive uint64 per exact AppInstanceRef, and never wraps/reuses.
- Capability/high-water retention must be bounded and aligned with the lifecycle source retention profile; the current supervisor retains at most 256 lifecycle records and backpressures new starts when full. A3.8 must verify whether this limit can be reused; A3.7 invents no new cap.
- Canonical identity is (AppInstanceRef, frame_source_revision).
- Content change creates a new publication/revision/fingerprint; no second frame_content_revision.
- Lifecycle stream revision, frame source revision, SceneGraph generation, WindowManager revision, Shell revision and DisplayMapping revision remain separate owner-local domains.

## 5. Coordinate-space boundary

SceneFrame has no declared logical extent. Extent must not be inferred from command bounds, application_id projection, current display pixels or DPI.

The host supplies an immutable FrameCoordinateSpaceSnapshot from a trusted coordinate-space authority. The envelope binds its exact ref, owner/generation/revision, logical extent and coordinate-space semantics. Shell/Window authority may later produce this value, but FramePublicationAuthority has no Shell dependency. If no trusted snapshot exists, publication is rejected.

This allows frame identity implementation to proceed independently from A3.5 Shell visual catalog work. A3.5 remains required for eventual surface binding/composition, not for the standalone frame authority.

The design also closes the lifecycle event-lag hole: consumers may use lifecycle events for cleanup, but final candidate promotion must validate the exact source capability and latest frame revision under the shared Gate. FramePublicationAuthority provides a read-only currentness oracle; it never calls the consumer. The consumer validates before acquiring its own local lock, then commits while retaining the Gate, so no lifecycle revocation or newer frame can slip between check and commit. Old LKG removal/retirement remains the Presentation/Shell policy, not the frame authority's responsibility.

## 6. Contract consistency

- docs/COMPOSITOR_CROSS_DOMAIN_BINDING_CONTRACT.md §12.1 already says changed content requires a new frame_source_revision and a separate frame_content_revision is not required. A3.7 preserves that rule.
- AppInstanceRef remains exact (owner_id, instance_id, generation) identity; application_id/version remain descriptive.
- SceneGraph generation remains local mutation identity.
- Existing application_id Presentation API remains A2.6-only legacy compatibility; zero/multiple live matches fail unavailable/ambiguous.
- No independent resource or visual order authority is added.

## 7. Dependency-aware next sequence

1. W4.15-A3.8 — Frame Publication Authority Implementation Readiness Static Review (proposed next; static review only; pending separate authorization). Recheck exact Runtime source boundaries, neutral contract import direction, supervisor lifecycle transition points, Gate integration and bounded capability/high-water retention. Issue an exact Runtime/test allowlist only if the design maps to a small acyclic implementation.
2. A3.8 may proceed without waiting for A3.5 Shell visual catalog implementation because the coordinate-space snapshot is a neutral immutable input contract. It must not implement Shell authority.
3. A3.5 Shell visual catalog/system-surface lane remains independent and is required before multi-surface composition.
4. After A3.8 implementation/acceptance, separately review Presentation migration and asset/glyph binding to the canonical envelope. Do not combine all consumers into the frame-authority implementation.
5. Accessibility/InteractionScene/Privacy and aggregate CompositionBundle integration remain later convergence gates.

## 8. Validation and exclusions

- git diff --check passed.
- Master plan sole NEXT count: exactly 1.
- Runtime/test working-tree status is unchanged from the pre-A3.7 baseline; no Runtime/test files were edited.
- No tests, py_compile, hardware/device/driver/kernel/VM operations were run.
- No commit/push/reset/rebase/checkout/clean/history rewrite.
- Existing A2.6 uncommitted Runtime/test changes are preserved.

A3.7 closure: ACCEPTED as documentation/design. The missing frame publication authority has a minimal acyclic design. No Runtime/test allowlist is issued. Sole proposed next: W4.15-A3.8 Frame Publication Authority Implementation Readiness Static Review.
