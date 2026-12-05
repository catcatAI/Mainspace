# W1.13-B1 — Graph-native Risk Disposition

**Status:** PARTIAL — F1/F6/F10 ACCEPTED; F3 PURE CONTRACT + SIX-TEST FILESYSTEM BATCH PASS (F3-C6 BLOB-SYMLINK COVERAGE OPEN); F2 FIX REQUIRED; F4/F5/F7/F8/F9 DISPOSITIONED; B1 EXIT GATE OPEN
**Date:** 2026-12-05  
**Source audit:** `research/MAINSPACE_B1_GRAPH_NATIVE_BOUNDARY_AUDIT_2026-12-05.md`  
**Scope:** Risk decisions and contract changes only. No module movement, filesystem integration test, CAS mutation, or runtime boot.

## 1. Disposition table

| Finding | Decision | Required treatment before B1 extraction | Residual / owner |
|---|---|---|---|
| B1-F1 implicit metadata-provider protocol | **FIXED in contract surface** | `GraphMetadataProvider` and `GraphRootLease` Protocols now define deferred expansion and lease lifetime; `ExecutionPlan.metadata_provider` is typed against the provider; `CASGraphCatalog` explicitly implements it. | Runtime behavior remains compatible/duck-typed. The protocol does not prove durable lease semantics. |
| B1-F2 catalog publication is not persistently pinned | **FIX REQUIRED BEFORE B1 ACCEPTANCE** | Implement two-stage lease handoff: publish() returns a catalog object holding a root lease acquired before its GC write barrier is released; register_version() acquires its own temporary lease before catalog resolve and holds it through Registry snapshot pin + pointer replacement. | Static lifecycle audit and normative standard exist; implementation and filesystem/process/GC integration tests are NOT STARTED. Must run only on a separately approved disposable isolated target. |
| B1-F3 lazy artifact read is unbounded | **PURE CONTRACT ACCEPTED; SIX-TEST FILESYSTEM BATCH PASS; F3-C6 BLOB-SYMLINK COVERAGE OPEN** | `BoundedBlobReader.get_bounded()` is explicit; CASStore has bounded raw/chunk reader, strict legacy manifest v0 validation, 1 MiB manifest cap, no-follow regular-file reads, per-chunk/final digest checks; GraphRuntime defaults to 64 MiB and rejects oversize results before factory invocation. | The approved disposable-VM batch passed 6 tests (raw/chunk bounded reads, tamper, manifest symlink, oversized manifest). It did not directly test symlink/non-regular-file paths for raw/chunk blobs; add a separately approved follow-up. 64 MiB caps artifact content, not peak process RSS (temporary copies may coexist). Legacy get()/get_blob() remain unsafe for security-sensitive use. |
| B1-F4 raw get_blob follows symlinks | **DEFER WITH API SEPARATION** | Keep `get_blob_bounded()` as the hardened bounded raw-blob API. New security-sensitive readers must not call `get_blob()`. Document `get_blob()` as legacy/unbounded until a compatibility migration is planned. | The current graph catalog still uses legacy reads for metadata. Replace with bounded reads in a separately tested CAS hardening slice before hostile-store deployment. |
| B1-F5 unversioned chunk manifest and conservative GC retention | **DEFER; NO DESTRUCTIVE GC CHANGE IN B1** | Preserve current manifest shape as legacy v0. Do not reinterpret or delete manifests during package extraction. Define a versioned v1 format and root-reachability traversal before any manifest/chunk sweep. | Current GC conservatively retains every manifest digest and its chunks, including unreachable data; this leaks space but avoids deleting data based on incomplete reachability. |
| B1-F6 incomplete graph catalog validation | **IMPLEMENTED IN CONTRACT SLICE** | Root and shard validation now require lowercase SHA-256 syntax, non-boolean revision, node identity/shard ownership, duplicate rejection, outgoing source ownership, target identity shape, valid relation and constraint type. Resolution still proves target node existence. | Existing catalog format remains /1; stricter validation rejects malformed historical data. No valid canonical /1 bytes or plan hashes are changed. |
| B1-F7 trust metadata is not sandboxing | **ACCEPT AS DESIGN LIMITATION** | Keep trust labels and NodeHandle rights explicitly software-level. Documentation and APIs must not claim OS isolation or security enforcement. | Actual process/kernel isolation belongs to later runtime isolation and L5 work, not Graph package extraction. |
| B1-F8 Registry/Supervisor not production-wired | **DEFER AS OPT-IN API** | Preserve Registry and GraphApplicationSupervisor as opt-in APIs. Do not wire them into OS boot or CLI as part of B1. Any production wiring requires a separately planned lifecycle/integration package. | Current import inventory is not evidence of runtime integration. |
| B1-F9 graph.py combines model/resolver/runtime | **FIX AS B1 EXTRACTION OBJECTIVE** | Split into model, resolver/plan, and runtime modules behind a package facade. Freeze public exports and exact plan-hash vectors first. | No import-path movement until compatibility tests are authored and pass. |
| B1-F10 graph_store imports private _canonical | **IMPLEMENTED AND GOLDEN-ACCEPTED** | Canonical JSON encoding moved to `runtime.graph_codec.canonical_json`; graph, graph_store and ApplicationRegistry import the shared codec. Public exports, Supervisor distinction, GraphNode IDs, ExecutionPlan hash, catalog /1 root/shard bytes and Registry /1-/2 snapshot fixtures pass the golden standard. | Preserve these exact bytes during extraction; any future serialized-field change requires an explicitly versioned format. |

## 2. F1 implementation record

Changed:

- `runtime.graph.GraphRootLease`: explicit closeable root lease protocol.
- `runtime.graph_codec.canonical_json`: shared canonical JSON serializer, with no dependency on graph or CAS.
- `runtime.graph_store._validate_catalog_root` / `_validate_shard`: pure fail-closed validators for root and shard contracts.
- `runtime.graph.GraphMetadataProvider`: explicit acquire_lease / resolve_deferred protocol.
- `ExecutionPlan.metadata_provider`: typed as `GraphMetadataProvider | None`.
- `runtime.graph_store.CASGraphCatalog`: explicitly subclasses/implements GraphMetadataProvider.
- `tests/test_graph_provider_contract.py`: three pure provider-contract checks.
- `tests/test_graph_catalog_contract.py`: three pure serializer/catalog/shard contract checks.
- `runtime.storage_contracts.BoundedBlobReader`: explicit bounded CAS read contract.
- `runtime.cas.CASStore.get_bounded()`: bounded raw/chunk reader and legacy manifest v0 verification.
- `runtime.graph.GraphRuntime.bind_lazy()`: 64 MiB default artifact-content ceiling, caller override, fail-closed bounded reader and pre-factory size/hash validation.
- `tests/test_cas_manifest_contract.py` and `tests/test_graph_artifact_contract.py`: pure manifest and runtime bound tests.
- `tests/test_cas_bounded_read.py`: six real filesystem integration tests authored, compiled, NOT RUN.
- `tests/test_graph_public_api_golden.py`: four pure public API/node identity/plan/catalog/Registry serialization golden fixtures; 4 passed in 0.05s.
- F2 static lifecycle audit: `research/MAINSPACE_B1_CATALOG_PUBLICATION_OWNERSHIP_AUDIT_2026-12-05.md`; normative standard: `records/W1_13_B1_F2_CATALOG_LEASE_ACCEPTANCE_STANDARD_2026-12-05.md`; no F2 code or filesystem tests have been run.

The GraphRuntime still obtains the lease at construction and resolves deferred nodes through the provider. No runtime ordering, serialized field, plan-hash input, or CAS file format was changed by this contract/codec/validator slice. The initial provider test used issubclass() on a non-runtime_checkable Protocol and failed; the assertion was corrected to verify explicit Protocol inheritance. The F1/F6/F10 suite passed 27 tests in 0.14s; the expanded F3 pure contract/in-memory suite passed 49 tests in 0.18s; the later public API/plan/catalog/registry golden regression passed 53 selected tests in 0.21s. The six approved tests in `tests/test_cas_bounded_read.py` later passed in a disposable QEMU/KVM guest (6 passed in 0.02s); execution evidence is `records/W1_13_B1_F3_FILESYSTEM_VERIFICATION_2026-12-05.md`. Direct raw/chunk blob symlink and non-regular-file cases remain uncovered. The normative criteria and full command are in `records/W1_13_B1_CONTRACT_SLICE_ACCEPTANCE_STANDARD_2026-12-05.md` and `records/W1_13_B1_GRAPH_CONTRACT_SLICE_2026-12-05.md`.

## 3. B1 schema freeze decisions

The following formats remain byte-compatible and frozen for B1 extraction:

- Graph node identity and canonical ExecutionPlan hash input.
- `mainspace.graph-catalog/1` root and shard JSON.
- `mainspace.cas-roots/1`.
- `mainspace.application-registry/1` read compatibility and `/2` current write format.
- Existing chunk manifest shape is treated as legacy v0; no writer migration is included in this slice.

Any future format change must introduce a new explicit version, migration rules, old-reader policy and golden serialized fixtures. Never silently mutate an existing /1 or /2 format.

## 4. Test and hardware boundary

- The new provider contract tests are pure import/type-contract checks and do not instantiate CASStore or create files; final result: 3 passed in 0.02s.
- The expanded F3 pure contract/in-memory suite passed 49 tests in 0.18s. The six approved tests in `tests/test_cas_bounded_read.py` passed in a disposable QEMU/KVM guest (6 passed in 0.02s); see `records/W1_13_B1_F3_FILESYSTEM_VERIFICATION_2026-12-05.md`. Direct raw/chunk blob symlink and non-regular-file cases remain untested.
- An initial assertion incorrectly used issubclass() against a non-runtime_checkable Protocol (1 failed, 2 passed); it was corrected to check explicit MRO inheritance and concrete method overrides. The final run passed all 3 tests.
- Do not run tests/test_graph_store.py, tests/test_cas.py, tests/test_application_registry.py, or filesystem portions of tests/test_graph_runtime.py on the daily host.
- B0's disposable VM approval was scoped to B0 and did not authorize B1. B1 F3 received separate approval for exactly the six tests in `tests/test_cas_bounded_read.py`; that approval does not extend to F2 or additional F3 cases.
- No L5, namespace, mount, Landlock, seccomp, Guest, device, firmware, driver, DMA, PCIe, GPU, or physical storage test is included.

## 5. Exit gate

B1 remains OPEN. Before extraction:

1. F3 pure bounded-reader contract slice is ACCEPTED and the approved six-test filesystem batch passed in a disposable VM. F3-C6 still needs direct raw/chunk blob symlink and non-regular-file cases; obtain separate approval before running those follow-up tests.
2. Implement F2's publication-owned lease and Registry temporary-lease handoff; execute F2-C1..C12 only on a separately approved isolated target.
3. F6 validators are wired and pure malformed-record tests pass; add persisted malformed/valid graph-catalog /1 fixtures and run the filesystem catalog suite in the approved target.
4. Public API, Supervisor distinction, GraphNode IDs, ExecutionPlan hash, catalog /1 root/shard bytes and Registry /1-/2 snapshot golden fixtures are ACCEPTED under `records/W1_13_B1_GOLDEN_COMPATIBILITY_ACCEPTANCE_STANDARD_2026-12-05.md` (4 tests). Do not rewrite these bytes during extraction.
5. Keep F4/F5 explicit: legacy get_blob() is unsafe; chunk manifest remains v0 and GC conservatively retains unreachable manifests/chunks. Any hardening/versioned GC change needs its own standard.
6. Execute the full B1 filesystem integration suite only after separate disposable-target approval; B0 authorization does not extend.
7. Re-review import facades and confirm legacy OS Supervisor remains distinct from the in-process GraphApplicationSupervisor.

No commit or push was performed.
