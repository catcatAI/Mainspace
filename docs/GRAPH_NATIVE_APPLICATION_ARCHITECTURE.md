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
target identities/metadata. The prototype retains a frozen in-memory registry
snapshot as resolver backing data; unrelated nodes are not active or addressable
through `plan.node()`, but snapshot metadata is still retained in memory.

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
first call, verifies SHA-256 against the pinned node content hash, then invokes
an application-supplied factory. A lock ensures concurrent first calls share
one load. The engineering calculator stores Python source descriptors in CAS;
its factory maps verified descriptors to already-imported functions. It does
not execute source bytes from CAS. This validates demand loading and content
integrity, not arbitrary binary loading or code sandboxing.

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
  fetch remote graph fragments or update the graph registry. The prototype plan
  retains this registry snapshot, so metadata memory is still O(total graph size)
  even though the active execution closure is demand-expanded.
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
