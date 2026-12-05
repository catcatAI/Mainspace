# W1.13-B1-EXTRACT-01A — Graph Package Facade Bootstrap

**Date:** 2026-12-06  
**Decision:** ACCEPTED — mechanical package-facade bootstrap; no graph semantics changed  
**Compatibility basis:** `records/W1_13_B1_IMPORTER_PUBLIC_COMPATIBILITY_REVIEW_2026-12-06.md`

## 1. Exact change

- Moved `runtime/graph.py` byte-for-byte to `runtime/graph/_legacy_impl.py`.
- Added `runtime/graph/__init__.py` as the stable `runtime.graph` package facade.
- The implementation source SHA-256 is `f010d8e057387bb2bd962f607ef48b398c028d77f74da066be38b3f0b2e30308`; it exactly matches `git show HEAD:runtime/graph.py` before the move. No implementation line was edited in the move.
- The facade preserves the exact 18-item `__all__` sequence, copies the implementation module globals needed by type-hint evaluation/introspection, preserves `RESOLUTION_RELATIONS`, and falls back to the implementation for legacy attributes.
- Public Graph class `__module__` names are rebound to `runtime.graph` so existing qualified names and pickling lookups remain stable.
- There is no competing `runtime/graph.py` file beside the package.

## 2. Compatibility issues found and fixed during the slice

The first selected regression exposed two real facade issues:

1. The static importer manifest still expected `runtime/graph.py` as the importer of `runtime.graph_codec` and `runtime.storage_contracts`. Those expected internal source paths were updated to `runtime/graph/_legacy_impl.py`; the external public importer paths remain unchanged.
2. Rebinding `ExecutionPlan.__module__` to `runtime.graph` made `typing.get_type_hints(ExecutionPlan)` evaluate against the facade globals, where `Mapping` was initially absent. The facade now preserves non-dunder implementation globals, and the provider-contract type-hint test passes.

These failures were corrected before acceptance; they are not counted as passing tests.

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

Result: **23 passed in 1.84s**. This includes package-shape/no-competing-module checks, all 18 exports, internal `RESOLUTION_RELATIONS`, stable `GraphNode`/`GraphRuntime`/`ExecutionPlan.__module__`, `get_type_hints(ExecutionPlan)`, production importer inventory, private consumer imports, CLI/OS Supervisor distinction and golden node/plan/catalog/Registry vectors.

`py_compile` and `git diff --check` passed. No filesystem-backed tests, CAS/GC/flock tests, VM, `tests/l5/`, namespace/mount/Landlock/seccomp, kernel or hardware test was run in this slice.

## 4. Explicit non-changes

- No model/resolver/plan/runtime semantic decomposition yet; `_legacy_impl.py` still contains the original implementation.
- No GraphNode identity, graph revision, edge ordering, resolution ordering, plan hash or deferred-expansion behavior change.
- No graph-catalog `/1`, Registry `/1` or `/2`, CAS root, chunk manifest, lease, GC or filesystem behavior change.
- No changes to `runtime.graph_store`, `runtime.application_registry`, `runtime.graph_supervisor`, `runtime.cas`, `runtime.supervisor`, `runtime.cli` import paths.
- `ApplicationRegistry` and `GraphApplicationSupervisor` remain opt-in APIs; OS `Supervisor` remains distinct.
- F4 legacy raw-read safety and F5 manifest/GC semantics remain explicitly deferred.

No commit or push was performed.
