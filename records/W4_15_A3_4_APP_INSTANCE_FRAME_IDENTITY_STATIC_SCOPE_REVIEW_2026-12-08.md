# W4.15-A3.4 — AppInstance / Frame Identity Foundation Static Scope Review

**Date:** 2026-12-08
**Status:** ACCEPTED — static source/scope review only; identity-to-Presentation integration NOT READY
**Authorization:** User explicitly authorized W4.15-A3.4 after A3.3.
**Scope:** AppInstance identity producer, lifecycle propagation, SceneFrame publication identity, Presentation indexing, prepared asset scope and close/revoke boundaries.
**Out of scope:** Shell visual catalog, system surface models, Glyph integration, multi-surface compositor implementation, physical display/backend.

## 1. Decision

A3.4 confirms that Mainspace already has a valid exact AppInstanceRef producer and a lifecycle adapter that preserves exact instance references. The primary gap is downstream propagation: PresentationSupervisor, the integration handoff, SceneFrame and PreparedFrameAssets still use application_id / scene-local generation rather than the canonical (AppInstanceRef, frame_source_revision) identity.

Therefore:
- the lifecycle identity source is PARTIALLY READY;
- the Frame publication identity producer is NOT PRESENT;
- the Presentation/asset consumer path is NOT READY;
- the end-to-end AppInstance/frame identity foundation is NOT READY for implementation acceptance.

No Runtime/test allowlist is issued. No Runtime/test source was changed.

## 2. Source inventory and evidence

### 2.1 Trusted AppInstanceRef producer — existing capability, bounded limitation

runtime/graph/application_supervisor.py:
- GraphApplicationSupervisor owns a non-empty owner_id and positive owner_generation; lifecycle state is protected by a Condition/RLock.
- _publish_lifecycle_locked() constructs AppInstanceRef from the supervisor owner, instance_id, per-instance generation, application_id and application_version, then publishes an owner-generation-bound lifecycle event with a supervisor-wide monotonic source revision.
- start() allocates a fresh UUID instance_id; _Instance.generation defaults to 1. Multiple simultaneous instances of the same application_id are permitted; each receives a distinct instance_id.
- STARTING is published before factory execution; RUNNING after successful factory setup; STOPPING before waiting for in-flight calls/close; STOPPED only after close succeeds; FAILED is published on factory/invoke/close failure.
- Lifecycle event journal and retained instance records are bounded at 256. Stopped/failed records are retained; a full retained-record table backpressures later starts.

Evidence: runtime/graph/application_supervisor.py lines 126–175, 214–285, 312–385; tests/test_supervisor_lifecycle_export.py.

Limitations:
- Per-instance generation is currently always 1 because each start allocates a fresh UUID and there is no same-instance restart/generation replacement API. Owner generation is separately configured at supervisor construction.
- The source provides exact AppInstanceRef lifecycle identity, but does not issue frame_source_revision, frame_id, frame content fingerprint or frame publication receipts.
- No explicit shared CompositionFreshnessGate injection or reservation API exists on GraphApplicationSupervisor.
- Terminal lifecycle records remain retained; lifecycle state can express STOPPING/FAILED/STOPPED, but there is no Presentation resource revocation consumer.

### 2.2 Lifecycle adapter — exact identity preserved, propagation limited

runtime/app_lifecycle_adapter.py:
- Adapter snapshots and events are keyed by exact AppInstanceRef.
- It validates owner_id, owner_generation, source revision continuity, duplicate/conflicting identities and bounded record counts.
- Lifecycle states map to AppRuntimeState, including STOPPING, FAILED and STOPPED.
- GAP/STALE event streams require authoritative snapshot reset.
- Terminal records remain in the adapter map with terminal runtime state; the adapter does not call the Supervisor or mutate Presentation.

Evidence: runtime/app_lifecycle_adapter.py lines 28–50, 52–129, 131–209; tests/test_app_lifecycle_adapter.py.

runtime/spatial_integration_harness.py:
- Lifecycle snapshot/event propagation updates WindowManager only.
- Presentation handoff accepts application_id, searches for any eligible projection whose AppInstanceRef.application_id equals that string, then submits by application_id.
- It does not require exactly one matching AppInstanceRef, and does not carry the selected projection's exact AppInstanceRef into Presentation.

Evidence: runtime/spatial_integration_harness.py lines 306–345 and 383–410.

This is a confirmed identity ambiguity at the integration boundary: when two eligible AppInstanceRefs share application_id, any(...) succeeds without identifying which instance owns the supplied frame.

### 2.3 SceneFrame — immutable value, not an app-owned publication

runtime/scene.py:
- SceneFrame is a frozen dataclass containing only scene_id, generation and commands.
- SceneGraph.compile() emits the current SceneFrame using the SceneGraph mutation generation.
- SceneGraph generation increments on add(); repeated compile without a mutation returns the same generation.
- SceneFrame has no AppInstanceRef, frame_source_revision, frame_id, source owner/generation, publication receipt, content fingerprint, declared logical extent or coordinate-space identity.
- SceneGraph itself has no trusted app lifecycle binding or frame publication authority.

Evidence: runtime/scene.py lines 91–96, 98–112, 152–160, 174–219.

Conclusion: scene-local generation is useful for SceneGraph change detection, but cannot be substituted for the A3.3 per-AppInstance frame_source_revision. A compiled frame is not proof of which AppInstance published it.

### 2.4 PresentationSupervisor — application_id is the canonical key throughout

runtime/presentation_supervisor.py:
- AppPresentationState and FrameSubmission carry application_id, not AppInstanceRef or PresentationFrameRef.
- _applications, _pending, _pending_prepared, _active_prepared, _reservations and _polling are all keyed by application_id.
- submit_frame() compares SceneFrame.generation against the current/pending frame generation under that application_id key.
- submit_prepared_frame() reserves by application_id and prepares using lease_scope_id=f"g{frame.generation}".
- close_application(application_id) invalidates and removes the one shared application_id state, not one exact AppInstanceRef.
- present_pending() promotes frames and active prepared resources by application_id.
- PresentationSnapshot.applications is application_id-keyed.

Evidence: runtime/presentation_supervisor.py lines 84–114, 119–151, 200–255, 285–355, 385–469, 475–509, 557–569.

Confirmed impact:
- Two live instances with the same application_id cannot maintain independent pending/active/LKG presentation state.
- Closing one instance by application_id cannot safely distinguish its presentation state from another instance of the same application.
- Reservation tokens and poll ownership are also scoped to application_id, so they cannot independently fence two instances sharing that ID.
- This is not repaired by the exact AppInstanceRef already present in WindowProjection or lifecycle records; Presentation does not receive that reference.

### 2.5 PreparedFrameAssets and AssetAsync scope — no exact instance/frame binding

runtime/presentation_asset_pipeline.py:
- PreparedFrameAssets carries application_id, scene_key and the SceneFrame object, but no AppInstanceRef, frame_source_revision, frame_id or content fingerprint.
- _scene_key() composes application_id, scene_id and optional lease_scope_id.
- PresentationSupervisor supplies g{frame.generation} as lease_scope_id.
- AssetAsyncCoordinator keys scene generation state by scene_id and handles by scene_id/scene_generation/consumer_id plus request identity; it does not know AppInstanceRef.

Evidence: runtime/presentation_asset_pipeline.py lines 83–107, 137–149, 161–180, 334–351; runtime/asset_async.py lines 55–62, 264–331, 347–379.

A concrete namespace collision is possible for two instances of the same application that publish the same scene_id at the same SceneGraph generation: both produce the same scene_key. The exact consequences depend on their asset requests/lease timing, but independent instance ownership is not represented and cannot be proven. This is classified as a confirmed identity-scope collision, with downstream lease interference requiring targeted tests in a future authorized implementation slice.

### 2.6 Existing tests and coverage

- Lifecycle tests verify exact AppInstanceRef export, owner generation, monotonic lifecycle events, STOPPING/STOPPED ordering, FAILED publication, event-journal gap and retained-record backpressure.
- Adapter tests verify exact identity, owner/generation fencing, contiguous event application and conflicting replay rejection.
- Presentation tests verify application_id-keyed submission, preparation reservations and lease behavior; no AppInstanceRef-aware Presentation API exists.
- Integration harness tests exercise lifecycle-to-WindowManager propagation and application_id presentation handoff.
- No existing selected test proves independent presentation/LKG/reservation/asset scopes for two live AppInstanceRefs with the same application_id.

No tests were run in A3.4; this is a static coverage inventory only.

## 3. Findings and classification

| ID | Finding | Classification | Confidence / consequence |
|---|---|---|---|
| A3.4-F01 | GraphApplicationSupervisor already issues exact AppInstanceRef and lifecycle events; multiple same-application instances are allowed. | Confirmed capability | High; reusable authority, but not frame authority. |
| A3.4-F02 | No trusted frame publisher binds AppInstanceRef to immutable SceneFrame and assigns per-instance frame_source_revision. | Confirmed integration gap | High; canonical frame key cannot currently be produced. |
| A3.4-F03 | SceneFrame.generation is SceneGraph mutation count, not per-instance publication revision. | Confirmed semantic mismatch | High; cannot substitute for frame_source_revision. |
| A3.4-F04 | PresentationSupervisor dictionaries, reservation tokens, polling, LKG and close API are application_id-keyed. | Confirmed structural blocker | High; same-app concurrent instances collapse into one presentation identity. |
| A3.4-F05 | SpatialIntegrationHarness handoff checks any eligible projection by application_id and submits by application_id. | Confirmed ambiguity | High; cannot prove the submitted frame belongs to the selected AppInstanceRef. |
| A3.4-F06 | PreparedFrameAssets and AssetAsync scene scope omit AppInstanceRef/frame_source_revision. | Confirmed identity gap | High; exact resource ownership cannot be proven. |
| A3.4-F07 | Same application_id + scene_id + SceneGraph generation yields the same legacy asset scene_key across instances. | Confirmed namespace collision; downstream effect unverified | High for key equality; impact requires future concurrency tests. |
| A3.4-F08 | Lifecycle terminal states reach WindowManager through the harness but are not consumed by Presentation to invalidate exact-instance frames/reservations. | Confirmed propagation gap | High; stopped/failed app presentation can remain until a separate app_id close path. |
| A3.4-F09 | Lifecycle source owner is not injected with the A2.6 shared freshness Gate. | Confirmed cross-owner readiness gap | High; current lifecycle/frame mutation cannot participate in A3.3 bundle linearization. |
| A3.4-F10 | No selected test covers two same-application AppInstanceRefs through independent frame submission, prepared assets, promotion, close and late callback. | Coverage gap | High; required for future acceptance. |
| A3.4-F11 | GraphApplicationSupervisor retains terminal records in a bounded 256-entry table and backpressures later starts when full. | Accepted existing limitation / future lifecycle capacity decision | High; do not silently change retention during identity work. |

## 4. Required future design and implementation gates

Before AppInstance/frame identity can be accepted:

1. Introduce a trusted frame publication authority that receives AppInstanceRef from the lifecycle owner, never from app payload; it issues immutable frame envelopes and per-instance strictly increasing uint64 frame_source_revision.
2. Keep SceneGraph generation as scene-local change identity. Do not overload it as frame publication revision.
3. Define exact lifecycle revocation semantics: STOPPING/FAILED/STOPPED prevent new frame acceptance; invalidate pending reservations immediately; retire in-flight resources only after callback/read tokens release; replacement AppInstanceRef never inherits old frames or leases.
4. Refactor Presentation state maps, submission, snapshot, LKG, reservation, polling, unhealthy state and close APIs to exact AppInstanceRef / frame identity. Preserve application_id only as a legacy adapter that rejects zero/multiple live matches and never selects arbitrarily.
5. Carry the exact selected AppInstanceRef through SpatialIntegrationHarness handoff; require exactly one exact projection/window binding where a window is required. Do not resolve by application_id.
6. Bind PreparedFrameAssets and asset scene namespace to exact AppInstanceRef + frame_source_revision. Ensure same-application instances cannot share a scene-generation slot accidentally.
7. Add shared Gate participation for lifecycle/frame publication and every relevant state mutation, respecting A3.3 short critical-section and callbacks-outside-lock rules.
8. Add tests for same application_id with at least two live AppInstanceRefs, independent frame revisions, out-of-order submissions, lifecycle stop/fail/restart, late begin/poll callbacks, resource release, namespace isolation, ambiguous legacy calls and stale old-generation results.

The exact implementation allowlist must be proposed only after a separate A3.4 implementation-readiness review. This A3.4 static review does not authorize source or test changes.

## 5. Recommended next sequence

1. **W4.15-A3.5 — Shell Visual Catalog & System Visual Authority Static Scope Review** (static review only; proposed, pending separate authorization). This is the next dependency-ordered review from A3.3 and can inspect its own producer/authority boundary without claiming AppInstance/frame integration is ready.
2. A3.6 — frame-bound asset/glyph resource static readiness review.
3. A3.7 — CompositionBundle, InteractionScene/SemanticTree/Privacy and aggregate admission static readiness review.
4. A3.8 — cross-domain integration readiness review. Only after A3.8 may a bounded multi-surface CPU compositor implementation allowlist be proposed.

A3.5 must retain A3.4's findings as unresolved prerequisites. No parallel Runtime implementation is authorized.

## 6. Explicit boundaries and validation

- No Runtime/test source changed.
- No tests, py_compile or broad pytest run.
- No Shell catalog implementation, Glyph work, multi-surface compositor implementation, display backend, hardware, driver, kernel or VM operation.
- No commit/push/reset/rebase/checkout/clean/history rewrite.
- Existing A2.6 Runtime/test changes remain untouched and uncommitted.
- Documentation validation: git diff --check; exactly one global NEXT candidate; Runtime/test status unchanged from the pre-A3.4 baseline.

**A3.4 closure:** ACCEPTED as static review. Lifecycle identity source exists; frame publication and Presentation/asset identity integration remain NOT READY. Sole proposed next: W4.15-A3.5 Shell Visual Catalog & System Visual Authority Static Scope Review, pending separate authorization.
