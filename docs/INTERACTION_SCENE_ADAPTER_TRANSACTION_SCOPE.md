# W4.13-A3.2.3.2 / A3.2.3.3 — InteractionSceneOwner Adapter Preview/Commit

**Decision:** A3.2.3.2 static/API scope ACCEPTED; A3.2.3.3 implementation ACCEPTED  
**Date:** 2026-12-07  
**Implementation allowlist:** runtime/interaction_scene.py, tests/test_interaction_scene.py  
**Implementation result:** 45 focused tests; 270 selected cross-owner regression tests  
**Purpose:** remove cross-owner partial-commit risk before W4.13-A3.2.4.1 adapters

## 1. Problem statement

InteractionSceneOwner currently exposes:
- issue_pointer_capture_grant(): validates a pointer BEGIN and immediately stores a grant;
- resolve_pointer_capture(): validates a captured event and immediately advances/removes the grant;
- bind_touch_begin(): validates a touch BEGIN and immediately stores a contact binding;
- resolve_touch_binding(): validates a touch UPDATE/END/CANCEL and immediately advances/removes the binding.

These APIs are correct as single-owner operations, but they combine preview/validation with mutation. An adapter must also submit the corresponding event to InputRouter, whose bounded queue/capture admission can return BACKPRESSURE or reject. Calling the mutating scene method first can therefore advance scene state when Router did not consume the event. Calling Router first without a read-only scene preview can admit a delivery whose target/binding becomes stale before scene commit.

The first-wave adapter must not inspect private owner dictionaries, fabricate SeatStateFence values, or rely on cross-owner lock nesting.

## 2. New public value and API shape

All returned previews/candidates are frozen, slotted values and contain exact owner ID/generation, exact scene revision, exact stream/event identity, the observed immutable grant/binding and the derived HitTestResult. They are not authorization tokens; commit revalidates every field against current owner state.

### Pointer capture BEGIN

- prepare_pointer_capture_grant(envelope, state_receipt, hit_result) -> PointerCaptureGrantCandidate | CaptureGrantReceipt
  - validates exact pointer BEGIN, SeatInputStateReceipt, scene transaction, mapping, hit result, target eligibility and capacity;
  - returns an immutable PointerCaptureGrantCandidate (or a typed failure receipt);
  - MUST NOT mutate _pointer_grants or revision.
- commit_pointer_capture_grant(envelope, state_receipt, candidate) -> CaptureGrantReceipt
  - revalidates exact event/receipt/current scene/target/mapping/scope/capacity and deterministic grant identity;
  - stores only if the exact candidate is still valid;
  - returns ISSUED or typed STALE/REJECTED/BACKPRESSURE;
  - failure leaves owner state unchanged.

The existing issue_pointer_capture_grant() remains as a backward-compatible atomic single-owner API. Cross-owner adapters use the split API.

### Captured pointer UPDATE/END/CANCEL

- preview_pointer_capture(envelope, state_receipt) -> HitTestResult
  - exact read-only validation against the current stored InteractionCaptureGrant;
  - returns the bound target for the exact stream generation;
  - does not advance last_sequence or remove the grant.
- commit_pointer_capture(envelope, state_receipt, expected_grant) -> InteractionSceneReceipt
  - requires the exact immutable grant observed by preview;
  - revalidates current scene, mapping, target, seat, pointer ID, exact event/receipt and strictly increasing sequence;
  - UPDATE advances last_sequence; END/CANCEL removes the grant;
  - failure has no partial mutation.

The existing resolve_pointer_capture() remains a backward-compatible atomic single-owner wrapper.

### Touch BEGIN

- prepare_touch_binding(envelope, state_receipt, hit_result) -> TouchBindingCandidate | TouchBindingReceipt
  - validates exact touch BEGIN and fresh hit test;
  - returns an immutable TouchBindingCandidate (or a typed failure receipt);
  - does not store the binding.
- commit_touch_binding(envelope, state_receipt, candidate) -> TouchBindingReceipt
  - revalidates exact event/receipt/current scene/target/mapping/scope/stream and capacity;
  - stores only the exact still-valid candidate;
  - failure leaves owner state unchanged.

The existing bind_touch_begin() remains a backward-compatible atomic single-owner API.

### Touch UPDATE/END/CANCEL

- preview_touch_binding(envelope, state_receipt) -> HitTestResult
  - exact read-only validation against current binding;
  - preserves the original target, never re-hit-tests or retargets;
  - does not advance last_sequence or remove the binding.
- commit_touch_binding_event(envelope, state_receipt, expected_binding) -> InteractionSceneReceipt
  - requires the exact immutable binding observed by preview;
  - revalidates current scene, mapping, target, seat, contact/stream generation, exact event/receipt and strictly increasing sequence;
  - UPDATE advances last_sequence; END/CANCEL removes the binding;
  - failure has no partial mutation.

The existing resolve_touch_binding() remains a backward-compatible atomic single-owner wrapper.

## 3. Cross-owner ordering for A3.2.4.1

The adapter uses optimistic two-phase composition; it never holds a SceneOwner lock while calling InputRouter.

### Pointer BEGIN with capture

1. SeatInputStateOwner applies the exact event and returns APPLIED.
2. InteractionSceneOwner hit-tests and prepares a capture grant (no mutation).
3. Adapter builds and validates InputRouterCompatibilityProjection.
4. InputRouter.accept() admits the event.
5. InputRouter.grant_capture() admits the exact lease.
6. InteractionSceneOwner commits the exact prepared grant.
7. If step 5 or 6 fails after Router admission, cancel the exact stream with InputStreamCancellationV2 and do not acknowledge upstream fences. Scene state is not committed on failure.

A non-capture-eligible surface may still receive ordinary POINTER_HIT delivery if the route policy allows; no capture grant is fabricated.

### Captured pointer UPDATE/END/CANCEL

1. Preview exact capture binding (read-only).
2. Build projection from that exact target.
3. InputRouter.accept() with CAPTURED_POINTER.
4. Commit the exact expected grant.
5. If commit fails after Router admission, cancel the exact Router stream through Input/2; the failed commit leaves scene state unchanged.

### Touch BEGIN

1. SeatInputStateOwner applies the exact event.
2. Scene hit-tests and prepares the exact contact binding (read-only).
3. InputRouter.accept() with TOUCH_HIT.
4. Commit the exact prepared binding.
5. If commit fails, cancel the exact Router stream through Input/2.

### Touch UPDATE/END/CANCEL

1. Preview the exact binding (read-only).
2. Build projection from the stable bound target.
3. InputRouter.accept() with TOUCH_HIT.
4. Commit the exact expected binding.
5. If commit fails, cancel the exact Router stream through Input/2.

WHEEL and KEY do not mutate InteractionSceneOwner binding state and do not use this two-phase API.

## 4. Invariants

- Preview is side-effect free: no owner revision, binding, capture grant, sequence or fence changes.
- Commit requires exact owner generation, scene revision, SeatRef, DeviceRef, InputStreamRef, event ID/sequence, receipt and expected immutable binding/grant.
- A stale preview cannot commit after scene publication, target retirement, mapping replacement, seat change, stream replacement or a newer event.
- Failed commit never partially advances sequence or removes a binding.
- Commit is single-owner only: no Router/SeatInputStateOwner callback, I/O, await or cross-owner call under lock.
- Existing atomic resolve/issue/bind methods remain source-compatible and preserve their existing behavior.
- No shared contract or Input/1 ABI change.
- Candidate/preview objects are bounded by existing active-binding limits; no unbounded history is introduced.

## 5. Acceptance matrix

1. Preview pointer/touch binding leaves owner revision and binding values unchanged.
2. Exact candidate/grant commit succeeds once and updates the expected sequence.
3. Changed event ID/sequence/stream/seat/mapping/scene/target/owner generation rejects with no mutation.
4. Stale candidate after scene publication or mapping invalidation cannot commit.
5. Duplicate active stream/cross-modality binding and capacity exhaustion fail without partial state.
6. Pointer UPDATE advances only after commit; END/CANCEL removes only after commit.
7. Touch UPDATE advances only after commit; END/CANCEL removes only after commit.
8. Existing issue/resolve/bind convenience APIs retain current behavior.
9. Focused and selected cross-owner regressions pass; no shared contracts, InputRouter, SeatInputStateOwner or platform code changes.

## 6. Explicit non-goals

No automatic cross-owner transaction manager, durable two-phase commit, persistence, callbacks, IPC, provider authentication, compositor integration, production input service, device discovery, OS access, VM or hardware testing. If Router admits an event and scene commit subsequently fails, the adapter uses the already accepted exact Input/2 cancellation control and leaves upstream state reconciliation to SeatInputStateOwner's typed baseline/fence path.


## 7. A3.2.3.3 implementation result

Implemented only the two-file allowlist. Added frozen/slotted PointerCaptureGrantCandidate and TouchBindingCandidate; prepare APIs validate through the existing atomic path while holding the owner lock, then restore the exact prior binding map before releasing the lock. Thus no intermediate proposal is observable and owner revision/final binding state remain unchanged. Commit checks exact owner ID/generation, current scene revision, envelope and state receipt, then re-runs the original validation before publishing the deterministic candidate.

Pointer/touch preview APIs similarly run the legacy resolver under the owner lock and restore the exact prior grant/binding map before releasing it. Commit requires the exact observed immutable grant/binding, repeats validation, and only then advances sequence or removes on END/CANCEL. This is externally side-effect-free under the single-owner lock, but it is an implementation-level rollback seam rather than a separately factored pure validation engine; a later refactor may replace the internal rollback technique without changing the public API. Legacy atomic APIs remain unchanged.

Verification: tests/test_interaction_scene.py **45 passed**; selected input/adapter/contracts/router/seat-state/Shell/display/accessibility/integration regression **270 passed**; targeted py_compile and git diff --check passed. No shared contracts, Router, SeatInputStateOwner, Shell, WindowManager, DisplayMapping or hardware changes.
