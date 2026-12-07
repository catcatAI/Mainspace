# W4.13-A3.2.2.0 — SeatInputStateOwner Scope Review

**Decision:** ACCEPTED — pure in-process state ownership and API scope only  
**Date:** 2026-12-07  
**Prerequisites:** W4.13-A3.1.1 shared contracts, A3.2.0 adapter scope, A3.2.1 compatibility projection ACCEPTED  
**Runtime/test changes:** none in the A3.2.2.0 scope-review slice  
**Implementation:** A3.2.2.1 and A3.2.2.2 ACCEPTED at bounded in-process reference maturity  
**Implementation:** A3.2.2.1, A3.2.2.2 and A3.2.2.3 ACCEPTED at bounded in-process reference maturity
**Current next:** W4.13-A2.1.1 — lossless InputStreamCancellationV2 control path in InputRouter  
**Provider/backend:** deterministic synthetic providers only  
**Hardware/OS access:** NOT AUTHORIZED

## 1. Purpose and ownership decision

`SeatInputStateOwner` is the canonical bounded in-process owner for the aggregate input state of one or more logical seats. It answers **what state is currently known to be held or active across the devices contributing to a seat**. It does not decide where an event is routed or what UI target receives it.

The owner is deliberately separate from A2.1 `InputRouter`:

- SeatInputStateOwner owns device contributions, per-modality baseline validity, aggregate key/button/contact state, pointer-position samples, resync fencing and state receipts.
- InputRouter owns event admission/replay, stream lifecycle, capture leases, delivery queues and router receipts.
- FocusPolicy owns keyboard focus. InteractionSceneOwner will own spatial geometry/hit testing and capture-grant authority.
- The provider/Device Broker boundary owns provider authentication in its separately scheduled W6.12 work; `InputTrustClass` is not authentication.

No owner callback, routing, focus selection, hit test, OS access, persistence, cross-process coordination or hardware operation belongs here.

## 2. State model

### 2.1 Identity and lifecycle

- Every state operation binds an exact `SeatRef(owner_id, seat_id, generation)`, `ProviderRef` and `DeviceRef`; identity and generations are never inferred from string IDs alone.
- The owner has a stable owner ID/generation and a monotonic owner revision. Every externally visible state transition publishes a new immutable snapshot revision; rejected/duplicate/no-op operations do not mutate state.
- A seat ID may be reintroduced only with a strictly newer SeatRef generation. Replacing a seat generation retires all old-generation device contributions, contacts, pointer samples, receipts eligible for live lookup and baseline readiness. Old references become stale and cannot mutate the new seat.
- Provider generation replacement revokes every device contribution under the old provider generation. Device generation replacement revokes only that exact device identity's old contribution. Disconnect/revoke removes the device from the seat's participating-device set, releases its aggregate contribution, clears its pointer samples and contacts, and invalidates its active stream references.
- Same exact registration may be idempotent. Same identity/generation with a different profile is a conflict, not an update. Generation must strictly increase for replacement.

### 2.2 Explicit device input profile

`DeviceRef` does not declare which modalities a device can produce. The owner therefore requires a typed immutable `DeviceInputProfile` at registration. It declares a non-empty subset of the first-wave state modalities:

- `KEYBOARD`: key-code contribution set;
- `POINTER`: pointer-button contribution set and one declared logical `pointer_id` for the initial implementation;
- `TOUCH`: contact contribution set.

The first implementation rejects profiles with no supported state modality, duplicate/unknown modalities, multiple pointer IDs, unsupported gesture/text/assistive modalities, or profile cardinalities above fixed limits. Wheel is an event route, not a held-state modality; its target/sample freshness uses the seat's pointer samples. A later multi-pointer device design requires a separately versioned profile/baseline contract; it is not silently guessed here.

A device's declared modality set is authoritative for aggregation membership. A device that does not declare KEYBOARD does not make the seat keyboard baseline unknown. A newly registered device that declares KEYBOARD does make the aggregate keyboard state UNKNOWN until that device supplies a complete baseline. This prevents an uninitialized keyboard from hiding a key it may already be holding.

### 2.3 Per-device contributions and seat aggregation

Each registered device has an independent contribution for each declared modality, with validity `UNKNOWN` or `COMPLETE`.

- Keyboard contribution: set of canonical provider key-code strings. No layout translation, modifier interpretation, shortcut policy or text interpretation occurs here.
- Pointer contribution: set of canonical button strings plus the most recent valid logical pointer sample for the device's declared pointer ID. A button update is a complete current button-set snapshot, not an inferred press/release delta.
- Touch contribution: map of active contact IDs to their exact `InputStreamRef` (including device and stream generation). Contact IDs are scoped to a DeviceRef; two devices may use the same contact ID without collision.

Seat aggregate key and button sets are the union of the COMPLETE contributions from every device declaring that modality. A key/button remains active while **any** participating device still contributes it. Releasing it on one device removes only that device's contribution. The owner never derives a release for another device.

Touch aggregate contacts are the set of exact `(DeviceRef, contact_id, stream_generation)` identities, not a lossy union of contact-ID strings. Each contact remains bound to its original stream generation until END/CANCEL, device revoke or resync fencing.

A seat modality is `COMPLETE` only when at least one registered device declares that modality and every currently registered device declaring it has a COMPLETE contribution. If there are no participating devices, the aggregate is `UNKNOWN`, not vacuously COMPLETE. If any participating device becomes UNKNOWN, the entire seat modality becomes UNKNOWN and state-dependent delivery for that modality must fail closed. The snapshot may retain diagnostic known contributions separately, but must not publish their union as a complete truth.

### 2.4 Pointer samples for wheel targeting

The owner retains one latest pointer sample per registered pointer device, bound to exact provider/device/seat generations, pointer ID, DisplayMappingRef, coordinate space, event ID/sequence and MonotonicStamp. Samples are invalidated on device/provider/seat generation change, mapping replacement, state-loss resync and pointer profile replacement.

The owner does not compare monotonic timestamps from different clock domains. A query for a wheel event may select only samples in the event's clock domain, strictly earlier than the wheel event, within the A3.2.1 100 ms freshness bound, bound to the exact event DisplayMappingRef, and not from the same event. If multiple samples qualify, choose the greatest timestamp; ties use a documented stable identity ordering (provider owner/id/generation, device ID/generation, pointer ID, sequence). If no sample qualifies, wheel targeting defers; it never reuses an expired or cross-clock sample. The scene owner still performs a fresh wheel hit test at the selected point.

## 3. Input transition semantics

The owner consumes only input/1 `InputEvent` values wrapped by an exact input/2 `InputEventEnvelopeV2`, so every update is bound to SeatRef and provenance. It does not mint events or alter the envelope.

- KEY: `KeyPayload.key_code` is the canonical contribution key. BEGIN with `pressed=True` adds it; END/CANCEL with `pressed=False` removes it; REPEAT with `pressed=True` does not change held state. Invalid phase/payload combinations are rejected. Repeat scheduling/authority remains upstream; this owner neither synthesizes nor forwards repeats.
- POINTER: the exact declared pointer ID is required. `PointerPayload.buttons` replaces the complete per-device button set for that sample. The logical coordinate/mapping sample is updated atomically with that contribution. A pointer event from a device whose pointer baseline is UNKNOWN cannot establish a complete button state by inference.
- TOUCH: BEGIN creates a contact only when no contact with that exact device/contact ID is active and the stream ID equals the contact ID. UPDATE requires the exact active stream generation. END/CANCEL removes only that exact contact generation. No retargeting, gesture recognition, palm rejection or touch-to-mouse emulation occurs here.
- Unsupported kinds/modalities, mismatched seat/device/provider generations, unknown device/profile, stale sequence, invalid stream transition, mapping mismatch or capacity exhaustion produce typed non-success receipts and no partial contribution mutation.

For state mutation the owner keeps a per-device source-sequence high-water and a bounded recent event-ID/fingerprint receipt window. Exact replay is idempotently reported as DUPLICATE; reuse of an event ID with different content, or an old sequence, is rejected. A forward sequence gap fences all declared state modalities for that device to UNKNOWN and returns RESYNC_REQUIRED; the event that exposed the gap is not applied. This is state-contribution integrity, not a replacement for InputRouter's independent ingress/replay ledger.

## 4. Baseline, UNKNOWN and resynchronization

### 4.1 Registration baseline

Registration starts every declared modality at UNKNOWN. Before state-dependent delivery for a modality can be considered safe, every currently participating device for that modality must have supplied a complete baseline. A complete baseline replaces that device's entire contribution; it is not merged as a set of newly pressed items. An UNKNOWN baseline clears that device's contribution and keeps the aggregate modality UNKNOWN.

### 4.2 InputStateResync

`InputStateResync` is a control operation, never an ordinary user event. It must match the exact current provider/device/seat generations and device clock domain. Its `snapshot_revision` must strictly advance that device's accepted resync revision. The lost sequence interval must be valid relative to the device's accepted sequence high-water; overlapping, reversed or stale intervals are rejected.

On an accepted resync, the owner first fences the device's state-derived streams/contacts and clears its key/button/contact contributions and pointer samples. All declared modalities become UNKNOWN. It then applies only the supplied COMPLETE baselines; omitted modalities remain UNKNOWN. This is intentionally conservative: a partial baseline cannot imply that an omitted modality was unaffected by the lost event interval. The resync receipt reports the exact generations, provider snapshot revision, resulting owner revision/fence generation and status.

A complete keyboard baseline replaces the device's entire key-code set. A complete pointer baseline replaces its entire button set but does not restore a pointer position; a fresh pointer event is required before the device can contribute a wheel-position sample. UNKNOWN baselines must be empty.

**Touch baseline limitation:** current `ModalityBaseline.active_items` contains only strings and cannot faithfully restore a touch contact's exact `InputStreamRef` generation. Therefore this implementation scope accepts TOUCH `UNKNOWN` or `COMPLETE` with an empty contact set only. A non-empty COMPLETE touch baseline is rejected; after touch state loss, touch remains UNKNOWN until the provider can prove an all-contacts-up baseline (or the device is replaced/reconnected with a complete empty baseline). Supporting restoration of active contacts requires a separately reviewed typed touch-contact baseline extension; do not encode stream generations into ad-hoc strings.

### 4.3 Recovery and release

A modality returns to COMPLETE only through an exact complete baseline or a new device registration/replacement whose baseline is complete. Ordinary incremental events cannot repair UNKNOWN because unseen held items may still exist. Disconnect/revoke removes that device from aggregate participation; if no other declared devices remain, modality readiness returns to UNKNOWN rather than claiming an empty COMPLETE seat state.

The owner emits typed cancellation/fence facts for every active stream/contact invalidated by resync, device/provider revoke, seat-generation replacement or owner shutdown. It does not directly call InputRouter. A later adapter/handoff must translate these facts to A2.1 `CancellationReason` only where semantics are lossless; `UPSTREAM_STATE_LOSS` remains a distinct v2 reason and must not be disguised as an ordinary Input/1 cancellation. Router cancellation and state-owner mutation are separate ordered operations with an explicit fence generation; state-dependent event delivery remains blocked until the router has fenced affected streams and the baseline is complete.

## 5. Immutable API proposal for A3.2.2.1

The implementation slice may add only `runtime/seat_input_state.py` and `tests/test_seat_input_state.py`.

Proposed public immutable values:

- `DeviceInputProfile`: exact DeviceRef, declared supported state modalities, one pointer ID when POINTER is declared.
- `SeatInputStateOwner`: bounded owner ID/generation; methods `register_device(profile, seat)`, `apply_event(envelope)`, `apply_resync(control)`, `disconnect_device(device, reason)`, `replace_seat(seat_ref)`, `invalidate_mapping(mapping)`, `shutdown()` and read-only `snapshot(seat_ref)` / `receipt(device, event_id)`.
- `SeatInputStateSnapshot`: exact SeatRef, owner revision, per-modality validity, aggregate pressed keys/buttons, exact active touch contacts, per-device pointer samples and state fence generation.
- `SeatInputStateReceipt`: typed status (`APPLIED`, `DUPLICATE`, `STALE`, `REJECTED`, `RESYNC_REQUIRED`, `BACKPRESSURE`), exact event/control identity, owner revision/fence generation and bounded reason code.
- `SeatStateFence`: exact seat/device/stream identity, typed v2 cancellation reason, and strictly increasing fence generation; a control fact, not an input event.

The owner returns immutable snapshots/receipts; callers cannot mutate internal contribution sets. Snapshot queries are side-effect free. No callback-based API. Avoid exposing internal mutable dictionaries or a public generic `set_state()` escape hatch.

## 6. Boundedness and deterministic limits

Initial hard limits (constructor may lower but never raise them):

| Resource | Hard limit |
|---|---:|
| Seats | 16 |
| Devices per owner | 128 |
| Devices per seat | 32 |
| Provider generations tracked | 32 |
| Key codes per device | 256 |
| Pointer buttons per device | 32 |
| Active touch contacts per device | 16 |
| Pointer samples per seat | 32 (one per pointer device) |
| Recent event receipts per device | 256 |
| Resync receipts per device | 64 |
| Active stream/contact fence entries | 256 |

Capacity is checked before mutation. No partial update on BACKPRESSURE. Old receipts may be evicted FIFO within their per-device cap; live active state, current generations, current baselines and fence high-water marks may never be evicted to make room. If a high-water/fence ledger cannot retain a new identity safely, reject admission rather than forget anti-replay state.

## 7. Locking, publication and failure behavior

The reference owner is deterministic and in-process. A single short owner lock serializes each state transition and snapshot publication. No callback, await, cross-owner call, I/O, logging of payloads or user code runs under that lock. Validate and calculate a candidate transition before publication; capacity or validation failure leaves the prior immutable snapshot unchanged. Snapshot reads return immutable detached values. Owner revision increments once per successful externally visible atomic transition, including baseline/resync/revoke; duplicate/rejected operations do not increment it.

No cross-owner lock nesting is permitted. A3.2.4 adapters collect snapshots independently and validate the complete provenance vector; they do not ask SeatInputStateOwner to call Shell, FocusPolicy, SceneOwner or InputRouter.

## 8. Explicit implementation allowlist and exclusions

A3.2.2.1 may implement only the API and semantics in §§2–7, with deterministic synthetic fixtures. It may add the two files named above and update the corresponding docs/status/plan/acceptance indexes.

It must not modify:

- `runtime/input_contracts.py`, `runtime/spatial_contracts.py`, `runtime/input_router.py`, `runtime/input_adapter_contracts.py`, FocusPolicy, Shell, WindowManager or DisplayMapping;
- InputRouter adapters, InteractionSceneOwner, hit-test algorithms, capture-grant authority or production orchestrators;
- W6.11 schemas, W6.12 Device Broker, provider authentication or platform backends;
- filesystem, persistence, IPC, kernel, driver, firmware, udev, logind, libinput, device nodes, VM or physical hardware.

The current touch-baseline limitation is an explicit gate, not permission to modify shared contracts opportunistically. If implementation reveals that the frozen shared contract cannot safely express a required behavior, stop and open a separately versioned contract review.

## 9. Acceptance matrix for A3.2.2.1

1. Exact SeatRef/provider/device generation matching; stale generations cannot mutate newer state.
2. Device profile modality membership controls aggregate participation; unknown new devices block only declared modalities.
3. Multi-keyboard same-key holds: release from one device does not clear another device's hold.
4. Multi-device pointer-button holds follow the same union/release rule.
5. Complete baselines replace contributions; UNKNOWN clears the device contribution and makes the aggregate modality UNKNOWN.
6. Aggregate COMPLETE requires at least one participant and every participant COMPLETE.
7. Touch identity includes exact DeviceRef/contact/stream generation; stale UPDATE/END cannot affect a newer contact.
8. Non-empty COMPLETE touch resync baseline is rejected; no ad-hoc generation encoding.
9. Sequence gaps fence state and require explicit resync; exact replay is duplicate, altered replay is rejected.
10. Resync clears all declared modalities first; omitted baselines remain UNKNOWN; snapshot revision and lost interval are checked.
11. Pointer samples are invalidated by resync/revoke/mapping change; wheel sample query enforces exact mapping, same clock, prior timestamp and 100 ms freshness with deterministic tie-break.
12. Disconnect/provider revoke/seat generation replacement removes only exact contributions and emits typed fence facts.
13. Capacity/backpressure leaves state unchanged; active state and anti-replay/fence high-water cannot be evicted.
14. Immutable snapshots/receipts, deterministic ordering, one atomic revision per successful transition, no callbacks/I/O/cross-owner locks.
15. Selected focused and cross-owner regressions pass; A2.1 InputRouter and all shared contracts remain unchanged.

## 10. Decision and next step

A3.2.2.0 is **ACCEPTED at static/API scope maturity only**. It freezes the state ownership model, per-device contribution/seat aggregation semantics, baseline and resync rules, exact touch-baseline limitation, pointer-sample handoff, boundedness, locking and the A3.2.2.1 two-file implementation allowlist. No runtime or tests were modified and no tests are claimed for this scope review.

A3.2.2.0 scope decision remains ACCEPTED. A3.2.2.1 state-owner implementation and A3.2.2.2 fence delivery/acknowledgement are ACCEPTED at bounded in-process synthetic reference maturity. See records/W4_13_A3_2_2_1_SEAT_INPUT_STATE_ACCEPTANCE_2026-12-07.md and records/W4_13_A3_2_2_2_SEAT_INPUT_STATE_FENCE_DELIVERY_ACCEPTANCE_2026-12-07.md. W4.13-A3.2.3.1 InteractionSceneOwner and W4.13-A3.2.1.1 target-owner/object-generation projection correction are also ACCEPTED. NEXT = W4.13-A3.2.4 — first-wave synthetic KEY/POINTER/WHEEL/basic TOUCH adapters.


## 11. A3.2.2.1 implementation outcome

The frozen two-file allowlist was followed: runtime/seat_input_state.py and tests/test_seat_input_state.py were added. The reference owner implements exact generation binding, modality profiles, per-device contribution sets, fail-closed seat aggregation, complete/unknown baseline replacement, conservative resync fencing, bounded replay receipts, exact touch stream identity, pointer sample freshness and deterministic wheel sample selection. Public snapshots and receipts are immutable detached values; no cross-owner calls or OS/device access are performed.

The implementation adds pointer capture stream fence tracking only as cancellation evidence; it does not replace InputRouter stream lifecycle or capture authority. Touch stream generations remain exact, and non-empty COMPLETE touch baselines are still rejected by design.

Verification: 26 focused owner tests, 123 combined input/router/contract tests and 121 cross-owner regression tests passed; targeted py_compile and git diff --check passed. A separate accidental unfiltered test invocation included prohibited L5 tests; its exact outcome and containment are recorded in records/TEST_BOUNDARY_DEVIATION_2026-12-07_A3_2_2_1.md and are not counted as A3.2.2.1 acceptance evidence.

A3.2.2.1 does not implement Router handoff/orchestration, InteractionSceneOwner, hit testing, synthetic adapters, Device Broker, serialization ABI, platform services or hardware. It is a bounded in-process reference owner only.


## 12. A3.2.2.2 implementation outcome: fence delivery acknowledgement

W4.13-A3.2.2.2 and A3.2.2.3 are ACCEPTED. Generation high-water details are in docs/SEAT_INPUT_STATE_GENERATION_HIGHWATER.md and records/W4_13_A3_2_2_3_DEVICE_STREAM_GENERATION_HIGHWATER_ACCEPTANCE_2026-12-07.md. The owner now exposes read_fences(after_generation=None, limit=None) and acknowledge_fences(through_generation). read_fences advances a monotonic delivery high-water and returns immutable SeatStateFence facts; the default cursor starts at the acknowledged high-water for at-least-once retry, while explicit cursors page forward. A cursor cannot skip beyond the delivered high-water or revisit an acknowledged prefix.

acknowledge_fences accepts only an exact emitted fence generation that ends a contiguous prefix of the ordered fence-fact stream and has already been delivered. The owner advances the state-fence epoch once for each invalidation, then assigns subsequent increasing generations to the individual emitted stream-fence facts. Therefore integer gaps may represent the invalidation epoch itself; when no stream exists, the epoch is the only generation advance. These non-emitted epoch values are not acknowledgeable fence facts. Contiguity is defined over the ordered emitted fence-fact stream, not every integer. Acknowledgement removes only the delivered prefix from the retained list and releases capacity. It does not mutate input state or increment the owner revision. Unacknowledged facts, active contacts, current state and fence high-water are never evicted. Read/ack remains available after owner shutdown so final fences can be drained. Capacity exhaustion remains fail-closed.

The 256-entry limit now bounds outstanding unacknowledged fence facts rather than the lifetime total. Adapters may acknowledge only after all required downstream operations have succeeded; a read is not proof of downstream completion.


## 13. A3.2.2.3 implementation outcome: device and stream generation high-water

W4.13-A3.2.2.3 is ACCEPTED. The owner retains non-evictable identity high-water ledgers:

- Per (exact ProviderRef, device_id), DeviceRef.generation must strictly advance after disconnect, active-device replacement or seat-generation retirement. A new provider generation uses a distinct exact ProviderRef key, so its device generation namespace can begin independently.
- Per (exact DeviceRef, stream_id), InputStreamRef.generation must strictly advance on every new BEGIN after END/CANCEL, resync, revoke, disconnect or other stream retirement. The stream identity namespace is shared by POINTER and TOUCH; the same stream ID cannot be active in both modalities at once.
- A stream identity is recorded only when its BEGIN is accepted. Rejected, stale or backpressured BEGIN does not consume the generation high-water.
- Provider generation is monotonic per (provider owner ID, provider ID). ProviderRef fields, including InputTrustClass, cannot change within the same generation; changing the declared classification requires a new provider generation. InputTrustClass remains descriptive and is not provider authentication.
- High-water remains after active state is removed. The exact DeviceRef is part of the stream key, so a genuinely newer DeviceRef may begin a fresh stream-generation namespace.
- Hard caps: 128 device identity entries and 256 stream identity entries; constructor values may lower but never raise. No eviction. A new identity at capacity returns BACKPRESSURE before state mutation; an already-known identity may advance its generation without consuming another entry.

This prevents old DeviceRef/InputStreamRef values from being resurrected into a new seat/device generation and aligns the state owner with InputRouter's stream-generation rules. Detailed accepted semantics and the regression matrix are in docs/SEAT_INPUT_STATE_GENERATION_HIGHWATER.md. The implementation remains an in-process reference; it does not authenticate providers or operate hardware.

## 13. A3.2.2.3 implementation outcome: retired identity generation high-water

W4.13-A3.2.2.3 is ACCEPTED. Device generation high-water is retained for exact (ProviderRef, device_id) identities after disconnect/replacement/seat retirement. Stream generation high-water is retained for exact (DeviceRef, stream_id) identities after END/CANCEL/resync/revocation and is shared across POINTER and TOUCH. Both ledgers are bounded and non-evictable: defaults 128 device identities and 256 stream identities, lowerable but never raisable. Unknown identities at capacity fail with BACKPRESSURE; existing identities may advance. Provider owner/id generation rollback remains independently rejected by the 32-entry provider ledger. See docs/SEAT_INPUT_STATE_GENERATION_HIGHWATER.md and the A3.2.2.3 acceptance record. Focused suite: 39 passed; selected cross-owner/input/router regression: 301 passed.
