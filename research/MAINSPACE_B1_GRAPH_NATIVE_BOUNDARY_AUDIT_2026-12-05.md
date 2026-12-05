# W1.13-B1 — Graph-native Boundary Audit

**Status:** STATIC AUDIT COMPLETE; F1/F6/F10 ACCEPTED; F3 PURE CONTRACT SLICE ACCEPTED / FILESYSTEM VERIFICATION OPEN; B1 EXIT GATE OPEN; NO EXTRACTION  
**Date:** 2026-12-05  
**Authority:** W1.13-B1 is the next batch in the unique master execution plan.  
**Scope:** Graph model/runtime, CAS, CASGraphCatalog, ApplicationRegistry and GraphApplicationSupervisor. This is a static source/import/schema/ownership audit followed by a separately recorded pure-memory contract slice. No B1 filesystem integration tests were executed.

## 1. Executive result

The current implementation is a working software-level graph/CAS/registry prototype, but it is not yet a clean package boundary. Public APIs remain spread across five legacy modules. Metadata-provider, catalog validation, canonical codec and bounded artifact-read contracts now have explicit software-level implementations; catalog retention, legacy raw-read safety, chunk-manifest/GC semantics, filesystem verification and production wiring remain open.

B1 must not merge GraphApplicationSupervisor with the legacy OS Supervisor. The former is an **in-process application lifecycle manager**, not an OS process manager, sandbox, or isolation boundary.

No package/module import paths were moved. B1 contract slices added GraphMetadataProvider/GraphRootLease Protocols, the shared runtime.graph_codec serializer, pure catalog validators, BoundedBlobReader and GraphRuntime bounded artifact activation; see records/W1_13_B1_RISK_DISPOSITION_2026-12-05.md. The direct provider/catalog tests passed 6 tests in 0.03s; the F1/F6/F10 suite passed 27 tests in 0.14s; the expanded F3 pure contract/in-memory suite passed 49 tests in 0.18s; the public API/plan/catalog/Registry golden suite passed 4 tests in 0.05s (53 selected tests in the combined regression). The six real CAS filesystem tests remain unrun.

## 2. Source and importer inventory

The initial AST scan covered 221 Python files; follow-up scans after the B1 contract, F3 and public-golden slices covered 224, 228 and then 229 Python files across runtime, applications, ui, examples and tests. The seven target modules expose the following direct importers:

| Module | Direct importers |
|---|---|
| runtime.graph | examples/engineering_calculator/app.py; runtime/application_registry.py; runtime/assets.py; runtime/graph_store.py; tests/test_application_registry.py; tests/test_assets.py; tests/test_graph_artifact_contract.py; tests/test_graph_catalog_contract.py; tests/test_graph_provider_contract.py; tests/test_graph_public_api_golden.py; tests/test_graph_runtime.py; tests/test_graph_store.py; tests/test_supervisor.py |
| runtime.graph_store | runtime/application_registry.py; tests/test_application_registry.py; tests/test_graph_catalog_contract.py; tests/test_graph_provider_contract.py; tests/test_graph_public_api_golden.py; tests/test_graph_store.py |
| runtime.cas | examples/engineering_calculator/app.py; runtime/application_registry.py; runtime/cli.py; runtime/graph_store.py; tests/test_application_registry.py; tests/test_cas.py; tests/test_cas_bounded_blob.py; tests/test_cas_bounded_read.py; tests/test_cas_manifest_contract.py; tests/test_graph_runtime.py; tests/test_graph_store.py |
| runtime.application_registry | tests/test_application_registry.py; tests/test_graph_public_api_golden.py |
| runtime.graph_supervisor | tests/test_application_registry.py; tests/test_entrypoint_import_contract.py; tests/test_graph_public_api_golden.py; tests/test_supervisor.py; tests/test_supervisor_compat.py |
| runtime.graph_codec | runtime/application_registry.py; runtime.graph.py; runtime.graph_store.py; tests/test_graph_catalog_contract.py |
| runtime.storage_contracts | runtime.graph.py |

Important consequences:

- ApplicationRegistry currently has no production runtime/CLI importer; its direct importer is the test suite. GraphApplicationSupervisor also has no production importer; its direct importers are tests.
- GraphApplicationSupervisor can accept a registry through its start_registered API, but that does not mean the registry/supervisor pair is wired into the OS runtime boot path.
- runtime.cli imports CASStore, but the audited CLI has no ApplicationRegistry or GraphApplicationSupervisor importer.
- runtime.assets imports GraphNode/NodeKind, so Graph model extraction must preserve this consumer and avoid pulling presentation/device backends into the Graph package.
- runtime.supervisor remains a separate OS lifecycle entrypoint and must not be aliased to GraphApplicationSupervisor.

Dynamic-import scan found no dynamic module loader in the seven Graph/CAS/Registry/GraphSupervisor/codec/storage-contract modules. Other runtime dynamic-loading sites exist in runtime/catalog.py (importlib.import_module), runtime/bindings.py (importlib.util.spec_from_file_location), and runtime/contracttests.py (generated importlib loader code); these belong to other boundaries and still need their own importer inventory before those modules move.

## 3. Public API inventory

The following module-level public exports are current compatibility surface:

| Existing import path | Public exports |
|---|---|
| runtime.graph | NodeKind, Relation, GraphError, MissingNodeError, DependencyCycleError, VersionConflictError, CapabilityError, GraphNode, GraphEdge, GraphSnapshot, ApplicationGraph, DeferredDependency, ExecutionPlan, NodeHandle, GraphRuntime, GraphRootLease, GraphMetadataProvider, DEFAULT_MAX_ARTIFACT_BYTES |
| runtime.graph_store | CASGraphCatalog |
| runtime.cas | CASStore, CASRootLease, sha256, CHUNK_SIZE |
| runtime.application_registry | ApplicationRegistry, ApplicationRegistryError |
| runtime.graph_supervisor | InstanceState, SupervisorError, InstanceNotFoundError, InstanceUnavailableError, GraphApplicationSupervisor |

Internal helper note: runtime.graph_codec.canonical_json is a new shared implementation helper, not a legacy compatibility entrypoint. runtime.storage_contracts defines BoundedBlobReader and legacy manifest-v0 validation contracts; neither new helper module is a legacy import facade.

Preserve the legacy names and import paths through compatibility facades until all supported consumers have migrated. In particular, do not let a new package shadow runtime.graph without an explicit runtime/graph/__init__.py facade that exports the full existing surface.

## 4. Serialized formats and identity contracts

### 4.1 Graph model

- GraphNode identity is derived from kind, name, version, content_hash, ABI and trust.
- GraphNode metadata is normalized into sorted string pairs.
- If content_hash is omitted, GraphNode.create generates a descriptor digest. The source explicitly states this is not proof of executable artifact bytes. Executable/library nodes must use a verified CAS blob digest before code binding.
- GraphEdge serializes source, target, relation and optional version constraint.
- GraphSnapshot and ExecutionPlan use canonical JSON hashing with sorted keys and compact separators. ExecutionPlan pins node IDs/content hashes/version/ABI/trust/metadata and deferred dependency identities.
- NodeHandle uses an in-process object token and rights set; it is not a portable or cross-process handle format.

### 4.2 CAS and graph catalog

| Format | Current shape / behavior |
|---|---|
| Raw CAS blob | SHA-256-addressed bytes under cas/<first-two-hex>/<remaining-hex> |
| Chunk manifest | JSON fields: digest, size, chunk_size, chunks, chunk_count. No explicit format/version field is currently present. Default CHUNK_SIZE is 64 KiB. |
| CAS root registry | mainspace.cas-roots/1; sorted list of pinned root digests in roots.json |
| Graph catalog root | mainspace.graph-catalog/1; revision, graph_hash and a shard-key-to-digest map |
| Graph shard | nodes plus outgoing-edge map; node descriptors include node_id, kind, name, version, content_hash, abi, trust, metadata; edges include source, target, relation, constraint |

Graph catalog shards are grouped by the first two hexadecimal characters of SHA-256(node_id). The root and shards are immutable CAS blobs. CASGraphCatalog lazily reads reached shards and returns an ExecutionPlan whose metadata_provider is the catalog object.

### 4.3 Application registry

- Current format: mainspace.application-registry/2.
- Legacy format: mainspace.application-registry/1; v1 is read and migrated in memory, with v2 emitted on the first successful mutation.
- V2 application entry stores active_version, previous_active_version and a versions map.
- Each version definition stores catalog_hash, root_node_id, plan_hash and registered_at.
- applications.json is a pointer containing the current snapshot's 64-character CAS digest plus newline. The immutable registry snapshot itself is stored and pinned in CAS.
- CAS GC explicitly recognizes registry formats /1 and /2 and recursively follows every retained version's catalog reference.

## 5. Ownership and lifecycle map

1. ApplicationGraph owns mutable in-memory node/edge maps under an RLock and publishes immutable MappingProxyType/tuple snapshots.
2. GraphRuntime owns runtime bindings, lazy loaders, node handles and active/deferred plan state. close() is idempotent and releases its optional catalog lease.
3. GraphRuntime now depends on the typed GraphMetadataProvider protocol for acquire_lease() and resolve_deferred(); CASGraphCatalog implements that protocol. This is a software API contract only, not durable lease authority or cross-process fencing.
4. CASGraphCatalog.acquire_lease() delegates to CASStore.acquire_root_lease(catalog_hash).
5. CASRootLease holds a shared flock on leases/<digest>.lock. close() unlocks/closes the FD; process exit also releases the kernel lock.
6. CASStore coordinates writers/GC through .gc.lock and flock: ordinary writes hold a shared coordination lock; pin/unpin, pinned publication and GC use the exclusive lock. Root registry updates use temp file, fsync, replace and directory fsync.
7. ApplicationRegistry has a separate lock file and exclusive flock. Registry snapshot publication pins the new snapshot, atomically replaces the pointer with fsync, then unpins the previous snapshot.
8. GraphApplicationSupervisor owns in-process instance state, invokes a supplied dispatcher, waits for in-flight calls on stop, and closes the supplied application object. It does not spawn or supervise OS processes.

The registry-to-CAS lock order is ApplicationRegistry lock followed by CAS coordination lock during publication. No reverse acquisition path was found in the inspected code. Keep this ordering explicit in the package contract.

## 6. Findings that block a blind extraction

### B1-F1 — GraphRuntime storage provider is an implicit protocol

RESOLVED IN CONTRACT SURFACE: `GraphMetadataProvider` and `GraphRootLease` Protocols now define acquire_lease()/resolve_deferred()/close(); `ExecutionPlan.metadata_provider` is typed against the provider and `CASGraphCatalog` explicitly implements it. Runtime remains structurally compatible; the protocol does not establish durable lease semantics.

### B1-F2 — Graph catalog publication is not itself a persistent root pin

CASGraphCatalog.publish() writes the root and shard blobs under a shared write transaction, then returns an unpinned catalog. ApplicationRegistry later pins its own registry snapshot, whose GC traversal retains the catalog. A concurrent GC in the publication-to-registration interval can collect the root/shards. The two-stage temporary lease handoff design is in `research/MAINSPACE_B1_CATALOG_PUBLICATION_OWNERSHIP_AUDIT_2026-12-05.md`; normative pass/fail rules are in `records/W1_13_B1_F2_CATALOG_LEASE_ACCEPTANCE_STANDARD_2026-12-05.md`. Implementation is pending.

### B1-F3 — Bounded artifact loading (PURE CONTRACT ACCEPTED; FILESYSTEM OPEN)

PURE CONTRACT SLICE ACCEPTED; FILESYSTEM VERIFICATION OPEN: GraphRuntime now requires BoundedBlobReader.get_bounded(digest,max_bytes), defaults to a 64 MiB artifact-content ceiling, and refuses a get()-only provider. CASStore.get_bounded() validates legacy manifest v0 fields, caps manifest metadata at 1 MiB, reads raw/chunk files through no-follow bounded readers, verifies each chunk digest/length and the final artifact digest/size. The pure contract/in-memory suite passed 49 tests. Six real CAS path/symlink/tamper tests are authored and compiled but not run; a separate disposable-target approval is required. GraphRuntime's catalog-root lease protects referenced artifacts from GC during its lazy read; direct CASStore callers without a root lease do not receive that lifecycle guarantee.

### B1-F4 — Raw CAS reads do not consistently enforce the safer path contract

CASStore.get_blob() uses Path.read_bytes() and follows filesystem symlinks; it does not validate the digest argument itself. get_blob_bounded() validates a lowercase SHA-256 digest, opens with O_NOFOLLOW/O_NONBLOCK, checks regular-file type and enforces a size ceiling. The two read APIs therefore have materially different safety properties. Do not hide this difference behind a package facade.

### B1-F5 — Chunk manifest schema is unversioned and GC retains every manifest's chunks

Chunk manifests have no format/version marker, and get() trusts manifest fields when reassembling. GC scans every manifest file and adds all listed chunks/digests to the referenced set regardless of root reachability; it does not collect orphan manifest files in the sweep. This can retain unreferenced chunked data indefinitely. Schema and GC semantics need explicit tests and a migration policy.

### B1-F6 — Graph catalog validation is layered but incomplete

F6 CONTRACT HARDENING IMPLEMENTED: graph_hash and shard-index digests require lowercase SHA-256 syntax; revision rejects bool; each shard validates node descriptors/identity, shard-key ownership, duplicates, outgoing source ownership, target node-ID shape, relation and constraint type. Cross-shard target existence is intentionally checked during resolution, not shard-local validation. The on-disk /1 format and valid canonical bytes are unchanged.

### B1-F7 — Graph/CAS trust metadata is not an execution sandbox

GraphNode.trust is metadata; NodeHandle rights are in-process checks; GraphRuntime calls an application-supplied factory with artifact bytes. None of these creates OS process isolation or a kernel security boundary. Preserve the explicit software-only limitation in documentation and API names.

### B1-F8 — ApplicationRegistry and GraphApplicationSupervisor are not production-wired

Their current direct importers are tests. This is not necessarily a defect, but extraction must not invent a boot-time integration or imply that registered applications already launch through the OS Supervisor. Decide whether they remain opt-in APIs or receive a separately planned integration work package.

### B1-F9 — Graph module combines model, resolver and runtime

runtime/graph.py currently contains node/edge types, mutable registry, snapshot publication, dependency resolution, immutable plans, handles, lazy artifact loading and runtime lifecycle. The target package's model.py/resolver.py split must preserve all existing exports and exact plan-hash behavior.

### B1-F10 — Private cross-module serializer dependency

RESOLVED: canonical JSON encoding now lives in `runtime.graph_codec.canonical_json`; both graph and graph_store import this shared codec. graph_store no longer imports runtime.graph._canonical. A byte/hash golden vector protects the current sorted-key, compact-separator, UTF-8 canonical encoding.

## 7. Test inventory and environment boundary

| Test file | Test functions | tmp_path references | Role / environment |
|---|---:|---:|---|
| tests/test_graph_runtime.py | 25 | 8 | Graph resolution, plans, handles, lazy loading and runtime lifecycle; mixed in-memory + CAS filesystem cases |
| tests/test_graph_store.py | 19 | 38 | Catalog publication/open, sharding, lazy metadata, leases and GC; filesystem-backed |
| tests/test_cas.py | 9 | 18 | Blob/chunk/manifest/root/lease/GC behavior; filesystem-backed |
| tests/test_cas_bounded_blob.py | 4 | 0 | Bounded raw-blob path validation; mocked os.open/fstat/fdopen only |
| tests/test_application_registry.py | 12 | 24 | Registry persistence, v1 migration, versioning, pinning, GC and supervisor startup; filesystem-backed |
| tests/test_supervisor.py | 8 | 0 | In-process GraphApplicationSupervisor lifecycle; pure in-memory |
| tests/test_graph_provider_contract.py | 3 | 0 | GraphMetadataProvider / GraphRootLease Protocol contract; pure import/type checks |
| tests/test_graph_catalog_contract.py | 3 | 0 | Canonical codec golden vector and pure catalog/shard validators; no CASStore or filesystem |
| tests/test_graph_public_api_golden.py | 4 | 0 | Public exports, Supervisor distinction, node/plan/catalog/Registry golden fixtures; pure in-memory |
| tests/test_cas_manifest_contract.py | 9 | 0 | Pure legacy manifest v0 validator tests |
| tests/test_graph_artifact_contract.py | 7 | 0 | In-memory bounded-reader contract and GraphRuntime size-cap behavior |
| tests/test_cas_bounded_read.py | 6 | 13 | Real CAS raw/chunk/symlink/tamper tests; filesystem-backed, authored/compiled but NOT RUN |

The F1/F6/F10 contract suite passed 27 tests; the expanded F3 pure contract/in-memory suite passed 49 tests in 0.18s; the public API/plan/catalog/Registry golden fixture suite passed 4 tests in 0.05s. The combined selected pure regression passed 53 tests in 0.21s. The real CAS filesystem tests in tests/test_cas_bounded_read.py (6 test functions, 13 tmp_path references) were compiled but NOT executed. B0's one-shot VM authorization was limited to B0 and does not authorize B1 filesystem integration. Any B1 test that creates CAS roots, lock files, registry pointers, temp files or exercises flock/fsync/rename/GC must run only on a separately approved disposable isolated target. Pure in-memory Graph/Supervisor tests may be selected separately, but a partial pure-memory pass cannot close B1.

## 8. Extraction strategy and compatibility rules

1. Treat the proposed runtime/graph package as a target layout, not an immediate move.
2. Preserve runtime.graph imports by making runtime/graph/__init__.py the compatibility facade for the full existing public surface. Do not leave a competing runtime/graph.py module beside the package.
3. Preserve runtime.graph_store, runtime.application_registry and runtime.graph_supervisor as thin compatibility facades that re-export the new internal implementations.
4. Keep runtime.cas as the storage boundary until a separately audited storage package batch is authorized.
5. Keep runtime.supervisor.Supervisor unchanged and distinct from GraphApplicationSupervisor.
6. Freeze the exact serialized formats above before moving modules. Any schema change requires a new version and migration tests.
7. GraphMetadataProvider/lease protocol and bounded artifact-read contract are explicit. Catalog publication ownership and GC manifest semantics remain open; F3 filesystem verification is required before B1 acceptance.
8. Add import/public-symbol/plan-hash/serialized-format/lease-GC tests before changing paths.
9. Do not run B1 filesystem tests on the daily host. B0 VM approval does not carry forward.

## 9. B1 exit gate

B1 remains OPEN until:

- B1-F1 through B1-F10 have an explicit disposition (fix, defer with risk, or reject with rationale).
- Compatibility import facades and the public export manifest are tested.
- Graph plan hashes and graph catalog/registry serialized formats remain compatible.
- CAS root pin, active lease and GC behavior have tests covering publication, runtime lifetime, process exit and collection.
- Chunk manifest integrity/bounds and GC reachability semantics have tests.
- GraphApplicationSupervisor remains explicitly in-process and separate from the OS Supervisor.
- Required filesystem integration tests have been run on a separately approved disposable isolated target.
- Diff review and git diff --check pass.

**Current B1 state:** static audit complete; F1/F6/F10 contract slices ACCEPTED; F3 pure bounded-reader contract slice ACCEPTED with filesystem verification OPEN; public API/plan/catalog/Registry golden fixtures ACCEPTED; combined selected pure regression 53 passed; F2 lease-handoff design specified but implementation pending; no package/import-path movement; B1 filesystem integration remains unverified; exit gate open.
