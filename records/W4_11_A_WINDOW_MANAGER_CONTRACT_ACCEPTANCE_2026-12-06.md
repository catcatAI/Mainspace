# W4.11-A — WindowManager Canonical Contract Acceptance

**Date:** 2026-12-06  
**Result:** ACCEPTED — semantic/contract specification only  
**Runtime:** NOT IMPLEMENTED  
**Next:** W4.11-B — pure in-memory WindowManager reference model (G1)

## Scope

Static inspection of W4.10a canonical owner matrix, A1 coordinate/generation transaction, B state/focus/input routing, C component/lifecycle/capability, E privacy/accessibility, F resource/continuity, Presentation architecture, existing runtime display/input/application registry/application supervisor/Mainspace manager/graph interfaces. Added `docs/WINDOW_MANAGER_ARCHITECTURE_CONTRACT.md` and aligned `plans/MAINSPACE_WINDOW_MANAGER_PLAN.md`.

## Accepted decisions

1. WindowManager owns WindowRef/window state/geometry/visibility/window-to-workspace membership only.
2. Workspace service owns workspace identity/order/active-workspace policy; WindowManager owns window membership association.
3. ApplicationRegistry/Graph Registry own immutable App definition/version; GraphApplicationSupervisor owns in-process App instance lifecycle; neither is a WindowManager.
4. OS FocusPolicy owns actual keyboard focus. WindowManager only requests focus and consumes decisions.
5. OS InputRouter owns normalized input/capture; Shell Composition Coordinator owns composed Shell projection; PresentationSupervisor owns frame/LKG continuity.
6. Window lifecycle, presentation visibility, App runtime lifecycle, workspace selection and keyboard focus are orthogonal.
7. Geometry uses logical coordinate spaces and exact DisplayMapping generations; no physical display inference.
8. RestoreRef is declarative and cannot restore handles, capabilities, App payload, consent or stale policy.
9. Existing `runtime/inputrouting.py` and `runtime/display.py` contain legacy mutable focus fields; they are explicitly not canonical authorities. Migration is assigned to W4.13.
10. Existing GraphApplicationSupervisor is an in-process App lifecycle reference, not an OS process manager or WindowManager.

## Acceptance coverage and static audit

- 15 WM invariants and 20 deterministic scenarios specified for W4.11-B/C.
- Explicit legacy implementation conflict ledger and owner migration boundaries, including duplicate legacy focus fields in InputRouter/DisplayBroker and the absence of a dedicated Workspace service runtime.
- Explicit OPEN list for typed schemas, quotas, numeric geometry, persistence, capabilities and integration.
- Canonical WM IDs: 35 definitions, 35 unique (15 invariants + 20 scenarios).
- Relative Markdown links: 17 checked across the touched docs/plans/records set; 0 broken.
- Canonical owner matrix after Workspace/Window split: 21 rows, 21 unique domains.
- `git diff --check`: PASS.
- No pytest, py_compile, imports, runtime or device operations.

## Safety

Documentation/source inspection only. No runtime imports, tests, py_compile, subprocess, host metrics, user data, filesystem content traversal, VM/Guest, kernel, namespace, mount, L5, GPU/display/audio/input hardware or device operations. No commit/push. A-grade daily-host boundary preserved.
