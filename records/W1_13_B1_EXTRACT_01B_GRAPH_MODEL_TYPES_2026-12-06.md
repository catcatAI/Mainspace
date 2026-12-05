# W1.13-B1-EXTRACT-01B — Graph Model Types Extraction

**Date:** 2026-12-06  
**Decision:** ACCEPTED — pure identity/value/protocol declarations extracted; no graph semantics changed  
**Package facade:** `runtime/graph/__init__.py`  
**Implementation bridge:** `runtime/graph/_legacy_impl.py`

## 1. Exact extraction

Created `runtime/graph/model.py` and moved the following declarations out of `_legacy_impl.py`:

- `NodeKind`, `Relation` and `RESOLUTION_RELATIONS`.
- `DEFAULT_MAX_ARTIFACT_BYTES`.
- `GraphError`, `MissingNodeError`, `DependencyCycleError`, `VersionConflictError`, `CapabilityError`.
- `GraphNode`, `GraphEdge`, `GraphSnapshot`, `DeferredDependency`.
- `GraphRootLease`, `GraphMetadataProvider`.

`ApplicationGraph`, its mutation/snapshot/resolution implementation, `ExecutionPlan`, `NodeHandle` and `GraphRuntime` remain in `_legacy_impl.py` for now. The legacy implementation imports the moved declarations from `.model`; the public package facade continues to re-export the same 18 names and retains the non-`__all__` `RESOLUTION_RELATIONS` dependency.

The facade now rebinds public class `__module__` values for classes defined anywhere under `runtime.graph.*` back to `runtime.graph`. This preserves the historical qualified class path even as implementation classes move into submodules. The facade's copied globals keep `typing.get_type_hints()` working.

## 2. Compatibility and behavior boundary

- `runtime.graph.GraphNode`, `GraphEdge`, `GraphSnapshot`, `NodeKind`, `Relation`, protocols and errors resolve to the exact objects defined in `runtime.graph.model`.
- `GraphNode`, `GraphRuntime` and `ExecutionPlan` retain `__module__ == "runtime.graph"`.
- A GraphNode pickle round-trip through the legacy qualified module path passes.
- `runtime.graph.__all__` remains the exact 18-item sequence.
- `runtime.graph.RESOLUTION_RELATIONS` remains available for `runtime.graph_store`.
- The `runtime.graph_codec` production importer is now `runtime/graph/model.py`; `runtime.storage_contracts` remains imported by `_legacy_impl.py` for GraphRuntime's bounded reader.
- No node identity, canonical JSON, graph revision, snapshot hash, edge ordering, resolution ordering, plan hash, deferred expansion, CAS catalog `/1`, Registry `/1` or `/2`, lease, GC or filesystem behavior was changed.

## 3. Exact acceptance

Selected pure command:

```bash
python3 -m pytest -q -p no:cacheprovider --disable-warnings \
  tests/test_graph_importer_compatibility.py \
  tests/test_entrypoint_import_contract.py \
  tests/test_graph_public_api_golden.py \
  tests/test_graph_catalog_contract.py \
  tests/test_graph_provider_contract.py \
  tests/test_graph_artifact_contract.py
```

Result: **23 passed in 1.78s**. `py_compile` and `git diff --check` passed. The tests cover export manifests, package shape, model/facade identity, stable qualified class names, pickle round-trip, type-hint evaluation, importer inventory, private consumers, Supervisor distinction, public API and serialized golden vectors.

No filesystem-backed tests, CAS/GC/flock tests, VM, `tests/l5/`, namespace/mount/Landlock/seccomp, kernel or hardware test was run in this slice.

## 4. Next boundary

Next is `W1.13-B1-EXTRACT-01C-EXECUTION-PLAN`: move the immutable `ExecutionPlan` value/expansion contract into `runtime/graph/plan.py` while keeping `ApplicationGraph` and its resolver in `_legacy_impl.py`. Use a local resolver import in `ExecutionPlan.expand()` if required to avoid a module cycle. Preserve exact plan hash bytes and class `__module__ == "runtime.graph"` through the facade. `NodeHandle` and `GraphRuntime` remain in `_legacy_impl.py` for that slice.

No commit or push was performed.
