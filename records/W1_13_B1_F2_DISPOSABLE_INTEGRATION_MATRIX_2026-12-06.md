# W1.13-B1-F2 — Disposable-Target Integration Execution Matrix

**Date:** 2026-12-06  
**Status:** ACCEPTED — 10 disposable-VM integration tests passed  
**Acceptance standard:** `records/W1_13_B1_F2_CATALOG_LEASE_ACCEPTANCE_STANDARD_2026-12-05.md`  
**Static review:** `records/W1_13_B1_F2_STATIC_API_CALLSITE_REVIEW_2026-12-06.md`

## 1. Authorization boundary

This document prepares the exact behavioral matrix only. It is **not** permission to launch a VM or execute filesystem/process tests. A separate explicit user approval is required for one bounded disposable QEMU/KVM run. The B0 approval and F3 six-test approval do not authorize F2.

The target must be a fresh, one-shot, RAM-only guest using the already reviewed B0 containment profile as the baseline. Before execution, re-verify and record the exact QEMU command, guest kernel/initramfs hashes, vCPU/RAM, timeout, process/file limits, no network, no shared folders, no writable host filesystem, no block media, and no physical-device passthrough. Do not silently weaken or infer missing profile values. If the exact profile cannot be reproduced and verified, do not launch.

Explicitly excluded: `tests/l5/`, namespace/unshare, mount, Landlock, seccomp integration, Mainspace KVM guest APIs, device node/ioctl, firmware/driver, DMA, VFIO/PCIe, GPU, physical storage and hardware bring-up.

## 1A. Authorization and prepared target

The user explicitly approved one bounded F2 disposable VM integration batch on 2026-12-06. The successful fresh RAM-only payload and exact profile are recorded in records/evidence/W1_13_B1_F2_VM_PROFILE_2026-12-06.txt; the 101-file source manifest is in records/evidence/W1_13_B1_F2_SOURCE_HASHES_2026-12-06.txt. Successful initramfs SHA-256: 77ec3db41bdd54691ff18432382bc360c436c10cc2f09bf26ca0e7c985dcacb8. Kernel SHA-256: 39cc3d97d415d99523754af0203f3951fa3bfdace5f3387926ccf2a7fd4fc8f0. Archive structure and all source hashes were verified before launch. Exact execution and preparation deviations are recorded in records/W1_13_B1_F2_DISPOSABLE_VM_EXECUTION_2026-12-06.md.

## 2. Required test scenarios

| ID | Scenario / proposed test boundary | Setup and synchronization | Required assertions | Invariants |
|---|---|---|---|---|
| F2-I1 | Publication lease excludes GC | Publisher publishes catalog and holds returned handle; competing GC runs in another process while lease remains held | Root and every reachable shard remain; unrelated orphan may be collected | C1, C2, C5 |
| F2-I2 | Registry handoff survives publisher close | Publish; register; close publication handle; run GC | Registry snapshot keeps catalog root, shards and referenced artifacts alive | C3, C4, C5 |
| F2-I3 | Temporary Registry lease spans resolve → pointer | Add deterministic test barrier after Registry lease acquisition / during catalog resolution; allow competing GC to complete before pointer replacement; release barrier | GC may run, but catalog root/shards remain protected by the active per-root lease; Registry pointer eventually references complete catalog; temporary lease released after publication | C3, C4, C5, C10 |
| F2-I4 | Abandoned publication is collectible | Publish without Registry pin; close handle; run GC | Root/shards become collectible; no lease remains | C2, C6 |
| F2-I5 | Publisher process exit releases lease | Child process publishes and signals readiness without registration; parent confirms liveness, then terminates child; successor GC runs | After child exit and absent persistent root, catalog becomes collectible; no surviving child | C6, C10 |
| F2-I6 | Missing/corrupt catalog fails closed | Attempt registration with missing root and separately tampered root/shard cases | No Registry pointer advancement/version publication; temporary lease released; error is explicit | C7 |
| F2-I7 | Pointer publication failure compensation | Inject deterministic pointer write/replace failure after new Registry snapshot pin; retain publisher handle | New Registry root pin compensated; pointer unchanged; Registry temporary lease released; publisher lease remains active until caller close | C4, C8 |
| F2-I8 | Exact retry and immutable payload | Register exact same app/version twice; then retry same version with different catalog/root/plan | Exact retry does not create a new revision or leak temporary lease; payload mismatch rejected; old registration unchanged | C9 |
| F2-I9 | Lock order and bounded completion | Coordinate publisher/Registry writer threads and a separate GC process with barriers and strict per-operation deadlines | All processes terminate within bounds; no deadlock, lock upgrade or orphan child | C1–C5, C10 |
| F2-I10 | Serialization/API compatibility | Run the pure golden fixture subset after integration run/source snapshot is fixed | Graph catalog /1, Registry /1 migration read, Registry /2 write, node IDs, ExecutionPlan hashes and public export manifest unchanged | C11 |

## 3. Execution grouping

The real filesystem/process scenarios F2-I1 through F2-I9 must run in the same approved disposable guest session so the evidence describes one bounded target. F2-I10 is pure and may be run on the daily host before or after the VM session; it is not evidence of filesystem safety.

The current pure-only command already passed and must not be conflated with the future integration command:

```bash
python3 -m pytest -q -p no:cacheprovider --disable-warnings \
  tests/test_graph_catalog_lease_contract.py \
  tests/test_graph_public_api_golden.py
```

Before a VM run, review the exact integration test function bodies, timeout/cleanup behavior and source snapshot identity; do not use a broad `pytest` discovery command. The approved command must enumerate only the dedicated F2 integration node IDs and selected I2/I8 compatibility node IDs. It must not include `tests/l5/` or the full test tree.

## 4. Evidence required before F2 can close

- Explicit user approval for this F2-specific one-shot disposable VM run.
- Exact QEMU invocation and verified containment profile; no network, shared host folders, block media or passthrough.
- Guest kernel/initramfs SHA-256, source snapshot identity, QEMU version, CPU/RAM limits, wall/CPU/process/file limits.
- Exact enumerated test command, per-scenario result, console log and SHA-256, guest exit and QEMU exit status.
- Process cleanup proof; no surviving QEMU or test child process.
- `git diff --check`, Python syntax check, pure contract/golden results and post-run repository diff review.
- Any failure, timeout, deviation, missing evidence or unexpected surviving process leaves F2 OPEN.

## 4A. Existing test inventory and exact remaining gaps

The following existing tests are relevant evidence candidates. They are **not** yet accepted as the F2 integration batch because they are distributed across general test modules and have not been executed on the approved F2 target.

| Matrix item | Existing candidate | Coverage assessment |
|---|---|---|
| F2-I1 publisher lease excludes GC | `tests/test_graph_store.py` publication/runtime lease tests | Dedicated I1 case now runs GC in a separate spawned process while the publisher handle remains active. |
| F2-I2 Registry handoff survives publisher close | `tests/test_application_registry.py::test_registry_root_recursively_protects_catalog_shards_and_artifacts_from_gc` | Strong candidate: registration, publisher close, GC and recursive retention are asserted. |
| F2-I3 temporary Registry lease spans resolve → pointer under competing GC | `tests/test_graph_catalog_lease_contract.py` plus Registry writer tests | Fake-store ordering exists; dedicated I3 case now pauses resolution, closes the publisher lease, runs a real GC sweep, and checks that the Registry temporary lease alone preserves root/shards. |
| F2-I4 abandoned publication collectible after close | `tests/test_graph_store.py::test_unpin_allows_graph_metadata_and_artifact_collection` | Not equivalent: it exercises persistent pin/unpin plus close. Dedicated I4 case now tests publication-lease-only close followed by collection. |
| F2-I5 publisher process exit releases lease | `tests/test_graph_store.py::test_runtime_lease_is_visible_to_gc_in_another_process` | Adjacent process-lease evidence, but not publisher-owned handle/process-exit behavior. Dedicated I5 child process now publishes and holds the returned handle until process termination. |
| F2-I6 missing/corrupt catalog fails closed | `tests/test_graph_catalog_lease_contract.py::test_registry_missing_catalog_fails_before_resolution_or_publication` | Missing-root fake-store case exists; dedicated I6 now tests a missing root and corrupt shard, verifies no pointer publication, then confirms temporary lease release by collection. |
| F2-I7 pointer failure compensation | `tests/test_graph_catalog_lease_contract.py::test_registry_failure_releases_temporary_lease_without_owning_publisher_lease` | Fake `_publish` exception only; dedicated I7 injects a real Registry pointer-write failure after CAS pinning and checks pin compensation, pointer preservation and later collection. |
| F2-I8 exact retry / immutable payload | `tests/test_application_registry.py` idempotent and immutable-version tests | Candidate coverage exists; select exact tests and verify no lease leak in the same target. |
| F2-I9 lock order / bounded completion | `tests/test_application_registry.py::test_concurrent_registry_writers_do_not_lose_application_entries` and `tests/test_graph_store.py::test_runtime_lease_is_visible_to_gc_in_another_process` | Separate concurrency/process tests exist; dedicated I9 now coordinates publisher and Registry threads against a spawned GC process with bounded joins. |
| F2-I10 serialization/API compatibility | `tests/test_graph_public_api_golden.py` | Pure fixture; already rerun separately on the daily host. |

### Dedicated test module and exact VM selection

Created `tests/integration/test_f2_catalog_registry_lease.py` with explicit cases:

- `test_f2_i1_publication_lease_excludes_gc`
- `test_f2_i3_registry_temporary_lease_spans_resolve_and_competing_gc`
- `test_f2_i4_abandoned_publication_is_collectible_after_close`
- `test_f2_i5_publisher_process_exit_releases_publication_lease`
- `test_f2_i6_missing_or_corrupt_catalog_fails_closed`
- `test_f2_i7_pointer_failure_compensates_registry_pin`
- `test_f2_i9_publisher_registry_and_cross_process_gc_complete_within_bounds`

I2 and I8 reuse only these exact existing tests after source review:

- `tests/test_application_registry.py::test_registry_root_recursively_protects_catalog_shards_and_artifacts_from_gc`
- `tests/test_application_registry.py::test_registry_persists_application_definition_and_reopens_pinned_plan`
- `tests/test_application_registry.py::test_registered_version_is_immutable_and_active_version_cannot_be_removed`

Proposed exact disposable-guest command (not executed):

```bash
python3 -m pytest -q -p no:cacheprovider --disable-warnings \
  tests/integration/test_f2_catalog_registry_lease.py::test_f2_i1_publication_lease_excludes_gc \
  tests/integration/test_f2_catalog_registry_lease.py::test_f2_i3_registry_temporary_lease_spans_resolve_and_competing_gc \
  tests/integration/test_f2_catalog_registry_lease.py::test_f2_i4_abandoned_publication_is_collectible_after_close \
  tests/integration/test_f2_catalog_registry_lease.py::test_f2_i5_publisher_process_exit_releases_publication_lease \
  tests/integration/test_f2_catalog_registry_lease.py::test_f2_i6_missing_or_corrupt_catalog_fails_closed \
  tests/integration/test_f2_catalog_registry_lease.py::test_f2_i7_pointer_failure_compensates_registry_pin \
  tests/integration/test_f2_catalog_registry_lease.py::test_f2_i9_publisher_registry_and_cross_process_gc_complete_within_bounds \
  tests/test_application_registry.py::test_registry_root_recursively_protects_catalog_shards_and_artifacts_from_gc \
  tests/test_application_registry.py::test_registry_persists_application_definition_and_reopens_pinned_plan \
  tests/test_application_registry.py::test_registered_version_is_immutable_and_active_version_cannot_be_removed
```

The module has passed syntax compilation and `git diff --check` only. **None of these integration tests has been executed**, even on the daily host. The command above is a proposed exact selection, not authorization to run it. F2-I10 golden fixtures remain a separate pure command.

## 5. Acceptance boundary

A pass supports only the tested CAS flock/GC/Registry publication and process-lifetime lease behaviors on the specified disposable Linux guest. It does not establish durable leases, storage-side fencing, WAL/fsync crash recovery, L5 isolation, general filesystem race freedom or hardware safety. W1.11-G2/W2.16 remains a separate durable-authority gate.

**Execution decision: ACCEPTED. All ten enumerated F2 integration tests passed in the approved disposable VM; F2-C1 through F2-C12 are accepted within the stated scope.**
