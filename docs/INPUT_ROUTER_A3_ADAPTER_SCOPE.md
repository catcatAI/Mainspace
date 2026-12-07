# W4.13-A3.0 — Typed Input Owner-Adapter Static Scope Review

**Decision:** ACCEPTED — scope and dependency boundaries only  
**Date:** 2026-12-07  
**Research prerequisite:** W6.1-R1 Input ACCEPTED (`docs/INPUT_HARDWARE_RESEARCH_R1.md`)  
**Runtime changes:** none in this slice  
**Hardware/backend:** NOT AUTHORIZED

## 1. Purpose and boundary

A3.0 determines which existing Mainspace owners can supply trusted typed routing decisions to the bounded pure in-memory `InputRouter` (A2.1), what evidence each adapter must consume, and which missing contracts block adapter implementation. It does not implement a production input service, hardware provider, hit-test algorithm, device broker, OS authorization, or cross-owner coordinator.

A3.0 preserves the A2.1 boundary: InputRouter receives an immutable `InputEvent` plus an already-resolved immutable `InputRoutingDecision`; it does not call FocusPolicy, Shell, DisplayMapping, WindowManager, Workspace, Accessibility, udev, libinput, logind or device nodes while holding its lock.

## 2. Existing owner evidence

| Owner / component | Existing evidence and useful API | What it does not provide |
|---|---|---|
| FocusPolicy (`runtime/focus_policy.py`) | `FocusPolicySnapshot` exposes current `FocusTargetRef`, FocusPolicy owner/generation/revision, Shell scope owner/generation/revision. `update_inputs()` consumes immutable `WindowManagerState` + `FocusScopeSnapshot`; it owns keyboard focus. | Snapshot does not expose the exact WindowManager owner/generation/source revision used to compute the current target. It is not an input provider authenticator, hit tester or pointer-capture grant issuer. |
| DisplayMappingProvider (`runtime/display_mapping.py`) | Immutable provider state and exact `DisplayMappingSnapshot`: mapping ref/generation/revision, logical viewport/safe area and source provenance. | No pointer hit test, input region, focus or modal arbitration. |
| ShellCompositionCoordinator (`runtime/shell_composition.py`) | Atomic in-process `ShellCompositionSnapshot`; `latest_transaction` binds Shell owner/gen, WindowManager owner/gen/source revision, DisplayMapping ref/owner generation/revision, active workspace, catalog/policy revisions; snapshot also includes `FocusScopeSnapshot` and per-display window projections. | No generic `InteractionTargetRef`, z-order/input-region/occlusion hit-test API or physical compositor state. `WindowProjection` only contains geometry/lifecycle/visibility/app/workspace data. At the A3.0 audit baseline, Shell surfaces were represented in focus scope rather than a generic geometry hit-test catalog. A3.2.3.1 later added a separate synthetic InteractionSurfaceCatalogSnapshot port; ShellCompositionSnapshot itself still does not contain a production surface catalog. |
| WindowManager / Workspace | Immutable `WindowManagerState`, typed `WindowRef`/`WorkspaceRef`, lifecycle, geometry, workspace and capability state. | Static search found no canonical `hit_test()` or generic interaction-owner API. `WindowRef` cannot represent Shell surfaces or Composer subregions. |
| Accessibility (`runtime/accessibility_action_bridge.py`) | `assistive-action/2` typed requests, semantic tree/action refs, policy decision and target port protocols. | The bridge documentation explicitly says no production target resolver or WindowManager activation adapter is registered; absent ports fail closed. It is not yet an InputRouter assistive adapter. |
| SessionManager (`runtime/session.py`) | In-memory boot/user/kiosk session tracking. | Module doc explicitly says no cgroup mount or OS integration; no device FD lifecycle, seat ACL or logind pause/resume. |
| TrustManifest / PolicyCapabilityAdapter | App execution trust manifest; WindowManager/Workspace capability adapter. | Neither authenticates an OS input provider or grants access to `/dev/input`, `/dev/hidraw`, `/dev/uhid` or `/dev/uinput`. |
| InputRouter A2.1 | Bounded pure owner; accepts injected `ProviderRef`, `InputEvent`, `InputRoutingDecision`, and explicit `CaptureGrant`; validates generations/revisions/streams/queues. | It intentionally does not prove provider authenticity, derive focus, hit-test, issue capture grants, or own upstream device state. |

Static source search found no runtime `InputDeviceBroker`, libinput/udev adapter, device FD manager or canonical hit-test owner. W6.12 already reserves a future Device Broker/Backend lifecycle/capability/queue/fence/reset package; W6.11 reserves Audio/Input/Storage adapter schemas. W8.4 remains the real display/compositor/input/audio hardware backend gate.

## 3. Cross-owner snapshot consistency

The existing Shell composition transaction is a useful coherence point: it binds a specific WindowManager source revision, DisplayMapping ref/generation/revision, Shell owner/generation, active workspace, catalog/policy revisions and focus-scope snapshot. The Shell coordinator validates those exact source snapshots before atomically publishing its in-process composition snapshot.

FocusPolicy is a separate owner. Its current snapshot exposes its own revision and Shell scope revision, but not the WindowManager source owner/generation/revision that was consumed by `update_inputs()`. Therefore an adapter cannot prove from public snapshots alone that its current focus target and the latest Shell/WindowManager composition came from the same WindowManager source revision.

`InputRoutingDecision.source_revision` is one monotonic integer; it must not be silently treated as the WindowManager revision, FocusPolicy revision, Shell composition revision or DisplayMapping revision. libinput also distinguishes physical and logical seats and aggregates key/button/touch state across devices in one logical seat. A2.1 sequence/replay is per device; it is not a seat-level pressed-state aggregator. A future trusted decision adapter needs either:

- an explicit immutable source-revision vector / decision provenance value; or
- a coordinator-owned monotonic decision revision plus a documented, testable read/verify procedure that binds FocusPolicy, Shell composition, WindowManager and DisplayMapping snapshots and fails closed on any mismatch.

A3.1 must choose and freeze this boundary. No adapter may combine a new DisplayMapping with an old Shell scope, or a fresh Shell composition with a FocusPolicy snapshot whose source revision cannot be verified.

## 4. Modality route readiness

| Input modality | Candidate source owner | A3.0 readiness | Required condition before adapter implementation |
|---|---|---|---|
| KEY | FocusPolicy | PARTIAL | Expose/verify FocusPolicy source revision against WindowManager + Shell scope; define one key-repeat authority; map exact `FocusTargetRef` to generic interaction target without assuming WindowRef. |
| TEXT_COMPOSITION | FocusPolicy + separately authorized TextInput/IME owner | BLOCKED | Same focus provenance plus IME session authorization, composition revision ordering, sensitive-text handling and no surrounding-text diagnostics. |
| POINTER | DisplayMapping + Shell/Window interaction hit-test owner | BLOCKED | New canonical hit-test contract/result with exact generic target, mapping, coordinate space, input region, occlusion/z-order, Shell surfaces and revision provenance. |
| WHEEL | Fresh hit-test owner | BLOCKED | Same hit-test contract; must resolve fresh target on each wheel event and never use pointer capture. |
| TOUCH | DisplayMapping + Shell/Window interaction hit-test owner | BLOCKED | Exact per-contact stream mapping, multi-touch slot reconciliation, target policy and upstream resync semantics. |
| GESTURE | Gesture owner + Shell context | BLOCKED | Separate gesture recognition owner; touchpad gesture events may be supplied by libinput, but touchscreen gesture recognition needs Shell/window context. |
| ASSISTIVE | Accessibility semantic/action owners | BLOCKED | Register exact resolver, policy and target ports; enforce action authorization and target generation; no direct bypass into InputRouter. |
| GAMEPAD / CONTROLLER | Kernel evdev/HID controller path | CONTRACT GAP | input/1 has no Controller payload; decide separate ControllerInput contract/owner, axis/button mapping and Haptics output owner. Do not coerce to KEY/POINTER. |
| TABLET / PEN | libinput tablet events / HID | CONTRACT GAP | input/1 has no pressure/tilt/rotation/tool/eraser-specific payload; add typed contract or explicitly defer. |
| SWITCH / LID / POWER | Kernel EV_SW + device/power policy | CONTRACT GAP | Separate Power/Device policy route; not a UI pointer or generic key. |
| HID feature reports | hidraw/vendor control path | OUT OF SCOPE | Separate privileged DeviceControl capability; not ordinary UI input. |

A3.1 may explicitly defer Gamepad/Tablet/Switch from the first desktop interaction adapter set, but must record that as a product-scope decision. It may not claim complete OS input support while these modalities remain outside input/1.

## 5. Upstream event loss and device state recovery

R1 established that evdev `SYN_DROPPED` means history loss and that libevdev synchronization returns current-state reconciliation deltas, not the missing original user actions. A1 `CancellationReason` currently has no `UPSTREAM_STATE_RESYNC_REQUIRED`/equivalent reason, and `InputEvent` has no state-baseline/reconciliation marker. A2.1 tracks streams/captures but does not own a complete physical key/button/touch state snapshot.

This is a shared-contract gap, not something a hardware adapter may hide by converting reconciliation deltas into normal key/touch/gesture transitions. A3.1 must define:

- how an upstream loss/resync invalidates old stream and capture generations;
- how uncertain key/button/touch state is reset or re-baselined without fabricating user actions;
- how a state snapshot/reconciliation result is distinguished from normal input delivery;
- how the source sequence gap and recovery receipt are represented;
- how recovery behaves after logind pause/revoke, device reconnect and Bluetooth transport sequence wrap.

## 6. Provider trust and Device Broker boundary

`ProviderRef.trust` is a typed classification, not proof of OS authentication. A2.1 `register_provider()` deliberately accepts injected bindings and does not authenticate the caller. `TrustManifest` is application execution trust, and `PolicyCapabilityAdapter` currently covers WindowManager/Workspace operations, not device access. `SessionManager` is in-memory only.

Therefore:

- no application/plugin may construct an `OS_PROVIDER` value and thereby gain device authority;
- a future privileged Device Broker (planned W6.12) must own device discovery, open/close, provider identity, session/seat authorization, pause/resume/revoke, reconnect and device generation;
- W6.11 must define the typed Input adapter schema consumed by the broker/normalizer;
- W4.13 A3 synthetic adapters may use test/fake provider bindings only;
- no `/dev/input`, `hidraw`, `uhid`, `uinput`, sysfs, ioctl, udev, logind or physical hardware access is authorized in A3.0/A3.1.

The Linux compatibility backend may later use udev + logind + libinput, but those remain adapters behind Mainspace's own capability/session model, not the canonical policy owner.

## 7. A3.0 decisions

1. **Keyboard/text focus:** FocusPolicy is the only existing canonical source for keyboard focus. No adapter may select focus independently. Text composition additionally requires an authorized IME/TextInput owner and privacy policy.
2. **Pointer/wheel/touch:** blocked until a generic interaction hit-test contract/owner exists. Existing `WindowProjection` geometry is insufficient to infer z-order, input regions, Shell surfaces or occlusion.
3. **Capture:** A2.1 only stores a typed grant. A3 must not mint a grant from a pointer-down event; it must come from a trusted interaction owner after target resolution.
4. **Gesture:** separate recognizer/owner; libinput touchpad gestures can be an upstream source, but touchscreen gestures remain context-aware.
5. **Assistive:** use the existing semantic action bridge only after its exact resolver/policy/target ports are registered; otherwise DEFER/UNAVAILABLE.
6. **Provider trust:** no OS provider authentication exists in W4.13; use fake/test provider only until W6.12 Device Broker contracts and authorization are designed.
7. **Cross-owner provenance:** A3.1 must define a revision vector or a coordinator-owned decision revision with read/verify tests. `source_revision` is not interchangeable with any one upstream owner revision.
8. **Resync and seat state:** A3.1 must add a typed upstream state-resync path and decide SeatRef/seat-generation plus seat-level key/button aggregation before any real evdev/libinput adapter is implemented.
9. **Modality gaps:** A3.1 must explicitly decide first-wave deferrals or open separate Controller/Tablet/Switch contract work. No silent coercion.
10. **Repeat/IME:** designate one keyboard repeat authority; separate xkbcommon layout/compose from Fcitx/IBus TextComposition and enforce focus/IME authorization.

## 8. Exact scope and allowlist

A3.0 is documentation/static review only. Allowed changes in this slice:

- `docs/INPUT_ROUTER_A3_ADAPTER_SCOPE.md`;
- one A3.0 acceptance record;
- `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`, `PROJECT_STATUS.md`, `docs/README.md`, `records/README.md`;
- narrowly relevant current input plan/index references.

Not allowed:

- changes to `runtime/input_contracts.py`, `runtime/spatial_contracts.py`, `runtime/focus_policy.py`, `runtime/display_mapping.py`, `runtime/shell_composition.py`, `runtime/accessibility_action_bridge.py` or `runtime/input_router.py`;
- any new runtime adapter, hit-test implementation, device broker, provider authentication or event loop;
- physical device, OS input service, kernel, driver, firmware or hardware operations.

## 9. A3.0 acceptance matrix

1. inventory existing FocusPolicy/DisplayMapping/Shell/WindowManager/Accessibility snapshots and exact revisions;
2. prove no generic hit-test API or Device Broker exists in current runtime;
3. distinguish ShellComposition's atomic WM/DisplayMapping/Shell-scope transaction from FocusPolicy's separate snapshot;
4. map each existing input/1 modality to a real owner or explicit blocker;
5. record resync/state-baseline contract gap from R1;
6. record provider-auth boundary and align it with W6.11/W6.12/W8;
7. define A3.1 contract-scope review as the next gate;
8. no runtime code changes and no hardware operations.

## 10. Decision

A3.0 is ACCEPTED as a static adapter boundary review. It does **not** authorize adapter implementation. A3.1 has since frozen those shared-contract decisions; see `docs/INPUT_ROUTER_A3_1_SHARED_CONTRACT_SCOPE.md`. The historical next slice at the time of A3.0 was **W4.13-A3.1.1 — versioned Input/Spatial shared-contract extension**; that slice and the subsequent A3.2.0 review are now accepted. The current next slice is maintained in `PROJECT_STATUS.md` and the master plan. W6.11 adapter schemas, W6.12 Device Broker and W8.4 real hardware backend remain separate later packages.
