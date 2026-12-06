# ResMgr Decision/Event/Evidence Port Source Audit

**Date:** 2026-12-06  
**Status:** B3.5 source audit supporting A1/A2.

## Observed source behavior

- `runtime/diag.py`: `decision_record()` writes the legacy decision JSON object with `ts`, `record_id`, `kind`, `actor`, `rule`, `trigger`, `from`, `to`, `policy_id`, `decision`, `inputs`, `result`, `reversible`. `_append()` creates parent directories and appends one JSON line. It does not fsync or provide atomic/durable transaction semantics. `read_decisions()` skips malformed JSON lines.
- `runtime/resmgr.py`: `_record()` directly called `decision_record()` and propagated append exceptions even though the calling state mutation may already have completed. This could report failure after the resource effect.
- `runtime/events.py`: `emit()` publishes the event in memory and then appends `events.jsonl`; `_append_path()` swallowed all append errors. `_record()` also swallowed decision append errors. Event state and persistence outcome were not observable together.
- EventManager retained `_order`, `events`, and dedup maps without a global event-count bound; acknowledged pruning was explicit.
- `runtime/child_operation_journal.py`: event history, operation-ID idempotency index and latest reconciliation observation are coupled. Naively dropping old events could permit replay of an old operation ID or hide evidence required by reconciliation.
- `runtime/operation_lifecycle.py`: operation records are the in-process idempotency authority. They cannot be evicted without an archive/authority replacement; it is not a durable journal.
- Other child managers (Migration, Quarantine, Update, Snapshot, Scrub, GC, KeyRotation, Policy, Supervisor) still have direct legacy `decision_record()` usage or per-manager best-effort exception handling. They are not all migrated by A1.

## Design consequence

Decision diagnostics, user-facing events, and operation/idempotency evidence require distinct retention and failure contracts. A diagnostic append failure after a state effect must be observable without turning the already-applied operation into a false failure. EventStore failure must be returned explicitly while retaining the in-memory event. Operation evidence cannot be silently evicted; until an archive/export authority exists, capacity pressure must preserve evidence and eventually backpressure before a new side effect.

See `records/B3_5_A1_TYPED_DECISION_EVENT_PORTS_2026-12-06.md` for the accepted implementation boundary.
