# B3.6-A1 — ResMgr Compatibility Baseline Fixtures

**Date:** 2026-12-06  
**Status:** ACCEPTED — scoped API/import/result/lock compatibility baseline.  
**Master plan:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md` → W1.13-B3.6-A1.

## Implemented

- Added `tests/test_resmgr_compatibility_contract.py` freezing the exact public `ResMgr` method-name set, constructor positional prefix, appended optional controls and key method parameter names.
- Confirmed `EIGHT_GIB` remains importable from `runtime.resmgr` and direct child import paths remain available (`runtime.migration`, `runtime.quarantine`, `runtime.update`, `runtime.snapshot`, `runtime.scrub`, `runtime.gc`, `runtime.keyrotation`, `runtime.events`).
- Froze representative `place`, `migrate`, `reserve`, `capacity`, event and read-only child-view result behavior.
- Added pure schema assertions for the legacy decision/event JSONL payload field sets without opening or writing files.
- Updated `_resmgr_locked` to use `functools.wraps`, preserving the wrapped method's inspectable signature and metadata. Lock acquisition and method execution behavior are unchanged.
- Existing migration tests continue to cover the facade's bounded tick and callback lock handoff; no new child lock was introduced.

## Validation

- Compatibility + migration concurrency tests: **15 passed**.
- Combined selected pure/in-memory regression (evidence ports, lifecycle, AccountingPort, reconciliation, child observations, concurrency and compatibility): **87 passed**.
- Selected `py_compile` and `git diff --check` passed.

## Boundaries

- No module moved in A1.
- No filesystem-backed JSONL write/read tests; JSONL schemas were checked through pure encoding/capture only.
- No `tmp_path`, L5/kernel, namespace/mount/Landlock/seccomp, VM/Guest or hardware tests.
- No commit/push.
