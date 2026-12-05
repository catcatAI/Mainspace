# W1.13-B1 — Final Importer and Public Compatibility Review

**Date:** 2026-12-06  
**Status:** ACCEPTED FOR THE FIRST PACKAGE-FACADE EXTRACTION SLICE; PRESERVATION OBLIGATIONS FROZEN  
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`  
**Scope:** Static AST importer inventory, public export manifests, private in-repository consumers, runtime entrypoints, Supervisor distinction and dynamic-loader boundaries. No filesystem integration, VM, L5, kernel or hardware tests were executed for this review.

## 1. Executive result

The final importer/public compatibility gate passes for beginning a mechanical `runtime.graph` package-facade bootstrap. The repository-wide AST scan covered **233 Python files** across `runtime`, `applications`, `ui`, `examples` and `tests`; all 233 parsed without errors. The exact production importer sets and module export manifests are now frozen by `tests/test_graph_importer_compatibility.py`.

The selected pure compatibility regression passed **23 tests in 1.78s**. It includes explicit module `__all__` vectors, stable legacy imports, production importer inventory, in-repository private-import dependencies, OS/Graph Supervisor separation, CLI entrypoints, Graph public API/golden vectors, catalog validators, provider contracts and artifact bounds. No filesystem-backed tests were included.

This review authorizes only the next code-only package-facade bootstrap. It does not authorize a broad refactor, filesystem suite, production boot wiring, CAS schema changes, F4/F5 semantic changes or hardware work. No module has been moved yet in this review.

## 2. Direct production importer inventory

Production means `runtime/`, `applications/`, `ui/` and `examples/`; test importers are listed separately below. Exact production importer sets are asserted by the AST test.

| Module | Direct production importers | Interpretation |
|---|---|---|
| `runtime.graph` | `examples/engineering_calculator/app.py`; `runtime/application_registry.py`; `runtime/assets.py`; `runtime/graph_store.py` | Core model/runtime types have four production consumers |
| `runtime.graph_store` | `runtime/application_registry.py` | Catalog adapter is consumed by Registry only |
| `runtime.cas` | `examples/engineering_calculator/app.py`; `runtime/application_registry.py`; `runtime/cli.py`; `runtime/graph_store.py` | Keep CAS as a distinct storage boundary |
| `runtime.application_registry` | none | Opt-in API; currently test-only, not wired into OS boot/CLI |
| `runtime.graph_supervisor` | none | Opt-in in-process lifecycle API; currently test-only, not an OS process manager |
| `runtime.graph_codec` | `runtime/application_registry.py`; `runtime/graph.py`; `runtime/graph_store.py` | Shared canonical serialization helper |
| `runtime.storage_contracts` | `runtime/graph.py` | Internal typed storage protocol boundary |
| `runtime.supervisor` | `runtime/cli.py`; `ui/server.py` | OS runtime composition root; preserve independently |
| `runtime.cli` | `runtime/__main__.py`; `ui/server.py` | CLI entrypoint and UI state-restore dependency |

### Test-only direct importer files

- `runtime.graph`: `tests/integration/test_f2_catalog_registry_lease.py`, `tests/integration/test_f6_persisted_catalog_fixtures.py`, `tests/test_application_registry.py`, `tests/test_assets.py`, `tests/test_graph_artifact_contract.py`, `tests/test_graph_catalog_contract.py`, `tests/test_graph_catalog_lease_contract.py`, `tests/test_graph_provider_contract.py`, `tests/test_graph_public_api_golden.py`, `tests/test_graph_runtime.py`, `tests/test_graph_store.py`, `tests/test_supervisor.py`.
- `runtime.graph_store`: `tests/integration/test_f2_catalog_registry_lease.py`, `tests/integration/test_f6_persisted_catalog_fixtures.py`, `tests/test_application_registry.py`, `tests/test_graph_catalog_contract.py`, `tests/test_graph_catalog_lease_contract.py`, `tests/test_graph_provider_contract.py`, `tests/test_graph_public_api_golden.py`, `tests/test_graph_store.py`.
- `runtime.cas`: `tests/integration/test_f2_catalog_registry_lease.py`, `tests/integration/test_f3_c6_blob_path_handling.py`, `tests/integration/test_f6_persisted_catalog_fixtures.py`, `tests/test_application_registry.py`, `tests/test_cas.py`, `tests/test_cas_bounded_blob.py`, `tests/test_cas_bounded_read.py`, `tests/test_cas_manifest_contract.py`, `tests/test_graph_runtime.py`, `tests/test_graph_store.py`.
- `runtime.application_registry`: `tests/integration/test_f2_catalog_registry_lease.py`, `tests/test_application_registry.py`, `tests/test_graph_catalog_lease_contract.py`, `tests/test_graph_public_api_golden.py`.
- `runtime.graph_supervisor`: `tests/test_application_registry.py`, `tests/test_entrypoint_import_contract.py`, `tests/test_graph_public_api_golden.py`, `tests/test_supervisor.py`, `tests/test_supervisor_compat.py`.
- `runtime.graph_codec`: `tests/integration/test_f6_persisted_catalog_fixtures.py`, `tests/test_graph_catalog_contract.py`.
- `runtime.storage_contracts`: no direct test importer; `runtime.graph` is its production consumer.
- `runtime.supervisor`: `tests/test_entrypoint_import_contract.py`, `tests/test_graph_public_api_golden.py`, `tests/test_supervisor_compat.py`, `tests/test_supervisor_lock_process.py`, `tests/wire/test_reconnect.py`.
- `runtime.cli`: `tests/test_entrypoint_import_contract.py`, `tests/test_supervisor_compat.py`.

## 3. Public export manifests

The exact `__all__` sequences are frozen in `tests/test_graph_importer_compatibility.py`:

| Existing import path | Export manifest |
|---|---|
| `runtime.graph` | `NodeKind`, `Relation`, `GraphError`, `MissingNodeError`, `DependencyCycleError`, `VersionConflictError`, `CapabilityError`, `GraphNode`, `GraphEdge`, `GraphSnapshot`, `ApplicationGraph`, `DeferredDependency`, `ExecutionPlan`, `NodeHandle`, `GraphRuntime`, `GraphRootLease`, `GraphMetadataProvider`, `DEFAULT_MAX_ARTIFACT_BYTES` |
| `runtime.graph_store` | `CASGraphCatalog` |
| `runtime.cas` | `CASStore`, `CASRootLease`, `sha256`, `CHUNK_SIZE` |
| `runtime.application_registry` | `ApplicationRegistry`, `ApplicationRegistryError` |
| `runtime.graph_supervisor` | `InstanceState`, `SupervisorError`, `InstanceNotFoundError`, `InstanceUnavailableError`, `GraphApplicationSupervisor` |
| `runtime.graph_codec` | `canonical_json` |
| `runtime.storage_contracts` | `BoundedBlobReader` |

`runtime.__init__` exports only `__version__`; it is not a Graph facade. `runtime.supervisor` and `runtime.cli` do not currently define `__all__`; their supported entrypoint contracts are tested directly.

## 4. Internal/private import dependencies that must not be dropped

These names are not all public `__all__` exports, but they are real in-repository consumers and are explicitly checked by the new compatibility test. During extraction, either preserve them through the old facade or migrate the consumer in the same reviewed change.

- `runtime.graph.RESOLUTION_RELATIONS`: imported by `runtime.graph_store` (not listed in Graph `__all__`).
- `runtime.graph_store`: `_canonical_bytes`, `_edge_to_dict`, `_node_to_dict`, `_shard_key`, `_validate_catalog_root`, `_validate_shard` are imported by contract/golden tests.
- `runtime.application_registry._serialize_snapshot`: imported by the Registry golden test.
- `runtime.cas.MAX_MANIFEST_BYTES` and `runtime.cas.validate_chunk_manifest_v0`: imported by bounded-read/manifest tests.
- `runtime.cli._restore_state`: imported by production `ui/server.py`; this private dependency is not part of the Graph package move and must remain functional.
- `runtime.graph_store` and `runtime.application_registry` must retain their existing import paths as compatibility facades if their implementations later move.

## 5. Entrypoints and lifecycle ownership

- `pyproject.toml` console script remains `ms-runtime = runtime.cli:main`.
- `python -m runtime` resolves `runtime.__main__.main`, which is the same function object as `runtime.cli.main`.
- `ui/server.py` directly imports `runtime.supervisor.Supervisor` and `runtime.cli._restore_state`.
- `runtime.cli` imports the OS `runtime.supervisor.Supervisor`.
- `runtime.graph_supervisor.GraphApplicationSupervisor` remains a separate in-process application lifecycle manager. It is not an OS process manager, is not production-wired, and must never alias or replace `runtime.supervisor.Supervisor`.
- `ApplicationRegistry` and `GraphApplicationSupervisor` currently have no production importers. Keep them opt-in APIs; do not invent boot-time or CLI integration in B1.

## 6. Dynamic import boundary

No dynamic module loader (`importlib.import_module`, `spec_from_file_location`, `module_from_spec`, plugin entry-point loader or equivalent) was found in the Graph/CAS/Registry/GraphSupervisor/codec/storage-contract target modules. `runtime.cli` contains one `__import__("time")` use for a standard-library time call; it is not a plugin/module loader.

Dynamic loading exists elsewhere and remains outside this extraction:

- `runtime/catalog.py:66` — `importlib.import_module()` for catalog-selected modules.
- `runtime/bindings.py:111-112` — `spec_from_file_location()` / `module_from_spec()` for generated binding checks.
- `runtime/contracttests.py:71-73` — emits generated test code using a file-based import loader.

Do not move these loader boundaries into the Graph package.

## 7. Required facade behavior for the first extraction slice

The next slice is a mechanical package-facade bootstrap only:

1. Replace the single `runtime/graph.py` module with a `runtime/graph/` package; do not leave a competing `runtime/graph.py` beside it.
2. Preserve all 18 `runtime.graph.__all__` exports and their exact order.
3. Preserve `runtime.graph.RESOLUTION_RELATIONS` for the existing `runtime.graph_store` internal import.
4. Preserve `GraphNode`, `GraphRuntime` and `ExecutionPlan` qualified class module names as `runtime.graph` for introspection/pickling compatibility.
5. Preserve the full legacy `runtime.graph` attribute surface through a facade fallback while internal modules are extracted incrementally.
6. Do not alter node IDs, graph resolution order, plan hashes, catalog bytes, Registry bytes, CAS semantics or runtime lifecycle.
7. Keep `runtime.graph_store`, `runtime.application_registry`, `runtime.graph_supervisor`, `runtime.cas`, `runtime.supervisor` and `runtime.cli` paths unchanged.
8. Preserve private in-repository imports listed in section 4 or migrate them explicitly in the same change.
9. Keep OS Supervisor and GraphApplicationSupervisor distinct; Registry/GraphSupervisor remain opt-in.
10. No filesystem-backed tests on the daily host; only the approved pure import/contract/golden selection is permitted here.

## 8. Acceptance result and boundary

Exact pure command:

```bash
python3 -m pytest -q -p no:cacheprovider --disable-warnings \
  tests/test_graph_importer_compatibility.py \
  tests/test_entrypoint_import_contract.py \
  tests/test_graph_public_api_golden.py \
  tests/test_graph_catalog_contract.py \
  tests/test_graph_provider_contract.py \
  tests/test_graph_artifact_contract.py
```

Result: **23 passed in 1.78s**. `py_compile` and `git diff --check` passed. No filesystem/GC/flock/registry persistence tests, no VM, no `tests/l5/`, no kernel or hardware test ran as part of this review.

F4 remains explicitly deferred: legacy `CASStore.get_blob()` follows symlinks and is not the security-sensitive bounded API. F5 remains explicitly deferred: manifest v0 and conservative GC retention are unchanged; no destructive GC semantics are introduced by package extraction.

**Decision:** importer/public compatibility review ACCEPTED for starting the first mechanical package-facade extraction slice only. This is not approval for broad semantic refactoring or hardware-facing work. No module has yet moved in this review. No commit or push.
