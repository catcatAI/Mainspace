# G0 Finding — Supervisor Module Boundary Correction

## Finding

A Graph Application Supervisor implementation had replaced the legacy `runtime/supervisor.py` module. The legacy module is imported by `runtime.cli`, `ui.server`, and wire reconnect tests. This made the public CLI import fail with:

`ImportError: cannot import name 'Supervisor' from 'runtime.supervisor'`

This was confirmed by importing `runtime.cli`; no runtime boot or hardware operation was performed.

## Root cause

Two different lifecycle owners shared one module path:
- Legacy OS Runtime Supervisor: boot/shutdown, persistent status/journal, Mainspace, sessions, ResMgr, WireHost.
- Graph Application Supervisor: in-process graph application instances, dispatcher, plan/runtime ownership and inflight invocation drain.

These are separate lifecycle domains and must not share a public module identity.

## Correction

- Restored `runtime/supervisor.py` from repository baseline.
- Moved Graph Application Supervisor to `runtime/graph_supervisor.py`.
- Updated Graph Supervisor and Application Registry tests to import the separate module.
- Updated Graph architecture specification and dependency inventory.
- Added `tests/test_supervisor_compat.py` to guard legacy CLI/UI imports and new Graph Supervisor module path.

## Validation

- Pure import check: `runtime.supervisor.Supervisor`, `runtime.cli`, `ui.server`, and `runtime.graph_supervisor.GraphApplicationSupervisor` all import successfully.
- Focused tests: `tests/test_supervisor.py tests/test_application_registry.py tests/test_graph_runtime.py tests/test_graph_store.py tests/test_cas.py tests/wire/test_reconnect.py` — **75 passed in 3.59s**.
- Combined focused regression including the new compatibility test and Presentation/Display/Input suite: **152 passed in 3.93s**.
- No runtime boot, real guest, KVM, namespace, mount, Landlock integration, physical device, GPU, display or audio backend was invoked.

## Architectural rule

Never replace a legacy public module path with a new subsystem implementation until all consumers and compatibility requirements are mapped. New lifecycle domains receive distinct modules and explicit adapters.

- `git diff --check`: passed.
