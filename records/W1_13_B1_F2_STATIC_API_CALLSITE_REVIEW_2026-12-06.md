# W1.13-B1-F2 — Static API and Publication-Handle Call-Site Review

**Date:** 2026-12-06  
**Status:** STATIC REVIEW COMPLETE WITH FOLLOW-UP INTEGRATION GATES OPEN  
**Scope:** `CASGraphCatalog.publish()` publication-lease ownership, `ApplicationRegistry.register_version()` handoff ordering, Python call sites and compatibility surface. No filesystem, flock, GC, subprocess, VM, L5 or hardware test was executed.

## 1. API compatibility findings

- `CASGraphCatalog.publish(graph, store)` retains its existing return type (`CASGraphCatalog`) and catalog hash / graph catalog `/1` serialization. The returned handle now owns a temporary publication lease and adds `close()`, `publication_lease_active`, and context-manager methods.
- `CASGraphCatalog.open(store, catalog_hash)` remains a read-only, unleased open. It does not promise retention; callers requiring runtime lifetime protection must use the existing GraphRuntime lease path.
- `ApplicationRegistry.register_version(application_id, version, catalog_hash, root_node_id)` retains its argument shape and definition schema. The compatibility `register()` wrapper remains unchanged.
- Graph catalog `/1`, Registry `/1` read migration, Registry `/2` write format, node identity and ExecutionPlan hash formats are unchanged by the lease protocol. Golden fixtures remain the normative compatibility gate.

## 2. Ownership and lock-order review

- Publication path: shared CAS write transaction → write shards/root → acquire root lease while the shared GC barrier is still held → return publication-owned handle.
- Registry path: acquire independent root lease → resolve catalog/plan → Registry lock → pin new Registry snapshot and replace pointer → release temporary Registry lease.
- The nested publication acquisition takes another shared `.gc.lock` coordination lock while the write transaction already holds a shared lock. Shared/shared acquisition is compatible; no shared-to-exclusive upgrade is introduced in this code path. Real `flock` interaction and bounded completion remain integration-only claims and are not accepted by static review.
- `_resolve_definition()` uses `CASGraphCatalog.open()` (unleased) only while the Registry temporary lease is already active. The temporary lease context releases on resolve, validation, Registry mutation or pointer publication exceptions.
- `_publish()` retains its existing compensation: if pointer write fails, unpin the newly pinned Registry snapshot before propagating the exception. The publisher-owned lease is independent and remains owned by the caller until explicitly closed.

## 3. Call-site audit

- Production Python call sites found by repository-wide search: `ApplicationRegistry._resolve_definition()` and `ApplicationRegistry.resolve()` use `CASGraphCatalog.open()`; no other production `publish()` caller was found in Python source.
- `tests/test_graph_store.py`: helper `_publish_and_open()` explicitly closes the publisher handle after creating an unleased read-only view. Direct publication tests now explicitly close handles after assertions or after another owner (persistent pin / GraphRuntime) has taken over. Existing GC/runtime lease tests preserve their explicit handoff order.
- `tests/test_application_registry.py`: helper-produced catalog handles are explicitly closed after Registry registration; concurrency and versioned registration tests close both publishers after the two independent Registry handoffs; supervisor/runtime tests close the publisher handle after Registry ownership is established.
- `tests/test_graph_catalog_lease_contract.py`: fake-store tests assert publication lease acquisition under the write barrier, idempotent close, context-manager release, Registry acquisition-before-resolve, temporary lease lifetime, failure release and independent publisher ownership.

## 4. Remaining issues / acceptance boundary

- The repository's current real CAS/filesystem test modules have not been run on the daily host. Syntax compilation and diff checks are not substitutes for their runtime behavior.
- Static inspection cannot establish that actual `flock` descriptors interact correctly across threads/processes, that GC excludes every leased root/shard, that process exit releases leases under the target environment, or that pointer failure compensation behaves correctly under real I/O failures.
- F2-C1..C12 are now accepted within the scoped disposable-VM test boundary; see records/W1_13_B1_F2_DISPOSABLE_VM_EXECUTION_2026-12-06.md. Durable authority remains W1.11-G2/W2.16.
- No module extraction, commit or push was performed.

## 5. Next action

The pure fake-store lease contract and pure golden compatibility fixtures were rerun on 2026-12-06: 11 passed in 0.06s. The dedicated F2 disposable guest batch then passed all 10 exact integration node IDs in 0.47s; the approved execution record is records/W1_13_B1_F2_DISPOSABLE_VM_EXECUTION_2026-12-06.md. The F2 review is closed within this scope; no module extraction is implied.
