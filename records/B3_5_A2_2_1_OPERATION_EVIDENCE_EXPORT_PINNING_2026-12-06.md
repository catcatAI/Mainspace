# B3.5-A2.2.1 — Operation Evidence Export and Pinning Contract

**Date:** 2026-12-06  
**Status:** ACCEPTED — in-process export/pinning contract only.  
**Master plan:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md` → W1.13-B3.5-A2.2.1.

## Implemented

- Added immutable `OperationEvidenceBundle` with schema version, lifecycle records, per-domain child event history, child observations and reconciliation report.
- Bundle IDs are content-addressed SHA-256 digests over canonicalized evidence content. Export timestamp is diagnostic and excluded from the digest.
- `ResMgr.export_operation_evidence()` produces detached snapshots under the existing ResMgr RLock. Later owner mutations do not mutate an earlier export.
- Added `EvidenceArchive` protocol and typed `EvidenceArchiveReceipt`. A receipt only authorizes release when it is explicitly ACCEPTED, marked durable, matches the exact content digest and is for an export currently pinned in the registry.
- Added bounded `EvidencePinRegistry`. Pin overflow is rejected; pins are never silently dropped. Release eligibility requires a matching durable archive acknowledgement and zero remaining pins.
- No archive implementation is supplied. The protocol does not turn an in-memory fake into durable authority.

## Validation

Selected pure/in-memory suite: **49 passed**. New coverage verifies detached/content-addressed exports, pin/unpin behavior, exact digest matching, rejection of non-durable archive receipts and pin-capacity backpressure. Selected `py_compile` and `git diff --check` passed.

## Explicit limits

- This slice does not compact or delete ChildOperationJournal/OperationLifecycleLedger records. It only provides a detached export and a gate predicate. All existing idempotency/reconciliation evidence remains in memory.
- No durable archive backend exists; therefore no production archive receipt can currently authorize compaction.
- No operation-capacity backpressure is yet enforced before every side effect. This is the next sub-slice; do not add a post-effect journal cap.
- No filesystem-backed tests, WAL/fsync, crash recovery, L5/kernel/VM/Guest or hardware tests.
- No commit/push.
