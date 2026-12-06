# B3.4-A3.3 — Reference-Aware Quarantine GC Handoff

**Date:** 2026-12-06  
**Status:** ACCEPTED — scoped fake-root/in-memory GC handoff.  
**Master plan:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md` → W1.13-B3.4-A3.3.

## Implemented

- Quarantine U→R publishes a GC blob identity and a stable `quarantine:<item_id>` root. The GC root is transferred from `resmgr-object:<object_id>` to the Quarantine owner while the single ResMgr RLock is held. Restore performs the reverse root transfer before completing R→U.
- New Quarantine-tracked blobs are reference-tracked but are not charged to GC/U a second time while R owns the capacity. Existing GC blobs preserve their prior accounting ownership. Pre-existing roots are backfilled into blob observations when a blob is registered.
- `GCManager` exposes detached blob/root snapshots and a Quarantine-specific reclaim authorization path. Generic mark/sweep cannot reclaim a `quarantine_owned` blob unless the Quarantine root handoff explicitly authorizes it.
- TTL expiry and the 24-hour early-delete delay now report eligibility only. ResMgr releases R only after the Quarantine root is the final registered root, mark/sweep publishes a candidate, and the candidate's accounting release is confirmed.
- If another root remains, the Quarantine root and R charge remain. Missing root/blob evidence, size mismatch and unknown ownership are fail-closed.
- GC candidate publication is separate from accounting confirmation. Candidates with ambiguous accounting release remain pending, cannot be collected, and cannot release Quarantine R. This covers accounting effect-then-raise without blind replay.
- Candidate handoff releases the in-memory capacity claim only; physical collection remains governed by the existing GC delay. No physical deletion is performed.

## Validation

Selected pure/in-memory suite: **75 passed in 0.21s**. It includes A3 contract/transfer tests, capacity facade, AccountingPort, operation reconciliation, child observation and concurrency tests. New handoff cases cover:

- expired TTL handoff to ready GC candidate;
- early-delete 24-hour gate;
- external/shared roots retaining R;
- roots registered before blob publication;
- missing root and size mismatch retaining R;
- generic sweep refusing unauthorized Quarantine-owned blobs;
- GC root removal effect-then-raise;
- GC root removal before-effect failure;
- GC accounting effect-then-raise leaving candidate pending and R charged;
- restore root transfer and root-removal effect-then-raise;
- delayed physical collection remaining separate.

Selected `py_compile` passed. `git diff --check` passed.

## Safety boundaries / non-claims

- The reference model only sees roots registered in the in-process GCManager. It does not inspect filesystem references, process handles, kernel pins, external storage metadata or hardware reachability.
- In-memory only; no WAL, crash recovery, cross-process transaction or durability claim.
- `tests/test_gc.py` and `tests/test_quarantine.py` contain filesystem/tmp_path-backed fixtures and were not executed. The affected Quarantine expectations were updated but not run.
- No L5/kernel/namespace/mount/Landlock/seccomp, VM/Guest or hardware tests were run.
- No physical deletion. No commit/push.
