# W1.13-B1-F2 — Catalog Publication Ownership Audit

**Status:** STATIC LIFECYCLE AUDIT COMPLETE; IMPLEMENTATION NOT STARTED  
**Date:** 2026-12-05  
**Source:** `runtime/graph_store.py`, `runtime/cas.py`, `runtime/application_registry.py`  
**Scope:** CAS graph catalog publication → ApplicationRegistry durable retention handoff → CAS GC. No filesystem or process test was run.

## 1. Observed lifecycle

### Current publication path

1. `CASGraphCatalog.publish()` enters `CASStore.write_transaction()`, which holds a shared flock on `.gc.lock`.
2. It writes immutable shard blobs with `CASStore.put_blob()`, writes the catalog root blob, then returns a catalog object.
3. The shared write transaction ends. The catalog root is not added to the persistent `roots.json` root set and no active root lease is retained by the returned object.
4. A later `ApplicationRegistry.register_version()` calls `_resolve_definition()` before taking the Registry lock. It opens the catalog, resolves the root plan, then takes the Registry lock and publishes a new immutable registry snapshot.
5. Registry publication pins the new registry snapshot, atomically replaces the pointer, then unpins the old snapshot.
6. CAS GC uses the persistent roots plus active flock leases as its initial reachability set. It recursively follows registry snapshots to catalog roots and graph shards.

### Race window

Between step 3 and the moment step 5 has pinned a Registry snapshot that references the catalog, the catalog root and shards may be unreachable to GC. A concurrent GC can delete them. Registration then fails when it attempts to open/resolve the missing catalog.

This is primarily a publication-to-retention availability race. It must fail closed; it must never silently register a partial catalog or claim that publication is durable.

## 2. Lock and ownership facts

- CAS writers hold shared `.gc.lock`; GC and root pin/unpin operations hold exclusive `.gc.lock`.
- `acquire_root_lease()` verifies the root while holding a shared coordination lock, then obtains a shared flock on `leases/<digest>.lock`.
- GC checks those lease files under the exclusive coordination lock. A blocked exclusive lease flock marks the digest active and retains it.
- Registry publication order is Registry lock → CAS exclusive coordination lock. No reverse order was observed in the audited path.
- A root lease is process-lifetime authority only; kernel process exit releases the flock. It is not a durable pin, fencing token or crash-recovery journal.

## 3. Required ownership protocol

The proposed fix is a two-stage lease handoff:

### Stage A — publication-owned lease

- `CASGraphCatalog.publish()` writes root and shards under the existing shared write transaction.
- Before that transaction exits, it acquires a root lease on the newly written catalog root.
- The returned catalog object owns this publication lease and exposes explicit `close()`, `__enter__()`, and `__exit__()`.
- The caller must keep the returned catalog object alive until the next owner has acquired its own retention mechanism.
- If the publishing process exits or the object is closed before handoff, the lease is released; if no durable root references it, GC may collect the catalog. This is expected and must be documented.

### Stage B — Registry-owned handoff

- `ApplicationRegistry.register_version()` acquires its own temporary root lease before opening/resolving the catalog.
- It holds that lease through immutable registry snapshot creation, CAS persistent pin, and pointer replacement.
- Only after the new registry snapshot is pinned and the pointer publication succeeds may the temporary lease be released.
- The caller can then close the publication catalog lease. The Registry snapshot's recursive GC reachability now retains the catalog root and its shards.
- If the catalog is already missing or corrupt, registration fails closed before publishing any Registry version.
- If pointer publication fails, the Registry's new snapshot pin is compensated as today; the caller's publication lease remains held until caller closes it.

This design avoids persistent extra root pins and therefore avoids an unbounded orphan-pin leak after crashes. It also makes the temporary ownership transfer explicit.

## 4. API and compatibility constraints

- Keep the existing `catalog_hash` field and `ApplicationRegistry.register_version(application_id, version, catalog_hash, root_node_id)` call shape.
- Keep `CASGraphCatalog.open()` read-only. Opening an arbitrary unpinned hash does not itself promise retention; GraphRuntime must still acquire a runtime lease.
- `CASGraphCatalog.publish()` continues returning `CASGraphCatalog`, but the returned object temporarily owns a publication lease.
- `close()` must be idempotent. Context-manager exit releases only the publication lease, not a GraphRuntime lease acquired independently.
- Registry temporary lease acquisition must happen before catalog open/resolve, not after.
- The lock order must remain CAS shared write transaction → lease file shared flock during publication; Registry lock → CAS root/pointer publication as currently defined. Never attempt to upgrade a held shared `.gc.lock` to exclusive.
- Do not change catalog /1 bytes, graph hashes, registry /1-/2 bytes or GraphNode/ExecutionPlan identity.

## 5. Required integration tests

All tests below create CAS files, lock files, or perform GC and therefore must run only on a separately approved disposable isolated target:

1. **Publication lease blocks GC:** publish catalog, retain returned object, run GC from a competing process; root and every reached shard remain.
2. **Registry handoff:** register a version while a publication lease is held; after Registry pointer publication, close publication object and run GC; catalog remains reachable through Registry snapshot.
3. **Registration temporary lease:** pause after Registry begins catalog resolution; run competing GC; catalog remains until pointer publication finishes.
4. **Abandoned publication:** close publication object without Registry registration; GC can reclaim root and shards.
5. **Process exit:** publish without registering, terminate publisher process; successor GC can reclaim unpinned root.
6. **Missing/corrupt catalog:** registration fails closed and publishes no Registry version.
7. **Failure during pointer publication:** Registry compensation removes the new Registry root pin while caller's publication lease remains valid until explicit close.
8. **Repeated register/retry:** exact same application/version registration remains idempotent; temporary leases are released on success and failure.
9. **Lock-order/reconnect:** no deadlock between publication, registration, lease acquisition and GC under bounded timeouts.

## 6. Acceptance criteria

F2 cannot be marked ACCEPTED until:

- publication lease is acquired before the publish write transaction releases its shared GC barrier;
- Registry temporary lease spans resolve → snapshot pin → pointer replacement;
- release is idempotent and process exit releases the lease;
- the complete integration matrix above passes on a separately approved disposable target;
- existing Registry /1 migration and /2 serialization golden fixtures remain unchanged;
- `git diff --check` and selected pure contract tests pass.

**Current decision:** F2 is a required fix before B1 extraction. Static audit and protocol design are complete; implementation and isolated integration acceptance remain open.

No source files were moved. No filesystem test, VM, L5, kernel, or hardware operation was run.
