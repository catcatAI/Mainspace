# B2.2 — Namespace Ownership and Scoped Object Index

**Status:** Implemented in working tree; not committed.  
**Scope:** In-memory ownership metadata and namespace lookup/grant checks.

## Changes

- Mainspace job context now carries optional trusted tenant_id and persona_id.
- Existing create_job(job_id) calls remain valid and repeated metadata-free create_job calls preserve existing identity.
- Job tenant/persona metadata cannot be changed after job creation.
- MsObject has an immutable owner_id property assigned at creation.
- Namespace ownership keys:
  - PER_JOB -> job_id
  - PER_TENANT -> trusted tenant_id
  - PERSONA_PRIVATE -> trusted persona_id
  - GLOBAL_RO -> global
- Name index now uses (namespace, owner_id, name).
- Same-scope duplicate names raise ValueError rather than silently overwriting.
- PER_JOB creation requires an existing owner job.
- PER_TENANT and PERSONA_PRIVATE fail closed if owner metadata is absent.
- Explicit tenant/persona values cannot contradict trusted job metadata.
- find_object requires scope for private namespaces and returns no result when scope is missing.
- grant_handle verifies the caller job's namespace access.
- GLOBAL_RO grants require RIGHT_READ and reject mutating rights.
- FsService, MemService and ObjectService now pass their trusted job_id when creating PER_JOB objects.

## Regression tests

- PER_JOB duplicate names in separate jobs remain independently indexed.
- Same-scope duplicate names are rejected.
- Cross-job PER_JOB handle grant is rejected.
- PER_JOB creation without owner job is rejected.
- Same-tenant access is allowed; cross-tenant access is denied.
- Missing tenant metadata is rejected.
- Persona-private cross-persona access and missing persona are rejected.
- GLOBAL_RO read grants work; write grants fail.
- owner_id cannot be reassigned; job identity metadata cannot be changed or spoofed.

## Validation

Focused Mainspace / Handle / Wire Gate / metrics / benchmark / L5 Translator suite: **54 passed**.  
git diff --check: passed.

## Remaining boundaries

- Mainspace still deletes an object when one handle closes; object reference accounting is B2.3.
- destroy_job still needs cross-job reference-aware revocation and name-index cleanup.
- ObjectService still grants overly broad rights for non-GLOBAL_RO objects; least-privilege Gate metadata is B2.7.
- Policy enforcement and Gate operation leases are not yet implemented.
- Mainspace and HandleTable are not yet thread-safe.


## B2.2 hardening — exact rights mask

A final audit found that GLOBAL_RO previously rejected known mutating rights but could still admit an unknown rights bit. Mainspace now rejects zero/unknown rights for all grants and requires GLOBAL_RO grants to be exactly RIGHT_READ. The regression includes an unknown high bit.
