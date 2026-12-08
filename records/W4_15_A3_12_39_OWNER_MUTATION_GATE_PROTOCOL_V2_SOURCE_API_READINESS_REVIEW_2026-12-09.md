# W4.15-A3.12.39 — OwnerMutationGate Protocol v2 Source/API Readiness Review

**Status:** ACCEPTED — static source/API review; Protocol v2 and Gate close-quiescence NOT READY  
**Date:** 2026-12-09

## Reviewed

- runtime/owner_mutation.py
- runtime/composition_freshness.py
- runtime/compositor_domain.py and exact Gate injection references in compositor owners
- tests/test_owner_mutation.py
- tests/test_composition_freshness.py
- docs/OWNER_MUTATION_GATE_PROTOCOL.md
- docs/APP_INSTANCE_FRAME_SOURCE_CAPABILITY_AND_GATE_PROTOCOL.md
- Graph mandatory-drain and close_all contracts

## Findings

1. Normative v2 signature already exists in A3.12.19: hold() -> ContextManager[OwnerMutationGateProtocol], mandatory(intent: Hashable) -> ContextManager[bool], deadline_exceeded() -> bool. Current Protocol omits mandatory() and leaves hold() untyped.
2. Concrete Gate implements both context managers and cooperative deadline semantics. Its generator Iterator annotations under contextmanager are not the same raw annotation shape as the Protocol's caller-facing ContextManager; do not force those raw annotations to match.
3. No current Runtime/test Python source consumes/imports OwnerMutationGateProtocol; future Graph/Frame consumers are documented only. Compositor paths inject/use the concrete Gate and legacy composition_freshness names are exact object re-exports.
4. Confirmed GATE-QUIESCE-01: duplicate mandatory callers wait on the Condition but have no separately tracked waiter/caller accounting. After the leader removes its intent and notifies, close() can win the Condition race, observe no holder/queue/intent and transition CLOSED before the duplicate waiter wakes. The duplicate branch does not re-check CLOSED and can return False after closure, while the owner may still need to inspect/retry its exact receipt.
5. Confirmed GATE-QUIESCE-02: mandatory capacity waiters also lack explicit waiter accounting. Their loop re-checks CLOSED and raises, but close/quiescence still relies on scheduling once capacity is released.
6. execute=False remains only a coalescing outcome, never a receipt. Graph owns exact receipt inspection/retry. Do not add Graph state to Gate.
7. Stable Graph intent tuples satisfy stable hash/equality; generic API contract should require hash/equality to remain stable while outstanding.
8. close() remains composition-root owned. Do not add begin_draining() or close() to Graph's structural Protocol; do not add speculative public telemetry/receipt API.

## Future exact allowlist after A3.12.40

- runtime/owner_mutation.py
- tests/test_owner_mutation.py
- tests/test_composition_freshness.py
- docs/OWNER_MUTATION_GATE_PROTOCOL.md
- docs/APP_INSTANCE_FRAME_SOURCE_CAPABILITY_AND_GATE_PROTOCOL.md
- one dated acceptance record

Graph, FramePublicationAuthority, compositor owner integration, production assembly, native probe and E0 remain excluded.

## Validation / boundaries

- Documentation-only; no tests, py_compile, type-checker install, Runtime/test edits or E0.
- No numeric capacities or new public telemetry selected.
- No commit/push.
