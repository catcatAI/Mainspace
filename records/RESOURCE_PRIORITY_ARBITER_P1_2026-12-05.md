# Resource Priority Arbiter — P1 Software Reference

**Date:** 2026-12-05  
**Status:** Implemented and focused-tested as a deterministic software policy simulator. Not connected to the host scheduler, metrics, compositor, or devices.

## Delivered

- `runtime/resource_priority.py`
- `tests/test_resource_priority.py`

The arbiter accepts caller-supplied normalized synthetic metrics and an explicit monotonic timestamp. It does not read host CPU/memory/I/O counters and does not invoke scheduling or display APIs.

### Service classes

- OS_CRITICAL
- PRESENTATION_CONTROL
- PRESENTATION_QUALITY
- APP_INTERACTIVE
- APP_BACKGROUND

### Pressure states

- NORMAL
- CONSTRAINED
- OS_CRITICAL
- RECOVERY

Escalation is immediate. De-escalation uses separate lower exit thresholds and a configurable dwell period. OS_CRITICAL first steps down to CONSTRAINED when critical pressure clears but constrained pressure remains; it does not jump directly to NORMAL. RECOVERY restores quality and application budgets gradually.

### Advisory CPU share profiles

| State | OS critical | Presentation control | Presentation quality | App interactive | App background |
|---|---:|---:|---:|---:|---:|
| NORMAL | 36% | 15% | 9% | 30% | 10% |
| CONSTRAINED | 45% | 18% | 7% | 25% | 5% |
| OS_CRITICAL | 70% | 18% | 2% | 8% | 2% |
| RECOVERY | 35% | 15% | 10% | 30% | 10% |

These are deterministic policy shares for simulation and design discussion. They are **not** CPU quotas, kernel scheduling weights, reservations, or guaranteed execution time. Exact platform budgets require measurement and later OS integration.

### Presentation continuity behavior

- NORMAL: full effects, bounded queue of 3, 4096 KiB/tick asset decode budget.
- CONSTRAINED: reduced/static-quality policy, animations and optional effects disabled, queue of 2, 1024 KiB/tick.
- OS_CRITICAL: static mode, queue of 1, 128 KiB/tick, 18% advisory CPU share reserved for presentation control, while optional quality receives only 2%.
- RECOVERY: reduced mode and gradual restoration.
- Unhealthy presentation backend forces a static fallback policy and disables animation/effects/decode budget without pretending the physical display has recovered.
- All profiles preserve the last-known-good state as a contract flag.

### Tests

Focused result: **17 passed**.

Coverage includes service-class ordering, CPU share conservation, constrained/critical degradation, minimum presentation-control share, immediate escalation, critical-to-constrained dwell, gradual recovery, renewed pressure during recovery, backend-failure fallback, normalized input validation, immutable CPU-share map, and monotonic timestamp enforcement.

Static checks:
- `py_compile runtime/resource_priority.py tests/test_resource_priority.py` passed.
- `git diff --check` passed.

## Integration boundaries and non-claims

- Existing `runtime/scheduling.py` is a legacy job classifier (foreground/background/latency-critical). It is not a system-wide resource arbiter and was not changed or wired to this module.
- No host metrics provider is connected.
- No actual CPU, memory, I/O, process, thread, compositor, scene, GPU, DRM, or display operation is performed.
- The last-known-good flag expresses a required contract; this module does not own or retain a real SceneFrame.
- Advisory percentages do not prove starvation freedom or real-time guarantees.
- This is a software policy reference, not evidence of Linux scheduler or hardware behavior.

## Next integration step

P2 has since connected this arbiter to the software-only Presentation Supervisor model in `runtime/presentation_supervisor.py`, with retained SceneFrame, system-owned fallback descriptors, bounded/coalescing submissions, and app-stall/recovery tests. The next step is P3: deterministic frame lifecycle/deadline and priority-inversion simulation. Do not connect host scheduler metrics or physical display backends in that phase.
