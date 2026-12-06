# W4.13-A2 — Pure In-memory InputRouter Owner Scope Acceptance

**Date:** 2026-12-07  
**Decision:** ACCEPTED — static scope and exact allowlist  
**Implementation status:** NOT STARTED (A2.1 next)  
**Hardware/backend:** NOT AUTHORIZED  
**Commit/push:** None

## Reviewed evidence

Inspected input/1 contract and tests, legacy runtime/inputrouting.py and tests/test_inputrouting.py, W4.10a §5.1 routing transaction, spatial_contracts.py, FocusPolicy, DisplayMappingProvider, ShellCompositionCoordinator and owner matrix.

Confirmed:
- FocusPolicy is sole keyboard-focus owner and provides snapshot().
- DisplayMappingProvider publishes exact mapping identity/generation/revision.
- ShellCompositionCoordinator publishes Shell composition and FocusScope snapshots.
- No canonical generic interaction-hit-owner reference or hit-test API was found in the current shared spatial contract.
- Legacy InputRouter mutates DisplayBroker focus, uses one global surface grab, wall-clock timestamps and silent deque(maxlen) eviction; it is not reusable as canonical owner.

## Decisions

1. A2 owner owns provider/device/seat generation state, event sequence/replay receipts, bounded ingress/delivery queues, stream cancellation, capture lease bookkeeping and immutable delivery intents only.
2. A2 does not perform hit testing or query concrete owners. It consumes a typed injected InputRoutingDecision; A3 owns cross-owner adapters and coherent source-snapshot decisions.
3. Capture is per pointer stream and binds target owner/generation, DisplayMapping identity/generation and Shell scope identity/generation. Capture is only stored after a typed grant and never applies to wheel/keyboard/text/other pointers.
4. Keyboard/text routing uses a FocusPolicy-derived exact target; A2 never changes focus.
5. No cross-owner atomic snapshot exists. Inconsistent or stale source bundles must defer/reject; no mixed-generation fallback.
6. Queue overflow is explicit; only same-stream/same-mapping/same-target pointer MOVE may coalesce. Critical transitions are never silently lost.
7. Text/IME and text-bearing fingerprints remain sensitive; no diagnostic export without Privacy/Consent authority.
8. A2 is fake-provider, deterministic, bounded and in-process only. No threads, workers, I/O, IPC or platform calls.

## Exact allowlist

- New runtime/input_router.py
- New tests/test_input_router.py
- A2 scope/acceptance documentation and project status/index/plan updates only

No changes to input_contracts.py, spatial_contracts.py, legacy InputRouter, existing owner implementations, platform/hardware backends or device services.

## Validation

Static inspection only; no runtime/tests changed or executed. No pytest/py_compile was needed. Documentation integrity checked with git diff --check.

## Next

W4.13-A2.1 — implement the bounded pure in-memory InputRouter owner and deterministic fake-provider tests under the exact allowlist. A3 adapters remain separately gated; W6.1-R1 Input source research must be completed/reviewed before A3 adapter scope.


## Subsequent progress (after this historical scope decision)

A2.1 was subsequently implemented and ACCEPTED; W6.1-R1 Input source research was subsequently ACCEPTED as a generic upstream evidence baseline. The current next slice is W4.13-A3.0 static adapter scope review. See `records/W4_13_A2_1_INPUT_ROUTER_IMPLEMENTATION_ACCEPTANCE_2026-12-07.md`, `records/W6_1_R1_INPUT_SOURCE_RESEARCH_ACCEPTANCE_2026-12-07.md` and the master plan.
