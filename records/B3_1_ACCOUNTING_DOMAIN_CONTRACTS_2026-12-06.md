# W1.13-B3.1 — Accounting Domain Contracts and Ownership Freeze

**Date:** 2026-12-06  
**Status:** ACCEPTED — immutable software contracts only; live ResMgr not wired  
**Parent:** W1.13-B3  
**Predecessor:** B3.0 source/static audit ACCEPTED  
**Safety:** pure contract tests only; no ResMgr filesystem-backed tests, `tmp_path`, hardware probing, L5/kernel/namespace/mount/Landlock/seccomp, VM/Guest, device or hardware test was run.

## 1. Added contract module

New `runtime/resmgr_contracts.py` defines immutable/frozen value contracts:

- `CapacitySnapshot`: C/U/R/P/X plus `free_raw`, `available`, `frozen`; computes the exact existing conservation equations.
- `ObjectPlacementRecord`, `PlacementResult`, `ReclaimResult`: typed placement/reclaim input/output shapes.
- `CapacityBucket`: USED, RESERVED, INFLIGHT, REGENERABLE.
- `AccountingDomain`: RESERVATION, UPDATE_COMMITTED, SNAPSHOT, GC, CAPACITY_TRANSFER.
- `AccountingAction`: RESERVE, RELEASE_RESERVATION, APPLY_DELTA, COMPENSATE, TRANSFER.
- `AccountingCommand`: stable operation ID, explicit reservation ID, amount, domain, compensation link and optional transfer buckets; validates legal action/domain combinations and rejects bool-as-int amounts.
- `AccountingReceipt` / `AccountingResult`: typed success/replay/failure outcome.
- `CapacityObservation`, `HostCapacityProvider`: read-only, source-identified host-capacity observation.
- `AccountingPort` and `CapacityLedgerPort` Protocols.

These declarations are a contract baseline only. `ResMgr`, `UpdateManager`, `SnapshotStore`, `GCManager` and `ResMgrMemoryAccountingPort` still use their current implementations and adapters. No runtime behavior or public facade has been switched to these contracts yet.

## 2. Frozen capacity semantics

The contract preserves the source-observed formulas:

- `U = non-regenerable object bytes + committed Update bytes + Snapshot bytes + GC-tracked bytes`;
- `R = base reserve + isolation reserve + persistent swap reserve + active Quarantine bytes`, capped by raw capacity in `_reserved_system()`;
- `P = `_inflight` reservation bytes;
- `X = regenerable object bytes`;
- `free_raw = max(0, C - U - R - P - X)`;
- `A = max(0, C - U - R - P)`; X is deliberately excluded from available capacity;
- conservation is true only when `C == U + R + P + X + free_raw` and `A == C - U - R - P`.

`CapacitySnapshot.conservation_ok` computes these exact equations; it does not assume that an overcommitted/invalid snapshot is impossible to observe.

## 3. Current transition → contract mapping

| Existing operation | Current ledger effect | B3 contract target |
|---|---|---|
| `ResMgr.place()` non-regenerable | add object to U | CapacityLedger `place(ObjectPlacementRecord)` |
| `ResMgr.place()` regenerable / MemService allocation | add object to X | CapacityLedger `place(ObjectPlacementRecord)` |
| `ResMgr.reclaim()` | remove regenerable X only; never delete non-regenerable object | CapacityLedger `reclaim(...)` |
| `ResMgr.reserve()` | P += size after freeze/capacity checks | AccountingCommand RESERVE with explicit reservation ID |
| `ResMgr.release_reservation()` | P -= size; reject underflow | AccountingCommand RELEASE_RESERVATION with same reservation ID |
| Update stage | reserve P | RESERVE (`update:<version>:reserve`, reservation identity `update:<version>`) |
| Update commit | U_update += size, then release P | APPLY_DELTA +size followed by RELEASE_RESERVATION; compensation must reverse committed U if later stage fails |
| Update rollback-commit | U_update -= size | COMPENSATE linked to original commit operation |
| Snapshot create/delete | U_snapshot +=/-= cost | APPLY_DELTA on SNAPSHOT domain |
| GC register/sweep | U_gc +=/-= size | APPLY_DELTA on GC domain |
| Quarantine/restore | transfer U ↔ R under parent lock | TRANSFER USED ↔ RESERVED; one operation identity for the transfer |
| Migration tier change | no C/U/R/P/X delta | orchestration/lifecycle transition, not accounting delta |
| Key rotation / Event | no C/U/R/P/X delta | separate lifecycle/event domains |

## 4. Idempotency and compatibility decisions

1. `operation_id` must bind the full command identity: action, domain, amount, reservation ID, related operation ID and transfer source/target. The existing `OperationLifecycleLedger` currently binds only domain/action/amount; B3.3 must close that identity gap before using it as the AccountingPort authority.
2. Reservation identity and accounting operation identity are distinct. One reservation can have a reserve operation and a separate release operation. Child retries must reuse the same operation ID and payload.
3. The legacy public `reserve(size, ttl, actor)` / `release_reservation(size)` pair has no reservation ID. B3.2 must preserve it through a separate legacy aggregate reservation bucket or an explicit FIFO compatibility adapter; it must not allow a legacy amount-only release to consume a child-owned identified reservation.
4. Update currently has stable operation IDs (`update:<version>:reserve|commit|release|rollback-commit`) but the callback signature omits an explicit reservation ID. B3.3 adapter maps reservation identity from version ID and validates it independently.
5. Snapshot/GC operation-aware callbacks already bind signed deltas through `OperationLifecycleLedger`; legacy size-only callbacks remain weaker and must not become the preferred path.
6. Quarantine transfer is currently performed by parent-locked orchestration plus QuarantineZone mutation, not a typed atomic transfer command. B3.2/B3.3 must preserve a single-lock atomic transition.
7. `set_raw_capacity()` currently casts to int and does not reject bool/negative values. The new observation/value contracts require non-negative integer capacity; B3.2 must define strict validation while preserving the public method call shape. Capacity may still be lowered below current use; the resulting snapshot must report conservation failure rather than silently hide overcommit.
8. Existing `ttl` on `reserve()` is accepted but no reservation expiry scheduler is implemented. The typed contract does not imply TTL enforcement; a future expiry lifecycle must be a separate explicit feature.

## 5. Host capacity provider contract

`CapacityObservation` contains non-negative `total_bytes`, a non-empty source label and finite observation timestamp. `HostCapacityProvider.observe()` is read-only. Current psutil disk/memory probing remains in `ResMgr`; B3.2 may inject a deterministic provider, but no device writes, hardware tests or live probing experiments are authorized by this contract slice.

## 6. Tests

New `tests/test_resmgr_contracts.py` covers:
1. exact C/U/R/P/X and A equations, including inconsistent snapshot representation;
2. frozen and validated object placement records;
3. explicit reservation identity for reserve/release;
4. domain-bound deltas and compensation linkage;
5. explicit U↔R Quarantine transfer;
6. exactly-one success/failure AccountingResult shape;
7. source-identified immutable capacity observations;
8. typed placement/reclaim result shapes.

Result: **8 passed in 0.03s**. `py_compile` and `git diff --check` passed.

No live ResMgr test or filesystem-backed suite was run in B3.1.

## 7. Acceptance and next

- [x] C/U/R/P/X and A equations frozen to current source semantics.
- [x] Immutable placement, capacity snapshot, accounting command/receipt/result and host observation types added.
- [x] Typed AccountingPort/CapacityLedgerPort/HostCapacityProvider Protocols added.
- [x] Reservation identity separated from operation identity.
- [x] Update/Snapshot/GC/Quarantine/MemService transition map recorded.
- [x] Legacy amount-only reservation compatibility gap explicitly identified.
- [x] OperationLifecycleLedger payload-binding gap explicitly identified.
- [x] No live implementation switched and no module moved.
- [x] Eight pure contract tests passed; py_compile and diff check passed.

**B3.1 ACCEPTED (contract freeze only).**

**NEXT: B3.2 — CapacityLedger extraction and legacy facade adapter.** Implement the ledger behind `ResMgr` without moving child managers; preserve the old dict API, isolate legacy aggregate reservations from identified child reservations, and add parity/conservation/fault tests before any package move.
