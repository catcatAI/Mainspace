# WindowManager G2 — Fake-owner Replay Model

**Work package:** W4.11-C  
**Maturity:** MODEL-TESTED (deterministic fake-owner replay only)  
**Implementation:** `runtime/window_manager_replay.py`  
**Tests:** `tests/test_window_manager_replay.py`  
**Acceptance:** `records/W4_11_C_WINDOW_MANAGER_G2_REPLAY_ACCEPTANCE_2026-12-06.md`

## 1. Purpose

G2 validates the ordering and failure semantics between the pure W4.11-B WindowManager reducer and synthetic owner doubles. It is not IPC, a real service mesh, concurrency testing, or the WindowManager runtime.

## 2. Owner topology

| Fake owner | Canonical responsibility | G2 behavior |
|---|---|---|
| Fake App runtime owner | Exact AppInstanceRef lifecycle | Reject stale/unavailable instance; publish explicit runtime event |
| Fake Workspace service | WorkspaceRef catalog and active selection | Validate exact generation; acknowledge workspace selection before activation retry |
| Fake DisplayMapping provider | Current logical-to-output mapping generation | Validate mapping before create/move; publish replacement/removal snapshot |
| Fake Capability Policy | Requester/operation/subject authorization | Issue generation-bound CapabilityDecision; deny before state commit |
| Fake FocusPolicy | Actual keyboard-focus decision | Return granted/denied/deferred/preempted/stale separately from active-window state |
| Fake Shell Composition Coordinator | Window-to-Shell projection | Validate committed WindowRef/revision and accept/reject/unavailable before presentation handoff |
| Fake PresentationSupervisor | Scene/frame presentation outcome | Return pending/composed/unavailable/rejected only after Shell accepts; never imply physical output |

Capability Policy and FocusPolicy have separate owner identities and independent responsibility. They are not aliases for one authority.

## 3. Deterministic ordering

Create:

1. Validate AppInstanceRef with App runtime owner.
2. Validate WorkspaceRef with Workspace service.
3. Validate DisplayMappingRef with display provider.
4. Obtain current CapabilityDecision.
5. Submit candidate to WindowManager reducer and commit only on acceptance.
6. Submit eligible committed state to PresentationSupervisor.

Activate:

1. WindowManager evaluates exact WindowRef and current snapshots.
2. If another workspace is required, Workspace service selects it and acknowledges a new snapshot.
3. WindowManager retries activation against that snapshot.
4. FocusPolicy returns an independent focus outcome bound to the exact WindowManager revision.
5. Shell Composition Coordinator validates and accepts the window projection.
6. Only after Shell acceptance does PresentationSupervisor return a separate presentation outcome bound to that same committed revision.

Move/close follow the same validate-before-commit principle. Closing is acknowledged as a WindowManager lifecycle transition; it does not stop the App runtime.

## 4. Replay trace

Each bounded trace entry records monotonically increasing sequence, canonical owner ID, action, status, WindowManager revision and correlation ID. Identical synthetic inputs must produce identical state and trace. Trace retention is bounded and does not change canonical state.

Owner snapshot updates are staged: validate/reduce the new WindowManager snapshot first, then replace the fake owner's snapshot. A failed update leaves both sides unchanged.

## 5. Explicit limitations

- No real IPC, concurrent actors, locks, scheduler, deadlines or wall-clock behavior.
- No durable journal, crash recovery or persistent state.
- No actual Graph process, App launch, FocusPolicy/InputRouter, Shell composition or Presentation backend.
- No numeric geometry/layout algorithm or physical display guarantee.
- No kernel, VM/Guest, device, hardware, GPU, audio or filesystem operation.

Capability Policy and FocusPolicy have separate owner identities and independent generation counters. The Shell Composition Coordinator and PresentationSupervisor are also distinct owners; G2 does not collapse them.

W4.11-D0 is required to freeze wire schemas, capability identifiers, owner dependencies, resource budgets and exact software-runtime scope before any W4.11-D runtime implementation.
