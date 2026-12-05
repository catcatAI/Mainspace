# Presentation Supervisor P2 — Frame Continuity Model

**Date:** 2026-12-05  
**Status:** Implemented and focused-tested as a software-only state model. No rasterization or display backend integration.

## Delivered

- `runtime/presentation_supervisor.py`
- `tests/test_presentation_supervisor.py`

### Continuity behavior

- The system shell/status surface is supervisor-owned and remains present independently of application frame submissions.
- A presented `SceneFrame` becomes the application's last-known-good frame.
- A stalled/failed application keeps its last-known-good frame; the supervisor adds a system-owned fallback descriptor restricted to the application's previous frame bounds.
- Resume removes the fallback descriptor without destroying the retained frame.
- Missing application frames never clear the system shell or other applications' retained frames.

### Bounded submission behavior

- Global pending-frame queue has a hard configured limit.
- At most one pending frame per application; a newer frame coalesces/replaces that application's older pending frame.
- Frame command count and tracked application count are bounded.
- Per-app frame generations must increase; stale submissions are rejected.
- Submission timestamps must be monotonic.
- STATIC policy rejects application frame submissions and clears pending submissions while retaining all already-presented last-known-good frames.
- REDUCED policy lowers the pending queue cap; FULL uses the configured cap.
- No application callback is invoked by the supervisor.

### Policy integration

Consumes a `PolicyDecision` from P1:
- OS_CRITICAL / unhealthy backend → STATIC presentation mode.
- CONSTRAINED / RECOVERY → REDUCED mode.
- NORMAL → FULL mode.

The system-owned shell message reflects policy state. This is state-model integration only; the arbiter still consumes synthetic metrics and the supervisor does not control a compositor.

### Tests

Focused result across P1 and P2: **30 passed**.

P2 coverage includes last-known-good retention, independent system shell, per-app coalescing, global queue bounds, stalled/failed fallback bounds, resume, static freeze, reduced queue cap, recovery, stale frame rejection, command/app caps, immutable snapshots, and validation failures.

Static checks:
- `py_compile` passed for both implementation and test modules.
- `git diff --check` passed.

## Deliberate limits

- `SceneFrame` is retained as immutable software data; no pixels are produced.
- Fallback is a system-owned semantic descriptor, not a rendered overlay.
- The supervisor is a single-owner/serialized state machine; concurrent callers must be serialized by the future Presentation Supervisor actor/IPC boundary.
- No OS scheduler, host metric, process, thread, GPU, DRM, display, input device, or physical hardware API is used.
- Passing these tests proves only Python state/queue behavior, not compositor stability or physical screen continuity.

## Next

P3 should add a software-only frame lifecycle/deadline simulator and priority-inversion model, then connect accessibility/input recovery semantics. Do not integrate a real display backend or host scheduler under the current A-level hardware safety boundary.
