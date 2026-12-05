# W1.13-B1-F6 — Persisted Graph-Catalog `/1` Disposable VM Execution

**Date:** 2026-12-06 (Asia/Taipei)  
**Decision:** ACCEPTED — ten exact persisted catalog fixture tests passed  
**Matrix:** `records/W1_13_B1_F6_PERSISTED_CATALOG_FIXTURES_MATRIX_2026-12-06.md`  
**VM profile:** `records/evidence/W1_13_B1_F6_VM_PROFILE_2026-12-06.txt`

## 1. Authorization and containment

The user explicitly approved this exact ten-node F6 batch. It ran in a one-shot RAM-only QEMU 8.2.2/KVM guest using Linux 6.14.0-37-generic, qemu64 with SVM disabled, 2 vCPUs and 2048 MiB RAM. The guest had no network, block media, host share, host filesystem mount or physical passthrough. Display and monitor were disabled; output used a serial console. QEMU sandbox denied obsolete interfaces and privilege elevation.

The guest contained only the runtime Python package (109 project Python source files), the exact F6 integration test module, exact graph-catalog fixture bytes, Python 3.12.3 runtime/stdlib and pytest dependencies. It did not mount or expose the repository. The initramfs and all test-created CAS paths were guest RAM. Guest `/dev` used devtmpfs; `/proc` and `/sys` were read-only; `/tmp` was a 256 MiB tmpfs and `/dev/shm` a 64 MiB tmpfs. No host device node was created; a packaging attempt that tried unprivileged `mknod` was stopped before VM launch, and the final initramfs relied on Guest devtmpfs.

Guest limits: core=0, file size=8 MiB, 64 processes, 128 open files, 150 CPU seconds and 1 GiB virtual memory. Host QEMU limits: core=0, file size=32 MiB, 256 open files, 180 CPU seconds, 3 GiB virtual memory and 180-second wall timeout. Full command, profile and hashes are in the VM profile.

## 2. Exact selection and result

Only the ten node IDs listed in the F6 matrix were executed. Result: **10 passed in 0.03s**. Guest marker: `MAINSPACE_B1_F6_GUEST_EXIT=0`. QEMU exit: 0. Guest powered off. Post-run process inspection found no remaining QEMU process.

## 3. Scenario-to-invariant mapping

| Scenario | Required behavior | Result |
|---|---|---|
| Valid canonical `/1` catalog | Persist exact golden root and two shards, create a new `CASStore` instance on the same CAS root, open and resolve | PASS; root/shard digests, graph hash, revision, node/edge values and `ExecutionPlan.plan_hash` remain golden |
| Invalid JSON root | Persist bytes, reopen, public catalog open | PASS; `GraphError` |
| Unsupported root format | Persist bytes, reopen, public catalog open | PASS; `GraphError` |
| Boolean revision | Persist bytes, reopen, public catalog open | PASS; `GraphError` |
| Uppercase graph hash | Persist bytes, reopen, public catalog open | PASS; `GraphError` |
| Invalid shard key | Persist bytes, reopen, public catalog open | PASS; `GraphError` |
| Wrong shard owner | Persist malformed shard + valid root, reopen, lazy node access | PASS; `GraphError` |
| Unowned outgoing source | Persist malformed shard + valid root, reopen, lazy node access | PASS; `GraphError` |
| Duplicate node descriptor | Persist malformed shard + valid root, reopen, lazy node access | PASS; `GraphError` |
| Invalid edge relation | Persist malformed shard + valid root, reopen, lazy node access | PASS; `GraphError` |

## 4. Guest preparation deviations

Three QEMU boots reached Guest `/init` but failed before pytest collection and are excluded from the result:

1. Preparation 1: the initramfs had the `/lib64/ld-linux-x86-64.so.2` symlink but omitted its resolved target. The shell could not execute Python (`python3: not found`). Zero tests collected.
2. Preparation 2: the dynamic loader was present but the `libz.so.1` symlink target was absent in the Guest library search path. Python failed before pytest. Zero tests collected.
3. Preparation 3: the resolved library target was copied under `/usr/lib`, but the existing `/lib` symlink still pointed to a missing sibling target. Python failed before pytest. Zero tests collected.

The corrected fourth initramfs included the resolved dynamic loader and symlink targets adjacent to their `/lib` links; Python initialized successfully and all ten exact tests passed. A separate host-side packaging attempt was stopped when unprivileged `mknod` was denied; it did not launch a VM or create Host device nodes. The final image uses Guest devtmpfs. All three preparation consoles are retained as separate evidence and are not included in the test count.

## 5. Post-run checks and boundary

The source manifest was verified against the live repository after execution. On the daily host, only source/fixture hash verification, `py_compile`, static review and `git diff --check` were run; none of the ten filesystem tests ran on the host. No `tests/l5/`, namespace/unshare, mount mediation, Landlock, seccomp integration, Mainspace Guest API, device node/ioctl, firmware, driver, DMA, VFIO/PCIe, GPU, physical storage or hardware test was run.

F6 is ACCEPTED only for the valid persisted golden catalog reopen/resolve case and the nine listed malformed root/shard records. It does not prove hostile directory traversal safety, concurrent CAS/GC behavior, crash durability, WAL/fsync, peak RSS bounds, L5 isolation or hardware safety. F2 durability exclusions remain unchanged. B1 module extraction remains blocked pending the importer/public compatibility gate.

No commit or push was performed.

## 6. Evidence

- VM profile: `records/evidence/W1_13_B1_F6_VM_PROFILE_2026-12-06.txt`
- Source hashes: `records/evidence/W1_13_B1_F6_SOURCE_HASHES_2026-12-06.txt`
- Successful console: `records/evidence/W1_13_B1_F6_VM_CONSOLE_2026-12-06.txt`
- Preparation consoles: `records/evidence/W1_13_B1_F6_VM_CONSOLE_PREP1_2026-12-06.txt`, `...PREP2...`, `...PREP3...`
- Evidence hash ledger: `records/evidence/W1_13_B1_F6_EVIDENCE_HASHES_2026-12-06.txt`
- Successful console SHA-256: `414dbd0b1dd66c7fc5dc3a0f6bd9db3d2f584dbad7519cf5fa62aabeb0b75a7c`
- Source manifest SHA-256: `4c7e9cea9cf43f8394380b52f57b9defcc57ede0089ceb4e19aff990a5bc8ed3`
- Successful initramfs SHA-256: recorded in the VM profile
- Guest kernel SHA-256: `39cc3d97d415d99523754af0203f3951fa3bfdace5f3387926ccf2a7fd4fc8f0`
