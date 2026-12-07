# W4.13-A3.2.2.3 — Device and Stream Generation High-water

**Status:** ACCEPTED  
**Implementation:** runtime/seat_input_state.py  
**Tests:** tests/test_seat_input_state.py  
**Parent scope:** docs/SEAT_INPUT_STATE_OWNER_SCOPE.md

## 1. Problem

The active device/contact maps are not sufficient to reject stale identities after retirement. Once a device disconnects, a seat is replaced, a provider generation changes, a touch/pointer stream ends, or a resync clears active streams, the active record may disappear. Without retained generation high-water, a stale BEGIN or registration could recreate an identity whose prior lifetime has already ended.

A3.2.2.3 retains bounded generation high-water independently from active state and bounded replay receipts.

## 2. Device identity

The device ledger key is the exact (ProviderRef, device_id) identity. Its value is the greatest successfully registered DeviceRef generation.

- Registration must strictly advance the retained device generation.
- Disconnect, replacement and seat retirement remove active contributions but do not erase the high-water.
- Reusing the same device generation is STALE, even if the old device is no longer active.
- A new provider generation is a distinct exact ProviderRef namespace; the provider owner/id high-water independently rejects rollback to an older provider generation.
- Reusing a known device identity with a strictly newer device generation is allowed.
- The ledger is bounded to 128 identities by default; a constructor may lower, never raise, the hard maximum. Unknown identities at capacity receive BACKPRESSURE. Existing identities may advance without evicting another identity.

The existing provider-generation ledger remains separately bounded to 32 provider owner/id identities. It retains the exact latest ProviderRef as well as its generation: ProviderRef fields, including InputTrustClass, cannot change while the provider generation stays the same. A classification change requires a newer provider generation. InputTrustClass is descriptive only and is not provider authentication. Device generation is not compared across different provider generations.

## 3. Stream identity

The stream ledger key is exact (DeviceRef, stream_id), shared across POINTER and TOUCH modalities. It stores the greatest successfully accepted BEGIN generation.

- BEGIN must strictly advance the retained stream generation.
- UPDATE/END/CANCEL must match the exact active InputStreamRef generation and existing stream ownership rules.
- END, CANCEL, resync, disconnect, provider/device replacement, mapping invalidation and seat replacement do not erase the generation high-water.
- A later lifetime must use a strictly newer generation.
- A stream ID cannot be simultaneously active in TOUCH and POINTER for one DeviceRef.
- A new stream identity at ledger capacity returns BACKPRESSURE before state mutation. Known identities may advance without evicting history.
- The ledger is bounded to 256 identities by default; a constructor may lower, never raise, the hard maximum.

Stream identity is scoped to exact DeviceRef, so a strictly newer DeviceRef generation starts a distinct stream namespace. Provider generation changes also produce a distinct DeviceRef namespace, while provider high-water prevents rollback to an old provider lifetime.

## 4. Atomicity and limits

Generation ledgers are not replay receipts and are not subject to receipt FIFO eviction. Their entries are identity safety high-water, not cache entries.

Capacity is checked before publishing a new device or stream lifetime. BACKPRESSURE leaves the owner revision, active contributions, sequence state, and all existing high-water entries unchanged. No unknown identity is admitted by evicting an older high-water entry.

Constructor limits:
- max_device_identities: 1–128 (default 128)
- max_stream_identities: 1–256 (default 256)

The owner continues to use exact immutable ProviderRef, DeviceRef, SeatRef and InputStreamRef values. No identity is inferred from strings alone.

## 5. Verification

The A3.2.2.3 focused tests cover:
- stale device generation after disconnect and seat replacement;
- device identity capacity, non-eviction and newer-generation reuse;
- provider-generation replacement and rollback rejection, including same-generation ProviderRef trust-class mutation rejection;
- stream high-water across END, CANCEL and resync;
- stream identity capacity with unchanged revision on BACKPRESSURE;
- shared POINTER/TOUCH stream namespace collision;
- exact DeviceRef stream namespace across device replacement;
- hard maximums and lowerable constructor limits.

The accepted implementation remains a bounded in-process synthetic reference. It does not authenticate providers, persist high-water across owner restart, perform hardware discovery, or integrate with Device Broker/InputRouter. The 41 focused tests and 301 selected input/router/spatial/cross-owner regression tests passed for this acceptance.
