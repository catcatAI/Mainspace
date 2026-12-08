# W4.15-A3.12.40 — OwnerMutationGate Mandatory Waiter / Close Quiescence Contract Reconciliation

**Status:** ACCEPTED — documentation-only contract reconciliation; Runtime/test implementation remains NOT READY  
**Date:** 2026-12-09

## Reviewed

- runtime/owner_mutation.py mandatory admission, duplicate coalescing, context manager and close paths
- tests/test_owner_mutation.py
- runtime/composition_freshness.py exact compatibility re-exports
- docs/OWNER_MUTATION_GATE_PROTOCOL.md
- docs/APP_INSTANCE_FRAME_SOURCE_CAPABILITY_AND_GATE_PROTOCOL.md
- docs/BOUNDED_INVOKE_COMPLETION_RECEIPT_AND_MANDATORY_DRAIN_PROTOCOL.md
- docs/GRAPH_APPLICATION_LIFECYCLE_GATE_PHASE_CONTRACT.md

## Accepted decisions

1. Keep the structural Protocol v2 exactly hold() -> ContextManager[OwnerMutationGateProtocol], mandatory(intent: Hashable) -> ContextManager[bool], deadline_exceeded() -> bool. Do not expose close/drain/private locks/receipts/telemetry.
2. Distinguish mandatory_admissions (accepted admission attempts through their linearized outcome) from mandatory_contexts (public mandatory context scopes through caller-body exit).
3. Track duplicate joiners and capacity waiters with admission accounting under the same Condition. Track mandatory() context bodies—including execute=False receipt inspection—with a separate context-scope count.
4. Unique ticket handoff must be represented by queue/holder before admission count drops. Duplicate outcome remains counted until its exact ticket disappears and its result is linearized. Capacity waiter remains counted until ticket handoff or rejection.
5. close() remains nonblocking/fail-closed. Under one Condition critical section it transitions DRAINING→CLOSED only if holder, ordinary queue, mandatory queue, intent map, admission count and context-scope count are all empty/zero. Otherwise it raises and remains DRAINING; composition root retries after owner quiescence.
6. Graph owns exact receipts. execute=False remains no mutation/no acknowledgement; Graph checks its receipt inside the mandatory context and retries the same key in a new context if pending. Graph close_all QUIESCENT proof remains necessary before root closes Gate.
7. Intent hash/equality must remain stable for the entire outstanding lifetime; mutable-hash keys unsupported.
8. Deterministic tests use a test-local Condition proxy wrapping a real Condition to coordinate wait/notify interleavings. No production waiter telemetry, callback hook, second queue or test-only runtime adapter.
9. Keep capacities unchanged; no profile measurement or new numeric cap.

## Exact next implementation allowlist

- runtime/owner_mutation.py
- tests/test_owner_mutation.py
- tests/test_composition_freshness.py
- docs/OWNER_MUTATION_GATE_PROTOCOL.md
- docs/APP_INSTANCE_FRAME_SOURCE_CAPABILITY_AND_GATE_PROTOCOL.md
- one dated acceptance record

No Graph, FramePublicationAuthority, compositor integration, assembly root, native probe, E0, hardware or numeric capacity changes.

## Validation and boundaries

- Documentation-only; no Runtime/Test source changes, tests, py_compile, package install, stress, benchmark or E0.
- No commit/push.
