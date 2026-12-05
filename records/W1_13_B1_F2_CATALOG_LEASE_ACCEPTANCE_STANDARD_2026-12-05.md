# W1.13-B1 F2 — Catalog Publication Lease Handoff Acceptance Standard

**Status:** ACCEPTED — PURE + GOLDEN 11 PASSED; DISPOSABLE-VM INTEGRATION 10 PASSED; STATIC/API/CALL-SITE REVIEW COMPLETE
**Date:** 2026-12-05  
**Source audit:** `research/MAINSPACE_B1_CATALOG_PUBLICATION_OWNERSHIP_AUDIT_2026-12-05.md`  
**Scope:** Temporary CAS root-lease ownership from graph catalog publication through ApplicationRegistry durable snapshot publication.

## 1. Normative basis

The observed publication/retention race and required ownership protocol are defined by the source audit above. This standard is normative for implementation and integration tests. It does not authorize running filesystem tests on the daily host.

## 2. Invariants and pass/fail criteria

| ID | Invariant | PASS condition | FAIL condition |
|---|---|---|---|
| F2-C1 | Publication lease acquired before barrier release | `CASGraphCatalog.publish()` acquires a shared root lease before exiting the shared CAS write transaction. | Any interval exists after publish barrier release and before a lease/pin protects the root. |
| F2-C2 | Publication handle owns lease | Returned catalog object owns the publication lease and provides idempotent close/context-manager release. | Lease is detached from caller lifetime, cannot be explicitly released, or close releases unrelated runtime lease. |
| F2-C3 | Registry lease begins before resolution | `register_version()` acquires a temporary root lease before catalog open/resolve. | Catalog resolution occurs before Registry has its own retention lease. |
| F2-C4 | Registry handoff completion | Temporary Registry lease remains held through Registry snapshot persistent pin and pointer replacement; it is released after successful publication or failure cleanup. | Lease released before new registry root is durably pinned/pointer published. |
| F2-C5 | GC exclusion | Competing GC cannot remove catalog root/shards while either publication or Registry temporary lease is active. | GC removes any reached catalog object during active lease. |
| F2-C6 | Abandonment and process exit | Closing/abandoning publication handle or terminating publisher process releases temporary lease; unregistered catalog becomes collectible. | Temporary lease leaks indefinitely after close/process exit. |
| F2-C7 | Fail-closed registration | Missing/corrupt catalog cannot publish a Registry version. | Registry pointer advances despite missing or invalid catalog metadata. |
| F2-C8 | Failure compensation | Pointer-publication failure releases Registry temporary lease, compensates new Registry root pin, and leaves caller publication lease valid until caller closes it. | Root pin or lease leaks, or catalog becomes collectible before caller releases ownership. |
| F2-C9 | Idempotency | Exact repeated application/version registration remains idempotent and releases all temporary leases; payload mismatch remains rejected. | Retry creates duplicate versions, leaks leases or accepts changed payload. |
| F2-C10 | Lock order and bounded completion | Publication → lease, Registry → CAS pin/pointer, and GC paths complete under bounded test timeouts without lock upgrade/deadlock. | Deadlock, unbounded wait or shared-to-exclusive lock upgrade. |
| F2-C11 | Serialized compatibility | Graph catalog /1, Registry /1 read, Registry /2 write, node identity and plan hashes remain unchanged. | Any valid serialized format or hash changes without a new version. |
| F2-C12 | Test environment | Real flock/fsync/rename/GC/process tests run only on a separately approved disposable isolated target. | Any such test runs on the daily host or without explicit target approval. |

## 3. Required integration matrix

The required tests are enumerated in `research/MAINSPACE_B1_CATALOG_PUBLICATION_OWNERSHIP_AUDIT_2026-12-05.md` section 5:

1. publication lease blocks competing GC;
2. Registry handoff retains catalog after publication lease release;
3. Registry temporary lease spans catalog resolution and pointer publication;
4. abandoned publication becomes collectible after close;
5. publisher process exit releases lease;
6. missing/corrupt catalog fails closed;
7. pointer publication failure compensates Registry pin while publication lease remains;
8. exact retry is idempotent and releases leases;
9. lock order and bounded completion.

## 4. Current implementation progress

- `CASGraphCatalog.publish()` now acquires a publication-owned root lease before leaving the shared CAS write transaction; the returned catalog exposes idempotent `close()` and context-manager release.
- `ApplicationRegistry.register_version()` now acquires a separate temporary root lease before catalog resolution and holds it through Registry snapshot pin + pointer replacement; acquisition failure fails closed.
- Existing filesystem-backed tests now explicitly close publication handles after Registry/Runtime/persistent-root handoff or after their read-only assertions. These tests are syntax-compiled only and are not executed on the daily host.
- New pure contract tests: `tests/test_graph_catalog_lease_contract.py`, **7 passed**.
- Static/API/call-site review is recorded in `records/W1_13_B1_F2_STATIC_API_CALLSITE_REVIEW_2026-12-06.md`; production and test publication call sites were audited, and explicit publication-handle closes were added where ownership transfers or assertions finish.
- The pure fake-store contract + pure golden compatibility subset passed together: **11 passed in 0.06s**. This includes seven fake-store lease tests and four serialization/API golden tests; it performs no filesystem/GC/process I/O.
- Dedicated real-CAS integration cases I1/I3/I4/I5/I6/I7/I9 plus selected I2/I8 tests executed in the separately approved QEMU/KVM disposable guest: 10 passed in 0.47s. Exact node IDs, source snapshot, containment profile, preparation deviations and console evidence are in records/W1_13_B1_F2_DISPOSABLE_VM_EXECUTION_2026-12-06.md. I3 proves the Registry temporary lease alone protects the root during a competing GC sweep; I5 proves process-exit lease release; I6 proves corrupt-shard fail-closed behavior and subsequent collection; I7 proves real CAS pin compensation after injected pointer-write failure. Pure fake-store + golden subset reran: 11 passed in 0.06s.

## 5. Acceptance decision

**F2 is ACCEPTED for the scoped Linux CAS flock/GC/Registry publication and process-lifetime lease handoff behavior.** F2-C1 through F2-C10 passed the implementation, pure-contract and ten-test disposable-VM matrix; F2-C11 passed the four pure golden fixtures; F2-C12 passed the approved isolated-target boundary. The seven fake-store lease tests plus four golden fixtures passed again (11 passed in 0.06s). The ten real-CAS/GC/process integration tests passed in the disposable guest (10 passed in 0.47s). See records/W1_13_B1_F2_DISPOSABLE_VM_EXECUTION_2026-12-06.md.

This acceptance does not establish durable leases, storage-side fencing, WAL/fsync crash recovery, torn-write recovery, general filesystem race freedom, L5 isolation or hardware safety. W1.11-G2/W2.16 remains a separate gate.

B1 module extraction remains blocked by F6 persisted malformed/valid catalog fixtures and final importer/public compatibility gates. F3-C6 raw/chunk blob path coverage has since been accepted within its separate four-test disposable-VM scope. F2 acceptance does not by itself authorize extraction.
