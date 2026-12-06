# W1.13-B3.6-A3.2 — KeyRotation admission, retention and coordinator

**Date:** 2026-12-06  
**Status:** ACCEPTED — selected pure/in-memory scope  
**Previous:** B3.6-A3.1 compatibility baseline  
**Next:** B3.6-A4.0 Migration extraction boundary audit (static only)

## Implemented

- `KeyRotationManager` now validates admission before publishing a job into either `jobs` or `_order`.
- Default bounded capacities:
  - 16 active jobs;
  - 1,024 retained job records;
  - 256 MiB aggregate active `KeyedObject.data` payload bytes;
  - 65,536 retained object metadata records;
  - 4,096 objects per job.
- All limits are validated positive integers and can be configured through appended optional `ResMgr` constructor arguments. The original four positional constructor parameters remain unchanged.
- Capacity exhaustion raises `KeyRotationCapacityError` at the child-manager API. `ResMgr.rotate_keys()` converts that admission rejection to its existing dictionary-style failure result (`{"ok": False, "reason": ...}`); no job or compatibility-target reference is published.
- Capacity observations are available through `KeyRotationManager.capacity()`, the read-only `ResMgr.key_rotation.capacity()` child view, and `ResMgr.key_rotation_capacity()`.
- Active payload accounting uses `len(KeyedObject.data)` (actual retained bytes), not caller-provided `size`. Retained object count is separately bounded because terminal metadata remains queryable.
- On terminal completion/cancel/failure, immutable detached `KeyedObjectResult` outcomes are snapshotted, manager-owned `data` references are replaced with `b""`, and terminal callbacks are cleared. Status, progress, object count and result projections remain available.
- This is reference release, **not secure erasure or cryptographic zeroization**. `dataclasses.replace()` shares immutable bytes; caller-owned objects may still retain their own reference.
- Terminal job IDs/status are never silently evicted. `acknowledge_terminal()` / `ResMgr.acknowledge_key_rotation()` explicitly releases a terminal record and its detached results. Active jobs and jobs with unsynchronized caller compatibility targets cannot be acknowledged. The caller is responsible for any archival required before acknowledgement; no durable archive is implemented.
- Added `runtime/resmgr_keyrotation.py::ResMgrKeyRotationCoordinator`. It owns detached-copy submission, callbacks, caller terminal write-back and sync orchestration. It owns no lock; ResMgr remains the sole RLock owner. `run_key_rotation()` retains one bounded tick per parent-lock acquisition.
- Kept `runtime.keyrotation` import path, `KeyRotationManager` API, ResMgr wrappers, old `_key_rotation` test compatibility reference and `_key_rotation_compat_targets` compatibility alias.

## Verification

Explicit command (all selected tests are pure/in-memory):

```bash
pytest -q \
  tests/test_resmgr_keyrotation_compatibility.py \
  tests/test_resmgr_child_observation_contract.py \
  tests/test_resmgr_compatibility_contract.py \
  tests/test_resmgr_concurrency.py
```

**33 passed in 0.14s.** Selected `py_compile` and `git diff --check` passed.

Coverage includes active-job admission, aggregate payload-byte backpressure, per-job object limit, retained-job/object-history backpressure, no partial publication, terminal payload release with status/result retention, explicit acknowledgement, caller-data separation, callback lock ownership, coordinator integration and API compatibility.

## Boundaries / not claimed

- `tests/test_keyrotation.py` was not run because the file's tests request pytest `tmp_path`; no broad test selection was used.
- No filesystem-backed, L5, kernel, namespace, mount, Landlock, seccomp, VM/Guest, device or hardware tests were run.
- In-memory history and acknowledgement are not durable archival, crash recovery, secure deletion or cross-process coordination.
- No commit or push.
