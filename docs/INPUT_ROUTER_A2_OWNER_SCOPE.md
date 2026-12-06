# W4.13-A2 — Pure In-memory InputRouter Owner Scope

**Decision:** ACCEPTED — static scope/allowlist only  
**Next implementation:** A2.1 pure in-memory owner  
**Hardware/backend:** NOT AUTHORIZED

## 1. A2 responsibility

A2 implements one deterministic in-process owner for normalized input/1 events. It owns only:
- trusted-provider registration bindings injected at construction/update boundaries (not OS authentication);
- provider/device/seat generation state and per-device sequence/replay receipts;
- bounded ingress and per-target delivery-intent queues with explicit backpressure;
- pointer/touch/gesture stream lifecycle and generation-fenced cancellation;
- pointer capture lease bookkeeping after receiving an explicit trusted capture grant;
- immutable route/delivery intents and bounded receipts/statistics.

It does not own focus, hit testing, DisplayMapping, Shell modal policy, WindowManager, Workspace, Accessibility, App lifecycle, device discovery, hardware clocks or physical I/O.

## 2. Existing owners and API evidence

Static inspection confirms:
- FocusPolicy exposes immutable snapshot() and owns the global keyboard-focus target. A2 cannot call a focus setter or mutate DisplayBroker.
- DisplayMappingProvider exposes mapping snapshots with exact mapping identity, owner generation and revision.
- ShellCompositionCoordinator exposes an immutable Shell composition snapshot including FocusScopeSnapshot; its policy owns modal scope/catalog.
- WindowManager/Workspace owners expose state/snapshot APIs; no A2 direct mutations are allowed.
- runtime/spatial_contracts.py has WindowRef, WorkspaceRef, DisplayMappingRef, FocusTargetRef and ShellCompositionTransactionRef, but no canonical generic interaction-hit-owner reference or hit-test API was found.
- No canonical hit-test projection exists in A2's current dependency set. A2 therefore cannot invent one or treat WindowRef as the universal interaction owner.

A2 must be implementable without importing any concrete owner implementation. Cross-owner reads and canonical target resolution are deferred to A3 typed adapters after a separate scope review.

## 3. A2 public state machine

### Provider/device
- Trusted provider bindings are explicitly injected, owner/generation scoped and immutable for one owner generation.
- Device identity is (provider owner/id/generation, device id, device generation, seat id).
- Device replacement/disconnect fences the old generation before cleanup. Reconnected devices must use a strictly newer generation.
- Per-device sequence is monotonic. Exact same event ID + fingerprint replays its original receipt; same ID with different fingerprint is rejected; sequence regression is STALE; sequence gaps are reported and do not fabricate missing transitions.
- Unknown provider/device, mismatched provider binding, wrong seat, malformed event or stale mapping fails closed.

### Streams and cancellation
- Streams are exact (DeviceRef, stream_id, stream_generation) identities.
- BEGIN creates a stream; UPDATE requires a live matching generation; END/CANCEL closes it.
- Cancellation is idempotent and fences late events. Device disconnect/replacement, provider loss, mapping replacement, modal preemption, OS critical preemption, owner loss and shutdown cancel affected streams.
- No cancellation may synthesize key-up/text commit or silently complete a gesture. Uncertain key/button state is surfaced as reset-required metadata.

### Queue and replay
- All capacities are fixed and bounded at construction, with hard upper bounds.
- Queue full returns BACKPRESSURE/DEFERRED; no deque(maxlen), silent eviction or unbounded per-device dictionaries.
- Only pointer MOVE updates may coalesce, and only when device/stream generation, mapping identity/generation, coordinate space and selected target are identical. Coalescing never crosses BEGIN/END/CANCEL or button transitions.
- KEY, button transitions, touch lifecycle, IME composition, assistive commands and cancellation are never silently dropped or coalesced.
- Receipts are deterministic and bounded; eviction policy is explicit and cannot alter accepted event replay behavior within the retained replay window.
- A2 is deterministic over synthetic events and injected decisions, not physical-device replay or authentication.

## 4. Routing and capture boundary

A2 does not perform hit testing or query owner implementations. It accepts only a typed, immutable InputRoutingDecision supplied by a future trusted A3 adapter/test fake. A decision binds:
- exact event/device/stream identity;
- exact DisplayMappingRef and source mapping revision/generation;
- one interaction target identity plus owner generation;
- modality route class (keyboard-focus, pointer-hit, captured-pointer, wheel-hit, gesture-owner, assistive-command);
- decision provenance/revision and explicit accept/defer/neutral/reject outcome.

The generic interaction target is intentionally not equated with WindowRef: Shell surfaces, Composer subregions and other components may be independent interaction owners. A2.1 must introduce a narrowly scoped InputRouter-owned target reference unless a canonical shared contract is approved before implementation. It must not infer a target from strings, z-order, render order or geometry.

Pointer capture is represented as a lease bound to exact pointer stream generation, target owner/generation, DisplayMapping identity/generation and Shell scope identity/generation. A2 only stores/validates/releases a lease after a typed grant from a trusted adapter. It cannot grant capture based on event payload or App request. Capture applies only to pointer move/up/cancel for that stream; never keyboard, text, wheel or unrelated pointers. Invalidated lease is cancelled before any subsequent delivery.

Keyboard/text decisions must already identify the exact current FocusPolicy target. A2 may validate decision freshness but cannot select or change focus. Wheel always uses a fresh wheel-hit decision, never pointer capture. Assistive modality is routed as a typed command request and cannot bypass Accessibility action authorization.

## 5. Ordering and precedence

The canonical transaction remains docs/SPATIAL_STATE_AND_FOCUS_CONTRACT.md §5.1 and docs/INPUT_ROUTER_SCOPE.md §4. A2 consumes a complete decision from the adapter boundary; it does not reimplement OS modal policy or hit testing. It must reject a decision if any supplied source revision/generation is older than the last accepted snapshot for that owner, or if a source tuple is internally inconsistent.

No global cross-owner atomic snapshot currently exists. A3 must either supply one coherent versioned decision bundle or return DEFERRED/neutral. A2 must never combine a new mapping with an old Shell scope or stale hit projection.

## 6. Locking, callbacks and resource limits

- One serialized owner transition boundary; bounded work per event.
- No external owner callbacks while holding the InputRouter lock.
- No worker, timer, async task, thread, filesystem, network, IPC or platform service.
- Provider/seat/device/stream/queue/receipt/capture cardinality all have explicit limits.
- Stats and diagnostic receipts contain bounded identifiers/status only; never include key text, IME text or raw payload.
- No event fingerprint persistence/logging for text-bearing events absent Privacy/Consent authority.

## 7. Exact A2 implementation allowlist

Allowed:
- runtime/input_router.py — new pure in-memory owner, local typed route-decision/capture lease values, bounded state machine.
- tests/test_input_router.py — deterministic fake-provider and injected-decision tests.
- A2 scope/acceptance documentation and project status/index/plan updates only.

Not allowed:
- modify runtime/input_contracts.py or runtime/spatial_contracts.py without a separate shared-contract scope gate;
- modify legacy runtime/inputrouting.py or its legacy tests;
- import/call DisplayBroker, FocusPolicy, DisplayMappingProvider, ShellCompositionCoordinator, WindowManagerService, WorkspaceService or Accessibility owners;
- create production provider adapters, hit testing, OS modal arbitration or owner translators;
- access evdev/HID/libinput/udev, device nodes, sysfs, ioctl, input services, display/compositor, kernel, driver, firmware, VM or hardware;
- install/build/load any driver or dependency.

## 8. A2 acceptance matrix

1. provider registration binding, unknown provider, owner generation rotation;
2. device connect/disconnect/reconnect and stale-generation rejection;
3. sequence monotonicity, gap, duplicate replay and conflicting event-ID reuse;
4. bounded queue full, explicit backpressure and safe MOVE-only coalescing;
5. key/button/IME/touch/cancel non-loss and non-coalescing;
6. stream BEGIN/UPDATE/END/CANCEL and idempotent cancellation;
7. owner/mapping/modal invalidation of capture lease before delivery;
8. capture cannot route wheel/key/text or another pointer stream;
9. keyboard/text target comes only from injected FocusPolicy-derived decision;
10. mapping/owner generation and source revision staleness rejection;
11. malformed/mismatched modality payload and payload bounds;
12. bounded receipts/stats and text/IME redaction;
13. no owner mutation, no callback under lock, no device/platform imports.

## 9. A2 decision

A2 static scope is ACCEPTED. A2.1 was authorized for a pure in-memory owner within the allowlist above and has since been ACCEPTED. W6.1-R1 Input upstream source research has also since been ACCEPTED; see `docs/INPUT_HARDWARE_RESEARCH_R1.md`. The current next slice is W4.13-A3.0 static owner-adapter scope review, not adapter implementation.

A2 acceptance means bounded deterministic software reference only, not a production OS input service, hardware support, IPC protocol, security certification or latency guarantee.


## 10. A2.1 implementation outcome

A2.1 is now ACCEPTED within the pure in-memory allowlist. Implementation and focused evidence are recorded in `docs/INPUT_ROUTER_OWNER_ARCHITECTURE.md` and `records/W4_13_A2_1_INPUT_ROUTER_IMPLEMENTATION_ACCEPTANCE_2026-12-07.md`. It does not widen A2 into hit testing, owner adapters, OS provider authentication or hardware support. W6.1-R1 Input evidence has since been accepted; W4.13-A3.0 static scope review is the next gate.


## 11. R1 upstream evidence and A3.0 gate

W6.1-R1 Input generic upstream source/document/dependency research is ACCEPTED. See `docs/INPUT_HARDWARE_RESEARCH_R1.md`, `research/input_hardware/R1_2026-12-07/SOURCE_MANIFEST.md` and `records/W6_1_R1_INPUT_SOURCE_RESEARCH_ACCEPTANCE_2026-12-07.md`. W4.13-A3.0 and A3.1 static scope reviews have since been ACCEPTED; see `docs/INPUT_ROUTER_A3_ADAPTER_SCOPE.md` and `docs/INPUT_ROUTER_A3_1_SHARED_CONTRACT_SCOPE.md`. The current next gate is A3.1.1 versioned Input/Spatial shared-contract extension before any adapter implementation.
