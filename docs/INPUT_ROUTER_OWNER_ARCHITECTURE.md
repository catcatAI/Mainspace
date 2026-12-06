# W4.13-A2.1 — Bounded In-memory InputRouter Owner

**Maturity:** bounded deterministic in-process software reference  
**Implementation:** `runtime/input_router.py`  
**Tests:** `tests/test_input_router.py`  
**Contract:** `input/1` (`runtime/input_contracts.py`)  
**Hardware/backend:** NOT IMPLEMENTED / NOT AUTHORIZED

## 1. Owner boundary

`InputRouter` consumes immutable `InputEvent` values and an immutable `InputRoutingDecision` already resolved by a trusted caller. The router validates identity, monotonic per-device sequence/clock, modality-route compatibility, source-generation monotonicity, stream lifecycle, capture lease scope and bounded delivery capacity. It publishes immutable `DeliveryIntent` values.

It does not discover/authenticate physical devices, normalize raw hardware data, hit-test geometry, select keyboard focus, decide OS modal precedence, call owner APIs, mutate FocusPolicy/DisplayMapping/Shell/WindowManager/Workspace/Accessibility, or access hardware/platform services. Provider registration and route decisions are injected software bindings; this reference model does not prove OS authentication or caller trust.

The local `InteractionTargetRef(owner_id, target_id, owner_generation)` is intentionally not a `WindowRef`. It can identify Shell surfaces and subregions without inventing a shared spatial type. A3 must map canonical owner snapshots into this boundary through a separately reviewed adapter.

## 2. State and limits

All mutable transitions are serialized by one in-process `RLock`; no worker, timer, async task, thread, callback, filesystem, network, IPC or platform call is created. Constructor capacities are positive and bounded by hard maxima:

| State | Default cap | Hard cap |
|---|---:|---:|
| Provider bindings | 16 | 32 |
| Connected devices | 64 | 128 |
| Stream identities/high-water marks | 128 | 256 |
| Target queues | 64 | 128 |
| Intents per target | 64 | 128 |
| Receipts per device | 128 | 256 |
| Capture leases | 64 | 128 |
| Owner/mapping/scope revision ledgers | bounded by target/device/provider caps | same |

Capacity exhaustion fails explicitly (`BACKPRESSURE` or rejected grant); no `deque(maxlen)` or silent eviction is used for pending transitions. Receipt and cancellation history use bounded oldest-first retention. Per-device sequence remains monotonic, so an event older than the current sequence is stale even after its receipt ages out.

## 3. Provider, device and event ordering

Provider registration is keyed by owner/provider ID and requires strictly increasing provider generation on replacement. Replacing a provider disconnects and fences its devices. Device identity includes provider generation, device ID, device generation and seat; reconnect requires a strictly newer device generation. Disconnect cancels that device's live streams/captures and purges its queued intents before the device state is removed.

Each device has one strictly increasing sequence and one monotonic clock domain. Lower sequence or backwards timestamp in the same clock domain is `STALE`; a changed clock domain is rejected. Sequence gaps are not fabricated or repaired: accepted `DeliveryIntent.sequence_gap` reports the gap. Exact event-ID/fingerprint replay returns `DUPLICATE`; reusing an event ID with different content is rejected. Fingerprints remain bounded in memory for replay comparison only; receipt views never export payload or digest.

`DEFERRED` does not consume sequence, allowing the same event to be retried with a fresh decision. `BACKPRESSURE` likewise does not advance sequence. Neutral/rejected decisions consume a validated sequence as a rejected receipt, preventing silent reordering.

## 4. Route decision and freshness

A decision binds exact device/event/sequence, route class, outcome, target generation, DisplayMapping identity/revision where spatial, Shell scope identity/generation and source revision. Modality and route class must agree: key/text use focus-derived routes; pointer uses hit or exact capture; wheel always uses wheel-hit; touch/gesture/assistive remain separate. A2 validates the typed boundary but cannot independently prove that the caller actually consulted FocusPolicy or Accessibility authorization.

The router remembers bounded high-water revisions for target owners, mapping identities and Shell scopes. Older owner generation/source revision, mapping generation/revision or Shell scope generation fails closed. The model does not claim a cross-owner atomic snapshot: A3 must provide one coherent decision bundle or defer/neutralize the event. Mapping and scope invalidation APIs purge pending intents and cancel dependent streams/captures before later drain.

## 5. Streams and capture

Stream identity is exact `(DeviceRef, stream_id, generation)`. Only pointer/touch/gesture events may carry a stream. BEGIN creates a live stream only with a fresh generation and pins its modality/mapping; UPDATE/END/CANCEL require the exact live generation and unchanged modality/mapping. END/CANCEL closes the stream; the per-device stream-ID high-water mark prevents same-generation resurrection. Device replacement/disconnect and explicit mapping/target/scope invalidation fence dependent streams.

Capture is not inferred from payload. `grant_capture()` accepts an explicit typed `CaptureGrant` only for a live stream, with exact target generation, mapping identity and Shell scope generation. Captured routing is accepted only for pointer UPDATE/END/CANCEL on that exact stream and lease. It cannot route keyboard, text, wheel or another pointer. Lease invalidation removes the lease and cancels the stream before pending delivery can be drained.

Cancellation is idempotent while retained in bounded history. It never synthesizes key-up, text commit or gesture completion. This reference does not yet model physical key/button reset acknowledgements; uncertain device state must be treated as requiring an upper-layer reset/reconciliation.

## 6. Queue/coalescing/receipt privacy

Per-target queues are bounded. Only pointer UPDATE events with empty button state may coalesce, and only if stream generation, mapping identity/revision, coordinate space, selected target and Shell scope identity/generation all match. Key/button transitions, touch lifecycle, IME, assistive, BEGIN/END/CANCEL and other events are not coalesced. Queue drain is explicit and caller-driven.

`ReceiptView` exposes only event ID, sequence, status and fixed reason. It does not expose the event payload, text, fingerprint or digest. Stats expose only bounded cardinalities. No logging/persistence/export path exists. Text/IME payloads are held only as part of the bounded in-memory event/intent queue; Privacy/Consent policy is not implemented here.

## 7. Verification and limits

Focused tests cover provider/device generation, sequence gaps and replay conflicts, queue backpressure, pointer-only safe coalescing, button/touch/IME non-coalescing, modality isolation, capture stream binding, wheel isolation, defer/retry, clock regression, mapping/owner generation freshness, stream-generation reuse, mapping/scope/target preemption, disconnect purge, receipt redaction, bounded configuration and forbidden-import audit. This is synthetic/in-memory evidence only.

Not claimed: production input service, OS provider authentication, hit testing, modal arbitration, FocusPolicy/Accessibility integration, cross-owner atomicity, physical device support, evdev/HID/libinput/udev, kernel/driver/firmware, IPC/durable replay, security certification, latency guarantee, or hardware verification.
