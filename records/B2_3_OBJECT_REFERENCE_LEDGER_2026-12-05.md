# B2.3 — Object Reference Ledger and Safe Finalization

**Status:** Implemented in working tree; not committed.  
**Scope:** In-memory reference ownership and job-drain foundation.

## Changes

- Mainspace now maintains object_refs: object_id -> set of (job_id, encoded_handle).
- grant_handle registers a reference only after namespace authorization and successful handle creation.
- close_handle detaches only the closing handle's reference, and only after HandleTable reaches FREED.
- An object is finalized only after its final tracked handle reference is detached.
- Finalization removes the exact (namespace, owner_id, name) index entry; it does not scan/delete unrelated entries.
- destroy_job marks the job draining before revocation, preventing new grants.
- Job destruction detaches only that job's references. Shared objects remain alive while another job has a handle.
- If a handle is still in-flight (REVOKING), the job table and object remain; reap_job() finalizes the job after all handles become FREED.

## Regression tests

- Shared PER_TENANT object survives one job's handle close and is finalized after the last handle closes.
- Destroying one job does not remove a shared object held by another job.
- Destroying a job with an acquired handle keeps the object and job tombstone until release + reap_job.

Mainspace / Handle / Wire Gate / metrics / benchmark / L5 Translator focused suite: **57 passed**.  
git diff --check: passed.

## Remaining limitations

- Direct HandleTable.release does not notify Mainspace automatically; caller must invoke reap_job for a draining job. B2.4 Gate operation leases will provide exception-safe release integration.
- No object-specific service finalizer registry yet; MemService slot finalization remains B2.7.
- Mainspace metadata and HandleTable remain unsynchronized; B2.8.
- No bounded drain deadline or wait condition; B2.5.
