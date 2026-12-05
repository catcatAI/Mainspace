> Supplementary implementation note. The consolidated/authoritative B2.7 record is `B2_7_SERVICE_FINALIZERS_ACCOUNTING_2026-12-05.md`; consult that record for the final ResMgr idempotent-release contract and latest B2.7 validation.

# B2.7 — Service Finalizers and MemService Resource Accounting

**Status:** First implementation complete in working tree; not committed.  
**Scope:** In-process bytearray slots and ResMgr's software accounting ledger only.

## Changes

- Mainspace supports per-ObjectType finalizer registration.
- Finalization is claimed once; callback runs before object/index removal.
- A finalizer exception or explicit false result preserves the object and index, records finalization_errors and blocks new grants.
- retry_finalize_object() permits explicit retry after the underlying release problem is corrected.
- discard_unreferenced_object() safely cleans an unpublished object after allocation/grant failure.
- MemService registers a SHM finalizer; FREE now closes the handle and defers slot release until the final object reference is gone.
- MemService allocation is transactional across object creation, optional system accounting, bytearray allocation and handle grant.
- Any failure before publication rolls back the unpublished object and resource accounting.
- MemService supports an optional MemoryAccountingPort.
- ResMgrMemoryAccountingPort uses ResMgr.place(..., regenerable=True) to account the software shared-memory allocation in the X/regenerable ledger and ResMgr.reclaim() to release it.
- Supervisor and restored CLI service wiring inject the ResMgr adapter.
- Standalone MemService without an accounting port retains its local max_total limit and does not claim system-wide accounting.

## Tests

- Shared object with two handles keeps its slot after first FREE; final handle release removes slot and ResMgr accounting.
- ResMgr regenerable bytes track allocation and release; conservation remains true.
- Accounting refusal and accounting provider exception leave no object/slot.
- Handle-grant policy denial rolls back slot and ResMgr placement.
- Finalizer exception preserves object and slot, blocks re-grant, then succeeds on explicit retry.
- Successful finalizer is not called again after object removal.
- Focused Mainspace / Handle / Policy / Mem / Gate suite: **73 passed**.

## Remaining limitations

- The accounting adapter models bytearray allocations as regenerable X, not as a physical memory commitment or kernel memory limit.
- No cgroup/RSS enforcement, physical shared memory, DMA or device memory is involved.
- MemoryAccountingPort.allocate must be atomic on failure; the ResMgr adapter is synchronous/in-process.
- MemService and Mainspace remain unsynchronized under concurrent WireHost calls; B2.8.
- Finalizer retries are explicit; no background finalizer worker or persistent recovery journal exists.
