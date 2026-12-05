# W1.13-B1 F3 — Bounded CAS Filesystem Verification

**Status:** DESIGNATED FILESYSTEM TEST BATCH PASS; F3-C6 RAW/CHUNK BLOB SYMLINK COVERAGE REMAINS OPEN  
**Date:** 2026-12-05  
**Normative standard:** `records/W1_13_B1_F3_BOUNDED_ARTIFACT_ACCEPTANCE_STANDARD_2026-12-05.md`  
**Execution profile:** `records/evidence/W1_13_B1_F3_VM_PROFILE_2026-12-05.txt`

## 1. Approved scope

The user separately approved one disposable isolated VM for exactly `tests/test_cas_bounded_read.py` (six tests), with:

- no network;
- no guest disk or host folder sharing;
- RAM-only initramfs/root filesystem;
- bounded CPU, memory, I/O and wall time;
- no physical hardware passthrough;
- no L5, namespace, mount, driver, firmware or hardware tests.

Only the approved six-test file was executed. No additional test file or test case was run.

## 2. Result

Exact guest command:

```bash
python3 -m pytest -q -p no:cacheprovider --disable-warnings tests/test_cas_bounded_read.py
```

Result:

- **6 passed in 0.02s**
- Guest test exit: **0** (`MAINSPACE_B1_F3_GUEST_EXIT=0`)
- QEMU process exit: **0**
- Guest powered off; post-run process check found no remaining `qemu-system-x86_64` process.

The six tests exercised:

1. raw blob bounded read and byte limit;
2. chunk manifest reassembly and aggregate limit;
3. chunk content hash mismatch rejection;
4. manifest digest/shape mismatch rejection;
5. manifest symlink rejection;
6. oversized manifest rejection before parsing.

## 3. Important remaining coverage gap

The implementation path `get_blob_bounded()` uses `O_NOFOLLOW | O_NONBLOCK`, `fstat()` regular-file validation and bounded reads for raw blobs and chunk blobs. The six approved tests directly exercised ordinary raw/chunk reads and a manifest symlink, but did **not** directly create a symlink at a raw blob path or chunk blob path, nor a FIFO/device-node blob path.

Therefore this record does not claim that every F3-C6 path variant has been directly exercised. F3-C6 remains partially verified pending a separately scoped follow-up test batch for raw/chunk blob symlink and non-regular-file rejection. No such follow-up tests were run in this approval.

The six-test batch does establish that the authored raw/chunk/manifest/tamper/size tests pass on a real Linux filesystem inside the disposable guest. It does not establish peak RSS boundedness at the process level; the 64 MiB artifact cap is a content limit, not a complete peak-memory proof.

## 4. VM containment and execution history

The exact profile, QEMU arguments, resource limits, kernel/initramfs hashes and console log are in `records/evidence/W1_13_B1_F3_VM_PROFILE_2026-12-05.txt`, `W1_13_B1_F3_VM_HASHES_2026-12-05.txt` and `W1_13_B1_F3_VM_CONSOLE_2026-12-05.log`.

One earlier boot reached `/init` but Python could not start because a resolved dynamic-loader library target was missing from the first initramfs. Guest exit was 127 and zero tests were collected. The initramfs was corrected and rebuilt; that attempt is a preparation failure, not a test result, and is retained in the VM profile for transparency.

No host kernel configuration, driver, firmware, device node, physical disk or hardware was modified or tested. The guest had no network, disk, host share or physical passthrough. The QEMU PC machine emulated chipset/ACPI/legacy controller functions only; no storage media or network adapter was attached.

## 5. Evidence hashes

- Guest console SHA-256: `587c658765469649410c6e056e2b93deabf6baf90408e0198bc84ff4d03a646c`
- VM profile SHA-256: `389df9b42b22590efedcc79faaa022f76d8570516056f4e499f173a41cc0dc7e`
- VM kernel SHA-256: `39cc3d97d415d99523754af0203f3951fa3bfdace5f3387926ccf2a7fd4fc8f0`
- Successful initramfs SHA-256: `09fe0cd1ca3332c7c5178385a5bfc5eba0a631d65a2e425e96f5a737d484167c`
- Source hashes: `records/evidence/W1_13_B1_F3_SOURCE_HASHES_2026-12-05.txt`

## 6. Decision and next work

The approved six-test filesystem batch passes. Keep F3-C6 raw/chunk blob symlink/non-regular-file coverage explicitly OPEN; do not overstate F3 as fully closed until that gap is tested in a separately approved target.

Proceed with W1.13-B1 F2 publication-to-Registry lease handoff implementation as the next engineering slice. F2 filesystem/process/GC acceptance tests require their own explicit disposable-target approval; this F3 authorization does not extend to F2.

No module extraction, commit or push was performed.
