# W1.13-B1-EXTRACT-02 — CAS Graph Catalog Extraction

**Date:** 2026-12-06  
**Decision:** ACCEPTED — catalog implementation moved byte-identically; legacy facade preserved

## 1. Exact extraction

- Moved the existing `runtime/graph_store.py` implementation to `runtime/graph/catalog.py`.
- The implementation file is byte-identical to the pre-move tracked source: SHA-256 `0d74451513f05c383d777d7d8407fcaaf8bfc57db9f5786ac009af33c5bdc944`.
- Replaced `runtime/graph_store.py` with a compatibility facade importing `CASGraphCatalog` and all private helper names used by in-repository consumers; `__all__` remains `['CASGraphCatalog']`.
- When imported through the legacy facade, `CASGraphCatalog.__module__` remains `runtime.graph_store` for qualified-name/pickle compatibility. When imported directly from the new submodule without the facade, its natural module path is `runtime.graph.catalog`.
- The new production importer inventory records `runtime/graph/catalog.py` as a consumer of `runtime.graph`, `runtime.cas` and `runtime.graph_codec`; `runtime/application_registry.py` continues to import the legacy `runtime.graph_store` facade until its own extraction.
- All legacy private helper imports remain available: `_canonical_bytes`, `_shard_key`, `_valid_node_id`, `_validate_catalog_root`, `_validate_shard`, `_node_to_dict`, `_node_from_dict`, `_edge_to_dict`.

## 2. Exact acceptance

The selected 23 pure importer/public compatibility/catalog/provider/artifact tests plus 21 explicitly selected in-memory GraphRuntime nodes passed.

**Result: 44 passed in 2.07s.** `py_compile` and `git diff --check` passed. Tests include CAS catalog root/shard validators in memory, golden serialized catalog/plan vectors, class identity/module path, legacy private helper imports and type-hint evaluation. No filesystem-backed test was included.

No F2/F3/F6 filesystem integration test was rerun in this extraction slice. No VM, `tests/l5/`, namespace/mount/Landlock/seccomp, kernel or hardware test was run.

## 3. Behavior boundary

- CAS catalog root `/1` format, shard bytes, node/edge serialization, validation, lazy shard loading, publication lease, `close()`, `open()`, `resolve()` and GraphMetadataProvider behavior are unchanged.
- No CAS write transaction, lease, GC, Registry snapshot, node identity or plan hash behavior changed.
- The old `runtime.graph_store` module path and its public/private import consumers remain available.
- No commit or push.

## 4. Next boundary

Next is `W1.13-B1-EXTRACT-03-REGISTRY`: move `runtime/application_registry.py` implementation into `runtime/graph/registry.py`, preserve `runtime.application_registry` as a compatibility facade, retain `_serialize_snapshot` for existing golden tests, and move its internal catalog import to `runtime.graph.catalog`. Preserve Registry snapshot bytes, pointer replacement, temporary root leases, pins and F2 behavior.
