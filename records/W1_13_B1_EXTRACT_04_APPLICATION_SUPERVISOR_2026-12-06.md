# W1.13-B1-EXTRACT-04 — GraphApplicationSupervisor Extraction

**Date:** 2026-12-06  
**Decision:** ACCEPTED — in-process application supervisor moved behind legacy facade

## 1. Exact extraction

- Moved `runtime/graph_supervisor.py` implementation to `runtime/graph/application_supervisor.py` byte-identically.
- Source SHA-256 before/after move: `780ced2403dde1bb6721931a9c4120a606df3ad743b1d7ec086da3eeec81f953`.
- Replaced `runtime/graph_supervisor.py` with a compatibility facade retaining the exact five-item `__all__` list and the old module path for public/private class objects.
- `GraphApplicationSupervisor`, `InstanceState`, and the error classes are the same objects through old and new paths; class `__module__` remains `runtime.graph_supervisor` when using the legacy facade.
- The implementation remains in-process only. It does not spawn OS processes and is not a kernel sandbox or process manager.
- The production importer inventory still shows no production importer for `runtime.graph_supervisor` or `runtime.graph.application_supervisor`; the supervisor remains opt-in and test-only.

## 2. Exact acceptance

The final selected Graph package regression included:

- 23 pure importer/public compatibility/catalog/provider/artifact tests;
- 7 pure fake-store catalog/Registry lease contract tests;
- 9 in-process GraphApplicationSupervisor lifecycle tests;
- 2 pure Supervisor/CLI compatibility tests;
- 21 explicitly selected in-memory GraphRuntime tests, excluding all `tmp_path`/CAS filesystem cases.

**Combined result: 61 passed in 3.76s.** `py_compile` and `git diff --check` passed. A separate post-move identity check confirmed `GraphApplicationSupervisor` is distinct from `runtime.supervisor.Supervisor`, with each retaining its own module path. No QEMU process remained.

No filesystem-backed tests, OS Supervisor lock-file tests, CAS/GC/flock tests, VM, `tests/l5/`, namespace/mount/Landlock/seccomp, kernel or hardware test was run in this slice.

## 3. Behavior boundary

- Instance state transitions, capacity limit, factory lifecycle, in-flight invoke accounting, close/stop semantics and snapshot reporting are unchanged.
- `/proc/self/status` RSS observation remains process-global and read-only; it is not per-instance memory accounting.
- `GraphApplicationSupervisor` remains distinct from the OS `runtime.supervisor.Supervisor`.
- No production boot/CLI wiring was added.
- No Graph/CAS/Registry serialization, leases, GC, file formats or hardware behavior changed.
- No commit or push.
