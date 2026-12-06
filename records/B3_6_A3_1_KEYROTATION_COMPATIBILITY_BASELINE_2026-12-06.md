# B3.6-A3.1 — KeyRotation Compatibility Baseline

**Date:** 2026-12-06  
**Status:** ACCEPTED — pure/in-memory compatibility fixtures.  
**Master plan:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md` → W1.13-B3.6-A3.1.

## Frozen behavior

- ResMgr clones caller `KeyedObject` records into manager-owned objects; caller list/object mutation cannot change the live rotation job.
- Caller-owned objects are mirrored only after a terminal result. Success mirrors new key/rotated/verified state; verification failure and cancellation mirror rollback state. Compatibility references are removed after terminal sync.
- Duplicate object instance, duplicate object IDs and non-exact KeyedObject type are rejected before job submission.
- KeyRotation status shape, list ordering, pause/resume/cancel and terminal status values are preserved.
- Internal commit callback executes while the existing parent RLock is owned. The child read-only view does not expose the mutable `jobs` dictionary.
- Terminal jobs currently remain in `KeyRotationManager.jobs` and `_order`; this fixture records the existing behavior and does not prune history.

## Validation

Selected pure/in-memory suite: **27 passed** across the new KeyRotation compatibility file, child observation contract, ResMgr compatibility baseline and migration concurrency. Selected `py_compile` and `git diff --check` passed.

No `tests/test_keyrotation.py` filesystem-backed `tmp_path` tests were run. No L5/kernel/namespace/mount/Landlock/seccomp/VM/Guest/hardware tests.

## Next design requirement

Before extracting the KeyRotation coordinator, define bounded admission and retention for active jobs, retained terminal summaries and manager-held `KeyedObject.data` references. Current `jobs`/`_order` retain terminal job payloads indefinitely; active jobs retain caller compatibility references until terminal. No silent pruning is allowed. The next slice must choose explicit limits/backpressure and terminal payload release semantics, then extract the coordinator while preserving the tested API.

No commit/push.
