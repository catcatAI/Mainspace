# Graph-Native Application Architecture

**Status:** Prototype / Phase 6 foundation  
**Scope:** Software-only architecture and tests. No kernel, device, guest, or hardware integration.

## 1. Design objective

Mainspace applications should be represented internally as a graph of independently
addressable nodes and typed relationships. A directory tree may remain as a
compatibility projection, but it must not be the authoritative dependency or
execution model.

The target flow is:

1. Register immutable, versioned nodes.
2. Connect them with typed edges.
3. Resolve an application root and its transitive execution dependencies.
4. Validate missing nodes, version constraints, ABI/trust metadata, and cycles.
5. Produce an immutable, content-identified Execution Plan.
6. Bind runtime implementations to pinned node identities.
7. Execute through explicit node handles and rights.

The first implementation deliberately stops before process launch, dynamic
linking, filesystem projection, persistent graph storage, or kernel enforcement.

## 2. Node model

The initial node kinds are:

- APPLICATION — application identity and declared entry.
- EXECUTABLE — executable entry point or code object.
- LIBRARY — reusable implementation or formula module.
- RUNTIME — runtime contract required by an application.
- DATA / CONFIG — application state and configuration.
- RESOURCE — non-code resources.
- CAPABILITY — authority represented as a graph object.
- SERVICE — shared service endpoint.

Each node has:

- stable node ID derived from kind, logical name, version, content hash, ABI, and trust label;
- logical name and explicit version;
- SHA-256 content identity;
- ABI identifier;
- trust label;
- metadata.

Node identity is immutable. Updating code creates a new version/hash node; it
does not mutate the old node in place.

## 3. Typed relationships

Initial edge vocabulary:

| Relation | Meaning | Included in execution resolution |
|---|---|---:|
| requires | hard dependency | yes |
| uses | implementation/data dependency | yes |
| calls | callable dependency | yes |
| loads | deferred dependency declared by the app | no in initial closure; expanded on first handle call |
| provides | node provides a named interface | no |
| owns | lifecycle/ownership relationship | no |
| grants | authority/capability relationship | no |
| version_of | version lineage | no |

An edge may carry an exact version constraint. The MVP uses exact-version
constraints rather than a full semantic-version range solver.

## 4. Resolver and execution plan

The resolver performs a depth-first traversal of hard resolution edges
(`requires`, `uses`, `calls`). `loads` edges are recorded as deferred dependencies:
the target identity/content metadata is pinned in the root plan hash, but the
target and its subgraph are not included in the active node closure. On first
handle call, the runtime expands the target's hard dependencies against the
immutable graph snapshot, checks the ancestry for cross-boundary cycles, checks
version conflicts against the already active plan, then merges the expansion.
Nested `loads` edges remain deferred and can be bound when they become visible
in the runtime's deferred set.

The resolver rejects:

- missing root or edge endpoints;
- dependency cycles;
- two versions of the same (kind, logical name) in one resolved closure;
- an edge whose exact version constraint does not match its target.

The result contains a deterministic active dependency order, a node index,
a deferred frontier, and a SHA-256 plan hash derived from the root, active node
identities/content hashes/versions/ABIs, in-plan edges, and the direct deferred
target identities/metadata. Plans from the same registry revision share one
immutable GraphSnapshot, including its node map, edge tuple, and prebuilt
outgoing-edge index. Registry mutation publishes a new snapshot; existing plans
retain the old snapshot and therefore cannot observe later graph mutations.
Plan-local active/deferred indexes remain proportional to the resolved closure
and frontier rather than duplicating the complete registry map.

Runtime code should resolve once and retain the plan. Hot-path calls should
use a pinned node ID/handle, not repeatedly traverse the graph.

When callers omit an artifact hash, the MVP computes a deterministic descriptor
hash placeholder; this is not the implementation byte hash. Production nodes
must use the CAS/blob digest and verify bytes before binding. The plan hash is
an identity for the resolved plan, not a digital signature or proof of publisher
authenticity.

## 5. Runtime handles and authority

The software prototype binds a callable implementation to an active node or a
node declared on the plan's deferred frontier. A NodeHandle contains the node ID
and a rights set. The runtime rejects nodes outside those sets, unknown/stale/
forged handles, and calls without call/execute rights.

For lazy bindings, the runtime fetches the node's artifact from CAS only on the
first call through the bounded `BoundedBlobReader.get_bounded()` contract.
The default artifact content ceiling is 64 MiB (callers may select a smaller or
larger explicit ceiling); raw blobs and legacy chunk-manifest v0 content are
hash-verified, and manifest metadata is capped at 1 MiB. A lock ensures
concurrent first calls share one load. The engineering calculator stores Python source descriptors in CAS;
its factory maps verified descriptors to already-imported functions. It does
not execute source bytes from CAS. The bounded reader has pure contract tests,
but its real filesystem/no-follow path tests remain pending a separately approved
disposable target. This validates demand loading and content integrity, not arbitrary
binary loading or code sandboxing.

This is only an in-process policy demonstration. It is not a security boundary:
Python objects and callables are not isolated from hostile code. Production
Mainspace must connect handles to the existing contract Handle/Rights model,
broker validation, trust verification, and L5 process isolation. Graph identity
does not replace L5 isolation.

## 6. Engineering calculator validation app

Location: `examples/engineering_calculator/`

The calculator models the application, executable entry point, runtime, SI
units, and formulas as separate nodes. Formula/unit source descriptors are stored
in a disposable CAS workspace, and implementation bindings are loaded on first
use after content-hash verification. It validates:

- F = m × a;
- p = F / A, including a positive-area guard;
- V = I × R;
- P = V × I;
- unit conversion with dimension compatibility checks.

Formula implementations are separately bindable. The calculator resolves its
application graph once and invokes formulas through NodeHandles. It does not
use filesystem paths to select formulas.

Run:

    python3 -m examples.engineering_calculator.app

Run focused tests:

    python3 -m pytest -q tests/test_graph_runtime.py tests/test_engineering_calculator.py

This is a demonstration and regression fixture, not a certified engineering
calculator. It lacks uncertainty propagation, tolerance analysis, material
properties/limits, standards tables, and a complete dimensional algebra.

## 7. Advantages and trade-offs

### Expected advantages

- Direct identity-based lookup instead of directory traversal.
- Shared immutable libraries/runtime nodes across applications.
- Explicit dependency and version relationships.
- Reproducible execution plans and auditable dependency closure.
- Localized updates and future snapshot/rollback support.
- Fine-grained capability association at node/edge level.
- Lazy activation can be added without making paths authoritative.

### Costs and unresolved design work

- Graph metadata, indexes, resolver, and garbage collection add complexity.
- Version conflicts and ABI compatibility need a real solver/policy.
- Dynamic loading and runtime-discovered dependencies can make a static graph
  incomplete.
- Mutable data/config/cache need separate lifecycle and consistency semantics.
- Trust, signatures, revocation, atomic publication, and provenance are not
  implemented by content hashes alone.
- Legacy applications still need a path-based compatibility projection.
- Deferred expansion currently uses a frozen in-memory graph snapshot; it does not
  fetch remote graph fragments or update the graph registry. One full node/edge
  snapshot is retained per live registry revision, shared by all plans on that
  revision. Old snapshots remain alive while old plans reference them; memory can
  therefore grow with the number and size of concurrently retained revisions.
- The registry snapshot itself is still O(total graph size); this phase removes
  per-plan full-graph duplication, not the need for a future persistent/partitioned
  graph index or on-demand metadata retrieval.
- Nested deferred nodes require their provider/factory to be registered after the
  parent expansion exposes the nested edge.
- The in-memory graph is not yet persistent; GraphRuntime's lazy load path is
  synchronized, but graph registry publication and mutation are not concurrent-safe.

## 8. Phased implementation

### Phase 6.1 — Identity and graph substrate
- [x] Node kinds, stable IDs, content hashes, ABI/trust metadata.
- [x] Typed edges.
- [x] In-memory graph registry.
- [x] Missing endpoint validation.

### Phase 6.2 — Dependency resolution
- [x] Transitive dependency closure.
- [x] Cycle rejection.
- [x] Exact version constraints and conflict rejection.
- [x] Deterministic immutable execution plan and plan hash.
- [x] Deferred `loads` edges and first-use subgraph expansion with cycle/version checks.
- [x] Shared immutable registry snapshots with revision publication and indexed outgoing edges.
- [ ] Semantic version ranges, ABI compatibility policy, optional dependencies.

### Phase 6.3 — Handle-based execution prototype
- [x] Bind implementation to pinned node.
- [x] Direct node-handle invocation.
- [x] Basic call/execute right check.
- [ ] Integrate Mainspace contract Handle/Rights and broker.
- [x] Verify CAS artifact bytes against pinned content hash before lazy factory binding.
- [ ] Load and execute arbitrary binary/module artifacts through a separately isolated loader.

### Phase 6.4 — Reference application
- [x] Engineering calculator with graph-resolved formula nodes.
- [x] Unit conversion and dimensional category guard.
- [x] CAS-backed lazy loading on first formula use; concurrent first calls share one load.
- [x] Initial application plan excludes formula/unit subgraphs; first call expands only the selected formula and hard dependencies.
- [x] Shared-library identity and immutable old-plan/new-version switching tests.
- [x] Formula provenance record includes node ID/version/content hash, plan hash, inputs, and result.
- [ ] Durable calculation audit log and signed provenance.

### Phase 6.5 — Persistence and lifecycle
- [ ] Graph serialization and schema migration.
- [ ] Atomic graph publication.
- [ ] Reference pinning, snapshots, rollback, and garbage collection.
- [ ] Mutable data/config nodes separated from immutable code nodes.

### Phase 6.6 — Compatibility and integration
- [ ] Legacy filesystem projection.
- [ ] Manifest integration.
- [ ] Full CAS/catalog integration, graph persistence, and artifact lifecycle; the prototype lazy runtime already verifies CAS bytes.
- [ ] Lifecycle, trust, catalog, and Mainspace object-manager integration.

## 9. Acceptance criteria for this prototype

- Same graph resolves to the same plan hash.
- Unrelated nodes are absent from the execution plan.
- Missing nodes, cycles, and conflicting versions fail closed.
- A runtime cannot bind a node outside the active plan or currently declared deferred frontier.
- `loads` targets remain outside the initial active closure and expand only on first call.
- A handle without call/execute rights cannot invoke code.
- Calculator formulas are called by graph node handles.
- Invalid unit dimensions and invalid formula domains are rejected.
- Tests remain pure software tests and do not invoke L5, KVM, namespace,
  Landlock, devices, privileged operations, or host hardware interfaces.


## 10. Phase 6.8A — CAS-backed sharded graph catalog

Added `runtime/graph_store.py` with `CASGraphCatalog`. This is the first
persistent graph-metadata layer; it is deliberately separate from executable
artifact blobs and from the existing in-memory `ApplicationGraph`.

Publication writes:
- one small root catalog containing format version, graph revision/hash, and
  shard-key to CAS-digest mappings;
- per-shard node descriptors and source-local outgoing edges;
- all serialized objects as SHA-256-addressed CAS blobs.

A node is assigned to a deterministic shard using a short hash prefix of its
node ID. Opening a catalog reads only the root catalog. `node(id)` and
`outgoing(id)` load the corresponding shard on demand, verify its CAS digest,
and cache it for subsequent reads. Node deserialization also recomputes and
checks stable node identity.

`resolve_metadata(root)` walks hard dependencies and pins the identity of
direct `loads` targets, but does not fetch the outgoing metadata of those
deferred targets. A later explicit `node(id)` / `outgoing(id)` access can
expand that boundary. This is a storage/catalog primitive: it does not yet
construct the production `ExecutionPlan` directly from CAS shards, nor does
it replace `ApplicationGraph.resolve`. The next integration step must move
cycle, version, ancestry, plan-hash, and deferred-frontier validation into a
resolver that consumes this catalog API.

The root catalog still contains one entry per populated shard, while each
loaded shard contains only a partition of the graph. This reduces metadata
read amplification and avoids loading all node descriptors at open time; it
does not yet provide a fully distributed index, shard compaction, atomic
multi-writer publication, schema migration, signature verification, or GC
root registration. CAS garbage collection must not run while a published
catalog is expected to remain live unless its root and shard digests are
explicitly protected.

Focused validation:
- `python3 -m pytest -q tests/test_graph_store.py tests/test_graph_runtime.py tests/test_engineering_calculator.py tests/test_cas.py`
- 43 tests passed.
- Python compilation and `git diff --check` passed.
- Tests use temporary directories and software-only CAS operations.


## 11. Phase 6.8B — Provider-backed catalog resolution

`CASGraphCatalog.resolve(root_id)` now constructs an `ExecutionPlan`
directly from sharded CAS metadata instead of materializing an
`ApplicationGraph` or full `GraphSnapshot`.

The catalog resolver:
- fetches the root node and its outgoing resolution edges;
- traverses hard dependencies (`requires`, `uses`, `calls`);
- fetches and pins the descriptor for each direct `loads` target;
- does not fetch outgoing edges or transitive descendants behind a deferred
  target;
- validates missing nodes, exact edge constraints, dependency cycles, and
  conflicting versions;
- creates the same deterministic plan hash as the in-memory resolver for
  equivalent graph content;
- retains only metadata actually reached during resolution in the plan's
  partial node map.

The catalog exposes `loaded_shards` and `shard_read_count` for observability.
A 10,000-unrelated-node fixture confirms that resolving a small application
does not materialize the entire graph: the resulting plan contains only its
root, one hard dependency, and one deferred target identity, and loads fewer
shards than the catalog contains.

Important boundary: this phase produces a catalog-backed ExecutionPlan, but
the existing GraphRuntime deferred expansion path still expects the in-memory
GraphSnapshot. Catalog-backed runtime activation/expansion must be added before
this plan can be used for lazy calls end-to-end. Until then, use the catalog
resolver for metadata resolution and validation only. The catalog root index
also remains a small all-shards directory; a multi-level index may be needed
for extremely large graphs.

Focused validation:
- 46 tests passed across graph store, graph runtime, calculator, and CAS.
- Catalog and in-memory resolver plan hashes match for equivalent fixtures.
- 10,000-node unrelated-population test passed.
- Python compilation and `git diff --check` passed.


## 12. Phase 6.8C — CAS-backed Runtime activation

ExecutionPlan now optionally retains a metadata provider. Plans produced by CASGraphCatalog.resolve() retain that exact immutable catalog instance. GraphRuntime detects this provider and asks it to resolve deferred dependencies when a deferred node is first called, rather than requiring an in-memory GraphSnapshot.

The catalog implements resolve_deferred(node_id, dependencies) by resolving the deferred root against each recorded ancestry path. This fetches only the metadata shards needed for that activation, checks cycles and edge version constraints, and preserves nested LOADS as deferred. Runtime then checks newly resolved nodes against already-active logical node identities and rejects conflicting versions before adding them to the active set.

Only after successful metadata activation does the runtime retrieve the node's executable artifact from CAS, verify its SHA-256 against the pinned descriptor, and invoke the application-controlled factory. Repeated calls use the already-created implementation and do not repeat metadata activation or artifact loading.

Tests now exercise an end-to-end catalog plan → runtime → deferred activation → CAS artifact flow, including nested deferred dependencies and old-catalog pinning across a later publication.

Boundary and remaining work:
- This remains an in-process software runtime; it is not a sandbox and does not execute arbitrary CAS bytes. Factories are trusted application adapters.
- The CAS catalog object is treated as immutable by convention, but its public shards dictionary is not yet wrapped in a read-only mapping. A follow-up hardening pass should freeze catalog root metadata and validate the full root schema.
- CAS GC root registration, concurrent catalog publication, signatures, schema migration, bounded shard cache/eviction, and a multi-level root index remain future work.
- The current runtime activation is synchronized by its existing runtime lock; catalog shard cache reads are synchronized independently.

Focused validation:
- 48 tests passed across graph store, graph runtime, calculator, and CAS.
- Catalog-backed lazy activation, nested deferred activation, and publication pinning tests passed.
- Python compilation and git diff --check passed.


## 13. Phase 6.9A — CAS Root Pinning and Graph-aware Mark/Sweep

CASStore now supports an explicit persistent root registry (`roots.json`) with `pin_root`, `unpin_root`, and `list_roots`. Root records are schema-checked and atomically replaced. The graph catalog shard index is exposed as a read-only mapping both after publish and open; catalog opening validates the root format, revision, graph hash, and shard digest syntax.

CAS garbage collection now performs mark-and-sweep from two sources: existing chunk manifests and explicitly pinned roots. A pinned graph catalog retains its root blob, every referenced metadata shard, and every node `content_hash` artifact. Multiple catalog roots can share an artifact; it remains reachable until the final root is unpinned. Unpinning only removes the persistent root; reclamation occurs on a later GC pass.

Safety behavior: malformed root registries, missing/corrupt pinned roots, invalid graph shard references, and malformed pinned graph shards abort collection before the sweep phase. Opaque pinned roots retain their own blob but are not recursively interpreted. This is conservative for graph roots; it is not a general arbitrary-object graph tracer.

Validation added for immutable shard indexes, pinned graph root retention, artifact retention, unpin reclamation, and shared artifact lifetime across multiple catalog roots. Focused suite: 52 tests passed; Python compilation and git diff --check passed.

Remaining lifecycle work: runtime-scoped transient leases (so active processes can protect roots without manually managed persistent pins), CAS transaction/concurrency semantics for simultaneous GC and writes, crash-durable fsync for the root registry directory, signature/trust policy for catalog publication, and generic typed reference tracing beyond graph catalog node content hashes. At the end of Phase 6.9A, the root registry still lacked cross-process lease coordination; Phase 6.9B below adds that missing runtime-lifetime layer.


## 14. Phase 6.9B — Runtime Leases and Cross-Process GC Coordination

A catalog-backed `GraphRuntime` now acquires a transient lease on its exact
catalog root during construction. The lease is independent of persistent
`pin_root` state: persistent pins survive process lifetime, while runtime
leases exist only while the runtime is open. `close()` is idempotent, clears
runtime bindings, and releases the lease; the runtime also supports `with`
context management. Operations that create or use handles reject a closed
runtime.

The lease uses a per-catalog advisory `flock` shared lock. GC takes an
exclusive global coordination lock, scans lease lock files, and treats every
root whose per-root lock is held as a mark root. Lease acquisition and
persistent pin/unpin transitions take the global shared lock, preventing GC
from observing a half-completed root transition. Kernel lock ownership means
process termination releases the lease without PID bookkeeping or stale-PID
recovery. Multiple runtimes hold independent shared locks; closing one does
not release another runtime's protection.

CAS blob writes, chunk-manifest writes, and graph-catalog publication now
participate in the same shared coordination domain so GC cannot interleave
with a multi-blob `put` or a catalog's shard/root publication. This is local
filesystem advisory locking, not a distributed lock service; correctness
assumes all writers and collectors use this CASStore implementation and the
same underlying filesystem supports `flock` semantics. Lease lock files are
small persistent coordination files and are not themselves CAS blobs.

Validation added:
- active runtime keeps an otherwise-unpinned catalog, shards, and artifacts
  through GC;
- closing one of two runtimes does not release the other's lease;
- context-manager exit releases the lease and repeated close is harmless;
- a separate process can hold a lease while the parent runs GC, and GC
  preserves the catalog until that process releases its lock;
- use-after-close handle access is rejected.

Focused validation: 56 tests passed across CAS, graph catalog, graph runtime,
and the engineering calculator. Python compilation passed. All tests use
software-only temporary directories; no guest, kernel isolation, or hardware
experiments were run.

Remaining boundaries:
- `flock` is advisory and filesystem-dependent; network filesystems and
  non-cooperating external writers are outside the guarantee.
- `roots.json` replacement is atomic but still lacks file+directory fsync
  crash durability.
- GC protects concurrent CASStore writes/publications that use the lock, but
  does not provide multi-writer catalog revision arbitration or signatures.
- Generic typed-reference tracing, catalog schema migration, bounded shard
  cache eviction, and multi-level root indexing remain future work.


## 15. Phase 6.9C — Crash-Durable CAS Metadata and Write Serialization

The CAS root registry now serializes cross-process pin/unpin updates with the
exclusive global coordination lock. Pinning a missing root is rejected before
publishing the registry entry. Root registry updates use unique temporary
files, fsync the temporary file, atomically replace `roots.json`, and fsync
the containing directory. This closes the previous lost-update race between
independent CASStore instances and improves rename durability.

CAS blob and chunk-manifest publication now use unique temporary files rather
than a shared fixed `.tmp` name. Blob contents are fsynced before rename and
the containing shard directory is fsynced after rename. Manifest contents and
the manifest directory receive the same treatment. Multi-blob `put` and graph
catalog publication remain protected from GC by the shared write transaction.

GraphRuntime now holds its runtime lock while invoking a node implementation.
This intentionally serializes calls within one GraphRuntime, but ensures
`close()` cannot release its catalog lease while an invocation is still using
that runtime's dependencies. Independent calculator instances remain
concurrent. `close()` waits for an in-flight call to finish.

Remaining limits: directory fsync and advisory flock guarantees depend on the
underlying filesystem and OS; this is not a distributed storage transaction.
A sudden power loss can still leave unreferenced temporary files, which are
safe orphans rather than published roots. No multi-host writer protocol,
revision compare-and-swap, signature verification, or schema migration is
implemented.

Focused validation includes concurrent independent root pins, multi-runtime
lease tests, and a close-vs-in-flight-call race test. No kernel isolation or
hardware tests are part of this phase.


## 16. Multi-Domain Concurrent Calculator Validation

The engineering calculator now includes physics, electrical, metrology, and
chemistry nodes. Chemistry includes the ideal gas law (`P = nRT/V`) and
molarity (`c = n/V`), with explicit domain checks. `EngineeringCalculator`
provides deterministic `close()` and context-manager cleanup for its runtime
and temporary CAS workspace.

`examples.engineering_calculator.concurrent` starts six independent
calculator instances through a bounded thread pool (maximum four workers;
default three). Each worker owns a separate GraphRuntime and temporary CAS
workspace. The monitor records task state, domain, formula, wall-clock start
and finish, duration, result, OS PID, plan hash, loaded node count, and CAS
bytes before cleanup. It reports explicitly that the execution mode is a
thread pool in one OS process; it does not pretend these workers are separate
OS processes.

Observed run: 6 tasks completed, 0 failed, with 3 worker threads. Physics:
117.72 N and 11772 Pa. Chemistry: 101326.671964 Pa and 0.25 mol/L.
Electrical: 24 W. Metrology: 2.5 m. Per-task duration was approximately
35.7–53.9 ms in this run; each calculator's temporary CAS held 2414 bytes
before cleanup. Read-only `/proc/self/status` sampling observed process RSS
between roughly 20,476 and 20,800 KiB during the run; process thread count
ranged from 3 to 4. All six workers reported the same OS PID, confirming
thread-level rather than process-level concurrency. RSS and thread counts are
process-global snapshots sampled at task boundaries, not per-worker resource
accounting. These timings and resource readings are a single local observation,
not a benchmark or performance guarantee.

A true multi-OS-process stress test is deliberately deferred to a disposable
VM with hard CPU, memory, process-count, and wall-time limits. The daily-use
host was not used for that experiment.

## 17. Phase 6.10 — Graph Application Supervisor (in-process MVP)

`runtime/graph_supervisor.py` adds a bounded lifecycle supervisor for multiple graph
application instances. It is deliberately an in-process manager, not an OS
process manager, scheduler, sandbox, or hardware isolation boundary.

- Each instance owns its own application object, `GraphRuntime`, handles,
  lazy-load state, and pinned `ExecutionPlan`.
- Immutable graph node definitions may be shared between plans. Runtime
  implementations and mutable execution state remain instance-local.
- `start`, `invoke`, `stop`, `snapshot`, and `close_all` expose lifecycle
  management. The default instance cap is eight (configurable, hard maximum 32).
- Stop waits for in-flight invocations before closing the application. Stop is
  idempotent. A failed invocation marks only its own instance failed; its
  runtime is closed when its in-flight calls drain. Other instances continue.
- Factory failures are recorded as failed instances and do not prevent other
  applications from starting.
- Snapshot reports each plan hash, active plan hash, active/loaded node counts,
  in-flight count, status, and error. RSS is explicitly process-global and is
  not represented as per-application memory attribution.

This MVP intentionally does not spawn subprocesses, apply CPU/RAM/process
limits, or claim per-instance CPU/memory accounting. True multi-OS-process
execution and resource enforcement remain deferred to a disposable VM with
explicit CPU, RAM, process-count, disk, and wall-clock limits. No guest,
namespace, mount, Landlock, KVM, device, or hardware integration is exercised
by this phase.

## 18. Phase 6.11 — Durable Application Registry

`runtime/application_registry.py` persists application *definitions* separately
from live application instances. Each registry entry pins an immutable graph
catalog hash, root node ID, and resolved Execution Plan hash. On reopen,
`resolve(application_id)` reopens that exact CAS catalog, resolves the root,
and rejects any plan-hash mismatch. It does not restore a live Runtime, handles,
loaded Python objects, process memory, or task state.

The registry snapshot is itself a content-addressed CAS blob. A small durable
pointer file selects the current snapshot; updates use a cross-process advisory
lock, atomic pointer replacement, file fsync, and directory fsync. New snapshots
are pinned atomically against CAS GC before the pointer is switched. The CAS GC
mark phase understands `mainspace.application-registry/1` and recursively
retains every referenced graph catalog, its shards, and node artifact hashes.
Unregistering the final application reference allows those graph objects to be
collected on the next GC, unless another root/lease retains them.

A crash after pinning a new snapshot but before pointer replacement can leave
an extra pinned snapshot. This is a safe retention leak, not data loss; automatic
orphan-pin reconciliation is not yet implemented. Cross-host/distributed
locking is not supported; the lock protocol assumes cooperating processes on
a filesystem with reliable `flock` and atomic rename semantics.

`GraphApplicationSupervisor.start_registered()` resolves the persisted
catalog/plan and asks a caller-supplied factory to create a fresh Runtime. This
separates durable application identity from ephemeral execution state. True OS
process restoration, scheduler recovery, and resource limits remain future
VM-only work.


## 19. Phase 6.12 — Immutable Application Versions and Transactional Activation

`runtime/application_registry.py` now stores a version map per application and one active-version pointer. Registry format is `mainspace.application-registry/2`. A v1 single-definition snapshot remains readable and is migrated in memory to version "1"; the first successful mutation publishes v2. Existing v1 snapshots remain GC-readable.

- `register_version(app_id, version, catalog_hash, root_node_id)` validates and resolves the exact catalog before publishing an immutable named version. Re-registering the same identity is idempotent; changing an existing version's catalog/root/Plan is rejected.
- `activate_version()` atomically changes the active pointer and records the previous active version. `rollback()` switches to that retained previous version. Failed/missing activation leaves the active pointer unchanged.
- `resolve(app_id, version=None)` resolves either the active version or an explicitly pinned version and verifies the Plan Hash. Supervisor resolves the selected version explicitly, so a concurrent activation cannot make the instance's recorded version disagree with its Plan.
- `remove_version()` refuses to remove the active version. Removing a previous version clears the rollback pointer. Registry references to every retained version keep all corresponding catalogs/shards/artifacts alive.
- `GraphApplicationSupervisor.start_registered(..., version=...)` records the selected application version in each instance. Existing instances retain their original Plan/Runtime after activation; new instances use the new active version.
- GraphRuntime obtains its own CAS root lease from the catalog metadata provider. If a version is removed from the registry while an old Runtime is still alive, its lease continues to protect the catalog and artifacts until Runtime.close().
- Publication remains pin-new-snapshot → atomic pointer replace + fsync → unpin-old-snapshot. A crash before pointer replacement may leave an extra pinned snapshot (safe retention leak). Multi-host coordination remains unsupported.

Validation (software-only):
- Legacy v1 registry read and first-write migration to v2.
- Immutable version registration and idempotence.
- Active version switch, explicit old-version resolution, rollback and failed activation.
- Old/new Supervisor instances run different pinned plans concurrently.
- GC retains all registered versions; after removing an old version it remains protected by a live Runtime lease, then becomes collectible after Runtime.close().
- Focused validation: 79 tests passed across registry, supervisor, graph store, CAS, graph runtime and engineering calculator suites.
- No OS process, guest, kernel integration, device, GPU, or hardware experiment was run.

## 20. Presentation Graph Vocabulary and Metadata Resolution Boundary

The graph registry now includes dedicated NodeKind values for presentation
applications, windows, workspaces, scenes, widgets, semantic nodes, themes,
design tokens, art/font/material/model assets, animation/timeline, audio
assets/scenes/policies, input profiles, gesture maps, renderers, audio backends
and accessibility profiles. Descriptive relations include CONTAINS, RENDERS,
STYLES, REFERENCES, ANIMATES, EMITS, SPATIALIZES, RECEIVES_INPUT,
EXPOSES_SEMANTICS, SUBSTITUTES_FOR, LOCALIZED_AS, REQUIRES_CAPABILITY,
USES_BACKEND, AUTHORED_BY and LICENSED_UNDER.

These descriptive relations are persisted in graph snapshots and CAS shards,
but are deliberately excluded from the executable dependency closure. During
this work a mismatch was found: `CASGraphCatalog.resolve_metadata()` initially
followed every outgoing relation, unlike the in-memory resolver. It now filters
through `RESOLUTION_RELATIONS`, matching the hard REQUIRES/USES/CALLS/LOADS
boundary. A presentation scene referencing a theme or audio scene therefore
does not activate those nodes as executable dependencies. Regression coverage
checks both graph and CAS-backed resolution.


## 21. Catalog publication-to-Registry lease handoff (W1.13-B1 F2)

`CASGraphCatalog.publish()` now acquires a temporary root lease while its shared CAS write transaction is still active. The returned catalog object owns this publication lease and exposes `close()` plus context-manager support. Callers must keep the publication handle alive until another owner (normally `ApplicationRegistry.register_version()`) has acquired its own retention mechanism, then close the publication handle. The preferred handoff is:

```python
with CASGraphCatalog.publish(graph, store) as catalog:
    registry.register_version(app_id, version, catalog.catalog_hash, root_node_id)
```

`register_version()` acquires its own temporary lease before resolving the catalog and keeps it through Registry snapshot pin + pointer replacement. Exiting the `with` then releases only the publisher lease. Closing a catalog releases only its publication lease; it does not release a separate `GraphRuntime` lease. For read-only reopening, `CASGraphCatalog.open()` does not acquire a publication lease.

`ApplicationRegistry.register_version()` acquires its own temporary root lease before opening or resolving the catalog. It holds that lease through plan validation, immutable Registry snapshot creation, persistent snapshot pinning and pointer replacement. The lease is released on success, idempotent return or exception. If root acquisition fails, registration fails closed before catalog resolution. Pointer-publication compensation remains responsible for removing a newly pinned Registry snapshot if pointer replacement fails; the caller's publication lease is independent and remains active until the caller closes it.

This is a two-stage process-lifetime handoff, not a new persistent pin format or durable fencing protocol. Kernel process exit releases the transient flock. F2 real GC/process/rename/lease integration acceptance requires a separately approved disposable target; pure-memory contract tests do not prove filesystem race freedom. The implementation and remaining coverage are tracked in `records/W1_13_B1_F2_CATALOG_LEASE_ACCEPTANCE_STANDARD_2026-12-05.md` and `records/W1_13_B1_F2_PURE_CONTRACT_SLICE_2026-12-05.md`.
