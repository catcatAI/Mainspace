# B2.7 — Service Finalizers and Resource Accounting

**Status:** First implementation complete in working tree; not committed.

## Object finalization contract

- Mainspace supports one registered finalizer per ObjectType.
- Object finalizers execute only after the authoritative Handle reference ledger reaches zero.
- Finalizers execute outside Mainspace metadata lock.
- While finalization is active or has failed, new Handle grants are rejected.
- Finalizer exceptions or explicit False results preserve the object and record a retryable error.
- `retry_finalize_object()` retries a failed finalizer without recreating the object.
- Object/name-index removal occurs only after successful finalization.
- Finalization callback registration is explicit; conflicting registrations fail.

## MemService / ResMgr integration

- MemService registers a SHM finalizer.
- FREE now closes a Handle; it no longer deletes a slot or decrements accounting prematurely.
- The last Handle close triggers finalization, which releases:
  1. ResMgr regenerable-byte ledger entry;
  2. MemService bytearray slot;
  3. MemService local byte count;
  4. Mainspace object/name-index entry.
- `MemoryAccountingPort` is the service boundary; `ResMgrMemoryAccountingPort` adapts to ResMgr.
- Allocation order is object → ResMgr ledger → bytearray → Handle. Failure before Handle publication rolls back via the same finalizer.
- ResMgr release succeeds only when the ID was reclaimed or is confirmed absent. A skipped but still-present non-regenerable object is not misreported as released.
- Release is idempotent, allowing safe finalizer retry after an earlier successful ledger release.

## Tests

- Multiple Handles keep memory alive until the final close.
- ResMgr X ledger and MemService local accounting both return to zero.
- Allocation rejection/provider exception leave no object or slot.
- Handle grant policy denial rolls back both ledgers.
- Finalizer failure preserves object/slot and permits explicit retry.
- Non-regenerable ResMgr reclaim skip is treated as failure.
- Successful reclaim retry is idempotent.
- Mainspace + Policy + ResMgr + Supervisor compatibility + Wire Gate + metrics + L5 Translator focused suite: **117 passed**.

## Remaining limitations

- Only SHM has a concrete finalizer; FS file/directory handles and other future resource types need explicit ownership/finalizer contracts.
- ResMgr's internal ledgers are not yet protected by a common lock; B2.8 must address cross-thread mutation.
- No durable finalization journal/recovery across process crash.
- This is software accounting and bytearray memory, not physical memory pinning, DMA, mmap, or device allocation.
