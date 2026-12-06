# B3.4-A3.2 — Reversible In-Memory Quarantine Transfer

**Date:** 2026-12-06  
**Status:** ACCEPTED — scoped in-process U↔R transfer implementation.  
**Master plan:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md` → W1.13-B3.4-A3.

## Implemented

- Wired `AccountingAction.TRANSFER` through `ResMgrAccountingPort`; lifecycle identity distinguishes `used_to_reserved` and `reserved_to_used` and payload identity binds object/item/full record/direction/amount/TTL/reason/owner/time/compensation link.
- U→R requires no compensation link; R→U requires the exact original U→R operation ID.
- `CapacityLedger` now supports exact-record U→R removal and exact-record R→U publication without overwriting an occupied object ID.
- `QuarantineZone` stores the full immutable `ObjectPlacementRecord`, stable item ID and originating transfer operation ID. It exposes idempotent transfer-in, exact rollback snapshot, transfer-out and detached owner evidence.
- `ResMgr` orchestrates both directions under the existing single parent RLock. Stable caller operation IDs map to stable derived item IDs when item ID is omitted.
- Effect-then-raise is resolved only when detached observations prove the exact post-effect state. If an effect is not observed, the transfer fails closed; `OperationLifecycleLedger` retains APPLYING and rejects blind replay.
- Restore collision preflight remains in place. The restored object is exactly the original record, including regenerable, intent, tier and placement rule.
- Quarantine transfer child evidence is included in `child_operation_history()` and automatic lifecycle reconciliation.
- Expiry and early-delete in the ResMgr facade are deliberately fail-closed pending A3.3. TTL/24-hour eligibility alone cannot release R. Existing tmp_path tests were updated to assert retention, but were not executed.

## Validation

Selected pure/in-memory tests:

- Contract, transfer state, capacity facade, reconciliation, AccountingPort, detached child observation and concurrency suite: **65 passed in 0.20s**.
- Selected `py_compile`: passed.
- `git diff --check`: passed.

Coverage includes exact metadata round trip; stable replay; same operation ID/different payload conflict; U→R and R→U; child and ledger effect-then-raise; child failure before effect; ledger failure before effect with child rollback; restore failure before child effect with U rollback; transfer receipts; lifecycle evidence reconciliation; capacity conservation.

## Safety boundaries / non-claims

- In-memory only; no WAL, process-crash recovery, cross-process coordination or durable transaction claim.
- No filesystem-backed tests, L5 tests, namespace/mount/Landlock/seccomp tests, KVM/Guest tests or hardware tests were run.
- No physical deletion is implemented. A3.3 reference-aware GC handoff remains the only NEXT.
- No commit or push.
