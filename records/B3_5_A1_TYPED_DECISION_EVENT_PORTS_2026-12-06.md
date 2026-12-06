# B3.5-A1 — Typed Decision/Event Ports and Append Semantics

**Date:** 2026-12-06  
**Status:** ACCEPTED — scoped contract/adapter and ResMgr/EventManager integration.  
**Master plan:** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md` → W1.13-B3.5-A1.

## Implemented

- Added `runtime/resmgr_evidence.py` with immutable typed `DecisionRecord` / `EventRecord`, `DecisionSink` / `EventStore` protocols, `AppendReceipt` and explicit statuses: `APPENDED`, `FAILED`, `NOT_CONFIGURED`, `REJECTED`.
- Added `JsonlDecisionSink` and `JsonlEventStore`. They preserve the existing `decisions.jsonl` and `events.jsonl` field shapes and return an append receipt. They do not claim fsync, atomic append, hash chaining, WAL or crash recovery.
- `ResMgr._record()` now uses its typed DecisionSink. An append failure is exposed in `_last_decision_append` and does not throw a false operation failure after an in-memory resource effect has already occurred.
- `EventManager` uses injected DecisionSink/EventStore adapters while retaining `decisions_path` / `events_path` constructor compatibility. Event creation remains an in-memory publication; the return payload now reports event persistence status and error explicitly. A failed event append does not masquerade as a persisted event.
- EventManager now has a configurable in-memory event limit (default 2048). At capacity it rejects new events without evicting existing evidence. Explicit acknowledged-event pruning frees slots. Dedup within the existing 24-hour window still avoids duplicate append.
- Added `BoundedEvidenceBuffer`, a diagnostic ring that rejects overflow instead of silently dropping old evidence.

## Validation

Selected pure/in-memory suite: **36 passed**. Coverage includes typed record validation/immutability, unconfigured adapters, injected append failures, ResMgr effect retention on diagnostic append failure, EventStore failure visibility, dedup append behavior, event capacity refusal/pruning and no-eviction buffer behavior. Selected `py_compile` and `git diff --check` passed.

## Deliberate scope limits / next work

- The typed sink is wired into the ResMgr facade and EventManager. Migration, Quarantine, Update, Snapshot, Scrub, GC, KeyRotation, Policy and Supervisor still have legacy direct `decision_record()` callsites or local best-effort wrappers. B3.5-A2 must migrate those callsites without changing the legacy JSONL schema.
- `ChildOperationJournal` and `OperationLifecycleLedger` evidence remains unbounded because it is currently required for idempotency/reconciliation and there is no durable archive/export authority. It must not be truncated to meet a memory target. B3.5-A2 must define export/pinning and safe bounded retention, or explicitly backpressure before side effects.
- `BoundedEvidenceBuffer` is a reusable diagnostic primitive; it is not yet the backing store for operation lifecycle authority.
- JSONL adapter writes were not executed in this acceptance run; filesystem-backed `tests/test_events.py`, `tests/test_diag_query.py`, `tests/test_resmgr.py` and child filesystem suites were not run. Existing field-shape compatibility is preserved in adapter construction and must receive separately authorized filesystem integration validation.
- No WAL/fsync, atomicity, durable event authority, crash recovery, filesystem/kernel reachability, L5/kernel/VM/Guest or hardware tests.
- No commit/push.
