# W4.13-A3.1 — Input Adapter Shared-Contract Gap Scope Decision

**Decision:** ACCEPTED — shared-contract design and implementation scope frozen; implementation is a separate gated slice  
**Date:** 2026-12-07  
**Prerequisites:** W4.13-A3.0 ACCEPTED; W6.1-R1 Input upstream evidence ACCEPTED  
**Runtime changes in A3.1:** none  
**Hardware/provider operations:** NOT AUTHORIZED

## 1. Purpose and decision

A3.1 resolves the shared-contract gaps identified by A3.0 sufficiently to authorize a small, separately reviewed contract-extension slice. It does not implement adapters, a hit tester, a Device Broker, an OS input service, or hardware access.

The architecture is frozen around five separations:

1. **Owner-state provenance** is an immutable revision vector, not one overloaded integer.
2. **Upstream state recovery** is an explicit state-baseline/reconciliation control plane, never fabricated user input events.
3. **Seat aggregation** is a distinct owner above per-device sequencing.
4. **Hit testing** is a typed result from a dedicated interaction-scene authority; InputRouter does not infer geometry or choose the target.
5. **Provider authentication** belongs to the future privileged Device Broker (W6.12); input/1 trust classification is not authorization.

A3.1 authorizes only the A3.1.1 shared-contract extension allowlist in §9. A3.2 typed owner adapters remain separately gated after A3.1.1 acceptance.

## 2. Decision provenance: immutable revision vector

### 2.1 Why

`InputRoutingDecision.source_revision` is insufficient to express cross-owner freshness. It cannot be interpreted as a WindowManager, Shell composition, DisplayMapping, FocusPolicy, input-seat or hit-test revision interchangeably.

Current evidence:

- `ShellCompositionTransactionRef` already binds Shell owner/generation, WindowManager owner/generation/source revision, DisplayMapping ref/owner generation/revision, active workspace and catalog/policy revisions. `ShellCompositionSnapshot` also carries the exact `FocusScopeSnapshot`.
- `DisplayMappingSnapshot` exposes its owner/generation/revision and source owner/generation/revision.
- `FocusPolicy` internally stores the exact immutable `WindowManagerState` consumed by `update_inputs()`, but `FocusPolicySnapshot` omits WindowManager owner/generation/source revision. This is an export gap, not missing internal state.
- FocusPolicy's `scope_revision` can be compared with Shell composition's focus-scope revision; its own `revision` is a distinct focus-target revision.

### 2.2 Frozen design

A3.1.1 adds an immutable `InputDecisionProvenance` composed of exact owner stamps, not an untyped map. It is carried by a new `InputEventEnvelopeV2` which wraps the unchanged input/1 `InputEvent`, binds its exact `DeviceRef` to a `SeatRef`, and carries the provenance. A new `InputRoutingDecisionV2` binds the same event identity, typed target/outcome and provenance. This avoids mutating input/1 dataclasses while making seat generation and decision provenance mandatory for v2 consumers:

| Stamp | Required identity/revisions |
|---|---|
| Decision authority | owner ID, owner generation, monotonic decision revision |
| WindowManager | owner ID, owner generation, source revision |
| Shell composition | Shell owner/generation, composition revision, exact `ShellCompositionTransactionRef` identity/sequence |
| FocusPolicy | owner ID/generation, focus revision, consumed WindowManager owner/generation/source revision, Shell scope owner/generation/revision |
| DisplayMapping | exact `DisplayMappingRef`, provider owner generation, mapping revision, source owner/generation/revision |
| Interaction scene | owner ID/generation, scene revision, hit-test policy revision, exact Shell composition revision |
| Input source | provider/device identity and generations, seat identity/generation, event sequence |

The structure must be frozen, typed, bounded and validate cross-field bindings. Missing or contradictory required stamps produce `DEFER`/`NEUTRAL` or `STALE`; never guess, downgrade to a partial vector, or compare revisions across owners.

`InputRoutingDecision.source_revision` remains a compatibility field only during the input/1 transition. It is explicitly the decision authority's monotonic revision, not a substitute for the provenance vector. A3.1.1 must version the decision contract rather than silently changing the meaning of input/1.

### 2.3 Coherence rule

A trusted decision builder reads a Shell composition snapshot and FocusPolicy snapshot, then verifies:

- FocusPolicy consumed WindowManager owner/generation/source revision equals the `latest_transaction` WindowManager stamp;
- FocusPolicy scope owner/generation/revision equals the Shell composition `focus_scope`;
- DisplayMapping ref/owner generation/revision equals the transaction mapping stamp;
- interaction-scene snapshot was built from that exact Shell composition transaction and mapping;
- all provider/device/seat generations match the event.

If any source changes during collection, the builder retries a bounded number of times; if no coherent set is obtained, it returns no target and a typed deferred/stale result. No cross-owner locks are nested and no callbacks occur under InputRouter's lock. The first implementation can be single-process and deterministic; it must not claim atomicity across independent owners that do not share a transaction.

## 3. Upstream state loss and resynchronization

### 3.1 Frozen semantic distinction

A normal `InputEvent` represents an observed user input transition. A recovery snapshot represents current device state after event history was lost. These are different semantics and must use different typed envelopes.

A3.1.1 adds:

- `UPSTREAM_STATE_LOSS` (or exact equivalent) as a typed cancellation reason;
- a bounded `InputStateResync` control record bound to exact ProviderRef, DeviceRef, provider/device generations, seat generation, clock domain, observed source sequence interval, snapshot revision and resync reason;
- a typed bounded state baseline for keys, pointer buttons and touch contacts, with modality-specific validity/unknown markers;
- explicit resync receipt outcomes (accepted/rejected/stale/deferred) and the resulting stream/capture invalidation generation.

### 3.2 Recovery rules

1. On `SYN_DROPPED`, provider pause/revoke, transport discontinuity, or device recovery that invalidates event history, immediately fence the affected device's old event stream and pointer-capture leases.
2. Cancel live streams with `UPSTREAM_STATE_LOSS`; cancellation is idempotent and generation-fenced.
3. Do not synthesize key-up, key-down, pointer-button, touch begin/end, gesture completion, text commit or assistive action from the recovery snapshot.
4. Reconcile the device's current pressed-state baseline in the state owner. Any aggregate seat-level state change caused by recovery is a state correction, not a user action delivery.
5. Resume ordinary event delivery only after a complete, generation-matched baseline is accepted. If a modality cannot be enumerated reliably, mark that state UNKNOWN and keep the affected route neutral/deferred until an explicit reset policy resolves it.
6. Preserve the lost sequence range and recovery receipt for bounded diagnostics; do not invent missing sequence events.
7. Disconnect/reconnect creates a strictly newer device generation. Provider revoke/pause and seat replacement fence the corresponding generations before cleanup.

The resync envelope must not contain text composition payloads, surrounding text, passwords or application content. It describes physical state only.

## 4. Seat identity and aggregate state

### 4.1 Identity

A3.1.1 introduces a typed `SeatRef` with seat owner ID, stable seat ID and strictly increasing seat generation. An `InputEventEnvelopeV2` binds its existing input/1 `DeviceRef` to that exact SeatRef and validates `DeviceRef.seat_id == SeatRef.seat_id`; retaining only `seat_id: str` in input/1 is insufficient because seat names may be reused. A seat generation change invalidates all devices and aggregate state from the previous generation. The legacy `DeviceRef` itself is not mutated.

### 4.2 Separate owner

`InputRouter` remains per-device sequence/replay/queue/stream owner. It does not become a seat state machine. A separate `SeatInputStateOwner` (name provisional, responsibility fixed) owns bounded per-device contributions and the logical seat aggregate:

- each device has its own key/button/contact contribution set and baseline revision;
- seat-level key/button is active while at least one live device contribution remains active;
- release from one keyboard cannot release a key still held by another keyboard on the same logical seat;
- disconnect, provider revoke and resync remove or replace only the affected device contribution;
- aggregate corrections are typed state updates, never fabricated user transitions;
- duplicate device reports are deduplicated by exact device generation and source sequence;
- unknown or incomplete baseline makes the affected aggregate uncertain and fails closed for state-dependent actions.

This owner is deterministic, bounded and synthetic-testable. It has no kernel/udev/libinput/logind calls. Seat state is not global focus and cannot choose a target.

## 5. Generic interaction hit-test result

### 5.1 Owner decision

Introduce a dedicated `InteractionSceneOwner` (name provisional, responsibility fixed) as the canonical authority for interaction geometry, input regions, z-order, occlusion and Shell surfaces. It consumes exact Shell composition/WindowManager projections and trusted Shell interaction-surface descriptors; it does not mutate WindowManager, DisplayMapping or FocusPolicy.

The owner publishes an immutable, versioned `InteractionSceneSnapshot` bound to one exact Shell composition transaction and DisplayMapping. A deterministic `hit_test(point, modality, coordinate_space, snapshot)` produces a typed `HitTestResult`.

This is deliberately not added to `DisplayMappingProvider` (which owns coordinate transforms) or `InputRouter` (which owns event routing). WindowProjection alone remains insufficient. Shell focus-scope membership is not a substitute for geometry or z-order.

### 5.2 Typed result

A3.1.1 defines shared `InteractionTargetRef` (owner ID, target ID, target-object generation and typed target kind) and `HitTestResult`. The target-owner generation/revision is a separate `OwnerRevisionStamp`; it must never be inferred from or compared equal to the target-object generation. `HitTestResult` contains:

- exact display mapping identity, owner generation and mapping revision;
- coordinate space and bounded query point;
- exact interaction-scene owner/generation/revision and hit-test policy revision;
- exact Shell composition transaction identity/revision;
- topmost eligible target or explicit no-target result;
- modality and input-region decision;
- bounded, privacy-safe reason/status (no raw text or user content).

The scene's immutable entries carry explicit z-order/input-region/occlusion policy and target generation. Hidden, closing, disabled, non-interactive or occluded surfaces cannot win a hit. Shell surfaces, Window targets and Composer subregions use the same generic target reference without coercing all targets to `WindowRef`.

The hit result is a *decision input*, not authorization to activate the target. Modal/OS-critical policy remains owned by Shell/OS policy and is represented in the exact source revisions. A capture grant must be issued by the trusted interaction owner only after a valid pointer BEGIN hit result; pointer-down alone cannot mint one.

Wheel always performs a fresh hit test. Pointer capture only affects the exact active pointer stream and its MOVE/END/CANCEL events. Keyboard target remains FocusPolicy-derived, not hit-test-derived.

## 6. Provider authorization and lifecycle

A3.1 freezes the boundary:

- A2.1 `register_provider()` is structural in-memory registration only.
- `InputTrustClass.OS_PROVIDER` is a classification label, not an authorization credential.
- only future W6.12 Device Broker may discover/open device endpoints and authenticate provider identity against OS session/seat policy;
- Device Broker owns device FD lifecycle, udev/logind integration, pause/resume/revoke, device/seat generation, reconnect, capability and permission checks;
- W6.11 owns typed adapter schemas and normalization rules; it does not grant device access;
- W4.13 A3.2 uses deterministic fake providers and immutable fake source snapshots only;
- no plugin/app can construct a ProviderRef and gain OS device authority.

The broker's eventual output is a broker-authenticated provider binding plus normalized immutable events and lifecycle/resync controls. Raw device descriptors remain inside the broker/backend boundary; they do not cross into InputRouter.

## 7. Modality and repeat decisions

### 7.1 First synthetic adapter wave

| Modality | A3.2 first-wave scope | Reason / boundary |
|---|---|---|
| KEY | IN SCOPE | FocusPolicy-derived target with complete provenance; seat aggregate state and repeat source are prerequisites. |
| POINTER | IN SCOPE | Exact mapping + InteractionScene hit result; pointer capture only from explicit trusted grant. |
| WHEEL | IN SCOPE | Fresh hit test for every event; never captured. |
| TOUCH | IN SCOPE (basic contact lifecycle only) | Exact contact/stream generation and state baseline required; no inferred gestures. |
| GESTURE | DEFERRED | Separate GestureRecognizer owner; touchpad provider gestures may later be normalized, touchscreen recognition requires context-aware policy. |
| TEXT_COMPOSITION | DEFERRED | Separate authorized IME/TextInput session, privacy policy and composition revision owner required. |
| ASSISTIVE | SEPARATE ACCESSIBILITY PATH | Must pass Accessibility semantic action + policy + exact target ports; never raw InputRouter bypass. |
| GAMEPAD / CONTROLLER | DEFERRED — separate typed modality | No coercion into KEY/POINTER; later ControllerInput and Haptics contracts. |
| TABLET / PEN | DEFERRED — separate typed modality | Pressure/tilt/rotation/tool/eraser contract absent. |
| SWITCH / LID / POWER | DEFERRED — separate policy route | Device/Power policy, not ordinary UI input. |
| HID feature reports | OUT OF SCOPE | Privileged DeviceControl capability, not UI input. |

This first wave is explicitly **not complete OS input support**.

### 7.2 Key repeat authority

There is exactly one repeat source per backend/seat. The upstream adapter/normalizer selects and documents that source, maps it to `InputPhase.REPEAT`, and suppresses all duplicate repeat paths. InputRouter never creates a timer or synthesizes repeats. Linux evdev repeat value and a separate Wayland/client repeat timer must not both feed the same normalized stream. IME/application repeat is not a second authority. If the backend cannot guarantee a single source, repeat is disabled/deferred rather than duplicated.

## 8. Contract compatibility and migration

- Keep existing input/1 immutable; do not silently add mandatory fields to `DeviceRef`, `InputEvent`, `InputRoutingDecision` or `CancellationReason` while retaining the same contract version.
- Publish a versioned input/2 contract set: `SeatRef`, `InputDecisionProvenance`, `InputEventEnvelopeV2`, `InputRoutingDecisionV2`, `InputStateResync`, typed resync receipts and bounded baseline records. `InputEventEnvelopeV2` wraps—not rewrites—the unchanged input/1 event.
- Existing A2.1 input/1 owner remains a reference implementation. Input/2 envelopes are not silently projected into A2.1; A3.2 must explicitly choose a v2-aware adapter path or a bounded compatibility projection and prove which v2 provenance is preserved. No implicit coercion or loss of SeatRef generation is permitted.
- Move/re-export `InteractionTargetRef` as a neutral shared spatial contract without breaking the current `runtime.input_router.InteractionTargetRef` import path during migration.
- No raw text, surrounding text, password, user content or high-entropy text fingerprints in diagnostics, metrics, state snapshots or resync envelopes.

## 9. A3.1.1 exact implementation allowlist

**A3.1.1 — shared Input/Spatial contract extension only.** Authorized files:

- `runtime/input_contracts.py` — add versioned input/2 typed seat, provenance, resync/baseline and receipt contracts; preserve input/1 API.
- `runtime/spatial_contracts.py` — add neutral generic `InteractionTargetRef`, target-kind and typed `HitTestResult`/scene snapshot descriptors; no hit-test algorithm or owner implementation.
- `runtime/focus_policy.py` — extend immutable `FocusPolicySnapshot` with the exact WindowManager owner/generation/source revision already held internally; no policy behavior change.
- focused tests: `tests/test_input_contracts.py`, `tests/test_spatial_contracts.py`, `tests/test_focus_policy.py` (and a new `tests/test_input_v2_contracts.py` only if separation materially improves clarity).
- this A3.1.1 design/acceptance record, `PROJECT_STATUS.md`, master plan and the two indexes.

Not allowed in A3.1.1:

- changes to `runtime/input_router.py` or its behavior; any adapter, `SeatInputStateOwner`, `InteractionSceneOwner`, hit-test algorithm or cross-owner coordinator implementation;
- changes to ShellCompositionCoordinator/DisplayMappingProvider/WindowManager/Workspace/Accessibility behavior;
- provider authentication, Device Broker, udev/logind/libinput, device nodes, sysfs/ioctl, kernel/driver/firmware, VM or hardware operations;
- real IME, GestureRecognizer, Gamepad, Tablet, Switch or HID feature report implementation.

The implementation must preserve all input/1 tests and existing imports, add explicit input/2 conformance tests, validate bounded collections/IDs/revisions and fail-closed mismatch cases, and run the focused cross-owner regression set.

## 10. A3.1 acceptance matrix

1. provenance vector distinguishes every owner revision and validates exact Shell/WM/Focus/Display/scene bindings;
2. FocusPolicy snapshot exports its actual consumed WindowManager owner/generation/source revision;
3. SeatRef generation is part of device identity; seat replacement fences prior devices;
4. resync is a control/baseline record, never a fabricated InputEvent; cancellation invalidates streams/captures;
5. state baseline explicitly models pressed keys/buttons/contacts and UNKNOWN/incomplete state;
6. generic InteractionTargetRef represents Window, Shell surface and Composer subregion without WindowRef coercion;
7. HitTestResult binds exact mapping, scene and Shell composition revisions and distinguishes no-hit from stale/deferred;
8. provider trust label is not authorization; Device Broker remains W6.12;
9. first-wave modalities and key-repeat single authority are explicit;
10. input/1 compatibility/versioning is explicit; no silent breaking schema change;
11. exact A3.1.1 allowlist and no-hardware boundary are preserved.

## 11. Decision and next step

A3.1 design/scope is ACCEPTED. Its exact A3.1.1 implementation is now ACCEPTED; see `records/W4_13_A3_1_1_INPUT_SPATIAL_SHARED_CONTRACT_ACCEPTANCE_2026-12-07.md`. Input/1 remains unchanged; input/2 is additive; FocusPolicy exports its consumed WindowManager source stamp; spatial contracts now carry generic interaction targets and exact scene/hit-test bindings. No adapters, hit-test algorithm, Device Broker or hardware were implemented. The typed adapter scope review A3.2.0 is now ACCEPTED; see `docs/INPUT_ROUTER_A3_2_ADAPTER_SCOPE.md` and `records/W4_13_A3_2_0_INPUT_ADAPTER_SCOPE_ACCEPTANCE_2026-12-07.md`. Its first authorized implementation is A3.2.1, a separately versioned compatibility projection contract; no adapter or OS provider is authorized yet. W6.11 adapter schemas and W6.12 Device Broker remain independent downstream packages; W8 remains the only future real hardware bring-up phase.
