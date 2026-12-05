# W1.13-B1 — Public API and Serialized Golden Acceptance Standard

**Status:** ACCEPTED FOR PURE COMPATIBILITY FIXTURES ONLY  
**Date:** 2026-12-05  
**Scope:** Graph public exports, OS/Graph Supervisor distinction, GraphNode identity, ExecutionPlan hash, graph-catalog /1 shard/root bytes, ApplicationRegistry /1-/2 format identifiers and /2 snapshot bytes.  
**Non-scope:** filesystem publication, CAS pin/lease/GC, Registry migration execution, package extraction, process isolation, L5 or hardware.

## 1. Normative basis

- Observed public export manifest in `runtime.graph.__all__`.
- Existing deterministic GraphNode identity and ExecutionPlan canonical hash algorithm.
- Existing graph catalog `mainspace.graph-catalog/1` canonical root/shard representation.
- Existing ApplicationRegistry `mainspace.application-registry/1` read compatibility and `/2` current write format.
- Canonical JSON rules frozen by `runtime.graph_codec.canonical_json`.

## 2. Invariants and pass/fail criteria

| ID | Invariant | PASS condition | FAIL condition |
|---|---|---|---|
| B1-G1 | Graph public API | `runtime.graph.__all__` equals the reviewed golden manifest, including the newly explicit Protocol and artifact-limit exports. | Any existing public name disappears, changes spelling or is silently substituted. |
| B1-G2 | Supervisor separation | `runtime.supervisor.Supervisor` and `runtime.graph_supervisor.GraphApplicationSupervisor` remain distinct classes and import paths. | Graph app lifecycle manager replaces or aliases the OS Supervisor. |
| B1-G3 | Node identity | Golden application and library node IDs match exact SHA-256-derived strings. | Any valid identity changes. |
| B1-G4 | Execution plan | Golden graph plan hash matches exactly. | Plan hash changes without an explicitly versioned compatibility decision. |
| B1-G5 | Catalog shard format | Both shard canonical digests match their golden values. | Shard JSON field names, ordering, encoding or hashes change. |
| B1-G6 | Catalog root format | Catalog /1 root bytes and SHA-256 match exactly. | Root fields or canonical bytes change under /1. |
| B1-G7 | Registry version identifiers | Registry current format remains /2 and legacy read format remains /1. | Existing format identifier changes or legacy marker is lost. |
| B1-G8 | Registry snapshot bytes | Canonical /2 snapshot bytes and SHA-256 match the golden fixture. | A valid /2 snapshot serializes differently without a new format version. |
| B1-G9 | Safe environment | Tests construct only in-memory objects and serialize bytes; no CASStore, tmp_path, lock, socket, VM or hardware operation. | Any filesystem or kernel integration operation occurs in this test batch. |

## 3. Required test

`tests/test_graph_public_api_golden.py` contains four pure tests covering B1-G1 through B1-G8. It must pass alongside py_compile and git diff --check.

## 4. Acceptance decision

This standard accepts only the public API and deterministic serialization compatibility fixtures. It does not close B1 filesystem integration, Registry v1 migration behavior, CAS/GC lifecycle, or module extraction.
