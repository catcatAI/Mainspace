# ResMgr Quarantine Extraction Boundary Audit

**Date:** 2026-12-06  
**Status:** W1.13-B3.6-A5.0 ACCEPTED — source/static audit only; no runtime changes or tests.

## 1. Ownership map

| Responsibility | Current owner | Notes |
|---|---|---|
| U / used object placement records | `CapacityLedger` | Exact immutable `ObjectPlacementRecord`; `transfer_object_to_reserved/used()` are exact-match/no-overwrite transitions |
| R / quarantine item metadata and retained-byte projection | `QuarantineZone` | `items`, `_order`, TTL, restored/deleted, transfer identity, GC handoff state |
| GC blob/root/candidate lifecycle | `GCManager` | root graph, quarantine ownership, reclaim authorization, candidate/accounting release, delayed physical-collection model |
| operation idempotency and pre-effect evidence capacity | `OperationLifecycleLedger` | `ResMgrAccountingPort.execute()` uses `apply_once()` for typed U↔R commands |
| typed accounting command/result validation and error mapping | `ResMgrAccountingPort` | No lock; callback effect must be invoked under parent RLock |
| cross-owner U↔R transfer and failure reconciliation | `ResMgr._apply_quarantine_transfer()` | Largest extraction candidate; coordinates Ledger + Quarantine + GC |
| expiry/early-delete GC handoff | `ResMgr._handoff_quarantine_item()` | Verifies exact blob/root/reference/candidate state before releasing R |
| public orchestration / compatibility | `ResMgr` | `quarantine_object`, `restore_quarantine`, `expire_quarantine`, early-delete wrappers, status and evidence aggregation |

`QuarantineZone` is already a separate module. The remaining extraction problem is not moving that class; it is moving the cross-owner saga and facade orchestration into a dedicated lock-free coordinator while keeping `ResMgr` as sole synchronization owner.

## 2. Construction and callback dependency cycle

Current construction order:

1. `CapacityLedger` and `OperationLifecycleLedger`;
2. `QuarantineZone` and `ChildOperationJournal("quarantine")`;
3. `ResMgrAccountingPort`, whose `transfer_effect` is currently the bound method `self._apply_quarantine_transfer`;
4. Update/Snapshot/Scrub/GC managers; GC itself receives the accounting port.

The transfer callback is therefore registered before `GCManager` exists, although it is invoked only later. A future `ResMgrQuarantineCoordinator` needs Ledger, Quarantine, GC, OperationLifecycleLedger, AccountingPort and the parent lock reference. Safe wiring options:

- pass a late-bound closure `lambda command: self._quarantine_coordinator.apply_transfer(command)` to `ResMgrAccountingPort`, then construct the coordinator after GC; or
- add an explicit one-time transfer-effect binding method to the accounting port and bind after coordinator construction.

Do not instantiate a second lock. Do not move `ResMgrAccountingPort`'s lifecycle ownership into the coordinator.

## 3. Transfer state machine and failure semantics

### USED → RESERVED

`ResMgr._apply_quarantine_transfer()` currently:

1. validates existing item identity against the exact immutable placement record and transfer operation ID;
2. registers or observes the GC blob without double-accounting a Quarantine-owned blob;
3. ensures the old object root and new Quarantine root are exact and published before removing the old root;
4. publishes the Quarantine item with exact record, blob/root IDs and operation ID;
5. transfers the exact record out of `CapacityLedger`;
6. reconciles child/ledger effect-then-raise by detached owner observations; and
7. restores the old GC root and rolls back only registrations created by this attempt when publication cannot be proven complete.

### RESERVED → USED

The reverse transition:

1. requires the exact original U→R operation link and immutable record;
2. verifies blob size, non-candidate status and Quarantine root;
3. publishes the object root before the U record;
4. transfers the exact record into U without overwriting a collision;
5. marks the Quarantine item restored;
6. removes the Quarantine root and transfers GC ownership back to the object root; and
7. reconciles effect-then-raise or reverses the still-reversible side when owner observations prove it safe.

The `AccountingCommand.payload_identity` binds direction, amount, object/item IDs, full placement record, reason, owner, TTL, timestamp and compensation linkage. `AccountingCommand` rejects regenerable objects, wrong bucket pairs, mismatched identity/amount, invalid TTL/time and malformed restore linkage before the effect.

### TTL / early-delete handoff

- TTL expiry and the 24-hour early-delete delay are eligibility only.
- `_handoff_quarantine_item()` verifies blob size, Quarantine ownership, bidirectional root membership and absence of other roots.
- External roots keep R charged (`retained_referenced`); missing/mismatched evidence and ambiguous GC effects keep R charged (`unresolved`).
- `GCManager.release_quarantine_root()` authorizes reclaim only for the final known root. The GC candidate must be accounting-released before Quarantine sets `deleted=True` and drops R.
- Physical collection remains a later GC delay and is not performed by the Quarantine handoff.

These state-machine invariants are frozen in `research/RESMGR_QUARANTINE_TRANSFER_STATE_MACHINE_DESIGN_2026-12-06.md` and A3.2/A3.3 records.

## 4. Lock and callback protocol

- `ResMgr._lock` is the sole mutation lock. Public Quarantine wrappers are `_resmgr_locked`; the accounting port and child managers create no locks.
- `ResMgrAccountingPort.execute()` invokes `transfer_effect` synchronously inside `OperationLifecycleLedger.apply_once()`. The effect callback therefore runs while the caller's parent lock is held.
- `GCManager.sweep()` may call the same accounting port for GC release; it is reached from the parent-locked handoff path. Avoid introducing a nested coordinator lock or changing this ordering.
- No user extension callback exists in the current Quarantine transfer path. Decision sink append is diagnostic evidence, not authority.

## 5. Compatibility surface and consumers

Preserve:

- `runtime.quarantine.QuarantineZone` and `QuarantinedItem` imports; `tests/test_quarantine.py` imports and constructs the child directly.
- `ResMgr._quarantine` and `_gc` compatibility owner references. Transfer fault-injection tests monkeypatch `_quarantine.transfer_in()` and `transfer_out()` to simulate effect-then-raise and failure-before-effect.
- ResMgr public methods/signatures: `quarantine_object`, `restore_quarantine`, `expire_quarantine`, `request_early_quarantine_delete`, `early_delete_quarantine`, `quarantine_status`.
- Read-only `ResMgr.quarantine` view allowlist: `used_bytes`, `available_bytes`, `list_items`, `get_snapshot`, `capacity_snapshot`; do not expose live `items`, `_order`, `get()` or operation journal.
- `child_operation_history()` and `export_operation_evidence()` Quarantine journal/observation projections.
- `ResMgrAccountingPort` transfer callback injection and exact `AccountingCommand`/receipt shapes.

Direct `runtime` production imports of `QuarantineZone` are in `runtime/resmgr.py`; the tests also import it directly. The public low-level `QuarantineZone` class therefore remains a compatibility module even after orchestration moves.

## 6. Retention and API risks

- `QuarantineZone.items` and `_order` are mutable owner structures. `get()` returns a live mutable `QuarantinedItem`; `get_snapshot()` uses `dataclasses.replace()` and is the safe observation API used by ResMgr.
- `list_items()` and `capacity_snapshot()` return detached projections. The ResMgr read-only view does not expose live maps or `get()`.
- Restored/deleted items remain in `items` and `_order`; there is no explicit archive/acknowledgement/prune protocol. Under ResMgr, successful transfer operations consume bounded `OperationLifecycleLedger` evidence slots (default 65,536), indirectly bounding accepted transfer count; direct standalone `QuarantineZone.quarantine()` bypasses that lifecycle cap.
- The direct child `quarantine()` API enforces a byte cap but has no explicit item-count or string-metadata bound; zero-byte standalone items can grow metadata without consuming capacity bytes. It is a low-level in-memory primitive, not a replacement for the ResMgr accounting facade.
- `QuarantineZone.mark_gc_candidate()` trusts the caller's proof and accepts a candidate ID string; only the ResMgr handoff currently checks the actual GC candidate and `candidate_ready` before calling it. Keep that proof boundary in the coordinator; consider a typed GC candidate receipt in a later contract slice.
- `mark_gc_retained()` changes in-memory state but does not append a child operation-journal event. `mark_gc_candidate()` appends a diagnostic decision; GC candidate/accounting/collect lifecycle is recorded by the GC journal. Evidence ownership should remain explicit during extraction.
- `ChildOperationJournal` itself has no internal cap. ResMgr transfer journal growth is indirectly bounded by the lifecycle ledger because a new typed transfer must pass pre-effect evidence admission; direct standalone child calls do not have that protection.
- `expire_quarantine()` processes every eligible item while holding the global RLock. Once explicit item caps/retention are designed, consider a bounded batch API; do not silently change the existing wrapper behavior in the extraction-only slice.
- `QuarantineZone._record()` uses the typed DecisionSink but decision append failure is diagnostic and must not reverse an already completed transfer.

## 7. Extraction recommendation

- A5.1: freeze Quarantine/ResMgr compatibility fixtures and explicit pure-memory failure matrix: transfer idempotency, owner effect-then-raise, rollback, GC root/candidate/accounting ambiguity, external references, restore collisions, TTL and early-delete semantics.
- A5.2: define explicit item/history retention and metadata admission bounds, plus the boundary between standalone `QuarantineZone` primitive APIs and ResMgr-authoritative transfer APIs. Preserve exact operation evidence and no silent history eviction.
- A5.3: extract `ResMgrQuarantineCoordinator` for `apply_transfer` and GC handoff. It receives the existing parent RLock by reference and creates no lock. Use a late-bound callback to break the accounting-port/GC construction cycle.
- A5.4: move public wrapper implementation into coordinator delegates only after A5.1–A5.3 acceptance. Keep ResMgr wrappers/signatures and `_apply_quarantine_transfer` / `_handoff_quarantine_item` compatibility delegates until direct consumers are migrated.
- Do not combine coordinator extraction with changing transfer state machine, GC proof, accounting idempotency, evidence semantics or physical reclamation.

## 8. Audit boundary

- Source/static consumer inspection only.
- No runtime code changes, test execution, filesystem access, L5/kernel/namespace/mount/Landlock/seccomp, VM/Guest or hardware tests.
