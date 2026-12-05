# W1.13-B1 — Graph-native Risk Disposition

**Status:** PARTIAL — F1/F6/F10 CONTRACT SLICES IMPLEMENTED; F2–F10 DISPOSITIONED; B1 EXIT GATE OPEN  
**Date:** 2026-12-05  
**Source audit:** `research/MAINSPACE_B1_GRAPH_NATIVE_BOUNDARY_AUDIT_2026-12-05.md`  
**Scope:** Risk decisions and contract changes only. No module movement, filesystem integration test, CAS mutation, or runtime boot.

## 1. Disposition table

| Finding | Decision | Required treatment before B1 extraction | Residual / owner |
|---|---|---|---|
| B1-F1 implicit metadata-provider protocol | **FIXED in contract surface** | `GraphMetadataProvider` and `GraphRootLease` Protocols now define deferred expansion and lease lifetime; `ExecutionPlan.metadata_provider` is typed against the provider; `CASGraphCatalog` explicitly implements it. | Runtime behavior remains compatible/duck-typed. The protocol does not prove durable lease semantics. |
| B1-F2 catalog publication is not persistently pinned | **DEFER with explicit ownership rule** | A bare `CASGraphCatalog.publish()` result is a temporary, unpinned catalog. Callers must pin/register it before any GC opportunity. Prefer `ApplicationRegistry.register_version()` as the durable retention handoff; no caller may assume publish() pins. | A publish-and-pin transaction would need a clear owner and rollback semantics. Defer to CAS/Registry lifecycle work; B1 compatibility tests must prove the existing handoff and active lease behavior. |
| B1-F3 lazy artifact read is unbounded | **PURE CONTRACT SLICE ACCEPTED; FILESYSTEM VERIFICATION OPEN** | `BoundedBlobReader.get_bounded()` is explicit; CASStore has bounded raw/chunk reader, strict legacy manifest v0 validation, 1 MiB manifest cap, no-follow regular-file reads, per-chunk/final digest checks; GraphRuntime defaults to 64 MiB and rejects oversize results before factory invocation. | Pure contract/in-memory tests passed. Real CAS filesystem tests are authored but not run; separate disposable-target approval required. 64 MiB caps artifact content, not peak process RSS (temporary copies may coexist). Legacy get()/get_blob() remain unsafe for security-sensitive use. |
| B1-F4 raw get_blob follows symlinks | **DEFER WITH API SEPARATION** | Keep `get_blob_bounded()` as the hardened bounded raw-blob API. New security-sensitive readers must not call `get_blob()`. Document `get_blob()` as legacy/unbounded until a compatibility migration is planned. | The current graph catalog still uses legacy reads for metadata. Replace with bounded reads in a separately tested CAS hardening slice before hostile-store deployment. |
| B1-F5 unversioned chunk manifest and conservative GC retention | **DEFER; NO DESTRUCTIVE GC CHANGE IN B1** | Preserve current manifest shape as legacy v0. Do not reinterpret or delete manifests during package extraction. Define a versioned v1 format and root-reachability traversal before any manifest/chunk sweep. | Current GC conservatively retains every manifest digest and its chunks, including unreachable data; this leaks space but avoids deleting data based on incomplete reachability. |
| B1-F6 incomplete graph catalog validation | **IMPLEMENTED IN CONTRACT SLICE** | Root and shard validation now require lowercase SHA-256 syntax, non-boolean revision, node identity/shard ownership, duplicate rejection, outgoing source ownership, target identity shape, valid relation and constraint type. Resolution still proves target node existence. | Existing catalog format remains /1; stricter validation rejects malformed historical data. No valid canonical /1 bytes or plan hashes are changed. |
| B1-F7 trust metadata is not sandboxing | **ACCEPT AS DESIGN LIMITATION** | Keep trust labels and NodeHandle rights explicitly software-level. Documentation and APIs must not claim OS isolation or security enforcement. | Actual process/kernel isolation belongs to later runtime isolation and L5 work, not Graph package extraction. |
| B1-F8 Registry/Supervisor not production-wired | **DEFER AS OPT-IN API** | Preserve Registry and GraphApplicationSupervisor as opt-in APIs. Do not wire them into OS boot or CLI as part of B1. Any production wiring requires a separately planned lifecycle/integration package. | Current import inventory is not evidence of runtime integration. |
| B1-F9 graph.py combines model/resolver/runtime | **FIX AS B1 EXTRACTION OBJECTIVE** | Split into model, resolver/plan, and runtime modules behind a package facade. Freeze public exports and exact plan-hash vectors first. | No import-path movement until compatibility tests are authored and pass. |
| B1-F10 graph_store imports private _canonical | **IMPLEMENTED IN CONTRACT SLICE** | Canonical JSON encoding moved to `runtime.graph_codec.canonical_json`; graph and graph_store import the shared codec. A byte/hash golden vector locks the exact encoding. | Existing graph and catalog serialization remains byte-for-byte stable under the golden vector; broader plan/catalog golden fixtures remain required. |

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

The GraphRuntime still obtains the lease at construction and resolves deferred nodes through the provider. No runtime ordering, serialized field, plan-hash input, or CAS file format was changed by this contract/codec/validator slice. The initial provider test used issubclass() on a non-runtime_checkable Protocol and failed; the assertion was corrected to verify explicit Protocol inheritance. The final combined pure contract/in-memory run passed 27 tests in 0.14s. No filesystem/CAS test was run. The normative criteria and full command are in `records/W1_13_B1_CONTRACT_SLICE_ACCEPTANCE_STANDARD_2026-12-05.md` and `records/W1_13_B1_GRAPH_CONTRACT_SLICE_2026-12-05.md`.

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
- An initial assertion incorrectly used issubclass() against a non-runtime_checkable Protocol (1 failed, 2 passed); it was corrected to check explicit MRO inheritance and concrete method overrides. The final run passed all 3 tests.
- Do not run tests/test_graph_store.py, tests/test_cas.py, tests/test_application_registry.py, or filesystem portions of tests/test_graph_runtime.py on the daily host.
- B0's disposable VM approval was scoped to B0 and does not authorize B1 filesystem tests.
- No L5, namespace, mount, Landlock, seccomp, Guest, device, firmware, driver, DMA, PCIe, GPU, or physical storage test is included.

## 5. Exit gate

B1 remains OPEN. Before extraction:

1. Complete F3 bounded artifact read contract for raw and chunk-manifest content, including aggregate size ceilings and per-chunk/digest/size validation.
2. F6 validators are wired and pure malformed-record tests pass; add persisted graph-catalog /1 fixtures and run the full filesystem catalog suite in the separately approved target.
3. F10 canonical byte/hash golden vector is accepted; add broader GraphSnapshot, ExecutionPlan and persisted catalog golden fixtures before extraction.
4. Add pure-memory compatibility tests for the complete public export manifest and stable plan hashes.
5. Author filesystem integration tests for F2/F4/F5 and Registry/CAS lease/GC handoff, but do not execute them until a separate disposable-target approval is granted.
6. Execute the complete B1 filesystem suite only in that separately approved isolated target.
7. Re-review import facades and confirm legacy OS Supervisor remains distinct from the in-process GraphApplicationSupervisor.

No commit or push was performed.
