# W4.15-A3.12.21 — Bounded INVOKE Completion Receipt & Coalesced Mandatory Drain Protocol

**Disposition:** ACCEPTED — documentation-only concurrency protocol; Runtime implementation NOT READY.  
**Date:** 2026-12-08

## Completed
- Added docs/BOUNDED_INVOKE_COMPLETION_RECEIPT_AND_MANDATORY_DRAIN_PROTOCOL.md.
- Defined one immutable admission receipt and one terminal completion receipt per accepted INVOKE.
- Defined one per-instance bounded owner inbox/ledger; no per-invocation Gate intent and no second unbounded queue.
- Clarified that mandatory execute=False is only a coalescing outcome, never proof this caller's receipt was applied. Exact receipt callers re-check and retry until acknowledged.
- Defined pre-reserved completion slots, exact-once inflight decrement, bounded drain batches, STOP/failure priority, close_all barrier/drain and race matrix.
- Preserved Gate/Condition/callback lock boundaries and DRAINING mandatory completion behavior.

## Source facts reconciled
- OwnerMutationGate.acquire_mandatory() waits for the existing same-key intent to disappear and then returns False. The duplicate caller does not execute owner mutation.
- GraphApplicationSupervisor.invoke() currently increments inflight before dispatcher and decrements directly in success/exception paths under Condition; it has no per-call receipt/slot or profile-defined in-flight cap.
- stop() waits for inflight and close_all() currently sets _closed then stops instances sequentially.
- The A3.12.17 single per-instance intent therefore needs a drain-service contract, not direct one-completion-per-intent mapping.

## Unresolved / NOT READY
- No numeric per-instance in-flight cap or drain batch was invented. Both must come from the measured versioned aggregate resource profile.
- Dispatcher calls that never return cannot be safely completed by timeout; cancellation/termination requires a separate cooperative contract.
- Exact receipt Runtime API, per-instance obligation representation, canonical AppInstanceRef, lifecycle tokens, atomic close_all barrier, shared Gate root and FramePublicationAuthority remain absent.
- No Runtime/test allowlist is issued.

## Validation and boundary
- Documentation-only; no Runtime/tests changed; no pytest/py_compile.
- git diff --check and Markdown relative-link audit: PASS, 0 broken links.
- No E0, VM, kernel, device, driver, firmware, display, GPU, audio or hardware.
- No commit/push/reset/rebase/checkout/clean/history rewrite.

## Next
**W4.15-A3.12.22 — Graph Lifecycle Drain/STOP/close_all State-Machine Reconciliation (documentation-only).** Reconcile receipt drain with STARTING cancellation, STOP ownership, close_claimed/close callback completion, failure precedence and close_all barrier. Freeze terminal receipts and prove no deadlock/lost wake-up before any Runtime allowlist.
