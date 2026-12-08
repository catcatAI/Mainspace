# W1.13-B3 — ResMgr Decomposition and Ownership Plan

> **Governance:** This is a subsystem plan. Cross-project ordering and the only NEXT are owned by `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`.

**Status:** B3.0–B3.5 CLOSED (scoped); **B3.6 CLOSED (scoped extraction)**. `ResMgr` remains the compatibility facade and parent RLock owner; durable authority and hardware/kernel integration remain deferred.

**Source baseline:** `research/RESMGR_DECOMPOSITION_SOURCE_AUDIT_2026-12-06.md`.


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-GOV-001；R-APP-001（條件式：CAS/Registry lease）**。
- **階段對應：** B3.0–B3.6：每個 child owner/lease/callback slice 檢查 lock、lifecycle、resource retirement；Graph/CAS 只在實際整合時參考。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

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

#### B3.4-A3 — Typed Quarantine transfer and reversible in-memory state machine (ACCEPTED — scoped)

**A3.1 — Typed transfer identity and state-machine design (ACCEPTED — contract/design only)**

- `AccountingCommand.TRANSFER` now requires object ID, quarantine item ID and exact immutable `ObjectPlacementRecord`; payload identity binds direction, amount, record metadata, reason/owner/TTL/time and compensation linkage.
- Rejects regenerable objects, mismatched object/record identity or size, invalid bucket pairs, non-positive TTL and non-finite timestamps.
- Defined `U_ACTIVE`, pending, `R_ACTIVE`, restored, reclaim-pending, referenced-retained, GC-candidate and unresolved states; specified effect-then-raise observation protocol and reference-aware GC handoff.
- Added `research/RESMGR_QUARANTINE_TRANSFER_STATE_MACHINE_DESIGN_2026-12-06.md` and `tests/test_resmgr_quarantine_transfer_contract.py`; updated the existing contract fixture to provide required identity.
- Acceptance: selected pure contract tests **12 passed** after the final rerun; no runtime transfer behavior is claimed.

**A3.2 — Reversible U↔R in-memory transfer implementation (ACCEPTED — scoped)**

- Quarantine preserves the exact immutable `ObjectPlacementRecord`; CapacityLedger publishes/removes exact records without reconstructing defaults.
- Typed AccountingPort routes U→R and R→U with stable operation/item identity, exact reverse linkage, idempotent replay and collision preflight.
- Effect-then-raise is reconciled from detached owner observations; before-effect failures roll back the other owner where safe; ambiguous outcomes remain APPLYING/fail-closed.
- Quarantine transfer evidence participates in automatic operation lifecycle reconciliation.
- Acceptance: **65 selected pure/in-memory tests passed**; selected compile and diff checks passed. See `records/B3_4_A3_2_REVERSIBLE_QUARANTINE_TRANSFER_2026-12-06.md`. No filesystem/L5/kernel/VM/hardware tests.

**A3.3 — Reference-aware expiry/early-delete handoff (ACCEPTED — fake-root/in-memory only)**

- Quarantine-owned GC root transfers with U↔R; registered shared/external roots are observed and retained. Unknown/missing roots and size mismatch remain fail-closed.
- TTL/24-hour eligibility does not release R; only a ready GC candidate after authorized final-root handoff can release R. Accounting-ambiguous candidates remain pending and are not physically collected.
- Acceptance: **75 selected pure/in-memory tests passed**; selected compile and diff checks passed. See `records/B3_4_A3_3_REFERENCE_AWARE_GC_HANDOFF_2026-12-06.md`.
- No physical deletion, filesystem/kernel reachability proof, durability or crash-recovery claim. `tests/test_gc.py` and `tests/test_quarantine.py` filesystem-backed suites were not executed.

**B3.4-A3 CLOSED (scoped)** — A3.1 typed identity/design, A3.2 reversible U↔R and A3.3 reference-aware fake GC handoff accepted. **NEXT: B3.5 Decision/Event and evidence ports.**

### B3.5 — Decision/Event and evidence ports

**B3.5-A1 — Typed ports and append receipts (ACCEPTED — scoped)**

- Added typed DecisionSink/EventStore protocols, immutable record values, append receipts/statuses and JSONL adapters preserving the legacy field shapes.
- Wired typed sinks into ResMgr `_record()` and EventManager. Append failure is observable and does not falsely fail an already-published in-memory operation/event.
- EventManager has a bounded event count and refuses overflow rather than evicting evidence; explicit acknowledged-event pruning frees capacity. Added a no-eviction bounded diagnostic buffer.
- Acceptance: **36 selected pure/in-memory tests passed**; selected compile and diff checks passed. See `records/B3_5_A1_TYPED_DECISION_EVENT_PORTS_2026-12-06.md`. JSONL filesystem adapter tests were not run.

**B3.5-A2.1 — Child DecisionSink callsite migration (ACCEPTED — scoped)**

- Quarantine, Update, Snapshot, Scrub, GC, KeyRotation, PolicyModule and Runtime Supervisor now use the typed DecisionSink adapter. ResMgr injects one shared sink into its children; Supervisor shares one with PolicyModule and ResMgr.
- `decision_record()` is now called only by the JSONL adapter; legacy diag read/query API and JSONL field schema remain unchanged.
- Acceptance: **45 selected pure/in-memory tests passed**; selected compile and diff checks passed. JSONL filesystem writes/read-back not run. See `records/B3_5_A2_1_CHILD_DECISION_SINK_MIGRATION_2026-12-06.md`.

**B3.5-A2.2.1 — Operation evidence export and pinning (ACCEPTED — in-process contract only)**

- Added detached, content-addressed `OperationEvidenceBundle` exports covering lifecycle authority, child histories/observations and reconciliation.
- Added an `EvidenceArchive` protocol, explicit durable archive receipt contract and bounded pin registry. Release eligibility requires exact digest match, explicit durable acknowledgement and zero pins.
- No compaction or deletion is implemented; absent a durable archive backend, all operation/idempotency evidence remains retained in memory.
- Acceptance: **49 selected pure/in-memory tests passed**; selected compile and diff checks passed. See `records/B3_5_A2_2_1_OPERATION_EVIDENCE_EXPORT_PINNING_2026-12-06.md`.

**B3.5-A2.2.2 — Pre-effect evidence capacity/backpressure (ACCEPTED — ResMgr composition scope)**

- `OperationLifecycleLedger` is bounded (default 65,536 records) and rejects new normal operations before their effect when the normal budget is exhausted. Existing operation-ID replay remains available.
- Reserve 1/16 of the lifecycle capacity for compensation by default; AccountingPort and Migration rollback preflight compensation capacity before mutating original lifecycle/participant state.
- Added typed `EVIDENCE_CAPACITY` error and capacity diagnostics. ResMgr child-journal histories are bounded indirectly by the finite lifecycle operation population plus at most one GC collect event per previously tracked blob. No child evidence is truncated.
- Acceptance: **79 selected pure/in-memory tests passed**; selected compile and diff checks passed. See `records/B3_5_A2_2_2_PRE_EFFECT_EVIDENCE_BACKPRESSURE_2026-12-06.md`.
- Scope is ResMgr-owned composition; standalone direct child-manager use does not inherit the parent lifecycle cap. Compensation reserve exhaustion remains fail-closed. No durable archive/compaction.

**B3.5 CLOSED (scoped)** — typed Decision/Event ports, all ResMgr child/policy/supervisor decision callsites, detached evidence export/pinning and pre-effect operation-evidence backpressure accepted. **NEXT: B3.6-A0 extraction boundary/API compatibility audit; no module movement before that audit.**

### B3.6 — Compatibility facade and module extraction

**B3.6-A0 — Extraction boundary/API compatibility audit (ACCEPTED — static only)**

- Audited `ResMgr` method ownership, constructor/import consumers, direct private test dependencies, lock/callback choreography and child-module import compatibility.
- `runtime/resmgr.py` is 1,673 lines; `runtime/supervisor.py` is the only production runtime importer found; tests directly import ResMgr and child classes. `EIGHT_GIB` is also imported from `runtime.resmgr`.
- Identified Migration and Quarantine as high-coupling extraction risks; diagnostics/event facade is the lowest-coupling candidate. No module moved.
- Record: `research/RESMGR_EXTRACTION_BOUNDARY_AND_COMPATIBILITY_AUDIT_2026-12-06.md`. Static AST/callsite audit only; selected `py_compile` and `git diff --check` passed; no runtime tests.

**B3.6-A1 — Compatibility baseline fixtures (ACCEPTED — scoped)**

- Frozen public ResMgr method-name set, constructor positional prefix, appended optional controls, key method parameter names, `EIGHT_GIB`, legacy child import paths, result/reason shapes and read-only child views.
- Added pure legacy JSONL field-shape assertions and applied `functools.wraps` to `_resmgr_locked` so signatures remain introspectable without changing lock behavior.
- Acceptance: **87 selected pure/in-memory tests passed**; selected compile and diff checks passed. See `records/B3_6_A1_RES_MGR_COMPATIBILITY_BASELINE_2026-12-06.md`. No module moved.

**B3.6-A2 — Decision query service extraction (ACCEPTED — one low-coupling domain)**

- Moved `why()` aggregation and `explain_decision()` lookup into `runtime/resmgr_diagnostics.py`; ResMgr methods remain locked compatibility wrappers.
- Preserved result shapes, filters, ordering and legacy `read_decisions()` semantics. The service owns no lock.
- Acceptance: **19 pure diagnostics/compatibility/concurrency tests passed**; selected compile and diff checks passed. One accidental `tmp_path` suite execution is recorded separately in `records/TEST_BOUNDARY_DEVIATION_2026-12-06_B3_6_A2.md`; the pure-only rerun excluded it. See `records/B3_6_A2_DECISION_QUERY_SERVICE_EXTRACTION_2026-12-06.md`.

**B3.6-A3 — KeyRotation orchestration/compatibility-writeback boundary audit (ACCEPTED — static)**

- Audited caller-owned `KeyedObject` terminal write-back, manager-owned detached job state, callback timing, cancellation/rollback and public facade return shapes.
- Identified unbounded terminal job history and active-job payload retention; these require an explicit admission/retention contract before extraction.
- No code moved. See `research/RESMGR_KEYROTATION_EXTRACTION_BOUNDARY_AUDIT_2026-12-06.md`.

**B3.6-A3.1 — KeyRotation compatibility baseline fixtures (ACCEPTED — pure/in-memory)**

- Added fixtures for detached ownership, terminal success/rollback/cancel write-back, duplicate input validation, status/list compatibility, read-only child view and callback parent-lock ownership.
- Frozen current terminal retention behavior: jobs remain in manager history; no pruning was added.
- Acceptance: **27 selected pure/in-memory tests passed**; selected compile and diff checks passed. No `tests/test_keyrotation.py` tmp_path tests. See `records/B3_6_A3_1_KEYROTATION_COMPATIBILITY_BASELINE_2026-12-06.md`.

**B3.6-A3.2 — KeyRotation job admission/retention contract and coordinator extraction (ACCEPTED — scoped)**

- Default limits: 16 active jobs, 1,024 retained jobs, 256 MiB active payload bytes, 65,536 retained object metadata records and 4,096 objects/job; all configurable through appended optional ResMgr constructor arguments.
- Admission is pre-publication and fail-closed. Terminal payload references/callbacks are released while detached result/status history remains. No automatic terminal eviction; explicit acknowledgement is required.
- Extracted `runtime.resmgr_keyrotation.ResMgrKeyRotationCoordinator`; it owns no lock and is called under the existing ResMgr parent RLock. `run_key_rotation()` keeps one bounded tick per lock acquisition.
- Kept `runtime.keyrotation` import/API and ResMgr compatibility wrappers/aliases. Added additive capacity and acknowledgement APIs.
- Acceptance: **33 selected pure/in-memory tests passed**; selected compile and diff checks passed. No tmp_path, filesystem, L5/kernel/VM/hardware tests. See `records/B3_6_A3_2_KEYROTATION_ADMISSION_RETENTION_COORDINATOR_2026-12-06.md`.

**B3.6-A4.0 — Migration extraction boundary audit (ACCEPTED — static only)**

- Audited MigrationScheduler/ResMgr orchestration: parent-lock protocol, prepare/execute/finalize phases, generation tokens, journal/evidence ownership, callback failure/retry, retention, payload lifetime and direct `.jobs` consumers.
- Identified an unsynchronized live-job lookup/deepcopy in `execute_callback()` outside the parent lock; finalization rechecks generation/token, but the snapshot read itself is not synchronized. A4.1/A4.2 must replace this with a detached action/snapshot prepared under the parent lock, without adding a child lock.
- Identified unbounded active/terminal job and source/destination payload retention; completed history also carries recyclable extent obligations.
- Source-backed static audit only; no code movement or runtime tests. See `research/RESMGR_MIGRATION_EXTRACTION_BOUNDARY_AUDIT_2026-12-06.md`.

**B3.6-A4.1 — Migration compatibility baseline fixtures (ACCEPTED — pure/in-memory)**

- Added `tests/test_resmgr_migration_compatibility.py` for wrapper signatures/result shapes, read-only child view, operation/finalize callback lock phases and recyclable lifecycle.
- Ran exact existing pure-memory node IDs for rollback retry, generation/token checks, stale-commit compensation, global-pause recovery and unlocked callbacks.
- Acceptance: **47 selected pure/in-memory tests passed**; selected compile and diff checks passed. No `tests/test_migration.py` tmp_path tests. See `records/B3_6_A4_1_MIGRATION_COMPATIBILITY_BASELINE_2026-12-06.md`.

**B3.6-A4.2 — Migration admission/retention and detached callback snapshot contract (ACCEPTED — design only)**

- Defaults specified: 16 active jobs, 1,024 retained jobs, 64 MiB per-job source payload, 512 MiB aggregate conservative retained payload reservation; reserve `3 * len(data)` per payload-bearing job.
- Terminal payload release is lifecycle-aware: failed/cancelled/rolled-back after successful terminal finalize; completed only after recyclable marker collection. Explicit acknowledgement is required; no silent history eviction or implied archive.
- Callback snapshot and callback references must be captured under the parent RLock; execute uses only detached action data outside the lock; finalize revalidates generation/phase/operation token under the parent lock. No child lock.
- See `docs/RESMGR_MIGRATION_CAPACITY_AND_CALLBACK_SNAPSHOT_CONTRACT.md` and A4.2 record.

**B3.6-A4.3 — Migration bounded admission, payload retention and detached callback action implementation (ACCEPTED)**

- Implemented A4.2 in `MigrationScheduler` and locked ResMgr wrappers/capacity observation/acknowledgement. Defaults: 16 active jobs, 1,024 retained jobs, 64 MiB/job and 512 MiB aggregate conservative `3 * len(data)` reservation.
- Terminal payload release follows rollback/finalize and recyclable-collection lifecycle; explicit acknowledgement is required; no silent eviction.
- Callback snapshot and callback references are captured at prepare under the parent RLock; execute uses action-only data outside lock; finalize revalidates token and releases action-owned snapshot references.
- Acceptance: **57 selected pure/in-memory tests passed**. No `tests/test_migration.py` tmp_path tests. See `records/B3_6_A4_3_MIGRATION_BOUNDED_ADMISSION_AND_SNAPSHOT_2026-12-06.md`.

**B3.6-A4.4 — ResMgrMigrationCoordinator extraction (ACCEPTED — lock-free coordinator)**

- Added `runtime/resmgr_migration.py::ResMgrMigrationCoordinator` for ResMgr-specific submission/callback wiring, prepare/drain, unlocked execute and locked finalize/cancel orchestration.
- Coordinator receives the existing parent RLock by reference; it creates/owns no lock. `ResMgr` remains the synchronization owner and compatibility facade.
- Preserved public wrappers, `_migration_scheduler`/journal compatibility aliases, private `_execute_migration_callbacks()` delegate, one-tick lock protocol, callback phases, lifecycle ledger/journal effects and standalone scheduler inline callback mode.
- Acceptance: **60 selected pure/in-memory tests passed**; selected compile and diff checks passed. No `tests/test_migration.py` tmp_path tests. See `records/B3_6_A4_4_MIGRATION_COORDINATOR_EXTRACTION_2026-12-06.md`.

**B3.6-A5.0 — Quarantine extraction boundary audit (ACCEPTED — static only)**

- Audited CapacityLedger / QuarantineZone / GCManager / OperationLifecycleLedger / ResMgrAccountingPort ownership and the U↔R + expiry/early-delete handoff state machine.
- Confirmed `_apply_quarantine_transfer()` and `_handoff_quarantine_item()` are the coupled extraction boundary; accounting-port callback is currently bound before GC construction, so coordinator wiring needs a late-bound callback or one-time binding.
- Confirmed compatibility requirements: `runtime.quarantine` imports, ResMgr wrapper signatures, `_quarantine`/`_gc` fault-injection references, read-only child view, child operation history/evidence projections.
- Identified no explicit Quarantine item/history cap or prune/ack protocol; `items`/`_order` retain restored/deleted records. ResMgr transfer count is indirectly bounded by OperationLifecycleLedger, but direct standalone child API bypasses that cap; zero-byte standalone entries can grow metadata. `get()` and public maps are mutable low-level surfaces not exposed by the ResMgr view.
- Source/static audit only; no runtime changes or tests. See `research/RESMGR_QUARANTINE_EXTRACTION_BOUNDARY_AUDIT_2026-12-06.md`.

**B3.6-A5.1 — Quarantine compatibility baseline fixtures (ACCEPTED — pure/in-memory)**

- Added import/child projection, wrapper signature/result, readonly view and history shape fixtures.
- Existing selected U↔R transfer, effect-then-raise, rollback, restore collision, GC root/candidate/accounting ambiguity, external-reference, TTL and early-delete matrix retained.
- Acceptance: **68 selected pure/in-memory tests passed**; selected compile and diff checks passed. `tests/test_quarantine.py` was not run because it contains `tmp_path` fixtures. See `records/B3_6_A5_1_QUARANTINE_COMPATIBILITY_BASELINE_2026-12-06.md`.

**B3.6-A5.2 — Quarantine item/history capacity and acknowledgement contract (ACCEPTED — design only)**

- Defaults specified: 4,096 active items, 65,536 retained items, 65,536 transfer journal records, bounded identity/reason/owner metadata and TTL.
- New admission must preflight byte/count/metadata/journal capacity before GC root publication; exact replay is idempotent; no silent history eviction.
- Explicit acknowledgement only for restored items or deleted items with coordinator-verified `candidate_ready` / GC physical-collection journal proof; no archive is implied. Expiry handoff batch capped at 64 per call, remaining items stay eligible.
- See `docs/QUARANTINE_CAPACITY_AND_RETENTION_CONTRACT.md` and A5.2 record.

**B3.6-A5.3 — Bounded Quarantine admission, metadata retention and acknowledgement implementation (ACCEPTED)**

- Implemented 4,096 active / 65,536 retained item / 65,536 transfer journal limits, bounded metadata/TTL validation and zero-byte admission protection.
- Item/journal preflight occurs before AccountingPort lifecycle apply and before GC root publication; exact replay remains idempotent.
- Added explicit ResMgr acknowledgement with restored-root or candidate-ready/physical-collection proof; no silent eviction or archive claim.
- `expire_quarantine()` processes a rotating maximum 64 items per call; failed/reference-retained entries do not starve later items.
- Acceptance: **81 selected Quarantine/CapacityLedger pure/in-memory tests passed**. `tests/test_quarantine.py` tmp_path suite not run. See `records/B3_6_A5_3_QUARANTINE_BOUNDED_ADMISSION_RETENTION_2026-12-06.md`.

**B3.6-A5.4 — ResMgrQuarantineCoordinator extraction (ACCEPTED — lock-free coordinator)**

- Added `runtime/resmgr_quarantine.py::ResMgrQuarantineCoordinator` for typed U↔R transfer effect orchestration, effect-then-raise reconciliation, rollback ordering and GC expiry/early-delete handoff proof.
- AccountingPort transfer callback is late-bound through `ResMgr._apply_quarantine_transfer()`; coordinator is constructed after GC and receives the existing parent RLock by reference. No child lock is created; ResMgrAccountingPort retains lifecycle/evidence ownership.
- Preserved `_apply_quarantine_transfer()` / `_handoff_quarantine_item()` private delegates, public wrappers, `_quarantine`/`_gc` fault injection and all U↔R/GC semantics.
- Acceptance: **132 selected pure/in-memory tests passed**; selected compile and diff checks passed. No `tests/test_quarantine.py` tmp_path tests. See `records/B3_6_A5_4_QUARANTINE_COORDINATOR_EXTRACTION_2026-12-06.md`.

**B3.6-A5.5 — Quarantine final compatibility review and B3.6 closure (ACCEPTED)**

- Final source review confirms `ResMgr._apply_quarantine_transfer()` / `_handoff_quarantine_item()` are compatibility delegates only; U↔R transfer and GC handoff implementation lives in `ResMgrQuarantineCoordinator`. Public `quarantine_object()` / `restore_quarantine()` wrappers also delegate command construction, preflight, AccountingPort execution and journal append; TTL/early-delete/ack wrappers delegate cross-owner orchestration.
- AccountingPort callback is late-bound; coordinator is constructed after GC and receives the existing parent RLock reference. `ResMgrAccountingPort` retains lifecycle/evidence ownership.
- KeyRotation, Migration and Quarantine coordinators use the same parent RLock; no child lock was introduced.
- Original final explicit pure/in-memory matrix: **134 passed**. After the final facade-wrapper delegation, expanded cross-domain pure/in-memory revalidation: **230 passed in 0.46s**; selected compile/diff checks passed. No `tmp_path`, filesystem, L5/kernel, VM/Guest or hardware tests.
- B3.6 is closed for the scoped ownership/extraction objectives; `ResMgr` intentionally remains the compatibility facade. See `records/B3_6_A5_5_QUARANTINE_FINAL_REVIEW_AND_B3_6_CLOSURE_2026-12-06.md`.

**B3.6-A+ — One-domain-at-a-time extraction (DEFERRED)**

- Keep `runtime.resmgr.ResMgr` as compatibility facade and move one ownership domain per batch only after its contract and compatibility fixtures are accepted.
- Keep legacy child import modules as shims/re-exports. Remove old implementations only after no supported consumer imports them directly.
- Final acceptance includes selected pure-memory accounting, child lifecycle, lock/callback, reconciliation and compatibility tests; filesystem tests require separate safety approval.

## 5. Explicitly deferred

- W1.11-G2 durable cross-process lease/fencing, WAL/fsync, storage-side authority, torn-write and uncertain-commit recovery: W2.16.
- Actual disk I/O, filesystem backend, physical capacity enforcement, device/driver operations and hardware experiments.
- Kernel isolation, L5 and namespace/mount/Landlock/seccomp tests.
- Arbitrary plugin/process isolation.
- Broad child-manager lock introduction.

## 6. Acceptance evidence

Each B3 slice must create a dated record under `records/` and update the master plan. Source/static audit records belong under `research/`. Tests must be explicitly selected; never run unfiltered pytest because filesystem and L5 tests are present. Distinguish pure reference models, mock callbacks, filesystem integration, VM integration and real hardware evidence.
