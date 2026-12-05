# W1.13-B1-EXTRACT-01F — Pure Resolver Extraction

**Date:** 2026-12-06  
**Decision:** ACCEPTED — resolver algorithm extracted; compatibility wrapper retained

## 1. Exact extraction

- Created `runtime/graph/resolver.py` with module-level `resolve_snapshot()` containing the previous `ApplicationGraph._resolve_snapshot()` algorithm.
- The function retains the exact argument contract: `root_id`, node mapping, edge tuple, ancestry, optional immutable snapshot and optional outgoing index.
- `ApplicationGraph._resolve_snapshot()` remains as a static compatibility wrapper that delegates to `resolver.resolve_snapshot()`.
- `ApplicationGraph.resolve()`, `ExecutionPlan.expand()` and `GraphRuntime._expand_node()` continue to use the same wrapper and therefore the same resolver function/class ownership path.
- The package facade exposes the resolver module's globals for internal introspection without adding `resolve_snapshot` to the public 18-item `__all__` list.

## 2. Exact acceptance

The selected regression again combined 23 pure importer/public compatibility/catalog/provider/artifact tests and 21 explicitly selected in-memory GraphRuntime nodes. The 21 selected runtime nodes excluded all `tmp_path`/CAS filesystem cases.

**Result: 44 passed in 1.79s.** `py_compile` and `git diff --check` passed. The selection includes graph resolution order, plan hash stability, deferred expansion, cycle detection, version conflict handling, immutable snapshot reuse, old-plan behavior, and GraphRuntime lifecycle.

No filesystem-backed tests, CAS/GC/flock tests, VM, `tests/l5/`, namespace/mount/Landlock/seccomp, kernel or hardware test was run.

## 3. Behavior boundary

- DFS traversal order, outgoing-edge ordering, cycle ancestry, version selection/conflict rules, deferred dependency records, relevant-edge ordering, canonical plan payload and plan hash construction were moved unchanged.
- `ApplicationGraph._resolve_snapshot()` remains available for existing in-repository/private consumers.
- No graph node IDs, graph snapshot hashes, execution plan hashes, catalog/Registry serialized bytes, CAS/lease/GC behavior or OS Supervisor behavior changed.
- No commit or push.

## 4. Next boundary

Next is `W1.13-B1-EXTRACT-01G-REMOVE-LEGACY-AGGREGATOR`: remove the now-unused `_legacy_impl.py` aggregation module and make `runtime/graph/__init__.py` explicitly assemble its 18 exports from `model`, `plan`, `runtime` and `application_graph`. Keep the resolver as an internal module, preserve `RESOLUTION_RELATIONS`, private module attributes through facade fallback, class `__module__` names and type-hint globals. This is import-surface cleanup only.
