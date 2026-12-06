# WindowManager D2B — Bounded Software Runtime Scope

**Gate:** W4.11-D2A
**Decision:** ACCEPTED — exact software-only implementation scope
**Implementation:** W4.11-D2B (ACCEPTED)
**Next:** W4.11-D3E1 — FocusPolicy pure software owner
**Runtime authorization:** limited to the exact allowlist below; no external owner/backend integration

## 1. Runtime purpose

D2B adds one in-process `WindowManagerService` façade around the already accepted immutable W4.11-B/G1 + W4.11-D1 reducers. It owns one current `WindowManagerState`, serializes local mutations and exposes explicit immutable request/result/snapshot boundaries.

It does not implement a complete desktop shell, Workspace service, display provider, FocusPolicy, PolicyModule adapter, Graph lifecycle manager, compositor, persistent restore store or OS process manager.

## 2. Exact source/test allowlist

**Allowed source/test scope:**

- New: `runtime/window_manager.py`
- New: `tests/test_window_manager_runtime.py`
- Documentation, plan, status and acceptance-record/index updates for this slice.

Read-only dependencies:

- `runtime/window_manager_model.py` — accepted immutable value types and reducers; D2B must not change this file.
- `runtime/window_manager_replay.py` — accepted fake-owner replay evidence; D2B must not change this file.

Any need to modify another runtime module, add a dependency, change a frozen schema, or expand the test allowlist stops D2B and requires a new scope review.

## 3. Runtime API shape

`WindowManagerService` exposes synchronous methods that wrap existing pure reducers and return immutable `TransitionResult`/owner-request values:

- `snapshot()` — return the current immutable WindowManagerState.
- `create_window`, `activate_window`, `move_window`, `set_visibility`, `begin_close` — accept exact RequestRef and CapabilityDecision values; never query the policy owner directly.
- `complete_prepare`, `cancel_prepare`, `complete_close`, `mark_window_failed`, `update_app_runtime` — accept explicit owner-origin events and validate the exact owner/instance identity.
- `update_workspace_snapshot`, `update_display_snapshot`, `update_window_owner_generation`, `update_capability_policy_generation`, `update_focus_policy_generation` — validate and atomically replace one owner snapshot/generation.
- `validate_focus_outcome`, `validate_window_projection`, `validate_presentation_outcome` — validate separate owner results against exact owner identity and WindowManager source revision.

WorkspaceSelectionRequest and FocusRequest are returned to the caller. The caller obtains owner acknowledgements and submits them in a later call. D2B never calls an external owner while holding the WindowManager state lock.

## 4. Serialization and mutation rules

- One `threading.RLock` protects the in-process state reference and each reducer/owner-snapshot commit.
- Reducers run under the lock; no I/O, external callback, policy query, App invocation, Shell/Presentation submission or owner RPC is permitted under the lock.
- Methods are synchronous. No worker thread, timer, async task, event queue, retry loop, deadline clock or background service is created.
- Rejected/deferred operations preserve the prior state. Accepted operations replace the state atomically.
- `snapshot()` returns frozen dataclasses/tuples only; no mutable aliases.
- The lock is process-local serialization only. It is not cross-process fencing, OS process isolation, kernel synchronization or proof of thread-safety across external services.

## 5. External-owner boundary

| Owner | D2B interaction | Explicitly forbidden |
|---|---|---|
| Capability Policy | Caller supplies a current CapabilityDecision | Calling `PolicyModule.query`, writing decision logs, default allow |
| Graph Registry / App runtime | Caller supplies AppDefinitionRef/AppInstanceRef and owner lifecycle event | Registry/CAS access, App start/stop/invoke, broad Supervisor.snapshot or `/proc` observation |
| Workspace service | Caller supplies exact WorkspaceRef snapshot/selection acknowledgement | Creating a second workspace catalog or owning active-workspace selection |
| DisplayMapping provider | Caller supplies exact DisplayMappingRef snapshot | DisplayBroker use as mapping authority; host display probing |
| FocusPolicy | Caller supplies FocusOutcome; service emits FocusRequest | Reading/writing InputRouter._focus or DisplayBroker._focus |
| Shell Composition | Service returns immutable WindowProjection/WindowProjection for caller handoff | Compositor, Shell z-order, SystemRail/Tray or modal-scope takeover |
| PresentationSupervisor | Caller supplies separate PresentationOutcome after Shell acceptance | Direct submit_frame call or physical visibility claim |

No concrete adapters are implemented in D2B. Missing owners remain external dependencies.

## 6. Resource and privacy boundary

- Use the accepted `ModelLimits` and request-cursor high-water behavior; these are bounded software-model limits, not platform resource budgets.
- No unbounded queue or arbitrary payload field is introduced.
- No persistent state, filesystem path, CAS blob, attachment/document/conversation content, consent token or capability secret is stored.
- RestoreHint remains an in-memory declarative hint; durable restore is not part of D2B.
- No visual LKG or Presentation state is owned by WindowManager. Privacy/authorization freshness remains enforced by upstream owner snapshots and exact generations.

## 7. D2B test acceptance

`tests/test_window_manager_runtime.py` must be a pure in-memory suite with explicit test node/file selection. It must cover:

- state ownership, immutable snapshots and serialized reducer commits;
- exact request/capability/owner-generation validation;
- no mutation on denied/deferred/stale/capacity-rejected requests;
- Workspace/DisplayMapping snapshot fencing and activation deferral;
- separate FocusPolicy, Shell Composition and Presentation result validation;
- owner-origin App lifecycle/prepare/close events;
- bounded receipts/request cursors and replay rejection after receipt eviction;
- rollback on invalid owner snapshots and failure/cancellation ordering.

No `tmp_path`/`tmpdir`, filesystem fixture, subprocess, process launch, host telemetry, wall-clock sleep, `/proc`/`/dev`, socket, kernel, namespace, mount, L5, VM/Guest/KVM, GPU/display/audio/input hardware, device node/ioctl, firmware/driver, DMA/VFIO/PCIe passthrough or physical storage operation.

## 8. Release decision

D2A ACCEPTS this exact software-only scope and allowlist. It does not authorize any external service integration or hardware/platform work. D2B must stop if implementation requires changes outside the allowlist or if the accepted pure model cannot satisfy the runtime boundary without weakening an invariant.
