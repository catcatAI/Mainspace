# B2.12 — FS Bounded I/O and Enumeration

**Date:** 2026-12-05  
**Scope:** In-process FsService resource bounds. No kernel integration.

## Defaults

- Maximum READ chunk: 1 MiB.
- Maximum WRITE chunk: 1 MiB.
- Maximum individual file size after writes: 64 MiB.
- Maximum directory entries returned: 4096.
- Maximum path UTF-8 length: 4096 bytes.
- Maximum path components: 128.

All limits are constructor-configurable for tests and future policy integration.

## Changes

- READ uses file seek + bounded `read(max_len)` rather than `Path.read_bytes()` of the entire file.
- WRITE rejects oversized payloads and performs in-place seek/write rather than loading and rebuilding the entire file in memory.
- Writes that would exceed the per-file limit fail with MS_E_NOSPACE before the write.
- LISTDIR stops at the configured entry cap instead of materializing and sorting an unbounded directory listing; bounded results are sorted after collection.
- OPEN validates flags and path length/component count; NUL paths are rejected.

## Validation

- Focused ResMgr/update/migration/Mainspace FS suites: **100 passed**.
- New tests cover bounded streaming reads, write chunk cap, per-file size cap, directory-entry cap and path limits.

## Explicit limits

- This does not provide a total sandbox quota across all files or directories.
- Existing oversized files may still be read in bounded chunks; writes to a file already larger than the configured cap are rejected.
- The path-string + `Path.resolve()` design remains vulnerable to external path replacement/TOCTOU between resolution and use. This service must not be described as equivalent to the L5 pinned-dirfd/openat2 translator.
- There is no cross-process path lock or directory creation quota.

- Follow-up validation also rejects OPEN requests that specify CREATE/TRUNC without READ or WRITE access; WRITE append mode must be an integer 0/1 (booleans rejected).
