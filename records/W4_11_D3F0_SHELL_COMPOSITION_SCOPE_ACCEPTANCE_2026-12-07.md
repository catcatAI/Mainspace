# W4.11-D3F0 — Shell Composition Coordinator Scope Review Acceptance

**Date:** 2026-12-07  
**Decision:** ACCEPTED — documentation/static-source review only  
**Next:** W4.11-D3F0A — ShellComposition transaction contract scope review  
**Implementation status:** BLOCKED pending shared transaction/ack contract

## 1. Review result

Accepted the canonical ownership boundary for Shell Composition Coordinator. It owns composed OS Shell projection membership/placement, OS surface composition state, semantic z-order categories, modal/clip policy, single-display composition candidates and atomic in-memory composition publication. It does not own WindowManager source state, DisplayMapping identity, actual keyboard focus, pointer capture, Accessibility semantic tree/navigation, Presentation frame/LKG or service content/permissions.

## 2. Source findings

- WindowProjection is immutable per-window source data; it is not a complete composition transaction.
- WindowProjectionAck lacks Shell owner generation, composition revision, transaction identity/fingerprint and DisplayMapping binding.
- WindowManagerService validates only Shell owner ID, exact current WindowManager source revision and target existence for the legacy acknowledgement.
- SceneGraph compiles deterministic SceneFrame/DrawCommand values but is not a Shell layout, modal, z-order or hit-test owner.
- PresentationSupervisor owns per-App SceneFrame/LKG/resource promotion, not Shell composition or WindowRef placement.
- DisplayBroker and InputRouter retain legacy mutable focus fields and remain excluded.
- FocusPolicy remains sole keyboard-focus authority; Accessibility remains semantic-tree/navigation authority.

Full findings, exact boundaries and prerequisite contract fields: docs/SHELL_COMPOSITION_COORDINATOR_SCOPE.md.

## 3. Decision and next gate

D3F0 is ACCEPTED at static review maturity. D3F1 runtime implementation is deliberately BLOCKED until D3F0A freezes and D3F0B implements neutral transaction/acknowledgement contracts. Existing WindowProjection/WindowProjectionAck constructors and compatibility imports must remain source-compatible.

No runtime code or tests changed/executed. No Shell lifecycle, InputRouter, DisplayBroker or PresentationSupervisor integration. No filesystem, IPC, process, network, kernel, VM/Guest, physical display, GPU, driver or hardware operation.

**唯一下一步：W4.11-D3F0A — ShellComposition transaction contract scope review.**
