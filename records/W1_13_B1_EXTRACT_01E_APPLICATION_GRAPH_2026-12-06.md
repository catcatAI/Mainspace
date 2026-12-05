# W1.13-B1-EXTRACT-01E — ApplicationGraph Extraction

**Date:** 2026-12-06  
**Decision:** ACCEPTED — mutable graph registry/snapshot/resolution class extracted; resolver algorithm unchanged

## 1. Exact extraction

- Created `runtime/graph/application_graph.py` and moved the `ApplicationGraph` class from `_legacy_impl.py`.
- `_legacy_impl.py` is now an import-only compatibility aggregator that re-exports the same 18 public `runtime.graph` names from the package's implementation modules.
- `ApplicationGraph` imports model types and `ExecutionPlan` from their dedicated modules.
- `ExecutionPlan.expand()` and `GraphRuntime._expand_node()` now lazily import `ApplicationGraph` from `.application_graph`; this preserves the same class object and avoids module initialization cycles.
- The package facade rebinds `ApplicationGraph.__module__` to `runtime.graph`; the legacy public class path remains stable.
- The `_resolve_snapshot()` static method and its complete resolution algorithm remain inside `ApplicationGraph` unchanged. No separate resolver module has been introduced yet.

## 2. Facade/type-hint correction

The first selected regression caught that `typing.get_type_hints(ExecutionPlan)` could no longer find `Mapping` after `_legacy_impl.py` became an import-only aggregator. The package facade now merges non-dunder globals from the model, plan, application-graph and runtime implementation modules, in addition to the compatibility aggregator. `get_type_hints(ExecutionPlan)` and `get_type_hints(ApplicationGraph.resolve)` pass. The initial failing run is not counted as acceptance.

## 3. Exact acceptance

The same 23 pure importer/public compatibility/catalog/provider/artifact tests and 21 explicitly selected in-memory GraphRuntime nodes were rerun. The 21 selected runtime nodes exclude all `tmp_path`/CAS filesystem cases and include deferred expansion, resolution, version conflicts, snapshot reuse, old-plan behavior and runtime close/locking.

**Result: 44 passed in 1.79s.** `py_compile` and `git diff --check` passed. No filesystem-backed tests, CAS/GC/flock tests, VM, `tests/l5/`, namespace/mount/Landlock/seccomp, kernel or hardware test was run.

## 4. Behavior boundary

- ApplicationGraph node/edge mutation, version checks, revision increments, snapshot cache, canonical graph hash, edge ordering and resolver algorithm are unchanged.
- `ApplicationGraph._resolve_snapshot()` remains available under the same class path for the next resolver extraction.
- `ExecutionPlan.expand()` and `GraphRuntime._expand_node()` still invoke the same `_resolve_snapshot()` implementation.
- No node IDs, graph hashes, plan hashes, deferred ancestry, catalog bytes, Registry bytes, CAS/lease/GC or OS Supervisor behavior changed.
- `runtime.graph_store`, `runtime.application_registry`, `runtime.graph_supervisor`, `runtime.cas`, `runtime.supervisor` and `runtime.cli` paths remain unchanged.

No commit or push.

## 5. Next boundary

Next is `W1.13-B1-EXTRACT-01F-RESOLVER`: move the body of `ApplicationGraph._resolve_snapshot()` into `runtime/graph/resolver.py` as a pure resolver function. Retain `ApplicationGraph._resolve_snapshot()` as a thin compatibility wrapper delegating to that function; update the internal plan/runtime call sites only if necessary. Preserve traversal order, cycle/version-conflict behavior, deferred ancestry, snapshot references and exact plan hashes.
