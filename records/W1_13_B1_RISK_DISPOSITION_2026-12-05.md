# W1.13-B1 — Graph-native Risk Disposition

**Status:** PARTIAL — F1/F6/F10 ACCEPTED; F3 PURE CONTRACT + SIX-TEST FILESYSTEM BATCH + F3-C6 FOUR-CASE RAW/CHUNK PATH BATCH PASS (SCOPED); F2 ACCEPTED (SCOPED FLOCK/GC/REGISTRY HANDOFF); F6 PERSISTED FIXTURES ACCEPTED (10/10); IMPORTER/PUBLIC COMPATIBILITY REVIEW ACCEPTED; EXTRACT-01A PACKAGE FACADE ACCEPTED; EXTRACT-01B MODEL TYPES ACCEPTED; EXTRACT-01C EXECUTION PLAN ACCEPTED; EXTRACT-01D GRAPH RUNTIME ACCEPTED; EXTRACT-01E APPLICATION GRAPH ACCEPTED; EXTRACT-01F RESOLVER ACCEPTED; EXTRACT-01G FACADE CLEANUP ACCEPTED; EXTRACT-02 CATALOG ACCEPTED; EXTRACT-03 REGISTRY ACCEPTED; EXTRACT-04 APPLICATION SUPERVISOR ACCEPTED; B1 GRAPH PACKAGE EXTRACTION ACCEPTED (SCOPED); F4/F5/F7/F8/F9 DISPOSITIONED; B2 OWNERSHIP AUDIT NEXT
**Date:** 2026-12-05  
**Source audit:** `research/MAINSPACE_B1_GRAPH_NATIVE_BOUNDARY_AUDIT_2026-12-05.md`  
**Scope:** Risk decisions and contract changes. No module movement or runtime boot. The later approved F3 filesystem batch is recorded separately in `records/W1_13_B1_F3_FILESYSTEM_VERIFICATION_2026-12-05.md`; F2 filesystem/process/GC integration acceptance is recorded in records/W1_13_B1_F2_DISPOSABLE_VM_EXECUTION_2026-12-06.md.

## 1. Disposition table

| Finding | Decision | Required treatment before B1 extraction | Residual / owner |
|---|---|---|---|
| B1-F1 implicit metadata-provider protocol | **FIXED in contract surface** | `GraphMetadataProvider` and `GraphRootLease` Protocols now define deferred expansion and lease lifetime; `ExecutionPlan.metadata_provider` is typed against the provider; `CASGraphCatalog` explicitly implements it. | Runtime behavior remains compatible/duck-typed. The protocol does not prove durable lease semantics. |
| B1-F2 catalog publication is not persistently pinned | **ACCEPTED — scoped disposable-target integration passed** | publish() returns a catalog handle with a publication lease acquired inside the shared write barrier; register_version() acquires a separate temporary lease before resolve and holds it through Registry pin + pointer replacement. | Seven pure fake-store lease tests plus four golden fixtures passed (11); ten explicitly selected real-CAS/GC/process/Registry tests passed in the separately approved disposable QEMU/KVM guest. Durable leases/fencing/WAL/fsync remain W1.11-G2/W2.16, not part of F2. |
| B1-F3 lazy artifact read is unbounded | **PURE CONTRACT + SIX-TEST FILESYSTEM BATCH + F3-C6 FOUR-CASE RAW/CHUNK PATH BATCH ACCEPTED (SCOPED)** | `BoundedBlobReader.get_bounded()` is explicit; CASStore has bounded raw/chunk reader, strict legacy manifest v0 validation, 1 MiB manifest cap, no-follow regular-file reads, per-chunk/final digest checks; GraphRuntime defaults to 64 MiB and rejects oversize results before factory invocation. | The initial approved disposable-VM batch passed 6 tests (raw/chunk bounded reads, tamper, manifest symlink, oversized manifest). The separately approved F3-C6 follow-up passed four direct raw/chunk blob symlink and FIFO cases (4 passed in 0.07s); see records/W1_13_B1_F3_C6_DISPOSABLE_VM_EXECUTION_2026-12-06.md. Acceptance is limited to these path variants. 64 MiB caps artifact content, not peak process RSS (temporary copies may coexist). Legacy get()/get_blob() remain unsafe for security-sensitive use. |
| B1-F4 raw get_blob follows symlinks | **DEFER WITH API SEPARATION** | Keep `get_blob_bounded()` as the hardened bounded raw-blob API. New security-sensitive readers must not call `get_blob()`. Document `get_blob()` as legacy/unbounded until a compatibility migration is planned. | The current graph catalog still uses legacy reads for metadata. Replace with bounded reads in a separately tested CAS hardening slice before hostile-store deployment. |
| B1-F5 unversioned chunk manifest and conservative GC retention | **DEFER; NO DESTRUCTIVE GC CHANGE IN B1** | Preserve current manifest shape as legacy v0. Do not reinterpret or delete manifests during package extraction. Define a versioned v1 format and root-reachability traversal before any manifest/chunk sweep. | Current GC conservatively retains every manifest digest and its chunks, including unreachable data; this leaks space but avoids deleting data based on incomplete reachability. |
| B1-F6 incomplete graph catalog validation | **CONTRACT + PERSISTED FIXTURE MATRIX ACCEPTED (SCOPED)** | Root and shard validation now require lowercase SHA-256 syntax, non-boolean revision, node identity/shard ownership, duplicate rejection, outgoing source ownership, target identity shape, valid relation and constraint type. Resolution still proves target node existence. | Existing catalog format remains /1; valid golden bytes and plan hashes are frozen. Ten persisted valid/malformed fixture nodes passed in the separately authorized disposable VM; see the F6 execution record. |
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
- `tests/test_cas_bounded_read.py`: six real filesystem integration tests authored and compiled; the separately approved disposable-VM execution passed all six. Direct raw/chunk blob symlink and non-regular-file cases remain a follow-up coverage gap.
- `tests/test_graph_public_api_golden.py`: four pure public API/node identity/plan/catalog/Registry serialization golden fixtures; 4 passed in 0.05s.
- F2 static lifecycle audit: research/MAINSPACE_B1_CATALOG_PUBLICATION_OWNERSHIP_AUDIT_2026-12-05.md; normative standard: records/W1_13_B1_F2_CATALOG_LEASE_ACCEPTANCE_STANDARD_2026-12-05.md; disposable execution and evidence: records/W1_13_B1_F2_DISPOSABLE_VM_EXECUTION_2026-12-06.md; ten real-CAS/GC/process/Registry tests passed in the approved isolated guest.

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
- B0, F3 and F2 each used separately scoped disposable-VM approvals. The F2 approval covered only the ten exact node IDs recorded in its execution record; it does not authorize additional F3-C6 or F6 filesystem tests.
- No L5, namespace, mount, Landlock, seccomp, Guest, device, firmware, driver, DMA, PCIe, GPU, or physical storage test is included.

## 5. F2 implementation update

- `runtime/graph_store.py`: publication-owned lease, `publication_lease_active`, idempotent `close()` and context manager.
- `runtime/application_registry.py`: temporary Registry lease acquired before catalog resolve and retained through persistent Registry root pin + pointer replacement; missing/unleasable catalog root fails closed.
- tests/test_graph_catalog_lease_contract.py: seven pure-memory fake-store/lease tests passed; combined with four pure golden fixtures, 11 passed in 0.06s on 2026-12-06.
- tests/integration/test_f2_catalog_registry_lease.py: seven dedicated real-CAS/flock/GC/process cases for I1/I3/I4/I5/I6/I7/I9; with three exact existing I2/I8 tests, the disposable guest batch passed 10 tests in 0.47s. Full evidence is in records/W1_13_B1_F2_DISPOSABLE_VM_EXECUTION_2026-12-06.md.
- `tests/test_graph_store.py` and `tests/test_application_registry.py`: callers updated to close publication handles after another owner takes over; only syntax compilation was run, not these filesystem-backed suites.
- F2-C1..C12 are ACCEPTED within the scoped Linux CAS flock/GC/Registry publication and process-lifetime lease behavior. Durable lease/fencing/WAL/fsync remains W1.11-G2/W2.16. Next B1 residual is F6 persisted malformed/valid graph-catalog `/1` fixtures plus importer/public compatibility gates; F3-C6 has its own separate approval and scoped acceptance.

## 6. Exit gate

B1 remains OPEN. Before extraction:

1. F3 pure bounded-reader contract slice, the six-test filesystem batch, and the separately approved four-case F3-C6 raw/chunk symlink/FIFO batch are ACCEPTED within their exact scopes. Do not generalize this to all filesystem race or path traversal safety.
2. F2 publication-owned lease and Registry temporary-lease handoff are ACCEPTED by the scoped 10-test disposable-VM matrix; do not treat this as W1.11-G2 durability acceptance.
3. F6 validators are wired and pure malformed-record tests pass. Persisted valid golden root/shards plus five malformed-root and four malformed-shard fixtures passed all ten exact persisted CAS/reopen tests in a separately authorized RAM-only disposable QEMU/KVM guest; see the F6 execution record. Acceptance is limited to those fixtures.
4. Public API, Supervisor distinction, GraphNode IDs, ExecutionPlan hash, catalog /1 root/shard bytes and Registry /1-/2 snapshot golden fixtures are ACCEPTED under `records/W1_13_B1_GOLDEN_COMPATIBILITY_ACCEPTANCE_STANDARD_2026-12-05.md` (4 tests). Do not rewrite these bytes during extraction.
5. Keep F4/F5 explicit: legacy get_blob() is unsafe; chunk manifest remains v0 and GC conservatively retains unreachable manifests/chunks. Any hardening/versioned GC change needs its own standard.
6. Execute the full B1 filesystem integration suite only after separate disposable-target approval; B0 authorization does not extend.
7. Re-review import facades and confirm legacy OS Supervisor remains distinct from the in-process GraphApplicationSupervisor.

No commit or push was performed.
