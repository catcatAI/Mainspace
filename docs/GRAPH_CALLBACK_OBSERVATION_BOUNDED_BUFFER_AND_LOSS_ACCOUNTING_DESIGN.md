# Graph Callback Observation — Bounded Buffer & Loss-Accounting Design

**Work item:** W4.15-A3.12.29
**Status:** ACCEPTED — design only; implementation NOT READY
**Date:** 2026-12-08

## 1. Purpose

Resolve the A3.12.28 finding that an arbitrary injected Python observer cannot be proven non-blocking. Replace callback-to-host observer calls with a Graph-local bounded evidence buffer. The callback path writes fixed-shape records only; the host/probe drains records later, outside Graph lifecycle execution.

This buffer is diagnostic only. It is not a lifecycle ledger, operation-token store, completion receipt, cancellation channel, resource owner, or Gate.

## 2. Selected architecture

Use one fixed-capacity, preallocated multi-producer/single-drainer ring owned by a Graph-local observation component.

- Producers are Graph callback call sites: FACTORY, DISPATCHER and all four application CLOSE call sites.
- One host/probe drainer reads batches outside Graph Condition and outside OwnerMutationGate.
- The buffer has a fixed number of slots established at construction. It never grows and never retains arbitrary Python objects.
- A producer attempts the ring's producer lock with non-blocking acquisition. If the lock is busy or the ring is full, the event is dropped immediately; callback execution never waits for the drainer or another producer.
- When the producer lock is acquired, the producer writes one bounded record into a preallocated slot, advances the write cursor and releases the lock before returning to the callback.
- The drainer may wait for the ring lock because it is not on the application callback path. It copies a bounded batch into immutable export records, advances the read cursor and releases the lock before serialization, disk I/O, network activity or host callbacks.
- No callback arguments, return values, exception objects, tracebacks, application references, runtime handles or mutable owner objects are stored in a slot.

The producer lock is used only for a short fixed-field slot write. It is never held while invoking the application, calling Graph lifecycle methods, reading owner snapshots, serializing, or draining artifacts.

## 3. Loss accounting is a separate atomic primitive

A dropped event must be observable even when the ring lock is unavailable. Therefore loss accounting cannot use the ring lock and cannot silently rely on a second blocking Python lock.

The required primitive is a target-validated saturating atomic unsigned counter with:
- non-blocking fetch-add semantics;
- no wraparound;
- a fixed maximum (uint64);
- an independently readable snapshot;
- an explicit saturated/overflow state;
- defined memory ordering for concurrent producers and the drainer.

The project currently declares Python >=3.11 and has no declared dependency or existing source abstraction for an atomic counter. The Python language/runtime contract does not provide a portable general-purpose atomic integer API suitable for this requirement. Do not assume that the GIL, bytecode execution, itertools.count(), a normal integer increment, threading.Event, or a second threading.Lock is a portable substitute.

Consequently:
- the design requires a target-specific native/extension atomic provider or another independently reviewed implementation with equivalent semantics;
- provider identity, ABI/build, memory ordering, contention behavior and failure mode must be recorded in the target manifest;
- if the provider is unavailable or cannot be validated, the observation buffer is unavailable and the run is evidence-incomplete;
- no fallback may block the callback path or report zero loss when loss accounting itself failed.

The counter saturates rather than wraps. Once saturated, the exported loss state is UNKNOWN/OVERFLOW and the run cannot support a quantitative event-loss claim or production profile.

## 4. Fixed-shape event slot

A slot contains only bounded scalar/fixed-width fields:
- schema version;
- event kind: BEGIN or END;
- callback kind: FACTORY, DISPATCHER or CLOSE;
- run-local observation ID (fixed-width opaque value);
- callback correlation ID (fixed-width opaque value);
- existing opaque instance correlation where available; no AppInstanceRef is created;
- monotonic timestamp in nanoseconds;
- bounded outcome enum for END only: RETURNED or RAISED;
- bounded exception-class code, not exception message or traceback;
- producer thread identifier in a fixed-width representation.

No string formatting, arbitrary repr(), payload hashing, JSON serialization, or user callback is permitted on the producer path. If a source value cannot be represented in the fixed-width schema, omit it and set a bounded metadata-omitted flag.

The ring has monotonically advancing logical read/write sequence values. Slot reuse is allowed only after the drainer has copied the slot and advanced the read cursor. A producer must never overwrite an unread event. Full ring means drop and increment the independent loss counter.

## 5. Producer and drainer protocol

### 5.1 Producer

1. If observation is disabled, return immediately before reading a clock, allocating IDs/events, or touching the buffer.
2. Construct the minimum bounded scalar record for the current callback boundary.
3. Attempt non-blocking producer-lock acquisition.
4. If lock acquisition fails, increment the independent atomic loss counter and return.
5. If the ring is full, release the ring lock, increment the independent atomic loss counter and return.
6. Write the fixed fields to the next preallocated slot; publish the slot before advancing the visible write cursor.
7. Release the ring lock and return to the original callback path.

The producer does not wait, retry, allocate a secondary queue, invoke the drainer, or mutate lifecycle state.

### 5.2 Drainer

1. Drain only from a host/probe-controlled context, never from inside a Graph callback or while holding Graph Condition/Gate.
2. Acquire the ring lock, copy at most the caller-requested bounded batch, advance read cursor and release the lock.
3. Read the independent atomic loss snapshot.
4. Convert copied records to immutable export objects after releasing the ring lock.
5. Perform serialization and artifact I/O only after the lock is released.
6. Preserve sequence gaps and loss snapshots; never fabricate missing BEGIN/END pairs.

Drainer batch size and ring capacity are versioned profile inputs, not guessed constants. Until a measured aggregate profile exists, no production capacity is selected.

## 6. Evidence completeness

A run is incomplete if any of the following occurs:
- the atomic provider is absent, fails, overflows or cannot be read;
- the loss counter is non-zero;
- a sequence gap exists without a reconciled loss record;
- a callback has BEGIN without END or END without BEGIN;
- an event slot is malformed or schema-incompatible;
- the ring is reset/reused without preserving the prior run's loss and sequence summary;
- the target or process terminates before final drain and summary capture.

An END event still proves only that the callback invocation returned or raised to its caller. It is not a resource-handoff acknowledgement and cannot settle Graph inflight, STOPPED, QUIESCENT, capability revocation or Gate closure.

## 7. Failure and shutdown semantics

- Buffer full/contention: drop event, increment atomic loss counter, continue callback unchanged.
- Atomic counter unavailable/failure: mark evidence unavailable; do not block or claim zero loss.
- Drainer failure: stop exporting; retain only the bounded in-memory ring until target teardown; do not affect Graph lifecycle.
- Process/target termination: any undrained records are lost; the run is incomplete.
- Shutdown: Graph does not wait for the drainer and does not keep callbacks alive for telemetry. The probe must explicitly drain before normal target teardown if complete evidence is required.
- No observer failure may change application callback result, exception, close precedence, lifecycle state or resource release.

## 8. Required tests before implementation acceptance

A later exact allowlist must cover:
- disabled path performs no clock/ID/event/buffer operation;
- all six callback call sites emit correctly paired observations when enabled;
- callback return values and exact exception propagation remain unchanged;
- observer/buffer failures cannot mask callback outcomes;
- producer lock contention returns without waiting and increments loss;
- full ring drops without overwriting unread slots;
- concurrent producers preserve slot integrity and monotonic sequence semantics;
- drainer copies only bounded batches and performs no I/O under the ring lock;
- atomic counter saturation, read consistency, provider failure and unsupported-target behavior;
- event loss, missing pair, sequence gap and incomplete-drain classification;
- shutdown with pending observations does not block Graph close or Gate lifecycle.

No test is run or implementation allowlist issued in this design phase.

## 9. Disposition and exclusions

A3.12.29 freezes the bounded ring architecture and makes the atomic loss-accounting dependency explicit. Implementation remains NOT READY until a target-validated atomic provider and exact resource profile are available.

No Runtime/test changes, py_compile, tests, benchmarks, stress, memory-pressure or callback-hang experiments; no numeric capacities, target provisioning, Graph/Gate integration, VM/kernel/device/driver/firmware/hardware operations, commit or push.
