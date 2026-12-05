# W1.13-B1-EXTRACT-01D — GraphRuntime and NodeHandle Extraction

**Date:** 2026-12-06  
**Decision:** ACCEPTED — in-process runtime/handle implementation extracted; lifecycle semantics unchanged

## 1. Exact extraction

- Created `runtime/graph/runtime.py` and moved `NodeHandle` and `GraphRuntime` from `_legacy_impl.py`.
- `_legacy_impl.py` imports and re-exports those same class objects for the package facade's stable 18-item `__all__`.
- `runtime.py` imports `ExecutionPlan` and model contracts from their new modules.
- `GraphRuntime._expand_node()` imports `ApplicationGraph` locally only when the no-provider deferred-resolution path is used. This preserves the existing resolver call while avoiding an import cycle during package initialization.
- The package facade now copies runtime implementation globals as well as legacy globals, preserving `typing.get_type_hints()` for `GraphRuntime` methods after `__module__` rebinding.
- Public `NodeHandle` and `GraphRuntime` class paths remain `runtime.graph`; the objects are identical to `runtime.graph.runtime.NodeHandle` and `.GraphRuntime`.
- `runtime.storage_contracts` production importer is now `runtime/graph/runtime.py`; the exact importer manifest was updated.

## 2. Exact acceptance

The selected suite combined 23 pure importer/public compatibility/catalog/provider/artifact tests and 21 explicitly selected in-memory `tests/test_graph_runtime.py` nodes. The runtime selection excluded every `tmp_path`/CAS filesystem case. It covered binding/rights, unpinned-node rejection, graph identity/plan hash, deferred expansion, cycle/version-conflict checks, immutable snapshots, old-plan expansion, in-flight call/close behavior and presentation-node non-runtime dependencies.

**Result: 44 passed in 1.79s.** `py_compile` and `git diff --check` passed. Type-hint evaluation for `GraphRuntime.bind_lazy()` and `.call()` passed; public class module names and facade identity passed.

No filesystem-backed tests, CAS/GC/flock tests, VM, `tests/l5/`, namespace/mount/Landlock/seccomp, kernel or hardware test was run.

## 3. Behavior boundary

- `GraphRuntime` lease acquisition/release, lazy bounded CAS reads, rights enforcement, expansion, plan-hash extension, locking and in-flight close behavior were moved without logic changes.
- `NodeHandle` token identity and rights fields are unchanged.
- Deferred resolution still calls the same `ApplicationGraph._resolve_snapshot()` implementation.
- No node IDs, graph snapshots, plan hashes, catalog bytes, Registry bytes, CAS semantics, GC semantics or OS Supervisor lifecycle changed.
- `ApplicationGraph` mutation/snapshot/resolver remains in `_legacy_impl.py` for now.

No commit or push.

## 4. Next boundary

Next is `W1.13-B1-EXTRACT-01E-APPLICATION-GRAPH`: move the `ApplicationGraph` mutable registry/snapshot/resolution class into `runtime/graph/application_graph.py` while preserving its behavior. `ExecutionPlan.expand()` and `GraphRuntime._expand_node()` must then import the same class lazily from that module. The `_resolve_snapshot()` algorithm remains part of the class for this slice; a separate resolver extraction is a later bounded step.
