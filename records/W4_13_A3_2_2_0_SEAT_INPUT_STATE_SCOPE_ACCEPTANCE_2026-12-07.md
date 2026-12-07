# W4.13-A3.2.2.0 — SeatInputStateOwner Scope Review Acceptance

**Decision:** ACCEPTED — static/API scope only  
**Date:** 2026-12-07  
**Runtime/test changes:** none  
**Tests:** not run (documentation-only scope review)  
**Hardware/OS access:** NOT AUTHORIZED

## Reviewed evidence

Inspected the current input/1 event payloads, input/2 `SeatRef`, `InputStateResync`, `ModalityBaseline`, `InputStateResyncReceipt` and `InputStreamCancellationV2`; A2.1 `InputRouter` stream/capture/replay/queue behavior; A3.2.1 projection and its 100 ms same-clock wheel pointer-sample constraint; and existing input contract tests.

## Decisions frozen

- SeatInputStateOwner is the sole owner of per-device held-state contributions and per-seat aggregate key/button/contact state, modality baseline validity, pointer samples, state-loss resync and state receipts. It does not route, focus, hit-test, authenticate providers or call other owners.
- Device modality membership must be explicit because `DeviceRef` has no capability inventory. A newly registered participant starts UNKNOWN and blocks only its declared modality until a complete baseline arrives.
- Seat aggregate keys/buttons are unions of complete per-device contributions. A release on one device cannot clear another device's hold. Aggregate modality COMPLETE requires at least one participant and every participant COMPLETE; no participants means UNKNOWN.
- Touch contact identity includes exact device, contact ID and stream generation. Current string-only `ModalityBaseline.active_items` cannot restore exact live touch stream generations; non-empty COMPLETE touch baselines are therefore rejected. UNKNOWN or COMPLETE-empty are allowed.
- Any accepted resync clears all declared modality contributions and pointer samples first; only supplied COMPLETE baselines restore state. Omitted modalities remain UNKNOWN. Pointer button baseline does not restore pointer position; a fresh pointer event is required.
- Per-device event sequence high-water/replay receipts are required for state-contribution integrity, independently of Router replay admission. Sequence gaps fence state and require explicit resync; no event from the gap is applied.
- Wheel pointer sample lookup is exact-mapping, same-clock, strictly prior, at most 100 ms old, and deterministically tie-broken; cross-clock comparisons are forbidden.
- Exact generations, no partial mutation on failure/backpressure, bounded immutable snapshots/receipts, one owner lock with no callbacks or cross-owner lock nesting.

## Implementation allowlist

A3.2.2.1 may add only:
- `runtime/seat_input_state.py`
- `tests/test_seat_input_state.py`

It may update the matching docs/status/plan/acceptance indexes. It must not change shared input/spatial contracts, A2.1 InputRouter, A3.2.1 projection, FocusPolicy/Shell/WM/DisplayMapping, adapters, InteractionSceneOwner, Device Broker, platform or hardware paths. If the touch baseline limitation proves unacceptable, stop for a separate shared-contract review.

Detailed API proposal, exact semantics, hard capacities, locking, acceptance matrix and exclusions are frozen in `docs/SEAT_INPUT_STATE_OWNER_SCOPE.md`.

## Verification and next

This was a static/API review; no runtime/test files changed and no test result is claimed. `git diff --check` is the only mechanical validation for this documentation slice.

**NEXT = W4.13-A3.2.2.1 — SeatInputStateOwner synthetic reference owner.**
