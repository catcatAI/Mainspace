# W1.13-B1-F2 — Disposable VM Integration Execution

**Date:** 2026-12-06 (Asia/Taipei)  
**Decision:** ACCEPTED — all scoped F2 integration scenarios passed  
**Normative standard:** records/W1_13_B1_F2_CATALOG_LEASE_ACCEPTANCE_STANDARD_2026-12-05.md  
**Test matrix:** records/W1_13_B1_F2_DISPOSABLE_INTEGRATION_MATRIX_2026-12-06.md  
**VM profile:** records/evidence/W1_13_B1_F2_VM_PROFILE_2026-12-06.txt

## 1. Authorization and containment

The user explicitly approved one F2-specific disposable VM integration batch. The successful run used a fresh RAM-only initramfs, QEMU 8.2.2 with KVM acceleration, Linux 6.14.0-37-generic as the guest kernel, qemu64 with SVM disabled, 2 vCPUs and 2048 MiB RAM.

The guest had no network, guest disk/block media, host folder/share, writable host filesystem mount or physical-device passthrough. Display and monitor were disabled; output used serial console only. QEMU sandbox was enabled with obsolete interfaces and privilege elevation denied. Guest /proc and /sys were read-only; /tmp and /dev/shm were bounded tmpfs mounts.

Guest limits: core=0, file size=32 MiB, 64 processes, 128 open files, 150 CPU seconds, 1 GiB virtual memory. Host QEMU limits: core=0, file size=64 MiB, 256 open files, 180 CPU seconds, 3 GiB virtual memory and 180-second wall timeout.

Kernel SHA-256: 39cc3d97d415d99523754af0203f3951fa3bfdace5f3387926ccf2a7fd4fc8f0  
Successful initramfs SHA-256: 77ec3db41bdd54691ff18432382bc360c436c10cc2f09bf26ca0e7c985dcacb8  
Source manifest SHA-256: 229714e82a780cd974f21b0af401866fa9d9cf7cd72ffae0279fb654484d06c4  
The manifest covers 101 Python source files copied into the guest. Every manifest hash was verified against the live repository before execution. The guest contained the runtime Python source package and only the selected tests, not the full repository.

## 2. Exact test selection and result

The guest ran only these ten explicit node IDs:

1. tests/integration/test_f2_catalog_registry_lease.py::test_f2_i1_publication_lease_excludes_gc
2. tests/integration/test_f2_catalog_registry_lease.py::test_f2_i3_registry_temporary_lease_spans_resolve_and_competing_gc
3. tests/integration/test_f2_catalog_registry_lease.py::test_f2_i4_abandoned_publication_is_collectible_after_close
4. tests/integration/test_f2_catalog_registry_lease.py::test_f2_i5_publisher_process_exit_releases_publication_lease
5. tests/integration/test_f2_catalog_registry_lease.py::test_f2_i6_missing_or_corrupt_catalog_fails_closed
6. tests/integration/test_f2_catalog_registry_lease.py::test_f2_i7_pointer_failure_compensates_registry_pin
7. tests/integration/test_f2_catalog_registry_lease.py::test_f2_i9_publisher_registry_and_cross_process_gc_complete_within_bounds
8. tests/test_application_registry.py::test_registry_root_recursively_protects_catalog_shards_and_artifacts_from_gc
9. tests/test_application_registry.py::test_registry_persists_application_definition_and_reopens_pinned_plan
10. tests/test_application_registry.py::test_registered_version_is_immutable_and_active_version_cannot_be_removed

Result: **10 passed in 0.47s**. Guest marker: MAINSPACE_B1_F2_GUEST_EXIT=0. QEMU process exit: 0. Successful QEMU interval: 00:45:24+08:00 to 00:45:27+08:00. Post-run process inspection found no surviving qemu-system-x86_64 process.

## 3. Scenario-to-invariant mapping

| Scenario | Test evidence | Result |
|---|---|---|
| I1 / C1,C2,C5 | Publisher handle held while a separate GC process runs; root, shards and artifact survive; after close, GC collects them | PASS |
| I2 / C3,C4,C5 | Registry snapshot takes over retention after publisher handle closes; GC preserves root/shards/artifact | PASS |
| I3 / C3,C4,C5,C10 | Registry resolution is paused; publisher lease is closed; a real GC sweep completes while Registry temporary lease alone protects the catalog; registration then completes | PASS |
| I4 / C2,C6 | Unregistered publication becomes collectible after explicit close | PASS |
| I5 / C6,C10 | Child process publishes and owns handle; parent terminates child; kernel releases flock; subsequent GC collects catalog | PASS |
| I6 / C7 | Missing root and corrupt shard both fail closed; pointer does not advance; temporary lease is released and corrupt publication is collectible | PASS |
| I7 / C4,C8 | Real CAS Registry pin is created; injected pointer-write failure compensates pin, preserves pointer and leaves publisher lease active until caller close | PASS |
| I8 / C9 | Exact registration retry is idempotent; changed payload for immutable version is rejected; pure fake-store test separately verifies temporary lease release on idempotent retry | PASS |
| I9 / C1-C5,C10 | Publisher and Registry writer run against a separate cross-process GC loop; bounded completion, no deadlock or surviving child | PASS |
| I10 / C11 | Pure API/serialization golden fixtures rerun separately on the host | PASS |

## 4. Pure regression and post-run checks

On the daily development host, only the permitted pure fake-store and golden compatibility subset was run:

    python3 -m pytest -q -p no:cacheprovider --disable-warnings tests/test_graph_catalog_lease_contract.py tests/test_graph_public_api_golden.py

Result: **11 passed in 0.06s**. No real filesystem/GC/process integration test was run on the daily host.

Python syntax compilation passed for the F2 implementation and selected test modules. git diff --check passed. Source manifest was rechecked against the repository. No L5, namespace/unshare, mount, Landlock, seccomp integration, Mainspace Guest API, device node/ioctl, firmware, driver, DMA, VFIO/PCIe, GPU, physical storage or hardware tests were run.

## 5. Preparation deviations

Two VM boots reached /init but failed during Python preflight before the pytest command was reached:

- Attempt 1: missing sibling _pytest package; Guest exit 125, zero tests collected, QEMU exit 0. Initial initramfs SHA-256: 3db24ef34ad7cd1945e2419b59c7bc7dbeb69955caff51b11961ec71d6dc8d0f. Console: records/evidence/W1_13_B1_F2_VM_CONSOLE_PREP1_2026-12-06.txt.
- Attempt 2: _pytest was present, but pytest's py.py compatibility shim was missing; Guest exit 125, zero tests collected, QEMU exit 0. Second initramfs SHA-256: f4c548343a5fb78b256502ab2d93e3b64695a7c76ff2fc9dc9fe563a9f475797. Console: records/evidence/W1_13_B1_F2_VM_CONSOLE_PREP2_2026-12-06.txt.

Both are environment-preparation failures and are excluded from the 10-test result. The corrected third payload included both dependencies and passed Python preflight before executing the exact command. All three console logs are retained.

## 6. Acceptance boundary

F2-C1 through F2-C12 are ACCEPTED for the tested Linux CAS flock/GC/Registry publication and process-lifetime lease handoff scope. This does not establish durable leases, storage-side fencing, WAL/fsync crash recovery, torn-write recovery, production multi-device durability, L5 isolation, general filesystem race freedom or hardware safety. W1.11-G2/W2.16 remains a separate durable-authority gate.

## 7. Evidence hashes

- Successful guest console SHA-256: 6de088398c0a02c0f50306fdb787f722b470c8a31dced1ef0bf570cf67f49e1b
- Preparation attempt 1 console SHA-256: c0d43d6619e4a2718bdd00bc37f261fbc4a37681da72a0e17256b5504af55e55
- Preparation attempt 2 console SHA-256: 1df134929d811f649ae8e9e5036da3b1b8903b626c8926d445e44772910f7a27
- VM profile SHA-256: 39331fb82f5055660c741b68abc658566fee8dfaaae520850f28298d62c0cecd
- Source manifest SHA-256: 229714e82a780cd974f21b0af401866fa9d9cf7cd72ffae0279fb654484d06c4
- Guest kernel SHA-256: 39cc3d97d415d99523754af0203f3951fa3bfdace5f3387926ccf2a7fd4fc8f0
- Successful initramfs SHA-256: 77ec3db41bdd54691ff18432382bc360c436c10cc2f09bf26ca0e7c985dcacb8

No package extraction, commit or push was performed.
