# W1.13-B1-EXTRACT-03 — ApplicationRegistry Extraction

**Date:** 2026-12-06  
**Decision:** ACCEPTED — Registry implementation moved behind legacy facade; Registry behavior unchanged

## 1. Exact extraction

- Moved the existing `runtime/application_registry.py` implementation to `runtime/graph/registry.py`.
- Original source SHA-256 before the move: `c8f28a4a651ebb27d4a0fb10752fbc149c1979e3ba50e043397d3447ed94a256`.
- Changed only the implementation's internal catalog import from `runtime.graph_store` to `.catalog`; this avoids routing internal package code back through the legacy facade.
- Replaced `runtime/application_registry.py` with a compatibility facade exporting `ApplicationRegistry`, `ApplicationRegistryError` and the private `_serialize_snapshot` helper.
- The facade retains `__all__ == ['ApplicationRegistry', 'ApplicationRegistryError']`, rebinds both class `__module__` values to `runtime.application_registry`, and falls back to the implementation for legacy private attributes.
- Existing tests and consumers keep importing `runtime.application_registry`; `ApplicationRegistry` and `ApplicationRegistryError` are the same class objects as in `runtime.graph.registry`.
- Production import inventory now records `runtime/graph/registry.py` as the internal consumer of `runtime.graph.catalog`, `runtime.graph`, `runtime.cas` and `runtime.graph_codec`. `runtime.graph_store` and `runtime.application_registry` are no longer production import dependencies; both remain compatibility facades.

## 2. Exact acceptance

The selected 23 pure importer/public compatibility/catalog/provider/artifact tests plus 21 explicitly selected in-memory GraphRuntime tests passed.

**Result: 44 passed in 3.44s.** `py_compile` and `git diff --check` passed. Tests include `_serialize_snapshot` golden compatibility, old/new class identity, legacy qualified class path, private imports, complete relative/absolute production importer inventory, graph/catalog golden vectors, deferred expansion, plan hashes and GraphRuntime behavior.

No F2 Registry/CAS filesystem integration test was rerun in this extraction slice. No filesystem-backed tests, VM, `tests/l5/`, namespace/mount/Landlock/seccomp, kernel or hardware test was run.

## 3. Behavior boundary

- Registry `/1` and `/2` snapshot serialization, pointer read/replace, immutable version payload, temporary root lease acquisition/release, catalog resolution, snapshot pin ownership, activation/rollback/removal and error handling are unchanged.
- The F2 publication-to-Registry lease handoff implementation is moved without changing its control flow.
- No CAS root bytes, graph catalog `/1` bytes, Registry snapshot bytes, plan hashes, lease/GC semantics or OS Supervisor behavior changed.
- `ApplicationRegistry` remains opt-in and has no production boot/CLI importer.
- No commit or push.

## 4. Next boundary

Next is `W1.13-B1-EXTRACT-04-APPLICATION-SUPERVISOR`: move `runtime/graph_supervisor.py` implementation into `runtime/graph/application_supervisor.py`, preserve the old module as a compatibility facade, and keep `GraphApplicationSupervisor` distinct from the OS `runtime.supervisor.Supervisor`. Preserve all existing public/private imports and in-process lifecycle semantics.
