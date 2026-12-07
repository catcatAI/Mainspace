# W4.13-A3.3.1 — Interim Real-owner Integration Progress

**Date:** 2026-12-07  
**Status:** IN PROGRESS — not final A3.3 acceptance  
**Allowlist:** tests/test_input_pipeline_integration.py only

## Real-owner integration tests currently passing: 34

1. KEYBOARD: real SeatInputStateOwner complete baseline, exact event apply/retained receipt, validated keyboard-focus projection, SyntheticInputAdapter and InputRouter queue.
2. POINTER BEGIN: real SceneOwner hit test, target-owner stamp, exact spatial point evidence, Router queue admission, Router capture lease and SceneOwner grant commit.
3. POINTER UPDATE/END/CANCEL: read-only capture preview, Router-first sequence commit, exact sequence advancement and final lease/grant removal.
4. WHEEL: exact prior pointer sample/receipt, WHEEL hit-test modality, Router route; SeatInputStateOwner revision remains unchanged by WHEEL.
5. TOUCH BEGIN/UPDATE/END: real contact stream, stable target, exact binding sequence advancement and final removal after Router admission.
6. Device disconnect: real SeatInputStateOwner emits exact SeatStateFence; SceneOwner consumes it; Router accepts and acknowledges exact Input/2 cancellation; SeatInputStateOwner fence prefix is acknowledged only after downstream work.
7. Router queue BACKPRESSURE: no SceneOwner capture publication or revision change.
8. Scene revision race after non-mutating preparation: Router admission is followed by exact SceneOwner commit rejection, exact stream cancellation removes Router queue entry, and cancellation remains pending until explicit downstream reconciliation.

The pointer-BEGIN integration also verifies exact adapter replay does not repeat Router or SceneOwner commit, and changed decision content under the same event identity is rejected. The TOUCH CANCEL integration verifies the stream is retired and both the SceneOwner binding and Router live-stream state are cleared. UNKNOWN pointer baseline is rejected before Router/Scene mutation.

## Verification

- tests/test_input_pipeline_integration.py: **34 passed**; combined integration + adapter + router + SeatInputStateOwner focused tests: **113 passed**.
- Explicit selected input/adapter/contracts/router/seat-state/scene/Shell/display/accessibility/integration regression suite: **446 passed**.
- Selected py_compile and git diff --check passed.

9. Exact adapter replay is deduplicated; changed projection content under the same event identity is rejected.
10. POINTER CANCEL retires the exact SceneOwner capture and Router stream.
11. Mapping invalidation rejects the old projection before Router admission.
12. UNKNOWN pointer baseline fails closed before Router/SceneOwner mutation.
13. Receipt eviction: with a one-entry SeatInputStateOwner receipt ledger, a later accepted pointer event evicts the original receipt; attempting to route the old projection returns STALE before Router queue/capture or SceneOwner revision changes.

## Still open before A3.3 acceptance

- ~~Adapter pending-cancellation ledger capacity at the full real-owner composition boundary.~~ Covered by integration item 19.
- Stream-generation old-replay early rejection: dispositioned as an OPEN interface gap. SeatInputStateOwner keeps private non-evictable (DeviceRef, stream_id) → generation high-water but exposes no public read-only query; exact retained receipt validation alone cannot detect supersession. Test 18 proves exact cancellation compensation and final-state preservation, not early rejection. See records/W4_13_A3_3_1_STREAM_GENERATION_REPLAY_DISPOSITION_2026-12-07.md.
- ~~Touch binding commit failure injection beyond the covered scene-revision race.~~ Covered by integration item 20.
- Provider generation replacement is now rejected STALE before Router; Stream generation replay is only compensated after Router admission (see item 18), so early stale rejection remains an open cross-owner gap/disposition.
- Full-owner no-capture, modal and neutral route outcomes are now covered. Additional stale/capacity/fence permutations remain subject to the exact owner invariants.
- Verify owner revisions, queue/stream/capture state and fence cursors around each remaining failure.

No runtime/shared-contract changes were made for A3.3.1. Do not mark A3.3 accepted until the remaining matrix is covered or explicitly dispositioned.


## Additional failure/recovery coverage (this continuation)

14. Router cancellation control BACKPRESSURE: force the first exact cancellation submission to return BACKPRESSURE after a SceneOwner revision race. The adapter retains the exact cancellation; retry submits the unchanged fact, Router removes the admitted stream queue, and the cancellation remains retained until explicit downstream reconciliation and acknowledgement.
15. TOUCH BEGIN scene-revision race: publish a newer scene between non-mutating binding preparation and post-Router binding commit. The stale commit creates no touch binding; exact Router cancellation removes queued delivery/live stream and remains pending for reconciliation.

16. Device + Seat generation replacement: registering the newer DeviceRef and SeatRef through the real SeatInputStateOwner fences/removes the old device state and receipt; replaying the old projection returns STALE before Router or SceneOwner mutation.
17. Provider generation replacement: the real SeatInputStateOwner accepts the newer ProviderRef/DeviceRef generation, emits a fence and removes the old receipt; the old projection is rejected STALE before Router or SceneOwner mutation.
18. Stream generation replacement: complete POINTER END on generation 1, then BEGIN generation 2. A fresh adapter replaying the old, still-retained generation-1 receipt does not return STALE at the SeatState/adapter boundary: Router admits far enough for SceneOwner to reject the old stream and the adapter returns CANCEL_PENDING. Exact cancellation compensates the Router admission; final Router queue/capture stats and SceneOwner revision remain unchanged, and the generation-2 capture remains intact. This is a detected fail-closed compensation path, not proof of early stale rejection; retain as an A3.3 disposition item.
19. Adapter pending-cancellation capacity at full real-owner composition: a real scene revision race fills the adapter ledger (limit 1) with an exact pending cancellation. A second valid POINTER BEGIN on another stream returns BACKPRESSURE before Router admission and before SceneOwner revision/capture mutation; the first exact cancellation remains unchanged.
20. TOUCH binding commit failure injection: after real Router admission, inject a STALE result from the real SceneOwner commit seam. Adapter submits/retains the exact stream cancellation; Router queue/live-stream/capture state returns to zero, no touch binding is published, and SceneOwner revision remains unchanged.

21. Full-owner neutral projection: a real SeatInputStateOwner receipt and real projection are changed only in the typed routing decision to NEUTRAL; the adapter returns NEUTRAL without Router admission, SceneOwner revision change or capture publication.

Verification after item 24 (superseded by item 25 below): integration + adapter + router + SeatInputStateOwner focused suite **103 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **439 passed**; targeted `py_compile` and `git diff --check` passed. A3.3.1 remains IN PROGRESS; no runtime/shared-contract files were changed in this continuation.

22. Full-owner no-capture surface: catalog descriptors explicitly disallow capture. The real hit-test still resolves the surface and Adapter routes the event; Router has one queued delivery/live stream but zero captures, SceneOwner has no capture grants and its revision is unchanged.

23. Full-owner OS_MODAL surface: the real Shell modal descriptor and spatial InteractionInputScope admit the modal target. Pointer hit-test resolves the modal surface; Adapter routes it through Router without creating a pointer capture or mutating SceneOwner revision.

Historical verification after item 23: 23 integration tests; 102 combined integration/adapter/router/SeatInputStateOwner tests; 438 selected explicit regression tests. `py_compile` and `git diff --check` passed. A3.3.1 remains IN PROGRESS; stream-generation early stale rejection/disposition and remaining failure/fence permutations are not yet closed.


## Stream-generation disposition (this continuation)

Source inspection confirms _stream_generation_high is private and no public API exposes the exact (DeviceRef, stream_id) high-water to the Adapter. receipt() proves exact retained receipt identity only; snapshot() exposes active state, not retired generation history; read_fences() exposes emitted fence facts, not ordinary END→new BEGIN generation replacement. A later scoped interface review should design typed read-only validation and define query-vs-race semantics. A query can reject already-superseded replay before Router admission, while a replacement racing after the query still needs SceneOwner commit validation and exact Router cancellation compensation unless a safe reservation protocol is designed. No runtime/shared-contract changes were made. A3.3.1 remains IN PROGRESS.


24. SeatInputStateOwner stream-identity capacity (limit 1): after a real POINTER BEGIN has routed and captured, a second stream identity returns BACKPRESSURE at the real owner. Owner revision, Router queue/capture statistics, SceneOwner revision and the first stream capture remain unchanged; the rejected exact receipt is retained.

Verification immediately after item 24: integration **24 passed**; combined integration + adapter + router + SeatInputStateOwner **103 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression **439 passed**; targeted py_compile and git diff --check passed. A3.3.1 remains IN PROGRESS.


25. Exact fence replay idempotency across real owners: deliver the same device-disconnect SeatStateFence twice to InteractionSceneOwner, submit the same InputStreamCancellationV2 twice to InputRouter, repeat Router cancellation acknowledgement, and repeat SeatInputStateOwner fence-prefix acknowledgement. First applications succeed; exact replays return DUPLICATE; no scene revision or capture reappears; final Router queue/capture and SeatInputStateOwner fence ledger are empty.

Latest verification after item 25: integration **25 passed**; combined integration + adapter + router + SeatInputStateOwner **104 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression **440 passed**; targeted py_compile and git diff --check passed. A3.3.1 remains IN PROGRESS.


## Additional exact-provenance substitution coverage

26. A second valid APPLIED receipt from the same real SeatInputStateOwner, device and stream cannot be substituted for the exact receipt bound to an earlier projection. The adapter returns STALE before Router admission; queue/capture statistics, SceneOwner revision and capture grants remain unchanged.

Latest verification after item 26: integration + adapter + router + SeatInputStateOwner **105 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression **441 passed**; targeted `py_compile` and `git diff --check` passed. A3.3.1 remains IN PROGRESS; stream-generation early stale rejection remains an explicitly dispositioned interface gap, and remaining failure/fence permutations still require review.


27. Invalid upstream SeatStateFence sequence: after a real device disconnect emits a fence, construct a contract-valid cancellation fact whose ingress sequence does not advance the captured stream. InteractionSceneOwner returns STALE without changing its revision or capture grant; Router queue/capture and cancellation ledger remain unchanged; SeatInputStateOwner retains the exact fence and its acknowledgement cursor remains at zero. Delivering the exact fence then clears the scene binding, submits and acknowledges the exact Router cancellation, and only then acknowledges/reclaims the SeatInputStateOwner fence.

Latest verification after item 27: integration + adapter + router + SeatInputStateOwner focused suite **106 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression **442 passed**; targeted `py_compile` and `git diff --check` passed. A3.3.1 remains IN PROGRESS; Stream-generation early stale rejection remains an explicitly dispositioned interface gap.


28. Reclaimed-fence replay: after the exact SeatStateFence has cleared the real SceneOwner binding, removed/acknowledged the Router cancellation and been acknowledged/reclaimed by SeatInputStateOwner, replay the exact old fence across all three owners. SceneOwner, Router cancellation submission/acknowledgement and SeatInputStateOwner prefix acknowledgement all return DUPLICATE; scene revision, Router stats, acknowledgement high-water and empty ledgers remain unchanged. This verifies anti-replay semantics survive payload reclamation, not only duplicate delivery while the original records are still retained.

Latest verification after item 28: integration **28 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **107 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression **443 passed**; targeted `py_compile` and `git diff --check` passed. A3.3.1 remains IN PROGRESS; Stream-generation early stale rejection remains an explicitly dispositioned interface gap.


29. Multiple stream fences and ordered prefix delivery: one real device holds both a routed POINTER capture and a second active TOUCH contact. Disconnect emits two ordered SeatStateFence facts. Reading only the first fence does not permit acknowledging the unread second fence. The first (unbound TOUCH) fence is reconciled as an exact no-op at SceneOwner, then cancelled/acknowledged at Router, after which only that exact SeatInputStateOwner prefix is reclaimed. The second POINTER fence is then read, clears the actual SceneOwner capture, removes/acknowledges the Router stream, and advances the remaining upstream prefix. Both records are reclaimed; no capture or queued delivery remains. This tests bounded fence reads, unread-prefix rejection, mixed bound/unbound stream handling and staged cross-owner acknowledgement.

Latest verification after item 29: integration **29 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **108 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression **444 passed**; targeted `py_compile` and `git diff --check` passed. A3.3.1 remains IN PROGRESS; Stream-generation early stale rejection remains an explicitly dispositioned interface gap.


30. Real-owner SceneOwner fence-ledger capacity failure: compose a real pointer capture and a real touch binding, then configure the SceneOwner fence ledger to hold only one record. Shutdown would need to fence both live streams, so it returns BACKPRESSURE. The test verifies atomic failure: owner revision and scene snapshot remain unchanged, both pointer and touch bindings remain intact, no partial SceneOwner fence is emitted, and Router queue/capture statistics are unchanged. This proves capacity exhaustion cannot partially retire the spatial owner or silently drop one stream's cancellation obligation.

Latest verification after item 30: integration **30 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **109 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression **445 passed**; targeted `py_compile` and `git diff --check` passed. A3.3.1 remains IN PROGRESS; Stream-generation early stale rejection remains an explicitly dispositioned interface gap.


31. Real SeatInputStateOwner device-disconnect fence-ledger capacity failure: compose an active pointer stream and active touch contact on one real device, with a real SceneOwner pointer capture and touch binding, then constrain the upstream SeatInputStateOwner fence ledger to one record. Exact device disconnect requires two stream fences and returns BACKPRESSURE. The test verifies the complete SeatInputStateSnapshot, owner revision, fence generation, acknowledgement high-water and empty fence payload ledger remain unchanged; the device contribution remains active; both SceneOwner bindings and revision remain intact; and Router queue/capture statistics remain unchanged. This verifies that upstream device revocation cannot proceed when the owner cannot retain every downstream cancellation obligation.

Latest verification after item 31: integration **31 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **110 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression **446 passed**; targeted `py_compile` and `git diff --check` passed. A3.3.1 remains IN PROGRESS; Stream-generation early stale rejection remains an explicitly dispositioned interface gap.


32. Router cancellation acknowledgement BACKPRESSURE after downstream reconciliation: force a real SceneOwner revision race after Router admission so the Adapter submits the exact cancellation and Router removes the queued delivery/live stream. Inject one BACKPRESSURE response at the Router cancellation-acknowledgement seam. The Adapter must return failure without reclaiming its exact pending cancellation; Router must retain the same cancellation fact. A second acknowledgement attempt succeeds without changing or resubmitting the cancellation fact, then both Router and Adapter ledgers are empty. This proves acknowledgement failure is recoverable and the accepted-state marker supports an ack-only retry.

Latest verification after item 32: integration **32 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **111 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression **447 passed**; targeted py_compile and git diff --check passed. A3.3.1 remains IN PROGRESS; Stream-generation early stale rejection remains an explicitly dispositioned interface gap.


33. Upstream SeatInputStateOwner fence-prefix acknowledgement BACKPRESSURE after downstream reconciliation: inject one transient failure at the final upstream acknowledgement seam after the exact SeatStateFence has already cleared the real SceneOwner binding and the Router cancellation has been accepted and acknowledged. The failed upstream acknowledgement retains the exact fence and leaves the acknowledgement high-water unchanged. Retrying the same fence through SceneOwner and Router returns exact DUPLICATE results; the upstream acknowledgement then succeeds and reclaims the prefix. This tests orchestration retry/idempotency, not a claim that SeatInputStateOwner independently verifies downstream owners.

Latest verification after item 33: integration **33 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **112 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression **448 passed**; targeted `py_compile` and `git diff --check` passed. A3.3.1 remains IN PROGRESS; Stream-generation early stale rejection remains an explicitly dispositioned interface gap.


34. Router cancellation submission BACKPRESSURE between SceneOwner fence cleanup and upstream acknowledgement: the exact SeatStateFence first clears the real SceneOwner binding, but the Router temporarily cannot retain the cancellation. The upstream fence remains unacknowledged and retained; Router still has the live queued stream/capture and no cancellation fact. On retry, SceneOwner returns DUPLICATE for the already-applied exact fence, Router accepts and acknowledges the exact cancellation, and only then SeatInputStateOwner reclaims the fence prefix. This verifies that a partial downstream stage cannot advance the upstream acknowledgement cursor.

Latest verification after item 34: integration **34 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **113 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression **449 passed**; targeted `py_compile` and `git diff --check` passed. A3.3.1 remains IN PROGRESS; Stream-generation early stale rejection remains an explicitly dispositioned interface gap.
