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

The existing A3.2.4.1 unit tests use real InputRouter and exact projection/state receipt contracts but several adapter branch tests use a small SceneOwner test double. The A3.3.1 successful-path evidence must therefore use the actual SeatInputStateOwner and InteractionSceneOwner together with the actual projection, adapter and Router. The current implementation has 34 real-owner integration tests in the single-file allowlist. The selected combined integration/adapter/router/SeatInputStateOwner suite has 113 passing tests; the selected cross-owner input/contracts/router/seat-state/scene/adapter/Shell/display/accessibility regression suite has 449 passing tests. This is still interim evidence, not final A3.3.1 acceptance.

### Current coverage and residual disposition

- KEY, POINTER BEGIN/UPDATE/END/CANCEL, WHEEL and TOUCH BEGIN/UPDATE/END/CANCEL: covered through real owner composition.
- No-capture and OS_MODAL pointer routes: covered; neither publishes a pointer capture.
- Exact adapter replay, changed-content replay, receipt eviction and substitution with a different-but-valid owner receipt: covered; stale/changed inputs fail before Router admission where the exact evidence is available.
- Router queue BACKPRESSURE, cancellation-control BACKPRESSURE/retry, adapter pending-cancellation capacity and SeatInputStateOwner stream-identity capacity: covered with cross-owner state invariants.
- Scene revision races and injected touch commit failure: exact cancellation compensation; no partial SceneOwner publication.
- Mapping invalidation, UNKNOWN baseline, Device/Seat generation replacement and Provider generation replacement: stale/fail-closed before Router admission.
- Device disconnect SeatStateFence delivery, malformed-but-contract-valid fence rejection, exact Router cancellation, Router acknowledgement, SeatInputStateOwner fence-prefix acknowledgement, exact replay idempotency before reclamation, exact replay after all three owners reclaim their payload records, and multi-stream bounded fence reads with unread-prefix rejection and staged downstream reconciliation, and real SceneOwner shutdown BACKPRESSURE with multiple live bindings (atomic no-partial-retirement), and real SeatInputStateOwner device-disconnect BACKPRESSURE when its fence ledger cannot retain every active stream obligation (no device revocation or downstream mutation), and Router cancellation-acknowledgement BACKPRESSURE after downstream reconciliation with exact retained fact and ack-only retry, and upstream SeatInputStateOwner fence-prefix acknowledgement BACKPRESSURE after downstream completion with exact-fact retry/idempotent downstream replay, and Router cancellation submission BACKPRESSURE after SceneOwner cleanup while retaining the upstream fence until Router acceptance/acknowledgement: covered. Invalid fence leaves SceneOwner capture, Router state and upstream acknowledgement cursor unchanged; only the exact fence proceeds.
- **OPEN interface gap:** a still-retained receipt for a stream generation superseded by a later BEGIN is not rejected before Router admission. SceneOwner rejection and exact cancellation preserve final state, but early stale rejection is not proven. Evidence and required follow-up interface semantics are in `records/W4_13_A3_3_1_STREAM_GENERATION_REPLAY_DISPOSITION_2026-12-07.md`.

A3.3.1 remains IN PROGRESS until the remaining failure/fence permutations are reviewed and the Stream-generation gap is either closed in a separately authorized interface slice or explicitly accepted as a documented residual with a clear maturity boundary. No runtime/shared-contract changes are permitted in A3.3.1.
