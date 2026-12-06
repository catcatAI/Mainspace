# W1.13-B3.6-A5.1 — Quarantine compatibility baseline

**Date:** 2026-12-06  
**Status:** ACCEPTED — selected pure/in-memory scope  
**Previous:** B3.6-A5.0 Quarantine static extraction boundary audit  
**Next:** B3.6-A5.2 Quarantine item/history capacity and acknowledgement contract

## Baseline added

Added `tests/test_resmgr_quarantine_compatibility.py` to freeze:

- `runtime.quarantine.QuarantineZone` and `QuarantinedItem` import paths and low-level projection/result shape;
- detached `get_snapshot()`, `list_items()` and `capacity_snapshot()` behavior;
- ResMgr Quarantine wrapper signatures;
- read-only `ResMgr.quarantine` allowlist, including denial of live maps, `get()`, operation journal and mutation methods;
- `quarantine_object()` / `restore_quarantine()` receipt/result shapes, `quarantine_status()` projection and child operation history order.

Existing exact pure/in-memory regression files cover U↔R transfer payload identity, effect-then-raise reconciliation, rollback before effect, restore collisions, stable operation linkage, journal reconciliation, GC root/candidate/accounting ambiguity, external references, TTL and 24-hour early-delete behavior.

## Verification

Explicit selected suite:

```bash
pytest -q \\
  tests/test_resmgr_quarantine_compatibility.py \\
  tests/test_resmgr_quarantine_transfer.py \\
  tests/test_resmgr_quarantine_transfer_contract.py \\
  tests/test_resmgr_capacity_ledger_integration.py \\
  tests/test_capacity_ledger.py \\
  tests/test_resmgr_contracts.py \\
  tests/test_resmgr_child_observation_contract.py \\
  tests/test_resmgr_compatibility_contract.py
```

**68 passed in 0.19s.** Selected `py_compile` and `git diff --check` passed.

## Boundaries

- `tests/test_quarantine.py` was not run; every test in that file requests `tmp_path`. Its direct-child API compatibility is covered by the new in-memory baseline test instead.
- No filesystem, L5/kernel/namespace/mount/Landlock/seccomp, VM/Guest, device or hardware tests.
- No runtime implementation changed in A5.1.
- No commit or push.
