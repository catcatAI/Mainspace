# W4.13-A0 — InputRouter Static Scope Review Acceptance

**Date:** 2026-12-07  
**Decision:** ACCEPTED — static source/contract review only  
**Next:** W4.13-A1 canonical input/1 schema/contract design review  
**Runtime/tests changed:** No  
**Tests executed:** None (static-only gate)  
**Hardware/device access:** None  
**Commit/push:** None

## Reviewed evidence

- runtime/inputrouting.py and tests/test_inputrouting.py
- runtime/display.py legacy DisplayBroker focus API
- runtime/spatial_contracts.py and runtime/focus_policy.py
- WindowManager, Workspace, DisplayMapping, Shell Composition and App lifecycle owners
- W4.10a state/focus, composition/coordinate, canonical owner, Composer, Spatial Start and privacy contracts
- W4.12 semantic tree/navigation/action/announcement boundaries
- Master plan A-grade safety constraints

## Findings

1. Legacy InputRouter is not canonical: mutable focus/grab and direct DisplayBroker.set_focus() conflict with FocusPolicy's sole keyboard-focus authority.
2. Single-surface grab overrides every event family, not per-pointer stream, and ignores modal/mapping/owner generations.
3. Event values lack trusted provider/device identity and generation, seat/session, monotonic sequence/clock domain, mapping generation and deterministic replay identity.
4. Mutable arbitrary payloads have no typed per-kind validation, byte/range limits or IME privacy contract.
5. deque(maxlen) silently evicts oldest events; critical transitions require explicit backpressure and no silent loss.
6. Wall-clock time.time() is unsuitable for monotonic event freshness/order.
7. Cancellation, disconnect fencing, owner-loss cleanup, duplicate/replay, stale ordering and bounded trace semantics are absent.
8. W4.10a §5.1 already freezes routing precedence; W4.13 must consume it exactly.
9. FocusPolicy/WindowManager/Workspace/DisplayMapping/Shell and W4.12 Accessibility retain authority; InputRouter owns normalized event/stream/capture only.
10. Privacy/Consent, trusted provider registry and real device authentication remain absent.

## Accepted architecture decision

InputRouter owns normalized ingress, device/stream lifecycle, per-pointer capture lease, bounded queues, replay receipts and cancellation. FocusPolicy alone owns global keyboard focus. OS Shell/modal preemption and Shell Composition own surfaces/scopes. DisplayMapping owns mapping identity/generation. WindowManager and Workspace own their state. Accessibility owns semantic tree/navigation/action. Text/IME is sensitive by default and cannot be exported to logs, announcements or AI context without canonical Privacy/Consent.

Routing precedence is fixed: OS scope/preemption → exact mapping generation → valid pointer-stream capture → exact hit owner → owner-local handling → neutral/no-fallthrough. Keyboard/text uses exact FocusPolicy target; wheel never inherits pointer capture.

## Frozen slices

- A1: neutral immutable input/1 event/device/stream/receipt contract.
- A2: pure in-memory InputRouter with fake providers, bounded queue/backpressure, generation fencing, capture/cancel/replay.
- A3: separately reviewed typed adapters to owner snapshots/requests.
- A4: test-only synthetic multi-owner integration acceptance.

Each slice has its own scope gate. A0 authorizes no runtime implementation.

## Validation and limitations

Static review only. No pytest or py_compile was run. No runtime, tests, shared contracts or owner implementations were modified. No raw input, evdev/HID/libinput/X11/Wayland, device node/ioctl, kernel, driver, firmware, VM, physical display/audio or hardware access occurred. This is not evidence of device support, latency, security certification or production OS integration.

A-grade host protection remains unchanged. No commit or push.
