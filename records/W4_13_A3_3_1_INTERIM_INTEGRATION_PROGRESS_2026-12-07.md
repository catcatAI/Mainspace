# W4.13-A3.3.1 — Interim Real-owner Integration Progress

**Date:** 2026-12-07  
**Status:** IN PROGRESS — not final A3.3 acceptance  
**Allowlist:** tests/test_input_pipeline_integration.py only

## Real-owner integration tests currently passing: 51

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

- tests/test_input_pipeline_integration.py: **51 passed**; combined integration + adapter + router + SeatInputStateOwner focused tests: **130 passed**.
- Explicit selected input/adapter/contracts/router/seat-state/scene/Shell/display/accessibility/integration regression suite: **466 passed**.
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


35. Second stream fence Router BACKPRESSURE with an already acknowledged earlier prefix: on a real device with active POINTER capture and TOUCH contact, process and acknowledge the first ordered TOUCH fence. The second POINTER fence clears the real SceneOwner capture, but its first Router cancellation submission is injected as BACKPRESSURE. The upstream acknowledgement high-water remains exactly at the first fence; the second exact fence remains retained, and Router still owns the queued/captured pointer stream. Retrying the same fence returns SceneOwner DUPLICATE, Router accepts and acknowledges the exact cancellation, and only then the upstream prefix advances and reclaims the second fence. This verifies a later stream's partial failure cannot roll back or skip the earlier prefix, and cannot prematurely reclaim the later obligation.

Latest verification after item 35: integration **35 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **114 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression **450 passed**; targeted py_compile and git diff --check passed. A3.3.1 remains IN PROGRESS; Stream-generation early stale rejection remains an explicitly dispositioned interface gap.


36. Fence batch-read replay and cursor boundary: with a real device holding active POINTER and TOUCH streams, disconnect emits two ordered fence facts. Reading the first one-entry batch, replaying the same acknowledged-prefix cursor, and later replaying that earlier cursor after reading the second batch all return the exact same first fact. Reads do not change SeatInputStateOwner revision or acknowledgement high-water. A cursor beyond the actually delivered read high-water raises StateOwnerError; the later batch is delivered only from the first fence generation. Both exact facts remain retained and downstream Router/Scene state remains untouched, proving read is at-least-once delivery rather than acknowledgement or implicit downstream completion.

Latest verification after item 36: integration **36 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **115 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression **451 passed**; targeted py_compile and git diff --check passed. A3.3.1 remains IN PROGRESS; Stream-generation early stale rejection remains an explicitly dispositioned interface gap.


37. Provider generation replacement across multiple active devices: one real Provider owns two registered devices, each with an admitted POINTER stream and real SceneOwner capture. Registering the next Provider generation removes both old device contributions and receipts and emits one exact fence per old stream. The replacement device remains the only active device contribution. SceneOwner and Router obligations are then reconciled one fence at a time; Router cancellation and acknowledgement complete before each exact SeatInputStateOwner prefix is reclaimed. Final SceneOwner capture grants, Router queue/captures/live streams and upstream fence ledger are empty. This verifies Provider replacement is provider-wide across devices, not merely the single-device case.

Latest verification after item 37: integration **37 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **116 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression **452 passed**; targeted py_compile and git diff --check passed. A3.3.1 remains IN PROGRESS; Stream-generation early stale rejection remains an explicitly dispositioned interface gap.


38. Provider generation replacement fence-capacity failure is atomic: with one real device holding an admitted POINTER capture and a live TOUCH stream, configure the SeatInputStateOwner fence ledger for one entry although replacement requires two exact stream fences. Registering the next Provider generation returns BACKPRESSURE before mutation. The complete seat snapshot, owner revision, both exact event receipts, fence generation/read/ack cursors and empty fence ledger remain unchanged; SceneOwner revision/snapshot/capture and Router queue/capture state also remain unchanged. This verifies provider-wide replacement preflights the complete multi-stream obligation set rather than partially revoking one modality.

Latest verification after item 38: integration **38 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **117 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression **453 passed**; targeted py_compile and git diff --check passed. A3.3.1 remains IN PROGRESS; Stream-generation early stale rejection remains an explicitly dispositioned interface gap.


39. Seat generation replacement across multiple devices: one real Seat owns two registered devices, each with an admitted POINTER stream and real SceneOwner capture. Replacing the SeatRef generation emits one exact SeatStateFence per old stream, both retaining the old SeatRef. The new Seat snapshot has no inherited device contribution; both old receipts are removed. A fresh SyntheticInputAdapter instance (empty replay cache) replays both old projection/receipt pairs and receives STALE before Router or SceneOwner mutation; this distinguishes owner-level stale rejection from the original adapter's legitimate exact-replay DUPLICATE cache. SceneOwner and Router obligations are reconciled in fence order, with exact Router cancellation and acknowledgement before each upstream prefix is reclaimed. Final SceneOwner capture grants and Router queued deliveries/captures/live streams are empty.

40. Seat generation replacement fence-capacity failure is atomic: with two devices on one Seat, each holding a routed POINTER capture, configure the upstream fence ledger for one entry although replacement requires two. replace_seat returns BACKPRESSURE. The old Seat snapshot, owner revision, both exact event receipts, fence generation/read/ack cursors and empty fence ledger remain unchanged; SceneOwner revision/snapshot/captures and Router statistics also remain unchanged. This verifies Seat-wide replacement preflights the complete multi-device stream-fence set before revoking any device.

Latest verification after item 40: integration **40 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **119 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression **455 passed**; targeted py_compile and git diff --check passed. A3.3.1 remains IN PROGRESS; Stream-generation early stale rejection remains an explicitly dispositioned interface gap.


## Additional Seat-generation / Adapter boundary disposition

Seat generation replacement now has two multi-device real-owner tests: (39) two active devices each produce an ordered old-Seat fence; a fresh Adapter rejects both old projection/receipt pairs as STALE before Router/Scene mutation, and the exact downstream obligations are reconciled before upstream prefix reclamation; (40) when the complete two-stream fence set exceeds the upstream ledger capacity, replacement returns BACKPRESSURE without partial mutation.

A controlled follow-up experiment found a separate OPEN runtime interface defect: after replacing SeatRef generation 1 with generation 2, SeatInputStateOwner accepts a newer DeviceRef generation, complete baseline and event receipt, but SyntheticInputAdapter rejects the otherwise coherent new event because it compares provenance SeatRef generation against the SeatInputStateOwner instance generation. Those are distinct generation axes. The exact source predicate, evidence and follow-up requirements are recorded in records/W4_13_A3_3_1_SEAT_GENERATION_ADAPTER_BOUNDARY_DISPOSITION_2026-12-07.md. No runtime/shared-contract change was made. This is not claimed as passing integration behavior; it remains a separately scoped interface defect.


41. Device generation replacement with simultaneous POINTER and TOUCH streams on one real device: start from a routed POINTER capture, then admit a real TOUCH BEGIN and binding on the same DeviceRef. Registering the next DeviceRef generation on the same Seat preflights and emits two DEVICE_REPLACED fences, one for each modality/stream. Both old receipts are removed. A fresh Adapter replays both old projection/receipt pairs and returns STALE before Router or SceneOwner mutation. Exact SceneOwner cleanup, Router cancellation/acknowledgement and upstream prefix acknowledgement remove both obligations; no pointer capture, touch binding, queued delivery or live stream remains.

Latest verification after item 41: integration **41 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **120 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression **456 passed**; targeted py_compile and git diff --check passed. A3.3.1 remains IN PROGRESS. OPEN interface dispositions remain Stream-generation early stale rejection and SeatRef-generation versus SeatInputStateOwner-instance-generation conflation.


42. Device generation replacement capacity failure with simultaneous POINTER and TOUCH streams: one real DeviceRef has an admitted POINTER capture and TOUCH binding, while the upstream fence ledger has one slot but replacement requires two exact DEVICE_REPLACED fences. Registering the newer DeviceRef returns BACKPRESSURE. The old device revision/snapshot, both exact receipts, fence generation/read/ack cursors, empty fence ledger, SceneOwner revision/snapshot/capture grant/touch binding and Router statistics/live streams all remain unchanged. This verifies device-generation replacement preflights the complete cross-modality fence set before revoking either stream.

Latest verification after item 42: integration **42 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **121 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression **457 passed**; targeted py_compile and git diff --check passed. A3.3.1 remains IN PROGRESS. OPEN interface dispositions remain Stream-generation early stale rejection and SeatRef-generation versus SeatInputStateOwner-instance-generation conflation.


43. Repeated exact Device disconnect after successful revocation: the first disconnect creates the real outstanding SeatStateFence for a routed POINTER stream. Repeating disconnect with the same now-inactive DeviceRef returns STALE and leaves owner revision, exact outstanding fence payload, fence generation, read/ack high-waters, Router stats, SceneOwner revision and snapshot unchanged. Re-reading from the acknowledged cursor returns the exact original immutable fence, proving duplicate disconnect cannot overwrite or duplicate an outstanding cleanup obligation.

Latest verification after item 43: integration **43 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **122 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression **458 passed**; targeted py_compile and git diff --check passed. A3.3.1 remains IN PROGRESS. OPEN interface dispositions remain Stream-generation early stale rejection and SeatRef-generation versus SeatInputStateOwner-instance-generation conflation.


## 2026-12-07 — Additional Seat replacement mixed-modality coverage

44. Seat generation replacement with simultaneous POINTER and TOUCH streams on one DeviceRef: one real SeatInputStateOwner device has an admitted POINTER capture and an admitted TOUCH binding. Replacing the SeatRef generation emits two ordered DEVICE_REPLACED SeatStateFence facts, each retaining the old SeatRef and its exact stream identity. Both old receipts are removed; the new Seat snapshot inherits no device contribution. A fresh SyntheticInputAdapter rejects both old projection/receipt pairs as STALE before Router or SceneOwner mutation. The two downstream obligations are then reconciled in fence order: SceneOwner clears pointer capture and touch binding, Router accepts and acknowledges each exact cancellation, and only then does SeatInputStateOwner reclaim the corresponding fence prefix. Final fence ledger, capture grants, touch bindings, queued deliveries, captures and live streams are empty.

Verification after this addition: 44 integration tests; 123 combined integration/adapter/router/SeatInputStateOwner focused tests; 459 selected input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression tests. Targeted py_compile and git diff --check passed. No runtime/shared-contract changes; no commit/push.


## 2026-12-07 — Device generation retry after fence-capacity recovery

45. Device generation replacement retry after BACKPRESSURE: a real DeviceRef has simultaneous routed POINTER capture and TOUCH binding while the upstream fence ledger has capacity for only one fact. The first registration attempt for Device generation N+1 requires two stream fences and returns BACKPRESSURE. The test verifies owner revision/snapshot, empty fence ledger, Router state, SceneOwner snapshot/revision, pointer capture and touch binding remain unchanged. It then routes a valid TOUCH END, freeing one stream obligation, and retries the exact same DeviceRef/Profile generation. The retry succeeds, demonstrating the failed preflight did not consume the Device generation high-water. Exactly one DEVICE_REPLACED fence is emitted for the still-active POINTER stream; the replacement device is present with UNKNOWN modality baselines, the old receipt is removed, and the exact fence is reconciled through SceneOwner, Router cancellation/acknowledgement and upstream prefix acknowledgement. Router removes the canceled pointer stream while already queued TOUCH BEGIN/END deliveries remain queued for the downstream consumer; the test checks this queue delta rather than incorrectly treating cancellation acknowledgement as delivery consumption.

Latest verification after item 45: integration **45 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **124 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **460 passed**; targeted py_compile and git diff --check passed. No runtime/shared-contract changes; no commit/push.


## 2026-12-07 — Seat generation retry after fence-capacity recovery

46. Seat generation replacement retry after BACKPRESSURE: one real Seat has simultaneous routed POINTER capture and TOUCH binding while the upstream fence ledger can hold only one fact. The first attempt to replace SeatRef generation N with N+1 requires two stream fences and returns BACKPRESSURE. Owner revision/snapshot, empty fence ledger, Router state, SceneOwner snapshot/revision and both bindings remain unchanged. The test then routes a valid TOUCH END and retries the exact same SeatRef generation. The retry succeeds, showing failed preflight did not consume the Seat generation. It emits exactly one old-Seat fence for the still-active POINTER stream; the new Seat snapshot contains no inherited device contribution, the old receipt is removed, and the exact fence is reconciled through SceneOwner, Router cancellation/acknowledgement and upstream prefix acknowledgement. The queued TOUCH BEGIN/END deliveries remain for downstream consumption while the canceled pointer delivery is removed.

Latest verification after item 46: integration **46 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **125 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **461 passed**; targeted py_compile and git diff --check passed. No runtime/shared-contract changes; no commit/push.


## 2026-12-07 — Provider generation retry after fence-capacity recovery

47. Provider generation replacement retry after BACKPRESSURE: a real Provider owns a DeviceRef with simultaneous routed POINTER capture and TOUCH binding while the upstream fence ledger can hold only one fact. The first registration attempt for Provider generation N+1 requires two stream fences and returns BACKPRESSURE. The test verifies owner revision/snapshot, empty fence ledger, Router state, SceneOwner snapshot/revision and both bindings remain unchanged. It then routes a valid TOUCH END and retries the exact same ProviderRef/DeviceRef candidate. The retry succeeds, proving failed preflight did not consume the Provider generation high-water. Exactly one old-provider DEVICE_REPLACED fence is emitted for the still-active POINTER stream; the replacement Provider/Device contribution is present with UNKNOWN modality baselines, the old receipt is removed, and the exact fence is reconciled through SceneOwner, Router cancellation/acknowledgement and upstream prefix acknowledgement.

Verification snapshot after item 48: integration **48 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **127 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **463 passed**; targeted py_compile and git diff --check passed. No runtime/shared-contract changes; no commit/push.

48. Provider-generation isolation on a shared SeatRef: two independent Providers each own a registered DeviceRef and an admitted POINTER stream on the same SeatRef. Replacing Provider A emits exactly one fence for A's old stream, removes only A's old contribution/receipt, and installs A's replacement with UNKNOWN baselines. Provider B's exact receipt, device contribution, SceneOwner capture grant, Router queue/capture/live stream remain intact while A's exact fence is reconciled and acknowledged. This closes a cross-provider isolation permutation without changing runtime.

49. Seat-generation isolation across distinct SeatRefs sharing one SeatInputStateOwner: two SeatRefs with different seat IDs each own a registered device and admitted POINTER stream. Replacing only Seat A's generation emits one fence for A's stream, clears A's old contribution and leaves the replacement Seat A empty; Seat B's device contribution, exact receipt, SceneOwner capture grant and Router queue/capture/live stream remain intact. A's fence is reconciled and acknowledged without disturbing B.

Verification snapshot after item 49: integration **49 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **128 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **464 passed**; targeted py_compile and git diff --check passed. No runtime/shared-contract changes; no commit/push.

50. Device-generation isolation within one Provider and SeatRef: two devices under the same Provider and Seat each own an admitted POINTER stream. Advancing only Device A's generation emits exactly one fence for A's old stream, replaces A's contribution and removes A's old receipt, while Device B's contribution, exact receipt, SceneOwner capture grant and Router delivery/capture/live stream remain intact. The exact A fence is reconciled and acknowledged without affecting B.

Verification snapshot after item 50: integration **50 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **129 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **465 passed**; targeted py_compile and git diff --check passed. No runtime/shared-contract changes; no commit/push.

51. Seat revocation between Adapter receipt validation and Router admission: inject SeatRef generation replacement inside the Router admission seam, after Adapter has validated the exact APPLIED receipt but before the original Router accept. SeatInputStateOwner revokes the receipt and emits a fence, yet Adapter continues and Router admits the old POINTER BEGIN; Router queue/capture and SceneOwner capture grant are briefly published against the revoked upstream event. The exact fence then clears SceneOwner capture, Router delivery/capture/live stream, is acknowledged by Router, and only then reclaimed upstream. This proves eventual fence cleanup but does not make receipt validation and Router admission atomic. OPEN runtime/interface race; no runtime code changed.

Latest verification after item 51: integration **51 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **130 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **466 passed**; targeted py_compile and git diff --check passed. No runtime/shared-contract changes; no commit/push.

## 2026-12-07 continuation — generation revocation/admission race matrix

Added two real-owner deterministic race tests to the sole A3.3.1 allowlist:

- **DeviceRef generation replacement race:** during Router admission, after Adapter has validated the exact retained APPLIED receipt, register the next DeviceRef generation. SeatInputStateOwner removes the old receipt and emits the old stream fence. The current Adapter nevertheless admits the stale event and publishes Router/SceneOwner capture. The exact fence then clears SceneOwner, Router cancellation is accepted and acknowledged, and only then is the upstream fence prefix reclaimed.
- **ProviderRef generation replacement race:** repeat the same injection using a newer ProviderRef generation and its replacement DeviceRef. The old event is likewise admitted after revocation, then cleaned through the exact fence → SceneOwner → Router cancellation/ack → SeatInputStateOwner prefix-ack sequence.

These tests do not assert that this behavior is acceptable. Together with the existing SeatRef replacement race, they establish a broader OPEN TOCTOU boundary: Device, Provider and Seat generation revocation can occur after Adapter receipt validation and before Router admission, and the current coordinator has no atomic reservation/commit protocol spanning that interval. Eventual fence cleanup is verified, but stale admission is observable and must not be described as atomic or fail-closed admission. A separately authorized interface/runtime slice must decide whether to add a reservation/commit-time validation protocol; simply adding a read-only query would not close this race.

Latest verification: integration **53 passed**; combined integration + adapter + router + SeatInputStateOwner suite **132 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **468 passed**; python3 py_compile and git diff --check passed. A3.3.1 remains **IN PROGRESS**. No Runtime/shared-contract changes; no commit or push.


## 2026-12-07 continuation — stream-generation revocation/admission race


Added a real-owner deterministic race test to the A3.3.1 test-only allowlist. The Router admission seam applies a valid POINTER END on stream generation N and then applies a valid POINTER BEGIN on generation N+1 after the Adapter has already validated the exact APPLIED receipt for the old BEGIN, but before Router accepts that old event. SeatInputStateOwner accepts both state transitions and still retains the old BEGIN receipt. The current Adapter then admits the superseded generation-N BEGIN and publishes Router capture plus a SceneOwner capture grant.


This is deliberately distinct from Device/Provider/Seat replacement: ordinary stream-generation advancement does not necessarily emit a SeatStateFence, so the test does not fabricate one or pretend a cleanup path exists. The result establishes that stale stream-generation admission has a TOCTOU race too. A separately authorized interface slice must define how stream-generation validation/reservation is serialized with Router admission and how already-admitted stale streams are reconciled. A read-only generation query alone is insufficient.


Latest verification: integration **54 passed**; combined integration + adapter + router + SeatInputStateOwner suite **133 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **469 passed**; targeted py_compile and git diff --check passed. A3.3.1 remains **IN PROGRESS**. No Runtime/shared-contract changes; no commit or push.

## 2026-12-07 continuation — Device replacement multi-stream fence-prefix failure

Added integration test 55 to the sole A3.3.1 allowlist. A real DeviceRef owns simultaneous routed POINTER capture and TOUCH stream. Advancing the DeviceRef generation emits two ordered DEVICE_REPLACED fences. The first exact fence is reconciled through SceneOwner, Router cancellation/acknowledgement and SeatInputStateOwner prefix acknowledgement. The second fence is applied to SceneOwner, then Router cancellation submission is deterministically forced to return BACKPRESSURE. The test verifies that the already-acknowledged first prefix remains reclaimed, the exact second fence remains the only upstream obligation, SceneOwner bindings are cleared, and Router still owns the second stream's queued delivery. Retrying the same immutable facts yields SceneOwner DUPLICATE, Router ACCEPTED plus acknowledgement, and only then advances/reclaims the second upstream prefix. Final SceneOwner bindings, Router queued deliveries/captures/live streams and SeatInputStateOwner fence ledger are empty.

This is a generation-replacement-specific composition of the already covered ordered-prefix and Router BACKPRESSURE semantics; it does not alter the runtime or shared contracts.

Latest verification: integration **55 passed**; combined integration + adapter + router + SeatInputStateOwner suite **134 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **470 passed**. A3.3.1 remains **IN PROGRESS**. No Runtime/shared-contract changes; no commit or push.

## 2026-12-07 continuation — Provider replacement, SceneOwner local fence capacity, Router acknowledgement retry

Added integration test 56 to the A3.3.1 test-only allowlist. A real ProviderRef generation replacement revokes a DeviceRef with active POINTER capture and TOUCH binding, producing two ordered upstream SeatStateFence obligations. SceneOwner is configured with max_fences=1. The test confirms an important boundary distinction: apply_upstream_state_fence clears the exact matching live pointer/touch binding directly; it does not allocate a SceneOwner-local retirement fence. Thus the local SceneOwner fence ledger remains empty while the two upstream replacement obligations are reconciled.

The first upstream prefix is fully reconciled and reclaimed. For the second, SceneOwner cleanup and Router cancellation acceptance succeed, but Router cancellation acknowledgement is deterministically forced to BACKPRESSURE. The exact second cancellation remains in Router and the exact second SeatStateFence remains upstream; the acknowledgement high-water stays at the first fence. An acknowledgement-only retry succeeds, after which the second upstream prefix is reclaimed. Final Router live streams/cancellation and upstream fence ledger are empty.

This test documents distinct capacity/ownership domains rather than claiming that max_fences=1 blocks upstream fence application. No Runtime/shared-contract changes.

Latest verification: integration **56 passed**; combined integration + adapter + router + SeatInputStateOwner suite **135 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **471 passed**. py_compile and git diff --check passed. A3.3.1 remains **IN PROGRESS**. No commit or push.


## 2026-12-07 continuation — Seat replacement, Router acknowledgement BACKPRESSURE and repeated fence read

Added integration test 57 to the sole A3.3.1 test-only allowlist. A real SeatRef generation replacement affects two DeviceRefs with active routed POINTER streams and emits two ordered SeatStateFence facts. The first fence is reconciled through SceneOwner, Router cancellation/acknowledgement and upstream prefix reclamation. For the second, SceneOwner cleanup succeeds and Router accepts the exact cancellation, but Router cancellation acknowledgement is forced to BACKPRESSURE.

The test verifies the precise state after Router acceptance: queued delivery, capture and live-stream counts are already zero, while Router retains the exact cancellation record pending acknowledgement. SeatInputStateOwner retains only the second fence and its acknowledged high-water remains at the first fence. A repeated read from the first acknowledged generation returns the same immutable second fence and does not advance the acknowledgement cursor. Retrying only Router acknowledgement (without resubmitting cancellation) succeeds; only then does SeatInputStateOwner reclaim the second prefix. Final Router and upstream ledgers are empty.

Latest verification: integration **57 passed**; combined integration + adapter + router + SeatInputStateOwner suite **136 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **472 passed**. A3.3.1 remains **IN PROGRESS** because the separately recorded stream-generation stale replay and SeatRef/SeatInputStateOwner generation-boundary defects, plus the generation-revocation/admission TOCTOU family, remain outside this tests-only authorization. No Runtime/shared-contract changes; no commit or push.


## 2026-12-07 continuation — Seat replacement, upstream prefix-acknowledgement BACKPRESSURE after Router completion

Added integration test 58 to the sole A3.3.1 test-only allowlist. A real SeatRef generation replacement affects two DeviceRefs with active routed POINTER streams and emits two ordered SeatStateFence facts. The first fence is reconciled through SceneOwner, Router cancellation/acknowledgement and upstream prefix reclamation. The second fence is then fully reconciled downstream: SceneOwner clears its binding, Router accepts the exact cancellation and acknowledges it. Only the final SeatInputStateOwner prefix acknowledgement is forced to BACKPRESSURE.

The test verifies that the exact second fence remains in the upstream ledger and can be read again from the first acknowledged generation, while the upstream acknowledgement high-water remains exactly at the first fence. Replaying the second fence through SceneOwner and Router returns DUPLICATE; SceneOwner revision and Router statistics remain unchanged, and Router has no pending cancellation. An upstream-only retry then advances the acknowledgement high-water and reclaims the second fence. This separates the final upstream reclamation failure from Router cancellation submission/acknowledgement failures.

Latest verification: integration **58 passed**; combined integration + adapter + router + SeatInputStateOwner suite **137 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **473 passed**. A3.3.1 remains **IN PROGRESS** because the separately recorded stream-generation stale replay and SeatRef/SeatInputStateOwner generation-boundary defects, plus the generation-revocation/admission TOCTOU family, remain outside this tests-only authorization. No Runtime/shared-contract changes; no commit or push.


## 2026-12-07 continuation — three-fence middle-prefix Router acknowledgement BACKPRESSURE

Added integration test 59 to the sole A3.3.1 test-only allowlist. One SeatRef owns three independent DeviceRefs, each with a real routed POINTER stream. Replacing the SeatRef generation emits three ordered SeatStateFence facts. The first fence is reconciled through SceneOwner, Router cancellation/acknowledgement and upstream prefix reclamation.

For the middle fence, SceneOwner cleanup and Router cancellation acceptance succeed, but Router cancellation acknowledgement is deterministically forced to BACKPRESSURE. The third fence remains unread. The test verifies that direct acknowledgement of the unread third fence is REJECTED and a read cursor jump beyond the delivered read high-water raises ValueError. The exact middle fence can be re-read from the acknowledged prefix without changing its contents or high-water. An acknowledgement-only Router retry permits reclamation of the middle prefix; only then is the third fence read, reconciled and reclaimed.

This composes multi-device SeatRef replacement, bounded batch reads, partial prefix reclamation, middle-of-batch downstream BACKPRESSURE and unread-tail protection. It does not change runtime/shared contracts or claim that SeatInputStateOwner itself verifies downstream reconciliation ordering; the orchestration test enforces that ordering.

Latest verification: integration **59 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **138 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **474 passed**. Targeted py_compile and git diff --check passed. A3.3.1 remains **IN PROGRESS** because the stream-generation stale replay gap, SeatRef/SeatInputStateOwner generation-boundary defect, and generation-revocation/admission TOCTOU family remain open for separately authorized interface work. No Runtime/shared-contract changes; no commit or push.


## 2026-12-07 continuation — three-fence middle-prefix Router cancellation-submission BACKPRESSURE

Added integration test 60 to the sole A3.3.1 test-only allowlist. One SeatRef owns three independent DeviceRefs, each with a real routed POINTER stream. Replacing the SeatRef generation emits three ordered SeatStateFence facts. The first fence is reconciled through SceneOwner, Router cancellation/acknowledgement and upstream prefix reclamation.

For the middle fence, SceneOwner cleanup succeeds, but Router cancellation submission is deterministically forced to BACKPRESSURE. This is intentionally distinct from the preceding test's acknowledgement failure: Router has not accepted the cancellation, retains no cancellation record, and its two remaining queued/live/captured streams stay intact. The third upstream fence remains unread. Direct acknowledgement of that unread third fence is REJECTED, and attempting to move the read cursor beyond the delivered high-water raises ValueError. Re-reading from the acknowledged prefix returns the exact middle fence.

An exact cancellation-submission retry succeeds, followed by Router acknowledgement and upstream prefix reclamation. Only then is the third fence read, reconciled and reclaimed. The test therefore distinguishes the ownership state at cancellation submission failure from the state after Router cancellation acceptance but acknowledgement failure, while preserving ordered-prefix and unread-tail guarantees.

Latest verification: integration **60 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **139 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **475 passed**. Targeted py_compile and git diff --check passed. A3.3.1 remains **IN PROGRESS** because the stream-generation stale replay gap, SeatRef/SeatInputStateOwner generation-boundary defect, and generation-revocation/admission TOCTOU family remain open for separately authorized interface work. No Runtime/shared-contract changes; no commit or push.


## 2026-12-07 continuation — three-fence middle-prefix upstream acknowledgement BACKPRESSURE

Added integration test 61 to the sole A3.3.1 test-only allowlist. One SeatRef owns three independent DeviceRefs, each with a real routed POINTER stream. Replacing the SeatRef generation emits three ordered SeatStateFence facts. The first fence is reconciled through SceneOwner, Router cancellation/acknowledgement and upstream prefix reclamation.

For the middle fence, SceneOwner cleanup, Router cancellation acceptance and Router cancellation acknowledgement all succeed. Only the SeatInputStateOwner prefix acknowledgement is deterministically forced to BACKPRESSURE. Thus Router has no pending cancellation and the middle stream is already removed, but the exact middle upstream fence remains alongside the unread third fence. Direct acknowledgement of the unread third fence is REJECTED, and attempting to move the read cursor beyond the delivered high-water raises ValueError. Re-reading from the acknowledged prefix returns the exact middle fence.

The test then replays downstream SceneOwner and Router operations, which return DUPLICATE without changing SceneOwner revision or Router statistics. An upstream-only acknowledgement retry reclaims the middle prefix; only then is the third fence read, reconciled and reclaimed. Together with tests 59 and 60, the three-fence matrix now distinguishes Router cancellation acknowledgement BACKPRESSURE, Router cancellation submission BACKPRESSURE, and upstream prefix acknowledgement BACKPRESSURE at the middle prefix while protecting the unread tail.

Latest verification: integration **61 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **140 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **476 passed**. Targeted py_compile and git diff --check passed. A3.3.1 remains **IN PROGRESS** because the stream-generation stale replay gap, SeatRef/SeatInputStateOwner generation-boundary defect, and generation-revocation/admission TOCTOU family remain open for separately authorized interface work. No Runtime/shared-contract changes; no commit or push.


## 2026-12-07 continuation — Seat replacement fence-capacity recovery with Router submission BACKPRESSURE

Added integration test 62 to the sole A3.3.1 test-only allowlist. One SeatRef owns two active POINTER streams from distinct DeviceRefs whose generations differ. The SeatInputStateOwner fence ledger has capacity one, so replacing the SeatRef requires a two-fence set and returns BACKPRESSURE atomically. The test checks the complete Seat snapshot, owner revision, fence generation/read/ack cursors, empty fence ledger, SceneOwner revision/captures and Router statistics remain unchanged.

A real POINTER END is then applied and routed through the full SeatInputStateOwner → Adapter → Router → SceneOwner path, releasing the ended stream's fence obligation. Retrying the exact same SeatRef generation candidate succeeds, proving the failed capacity preflight did not consume the candidate generation. The remaining exact SeatStateFence is then reconciled in SceneOwner while Router cancellation submission is forced to BACKPRESSURE. The upstream fence remains retained and replayable; retry observes SceneOwner DUPLICATE, Router accepts and acknowledges the exact cancellation, and only then is the upstream prefix reclaimed.

Latest verification: integration **62 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **141 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **477 passed**. Targeted py_compile and git diff --check passed. A3.3.1 remains **IN PROGRESS**; no Runtime/shared-contract changes, no commit or push.


## 2026-12-07 continuation — mixed-modality Seat replacement capacity recovery across sibling devices

Added integration test 63 to the sole A3.3.1 test-only allowlist. One DeviceRef owns an active routed POINTER stream; a sibling DeviceRef with a distinct DeviceRef generation owns an active routed TOUCH stream. Both belong to the same SeatRef. With the SeatInputStateOwner fence ledger capacity set to one, replacing the SeatRef requires two stream fences and returns BACKPRESSURE atomically. The test checks the complete Seat snapshot and revision, empty upstream fence ledger, SceneOwner revision/capture/touch binding state and Router statistics remain unchanged.

A real TOUCH END on the sibling DeviceRef is then applied and routed through SeatInputStateOwner → Adapter → Router → SceneOwner. This releases the TOUCH stream's fence obligation. Retrying the exact same SeatRef generation candidate succeeds and emits only the still-active POINTER fence; the ended TOUCH stream is not fenced. The replacement Seat snapshot inherits no old device contributions, and both old DeviceRef event receipts are revoked. The exact remaining fence is reconciled through SceneOwner, Router cancellation acceptance/acknowledgement and only then upstream prefix reclamation.

Latest verification: integration **63 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **142 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **478 passed**. Targeted py_compile and git diff --check passed. A3.3.1 remains **IN PROGRESS**; no Runtime/shared-contract changes, no commit or push.

## 執行治理補充：問題於階段收尾統整

依專案執行規則，A3.3.1 執行期間發現的 Stream generation stale replay、SeatRef 與 SeatInputStateOwner instance generation 混淆，以及 generation revocation／Router admission TOCTOU 等問題，持續保存各自的重現證據與確認狀態；不在每項發現時逐一中斷要求修復授權，也不在本階段測試限定白名單外修改 runtime 或 shared contracts。A3.3.1 收尾時會統一重新核驗、合併重複問題、檢查漏項，再依依賴與責任邊界排序到後續介面設計及實作切片，提出整批處理方案與驗收條件。

## 2026-12-07 continuation — three-device mixed-modality Seat replacement

Added integration test 64 within the sole A3.3.1 test-only allowlist. One SeatRef generation replacement spans three active routed streams across three DeviceRefs: POINTER on the first and second devices, TOUCH on the third. The test verifies the three exact SeatStateFence facts are emitted in deterministic stream/device order and all belong to the replaced SeatRef generation. Each fact is reconciled in order through SceneOwner, Router cancellation submission and acknowledgement, then SeatInputStateOwner prefix reclamation. Final SceneOwner capture grants and touch bindings, Router queued deliveries/captures/live streams, and the upstream fence ledger are all empty.

Latest verification: integration **64 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **143 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **479 passed**. Targeted py_compile and git diff --check passed. No runtime/shared-contract changes, no commit/push. A3.3.1 remains **IN PROGRESS**; cross-stage issues will be revalidated and collectively triaged at phase closure under the newly recorded project governance rule.

## 2026-12-07 continuation — three-device mixed-modality middle-prefix Router acknowledgement BACKPRESSURE

Added integration test 65 within the sole A3.3.1 test-only allowlist. A SeatRef replacement spans three active routed streams across three DeviceRefs: POINTER, POINTER and TOUCH. The test reads only the first two ordered SeatStateFence facts. The first fence is reconciled through SceneOwner, Router cancellation acceptance/acknowledgement and upstream prefix reclamation. The middle TOUCH fence is then applied to SceneOwner and accepted by Router, but Router cancellation acknowledgement is deterministically forced to BACKPRESSURE while the final POINTER fence remains unread.

The exact middle fence remains in the upstream ledger and can be re-read from the acknowledged prefix. Acknowledging the unread final fence is rejected, and attempting to move the read cursor beyond the delivered high-water raises ValueError. Restoring Router acknowledgement and retrying only that acknowledgement permits middle-prefix reclamation. Only then is the final fence read, reconciled and reclaimed. This extends the prior three-fence middle-prefix failure matrix to mixed modalities and multiple DeviceRefs.

Latest verification: integration **65 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **144 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **480 passed**. Targeted py_compile and git diff --check passed. No runtime/shared-contract changes, no commit/push. A3.3.1 remains IN PROGRESS.


## Three-device mixed-modality middle-prefix failure matrix (tests 66–67)

Added test 66 for Router cancellation submission BACKPRESSURE on the middle TOUCH fence in a three-DeviceRef SeatRef replacement (two POINTER streams and one TOUCH stream). The test verifies no cancellation is recorded and the Router stream remains live, the exact middle fence remains replayable, the final unread fence cannot be acknowledged or skipped, and recovery retries submission before acknowledgement and prefix reclamation.

Added test 67 for upstream SeatInputStateOwner prefix-acknowledgement BACKPRESSURE after SceneOwner reconciliation and Router cancellation acknowledgement have succeeded. It verifies the upstream fact remains retained, the unread tail remains blocked, replaying downstream reconciliation/cancellation returns DUPLICATE without changing SceneOwner revision or Router stats, and only the upstream acknowledgement is retried before the final fence is processed.

Latest verification: integration **67 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **146 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **482 passed**; targeted py_compile and git diff --check passed. No runtime/shared-contract changes; no commit/push. A3.3.1 remains IN PROGRESS.


## Head-of-line mixed-modality recovery (test 68)

Added test 68 for a three-DeviceRef SeatRef replacement with POINTER, POINTER and TOUCH streams. The first fence's Router cancellation submission is forced to BACKPRESSURE before any upstream prefix is reclaimed, leaving two later fences pending. The exact head fence remains replayable; the unread third fence cannot be acknowledged or skipped. The test also makes the owner/orchestrator boundary explicit: SeatInputStateOwner checks delivered high-water and exact contiguous prefix, but does not verify downstream completion. Thus an acknowledgement request covering a later *delivered* fence is technically valid at the owner API and must be prevented by orchestration while the head obligation is unresolved. After retrying the exact head cancellation, Router acknowledgement and upstream prefix reclamation, the remaining fences are reconciled in order.

Latest verification: integration **68 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **147 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **483 passed**; targeted py_compile and git diff --check passed. No runtime/shared-contract changes; no commit/push. A3.3.1 remains IN PROGRESS.


## Head-of-line mixed-modality failure matrix (tests 69–70)

Added test 69 for Router cancellation-acknowledgement BACKPRESSURE on the first fence before any upstream prefix is reclaimed, with two later facts pending. Router cancellation submission has already closed the live stream; the cancellation record and queued work remain retained while acknowledgement is pending. The exact head fence remains replayable, the unread tail cannot be acknowledged or skipped, and recovery retries acknowledgement only before ordered processing continues.

Added test 70 for upstream SeatInputStateOwner prefix-acknowledgement BACKPRESSURE on the first fence after SceneOwner reconciliation and Router cancellation acknowledgement have succeeded. The exact head fence and both later facts remain retained; downstream replay is DUPLICATE without SceneOwner revision or Router-stat changes. Recovery retries only the upstream acknowledgement, then processes the remaining fences in order.

The head-of-line position now covers all three failure boundaries: Router cancellation submission, Router cancellation acknowledgement, and upstream prefix acknowledgement. Latest verification: integration **70 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **149 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **485 passed**; targeted py_compile and git diff --check passed. No runtime/shared-contract changes; no commit/push. A3.3.1 remains IN PROGRESS.


## Tail-position mixed-modality failure matrix (tests 71–73)

Added test 71 for Router cancellation submission BACKPRESSURE on the final TOUCH fence after the first two (POINTER, POINTER) prefixes have been fully reconciled and reclaimed. The final exact fence remains retained and replayable; recovery retries submission, acknowledges Router and only then reclaims the upstream prefix.

Added test 72 for Router cancellation acknowledgement BACKPRESSURE on the final TOUCH fence after its cancellation has been accepted. The Router cancellation record remains available while acknowledgement is pending; the exact upstream tail fence is retained and replayable until acknowledgement-only retry succeeds.

Added test 73 for upstream SeatInputStateOwner prefix acknowledgement BACKPRESSURE on the final TOUCH fence after downstream reconciliation and Router acknowledgement have succeeded. Replaying downstream work returns DUPLICATE without changing SceneOwner revision or Router stats; only upstream acknowledgement is retried.

The three-device POINTER/POINTER/TOUCH failure matrix now covers all three failure boundaries (Router cancellation submission, Router cancellation acknowledgement, upstream prefix acknowledgement) at head, middle and tail positions. Important API boundary: the Owner accepts acknowledgement of any delivered contiguous prefix; it does not know downstream completion. The orchestrator must enforce that ordering and must not interpret Owner acceptance as proof of downstream reconciliation.

Latest verification: integration **73 passed**; combined integration + adapter + router + SeatInputStateOwner focused suite **152 passed**; selected explicit input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite **488 passed**; targeted py_compile and git diff --check passed. No runtime/shared-contract changes; no commit/push. A3.3.1 remains IN PROGRESS.
