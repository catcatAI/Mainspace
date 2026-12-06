# W4.13-A1 — input/1 Contract and Schema Acceptance

**Date:** 2026-12-07  
**Decision:** ACCEPTED — immutable typed software contract  
**Runtime owner:** Not implemented (A2)  
**Hardware/backend:** NOT AUTHORIZED  
**Commit/push:** None

## Scope

Implemented the neutral input/1 value contract in runtime/input_contracts.py and focused contract tests in tests/test_input_contracts.py. Added docs/INPUT_EVENT_CONTRACT.md.

The schema covers ProviderRef, DeviceRef/generation/seat, MonotonicStamp/clock domain, InputStreamRef/generation, typed payloads for key/pointer/wheel/touch/gesture/text-composition/assistive input, immutable InputEvent, deterministic SHA-256 fingerprint, InputReceipt outcomes and typed StreamCancellation reasons.

Validation includes provider/device identity agreement, positive sequence/generation, exact kind/payload pairing, explicit mapping/coordinate space for spatial events, no provider-selected focus target, bounded IDs/text/collections/coordinates and finite numeric values.

## Validation

- python3 -m pytest -q tests/test_input_contracts.py: **8 passed**
- python3 -m py_compile runtime/input_contracts.py tests/test_input_contracts.py: passed
- git diff --check: passed

## Decisions and limitations

1. The contract describes normalized software events, not raw HID/evdev reports or a platform ABI.
2. Device/provider identities are structural references only; trusted provider registration/authentication is deferred to A2/A3/platform security.
3. Monotonic timestamps carry explicit clock-domain identity; cross-domain ordering is not inferred.
4. Fingerprints support deterministic replay comparison but are not anonymization. Text-bearing event fingerprints remain sensitive.
5. Queue policy, replay enforcement, cancellation state machine, capture, routing and receipts are not runtime implemented in A1.
6. Privacy/Consent authority is absent; text/IME export remains blocked.
7. DisplayMappingRef is required for spatial events. Hit testing and canonical owner selection remain later adapter responsibilities.
8. Hardware research is a separate evidence task: W6.1-R1 Input follows A1 and must precede A3 adapter scope. It does not authorize driver execution or hardware access.

No legacy InputRouter, FocusPolicy, DisplayBroker, shared spatial contract or device backend was modified. No raw input service, device node, ioctl, sysfs write, driver, firmware, kernel, VM or physical hardware was accessed. This acceptance does not establish hardware support, production OS input, security certification or latency guarantees.

**Next:** W4.13-A2 pure in-memory InputRouter owner scope review (separate gate).
