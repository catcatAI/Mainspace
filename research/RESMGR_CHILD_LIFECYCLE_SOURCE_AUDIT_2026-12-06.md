# W1.13-B3.4-A0 — ResMgr Child Lifecycle and Orchestration Source Audit

**Date:** 2026-12-06  
**Status:** ACCEPTED — static source/callsite audit only  
**Parent:** W1.13-B3.4  
**Scope:** MigrationScheduler, QuarantineZone, Scrubber, KeyRotationManager and their ResMgr orchestration paths. No runtime tests were run for this audit.

## 1. Ownership and lock baseline

`ResMgr` owns the sole in-process `threading.RLock` (`runtime/resmgr.py`, constructor). Public child mutation entrypoints generally use `_resmgr_locked` or explicit `with self._lock` sections. The public child properties (`migration_scheduler`, `quarantine`, `scrubber`, `key_rotation`) return `_ReadOnlyChildView` wrappers with allowlisted observation methods and detached copies.

The facade boundary is incomplete internally: ResMgr orchestration reaches into child-private mutable maps and records despite the public read-only views. This is not a second-lock issue; it is an ownership/API encapsulation issue inside the composition root.

## 2. Direct ResMgr → child private-state access

| Child | Direct access | Purpose | Required replacement |
|---|---|---|---|
| MigrationScheduler | `.jobs`, including membership and `.get()` | `run_migration()` checks existence/terminal state between bounded ticks | child `status(job_id)` snapshot or explicit `contains_job` + immutable status |
| QuarantineZone | `.capacity_bytes`; `get()` currently returns live mutable `QuarantinedItem` | `quarantine_status()` and pre-restore object-ID collision check | immutable/detached item observation and capacity snapshot |
| Scrubber | `._order`, `.blobs`, mutable `ScrubBlob` fields | `ResMgr.scrub_all()` determines whether non-quarantined blobs still need a first scrub | child-owned `has_pending_initial_scrub()` query |
| KeyRotationManager | `.jobs`, live `RotationJob` and nested `objects` | terminal-state synchronization to caller-owned legacy `KeyedObject` objects; run loop state checks | detached terminal result snapshot plus status snapshot |

Other direct state access inside each manager is internal to that manager and remains valid. `tests/` also contains white-box mutations of child internals to inject corruption/failure; those are test fixtures, not supported production callsites. They must be reclassified individually before privatization or module movement.

## 3. Lifecycle and callback boundaries

### Migration

`MigrationScheduler.tick(defer_callbacks=True)` queues generation/token-tagged actions. ResMgr releases its RLock before `execute_callback()` and reacquires it for `finalize_callback()`. Callback execution receives a deep-copied job snapshot; finalization revalidates job generation and callback token. `run_migration()` already acquires the parent lock per bounded tick, but reads mutable `jobs` directly. Preserve this prepare/execute/finalize split and generation fencing.

### Quarantine

QuarantineZone owns mutable `QuarantinedItem` records and active-byte calculation. ResMgr performs U→R and R→U transfers while holding the parent lock. `get()` exposes a live mutable item to internal callers; current public `quarantine` read-only view deep-copies the result, but the method itself does not express that contract. Restore collision must be checked before the child state transitions to restored. Expiry/early-delete change child retention state but do not perform physical device deletion.

### Scrub

Scrubber owns blob bytes, expected hashes, replicas, order/cursor, per-blob generation counters, in-flight markers and statistics. `tick(coordination_lock=ResMgr._lock)` intentionally releases the parent lock around extension callbacks, then revalidates blob generation before publishing results. `scrub_all()` currently bypasses that ownership abstraction by inspecting `_order` and `blobs` directly. Preserve staged immutable `RepairProposal` and generation validation.

### Key rotation

KeyRotationManager owns detached copies of caller-provided `KeyedObject` objects. ResMgr retains caller references only as terminal compatibility write-back targets. The write-back reads a live `RotationJob` and nested object list from `.jobs`; the run loop also reads `.jobs` directly. `tick()` currently executes `on_commit`/`on_rollback` callbacks synchronously inside the parent lock. These callbacks are currently ResMgr-owned internal event-recording lambdas, not user extension callbacks; do not move them outside the lock without a separate revalidation protocol. The compatibility write-back must copy only terminal state from a detached child snapshot.

## 4. Public/test consumer findings

- ResMgr public child properties expose allowlisted detached observations; this is the supported observation surface.
- `runtime/resmgr.py` is the only production module found directly reaching into these four children from the composition root.
- `tests/test_resmgr_finalizer_failure_matrix.py` intentionally mutates MigrationScheduler jobs for stale-generation/finalizer failure injection.
- `tests/test_scrub.py` and `tests/test_scrub_two_phase.py` intentionally mutate ScrubBlob data to simulate corruption.
- `tests/test_keyrotation.py` uses direct manager jobs as white-box assertions; standalone `KeyRotationManager` is itself directly tested.
- The general `runtime/memory.py` `.jobs` occurrences belong to a separate MemoryManager and are not part of this audit's child set.

## 5. Risks and decisions

1. Do not introduce locks in child managers; ResMgr remains the only synchronization owner.
2. Do not move child modules in B3.4-A1. First add explicit detached observation APIs and remove production facade reads of mutable child maps/collections.
3. Keep mutation APIs private to ResMgr orchestration where transitions span multiple domains (e.g. CapacityLedger U↔Quarantine R).
4. Do not change callback execution timing or migration/scrub generation protocols in the observation-only sub-slice.
5. Key rotation callback timing is a known lock-held internal callback; it is not currently an external callback but remains a lifecycle boundary to revisit after observation encapsulation.
6. Quarantine transfer is not yet an AccountingPort TRANSFER command; this is a later explicitly reviewed atomic U↔R transition.
7. No durability, process isolation, physical deletion, filesystem integration or hardware guarantees are inferred from this audit.

**B3.4-A0 ACCEPTED (static audit only).**

## 6. Next

**NEXT: B3.4-A1 — Detached child observations and ResMgr facade encapsulation.** Add child-owned immutable/detached queries for Migration state, Quarantine item/capacity, Scrub pending state, and KeyRotation terminal results; replace direct mutable child map/list access in production `ResMgr`. Keep the single parent RLock and callback timing unchanged.
