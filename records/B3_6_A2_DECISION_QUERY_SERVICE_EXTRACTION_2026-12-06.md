# B3.6-A2 — Decision Query Service Extraction

**Date:** 2026-12-06  
**Status:** ACCEPTED — one low-coupling query domain extracted.  
**Master plan:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md` → W1.13-B3.6-A2.

## Implemented

- Added `runtime/resmgr_diagnostics.py` with `DecisionQueryService` owning the read-only `why()` aggregation and `explain_decision()` lookup logic.
- `ResMgr.why()` and `ResMgr.explain_decision()` remain at their original import path, method names, parameter signatures and result shapes. They are still wrapped by `_resmgr_locked`; the service does not create or acquire a lock.
- Preserved `read_decisions()` filter arguments, `records[-limit:]` slicing semantics, aggregation keys, ordering and unknown-record reason.
- Preserved legacy missing-path behavior by passing the path through to `read_decisions()` rather than inventing a new no-path result.
- Added injectable reader support for pure tests; no file writes or reads are needed to validate aggregation and wrapper behavior.

## Validation

- Pure diagnostics service + compatibility + migration concurrency tests: **19 passed in 0.10s**.
- Selected `py_compile` and `git diff --check` passed.

## Test-boundary deviation

A preceding combined command accidentally included `tests/test_diag_query.py`; its eight tests use pytest `tmp_path` and create/read temporary `decisions.jsonl` files. The combined command reported 27 passed, of which 8 were those filesystem-backed tests. This was outside the authorized pure/in-memory scope and is recorded in `records/TEST_BOUNDARY_DEVIATION_2026-12-06_B3_6_A2.md`. The intended pure-only rerun excluded that file and passed 19 tests. No L5/kernel/namespace/mount/Landlock/seccomp/VM/Guest/hardware tests were run. No evidence indicates user-data or hardware modification.

## Extraction boundary

- This is a single query-service extraction, not a ResMgr composition-root split.
- `ResMgr` remains the compatibility facade and sole lock owner.
- No JSONL adapter/schema, child manager, operation lifecycle authority or durable storage implementation was moved.
- No commit/push.
