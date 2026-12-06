# Input Event Contract — input/1

**Work package:** W4.13-A1  
**Maturity:** ACCEPTED — immutable typed software contract; no device/backend claim  
**Implementation:** runtime/input_contracts.py  
**Tests:** tests/test_input_contracts.py

## 1. Purpose and non-goals

input/1 is the neutral normalized-event language between trusted provider adapters and the future InputRouter owner. It describes events after a provider has interpreted a hardware/protocol report. It is not a hardware report format, Linux evdev ABI, HID descriptor model, driver API, IPC wire format, or production OS input service.

The contract owns only immutable identity/value definitions. It does not discover/authenticate devices, read clocks, assign focus, hit-test, choose a target, mutate Shell/WindowManager/Workspace/Accessibility, manage a physical device, or execute callbacks. No platform or device imports are permitted.

## 2. Identity and time

- ProviderRef: owner, provider ID, generation and typed trust class. It is injected by a future trusted composition boundary; fields supplied by an event are not authentication.
- DeviceRef: provider identity, device ID, connection generation and seat ID. Reconnection must create a new generation; old-generation events become stale at the future owner.
- InputStreamRef: device-scoped stream ID and generation. Pointer/touch/gesture lifecycle and cancellation are stream-specific.
- MonotonicStamp: monotonic nanoseconds plus explicit clock-domain ID. Values from different clock domains are not directly comparable; this contract does not infer cross-device time ordering.
- InputEvent.sequence: positive per-device sequence. Gap, duplicate, conflicting reuse and replay policy are enforced by A2, not by this value type.
- event_fingerprint: deterministic SHA-256 over normalized immutable event content. It is a replay aid, not anonymization or authorization. For text-bearing events it is privacy-sensitive and must not be persisted/logged absent a future Privacy/Consent decision.

## 3. Event families

| Kind | Payload | Notes |
|---|---|---|
| KEY | KeyPayload | Physical/logical normalized key identifier, pressed state and repeat count; no text interpretation |
| POINTER | PointerPayload | Pointer identity, bounded logical coordinates and button state |
| WHEEL | WheelPayload | Independent scroll deltas and explicit unit; never inherits pointer capture |
| TOUCH | TouchPayload | Contact identity, coordinates and optional normalized pressure |
| GESTURE | GesturePayload | Recognized gesture intent, distinct from raw touch contacts |
| TEXT_COMPOSITION | TextCompositionPayload | IME composition identity/revision/text/selection; sensitive by default |
| ASSISTIVE | AssistivePayload | Input modality command; does not grant accessibility action authority |

Kind/payload pairing is exact and validated. Spatial events require an exact DisplayMappingRef and explicit coordinate space. Non-spatial events cannot carry display mapping. Providers cannot select their own focus target.

## 4. Lifecycle, cancellation and receipts

- StreamCancellation is typed, stream-generation-scoped and carries a positive ingress sequence. A2 must make cancellation idempotent and reject late events for cancelled generations.
- InputReceipt carries router owner/generation, exact device generation, sequence, event ID, fingerprint, typed outcome and bounded reason. It is a value contract only; A2 defines replay semantics.
- Receipt outcomes include ACCEPTED, DUPLICATE, STALE, REJECTED, BACKPRESSURE and DEFERRED. Queue-full must be explicit; no silent eviction.
- Device disconnect/replacement, owner loss, mapping change, modal preemption, OS critical preemption, explicit cancellation and shutdown have distinct cancellation reasons.

## 5. Bounds and privacy

IDs are bounded to 256 UTF-8 bytes (key/command identifiers to 64); text composition is bounded to 4096 UTF-8 bytes; coordinate/pressure values must be finite and bounded; pointer button and gesture pointer collections are immutable and capped at 16. These are reference-model limits, not claims about every physical device.

Text/IME content is sensitive by default. No general trace, announcement, telemetry or AI-context export is authorized. A fingerprint containing text is still sensitive. Canonical Privacy/Consent authority is absent, so future adapters must keep text in a narrow in-process path and fail closed on export.

## 6. Frozen owner boundaries and routing policy

InputRouter may own normalized ingress, stream lifecycle, per-pointer capture leases, bounded queues, receipts and cancellation. It is not a focus/window/workspace/shell/accessibility/policy owner.

W4.10a docs/SPATIAL_STATE_AND_FOCUS_CONTRACT.md §5.1 remains authoritative:
1. OS critical/recovery and topmost blocking OS modal scope preempt incompatible capture.
2. Validate exact DisplayMapping identity/generation.
3. Reuse valid capture only for the exact pointer stream and owner/generation.
4. Otherwise resolve exactly one canonical hit owner against the same mapping generation.
5. Deliver only to that owner; decline does not fall through.
6. No-target/ambiguous input remains neutral.

Keyboard/text uses FocusPolicy's exact current focus target. Wheel does not inherit pointer capture. FocusPolicy alone owns keyboard focus; DisplayMapping owns mapping identity/generation; Shell owns modal/surface scope; WindowManager and Workspace own their state; Accessibility owns semantic navigation/action state.

## 7. Dependency direction

A1 imports only standard library plus neutral DisplayMappingRef / FocusTargetRef identities from runtime.spatial_contracts. It does not import concrete owner implementations. Future providers normalize source-specific reports into input/1; InputRouter consumes typed snapshots/ports and emits typed requests. Linux input/HID/evdev/libinput are research references, not Mainspace ABI.

## 8. Explicitly deferred

A1 does not implement provider registry/authentication, event sequencing/replay enforcement, queues/backpressure, capture arbitration, routing, hit testing, owner adapters, Privacy/Consent, IME delivery, IPC, persistence, physical clocks, raw device input, kernel/driver/firmware, or latency guarantees. Those are separately gated A2/A3 and W6.1-R/W8 work.

## 9. Hardware research handoff

W6.1-R1 Input generic upstream source/document/dependency research is now ACCEPTED; see `docs/INPUT_HARDWARE_RESEARCH_R1.md` and `research/input_hardware/R1_2026-12-07/SOURCE_MANIFEST.md`. It precedes W4.13-A3.0 static adapter scope review. It does not claim target-device compatibility or authorize driver build/install/load/run, device-node/sysfs/ioctl access or firmware operations; those remain W8 work.
