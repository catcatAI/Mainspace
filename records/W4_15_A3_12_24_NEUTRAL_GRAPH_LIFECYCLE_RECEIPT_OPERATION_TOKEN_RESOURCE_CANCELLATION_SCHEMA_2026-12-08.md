# W4.15-A3.12.24 — Neutral Graph Lifecycle Receipt / Operation-Token Schema and Bounded Resource-Cancellation Contract

**Date:** 2026-12-08  
**Status:** ACCEPTED — documentation-only schema freeze; Runtime NOT READY

## Objective

Freeze the neutral, versioned contracts for Graph lifecycle operation tokens, immutable receipts, per-instance bounded ledger, owner-wide close_all barrier, measured resource profile and cooperative callback cancellation. Resolve schema ambiguities exposed by A3.12.23 without inventing numeric limits or implementing Runtime.

## Work performed

Created `docs/GRAPH_LIFECYCLE_RECEIPT_OPERATION_TOKEN_AND_RESOURCE_CANCELLATION_SCHEMA.md`, covering:

1. Sole ownership of canonical AppInstanceRef, lifecycle tokens, INVOKE ledger, STOP/close receipts and close_all barrier.
2. Common versioning, identity, uint64 monotonic sequence, idempotency and conflict rules.
3. START, INVOKE, STOP, close-claim, close-completion and owner-wide close_all receipt schemas.
4. One bounded per-instance transition ledger with fixed typed slots; no unbounded secondary queue.
5. Required measured GraphLifecycleResourceProfile fields, tied to the shared aggregate resource profile.
6. Explicit cooperative cancellation and callback termination requirements. Timeout cannot fabricate completion, decrement inflight or release resources.
7. Gate → Graph Condition lock order, external callback/wait boundaries and phase invariants.
8. Minimal acyclic dependency order and a separate Runtime readiness gate.

## Key decision

The schema is accepted, but Graph Runtime remains **NOT READY**. In particular, no numeric max_inflight_per_instance, drain batch, memory, diagnostics or callback-time limits are selected. A3.12.23's concrete START cancellation race is closed at the contract level by requiring the cancellation path to reserve the unique close claim before releasing the owner transition; a competing STOP must observe and await that exact claim/receipt and cannot publish STOPPED while the callback is still running.

## Validation

- Documentation-only changes; no Runtime or test files changed.
- No tests or py_compile executed.
- git diff --check: required.
- Relative Markdown link audit: required for changed documentation.
- Master plan must retain exactly one **NEXT CANDIDATE** line.
- No commit or push.

## Explicit exclusions

No Graph/Gate Runtime implementation, no test allowlist, no numeric resource caps, no production assembly root, no FramePublicationAuthority, no E0, persistence, IPC, VM, kernel, devices, drivers, firmware, GPU/display/audio backend or hardware.
