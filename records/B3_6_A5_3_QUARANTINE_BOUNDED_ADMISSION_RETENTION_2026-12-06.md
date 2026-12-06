# W1.13-B3.6-A5.3 — Bounded Quarantine admission and retention

**Date:** 2026-12-06  
**Status:** ACCEPTED — selected pure/in-memory verification  
**Previous:** B3.6-A5.2 Quarantine capacity/retention contract  
**Next:** B3.6-A5.4 ResMgrQuarantineCoordinator extraction

## Implemented

- `QuarantineZone` now validates independent active-item, retained-item and transfer-journal limits. Defaults: 4,096 active, 65,536 retained, 65,536 transfer journal records.
- Zero-byte entries are bounded by item counts, preventing metadata-only floods. Restored/deleted entries remain retained until explicit acknowledgement; no silent eviction.
- Configurable positive non-bool metadata/TTL limits were added for item IDs, object IDs, operation IDs, owner, reason and TTL. Default bounds: IDs/owner 256 chars, reason 1,024 chars, TTL 36,500 days. `ResMgr` exposes matching appended keyword-only `quarantine_*` constructor controls.
- U→R admission and Quarantine transfer-journal capacity are preflighted before `AccountingPort.execute()` and before any GC blob/root registration in the owner effect. R→U journal capacity is also preflighted before restore effects. Exact replay is permitted without consuming another journal slot; conflicting operation payloads are rejected.
- Terminal metadata acknowledgement is a ResMgr facade operation. It verifies restored GC root ownership or a live `candidate_ready` GC candidate; after physical collection it requires the matching immutable GC collection event and amount. The child acknowledgement method remains private and hidden from the read-only view.
- `expire_quarantine(now)` keeps its signature/result shape and processes at most 64 handoffs per call with a rotating cursor so unresolved items do not permanently starve later eligible items.
- Added `quarantine_capacity()` / child `retention_snapshot()` for detached capacity/retention observability without exposing mutable maps.

## Verification

Explicit selected suite (no `tests/test_quarantine.py`):

```bash
pytest -q \
  tests/test_resmgr_quarantine_capacity.py \
  tests/test_resmgr_quarantine_compatibility.py \
  tests/test_resmgr_quarantine_transfer.py \
  tests/test_resmgr_quarantine_transfer_contract.py \
  tests/test_resmgr_capacity_ledger_integration.py \
  tests/test_capacity_ledger.py \
  tests/test_resmgr_contracts.py \
  tests/test_resmgr_child_observation_contract.py \
  tests/test_resmgr_compatibility_contract.py
```

**81 passed in 0.23s.** Selected `py_compile` and `git diff --check` passed.

## Boundaries and caveats

- `tests/test_quarantine.py` was not executed because it contains `tmp_path` fixtures.
- No filesystem-backed tests, L5/kernel/namespace/mount/Landlock/seccomp tests, VM/Guest tests, device access or hardware tests.
- Quarantine and child journals remain in-memory; acknowledgement is not a durable archive or crash-recovery protocol.
- Expiry handoff count is bounded to 64, but selecting eligible IDs still scans retained order.
- No coordinator extraction in A5.3; `_apply_quarantine_transfer()` and `_handoff_quarantine_item()` remain on `ResMgr`.
- No commit or push.
