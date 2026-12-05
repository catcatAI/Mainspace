# W1.13-B1-F3-C6 — Disposable VM Integration Execution

**Date:** 2026-12-06 (Asia/Taipei)  
**Decision:** ACCEPTED — all four scoped raw/chunk blob path tests passed  
**Test matrix:** `records/W1_13_B1_F3_C6_DISPOSABLE_INTEGRATION_MATRIX_2026-12-06.md`  
**VM profile:** `records/evidence/W1_13_B1_F3_C6_VM_PROFILE_2026-12-06.txt`

## 1. Authorization and containment

The user explicitly approved this four-node F3-C6 batch. It ran in a one-shot RAM-only QEMU 8.2.2/KVM guest using Linux 6.14.0-37-generic, qemu64 with SVM disabled, 2 vCPUs and 2048 MiB RAM. The guest had no network, block media, host share, host filesystem mount or physical passthrough. Display and monitor were disabled; output used a serial console. QEMU sandbox denied obsolete interfaces and privilege elevation.

The guest contained only the runtime Python package (99 project Python source files), the exact F3-C6 test module, the Python 3.12.3 runtime/stdlib and pytest dependencies. It did not mount or expose the repository. The initramfs and test-created filesystem paths were guest RAM. Guest `/proc` and `/sys` were read-only; `/tmp` was a 256 MiB tmpfs. The attempted 64 MiB `/dev/shm` mount failed because that mountpoint directory was absent; none of the four selected tests used `/dev/shm`. This containment deviation is recorded rather than silently described as a successful mount.

Guest limits: core=0, file size=16 MiB, 64 processes, 128 open files, 150 CPU seconds and 1 GiB virtual memory. Host QEMU limits: core=0, file size=32 MiB, 256 open files, 180 CPU seconds, 3 GiB virtual memory and 180-second wall timeout. Full command and hashes are in the VM profile.

## 2. Exact selection and result

Only these four node IDs were executed:

1. `tests/integration/test_f3_c6_blob_path_handling.py::test_f3_c6_raw_blob_symlink_is_rejected`
2. `tests/integration/test_f3_c6_blob_path_handling.py::test_f3_c6_chunk_blob_symlink_is_rejected`
3. `tests/integration/test_f3_c6_blob_path_handling.py::test_f3_c6_raw_blob_fifo_is_rejected_without_blocking`
4. `tests/integration/test_f3_c6_blob_path_handling.py::test_f3_c6_chunk_blob_fifo_is_rejected_without_blocking`

Result: **4 passed in 0.07s**. Guest marker: `MAINSPACE_B1_F3_C6_GUEST_EXIT=0`. QEMU exit: 0. Guest powered off. Post-run process inspection found no remaining QEMU process.

## 3. Scenario-to-invariant mapping

| Scenario | Required behavior | Result |
|---|---|---|
| Raw blob symlink | `O_NOFOLLOW` rejects digest-named raw blob symlink; outside target bytes are not returned | PASS |
| Chunk blob symlink | `O_NOFOLLOW` rejects manifest-referenced chunk symlink; artifact is not reassembled | PASS |
| Raw blob FIFO | `O_NONBLOCK` avoids blocking; `fstat` rejects non-regular file with `ValueError` | PASS |
| Chunk blob FIFO | `O_NONBLOCK` avoids blocking; `fstat` rejects non-regular file with `ValueError` | PASS |

FIFO readers run in child Python processes with a three-second subprocess timeout. A blocking open would time out and fail the test; no blocked thread is left in the pytest process.

## 4. Preparation deviation

The first boot reached `/init` but the initramfs lacked `/bin/mount` and the BusyBox mount applet link. Guest mount commands failed, devtmpfs was not mounted, and Python could not initialize its random source. The pytest command was not reached and zero tests were collected. The guest was stopped from the host after the failure was confirmed. The corrected initramfs added the BusyBox applet links; Python preflight then succeeded and the exact four-node command passed. The first console is retained as `records/evidence/W1_13_B1_F3_C6_VM_CONSOLE_PREP1_2026-12-06.txt` and is excluded from the test result.

## 5. Post-run checks and boundary

The source manifest was verified against the live repository after execution. On the daily host, only Python syntax compilation and `git diff --check` were run; no F3-C6 filesystem test was run on the host. No `tests/l5/`, namespace/unshare, mount mediation, Landlock, seccomp integration, Mainspace Guest API, device node/ioctl, firmware, driver, DMA, VFIO/PCIe, GPU, physical storage or hardware test was run.

F3-C6 is ACCEPTED only for the four tested Linux raw/chunk symlink and FIFO path variants. This does not prove general filesystem race freedom, hostile parent-directory traversal safety, peak RSS boundedness, durable CAS/GC semantics, L5 isolation or hardware safety. F6 persisted malformed/valid graph-catalog `/1` fixtures remain a separate B1 gate. B1 module extraction remains blocked pending F6 and importer/public compatibility gates.

No commit or push was performed.

## 6. Evidence

- VM profile: `records/evidence/W1_13_B1_F3_C6_VM_PROFILE_2026-12-06.txt`
- Source hashes: `records/evidence/W1_13_B1_F3_C6_SOURCE_HASHES_2026-12-06.txt`
- Successful console: `records/evidence/W1_13_B1_F3_C6_VM_CONSOLE_2026-12-06.txt`
- Preparation console: `records/evidence/W1_13_B1_F3_C6_VM_CONSOLE_PREP1_2026-12-06.txt`
- Successful console SHA-256: `945b856f4e78c1605d303e3e707bde8acd1f4b2da54eacc2ffbd88c87eb45bbe`
- Source manifest SHA-256: `f646d9a369533a893868aed470cbc350f8469e00d6cf449437cf62f211a07fbd`
- Successful initramfs SHA-256: `f33f8557cd34c9e5b5ac40ce1170e21d911e659083eed4ce0fc759f0c62717bd`
- Guest kernel SHA-256: `39cc3d97d415d99523754af0203f3951fa3bfdace5f3387926ccf2a7fd4fc8f0`
