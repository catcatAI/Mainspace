# ResMgr Quarantine Transfer State Machine — Design Freeze A3.1

**Date:** 2026-12-06  
**Status:** A3.1 design, A3.2 transfer and A3.3 fake-root GC handoff are scoped ACCEPTED.  
**Authority:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md` → W1.13-B3.4-A3.

## 1. Scope and guarantees

This design covers only in-process, memory-resident coordination between `CapacityLedger`, `QuarantineZone`, `GCManager`, and the `ResMgr` composition root. The existing `ResMgr` RLock remains the sole mutation lock. No child lock, filesystem transaction, WAL, crash recovery, physical deletion, or hardware interaction is implied.

The core invariants are:

1. A quarantined object retains its exact immutable `ObjectPlacementRecord` (`object_id`, size, regenerable flag, intent, tier, placement rule).
2. U→R and R→U commands bind stable operation ID, direction, exact byte amount, object ID, quarantine item ID, full record identity, and compensation linkage.
3. An operation ID cannot be reused with a different payload.
4. U and R are never both released merely because a method returned or raised. An ambiguous effect remains charged conservatively until owner observations prove the resulting state.
5. R is not released on TTL or early-delete eligibility alone. A reference-aware GC candidate handoff must succeed first; reachable or unknown ownership remains retained.
6. GC candidate publication and its accounting-release confirmation are distinct. An accounting-ambiguous candidate is pending and cannot be collected or release R.
7. GC capacity credit and delayed physical collection are distinct. This work does not physically delete data.

## 2. Transfer command identity

`AccountingCommand` TRANSFER requires:

- `operation_id` — stable across retries;
- `source_bucket` and `target_bucket` — exactly USED↔RESERVED;
- `object_id`, `quarantine_item_id`;
- exact immutable `ObjectPlacementRecord` whose ID and size match command;
- `amount_bytes` equal to the record size;
- no compensation link for USED→RESERVED; mandatory exact `related_operation_id` pointing to the original U→R operation for RESERVED→USED restore;
- transfer reason, owner, TTL, and optional deterministic timestamp.

All these fields participate in `payload_identity`. A reused operation ID with a different object, item, direction, size, record metadata, policy, or compensation linkage is a conflict. Only non-regenerable objects may enter Quarantine from U.

## 3. State model

The intended orchestration-level states are:

| State | Meaning | Capacity ownership |
|---|---|---|
| `U_ACTIVE` | Object exists in CapacityLedger | U |
| `TRANSFER_TO_R_PENDING` | Stable transfer intent exists; child/ledger publication not yet proven complete | retain conservative charge; do not advertise completion |
| `R_ACTIVE` | Quarantine item and exact transfer record are both observable | R |
| `TRANSFER_TO_U_PENDING` | Restore intent exists; child/ledger publication not yet proven complete | retain conservative charge |
| `U_RESTORED` | Exact original record is in CapacityLedger and item is terminal-restored | U |
| `RECLAIM_PENDING` | TTL/early-delete requested; waiting for reference-aware GC handoff | R |
| `GC_CANDIDATE` | GC proves no registered roots remain and candidate was accepted | GC candidate lifecycle; only then may Quarantine R be released |
| `RETAINED_REFERENCED` | One or more roots still reference the object | R |
| `UNRESOLVED` | Effect-then-raise or owner evidence conflicts | fail closed; do not release either accounting claim |

No state transition is inferred from an exception alone. After an exception, the coordinator must inspect detached observations from both owners. If evidence cannot distinguish before/after effect, it records `UNRESOLVED` and rejects blind replay.

## 4. Failure protocol

- U→R: reserve stable item identity and transfer intent; publish Quarantine item; remove the exact U record into a transfer escrow owned by CapacityLedger; verify both sides; then mark operation complete. If a child call raises after mutation, inspect the stable item ID and exact record before choosing rollback or completion.
- R→U: preflight object-ID collision; publish exact record into U; mark the Quarantine item restored; verify both sides; then complete. If either side raises, inspect both owners and either complete the already-applied transition or reverse the still-reversible side. Do not reconstruct metadata from a partial Quarantine projection.
- Operation IDs and item IDs are caller-stable or deterministically allocated before mutation. Retry with the same IDs returns the prior receipt only when payload and observed state match.
- Compensation has its own stable operation ID and points to the exact original operation. A compensation ID reused for another original is a conflict.

## 5. Expiry and early-delete handoff (A3.3 ACCEPTED — fake-root model)

TTL expiry and the 24-hour early-delete delay are eligibility checks, not reclamation. The ResMgr transfer publishes a GC blob identity plus a stable Quarantine root and transfers the `resmgr-object:<object_id>` root to `quarantine:<item_id>`. Newly tracked Quarantine blobs are not charged to GC a second time; an already-accounted GC blob retains its existing accounting owner.

For each eligible item:

1. Verify the GC blob exists and its exact size matches the Quarantine record.
2. Verify the Quarantine root exists and its bidirectional membership is consistent.
3. If any other registered root remains, retain the Quarantine root and R charge (`retained_referenced`).
4. Otherwise set explicit reclaim authorization, remove only the Quarantine root and run mark/sweep. Generic sweep cannot reclaim a `quarantine_owned` blob without this authorization.
5. Publish a GC candidate before its accounting release. The candidate is `accounting_released` only after the accounting port confirms the release. An effect-then-raise leaves a pending candidate; it cannot be collected and cannot release R.
6. Only a ready candidate allows Quarantine to mark the item handed off and release R.
7. Physical collection remains subject to the existing GC delay and is a separate event.

Restore transfers the GC root back to `resmgr-object:<object_id>` before removing the Quarantine root, then ends Quarantine GC ownership. This keeps restored data rooted.

Unknown blob identity, missing/mismatched root evidence, size mismatch, other roots, GC accounting failure, or ambiguous effect keeps R charged. A metadata `deleted` flag alone never authorizes capacity release.

## 6. Acceptance boundaries

- A3.1: typed transfer identity and state-machine design accepted.
- A3.2: reversible in-memory U↔R transfer and effect-then-raise owner reconciliation accepted.
- A3.3: fake-root GC handoff, external-reference retention, missing-root fail-closed behavior, accounting-pending candidate and delayed-collection separation accepted.
- Selected pure/in-memory regression: **75 passed**; selected `py_compile` and `git diff --check` passed.
- No `tmp_path`/filesystem-backed suite, L5/kernel, VM/Guest, or hardware tests were run.

## 7. Explicit non-claims

This is not a durable transaction protocol. Process termination can lose in-memory operation state. It does not prove filesystem references, external process handles, kernel pins, or physical storage reachability. Fake-root tests validate only the registered in-process GC reference model. No physical deletion is performed.
