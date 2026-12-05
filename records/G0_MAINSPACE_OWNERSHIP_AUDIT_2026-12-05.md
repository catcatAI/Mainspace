# G0-D — Mainspace Object / Handle / Gate Ownership Audit

**Date:** 2026-12-05  
**Scope:** Static Python source review and pure in-memory reproductions. No runtime service, WireHost, kernel, VM or hardware was started.

## Ownership map

- Mainspace owns global objects/name index, per-job HandleTables, Gate service registry, jobs, Policy reference and StickyCache.
- HandleTable owns generation/index allocation, rights, scope, refcount and handle state.
- FsService / ObjectsService create MsObjects and grant handles through Mainspace.
- MemService separately owns slot bytearrays and a local used-byte counter.
- Gate handlers are closures over Mainspace and service instances.
- WireHost dispatches calls on per-connection threads; shared Mainspace/HandleTable/MemService state has no explicit synchronization contract.

## Reproduced defects

1. **Cross-job object lifetime:** created one PER_JOB object, granted handles to job-a and job-b, then closed job-a's handle. The object was removed from Mainspace.objects while job-b's handle entry remained. job-b can no longer resolve its object.
2. **Namespace key collision:** two PER_JOB objects with the same name in different jobs overwrite the single global (namespace,name) name_index entry. create_object's job_id argument is currently ignored.
3. **Freed handle rights:** after HandleTable.close(), lookup returns a FREED entry and check_rights(handle, RIGHT_READ) still returns True because check_rights only inspects rights bits.

These were reproduced in-memory with no filesystem or device operations.

## Additional source findings

- destroy_job removes objects by handle references but does not clean name_index entries or check references from other jobs.
- HandleTable.acquire/release refcount semantics are not connected to Mainspace.gate dispatch; object finalization can happen without an in-flight operation barrier.
- Mainspace reaches into HandleTable private _entries.
- Mainspace.gate does not call PolicyModule.query; no policy query/trust/deny use was found in Mainspace/Gate service code.
- Gate service methods perform their own rights checks inconsistently; ObjectService grants 0xFFFFFFFF rights.
- MemService allocation is not accounted through ResMgr; it owns a separate max_total/used counter.
- No thread-safety contract protects Mainspace maps, HandleTables or MemService slots while WireHost handlers run concurrently.

## Decision

No module extraction or behavior change in this pass. Mainspace/Handle/Gate form a tightly coupled ownership/security unit. Before B2:
- define job/tenant/global object scope and namespace key;
- define object and handle reference semantics;
- integrate acquire/release and job destruction drain;
- expose public HandleTable generation/state APIs;
- define policy enforcement and default decisions;
- define concurrency owner/locking;
- integrate MemService accounting with system resource accounting;
- preserve Gate ABI IDs, method IDs, rights bits and error codes.

## Validation

Pure in-memory reproduction output confirmed all three issues. Existing tests are not considered proof of the missing cross-job ownership semantics; dedicated regression tests belong with the B2 contract implementation.
