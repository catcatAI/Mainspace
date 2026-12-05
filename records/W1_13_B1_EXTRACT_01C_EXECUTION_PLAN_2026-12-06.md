# W1.13-B1-EXTRACT-01C — Immutable ExecutionPlan Extraction

**Date:** 2026-12-06  
**Decision:** ACCEPTED — immutable plan/deferred-expansion contract extracted; graph resolution behavior unchanged

## 1. Exact extraction

- Created `runtime/graph/plan.py` and moved the `ExecutionPlan` dataclass, `node()`, `declared_node()` and `expand()` methods from `_legacy_impl.py`.
- `_legacy_impl.py` imports `ExecutionPlan` from `.plan`; `ApplicationGraph` and its snapshot/resolution implementation remain in `_legacy_impl.py`.
- `ExecutionPlan.expand()` imports `ApplicationGraph` locally at call time. This keeps the plan value module independent of the mutable graph/resolver module during package initialization and avoids an import cycle.
- The public package facade rebinds `ExecutionPlan.__module__` to `runtime.graph`; `runtime.graph.ExecutionPlan` remains the same class object as `runtime.graph.plan.ExecutionPlan`.
- `NodeHandle` and `GraphRuntime` remain in `_legacy_impl.py` for the next slice.

## 2. Exact acceptance

The 23 pure importer/public compatibility/catalog/provider/artifact tests passed, together with 21 explicitly selected in-memory `tests/test_graph_runtime.py` nodes. The 21 selected runtime nodes exclude every `tmp_path`/CAS filesystem case and include plan hash stability, resolution order, deferred expansion, cycle/version-conflict handling, immutable snapshot reuse, old-plan expansion and in-flight call lifecycle.

**Result: 44 passed in 1.85s.** `py_compile` passed for the package, model, plan and legacy implementation modules. No filesystem-backed test was executed.

## 3. Behavior boundary

- Existing golden plan hashes and serialized graph vectors remain unchanged.
- `ExecutionPlan` fields, mapping immutability, deferred dependency ancestry, expansion selection and version-conflict behavior are unchanged.
- `ApplicationGraph._resolve_snapshot()` remains the sole resolver implementation in this slice.
- No node ID, edge ordering, graph snapshot, catalog `/1`, Registry `/1` or `/2`, CAS, lease, GC, filesystem or OS Supervisor behavior changed.
- `GraphRuntime` and `NodeHandle` remain in `_legacy_impl.py`.

No VM, `tests/l5/`, namespace/mount/Landlock/seccomp, kernel or hardware test was run. No commit or push.

## 4. Next boundary

Next is `W1.13-B1-EXTRACT-01D-GRAPH-RUNTIME`: move `NodeHandle` and `GraphRuntime` into `runtime/graph/runtime.py`. Keep the dependency on `ApplicationGraph._resolve_snapshot()` lazy/local to avoid a cycle; preserve `BoundedBlobReader`, `Any`/`Callable` type-hint globals and the public class `__module__ == "runtime.graph"` via the facade. `ApplicationGraph` and its resolver remain in `_legacy_impl.py` for that slice.
