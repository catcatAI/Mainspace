# Quarantine Item Capacity and Retention Contract

**Work package:** W1.13-B3.6-A5.2  
**Date:** 2026-12-06  
**Status:** IMPLEMENTED — A5.3 accepted; see `records/B3_6_A5_3_QUARANTINE_BOUNDED_ADMISSION_RETENTION_2026-12-06.md`  
**Scope:** `QuarantineZone` item admission, metadata retention, explicit acknowledgement, child journal bounds and bounded expiry handoff.

## 1. Goals and non-goals

Goals:

- Bound both active Quarantine item count and total retained item metadata, independently of byte capacity.
- Reject admission before publishing item state or performing GC root changes.
- Preserve restored/deleted metadata until explicit acknowledgement; never silently evict.
- Bound low-level standalone `QuarantineZone` use as well as ResMgr-mediated transfers.
- Bound reason/owner/identity metadata sizes.
- Ensure Quarantine child operation journal capacity is checked before a transfer effect can complete.
- Bound the amount of expiry/GC handoff work performed while the parent RLock is held.

Non-goals:

- Durable archive, crash recovery, cross-process coordination, filesystem reachability proof or physical deletion.
- Changing U↔R state machine, operation identity, accounting semantics, GC root/candidate proof or restore behavior.
- Automatically deleting restored/deleted item history to make room.

## 2. Proposed defaults

| Limit | Default | Meaning |
|---|---:|---|
| `max_active_items` | 4,096 | Items not restored and not deleted, including expired-but-retained/referenced/unresolved |
| `max_retained_items` | 65,536 | All metadata records in `items`, including restored and GC-candidate/deleted history |
| `max_journal_records` | 65,536 | Quarantine child transfer journal events retained in memory |
| `max_item_id_chars` | 256 | Item ID bound |
| `max_object_id_chars` | 256 | Object ID bound |
| `max_operation_id_chars` | 256 | Transfer operation ID bound |
| `max_owner_chars` | 256 | Owner metadata bound |
| `max_reason_chars` | 1,024 | Reason metadata bound |
| `max_ttl_days` | 36,500 | Maximum TTL (100 years); positive integer required |

Existing `capacity_bytes` remains the byte-capacity owner. These metadata caps are independent of the R byte budget. All limits are configurable with positive non-bool integers through keyword-only constructor options appended after the legacy positional prefix. `ResMgr` exposes matching `quarantine_*` options. The current string/TTL policy defaults are fixed at the values in the table but may be tightened by configuration.

## 3. Admission contract

- `active_count = count(not restored and not deleted)`; expired-but-referenced and unresolved items remain active and continue consuming both count and byte capacity.
- `retained_count = len(items)`; restored and deleted records continue consuming metadata capacity until explicit acknowledgement.
- `used_bytes` remains the sum of active item sizes. Restored/deleted items do not consume R bytes.
- New item admission requires both `active_count < max_active_items` and `retained_count < max_retained_items`, plus existing `used_bytes + size <= capacity_bytes`.
- Idempotent replay of the exact existing item consumes no additional slot. Reusing an item ID with a different payload remains a conflict.
- Validate size as a nonnegative non-bool integer; TTL as a positive non-bool integer not exceeding `max_ttl_days`; time as finite numeric; identity/reason/owner strings against their configured bounds; and `object_record` as the exact immutable `ObjectPlacementRecord` with matching object ID and size.
- Capacity/metadata exhaustion is fail-closed and occurs before mutating `items`, `_order`, item state, decision evidence or GC roots.
- The ResMgr transfer coordinator must call a Quarantine preflight before registering GC blobs/roots. This avoids avoidable temporary root publication on predictable capacity rejection.
- Direct `QuarantineZone.quarantine()` is a low-level in-memory primitive, not a substitute for the ResMgr authoritative accounting facade. It must still obey local byte/count/metadata limits.

## 4. Retention and acknowledgement

- No automatic eviction or age-based pruning of restored/deleted records.
- The ResMgr facade's `acknowledge_quarantine_item(item_id)` may remove metadata only for:
  - a successfully restored item whose GC ownership was transferred back to the object root; or
  - a deleted item whose GC candidate is proven `candidate_ready` (accounting release confirmed).
- Expired-but-referenced, unresolved, pending, or non-ready-candidate items cannot be acknowledged.
- For deleted items, the ResMgr coordinator must verify the live `GCManager.blob_snapshot()` candidate and `candidate_ready` state; the Quarantine child must not accept a caller-supplied boolean as proof.
- The low-level child acknowledgement primitive is private (`_acknowledge_terminal`) and is not exposed by the read-only child view. ResMgr validates GC owner proof before calling it.
- Acknowledgement removes the item from `items` and `_order`; it does not delete child operation journal events, GC candidate history or operation lifecycle evidence.
- No durable archive is created. Callers must export/archive needed item metadata before acknowledgement. If archive cannot be confirmed, do not acknowledge.
- The ResMgr read-only child view does not expose acknowledgement or mutable maps. A locked `ResMgr.acknowledge_quarantine_item()` wrapper was added in A5.3.

## 5. Child operation journal bound

- `record_transfer()` is idempotent by operation ID. It must reject a new event if `max_journal_records` is full, but allow exact replay of an existing event.
- The coordinator must preflight journal capacity before executing a new U↔R transfer. A post-effect journal-capacity failure is not an acceptable first discovery of exhaustion.
- Existing ResMgr `OperationLifecycleLedger` pre-effect capacity remains an independent gate; neither cap substitutes for the other.
- Standalone direct calls to `record_transfer()` also fail closed when the journal is full.

## 6. Bounded expiry handoff

- `expire_quarantine(now)` retains its current public signature and return shape.
- Each call attempts at most 64 eligible item handoffs in rotating stable `_order` order. A cursor advances past failed/referenced items so they cannot starve later eligible items. Unprocessed eligible items remain eligible for the next call.
- One item handoff remains atomic only at the current in-process parent-lock level; it is not a durable transaction.
- `early_delete_quarantine()` remains a one-item operation and retains the 24-hour wait.

## 7. Compatibility

Preserve:

- `runtime.quarantine.QuarantineZone` / `QuarantinedItem` imports and existing low-level method signatures; append constructor limits only.
- Existing `ResMgr` public wrapper signatures/result shapes.
- `_quarantine` / `_gc` compatibility owner references and fault-injection callsites.
- `get_snapshot()`, `list_items()`, `capacity_snapshot()`, operation event/observation shapes.
- Exact transfer command payload identity, operation IDs, compensation linkage, journal ordering and GC candidate handoff semantics.
- No new child lock; ResMgr parent RLock remains sole mutation lock.

## 8. A5.3 implementation acceptance — ACCEPTED

- Active/retained item count and metadata validation backpressure before publication.
- Preflight occurs before GC blob/root registration in U→R.
- Explicit acknowledgement checks restored state or verified ready GC candidate; no auto eviction.
- Journal capacity is checked before effect and exact replay remains idempotent.
- Expiry handoff processes no more than 64 items per call; remaining items stay eligible.
- New tests cover zero-byte item floods, retained-history saturation, preflight no-side-effect, journal saturation, archive/ack preconditions, unresolved/reference retention and batch continuation.
- Existing A5.1 compatibility fixtures and A3.2/A3.3 pure-memory failure matrix remain green.
- No `tmp_path`/filesystem/L5/kernel/VM/hardware tests on the daily host.
- Acceptance evidence: 81 selected pure/in-memory tests passed; see `records/B3_6_A5_3_QUARANTINE_BOUNDED_ADMISSION_RETENTION_2026-12-06.md`.

## 9. Open risks

- In-memory acknowledgement is destructive and not crash-safe. A future durable archive/receipt protocol is required before treating it as persistent retention management.
- The 64-item batch limit bounds the number of GC handoffs, but eligibility selection still scans retained item order; later performance work may need an indexed expiry queue and a more granular incremental GC interface.
- `QuarantineZone.get()` and public `items`/`_order` remain legacy low-level mutable surfaces; ResMgr's read-only view is the supported observation API.
