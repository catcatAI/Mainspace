# W4.15-A3.12.29 — Graph Callback Observation Bounded-Buffer / Loss-Accounting Design

**Date:** 2026-12-08
**Status:** ACCEPTED — documentation/design only; implementation NOT READY

## Objective

Resolve A3.12.28's observer non-blocking and loss-accounting gaps without relying on arbitrary external Python callbacks, unbounded queues, or a second lifecycle authority.

## Work performed

Created docs/GRAPH_CALLBACK_OBSERVATION_BOUNDED_BUFFER_AND_LOSS_ACCOUNTING_DESIGN.md. It defines:

1. A fixed-capacity preallocated Graph-local multi-producer/single-drainer ring.
2. Producer-side non-blocking lock acquisition; lock contention and ring-full conditions drop the event rather than wait or overwrite unread slots.
3. Host/probe draining in bounded batches outside Graph Condition, Gate and all callback paths; no I/O or host callbacks while the ring lock is held.
4. Fixed-shape scalar event slots with no callback arguments/results, exception messages/tracebacks, application references or arbitrary serialization.
5. Independent saturating atomic loss accounting so event loss remains observable even when the ring lock is unavailable.
6. Explicit evidence-incomplete rules for loss, counter failure/overflow, missing event pairs, sequence gaps and incomplete drain.
7. Disabled fast path with no clock reads, IDs, event allocation or buffer access.
8. Required focused tests for concurrency, transparency, overflow, loss accounting, shutdown and target/provider failure.

## Source/dependency finding

The repository's pyproject.toml declares Python >=3.11 and no project dependency. Source search found no existing AtomicCounter/fetch_add/compare_exchange/libatomic abstraction. A portable Python-level atomic integer is not part of the declared project contract.

The design therefore refuses to assume GIL behavior, bytecode atomicity, itertools.count(), threading.Event or a second Python lock is a non-blocking atomic counter. A target-specific native/extension atomic provider (or separately reviewed equivalent) is a prerequisite. Provider ABI, memory ordering, saturation and failure behavior must be validated against the eventual isolated target. If unavailable, observation is unavailable and evidence remains incomplete.

## Decision

The ring architecture is accepted as a design. No numeric ring capacity, event size budget, drop-rate threshold or target-specific atomic provider is selected. Implementation is NOT READY and no Runtime/test allowlist is issued.

No Runtime/test changes, tests/py_compile, benchmarks/stress/memory-pressure/callback-hang experiments, host instrumentation, target provisioning, Graph/Gate integration, VM/kernel/device/driver/firmware/hardware work, commit or push occurred.

**Next candidate:** W4.15-A3.12.30 — Callback Observation Atomic-Loss-Primitive / Target Compatibility Source Review (PROPOSED; documentation-only). Review available target-compatible atomic providers and exact build/ABI constraints, compare native dependency versus bounded pre-registered producer slots, and freeze an implementable loss-accounting seam without assuming the GIL. Do not implement or measure before that review.
