# W1.13-B1 Graph Contract Slice — Execution Record

**Status:** ACCEPTED — F1/F6/F10 CONTRACT SLICE ONLY  
**Date:** 2026-12-05  
**Normative standard:** `records/W1_13_B1_CONTRACT_SLICE_ACCEPTANCE_STANDARD_2026-12-05.md`  
**Audit:** `research/MAINSPACE_B1_GRAPH_NATIVE_BOUNDARY_AUDIT_2026-12-05.md`  
**Risk disposition:** `records/W1_13_B1_RISK_DISPOSITION_2026-12-05.md`

## 1. Changes

- Added `GraphRootLease` and `GraphMetadataProvider` Protocols in `runtime/graph.py`.
- Typed `ExecutionPlan.metadata_provider` as `GraphMetadataProvider | None`.
- Made `CASGraphCatalog` explicitly implement `GraphMetadataProvider`.
- Added storage-independent `runtime/graph_codec.py` with `canonical_json()`.
- Changed graph model and graph catalog hashing/serialization to use the shared codec. Valid canonical encoding is unchanged.
- Removed graph_store's import of the private `runtime.graph._canonical` helper.
- Added pure validators for graph catalog roots and shards:
  - lowercase SHA-256 syntax for graph_hash and shard digests;
  - non-boolean non-negative revision;
  - strict shard-key format;
  - node descriptor identity and shard ownership;
  - duplicate-node rejection;
  - outgoing source ownership and source-key consistency;
  - target node-ID syntax, valid relation and constraint type.
- Cross-shard target existence remains a resolver responsibility.

No module was moved. No CAS or Registry persistence behavior was changed.

## 2. Exact acceptance command

~~~bash
python3 -m py_compile runtime/graph.py runtime/graph_codec.py runtime/graph_store.py tests/test_graph_provider_contract.py tests/test_graph_catalog_contract.py

python3 -m pytest -q \
  tests/test_graph_provider_contract.py \
  tests/test_graph_catalog_contract.py \
  tests/test_graph_runtime.py::test_resolution_pins_transitive_nodes_and_stable_plan_hash \
  tests/test_graph_runtime.py::test_missing_root_or_edge_endpoint_rejected \
  tests/test_graph_runtime.py::test_dependency_cycle_rejected \
  tests/test_graph_runtime.py::test_version_conflict_rejected_for_same_logical_node \
  tests/test_graph_runtime.py::test_plan_does_not_resolve_unrelated_nodes \
  tests/test_graph_runtime.py::test_runtime_uses_pinned_handle_and_enforces_rights \
  tests/test_graph_runtime.py::test_unpinned_node_cannot_be_bound \
  tests/test_graph_runtime.py::test_node_identity_and_plan_hash_pin_trust_metadata \
  tests/test_graph_runtime.py::test_two_applications_share_one_library_node \
  tests/test_graph_runtime.py::test_new_graph_version_does_not_mutate_existing_execution_plan \
  tests/test_graph_runtime.py::test_plan_hash_pins_metadata_even_when_artifact_hash_is_same \
  tests/test_graph_runtime.py::test_load_edges_are_deferred_until_explicit_expansion \
  tests/test_graph_runtime.py::test_presentation_graph_nodes_and_typed_edges_are_not_runtime_dependencies \
  tests/test_supervisor.py

git diff --check
~~~

## 3. Result

**27 passed**

- pytest: **27 passed in 0.14s**
- py_compile: PASS
- git diff --check: PASS
- No test created a CASStore, temporary filesystem tree, Unix socket, lock file or subprocess.
- No filesystem-backed graph/CAS/Registry test was run.
- No VM, Guest, L5, namespace, mount, Landlock, seccomp, device, firmware, driver, DMA, PCIe, GPU or physical hardware test was run.

One initial test attempt had 26 passed and one failed because the test used `issubclass()` on a Protocol that was not decorated with `runtime_checkable`. The assertion was corrected to verify explicit Protocol inheritance through the class MRO. The final exact run above passed. This was a test assertion correction, not a runtime implementation defect.

## 4. Residual B1 blockers

- F2: catalog publication/persistent root ownership handoff.
- F3: bounded artifact reads for raw and chunk-manifest content.
- F4: harden or explicitly quarantine legacy symlink-following raw reads.
- F5: versioned chunk-manifest integrity and reachability-aware GC semantics.
- F7: retain software-only trust/rights limitation.
- F8: Registry and GraphApplicationSupervisor remain opt-in; no OS boot wiring.
- F9: split graph model/resolver/runtime behind compatibility facades.
- Full public export, plan-hash, catalog and registry golden fixtures.
- Filesystem-backed CAS/Registry/lease/GC integration suite on a separately approved disposable isolated target.

B1 remains OPEN. This record accepts only the F1/F6/F10 contract slice.

No commit or push was performed.
