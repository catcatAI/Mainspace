# W1.13-B1-EXTRACT-01G — Remove Legacy Aggregator

**Date:** 2026-12-06  
**Decision:** ACCEPTED — package facade now assembles public exports directly from implementation modules

## 1. Exact change

- Removed the now-unused `runtime/graph/_legacy_impl.py` import aggregator.
- `runtime/graph/__init__.py` now imports the component modules directly: `model`, `plan`, `runtime`, `application_graph` and `resolver`.
- The facade explicitly imports and assembles the exact historical 18-item `__all__` sequence from the owning implementation modules.
- `RESOLUTION_RELATIONS` remains an explicit internal compatibility attribute (not added to `__all__`).
- Private implementation attributes remain reachable through module `__getattr__` fallback across the component modules; `__dir__` includes their names.
- All public class `__module__` values remain `runtime.graph`; type-hint globals are merged from the component modules.
- `tests/test_graph_importer_compatibility.py` now asserts there is no competing `runtime/graph.py` and no `_legacy_impl.py` aggregator.

## 2. Exact acceptance

The selected 23 pure importer/public compatibility/catalog/provider/artifact tests plus 21 explicitly selected in-memory GraphRuntime tests passed.

**Result: 44 passed in 1.91s.** `py_compile` and `git diff --check` passed. This selection excludes every `tmp_path`/CAS filesystem test and includes public exports, pickle/type hints, private imports, deferred resolution, cycle/version conflicts, immutable snapshots, plan hashes and runtime lifecycle.

No filesystem-backed tests, CAS/GC/flock tests, VM, `tests/l5/`, namespace/mount/Landlock/seccomp, kernel or hardware test was run.

## 3. Graph package structure after EXTRACT-01G

- `model.py` — node/relation identity, errors, immutable values, lease/provider contracts and limits.
- `application_graph.py` — mutable graph registry, revision/snapshot publication and compatibility resolver wrapper.
- `resolver.py` — deterministic pure dependency resolver and plan builder.
- `plan.py` — immutable ExecutionPlan and deferred expansion.
- `runtime.py` — NodeHandle and GraphRuntime.
- `__init__.py` — stable public facade and legacy private-attribute fallback.

The next package work moves the existing CAS catalog, ApplicationRegistry and GraphApplicationSupervisor implementations into `catalog.py`, `registry.py` and `application_supervisor.py`, preserving their old module paths as compatibility facades.

No graph semantics, CAS/catalog/Registry formats, lease/GC behavior, OS Supervisor behavior or hardware behavior changed. No commit or push.
