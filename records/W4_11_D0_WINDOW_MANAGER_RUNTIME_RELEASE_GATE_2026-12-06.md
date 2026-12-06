# W4.11-D0 — WindowManager Runtime Scope, Typed Schema and Capability Gate Review

**Date:** 2026-12-06  
**Result:** ACCEPTED — architecture/release boundary only  
**Next (at acceptance):** W4.11-D1 — exact request/capability and owner-generation schema hardening  
**Runtime:** BLOCKED / NOT AUTHORIZED

## 1. Scope

Static source inspection only. Reviewed the W4.11-A contract, W4.11-B model and G1 tests, W4.11-C fake-owner replay and G2 tests, plus the existing Graph Registry, GraphApplicationSupervisor, GraphRuntime/NodeHandle, PolicyModule/decision sink, InputRouter, DisplayBroker and PresentationSupervisor interfaces.

Added `docs/WINDOW_MANAGER_RUNTIME_RELEASE_GATE.md`. No existing runtime service was modified or invoked.

## 2. Findings accepted

1. Canonical owner topology must keep WindowManager, App Registry, GraphApplicationSupervisor, Workspace, DisplayMapping, Capability Policy, FocusPolicy, Shell Composition, PresentationSupervisor and InputRouter responsibilities distinct.
2. Capability Policy and FocusPolicy have independent owner IDs and generation counters; neither can impersonate the other.
3. Shell Composition Coordinator and PresentationSupervisor are separate stages. A window projection must be accepted by Shell before any Presentation handoff; a Presentation result is not physical display proof.
4. `GraphApplicationSupervisor.snapshot()` includes process-global `/proc/self/status` RSS observation and is not a suitable per-window/per-instance lookup API. Future integration must use a narrow owner-published AppInstanceRef/lifecycle event; WindowManager does not start/stop Apps.
5. Existing `PolicyModule` has string policy points, returns DEFER for unknown `PO_*` points, and writes through its configured decision sink. `PO_WINDOW_*` must fail closed until explicit rules exist; WindowManager does not own diagnostic persistence.
6. Graph `NodeHandle` rights (`call`/`execute`) are not OS Window capabilities.
7. No dedicated Workspace service, DisplayMapping provider, FocusPolicy or Shell Composition Coordinator runtime was found in the inspected runtime tree. D runtime may only accept injected immutable snapshots/requests until those owners exist.
8. Existing PresentationSupervisor is per-application SceneFrame/LKG logic and must not be called directly as a WindowRef/geometry manager.
9. The G1 model and G2 fake-owner harness are semantic/model evidence only; they do not establish actual owner-service integration.

## 3. Required D1 work

D1 must harden `RequestRef` with source and target owner generations plus a bounded request sequence/epoch; add explicit WindowManager owner generation; bind each capability decision to the exact request ID/fingerprint, requester generation, stable capability ID, subject identity/generation and issuer generation; keep Capability Policy and FocusPolicy epochs independent. Unknown, stale, revoked or mismatched grants fail closed.

The stable capability operation IDs and exact envelope fields are specified in `docs/WINDOW_MANAGER_RUNTIME_RELEASE_GATE.md` §5. D1 is pure model/schema work only; it does not add PolicyModule rules or touch external owner implementations.

## 4. Runtime scope decision

The initial D runtime is limited to a bounded synchronous in-process façade around immutable reducers, injected owner snapshots, typed requests and revision-fenced owner projections. It does not own or instantiate any external service and does not persist state. Exact allowed files are `runtime/window_manager.py` and `tests/test_window_manager_runtime.py`, plus documentation/records/indexes, after D1 and a separate implementation-scope approval.

The forbidden module/API list and release checklist are frozen in `docs/WINDOW_MANAGER_RUNTIME_RELEASE_GATE.md` §§6–7. D runtime remains BLOCKED.

## 5. Safety and evidence

- Static reads only; no existing runtime imports, invocations or tests.
- No `PolicyModule.query`, Graph Registry/CAS operations, GraphApplicationSupervisor start/stop/snapshot, InputRouter/DisplayBroker interaction, PresentationSupervisor submission or host telemetry.
- No filesystem-backed tests, subprocess, VM/Guest/KVM, kernel, namespace, mount, L5, GPU/display/audio/input hardware, device node/ioctl, firmware/driver, DMA/VFIO/PCIe passthrough or physical storage operations.
- No commit/push/reset/history rewrite. A-grade daily-host boundary preserved.
