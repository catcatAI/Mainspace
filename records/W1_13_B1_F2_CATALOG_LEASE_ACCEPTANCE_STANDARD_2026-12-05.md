# W1.13-B1 F2 — Catalog Publication Lease Handoff Acceptance Standard

**Status:** SPECIFIED — IMPLEMENTATION AND TESTS NOT STARTED  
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

## 4. Acceptance decision

F2 is ACCEPTED only when F2-C1 through F2-C12 pass, including the complete disposable-target integration matrix. Pure in-memory tests alone cannot close F2.

B1 module extraction remains blocked until F2 is accepted or the master plan explicitly records a reviewed alternative with equivalent safety.
