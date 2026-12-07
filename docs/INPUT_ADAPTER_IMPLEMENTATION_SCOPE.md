# W4.13-A3.2.4.0 — First-wave Input Adapter Readiness Review

**Decision:** ACCEPTED — static readiness review only; adapter implementation is blocked pending owner transaction APIs  
**Date:** 2026-12-07  
**Current global ordering:** plans/MAINSPACE_MASTER_EXECUTION_PLAN.md  
**No runtime/test changes in this review**

## 1. First-wave boundary

The first adapter wave remains KEY, POINTER, WHEEL and basic TOUCH only. It composes already accepted in-process reference owners and the explicit input-router-projection/1 compatibility projection. It uses immutable synthetic provider/source facts only.

It does not add provider authentication, Device Broker, OS input discovery, libinput/evdev/HID, hardware, persistence, IPC, production orchestrator, gesture, text/IME, assistive input, gamepad/controller, tablet/pen, switch or power input.

## 2. Existing usable contracts and owners

- Input/2: exact InputEventEnvelopeV2 and InputRoutingDecisionV2 with provenance vector, exact SeatRef, provider/device identity and source sequence.
- Projection: InputRouterCompatibilityProjection validates the exact event/decision join, Shell snapshot/focus scope, target-owner stamp, target kind, mapping and spatial evidence, then produces unchanged A2.1 InputRoutingDecision.
- SeatInputStateOwner: register_device, apply_event, apply_resync, snapshot, receipt, latest_pointer_for_wheel, disconnect/revoke and typed SeatStateFence delivery/acknowledgement.
- InteractionSceneOwner: immutable scene snapshot, hit_test, pointer capture grant, pointer capture resolution, touch BEGIN binding, touch binding resolution, upstream state-fence application and acknowledged scene fences.
- InputRouter: unchanged Input/1 event path plus accepted additive Input/2 cancel_stream_v2/cancellation_v2/acknowledge_cancellation_v2 control path.

## 3. Route-by-route flow

### KEY

1. Validate exact input/2 envelope and current SeatRef/provider/device profile.
2. Apply the event to SeatInputStateOwner; only APPLIED or exact replay with the original APPLIED receipt may proceed.
3. Read FocusPolicySnapshot and exact ShellCompositionSnapshot; verify FocusPolicy's consumed WindowManager stamp and the exact Shell FocusScope.
4. Build KEYBOARD_FOCUS decision; Composer subregions are not keyboard focus targets.
5. Validate InputRouterCompatibilityProjection and submit its unchanged Input/1 event/decision to InputRouter.

UNKNOWN keyboard baseline fails closed. REPEAT is passed exactly once; the adapter never synthesizes repeat.

### POINTER

1. Apply the event to SeatInputStateOwner and obtain the exact APPLIED receipt.
2. For uncaptured BEGIN or ordinary uncaptured pointer events, hit-test the exact current InteractionSceneSnapshot and DisplayMapping.
3. For captured UPDATE/END/CANCEL, preview the exact capture binding and preserve the original target; do not re-hit-test/retarget.
4. Build spatial point evidence from the exact pointer event and exact seat-state owner stamp.
5. Submit the Router event before committing any mutating scene-owner sequence/binding transition.
6. For a capture-eligible BEGIN, acquire the scene grant and Router CaptureLease as a two-owner transaction. If either side cannot commit, cancel the exact Router stream through Input/2 and release the exact scene reservation. No partial grant may remain.

The current InteractionSceneOwner combines capture resolution with mutation of last_sequence and has no exact release/rollback method for a just-issued grant. This makes a Router BACKPRESSURE or grant failure capable of leaving scene state advanced or a dangling grant. A3.2.4 MUST NOT work around this by reaching into private dictionaries or fabricating cancellation facts.

### WHEEL

1. Apply the event envelope to the state owner only if the shared input event contract/profile permits the event; wheel does not create held-state or stream lifecycle.
2. Require an exact recent prior pointer sample from SeatInputStateOwner: same SeatRef generation, exact DisplayMappingRef, same clock domain, strictly earlier, no more than 100 ms old, not the wheel event itself.
3. Require a usable pointer-state snapshot; if the seat pointer baseline is UNKNOWN, return DEFERRED rather than hit-testing with an uncertain location.
4. Hit-test at the prior sample's coordinates and bind SpatialPointEvidence to the exact sample and SeatInputStateOwner stamp.
5. Route only as WHEEL_HIT; wheel never receives capture.

### TOUCH

1. Apply the exact BEGIN/UPDATE/END/CANCEL to SeatInputStateOwner; require the original APPLIED receipt.
2. BEGIN hit-tests exact coordinates and binds one stable target to exact InputStreamRef/contact generation.
3. UPDATE/END/CANCEL use the existing binding; never re-hit-test or retarget the active contact.
4. For mutating binding sequence advancement, submit the Router event first, then commit the exact scene-owner binding transition. If commit fails after Router admission, cancel the exact Router stream through Input/2.
5. The shared string-only ModalityBaseline still cannot restore non-empty touch contacts; after state loss only COMPLETE-empty can recover TOUCH.

## 4. Cross-owner transaction blocker

Current InteractionSceneOwner.resolve_pointer_capture() and resolve_touch_binding() validate and mutate last_sequence/removal in one call. If an adapter calls them to obtain a target before InputRouter.accept(), Router BACKPRESSURE leaves the scene owner believing an event was consumed even though Router did not consume it. If Router.accept() is called first, the adapter needs a read-only preview and a later exact commit to ensure the scene binding did not change between decision and publication.

Current issue_pointer_capture_grant() also publishes a scene grant before InputRouter.grant_capture() can succeed. There is no exact release API if the Router refuses the grant. Existing upstream SeatStateFence can clear a binding only when a genuine seat-owner fence exists; the adapter must not invent one.

Therefore add a separately reviewed InteractionSceneOwner transaction seam before A3.2.4:
- read-only preview for exact captured pointer and touch bindings;
- explicit commit that advances/removes the binding only for the exact event/receipt/scene/binding observed by preview;
- read-only pointer capture-grant preparation plus explicit commit after Router admission;
- exact release/rollback of an uncommitted or downstream-refused grant;
- typed results and bounded idempotency; no callbacks, no cross-owner calls, no private-state access.

This prerequisite is W4.13-A3.2.3.2. Its exact allowlist is runtime/interaction_scene.py and tests/test_interaction_scene.py. It does not change shared contracts or the accepted owner authority model.

## 5. Event sequencing and retries

SeatInputStateOwner is the canonical per-device state contributor and may have already accepted an event when Router queue admission returns BACKPRESSURE. The adapter must retry the same exact event identity and obtain the original APPLIED receipt from the bounded owner receipt ledger; it must not apply a second state transition or invent a replacement event. Router BACKPRESSURE/DEFERRED does not consume its device sequence.

If a scene commit fails after Router admission, use exact InputStreamCancellationV2 to remove the exact queued stream/capture. If cancellation returns BACKPRESSURE, the adapter must not acknowledge the upstream SeatStateFence; retry the exact control after capacity is reclaimed. Router cancellation facts must be acknowledged only after every downstream owner operation succeeds, then the SeatInputStateOwner fence prefix may be acknowledged.

For non-stream KEY/WHEEL, the adapter must preserve retry identity and avoid applying state twice. State receipt eviction is bounded; if the original receipt is no longer retained, the adapter must fail closed and request a baseline/reconciliation rather than inventing an APPLIED receipt.

## 6. Decision and failure mapping

- Complete baseline + valid exact target: ACCEPTED.
- No eligible spatial target / modal block: NEUTRAL, with no target.
- Missing pointer sample, UNKNOWN baseline, normalized coordinates without a defined transform, or owner snapshot race: DEFERRED.
- Stale owner/scene/mapping/generation or malformed provenance: STALE/REJECTED, no target.
- Capacity exhaustion at any owner: BACKPRESSURE; no partial cross-owner commit and no upstream fence acknowledgement.
- State loss: exact typed V2 cancellation; never synthesize Input/1 END/CANCEL or map UPSTREAM_STATE_LOSS to another reason.

## 7. Implementation boundaries

A3.2.4 after A3.2.3.2 may add only a small adapter module and its tests, with no changes to shared contracts, InputRouter Input/1 behavior, SeatInputStateOwner or FocusPolicy unless separately reviewed. Tests use deterministic fake providers, immutable snapshots and in-memory owners. Every test must assert owner revisions, receipts, queue contents, stream/capture bindings and fence acknowledgements around failure injection.

No real provider, OS, device node, driver, firmware, VM or hardware operation is authorized.

## 7. A3.2.4.1 implementation result

runtime/input_adapters.py and tests/test_input_adapters.py implement the bounded first-wave admission/commit coordinator. The caller supplies a validated immutable projection and exact retained APPLIED state receipt; the adapter checks the receipt against the provenance-bound SeatInputStateOwner ledger, prepares/reads the exact scene candidate before Router admission, then admits the unchanged Input/1 event/decision to InputRouter. It commits pointer capture grants and touch bindings only after Router admission; captured pointer and active touch transitions likewise commit only after admission. Exact completed adapter replays are retained in a bounded ledger and do not repeat downstream commits. WHEEL is stateless in SeatInputStateOwner, so it is bound to the exact retained APPLIED receipt for the prior pointer sample. Exact Input/2 cancellation facts remain pending until the caller explicitly confirms downstream reconciliation; the adapter never invents SeatStateFence records.

Verification: 8 adapter tests, 45 InteractionSceneOwner tests, 335 selected cross-owner/integration regression tests; py_compile and git diff --check passed. This is a transaction coordinator, not a complete decision/focus/hit-test engine. Caller-side resolution and the full stream/fence failure matrix remain for A3.3 test-only integration.
