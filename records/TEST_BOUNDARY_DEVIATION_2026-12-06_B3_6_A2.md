# Test Boundary Deviation — B3.6-A2 Decision Query Extraction

**Date:** 2026-12-06  
**Status:** RECORDED — accidental filesystem/tmp_path test selection.

## What happened

The command intended to run the new in-memory diagnostics tests, compatibility tests and migration concurrency tests, but also included `tests/test_diag_query.py` with a `-k 'not tmp_path'` expression. Pytest's `-k` filters test names, not fixture usage; all eight tests in that file therefore ran.

## Exact scope

Executed test file: `tests/test_diag_query.py` (**8 tests**):

- `test_read_decisions_empty`
- `test_read_decisions_filter_since_until`
- `test_read_decisions_filter_actor_rule`
- `test_resmgr_why_groups`
- `test_resmgr_why_time_window_excludes_old`
- `test_resmgr_explain_decision`
- `test_resmgr_explain_unknown`
- `test_resmgr_why_actor_filter`

These tests use pytest `tmp_path` and create/read temporary `decisions.jsonl` files under pytest's temporary test directory. They did not target the user's project data directory or a physical storage device.

The combined command reported **27 passed**: 4 new diagnostics-service tests, 8 compatibility tests, 7 migration concurrency tests and the 8 `tmp_path` tests above.

## Safety boundary assessment

- This was outside the authorized pure/in-memory test scope and is recorded as a boundary deviation.
- No `tests/l5/`, namespace, mount, Landlock, seccomp, KVM/Guest, hardware or device tests were run.
- No user-data path, physical storage target or hardware passthrough was specified by the tests; the file operations were confined to pytest `tmp_path` fixtures.
- No evidence indicates hardware state was changed. Do not describe the command as pure-memory validation.

## Corrective action

- Future selections must use explicit test node IDs or explicit file lists. Never rely on `-k 'not tmp_path'` to exclude fixture-backed tests.
- Reran only the intended pure diagnostics/compatibility/concurrency files without `tests/test_diag_query.py`; the rerun result is recorded separately in the B3.6-A2 acceptance record.
- No commit/push.
