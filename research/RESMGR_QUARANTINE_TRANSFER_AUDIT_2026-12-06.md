# W1.13-B3.4-A2 — Quarantine U↔R Transfer and Reclamation Audit

**Date:** 2026-12-06  
**Status:** ACCEPTED — static source/contract/test audit only; implementation blockers identified  
**Parent:** W1.13-B3.4  
**Scope:** ResMgr ↔ CapacityLedger ↔ QuarantineZone transfer, restore, expiry and early-delete paths. No runtime tests were run for this audit.

## 1. Current accounting model

- `CapacityLedger.used_bytes()` (U) includes non-regenerable object records plus committed Update/Snapshot/GC accounting.
- `CapacityLedger.reserved_bytes(quarantine_bytes)` (R) includes base reserve, isolation bytes, persistent swap bytes and QuarantineZone active bytes.
- `ResMgr` passes `QuarantineZone.used_bytes()` into every capacity calculation. QuarantineZone owns the per-item records and active-byte sum; CapacityLedger does not own quarantine item identities.
- The public capacity equation remains `C = U + R + P + X + free_raw`; `A = C - U - R - P`.

## 2. Current transfer ordering and failure windows

### U → R (`ResMgr.quarantine_object`)

1. Read the object record from CapacityLedger.
2. `QuarantineZone.quarantine()` publishes a new active item and increases R.
3. `CapacityLedger.remove_object()` removes the original U record.
4. ResMgr writes its decision record.

All steps execute under the single ResMgr RLock, so another in-process ResMgr caller cannot observe an intermediate state. However, there is no operation ID or compensation boundary across the two child owners. If step 3 raises/returns unexpectedly after step 2, both U and R remain charged; this is conservative over-accounting but leaves a duplicate logical representation. If step 4 fails, the state transition remains applied while decision evidence may be absent.

### R → U (`ResMgr.restore_quarantine`)

1. Read a detached item snapshot and preflight object-ID collision in CapacityLedger.
2. `QuarantineZone.restore()` marks the item restored and decreases R.
3. `CapacityLedger.restore_object()` republishes U.
4. ResMgr writes its decision record.

The preflight correctly prevents the known object-ID collision before changing QuarantineZone state. Nevertheless, an unexpected failure in step 3 after step 2 leaves the item marked restored while no U object exists; R has been released and capacity becomes under-accounted. The current code has no compensating re-quarantine operation.

## 3. Contract gap

`AccountingCommand` already declares `AccountingAction.TRANSFER` and restricts it to USED↔RESERVED buckets, but it does not carry a subject/object identity or quarantine item identity. `ResMgrAccountingPort.execute()` explicitly rejects TRANSFER as reserved for this Quarantine slice. `CapacityLedger` has no typed transfer method, and OperationLifecycleLedger has no transfer lifecycle adapter.

A usable transfer contract must bind at least:

- stable operation ID;
- object ID and exact object record identity/size;
- direction (USED→RESERVED or RESERVED→USED);
- quarantine item ID (for restore/replay linkage);
- source/target bucket and amount;
- exact related/compensation operation identity;
- idempotent replay behavior and fail-closed ambiguous outcome semantics.

The operation must preserve a single ResMgr RLock. Adding a second child lock is not an acceptable fix.

## 4. Expiry and early-delete accounting gap

`QuarantineZone.expire()` and `early_delete()` only set `item.deleted = True`. Since `used_bytes()` excludes deleted items, R decreases immediately. These paths do not:

- register the quarantined data as a GC root/candidate;
- transfer its bytes to GC accounting;
- prove that every active root/lease/snapshot/migration/recovery reference is absent;
- perform physical deletion (and must not be represented as having done so).

Consequently, the accounting model can expose additional available capacity while the underlying data has not been proven reclaimable or physically collected. This is a correctness blocker for expiry/early-delete semantics, not merely a logging gap. Until a reference-aware handoff exists, expiry should not be treated as physical free space. Unknown ownership must retain data.

## 5. Existing protections and test evidence inventory

- `restore_quarantine()` preflights object-ID collision before calling `QuarantineZone.restore()`; a selected pure/in-memory B3.2 test covers collision fail-closed behavior.
- Existing `tests/test_quarantine.py` covers normal quarantine, capacity-full rejection, restore before/after TTL, expiry, early-delete delay and status; all use `tmp_path` and were not run in this audit.
- Existing `tests/test_resmgr_capacity_ledger_integration.py` covers normal U↔R transfer and restore collision in memory.
- No discovered test injects failure between child publication and ledger mutation, tests transfer operation-ID replay, or proves expiry-to-GC reachability handoff.
- `docs/RESMGR_OWNERSHIP_AND_LOCK_PROTOCOL.md` documents notification callbacks as best-effort and not rollbackable; it does not define a transaction participant protocol for Quarantine U↔R.

## 6. Decision

1. Do not claim the existing two-step path is atomic merely because it runs under one in-process lock. The lock prevents concurrent observation, not partial mutation after exceptions.
2. Introduce a typed transfer command that includes object/item identity and a parent-owned transaction/compensation protocol; do not overload size-only `TRANSFER` as currently defined.
3. Make QuarantineZone state transitions idempotent and reversible for in-process failure handling, or stage/publish them only after CapacityLedger confirms the matching transfer intent.
4. Expiry/early-delete must hand data to reference-aware GC/reclamation before R is released; no direct physical deletion from ResMgr.
5. Keep unknown-root/unknown-ownership data retained. Physical reclaim remains a later Storage Fabric/GC operation and is not covered by this software-only slice.

**B3.4-A2 ACCEPTED (audit only; transfer implementation remains blocked).**

## 7. Next

**NEXT: B3.4-A3 — Typed Quarantine transfer contract and reversible in-memory state machine.** First extend the command/receipt identity with object and quarantine item IDs, define the transition/replay/compensation table, then implement only the in-memory owner protocol under the existing ResMgr RLock. Include effect-then-raise tests and expiry-to-GC handoff tests using fake roots; no filesystem or physical deletion.
