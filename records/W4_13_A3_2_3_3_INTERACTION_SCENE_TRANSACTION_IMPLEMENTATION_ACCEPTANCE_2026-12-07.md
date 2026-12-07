# W4.13-A3.2.3.3 — InteractionSceneOwner Transaction Seam Implementation Acceptance

**Date:** 2026-12-07  
**Decision:** ACCEPTED — bounded in-process transaction seam  
**Allowlist:** runtime/interaction_scene.py, tests/test_interaction_scene.py

## Delivered

- Added frozen/slotted PointerCaptureGrantCandidate and TouchBindingCandidate.
- Added prepare_pointer_capture_grant() and commit_pointer_capture_grant(). Preparation leaves no grant published; commit checks exact owner identity/generation, scene revision, envelope and state receipt, then reruns current eligibility/capacity validation before publication.
- Added preview_pointer_capture() and commit_pointer_capture(). Preview preserves the exact stored grant and sequence; commit requires that exact grant and commits only after a fresh validation. UPDATE advances sequence; END/CANCEL removes.
- Added prepare_touch_binding() and commit_touch_binding(). Preparation leaves no binding published; commit revalidates the exact candidate context and current hit/target/capacity.
- Added preview_touch_binding() and commit_touch_binding_event(). Preview preserves the exact binding and sequence; commit requires that exact binding and commits only after fresh validation. UPDATE advances sequence; END/CANCEL removes.
- Preserved the existing issue_pointer_capture_grant(), resolve_pointer_capture(), bind_touch_begin() and resolve_touch_binding() atomic APIs.
- No shared contract, InputRouter, SeatInputStateOwner, FocusPolicy, Shell, WindowManager, DisplayMapping, platform or hardware files changed.

## Transaction implementation note

The prepare/preview methods reuse the existing proven validation methods while holding the SceneOwner's reentrant lock, then restore the exact prior binding map before releasing the lock. No other thread can observe the intermediate mutation; final owner state and revision are unchanged. Commit checks the exact candidate/observed immutable binding and repeats validation under the same owner lock before the committed state change. This is an externally atomic rollback seam, not yet a separately factored pure validation engine; the public API allows a later internal refactor without changing adapter call sites. No cross-owner lock nesting, callbacks, I/O or Router calls occur.

## Verification

- pytest -q tests/test_interaction_scene.py: **45 passed**.
- Selected regression across input adapter/contracts/router/seat-state/Shell/display/accessibility/integration: **270 passed**.
- py_compile for implementation and focused tests: passed.
- git diff --check: passed.

## Limits

This is a bounded in-process reference seam. It does not implement adapters, durable transactions, inter-process atomicity, device discovery, OS input, native backends, VM or hardware support. Router admission and exact Input/2 cancellation remain the adapter's cross-owner recovery path.

**Next:** W4.13-A3.2.4.1 — first-wave synthetic KEY/POINTER/WHEEL/basic TOUCH adapters.
