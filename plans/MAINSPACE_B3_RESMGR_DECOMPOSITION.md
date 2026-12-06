# W1.13-B3 — ResMgr Decomposition and Ownership Plan

> **Governance:** This is a subsystem plan. Cross-project ordering and the only NEXT are owned by `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`.

**Status:** B3.0–B3.3 and B3.4-A0–A2 ACCEPTED (scoped); NEXT — B3.4-A3 typed Quarantine transfer and reversible in-memory state machine. No package movement has been authorized.

**Source baseline:** `research/RESMGR_DECOMPOSITION_SOURCE_AUDIT_2026-12-06.md`.

## 1. Goal

Decompose the current `runtime/resmgr.py` composition root into explicit ownership domains while preserving `runtime.resmgr.ResMgr` as the stable compatibility facade. The purpose is not merely to split a 1,332-line file: it is to make capacity authority, child accounting, lifecycle callbacks, diagnostics and persistence boundaries explicit without breaking conservation, idempotency or lock ownership.

## 2. Non-negotiable invariants

1. Preserve the capacity equations:
   - `C = U + R + P + X + free_raw`;
   - `A = C - U - R - P`.
2. Preserve public `ResMgr` method names, positional/keyword call forms, return dictionary keys/reason semantics and compatibility imports unless a separately approved adapter records the change.
3. Keep the existing ResMgr RLock as the sole in-process mutation lock through early B3 slices. Do not add child locks or reverse lock order without a separately reviewed lock protocol.
4. Child accounting effects must be idempotent and preserve reserve → commit/release → compensation ordering. Never replace operation IDs with size-only callbacks where an operation-aware callback exists.
5. Extension callbacks must execute outside the parent lock or be rejected at the facade; state/generation must be revalidated before publication.
6. Read-only child views remain detached; no live child manager is exposed through public compatibility properties.
7. Decision/event persistence must be described honestly: current JSONL append is not fsync-durable, atomic, hash-chained or crash-recoverable.
8. `runtime.resmgr_lease`, `runtime.resmgr_transaction` and `runtime.resmgr_recovery` remain standalone in-memory reference models until W2.16. B3 must not claim G2 completion.
9. Host capacity observation remains read-only and injectable. No hardware/device mutation, direct probing experiment or physical storage test is part of B3.
10. No commit/push without explicit user authorization.

## 3. Target ownership model (provisional until B3.1)

| Domain | Owns | Must not own |
|---|---|---|
| CapacityLedger | raw capacity, U/R/P/X components, object placement records, reservation state, conservation checks | child job lifecycle, JSONL persistence, external callbacks |
| AccountingPort | operation identity, reserve/release/commit/compensate semantics and child-to-ledger calls | child manager internal job/blob/version state |
| Child managers | domain-local migration/quarantine/update/snapshot/scrub/GC/key-rotation/event state | direct mutation of parent ledger fields |
| Resource orchestration | child lifecycle sequencing, generation checks, callback prepare/execute/finalize | duplicate capacity accounting authority |
| Decision/Event ports | record schema, event lifecycle, append/read adapters and error policy | capacity ledger ownership |
| ResMgr compatibility facade | stable public API, constructor wiring, compatibility views and adapters | independent duplicate state |

Candidate package location follows the broader module map (`runtime/os_runtime/resource/`), with `runtime/resmgr.py` retained as a facade. The exact package/file map is not frozen until B3.1 callsite and dependency review.

## 4. Work packages

### B3.0 — Current source and consumer audit (ACCEPTED)

- Inventory ResMgr public API, lock coverage, child managers, callback edges, state ownership, production/test callers and persistence behavior.
- Identify volatile/unbounded histories and standalone G2 reference models.
- Record the source baseline in `research/RESMGR_DECOMPOSITION_SOURCE_AUDIT_2026-12-06.md`.

### B3.1 — Accounting domain contracts and ownership freeze (ACCEPTED)

- Freeze immutable value types for capacity snapshots, object placement records, reservation identity and accounting operation receipts.
- Define exact ownership of U/R/P/X and each child-accounted byte field.
- Specify reserve/commit/release/rollback idempotency, operation-ID payload binding, underflow/over-release behavior and callback failure semantics.
- Define `AccountingPort` methods and typed results without changing the live implementation yet.
- Define host capacity provider interface (read-only) and deterministic test provider.
- Map all current `ResMgr` methods and child callbacks to the contract; record any unmapped transition as a blocker.
- Acceptance: `runtime/resmgr_contracts.py` frozen value/command/result types and AccountingPort/CapacityLedgerPort/HostCapacityProvider protocols; current U/R/P/X transition map and legacy reservation/operation-ID gaps documented; eight pure contract tests passed. See `records/B3_1_ACCOUNTING_DOMAIN_CONTRACTS_2026-12-06.md`. No live implementation switched.

### B3.2 — CapacityLedger extraction (ACCEPTED)

- Move the U/R/P/X authority into a small component only after B3.1 is frozen.
- Keep one lock owner and delegate existing ResMgr capacity methods through the facade.
- Preserve exact capacity equation and existing return schemas.
- Add fault-injection and concurrent reservation/release conservation tests.
- Acceptance: C/U/R/P/X state is owned by a lock-free `CapacityLedger` under the existing ResMgr RLock; ResMgr facade dictionary APIs preserved; legacy and identified reservation buckets isolated; Update/Snapshot/GC and Quarantine/Migration object transitions delegate to ledger; 104 selected pure/in-memory tests passed. See `records/B3_2_CAPACITY_LEDGER_EXTRACTION_2026-12-06.md`. No package movement.

### B3.3 — Typed child AccountingPort adapters (ACCEPTED — scoped)

- `runtime/resmgr_accounting.py` implements `ResMgrAccountingPort`; the ResMgr composition root injects it into Update/Snapshot/GC instead of constructor closure bundles.
- Commands and lifecycle records bind operation ID to action/domain/signed amount/reservation ID/compensation linkage/bucket identity.
- Reservation release requires exact reservation ID and amount; Update/Snapshot/GC deltas and exact compensation route through the typed port.
- Compensation-ID payload conflict is checked before mutating the referenced original lifecycle; ambiguous effect-then-raise remains fail-closed and is not blindly replayed.
- CapacityLedger remains lock-free under the single ResMgr RLock; no module movement or child lock.
- Acceptance: selected pure/in-memory accounting, capacity, concurrency, finalizer, lifecycle/reconciliation, child-view and scrub suite **118 passed**; selected py_compile and `git diff --check` passed. See `records/B3_3_TYPED_ACCOUNTING_PORT_2026-12-06.md`.
- Scope excludes MemoryService's separate interface, Quarantine bucket transfer, Migration orchestration, durable evidence and filesystem/kernel/VM/hardware integration.

### B3.4 — Child lifecycle/orchestration boundary

#### B3.4-A0 — Static ownership/callsite audit (ACCEPTED)

- Audited MigrationScheduler, QuarantineZone, Scrubber and KeyRotationManager state ownership, callback timing, parent-lock coverage and production/test callsites.
- Identified direct ResMgr reads of Migration `.jobs`, Quarantine `.capacity_bytes`/live `get()`, Scrub `._order`/`.blobs`, and KeyRotation `.jobs`/live nested objects.
- Record: `research/RESMGR_CHILD_LIFECYCLE_SOURCE_AUDIT_2026-12-06.md`.
- Static audit only; no runtime tests or module movement.

#### B3.4-A1 — Detached child observations and facade encapsulation (ACCEPTED)

- Added Quarantine item/capacity snapshots, Scrubber pending-initial-work query, KeyRotation immutable terminal object results, and reused Migration's detached status API.
- Removed production ResMgr direct reads of child `.jobs`, `.blobs`, `._order` and Quarantine `.capacity_bytes`.
- Preserved the single parent RLock, migration prepare/execute/finalize token protocol, Scrub generation revalidation and callback timing.
- Acceptance: **123 selected pure/in-memory tests passed**; selected compile and diff checks passed. See `records/B3_4_A1_DETACHED_CHILD_OBSERVATIONS_2026-12-06.md`.

#### B3.4-A2 — Quarantine capacity-transfer ownership and compensation audit (ACCEPTED — static only)

- Audited U↔R ordering, restore collision/failure windows, expiry/early-delete and GC reachability.
- Found that the parent lock prevents concurrent observation but does not compensate partial mutation between CapacityLedger and QuarantineZone. Existing `AccountingCommand.TRANSFER` lacks object/item identity and is rejected by the live adapter. Expiry/early-delete reduces R without a reference-aware GC handoff.
- Record: `research/RESMGR_QUARANTINE_TRANSFER_AUDIT_2026-12-06.md`.
- Static audit only; no runtime tests or implementation changes.

#### B3.4-A3 — Typed Quarantine transfer and reversible in-memory state machine (NEXT)

- Extend transfer command/receipt identity with object ID and quarantine item ID; bind operation ID, direction, exact amount and compensation linkage.
- Define and implement idempotent U→R and R→U state transitions under the existing parent RLock, including effect-then-raise/ambiguous outcome handling.
- Add reference-aware fake-root handoff before expiry/early-delete releases R; unknown ownership remains retained.
- Test normal/replay/conflict/compensation/partial failure/conservation. No filesystem or physical deletion.

### B3.5 — Decision/Event and evidence ports

- Define typed DecisionSink/EventStore interfaces and preserve current JSONL field formats.
- Make append failure semantics explicit; do not silently upgrade best-effort append into a durability claim.
- Define bounded in-memory operation evidence retention/export rules. Do not evict evidence still required for idempotency/reconciliation.
- Keep durable WAL/fsync/checkpoint/recovery in W2.16.

### B3.6 — Compatibility facade and module extraction

- Move one ownership domain per batch; keep `runtime.resmgr.ResMgr` as facade.
- Add importer/public-symbol/constructor/result-shape compatibility fixtures before each move.
- Remove old implementations only after no supported consumer imports them directly.
- Final acceptance includes all selected pure-memory accounting, child lifecycle, lock/callback, reconciliation and compatibility tests; filesystem tests require separate safety approval.

## 5. Explicitly deferred

- W1.11-G2 durable cross-process lease/fencing, WAL/fsync, storage-side authority, torn-write and uncertain-commit recovery: W2.16.
- Actual disk I/O, filesystem backend, physical capacity enforcement, device/driver operations and hardware experiments.
- Kernel isolation, L5 and namespace/mount/Landlock/seccomp tests.
- Arbitrary plugin/process isolation.
- Broad child-manager lock introduction.

## 6. Acceptance evidence

Each B3 slice must create a dated record under `records/` and update the master plan. Source/static audit records belong under `research/`. Tests must be explicitly selected; never run unfiltered pytest because filesystem and L5 tests are present. Distinguish pure reference models, mock callbacks, filesystem integration, VM integration and real hardware evidence.
