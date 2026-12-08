# W4.13-A3.3 — Input Pipeline Test-only Integration Scope

**Decision:** A3.3.0 ACCEPTED — static scope; A3.3.1 integration tests are the only implementation work  
**Date:** 2026-12-07  
**Runtime changes:** prohibited in this slice  
**A3.3.1 allowlist:** tests/test_input_pipeline_integration.py only

## 1. Purpose

Compose the already accepted bounded in-process owners and the A3.2.4.1 coordinator in deterministic tests. The objective is to prove that exact event identity, state receipts, spatial evidence, target-owner revisions, Router queue/capture state and SceneOwner bindings remain coherent across the real owner boundaries.

This is test-only integration. It must not grow a production orchestrator or introduce platform input.

## 2. Required real components

- SeatInputStateOwner: real registration, complete baseline/resync, exact apply_event and retained receipt lookup.
- InteractionSceneOwner: real Shell/DisplayMapping publication, hit-test, prepare/preview and exact commit.
- InputRouterCompatibilityProjection: real immutable projection validation and unchanged Input/1 conversion.
- SyntheticInputAdapter: real adapter coordinator and exact cancellation retention.
- InputRouter: real provider/device registration, event acceptance, queue and capture lease.
- Synthetic test providers only.

No mock owner is accepted as evidence for the core successful end-to-end path. Fakes may be used only for fault injection where an owner cannot deterministically reach a bounded failure state.

## 3. Frozen acceptance matrix

1. KEY: complete keyboard baseline → exact APPLIED state receipt → keyboard-focus projection → Router queue.
2. POINTER BEGIN: complete pointer baseline → state apply → exact hit test/projection → Router admission → Router capture lease → SceneOwner capture grant.
3. Captured POINTER UPDATE/END/CANCEL: preview preserves binding; Router admission precedes exact SceneOwner commit; END/CANCEL removes both leases.
4. Ordinary POINTER without capture eligibility: routes without manufacturing a capture grant.
5. WHEEL: does not mutate SeatInputStateOwner; exact recent prior pointer sample/receipt, same seat/mapping/clock and bounded age required; hit-test modality is WHEEL.
6. TOUCH BEGIN/UPDATE/END/CANCEL: exact contact stream, stable target, Router-first binding commit, no retarget.
7. Exact duplicate adapter replay: does not repeat downstream commit.
8. Changed-content replay under the same event ID: fail closed.
9. Router BACKPRESSURE: no scene commit; exact retry identity remains available.
10. Scene commit failure after Router admission: exact InputStreamCancellationV2 retained; no acknowledgement before genuine downstream fence/reconciliation.
11. SeatStateFence: deliver exact fence to InteractionSceneOwner, then acknowledge the corresponding Router cancellation and finally acknowledge the SeatInputStateOwner fence prefix.
12. Scene/mapping/target/seat/device/stream generation replacement: stale candidate or projection rejected without partial state.
13. UNKNOWN baseline, state receipt eviction and unsupported modality: fail closed / DEFERRED / baseline recovery as typed by owners.
14. Capacity exhaustion at each bounded owner: BACKPRESSURE with no silent eviction or partial cross-owner publication.

## 4. Invariants

- One exact input event is applied to SeatInputStateOwner at most once.
- WHEEL is not applied as a stateful modality; it binds to a prior retained pointer receipt.
- Projection event/decision/provenance/seat/provider/device identities agree exactly.
- Spatial evidence binds exact mapping, scene revision, coordinates, modality and state-owner generation.
- A2.1 source_revision/owner_generation are projected from the exact target-owner stamp, never the decision-authority revision.
- Router admission precedes every mutating SceneOwner commit.
- A Router cancellation fact is not acknowledged until downstream cleanup is complete.
- No fabricated SeatStateFence, synthetic END/CANCEL or lossy Input/1 cancellation reason.
- No private owner dictionaries, cross-owner locks, callbacks, filesystem, process, network, VM or hardware.
- All assertions inspect owner snapshots/revisions, retained receipts, queue contents, stream/capture bindings and fence acknowledgement cursors.

## 5. Exclusions

No changes to runtime modules, shared contracts, InputRouter, SeatInputStateOwner, InteractionSceneOwner, Shell, WindowManager, FocusPolicy or DisplayMapping. No provider authentication, Device Broker, OS input discovery, libinput/evdev/HID, kernel, driver, firmware, VM or physical hardware.

## 6. A3.3.0 review result

The existing A3.2.4.1 unit tests use real InputRouter and exact projection/state receipt contracts but several adapter branch tests use a small SceneOwner test double. The A3.3.1 successful-path evidence must therefore use the actual SeatInputStateOwner and InteractionSceneOwner together with the actual projection, adapter and Router. The current implementation has 73 real-owner integration tests in the single-file allowlist. The selected combined integration/adapter/router/SeatInputStateOwner suite has 152 passing tests; the selected cross-owner input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite has 488 passing tests. A ProviderRef replacement test combines two upstream modality fences, SceneOwner local fence capacity one, and Router acknowledgement BACKPRESSURE on the second stream. It verifies the two fence-capacity domains are distinct: applying an upstream SeatStateFence clears its exact live binding directly and does not allocate a SceneOwner-local retirement fence. The exact second upstream obligation remains retained until Router acknowledgement-only retry succeeds. A DeviceRef replacement-specific two-fence Router BACKPRESSURE case now verifies that after the first DEVICE_REPLACED fence is fully reconciled and acknowledged, a failure on the second cancellation holds the upstream acknowledgement high-water exactly at the first fence; retry uses the same cancellation fact and only then reclaims the second prefix. A second-stream Router BACKPRESSURE case also verifies ordered-prefix retention: after the first stream fence is acknowledged, a failure reconciling the second stream retains only the second exact fence and does not advance its upstream prefix until SceneOwner duplicate reconciliation plus Router cancellation/acknowledgement succeed. A shared-SeatRef cross-provider isolation test also proves Provider A replacement fences only A's stream while Provider B's contribution, receipt, capture and Router stream remain live. A separate SeatRef isolation test also verifies that advancing one Seat's generation does not revoke another SeatRef's device contribution, receipt, capture or Router stream under the same SeatInputStateOwner. A DeviceRef isolation test additionally verifies that advancing one DeviceRef generation preserves a sibling DeviceRef under the same Provider/Seat, including its receipt, capture and Router stream. Deterministic race injections now prove that DeviceRef, ProviderRef and SeatRef replacement can revoke an exact APPLIED receipt after Adapter validation but before Router admission; current Adapter still admits the old event and publishes capture, with the exact SeatStateFence subsequently cleaning it. A fourth injection advances ordinary InputStreamRef generation by applying old-stream END and next-generation BEGIN in that same interval; the retained old receipt is still admitted, and no synthetic fence is invented for this generation-only transition. These are eventual or unresolved cleanup paths, not atomic admission, and are OPEN runtime/interface races. This is still interim evidence, not final A3.3.1 acceptance.

### Current coverage and residual disposition

- KEY, POINTER BEGIN/UPDATE/END/CANCEL, WHEEL and TOUCH BEGIN/UPDATE/END/CANCEL: covered through real owner composition.
- No-capture and OS_MODAL pointer routes: covered; neither publishes a pointer capture.
- Exact adapter replay, changed-content replay, receipt eviction and substitution with a different-but-valid owner receipt: covered; stale/changed inputs fail before Router admission where the exact evidence is available.
- Router queue BACKPRESSURE, cancellation-control BACKPRESSURE/retry, adapter pending-cancellation capacity and SeatInputStateOwner stream-identity capacity: covered with cross-owner state invariants.
- Scene revision races and injected touch commit failure: exact cancellation compensation; no partial SceneOwner publication.
- Mapping invalidation, UNKNOWN baseline, Device generation replacement and Provider generation replacement: stale/fail-closed before Router admission. Device generation replacement with simultaneous POINTER and TOUCH streams on one device emits and reconciles both exact DEVICE_REPLACED fences; if the complete two-fence set exceeds capacity, replacement returns BACKPRESSURE without changing either modality or any downstream owner. Seat generation replacement fences every old stream across devices and a fresh Adapter rejects old receipts before Router; mixed POINTER capture and TOUCH binding on one device are also fenced together, with both downstream obligations reconciled before upstream prefix reclamation; a Device replacement capacity failure followed by a valid modality END permits retry of the exact same candidate generation, demonstrating no generation high-water consumption on failed preflight; the same recovery property is verified for SeatRef and ProviderRef replacement after a modality stream ends; however, a separate controlled experiment found that the current Adapter also rejects valid new events on the replacement SeatRef because it conflates SeatRef generation with SeatInputStateOwner instance generation. This OPEN runtime interface defect is recorded in records/W4_13_A3_3_1_SEAT_GENERATION_ADAPTER_BOUNDARY_DISPOSITION_2026-12-07.md.
- Device disconnect SeatStateFence delivery, malformed-but-contract-valid fence rejection, exact Router cancellation, Router acknowledgement, SeatInputStateOwner fence-prefix acknowledgement, exact replay idempotency before reclamation, exact replay after all three owners reclaim their payload records, and multi-stream bounded fence reads with unread-prefix rejection and staged downstream reconciliation, and real SceneOwner shutdown BACKPRESSURE with multiple live bindings (atomic no-partial-retirement), and real SeatInputStateOwner device-disconnect BACKPRESSURE when its fence ledger cannot retain every active stream obligation (no device revocation or downstream mutation), and Router cancellation-acknowledgement BACKPRESSURE after downstream reconciliation with exact retained fact and ack-only retry, and upstream SeatInputStateOwner fence-prefix acknowledgement BACKPRESSURE after downstream completion with exact-fact retry/idempotent downstream replay, and Router cancellation submission BACKPRESSURE after SceneOwner cleanup while retaining the upstream fence until Router acceptance/acknowledgement: covered. Invalid fence leaves SceneOwner capture, Router state and upstream acknowledgement cursor unchanged; only the exact fence proceeds.
- **OPEN check/admission race:** if Seat generation replacement occurs after Adapter validates the exact retained APPLIED receipt but inside the Router admission seam, current Adapter still admits the old event and publishes capture; the queued exact SeatStateFence later cleans Router/SceneOwner state, but admission is not atomic with upstream revocation. Test evidence: test_seat_revocation_between_adapter_receipt_check_and_router_admission_is_not_atomic, test_device_generation_revocation_between_adapter_receipt_check_and_router_admission_is_not_atomic, test_provider_generation_revocation_between_adapter_receipt_check_and_router_admission_is_not_atomic, and test_stream_generation_replacement_between_adapter_receipt_check_and_router_admission_is_not_atomic. A future authorized interface slice must design a safe reservation/commit-time validation or equivalent protocol; do not merely add a second unsynchronized lookup.
- **OPEN interface gap:** a still-retained receipt for a stream generation superseded by a later BEGIN is not rejected before Router admission. SceneOwner rejection and exact cancellation preserve final state, but early stale rejection is not proven. Evidence and required follow-up interface semantics are in `records/W4_13_A3_3_1_STREAM_GENERATION_REPLAY_DISPOSITION_2026-12-07.md`.

Repeated disconnect on an already revoked DeviceRef returns STALE without changing the outstanding fence/cursors or downstream owners. A3.3.1 remains IN PROGRESS until the remaining failure/fence permutations are reviewed and both the Stream-generation early-stale gap and SeatRef/SeatInputStateOwner generation-boundary defect are either closed in separately authorized interface slices or explicitly accepted as documented residuals with clear maturity boundaries. No runtime/shared-contract changes are permitted in A3.3.1.

A SeatRef replacement case now covers Router cancellation-acknowledgement BACKPRESSURE on the second of two ordered fences after the first prefix is already reclaimed. Router accepts the second cancellation, so its queued delivery/live stream are already gone; the exact pending cancellation acknowledgement remains retained. A repeated upstream read from the first acknowledged generation returns the same second immutable fence, and the upstream acknowledgement cursor remains at the first fence until an acknowledgement-only Router retry succeeds. Only then is the second upstream prefix reclaimed. Latest counts: 57 integration, 136 focused composition, 472 selected regression.

A second SeatRef replacement test injects BACKPRESSURE at the final SeatInputStateOwner prefix acknowledgement, after the second fence has already been reconciled in SceneOwner and its Router cancellation has been accepted and acknowledged. The exact second upstream fence remains available for repeated read, and the acknowledgement high-water remains at the first reclaimed prefix. Replaying SceneOwner/Router operations returns DUPLICATE without changing downstream state; an upstream-only acknowledgement retry then reclaims the second prefix. Latest counts: 59 integration, 138 focused composition, 474 selected regression.


A three-stream SeatRef replacement case now injects Router cancellation-acknowledgement BACKPRESSURE on the middle fence after the first prefix has been reclaimed. The third fence remains unread: direct acknowledgement of it is rejected, and attempting to move the read cursor beyond the delivered high-water is rejected. The exact middle fence remains replayable from the acknowledged prefix. Only after the middle Router acknowledgement retry and upstream prefix reclamation can the third fence be read and reconciled. Latest counts: 59 integration, 138 focused composition, 474 selected regression.


A companion three-stream SeatRef replacement case injects Router cancellation-submission BACKPRESSURE on the middle fence after the first prefix is reclaimed. SceneOwner cleanup has already happened, but Router has not accepted the cancellation: no Router cancellation record is retained, and the two remaining queued/live/captured streams remain intact. The third fence is still unread and cannot be acknowledged or skipped. The exact middle fence is replayable from the acknowledged prefix; retrying its exact cancellation, acknowledging Router, and reclaiming the upstream prefix must precede reading/reconciling the third fence. This deliberately distinguishes cancellation-submission BACKPRESSURE from cancellation-acknowledgement BACKPRESSURE, where Router has already removed live stream state and retains only its pending acknowledgement fact. Latest counts: 60 integration, 139 focused composition, 475 selected regression.


A third three-stream SeatRef replacement permutation injects BACKPRESSURE at the upstream SeatInputStateOwner prefix acknowledgement for the middle fence, after SceneOwner cleanup and Router cancellation acceptance/acknowledgement have completed. Router therefore has no pending cancellation and the middle stream is already removed, while the exact middle upstream fence and unread third fence remain. Direct acknowledgement of the unread third fence is rejected. The exact middle fence can be re-read; replaying downstream SceneOwner/Router operations returns DUPLICATE without changing state. Only an upstream-only retry reclaims the middle prefix, after which the third fence is read and reconciled. This distinguishes upstream reclamation BACKPRESSURE from both Router cancellation submission and Router cancellation acknowledgement failures. Latest counts: 62 integration, 141 focused composition, 477 selected regression.


## 7. Post-A3.3.1 interface-defect placement (proposed; not current authorization)

The three OPEN interface findings belong to W4.13 software input-pipeline work and must be resolved after the A3.3.1 test-only matrix, but before A4 synthetic integration acceptance. They are not W6.12 Device Broker work and not W8 hardware bring-up.

Proposed sequence:
1. **A3.3.2 — interface-boundary review/design (new scope required):** distinguish SeatRef identity/generation from SeatInputStateOwner instance identity/lifecycle; define Adapter-visible stream-generation high-water/stale-replay semantics; define atomic reservation/commit or equivalent serialization spanning exact receipt validation and Router admission, including generation-revocation races.
2. **Separate authorized implementation slices:** each slice gets its own explicit shared-contract/runtime allowlist, owner-level tests and acceptance record. The three defects must not be bundled into or fixed under the A3.3.1 test-only allowlist.
3. Re-run the real-owner A3.3.1 integration matrix against the corrected interfaces, then proceed to A4 synthetic integration acceptance.

This is a proposed dependency order, not an approved implementation scope. Exact sub-slice numbering, contract changes and runtime allowlists remain subject to their own static review and authorization. A3.3.1 remains IN PROGRESS until the three findings are closed or explicitly accepted as documented residuals with a stated maturity boundary.


A mixed-modality sibling-device capacity-recovery case extends the SeatRef replacement matrix: an active POINTER stream on one DeviceRef and an active TOUCH stream on a second DeviceRef (with a distinct DeviceRef generation) require two upstream fences while the fence ledger holds one. Replacement returns BACKPRESSURE atomically. Routing a real TOUCH END through the full owner/adapter/router/scene path releases the TOUCH obligation; retrying the exact same SeatRef candidate succeeds and emits only the still-active POINTER fence. The ended TOUCH stream is not fenced, both old device receipts are revoked by Seat replacement, and the new Seat snapshot inherits no old device contributions. Exact SceneOwner cleanup, Router cancellation/acknowledgement and upstream prefix reclamation complete in order. Latest counts: 63 integration, 142 focused composition, 478 selected regression. No Runtime/shared-contract changes.

## 階段問題彙整與授權節點

執行期間發現的疑點、缺陷與未覆蓋風險，先記錄可重現證據、影響邊界及暫定分類，不因單一跨階段問題中斷當前工作，也不把尚未完成驗證的觀察直接升格為已確認缺陷。階段收尾時統一執行問題盤點：合併重複項、核對原始測試與程式碼證據、區分已確認缺陷／待驗證疑點／測試缺口／已接受限制，並檢查是否有漏列的相關路徑。

收尾盤點完成後，將各項工作依賴、風險及正確責任邊界排序到後續階段或獨立工作切片，列明建議處理方式、修改範圍與驗收證據。當前階段仍遵守其修改白名單；若修復需要跨出白名單，先列入後續工作與整批授權提案，不在執行中逐項要求授權，也不擅自提前修改。只有遇到會使當前允許工作無法安全繼續、資料可能損壞或不可逆操作的情況，才立即暫停並提出。

## 2026-12-07 continuation — test 64

Test 64 extends the real-owner SeatRef replacement matrix to three active streams across three DeviceRefs and two modalities (two POINTER, one TOUCH). It verifies deterministic fence ordering and exact stream identity, then reconciles every fence in order through SceneOwner, Router cancellation acceptance/acknowledgement and SeatInputStateOwner prefix reclamation. Final downstream bindings/captures, Router queue/live-stream state and upstream fence ledger are empty. Latest verification: 64 integration, 143 focused composition and 479 selected regression tests passed; py_compile and git diff --check passed. No runtime/shared-contract changes. A3.3.1 remains IN PROGRESS.

## 2026-12-07 continuation — test 65

Tests 65–67 compose three DeviceRefs and mixed POINTER/TOUCH streams with middle-prefix failure injection at three distinct boundaries: Router cancellation acknowledgement, Router cancellation submission, and upstream SeatInputStateOwner prefix acknowledgement after downstream reconciliation. Each test reads only the first two fences, retains the unread final POINTER fence, proves exact middle-fence replay and rejects unread-tail acknowledgement/cursor skipping. Recovery retries only the failed operation; the final fence is then read and reconciled in order. The upstream-ack case also proves downstream replay is DUPLICATE without SceneOwner revision or Router-stat changes. Latest verification: 67 integration, 146 focused composition and 482 selected regression tests passed; py_compile and git diff --check passed. No runtime/shared-contract changes; A3.3.1 remains IN PROGRESS.


A head-of-line three-DeviceRef mixed-modality SeatRef replacement permutation now injects Router cancellation-submission BACKPRESSURE on the first fence before any upstream prefix is reclaimed. Two later fences remain pending; the exact first fence is replayable, and the unread third fence cannot be acknowledged or skipped. The test explicitly documents the owner boundary: SeatInputStateOwner validates delivery high-water and exact prefix membership, but it does not know whether downstream SceneOwner/Router reconciliation has completed. Consequently, an acknowledgement request for a later *delivered* fence is technically accepted by the owner and must be prevented by orchestration; only an acknowledgement beyond the delivered high-water is rejected by the owner. Retrying the exact head cancellation, acknowledging Router and reclaiming the first prefix permits ordered processing of the second and third fences. Tests 69–70 add head-fence Router cancellation-acknowledgement BACKPRESSURE and head-fence upstream SeatInputStateOwner prefix-acknowledgement BACKPRESSURE, each while two later facts remain pending. The former confirms cancellation submission has already closed the Router live stream while acknowledgement remains outstanding; the cancellation record and queued work are retained for acknowledgement-only retry. The latter confirms downstream SceneOwner/Router reconciliation is already complete, but the exact upstream head fence remains retained until its acknowledgement is retried; downstream replay is DUPLICATE without changing SceneOwner revision or Router stats. Together with test 68, the head-of-line position now covers Router submission, Router acknowledgement and upstream prefix acknowledgement failure boundaries. Tests 71–73 cover tail-position BACKPRESSURE after the first two fence prefixes have been fully reconciled and reclaimed: Router cancellation submission, Router cancellation acknowledgement, and upstream prefix acknowledgement. Each retains the exact final fence and resumes only the failed operation. For a delivered tail fence, the owner API itself permits acknowledgement even while Router cancellation submission/acknowledgement is pending; this is an orchestration-order obligation, not an Owner-level rejection guarantee. The tail upstream-ack case additionally verifies downstream replay is DUPLICATE without changing SceneOwner revision or Router stats. Latest verification: 73 integration, 152 focused composition and 488 selected regression tests passed; py_compile and git diff --check passed. No runtime/shared-contract changes; A3.3.1 remains IN PROGRESS.


## 8. A3.3.1 phase-closure disposition (2026-12-07)

The test-only matrix is complete: 73 real-owner integration tests, 152 combined focused composition tests and 488 selected cross-owner regression tests pass. Tests 65–73 cover the three-device POINTER/POINTER/TOUCH SeatRef replacement failure matrix at head, middle and tail positions for Router cancellation submission, Router cancellation acknowledgement and upstream fence-prefix acknowledgement BACKPRESSURE.

The consolidated closure audit is in records/W4_13_A3_3_1_PHASE_CLOSURE_AUDIT_2026-12-07.md. It classifies:
- F-01 confirmed SeatRef generation versus SeatInputStateOwner instance-generation conflation;
- F-02 superseded stream-generation receipt is compensated after Router admission rather than rejected early;
- F-03 Device/Provider/Seat/Stream generation revocation can race receipt validation and Router admission;
- F-04 downstream reconciliation before upstream prefix reclamation is an orchestration responsibility; Owner validates delivered prefix but not downstream completion.

A3.3.1's test matrix is COMPLETE, but end-to-end interface acceptance remains BLOCKED. A3.3.2 interface-boundary review/design is COMPLETE (design only; no runtime/shared-contract/test changes). A3.3.3.0 F-01 static implementation scope review is also COMPLETE; implementation remains separately gated.


## 9. A3.3.2 interface-boundary design disposition (2026-12-07)

A3.3.2 source/API review and design are complete; no runtime, shared-contract or test files were modified. The design record is `records/W4_13_A3_3_2_INTERFACE_BOUNDARY_DESIGN_2026-12-07.md`. Decisions:

- F-01: `InputDecisionProvenance.seat` denotes exact SeatRef identity/generation, but current Adapter and spatial-point validation also interpret it as SeatInputStateOwner instance identity. Separate these domains and bind receipts to the exact owner instance.
- F-02: expose typed read-only stream-generation inspection keyed by exact DeviceRef + stream_id; preserve non-evictable high-water and distinguish active/current, superseded, retired and unknown identities.
- F-03: use a bounded owner-issued admission reservation. Reservation acquisition serializes against conflicting provider/device/seat/stream revocation; retain it through Router admission and Scene commit, then release on every exit. A second unsynchronized query is not sufficient.
- F-04: introduce a bounded head-of-line fence reconciliation coordinator. It must complete Scene reconciliation, Router cancellation submission and Router acknowledgement before requesting upstream contiguous prefix reclamation.

Next candidate: A3.3.3.1 F-01 identity-domain correction implementation, pending one consolidated authorization for the exact allowlist in `records/W4_13_A3_3_3_0_F01_IDENTITY_SCOPE_REVIEW_2026-12-07.md`. Implementation must not include F-02, F-03 or F-04. A3.3.1 remains test-matrix complete but end-to-end interface acceptance BLOCKED.


## 10. A3.3.3.0 F-01 implementation scope review disposition (2026-12-07)

Static review complete; no runtime, shared-contract or test files modified. Proposed implementation allowlist:

- Runtime: `runtime/input_contracts.py`, `runtime/seat_input_state.py`, `runtime/input_adapter_contracts.py`, `runtime/input_adapters.py`.
- Tests: `tests/test_input_v2_contracts.py`, `tests/test_seat_input_state.py`, `tests/test_input_adapter_contracts.py`, `tests/test_input_adapters.py`, `tests/test_interaction_scene.py`, `tests/test_input_pipeline_integration.py`.

The identity model uses a typed `OwnerIdentityStamp(owner_id, generation, instance_id)` separate from `SeatRef`; provenance, Owner-issued receipts and spatial-point evidence carry additive optional bindings. The Adapter requires complete, matching bindings and fails closed when absent or mismatched. Input/1 remains frozen; existing Input/2 and projection constructors retain optional-field compatibility, but legacy unbound values cannot enter the new Adapter admission path. Exact symbols, test matrix, compatibility and exclusions are specified in `records/W4_13_A3_3_3_0_F01_IDENTITY_SCOPE_REVIEW_2026-12-07.md`.

At the time this static review closed, A3.3.3.1 implementation had not yet been authorized. It was subsequently authorized and accepted; see section 11 and the F-01 acceptance record. F-02 stream inspection, F-03 admission reservation and F-04 fence orchestration were excluded from that F-01 implementation.


## 11. A3.3.3.1 F-01 implementation acceptance

F-01 is ACCEPTED within the bounded in-process synthetic Adapter boundary. The immutable OwnerIdentityStamp(owner_id, generation, instance_id) separates SeatInputStateOwner lifecycle/instance identity from SeatRef generation. Input/2 provenance, Owner-issued receipts and spatial-point evidence are independently bound; the Adapter requires exact matching identities and retained receipt equality. SeatRef generation 2 with Owner generation 1 routes; old SeatRef and foreign same-ID/same-generation Owner instance evidence fail before Router/Scene mutation.

Verification: **190 authorized-file tests / 155 focused composition tests / 505 selected regression tests passed**; py_compile and git diff --check passed. Exact implementation boundary and residual exclusions are in records/W4_13_A3_3_3_1_F01_IDENTITY_IMPLEMENTATION_ACCEPTANCE_2026-12-07.md. F-02, F-03 and F-04 remain open; overall A3.3 end-to-end interface acceptance remains BLOCKED.

## 12. A3.3.3.2 F-02 static scope review

Static review complete; no Runtime/shared-contract/test changes. F-02 implementation proposal is limited to:
- Runtime: runtime/seat_input_state.py, runtime/input_adapters.py.
- Tests: tests/test_seat_input_state.py, tests/test_input_adapters.py, tests/test_input_pipeline_integration.py.

The inspection API must be read-only, typed and keyed by exact (DeviceRef, stream_id), retaining the existing non-evictable generation high-water. Source review found an additional necessary distinction: an accepted END/CANCEL is already retired when Adapter receives its receipt, whereas a stream retired by resync/fence must not allow an old terminal receipt through. The implementation therefore needs bounded current-generation retirement evidence tied to the same stream-identity capacity. BEGIN/UPDATE require exact CURRENT_ACTIVE; END/CANCEL require exact CURRENT_ENDED plus terminal event ID/sequence equality. SUPERSEDED, CURRENT_FENCED, inactive/unknown DeviceRef, closed Owner and unclassified retirement fail closed before Scene/Router mutation. The query does not close the query-to-admission race; F-03 reservation remains separate.

Detailed symbols, allowlist, phase semantics, acceptance and exclusions are in records/W4_13_A3_3_3_2_F02_STREAM_INSPECTION_SCOPE_REVIEW_2026-12-07.md. Implementation is NOT AUTHORIZED.


## 13. A3.3.3.3 F-02 implementation acceptance (2026-12-08)

F-02 is ACCEPTED within the bounded in-process synthetic Adapter boundary. `SeatInputStateOwner.inspect_stream_generation()` now returns a typed immutable exact-owner/device/stream/generation view. Retirement evidence distinguishes exact END/CANCEL event ID/sequence/phase from resync/device-wide/mapping fences and is bounded by the existing non-evictable stream identity capacity. `SyntheticInputAdapter` requires exact CURRENT_ACTIVE for streamed POINTER/TOUCH BEGIN/UPDATE and exact CURRENT_ENDED terminal evidence for END/CANCEL before Scene preparation or Router admission. Stateless POINTER and WHEEL remain unchanged.

Verification: **132 F-02 direct tests / 197 six-file F-01+F-02 regression / 162 integration+adapter+router+SeatState composition tests passed**; ten allowlisted files compile and `git diff --check` passes. A repository-wide `pytest -q` was accidentally run and entered the prohibited `tests/l5` boundary; it is not acceptance evidence and is documented in `records/TEST_BOUNDARY_DEVIATION_2026-12-08_F02_FULL_PYTEST.md`. F-02 acceptance evidence and exact file allowlist are in `records/W4_13_A3_3_3_3_F02_STREAM_INSPECTION_IMPLEMENTATION_ACCEPTANCE_2026-12-08.md`.

F-02 did not close the query-to-Router TOCTOU race. F-03 static review identified independent SeatInputStateOwner and InputRouter reservations as necessary; the exact three-Runtime/four-test implementation was subsequently authorized and accepted. See `records/W4_13_A3_3_3_4_F03_ATOMIC_ADMISSION_STATIC_SCOPE_REVIEW_2026-12-08.md` and `records/W4_13_A3_3_3_5_F03_ATOMIC_ADMISSION_IMPLEMENTATION_ACCEPTANCE_2026-12-08.md`.

## 14. A3.3.3.5 F-03 paired admission reservation implementation acceptance (2026-12-08)

F-03 is ACCEPTED within the bounded in-process synthetic Adapter boundary. `SeatInputStateOwner` issues an exact-instance/device/seat/event reservation under its own lock; `InputRouter` issues an independent reservation bound to the exact event fingerprint and full immutable routing decision. `SyntheticInputAdapter` acquires Seat then Router, retains both through Router admission and exact Scene commit, and releases in reverse order on success/rejection. Scene commit failure or exception transfers both tokens with the exact cancellation into one bounded pending record; cancellation submission retry and Router acknowledgement must complete after caller-confirmed downstream reconciliation before either token is released. Adapter-local serialization protects bounded pending-cancellation capacity. The WHEEL prior-pointer-sample path is also reserved against later same-device mutation by exact retained sample event ID/sequence/mapping, without requiring its receipt sequence to equal the device's later unrelated sequence.

Conflicting same-device event/resync/disconnect, Seat/Device/Provider replacement, relevant mapping invalidation, Router provider/device replacement, stream/capture/cancellation and target/mapping/scope invalidation cannot overtake the reservation. Independent sibling DeviceRefs continue. Reservations are in-process, bounded by each owner's device capacity, exact-token-bound and have no time expiry or persistence claim.

Verification: **166 explicit tests across the four F-03 allowlisted test files passed**; all seven allowlisted Runtime/test files passed `py_compile`; `git diff --check` passed. Exact allowlist, deterministic race results, issue-closure audit, residual limitations and exclusions are in `records/W4_13_A3_3_3_5_F03_ATOMIC_ADMISSION_IMPLEMENTATION_ACCEPTANCE_2026-12-08.md`.

F-04 remains separate from F-03 and has now completed static scope review; see section 15 and `records/W4_13_A3_3_3_6_F04_FENCE_COORDINATOR_STATIC_SCOPE_REVIEW_2026-12-08.md`. Its implementation is the next candidate and requires separate authorization. A3.3 end-to-end interface acceptance remains BLOCKED pending F-04 and re-integration.

## 15. A3.3.3.6 F-04 fence reconciliation coordinator static scope review (2026-12-08)

Static review confirms that `SeatInputStateOwner.acknowledge_fences()` validates only that an exact contiguous delivered prefix was emitted; it cannot verify downstream SceneOwner reconciliation or Router cancellation submission/acknowledgement. Existing tests manually compose Scene → Router submit → Router ack → Seat prefix ack and inject failures at each stage. The coordinator must be the required integrated caller and process only one head fence at a time, re-reading/replaying that exact fact idempotently after failure; it must never acknowledge a later delivered fence.

The review found an additional same-DeviceRef ordering risk: mapping invalidation can emit a fence while the DeviceRef remains active. If later same-device events/resync advance the Router sequence before cancellation submission, Router can reject the older fence cancellation as STALE. The proposed F-04 slice therefore adds a SeatInputStateOwner pending-fence barrier for same-device events/resync/lifecycle changes, plus a Router exact fence reservation held from before Scene reconciliation through upstream prefix acknowledgement. Independent DeviceRefs remain available. If Router's exact DeviceRef was already disconnected before reservation, the coordinator must fail closed and retain the upstream fence rather than guess that downstream state is clean.

Proposed implementation allowlist (not authorized):
- Runtime: new `runtime/input_fence_coordinator.py`, `runtime/seat_input_state.py`, `runtime/input_router.py`.
- Tests: new `tests/test_input_fence_coordinator.py`, `tests/test_seat_input_state.py`, `tests/test_input_router.py`, `tests/test_input_pipeline_integration.py`.

The coordinator reads at most one fence per call, applies the exact Scene fence, submits and acknowledges the exact Router V2 cancellation, then acknowledges only that fence generation upstream. A bounded pending-head record retains the exact Router reservation across Scene/Router/upstream BACKPRESSURE or exceptions. The Router reservation is released only after upstream acknowledgement succeeds. No nested cross-owner locks, timers, durable journal, cross-process recovery or unbounded queue are proposed. SceneOwner's local fence ledger remains a separate lifecycle; F-03 Adapter pending-cancellation compensation also remains separate.

Acceptance covers head-of-line ordering, all four retry points, exact DUPLICATE replay, same-device barriers, sibling-device progress, Router teardown conflicts, inactive/sequence-overtaken Router fail-closed behavior, and the existing multi-DeviceRef POINTER/POINTER/TOUCH head/middle/tail matrix. Owner direct acknowledgement remains a caller responsibility: the coordinator cannot prevent unrelated consumers from calling the generic Owner API directly; integrated consumers must route through this coordinator.

Exact source evidence, the same-device sequence-overtake finding, full protocol, 3-Runtime/4-test allowlist, acceptance matrix and exclusions are in `records/W4_13_A3_3_3_6_F04_FENCE_COORDINATOR_STATIC_SCOPE_REVIEW_2026-12-08.md`. **Static review is COMPLETE; implementation is NOT AUTHORIZED.** Next candidate: A3.3.3.7 F-04 coordinator implementation pending one consolidated authorization. A3.3 end-to-end interface acceptance remains BLOCKED.


## 16. A3.3.3.7 F-04 fence coordinator implementation acceptance (2026-12-08)

F-04 is ACCEPTED within the bounded in-process synthetic Input/Scene/Router boundary. The authorized three Runtime + four test allowlist was respected. `SeatInputStateOwner` now holds same-DeviceRef event/resync/lifecycle progression while any exact upstream fence remains unacknowledged; sibling DeviceRefs continue. `InputRouter` issues a typed exact-instance-bound Router fence reservation, blocks conflicting same-device admission/lifecycle/capture/cancellation/invalidation/drain, and requires exact token-bound V2 cancellation acknowledgement before token release. New `InputFenceReconciliationCoordinator` processes at most one head fence per call in the order Scene reconciliation → Router cancellation submission → Router cancellation acknowledgement → Seat exact prefix acknowledgement → Router token release.

The coordinator retains one exact pending head and reservation across Scene exceptions, Router submission BACKPRESSURE, Router acknowledgement BACKPRESSURE and Seat prefix acknowledgement BACKPRESSURE. Exact DUPLICATE outcomes permit idempotent retry. Router inactive DeviceRef or sequence-overtaken cancellation fails closed before Scene mutation/upstream acknowledgement. Multiple fences on one DeviceRef remain head-of-line; same-device replacement remains held until the tail fence is reclaimed. A separate sibling DeviceRef remains able to progress.

Verification: **168 tests across the four F-04 allowlisted test files** plus **76 explicit F-01/F-02/F-03 adapter/contract/scene regression tests**; 244 selected tests across eight explicitly enumerated files passed. All seven allowlisted Runtime/test files passed `py_compile`; `git diff --check` passed. No repository-wide pytest, L5, kernel, namespace or device operation was run in this slice.

Residual boundary: the generic Owner direct-ack API still validates delivered contiguous prefixes, not downstream completion; integrated consumers must use this coordinator. Reservations are in-process only. If Router DeviceRef was already disconnected before reservation, the coordinator reports STALE and retains the upstream fence; lifecycle callers must order reconciliation before Router teardown. No durable journal, crash recovery, cross-process coordination, OS event loop, real device, driver, kernel, VM or hardware claim is made.

Exact protocol, tests, issue audit, exclusions and acceptance record: `records/W4_13_A3_3_3_7_F04_FENCE_COORDINATOR_IMPLEMENTATION_ACCEPTANCE_2026-12-08.md`. The A3.3 synthetic interface integration matrix is ACCEPTED. W4.13 is ACCEPTED within this bounded scope; production device/backend integration remains gated.
