# W1.13-B1-F3-C6 — Raw/Chunk Blob Path Handling Follow-up Matrix

**Date:** 2026-12-06  
**Status:** ACCEPTED — 4/4 exact disposable-VM tests passed (2026-12-06)  
**Normative standard:** records/W1_13_B1_F3_BOUNDED_ARTIFACT_ACCEPTANCE_STANDARD_2026-12-05.md  
**Prior filesystem batch:** records/W1_13_B1_F3_FILESYSTEM_VERIFICATION_2026-12-05.md

## 1. Scope and authorization boundary

This follow-up closes only the direct raw-blob and chunk-blob path variants missing from the earlier six-test F3 batch. The existing implementation uses O_NOFOLLOW and O_NONBLOCK on blob opens, then fstat regular-file validation before reading. The follow-up must demonstrate that symlink targets are not followed and FIFO paths do not block the reader.

The user explicitly authorized this exact four-test F3-C6 batch on 2026-12-06. It was executed in a fresh RAM-only disposable QEMU/KVM guest with no network, block media, host share, host filesystem mount or physical passthrough. F2 approval was not reused. No F3-C6 filesystem integration test ran on the daily host. Full execution and containment evidence: records/W1_13_B1_F3_C6_DISPOSABLE_VM_EXECUTION_2026-12-06.md.

## 2. Exact dedicated tests

New module: tests/integration/test_f3_c6_blob_path_handling.py

- test_f3_c6_raw_blob_symlink_is_rejected
- test_f3_c6_chunk_blob_symlink_is_rejected
- test_f3_c6_raw_blob_fifo_is_rejected_without_blocking
- test_f3_c6_chunk_blob_fifo_is_rejected_without_blocking

The FIFO cases run the bounded reader in a child Python process with a three-second subprocess timeout. If O_NONBLOCK is removed and open blocks, subprocess.run terminates the child and the test fails within the bound. The test process itself does not leave a blocked thread behind.

## 3. Expected behavior

| Case | Path substitution | Required result |
|---|---|---|
| Raw blob symlink | Replace digest-named raw blob with symlink to an outside regular file | get_blob_bounded raises OSError; target bytes are not returned |
| Chunk blob symlink | Replace one manifest-referenced chunk blob with symlink to outside file | get_bounded raises OSError; artifact is not reassembled |
| Raw blob FIFO | Replace raw blob with FIFO | O_NONBLOCK open completes; fstat rejects non-regular file with ValueError |
| Chunk blob FIFO | Replace one chunk blob with FIFO | O_NONBLOCK open completes; fstat rejects non-regular file with ValueError |

## 4. Exact executed disposable-guest command and result

    python3 -m pytest -q -p no:cacheprovider --disable-warnings       tests/integration/test_f3_c6_blob_path_handling.py::test_f3_c6_raw_blob_symlink_is_rejected       tests/integration/test_f3_c6_blob_path_handling.py::test_f3_c6_chunk_blob_symlink_is_rejected       tests/integration/test_f3_c6_blob_path_handling.py::test_f3_c6_raw_blob_fifo_is_rejected_without_blocking       tests/integration/test_f3_c6_blob_path_handling.py::test_f3_c6_chunk_blob_fifo_is_rejected_without_blocking

Executed exactly as listed in the disposable guest: **4 passed in 0.07s**; guest exit 0 and QEMU exit 0. No additional node IDs were selected. Do not broaden this acceptance to tests/test_cas_bounded_read.py, tests/test_graph_store.py, tests/test_application_registry.py, tests/l5/, or full pytest discovery. See records/W1_13_B1_F3_C6_DISPOSABLE_VM_EXECUTION_2026-12-06.md and records/evidence/W1_13_B1_F3_C6_*_2026-12-06.*.

## 5. Daily-host allowed checks

Only Python syntax compilation, source inspection, static review, and git diff --check are permitted before authorization. Do not run any test node in this module on the daily host; all four cases create or replace real filesystem paths.

## 6. Acceptance boundary and decision

A pass closes only the four tested raw/chunk symlink and FIFO path variants under the specified Linux guest. It does not prove general filesystem race freedom, safe path traversal against hostile parent directories, peak RSS boundedness, durable CAS/GC semantics, L5 isolation or hardware safety. F6 persisted malformed/valid graph-catalog /1 fixtures remain a separate B1 gate.


## 7. Scoped acceptance result

All four direct raw/chunk blob symlink and FIFO cases passed in the separately authorized RAM-only disposable guest. F3-C6 is ACCEPTED for these four Linux path variants only. The `/dev/shm` tmpfs mount attempt failed because the mountpoint was absent; none of the selected tests used it, `/tmp` remained a bounded guest tmpfs, and no host path was exposed. One earlier preparation boot failed before pytest and is retained in the execution evidence.
