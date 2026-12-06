# InputRouter Owner — W4.13-A0 Static Scope Review

**Gate:** W4.13-A0  
**Decision:** ACCEPTED — static source/contract review only  
**Legacy implementation:** runtime/inputrouting.py (prototype; not canonical)  
**Hardware/backend:** NOT AUTHORIZED; A-grade host protection unchanged

## 1. Purpose and decision

W4.13 establishes the OS-owned normalized input-event routing boundary. InputRouter accepts events from explicitly injected trusted software providers; validates identity, generation, sequence and freshness; resolves the frozen OS routing precedence; and publishes bounded delivery intents.

InputRouter is not a focus, window, workspace, shell, accessibility, policy, compositor, device-driver or application-lifecycle owner. It must never directly mutate those owners. The existing runtime/inputrouting.py is a legacy prototype, not the canonical implementation.

A0 is documentation/static review only. No runtime/tests changes, pytest/py_compile, device nodes, live hardware, input services, kernel/VM/display hooks.

## 2. Static findings

Reviewed runtime/inputrouting.py, tests/test_inputrouting.py, DisplayBroker focus APIs, spatial_contracts.py, focus_policy.py, WindowManager/Workspace/DisplayMapping/Shell/App lifecycle owners, W4.10a contracts, W4.11 owner boundaries, W4.12 accessibility owners and A-grade safety policy.

Findings:
1. Legacy InputRouter owns mutable _focus and _grab; set_focus() directly mutates DisplayBroker focus. This conflicts with W4.11 FocusPolicy as sole global keyboard-focus owner.
2. Legacy grab is one surface ID and unconditionally overrides every event kind. It does not distinguish pointer streams, wheel, keyboard/text, gesture, modal scope or owner generation.
3. Event schema lacks trusted provider/device identity and generation, seat/session, per-device sequence, monotonic clock domain, mapping generation, target owner generation and deterministic replay fingerprint.
4. Payload is mutable/untyped, with no per-kind schema, byte/depth/range limits, IME transaction or text privacy class.
5. deque(maxlen) silently evicts the oldest queued event. Key/button transitions, cancellation and composition require explicit BACKPRESSURE; no silent loss.
6. Timestamp uses time.time(); wall-clock changes and mixed clock domains make freshness/order unsuitable. Future contract uses injected monotonic timestamps with explicit clock-domain identity.
7. No explicit cancellation, owner-loss cleanup, device disconnect generation fence, duplicate/replay handling, late/out-of-order rejection or bounded trace.
8. W4.10a already freezes routing precedence; W4.13 must implement it, not invent another policy.
9. W4.11 canonical owners are present. InputRouter consumes immutable snapshots/decisions and emits typed requests; it cannot set focus or mutate Workspace/WindowManager/Shell/Policy.
10. Accessibility navigation cursor and semantic tree remain W4.12-owned. Assistive input is a modality, not authority to mutate accessibility state or bypass target-owner policy.

## 3. Canonical owner matrix

| State / decision | Canonical owner | InputRouter relationship |
|---|---|---|
| Provider/device identity, connection generation, per-device sequence | Trusted provider registry / InputRouter ingress | Validate injected identity; never trust payload-claimed identity |
| Normalized event envelope, bounded queues, replay receipts, pointer-stream capture | InputRouter | Sole owner |
| Global keyboard focus/restoration | FocusPolicy | Read exact focus snapshot; typed requests only |
| Window lifecycle/visibility/geometry/activation | WindowManager | Snapshot/typed request only |
| Workspace membership/selection | WorkspaceService | Snapshot/typed request only |
| Shell surfaces/modal scope/composition | OS Shell / Shell Composition | Consume trusted snapshots; never mutate |
| Logical mapping identity/generation | DisplayMappingProvider | Validate exact current generation |
| Semantic tree/navigation/action | W4.12 Accessibility owners | Typed modality/request; no cursor ownership |
| App lifecycle | App lifecycle owner | Generation-fenced owner-loss observations |
| Privacy/classification/consent | Canonical Privacy/Consent authority (absent) | Text/IME sensitive; no export without authority |
| Audio output | W4.14 Audio | No consumer in W4.13 |

## 4. Frozen routing precedence

The authoritative contract is docs/SPATIAL_STATE_AND_FOCUS_CONTRACT.md §5.1:

1. OS critical/recovery policy and topmost blocking OS modal scope; cancel incompatible capture on preemption.
2. Validate exact DisplayMapping identity/generation; stale, unknown or mixed-generation input fails closed.
3. For pointer streams only, route existing capture only if exact owner/generation, modal scope and mapping transaction remain valid. Invalid capture is cancelled.
4. Without valid capture, resolve exactly one canonical hit owner against the same mapping generation. Ambiguous/outside/no-target is neutral; no fallback.
5. Deliver only to that owner; apply owner-local scroll/gesture policy. Decline does not fall through.
6. Neutral/no-target remains neutral.

Additional frozen rules:
- Keyboard/text routes to FocusPolicy's exact current keyboard-focus target; never use hover or capture.
- Wheel never inherits pointer capture; route by current modal scope, mapping and exact hit owner.
- Gesture recognition respects OS reservations and capture. Cancel, owner loss, mapping replacement or modal preemption ends it idempotently.
- Pointer capture is per pointer stream and temporary; pointer-up, cancel, owner loss, target invalidation and OS critical preemption release it.
- Keyboard focus, pointer hover, pointer capture, selection and accessibility cursor are distinct.
- No hit-test fallthrough, render-order/depth/opacity guessing or automatic focus stealing.

## 5. Required input/1 envelope fields

W4.13-A1 must define a versioned immutable envelope with:
- provider owner/id, device identity/generation, seat/session, per-device sequence, event ID and deterministic fingerprint;
- injected monotonic timestamp, explicit clock-domain identity, ingress sequence and freshness policy;
- normalized modality/kind, provider trust/capability class and provenance; raw hardware bytes excluded downstream;
- exact DisplayMappingRef/generation for spatial coordinates; coordinate space and bounded logical values;
- typed target owner/generation only after routing; caller cannot select arbitrary surface;
- stream/gesture/composition identity, phase, cancellation reason and owner-generation binding;
- per-kind immutable payload with strict size/range limits, no arbitrary mutable dict;
- text/IME sensitive by default, excluded from generic traces/announcements/AI context absent future Privacy/Consent authority.

Event families to specify: key transitions/repeat; pointer move/down/up/cancel and pointer identity; wheel/scroll; touch contact lifecycle; recognized gesture intents distinct from raw contacts; IME composition start/update/commit/cancel bound to exact focus/composer generation; assistive switch/navigation/activation modality. Gamepad/controller remains unsupported unless a concrete consumer is registered.

## 6. Device lifecycle, ordering and queues

- Provider registration is injected by trusted composition; caller strings/device IDs are not authentication.
- Reconnect increments device generation. Old-generation events/receipts are STALE. Disconnect cancels streams/captures/compositions and explicitly drains or invalidates pending events.
- Per-device sequence strictly increases. Exact duplicate ID/fingerprint replays original receipt; conflicting reuse fails closed. Gaps are reported; uncertain key/button state triggers safe reset/cancel, never guessing.
- Monotonic timestamps are not comparable across clock domains. Cross-device ordering uses explicit ingress sequence/policy, not wall-clock sorting.
- Bounded queues never silently evict critical transitions. Pointer MOVE may coalesce only for same device generation, pointer stream, mapping generation and target. Key/button/IME/cancel/critical transitions are never silently dropped/coalesced. Capacity returns explicit BACKPRESSURE/DEFERRED and recovery policy.
- Cancellation is idempotent and generation-fenced; late events cannot resurrect cancelled streams.
- Replay is deterministic over normalized synthetic events and explicit owner snapshots; not physical-device replay or authorization.

## 7. Security and privacy

- No arbitrary event injection API for App code; no App can claim OS modal, Shell, keyboard focus or device authority.
- FocusPolicy remains sole keyboard-focus authority. InputRouter cannot mutate DisplayBroker legacy focus.
- Pointer capture requires typed current owner-authorized request and exact stream/target generation; it is not focus or capability.
- Modal/OS-critical preemption cancels incompatible streams before delivery.
- IME/text/key payloads never enter general logs, telemetry, announcements or AI context without canonical Privacy/Consent authority.
- Malformed, stale, unknown, unauthorized, over-budget or ambiguous input fails closed with bounded metadata only.
- No raw evdev/HID/libinput/X11/Wayland/DRM/ioctl/device node/kernel/driver/firmware/physical device access.

## 8. Six dependency classes

| Dependency | Required boundary |
|---|---|
| Import | Neutral contract imports standard library and neutral spatial identity only; no DisplayBroker/WindowManager/FocusPolicy/Shell implementation imports |
| Call | Typed provider/owner ports; synchronous bounded in-process reference first; no callbacks under owner locks |
| Data | Immutable normalized envelope, exact generations, explicit monotonic clock domain, bounded payload/receipt |
| Lifecycle | Provider/device connect-disconnect, generation replacement, stream begin/end/cancel, owner loss, mapping change and shutdown are explicit/idempotent |
| Resource | Per-provider/device/seat/stream limits; explicit backpressure; bounded receipts/traces; no worker |
| Security | Trusted provider injection, no App raw injection, exact owner revalidation, modal preemption, text privacy, fail-closed unknown events |

## 9. Exact W4.13 sequence

| Slice | Work | Allowed scope | Exit condition |
|---|---|---|---|
| A0 | Static source/contract review | docs/plans/records only | Owner conflicts, precedence, A1 allowlist recorded |
| A1 | Canonical input/1 schema/contract | runtime/input_contracts.py, tests/test_input_contracts.py, docs/records | Immutable validated event/device/stream/receipt values and negative tests |
| A2 | Pure in-memory InputRouter owner | runtime/input_router.py, tests/test_input_router.py | Device generation, ordering, bounded queues, capture/cancel/replay/backpressure; fake providers |
| A3 | Typed owner adapters | separate static review then exact allowlist | FocusPolicy/DisplayMapping/Shell/WindowManager/Accessibility adapters; no authority transfer |
| A4 | Synthetic integration acceptance | test-only harness and exact tests | Precedence, stale generation, preemption, owner loss, replay and privacy-safe traces |

Each slice requires a separate scope gate. A0 authorizes no runtime implementation.

## 10. A0 decision and residual blockers

**A0 ACCEPTED — static review only.** Next authorized package: W4.13-A1 canonical input/1 schema/contract design review (specification first).

Residual blockers:
1. Trusted provider registry and OS-level device authentication absent.
2. Canonical Privacy/Consent owner absent; rich IME/text forwarding blocked.
3. Typed current DisplayMapping and Shell modal-scope snapshots must be consumed without mutation.
4. Exact owner hit-test projection API and Shell surface identity must be confirmed for A3; no DisplayBroker focus fallback.
5. Cross-owner atomic snapshot absent; reference model must reject conservative stale snapshots.
6. No platform backend, OS service, IPC, durable replay, kernel/VM/device/hardware integration or latency guarantee.

## 11. Evidence boundary

A0 used static source and documentation inspection only. No runtime/tests changed or executed. No hardware, device node, driver, kernel, VM, compositor, display, audio, filesystem or OS input service was accessed. A-grade host protection remains unchanged.
