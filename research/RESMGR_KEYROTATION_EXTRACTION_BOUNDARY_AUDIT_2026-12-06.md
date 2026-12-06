# ResMgr KeyRotation Extraction Boundary Audit

**Date:** 2026-12-06  
**Status:** B3.6-A3 ACCEPTED — static audit only; no movement.

## Ownership observed

- `KeyRotationManager` owns mutable `RotationJob` instances, its `jobs` dictionary and `_order` list.
- `ResMgr.rotate_keys()` validates the caller input list, exact `KeyedObject` type, unique object identity and unique `obj_id`; it captures the caller-owned object references, creates detached manager-owned copies with `dataclasses.replace()`, submits the copies and stores the caller references in `_key_rotation_compat_targets[job_id]`.
- `KeyedObject.data` is `bytes`; the dataclass replacement does not duplicate byte payloads, but the manager owns a distinct mutable `KeyedObject` record. Caller changes to the original list/object cannot alter the live job record.
- `KeyRotationManager.terminal_object_results()` returns immutable detached `KeyedObjectResult` tuples only after terminal state. `ResMgr._sync_key_rotation_compat_targets()` mirrors key_id/rotated/rotated_bytes/verified to caller-owned objects and then removes the compatibility references.
- `ResMgr.key_rotation` exposes only `status`, `list_jobs` and `terminal_object_results` through `_ReadOnlyChildView`; it does not expose the mutable jobs dictionary.

## Callback and lock behavior

- ResMgr's `tick_key_rotation()`, `run_key_rotation()` and `cancel_key_rotation()` execute the child tick/cancel and internal callbacks while the single parent ResMgr RLock is held. There is no prepare/execute/finalize unlocked callback handoff analogous to Migration.
- ResMgr registers only internal decision-record callbacks. `KeyRotationManager.tick()` invokes `on_commit`; `_rollback()` invokes `on_rollback` and currently swallows callback exceptions. The typed decision helper normally converts sink failures into receipts, but unexpected callback exceptions can still be swallowed by the manager.
- `run_key_rotation()` advances one tick per parent-lock acquisition, and synchronizes terminal caller objects before returning. `tick_key_rotation()` synchronizes all jobs after a tick. Cancellation synchronizes after the child rollback.
- A collaborator extraction must not create another lock, expose mutable job state, or change callback timing under the parent lock.

## Compatibility consumers

- `runtime/keyrotation.py` is imported directly by tests; preserve `KeyRotationManager`, `KeyedObject`, `RotationState` and `KeyedObjectResult` import paths.
- Tests directly inspect `ResMgr._key_rotation.jobs[job_id]` to verify detached ownership. Preserve this private compatibility alias until tests/consumers are migrated.
- Public ResMgr methods to preserve: `rotate_keys`, `tick_key_rotation`, `run_key_rotation`, `pause_key_rotation`, `resume_key_rotation`, `cancel_key_rotation`, `key_rotation_status`, `list_key_rotations`; preserve their signatures and return shapes.
- Caller-visible terminal write-back is part of current compatibility behavior: success mirrors the new key and verification fields; rollback/failure mirrors the old key and clears rotated/verified state.
- Duplicate instance and duplicate object ID rejection, exact type check, job ordering and terminal status strings are compatibility constraints.

## Retention issue

- `KeyRotationManager.jobs` and `_order` retain terminal jobs indefinitely. There is no export, prune or capacity admission policy. `_key_rotation_compat_targets` releases caller references only after terminal; paused/nonterminal jobs retain them by design.
- Key rotation job history is not part of `OperationLifecycleLedger` and is not bounded by B3.5's operation evidence cap. A future coordinator must define maximum active/retained jobs and backpressure before submission, or explicitly keep an unbounded history with a declared limit; it must not silently drop jobs still needed for status/compatibility.
- A job may retain multiple `KeyedObject.data` byte payload references for its lifetime; input-size and active-job limits need explicit treatment before moving ownership.

## Extraction contract proposal

- Introduce `ResMgrKeyRotationCoordinator` as a lock-free collaborator (it must only be called by ResMgr while the existing parent RLock is held).
- It may own the KeyRotationManager reference and caller-target compatibility map, but ResMgr retains the parent lock and public wrapper methods.
- `submit` validates and clones inputs, reserves job capacity before publishing a job, registers internal callbacks and stores caller targets only after callback registration succeeds.
- `tick`/`run`/`cancel` preserve current callback timing and invoke terminal sync exactly once; use object-ID keyed outcome matching rather than relying only on zip position if ordering ever changes.
- Keep `runtime.keyrotation` as a compatibility module; do not move the manager implementation in the same slice as the ResMgr orchestration coordinator.
- Add pure tests for success/rollback/cancel write-back, caller mutation isolation, duplicate validation, active/terminal job capacity and wrapper lock ownership before extraction.

## A3 acceptance boundary

- Static source, callsite and test-consumer audit completed.
- No code moved or changed by this audit.
- `tests/test_keyrotation.py` includes `tmp_path` cases; do not run the file wholesale under current safety boundary. Select explicit in-memory node IDs only if needed and authorized.
