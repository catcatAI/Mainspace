# System Autosave & Periodic Checkpoint Policy

**Status:** ARCHITECTURE REQUIREMENT — PROPOSED / UNSCHEDULED; no durable implementation authorized  
**Date:** 2026-12-08  
**Owner:** W2.21; depends on W1.11-G2 and W2.16 durable storage gates.

## 1. Purpose

Mainspace periodically persists recoverable system/work state from the active RAM-resident environment to durable storage. This is a system checkpoint policy, not virtual-memory swap and not a raw RAM dump. A successful checkpoint means the selected backend met its durability contract; a process-buffer write or temporary-file rename alone is insufficient.

## 2. Ordinary-mode interval

- Automatic periodic checkpointing is enabled by default.
- **Default: 30 minutes.**
- Ordinary settings allow any validated whole-minute interval from **10 to 60 minutes**.
- Schedule relative to the last successfully published durable checkpoint, not the last attempt.
- Show last successful checkpoint, next scheduled time, dirty/pending state and failure reason.

Thirty minutes is the proposed product default, not a measured optimum. Workload, endurance, write amplification and recovery objectives still require evaluation.

## 3. Expert-mode interval

Expert mode may expose custom intervals outside 10–60 minutes and advanced owner, retention, journal and resource-budget settings. Values must remain inside a validated platform profile covering interval bounds/granularity, checkpoint size/duration, write bandwidth, endurance, owner consistency, concurrency and backend recovery guarantees.

No universal expert minimum/maximum is selected. Unsafe values are rejected with an explanation, not silently clamped. Expert mode does not bypass integrity, authorization, retention, resource or recovery invariants.

## 4. What is saved

Checkpoint participants save logical, versioned, owner-owned state: system configuration and committed service state; application package/Registry version references; supported app resume/workspace state; user documents through their own durable file/object transactions; Personal AI canonical context under exact PersonalPairRef; durable task progress; resource/catalog roots and schema references.

Do not copy raw RAM as portable state: addresses/pointers, allocator internals, locks, stacks/registers, scheduler internals, in-flight DMA/GPU commands, arbitrary device handles and reconstructable caches are excluded. Swap/pagefile/zram manage page residency/reclaim; they are not application/system checkpoints.

## 5. Save triggers

1. **Periodic:** checkpoint dirty eligible owners at the configured interval.
2. **Durable user-data commit:** important document/file/database changes use their durable transaction contract; do not wait for the timer.
3. **Critical system change:** security policy, boot/recovery metadata and package/Registry publication use their own durable commit boundary.
4. **Lifecycle boundary:** before orderly shutdown/reboot/update when a consistent recovery point is required.
5. **Explicit request:** manual save/checkpoint action where supported.

Periodic checkpointing is a consistency/recovery point, not the maximum data-loss window for data whose owner promises immediate durable commit. Apps that keep unsaved edits only in volatile memory and do not implement checkpoint/resume can still lose them; UI must say so.

## 6. Transaction and failure rules

Capture exact owner identity/schema/revision vector; owners provide immutable bounded snapshots or durable object references. Validate owner/schema/length/dependencies/authorization/hash. Stage a new generation, satisfy backend flush/barrier and read-back semantics, atomically publish the root, and retain the previous verified generation until the new one passes recovery validation. Advance last-success time and reclaim journal prefixes only after durable publication.

One system-wide checkpoint at a time; timer ticks coalesce. Snapshot preparation is bounded; slow I/O/hash/serialization run outside owner locks. Checkpoint I/O follows OS-critical / Presentation-continuity / ordinary-app priority. Failure does not reset the deadline; retry uses bounded backoff. Never overwrite the only known-good generation.

| Failure | Required behavior |
|---|---|
| Stale/unavailable owner snapshot | Reject or omit only if criticality policy permits |
| Capacity exhausted | Preserve previous checkpoint; report failure |
| Write/flush uncertain | Reconcile by durable transaction identity before retry |
| Hash/schema/owner mismatch | Fail closed |
| Crash during staging | Ignore incomplete candidate |
| Power loss | Restore last verified durable generation + valid committed journal; assume volatile RAM lost |
| Repeated failures | Expose persistence-degraded state |

## 7. Integration and maturity

W2.17 owns page residency/reclaim, not application logical state. W2.18 accounts checkpoint budgets. W1.11-G2 and W2.16 provide durable leases/fencing, WAL, flush/barrier, atomic root publication, torn-write and uncertain-commit recovery. W3.2/W3.3/W3.9 own CAS/Registry roots and multi-process recovery; W3.10 lifecycle; W5.0 canonical AI context.

runtime/journal.py and runtime/supervisor.py checkpoint paths, and runtime/resmgr_recovery.py in-memory model, do not prove system-wide crash-safe durability. This is a policy proposal only; no Runtime scheduler/timer, disk write, filesystem/swap operation, VM, kernel, driver or hardware test is authorized.

