# W1.13-B1 F3 — Bounded Artifact Contract Slice

**Status:** ACCEPTED — PURE CONTRACT / MEMORY SLICE; FILESYSTEM VERIFICATION OPEN  
**Date:** 2026-12-05  
**Normative standard:** `records/W1_13_B1_F3_BOUNDED_ARTIFACT_ACCEPTANCE_STANDARD_2026-12-05.md`

## 1. Implementation

- Added `runtime.storage_contracts.BoundedBlobReader` with the explicit `get_bounded(digest, max_bytes)` contract.
- Added `validate_chunk_manifest_v0()` to validate the legacy unversioned manifest's exact fields, digest, size cap, chunk size/count, expected count and chunk digest syntax before reading chunks.
- Added `CASStore.get_bounded()`:
  - raw blobs use the existing no-follow, regular-file, bounded reader and verify the requested SHA-256;
  - manifests are opened with O_NOFOLLOW/O_NONBLOCK, checked as regular files, capped at 1 MiB before JSON parsing;
  - every chunk is read with its exact expected size as the bound, then length and chunk SHA-256 are checked;
  - reconstructed artifact length and final SHA-256 are checked.
- Changed `GraphRuntime.bind_lazy()` to require the bounded-reader contract at activation time, pass an explicit size ceiling, defaulting to 64 MiB, and reject oversized/non-bytes/hash-mismatched results before calling the application factory.
- Existing unbounded `CASStore.get()` and `get_blob()` remain for legacy callers. GraphRuntime lazy activation no longer falls back to them.

## 2. Pure contract / memory test command

~~~bash
python3 -m py_compile runtime/cas.py runtime/graph.py runtime/graph_codec.py runtime/graph_store.py runtime/storage_contracts.py tests/test_cas_manifest_contract.py tests/test_graph_artifact_contract.py tests/test_cas_bounded_read.py

python3 -m pytest -q \
  tests/test_cas_manifest_contract.py \
  tests/test_graph_artifact_contract.py \
  tests/test_graph_provider_contract.py \
  tests/test_graph_catalog_contract.py \
  tests/test_cas_bounded_blob.py \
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
  tests/test_graph_runtime.py::test_lazy_expansion_detects_cycle_crossing_deferred_boundary \
  tests/test_graph_runtime.py::test_lazy_expansion_detects_version_conflict_with_active_plan \
  tests/test_graph_runtime.py::test_presentation_graph_nodes_and_typed_edges_are_not_runtime_dependencies \
  tests/test_supervisor.py

git diff --check
~~~

## 3. Result

**49 passed in 0.18s**

- py_compile: PASS.
- Pure manifest contract tests: PASS.
- In-memory GraphRuntime bounded-reader contract tests: PASS.
- Existing mocked bounded raw-blob tests: PASS.
- Selected pure Graph / GraphSupervisor regressions: PASS.
- git diff --check: PASS.

## 4. Filesystem tests authored but NOT RUN

`tests/test_cas_bounded_read.py` covers real raw blob reads, chunked manifest reconstruction, aggregate size rejection, tampered chunk rejection, malformed manifest rejection, manifest symlink rejection and oversized manifest rejection.

This file contains `tmp_path` and real CAS filesystem operations. It was compiled but **not executed** on the daily host. It requires a separate disposable isolated target approval before execution. B0 VM approval does not extend to B1.

## 5. Limits and residual risk

- The 64 MiB default bounds artifact content size, not total process peak RSS; bytearray and immutable bytes conversion can temporarily duplicate payload memory.
- Manifest v0 remains unversioned for compatibility. This slice validates it strictly but does not migrate to a versioned v1 schema.
- Legacy `CASStore.get()` and `get_blob()` remain unbounded and symlink-following APIs. They must not be used for new security-sensitive artifact activation.
- This does not prove durable root pinning, lease/GC behavior, cross-process fencing, filesystem race freedom, process isolation, L5 or hardware safety.

F3 pure contract/memory slice ACCEPTED; F3 filesystem verification remains OPEN. B1 remains OPEN; no module extraction, commit or push was performed.
