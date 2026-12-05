# W1.13-B1 — Graph Package Extraction Acceptance

**Date:** 2026-12-06  
**Decision:** ACCEPTED — Graph package decomposition and compatibility gates complete within the recorded scope

## 1. Final package layout

```text
runtime/graph/
  __init__.py
  model.py
  application_graph.py
  resolver.py
  plan.py
  runtime.py
  catalog.py
  registry.py
  application_supervisor.py
```

Legacy compatibility facades remain:

- `runtime.graph` — stable 18-item public export list and private-attribute fallback.
- `runtime.graph_store` — `CASGraphCatalog` plus existing private catalog helpers.
- `runtime.application_registry` — `ApplicationRegistry`, `ApplicationRegistryError`, `_serialize_snapshot`.
- `runtime.graph_supervisor` — `GraphApplicationSupervisor`, `InstanceState` and errors.
- `runtime.supervisor` and `runtime.cli` — unchanged OS runtime entrypoints.

There is no `runtime/graph.py` module and no `_legacy_impl.py` aggregator. The production importer manifest includes both absolute and relative imports. Public class module names remain compatible through the legacy facades.

## 2. B1 gates and scoped evidence

- Static importer/public compatibility review: 233 Python files parsed, zero AST parse errors; exact importers, exports, private consumers and entrypoints frozen; 23 pure tests passed.
- F2 publication-to-Registry lease handoff: ten exact real-CAS/GC/process/Registry tests passed in its separately approved disposable VM; eleven pure fake-store/golden tests passed. Acceptance excludes durable W1.11-G2/W2.16 guarantees.
- F3 bounded reader: 49 pure contract tests passed; six designated filesystem tests passed in their separately approved disposable VM.
- F3-C6 raw/chunk blob symlink/FIFO follow-up: four exact tests passed in a separately approved RAM-only disposable VM.
- F6 persisted catalog `/1`: one valid golden root/two-shard case and nine malformed persisted root/shard cases passed in a separately approved RAM-only disposable VM.
- Graph package extraction EXTRACT-01A–01G, EXTRACT-02 Catalog, EXTRACT-03 Registry and EXTRACT-04 Application Supervisor each passed their selected pure/in-memory compatibility regressions. Final combined selected Graph/Registry/Supervisor regression: **61 passed in 3.76s**.

All filesystem/VM batches have separate execution records and separate user authorizations. Their scopes do not combine into a claim of general filesystem security, durable crash consistency, L5 isolation, kernel isolation or hardware safety.

## 3. Explicit deferred dispositions

- F4: legacy `CASStore.get_blob()` remains a compatibility raw-read API and follows symlinks; security-sensitive bounded reads use the separately validated bounded path. Do not treat legacy raw reads as hardened.
- F5: chunk-manifest v0 and conservative GC retention remain explicit dispositions; no destructive GC reachability change was introduced by extraction.
- F7 remains software-only; F8 remains opt-in; F9 further package split is not authorized by B1 acceptance.
- W1.11-G2 durable lease/WAL/fsync/storage-side fencing/crash recovery remains a W2.16 gate.

## 4. Decision and next batch

**W1.13-B1 ACCEPTED** for the Graph-native package decomposition, old import facades, public/private compatibility contracts and the scoped test evidence above. This does not accept the deferred risks listed above or authorize hardware work.

**NEXT = W1.13-B2-A0-MAINSPACE-GATE-OWNERSHIP-AUDIT.** Before moving Mainspace/Gate modules, rerun the importer/call/data/lifecycle/resource/security ownership audit for Mainspace, HandleTable, ObjectStore, Job, Policy, Sticky and service callbacks. Preserve Gate IDs, method IDs, rights bits, MsError codes, ownership tokens, per-handle reference detach, draining tombstones, policy fail-closed behavior and MemService accounting. No B2 file movement until that audit and its compatibility tests are accepted.

No commit or push.
