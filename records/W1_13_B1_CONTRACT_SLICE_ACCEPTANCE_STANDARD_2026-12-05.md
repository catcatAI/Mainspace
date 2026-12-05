# W1.13-B1 Graph Contract Slice — Acceptance Standard

**Status:** ACCEPTED FOR THIS CONTRACT SLICE ONLY  
**Date:** 2026-12-05  
**Scope:** F1 GraphMetadataProvider contract, F6 graph-catalog validation, F10 canonical codec extraction.  
**Explicit non-scope:** package extraction, CAS filesystem behavior, flock/lease/GC lifecycle, ApplicationRegistry persistence, bounded artifact reads, hardware/kernel isolation.

## 1. Normative acceptance basis

The acceptance basis is the observed pre-change source behavior and persisted format contract documented in:

- `research/MAINSPACE_B1_GRAPH_NATIVE_BOUNDARY_AUDIT_2026-12-05.md`
- `records/W1_13_B1_RISK_DISPOSITION_2026-12-05.md`

This slice must preserve every valid pre-existing graph node identity, execution-plan hash, graph-catalog /1 canonical byte sequence, and public import path. It may reject malformed catalog metadata that was previously accepted accidentally.

## 2. Invariants and pass/fail criteria

| ID | Invariant | PASS condition | FAIL condition |
|---|---|---|---|
| B1-C1 | Metadata provider contract | GraphMetadataProvider names acquire_lease() and resolve_deferred(); GraphRootLease names close(); ExecutionPlan metadata_provider is typed against the provider; CASGraphCatalog explicitly implements it. | Any runtime dependency remains undocumented or catalog no longer satisfies the declared interface. |
| B1-C2 | Lease semantics not overstated | Protocol describes a software lifetime contract only; no claim of durable lease, cross-process fencing or kernel isolation. | Documentation implies the Protocol itself enforces process/kernel security or durable retention. |
| B1-C3 | Catalog root validation | Format remains mainspace.graph-catalog/1; revision is a non-negative integer but not bool; graph_hash and shard digests are exactly 64 lowercase hexadecimal characters; shard keys are two lowercase hexadecimal characters. | Any malformed field is accepted, or valid /1 root fields are rewritten. |
| B1-C4 | Shard node validation | Each node descriptor reconstructs a valid GraphNode whose calculated identity matches node_id; node belongs to the shard derived from SHA-256(node_id); duplicates are rejected. | Mismatched identity, wrong shard ownership, duplicate node, or malformed descriptor is accepted. |
| B1-C5 | Outgoing edge validation | Every source key is a valid node ID owned by the current shard and present in its node list; each edge source matches that key; target has valid node-ID shape; relation is recognized; constraint is null or string. | Invalid source ownership, malformed target identity, relation or constraint is accepted. |
| B1-C6 | Cross-shard target semantics | Shard-local validation does not pretend to prove target existence; graph resolution must still fail when a reached target node is absent. | Shard parser silently fabricates target nodes or claims global referential integrity without resolving. |
| B1-C7 | Canonical codec compatibility | canonical_json preserves sorted keys, compact separators, ensure_ascii=False and the fixed golden byte/hash vector. Graph and graph_store use the shared codec; graph_store no longer imports graph._canonical. | Golden bytes/hash change or private cross-module import remains. |
| B1-C8 | Plan/hash compatibility | Selected existing pure-memory plan-hash tests remain unchanged and pass. | Any valid plan hash or graph identity changes. |
| B1-C9 | Safe test boundary | Only import/type/pure-memory tests are run on the daily host. No CASStore, tmp_path, socket, flock, fsync, rename, GC, L5, Guest or hardware test is run. | Any filesystem or kernel integration test is run on the daily host under this slice. |

## 3. Required test set

The required test command is recorded verbatim in the execution record. It includes:

- `tests/test_graph_provider_contract.py`
- `tests/test_graph_catalog_contract.py`
- selected pure-memory tests from `tests/test_graph_runtime.py`
- `tests/test_supervisor.py` (in-process GraphApplicationSupervisor only)

Filesystem-backed cases from `tests/test_graph_runtime.py`, all of `tests/test_graph_store.py`, `tests/test_cas.py` and `tests/test_application_registry.py` are excluded.

## 4. Acceptance decision

This standard accepts only the F1/F6/F10 contract slice when all B1-C1 through B1-C9 pass. It does **not** close W1.13-B1 and does not authorize module extraction.

B1 remains open for F2/F3/F4/F5/F7/F8/F9, compatibility export fixtures, full plan/catalog/registry golden fixtures, and separately approved filesystem integration.

No commit or push is part of this acceptance.
