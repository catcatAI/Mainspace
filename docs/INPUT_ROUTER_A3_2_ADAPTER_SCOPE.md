# W4.13-A3.2.0 — Typed Input Owner-Adapter Scope Review

**Decision:** ACCEPTED — adapter architecture, compatibility boundary and staged allowlists only  
**Date:** 2026-12-07  
**Prerequisites:** W4.13-A3.0, A3.1 and A3.1.1 ACCEPTED; W6.1-R1 Input research ACCEPTED  
**Runtime/test changes:** none in this slice  
**Provider/backend:** deterministic synthetic providers only  
**Hardware/OS access:** NOT AUTHORIZED

## 1. Purpose and result

This review determines how the accepted input/2 and spatial/1 contracts can eventually feed the existing bounded A2.1 `InputRouter`, and whether the first adapter wave is ready to implement.

**Decision: do not make A2.1 consume input/2 directly, and do not silently down-convert input/2 into input/1.** Keep `runtime/input_router.py` and its input/1 API frozen as the compatibility routing owner. Add a separately versioned, typed compatibility-projection contract and preserve the full input/2 evidence beside every projected input/1 decision. The projection is an explicit, validated boundary—not a lossy cast.

The review also finds that two upstream reference owners required by the first wave do not yet exist: `SeatInputStateOwner` and `InteractionSceneOwner`. A3.1.1 defined their neutral data contracts, not their owner behavior. Therefore the adapter implementation itself is not yet authorized. The work is split into four bounded implementation slices below.

## 2. Current API inventory

### 2.1 InputRouter A2.1

`runtime/input_router.py::InputRouter.accept(event, decision)` accepts only:

- input/1 `InputEvent` and local input-router `InputRoutingDecision`;
- local `RouteClass` / `DecisionOutcome` values;
- legacy A2.1 local `InteractionTargetRef(owner_id, target_id, owner_generation)`; this third field is target-owner generation, not spatial target-object generation;
- optional exact `DisplayMappingRef`, `mapping_revision`, `shell_scope_id`, `shell_scope_generation`, and one `source_revision`.

It owns per-device replay/sequence validation, stream lifecycle, queue/backpressure, capture lease storage and bounded receipts. It does not own focus, seat aggregation, geometry, hit testing, capture-grant authority, provider authentication or source snapshot collection.

Its freshness ledger stores `decision.source_revision` under `decision.target.owner_id` and compares later decisions against that value. Therefore this field is semantically a target-owner revision in A2.1, not a generic decision-builder revision. Input/2 `provenance.decision.revision` MUST NOT be copied into this field unless the decision owner is exactly the target owner and the revision domain is explicitly identical. In normal cross-owner routing they are distinct.

The local target type is structurally different from spatial/1 `InteractionTargetRef`: it has no target-kind field. Existing callers/tests construct it with three positional fields. Replacing it or changing its constructor in this work would break the accepted A2.1 compatibility surface.

### 2.2 Input/2 and spatial/1 gaps relevant to projection

Input/2 already binds the event to SeatRef, provider/device/seat generations, source sequence, Shell transaction, WindowManager, FocusPolicy, DisplayMapping, scene and policy revisions. However, it does not yet carry every field required by A2.1:

1. `InputRoutingDecisionV2` has no A2.1 `RouteClass` equivalent.
2. It has no explicit `shell_scope_id` or the FocusScope's inner `scope_generation`. `InputDecisionProvenance.focus_scope` is an owner stamp: its generation is the Shell owner generation, not `FocusScopeSnapshot.scope_generation`.
3. It does not carry the target owner's own source revision. The generic target has owner ID/generation, while A2.1 freshness also needs that owner's revision.
4. It does not carry A2.1's explicit `mapping_revision` as a routing field, although the provenance has the DisplayMapping revision.
5. The decision and event must be joined and checked by the adapter: event ID is not part of the provenance vector itself.
6. A3.1.1's generic target kind is not representable in the local A2.1 target. The kind must remain available in the v2 evidence and compatibility projection; it must never be guessed from IDs.

The current `FocusPolicySnapshot` exports its consumed WindowManager stamp, but its `scope_generation` field is the Shell owner generation and it does not export the inner FocusScope ID/generation. A coherent adapter must read the exact `ShellCompositionSnapshot.focus_scope` and compare its owner/generation/revision with the FocusPolicy snapshot; it must not reinterpret the FocusPolicy field as the modal-scope generation.

### 2.3 Missing upstream owners

Static runtime inventory confirms there is no canonical `SeatInputStateOwner`, no `InteractionSceneOwner`, no input modality adapter module, and no OS `InputDeviceBroker`/libinput adapter. A3.1.1 only added their shared data contracts. Existing Shell composition provides window projections, not generic z-order/input-region/occlusion geometry or trusted Composer hit regions.

## 3. Chosen compatibility architecture

### 3.1 Explicit projection record

The accepted A3.2.1 contract is implemented in `runtime/input_adapter_contracts.py` and tested in `tests/test_input_adapter_contracts.py`; see `records/W4_13_A3_2_1_INPUT_ROUTER_PROJECTION_ACCEPTANCE_2026-12-07.md`. It binds, immutably:

- the exact `InputEventEnvelopeV2`;
- the exact `InputRoutingDecisionV2`;
- the target-owner `OwnerRevisionStamp` used for A2.1 target freshness;
- the exact Shell FocusScope ID and inner scope generation, with its owner/generation/revision stamp;
- the route semantic (KEYBOARD_FOCUS, POINTER_HIT, CAPTURED_POINTER, WHEEL_HIT, TOUCH_HIT);
- exact generic `InteractionTargetRef` including kind, or an explicit no-target adapter result;
- the exact mapping identity/revision when the modality is spatial;
- a validated projection to the unchanged A2.1 target and decision fields.

The record validates event ID/sequence/provider/device/seat generations, target owner/generation, target-owner revision domain, Shell transaction/focus-scope coherence, mapping revision, route-kind/modality compatibility and outcome. A2.1 `source_revision` is populated only from the exact target-owner stamp. The decision authority revision remains separately preserved in the v2 decision provenance. Spatial evidence also binds the hit-test point to the event/seat/mapping; wheel requires a prior pointer sample in the same clock domain, no older than 100 ms.

For generic target kinds, the adapter copies owner_id and target_id, but obtains legacy A2.1 owner_generation only from the exact target-owner OwnerRevisionStamp.generation. The spatial target-object generation and kind remain unchanged in the immutable v2 projection/evidence receipt. source_revision comes only from target_owner.revision. No code may infer that a Shell surface or Composer region is a Window.

The projection contract is a compatibility envelope, not an authorization token. It cannot make a fake provider privileged or authorize a target action. Capture grant authority remains with the future trusted InteractionSceneOwner; A2.1 only stores a grant it is given.

### 3.2 A2.1 stays frozen

No `InputEvent`, `DeviceRef`, `InputRoutingDecision`, local target, `RouteClass`, `InputRouter.accept()` or `InputRouter` implementation changes are allowed in A3.2.1–A3.2.4 unless a later separately reviewed migration explicitly replaces the A2.1 contract. No implicit `InputEventEnvelopeV2 -> InputEvent` cast is permitted; the exact wrapped input/1 event is used only after the projection record has validated its provenance bindings.

### 3.3 Decision builder and snapshot coherence

Adapters are pure in-process consumers of immutable snapshots. A builder/adapter must not hold one owner lock while calling another owner. It reads the required snapshots separately, validates the complete provenance vector, then re-reads the relevant revision/high-water snapshots before publication. Use a small fixed retry bound (two collection attempts); if any owner changed or a source is missing, return typed DEFERRED/STALE without a target or Router delivery. No partial vector, best-effort fallback, cross-owner lock nesting or callback under the InputRouter lock.

## 4. First-wave route rules

| Route | Authoritative target source | Adapter rule | Capture / state rule |
|---|---|---|---|
| KEY | FocusPolicy `current_target` | Map only exact WINDOW or SHELL_SURFACE focus target to generic interaction target; verify FocusPolicy's consumed WM stamp and exact Shell focus scope against the same Shell transaction. | Requires known seat key baseline; no hit test. One upstream repeat source only. |
| POINTER | InteractionSceneOwner hit result | Fresh hit test on pointer BEGIN and uncaptured events; validate exact mapping, scene, Shell transaction, modality and input-region policy. | Only a trusted BEGIN hit may lead the InteractionSceneOwner to issue a capture grant. A2.1 stores that grant; pointer-down itself does not mint one. Captured UPDATE/END/CANCEL must bind the exact stream/lease. |
| WHEEL | InteractionSceneOwner hit result | Fresh hit test for every wheel event. | Never captured; no reuse of last pointer target. |
| TOUCH | InteractionSceneOwner hit result + SeatInputStateOwner contact state | Basic contact BEGIN/UPDATE/END/CANCEL only; exact contact/stream/device/seat generations. | No gestures. Contact target binding must remain stable for that contact generation; target/mapping/scene invalidation cancels the contact rather than retargeting mid-stream. |

Deferred: GESTURE, TEXT_COMPOSITION, ASSISTIVE, GAMEPAD/CONTROLLER, TABLET/PEN, SWITCH/LID/POWER and HID feature reports. They must not be coerced into the first-wave routes.

### 4.1 Repeat

Exactly one repeat authority per backend/seat. The adapter normalizes that source to `InputPhase.REPEAT`; duplicate repeat paths are rejected/suppressed before Router admission. InputRouter does not synthesize timers or repeats. If a fake provider emits repeat events, tests must prove duplicate source suppression and ordering.

### 4.2 State loss

An upstream gap/resync first fences the affected device streams/captures and applies an explicit `InputStateResync` to SeatInputStateOwner. It is never converted into ordinary key/button/touch delivery. Ordinary state-dependent delivery resumes only after a complete matching baseline; UNKNOWN remains fail-closed. A3.2.2 must define the seat-owner-to-InputRouter cancellation handoff without mutating A2.1's input/1 cancellation enum; a typed compatibility cancellation mapping is part of the projection boundary.

## 5. Required owner dependencies

### 5.1 SeatInputStateOwner

A bounded, deterministic, pure in-memory owner is required before KEY/TOUCH adapters can claim state correctness. It owns per-device contributions and seat aggregate key/button/contact state, binds SeatRef generation and device/provider generations, accepts complete/UNKNOWN baselines and explicit resync controls, and produces immutable snapshots/receipts. One device's release must not clear another device's still-active contribution. Unknown baseline fails closed. It performs no routing, focus selection or OS access.

### 5.2 InteractionSceneOwner

A bounded, deterministic, pure in-memory owner is required before POINTER/WHEEL/TOUCH adapters. It consumes exact Shell composition, WindowManager projection, DisplayMapping and trusted synthetic Shell/Composer interaction-surface descriptors. It owns generic geometry, z-order, input regions and occlusion; publishes exact immutable scene snapshots; performs deterministic hit tests; and is the only future source of synthetic capture grants. It does not mutate WindowManager, Shell, DisplayMapping or FocusPolicy. Production compositor surface discovery remains outside this work.

## 6. Staged implementation sequence and allowlists

### A3.2.1 — InputRouter compatibility projection contract

**ACCEPTED.** Added `runtime/input_adapter_contracts.py` and `tests/test_input_adapter_contracts.py`; 12 focused tests are included in the 248-pass combined regression. A2.1 projection preserves the full v2 evidence, target kind, exact Shell scope/mapping and target-owner source stamp. See the A3.2.1 acceptance record.

Contract contents: projection version, route semantic, target-owner source stamp, exact focus-scope ID/generation, exact event/decision join, mapping binding, typed projection outcome and bounded cancellation mapping. Keep the original v2 envelope/decision and generic target intact beside the legacy target/decision fields. Reject mismatched event IDs, source sequences, generations, target owner revisions, route/modality pairs, mapping refs/revisions, Shell scope and non-accepted target combinations.

No adapter class, owner implementation, `runtime/input_router.py` change, platform I/O or hardware operation.

### A3.2.2.0 — SeatInputStateOwner scope review

**Next slice.** Static/API review only. Freeze the owner API, state dimensions, bounded capacities, generation fencing, per-device contribution model, multi-device key/button aggregation, touch contact identity, complete/UNKNOWN baseline, upstream resync, disconnect/revoke semantics and deterministic receipts. No runtime implementation or InputRouter adapter.

### A3.2.2.1 — SeatInputStateOwner synthetic reference owner

**ACCEPTED — bounded in-process synthetic reference only.** Added runtime/seat_input_state.py and tests/test_seat_input_state.py. Final selected results: 26 focused owner tests, 123 combined input/router/contracts regression tests and 121 cross-owner regression tests passed. Non-empty COMPLETE touch baseline remains rejected because the shared baseline cannot preserve stream generation. The accidental unfiltered pytest/L5 test-boundary deviation is separately recorded in records/TEST_BOUNDARY_DEVIATION_2026-12-07_A3_2_2_1.md. No Router adapter or OS provider.

### A3.2.3.0 — InteractionSceneOwner scope review

**ACCEPTED — static/API/safety scope only.** See docs/INTERACTION_SCENE_OWNER_SCOPE.md and records/W4_13_A3_2_3_0_INTERACTION_SCENE_SCOPE_ACCEPTANCE_2026-12-07.md. The review found that WindowProjection and SceneGraph do not provide trusted global z-order/input regions/occlusion; ShellCompositionSnapshot exposes only surface_catalog_revision, not the actual trusted surface catalog; FocusScopeSnapshot is keyboard-only and cannot be reused as pointer/touch allowlist; NORMALIZED coordinates lack a complete mapping transform; and A3.2.1 currently conflates target-object generation with target-owner generation. First-wave hit testing is absolute DISPLAY_LOGICAL rectangular geometry only. No runtime/tests changed in A3.2.3.0.

### A3.2.3.1 — InteractionSceneOwner synthetic reference owner

**ACCEPTED — bounded in-process synthetic reference.** Implemented runtime/interaction_scene.py and tests/test_interaction_scene.py. 41 focused tests and 285 selected input/router/spatial/cross-owner regression tests passed. See docs/INTERACTION_SCENE_OWNER_ARCHITECTURE.md and records/W4_13_A3_2_3_1_INTERACTION_SCENE_OWNER_ACCEPTANCE_2026-12-07.md. No production Shell catalog producer, compositor, OS or hardware integration is claimed.

### A3.2.1.1 — Target owner/object generation projection correction

**ACCEPTED.** The spatial InteractionTargetRef.generation remains target-object generation. The projection validates owner ID and exact target-owner stamp separately: WINDOW uses provenance.window_manager; SHELL_SURFACE/COMPOSER_REGION use the exact Shell owner generation and Shell composition revision. The legacy A2.1 target.owner_generation is copied from target_owner.generation, while source_revision is copied from target_owner.revision. The original spatial target object generation and kind remain in the v2 projection sidecar. Deliberately mismatched object/owner generations are covered by tests. A2.1 InputRouter and shared runtime contracts are unchanged. See docs/TARGET_OWNER_GENERATION_PROJECTION.md and records/W4_13_A3_2_1_1_TARGET_OWNER_GENERATION_PROJECTION_ACCEPTANCE_2026-12-07.md.

### A3.2.2.2 — SeatInputStateOwner fence delivery/acknowledgement

**ACCEPTED.** Added bounded read_fences and acknowledge_fences with delivered high-water, exact emitted-fence prefix acknowledgement, safe reclamation, capacity recovery and post-shutdown draining. 31 focused SeatInputStateOwner tests and 291 selected input/router/spatial/cross-owner regression tests passed. Read/ack does not increment state revision; gaps in the state-fence epoch without emitted stream facts are not acknowledgeable. See docs/SEAT_INPUT_STATE_FENCE_DELIVERY.md and records/W4_13_A3_2_2_2_SEAT_INPUT_STATE_FENCE_DELIVERY_ACCEPTANCE_2026-12-07.md.

### A3.2.2.3 — DeviceRef/InputStreamRef generation high-water

**ACCEPTED.** Added non-evictable provider/device/stream identity high-water. Device generation survives disconnect, active replacement and seat-generation retirement; stream generation survives END/CANCEL/resync/revoke and is shared across POINTER/TOUCH. Provider-generation replacement uses a distinct exact ProviderRef key; ProviderRef fields including InputTrustClass are immutable within one generation (the trust class is descriptive, not authentication). Caps: 128 device identities and 256 stream identities; no eviction, fail-closed BACKPRESSURE. 41 focused SeatInputStateOwner tests and 301 selected input/router/spatial/cross-owner regression tests passed. See docs/SEAT_INPUT_STATE_GENERATION_HIGHWATER.md and records/W4_13_A3_2_2_3_DEVICE_STREAM_GENERATION_HIGHWATER_ACCEPTANCE_2026-12-07.md.

### A2.1.1 — InputRouter Input/2 cancellation fence

**ACCEPTED — additive Input/2 control path.** Added InputRouter.cancel_stream_v2(InputStreamCancellationV2) and cancellation_v2(stream), returning typed ReceiptStatus. Exact V2 reason and full SeatRef are retained separately from Input/1 StreamCancellation; UPSTREAM_STATE_LOSS is never mapped to OWNER_LOST/EXPLICIT. Exact stream capture and queued intents are fenced, pre-BEGIN cancellation blocks that stream generation, late old generations cannot cancel newer active streams, stale ingress controls are rejected, and bounded V2 history fails closed without FIFO eviction; acknowledge_cancellation_v2 reclaims only the full retained control object while preserving a compact generation/digest high-water for exact replay/conflict detection. Input/1 event/cancellation APIs remain unchanged. 30 focused InputRouter tests and 311 selected input/router/spatial/cross-owner regression tests passed. See docs/INPUT_ROUTER_OWNER_ARCHITECTURE.md and records/W4_13_A2_1_1_INPUT_ROUTER_V2_CANCELLATION_ACCEPTANCE_2026-12-07.md. Allowlist was limited to runtime/input_router.py and tests/test_input_router.py.

### A3.2.4.0 — First-wave adapter readiness review

**ACCEPTED — static readiness review; prerequisite subsequently resolved.** The review found the SceneOwner partial-commit gap. W4.13-A3.2.3.3 implemented the bounded prepare/preview/commit seam; W4.13-A3.2.4.1 then added the synthetic admission/commit coordinator. See docs/INPUT_ADAPTER_IMPLEMENTATION_SCOPE.md and the A3.2.3.3/A3.2.4.1 acceptance records.

### A3.2.4.1 — First-wave synthetic adapters

**ACCEPTED — bounded admission/commit coordinator.** runtime/input_adapters.py consumes validated projections and exact retained APPLIED state receipts, routes KEY/POINTER/WHEEL/basic TOUCH through unchanged InputRouter Input/1, commits pointer capture grants and touch bindings only after Router admission, and retains exact Input/2 cancellation facts until downstream reconciliation. It does not own focus/hit-test decision construction or provider authentication. 8 adapter tests; 335 selected regression tests. Full stream/fence failure matrix remains A3.3 test-only integration. Gesture/IME/assistive/controller/tablet/switch remain deferred.

### A3.3 — Integration acceptance

Test-only composition across the accepted owners/adapters and A2.1 InputRouter. No production orchestrator, OS input service or real hardware claim.

## 7. Provider and hardware boundary

A3.2.1–A3.2.4 use only deterministic fake/test providers and immutable synthetic snapshots. `InputTrustClass.OS_PROVIDER` remains a classification, not authentication. W6.11 adapter schemas and W6.12 Device Broker are separate packages; only W6.12 may later authenticate OS provider/device endpoint access. No `/dev/input`, `/dev/hidraw`, `/dev/uhid`, `/dev/uinput`, sysfs, ioctl, udev, logind, libinput, kernel, driver, firmware, VM or physical hardware action is authorized here.

## 8. Acceptance matrix

1. Preserve the complete A2.1 input/1 API and local target import/constructor compatibility.
2. Prove that v2 decision revision is not copied into A2.1 target-owner `source_revision`.
3. Bind exact v2 event and decision IDs/sequences/provider/device/seat generations.
4. Preserve target-object generation and typed kind in v2 evidence; project exact target-owner generation and revision separately to A2.1 owner_generation/source_revision.
5. Distinguish Shell owner generation from inner FocusScope ID/generation.
6. Map route semantics only to KEY/POINTER/WHEEL/basic TOUCH; reject deferred modalities.
7. Enforce exact mapping/scene/Shell transaction freshness and bounded fail-closed snapshot collection.
8. Keep seat aggregate and interaction scene as separate owners with independent tests.
9. Preserve upstream resync as control state; no fabricated user transitions.
10. Enforce one repeat authority and exact pointer capture grant/stream binding.
11. Fake providers only; no OS provider auth, backend or hardware.
12. Run focused projection/owner tests and explicit cross-owner regression at each later implementation acceptance.

## 9. Decision and next step

A3.2.0 is ACCEPTED as a static/API scope review only. A3.2.1 projection and A3.2.2.1 SeatInputStateOwner are ACCEPTED at bounded in-process reference maturity. A3.2.3.0 scope review and A3.2.3.1 InteractionSceneOwner are ACCEPTED; see docs/INTERACTION_SCENE_OWNER_SCOPE.md, docs/INTERACTION_SCENE_OWNER_ARCHITECTURE.md and their acceptance records. A3.2.3.1 provides exact Shell/DisplayMapping scene publication, target-owner stamp lookup, deterministic hit testing, separate spatial modal policy, pointer capture/touch bindings, typed scene/upstream fences, and acknowledged fence delivery; 41 focused tests and 285 selected input/router/spatial/cross-owner regression tests passed. It remains a synthetic in-process reference, not a production Shell catalog producer or compositor. The unique next slice is **W4.13-A3.3 — test-only integration acceptance**. A3.2.2.2 fence delivery/acknowledgement is ACCEPTED; A3.2.2.3 DeviceRef/InputStreamRef generation high-water is ACCEPTED; A2.1.1 lossless InputStreamCancellationV2 Router control is ACCEPTED; A3.2.4.0 readiness review is ACCEPTED; A3.2.3.2/A3.2.3.3 transaction seam and A3.2.4.1 bounded adapter coordinator are ACCEPTED; A3.3 integration remains NEXT. The A3.2.2.1 test-boundary deviation is separately recorded; no prohibited L5 tests are to be run on the daily host. This sequence prevents adapters from laundering incompatible revisions or pretending that an interaction-scene/seat owner already exists.
