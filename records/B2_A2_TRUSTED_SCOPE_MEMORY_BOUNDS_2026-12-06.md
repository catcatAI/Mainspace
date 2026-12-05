# W1.13-B2-A2 — Trusted Namespace Ownership and Memory Offset Bounds

**Date:** 2026-12-06  
**Status:** ACCEPTED — pure in-process ownership and MemService bounds  
**Parent:** B2-A0 Mainspace/Gate ownership audit  
**Predecessor:** B2-A1 Supervisor/Mainspace drain-restart ACCEPTED  
**Next:** W1.13-B2-A3.3 trusted peer identity and socket access policy

## 1. Findings closed

- An unbound job could previously supply its own `tenant_id` / `persona_id` to `_ownership_key()`. The object would be published in the selected namespace/name index even though `_job_can_access()` later prevented that unbound job from receiving a handle. This could create orphan namespace entries and name-squatting/DoS against the trusted owner namespace.
- MemService WRITE accepted negative offsets; Python bytearray slice assignment could expand the slot while the service accounting remained unchanged. READ also accepted negative offsets and malformed max-length values.

## 2. Implementation

- `PER_TENANT` now requires an existing job with a non-empty trusted `job_context[job_id].tenant_id`. A caller-supplied tenant value is optional, but if supplied must match exactly; it is never used as a fallback.
- `PERSONA_PRIVATE` now applies the same rule to trusted job persona identity.
- `find_object()` uses the same ownership resolver and therefore returns no caller-selected tenant/persona namespace for unbound jobs.
- MemService READ/WRITE offsets must be non-negative integers and reject bool/non-integer values.
- READ max_len must be a non-negative integer and rejects bool/non-integer values. Existing `0 => 65536` default is preserved.
- WRITE uses subtraction-based bounds (`offset <= len(buf)` and `len(data) <= len(buf)-offset`) and returns `MS_E_NOSPACE` without mutating bytes, slot length or accounting on invalid ranges.
- READ beyond end returns an empty payload.
- Gate IDs, method IDs, rights bits, MsError numeric ABI, service accounting ownership and object finalizer behavior remain unchanged.

## 3. Acceptance

Four exact new pure/in-memory regression nodes passed:

1. unbound job cannot assert PER_TENANT identity;
2. unbound job cannot assert PERSONA_PRIVATE identity;
3. MemService WRITE rejects negative/bool/non-integer/out-of-range offsets without mutation and preserves valid zero-length end write;
4. MemService READ rejects invalid offset/max_len values and preserves zero-length default / beyond-end empty read.

**Result: 4 passed in 0.03s.** The A1 shared pure/fake regression also passed 66 cases in 0.45s. `py_compile` and `git diff --check` passed.

No filesystem, socket, subprocess, VM/Guest, namespace/mount/Landlock/seccomp, `tests/l5/`, device or hardware tests were run for A2.

No commit/push.
