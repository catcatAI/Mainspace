# W1.13-B1 F3 — Bounded Artifact Contract Acceptance Standard

**Status:** ACCEPTED FOR PURE CONTRACT / MEMORY SLICE; FILESYSTEM VERIFICATION OPEN  
**Date:** 2026-12-05  
**Scope:** BoundedBlobReader contract, legacy chunk-manifest v0 validation, CASStore bounded-reader implementation, GraphRuntime bounded lazy-load contract.  
**Non-scope:** Real CAS filesystem verification, CAS/Registry pin/lease/GC integration, package extraction, process isolation, L5 and hardware.

## 1. Normative basis

- W1.13-B1 source findings F3/F4 in `research/MAINSPACE_B1_GRAPH_NATIVE_BOUNDARY_AUDIT_2026-12-05.md`.
- Risk disposition in `records/W1_13_B1_RISK_DISPOSITION_2026-12-05.md`.
- Existing CAS chunk manifest v0 writer shape: digest, size, chunk_size, chunks, chunk_count.
- Existing GraphRuntime lazy binding contract, upgraded so it no longer accepts an unbounded get()-only reader for artifact activation.

## 2. Invariants and pass/fail

| ID | Invariant | PASS condition | FAIL condition |
|---|---|---|---|
| F3-C1 | Bounded reader contract | `BoundedBlobReader.get_bounded(digest,max_bytes)` is explicit and returns bytes/None or rejects invalid content. | GraphRuntime silently falls back to unbounded get(). |
| F3-C2 | Manifest metadata bound | Manifest file is read as a no-follow regular file with a 1 MiB ceiling before JSON parsing. | Symlink, special file or oversized metadata is followed/parsed. |
| F3-C3 | Manifest structure | Legacy v0 exact fields, digest syntax/equality, size, chunk_size, chunk_count, expected count and chunk digest list are validated. | Invalid types, booleans-as-integers, extra/missing fields, count mismatch or invalid digest accepted. |
| F3-C4 | Aggregate artifact bound | Declared size is rejected before chunk reads if it exceeds max_bytes; each chunk read has its exact expected length as its bound. | Reader can reassemble an artifact larger than max_bytes. |
| F3-C5 | Content integrity | Every chunk digest and exact length is verified; final size and whole-artifact SHA-256 must match. Raw blob SHA-256 must match its requested digest. | Any altered/missing chunk or mismatched artifact is returned. |
| F3-C6 | Path handling | Manifest and blob files use O_NOFOLLOW/O_NONBLOCK, fstat regular-file checks and bounded reads. | Symlink or non-regular file is followed/read as content. |
| F3-C7 | Runtime lazy load | GraphRuntime passes the configured max to get_bounded(), defaults to 64 MiB, rejects a reader result above the cap and does not call the factory on failure. | Lazy activation uses unbounded get(), ignores the limit or invokes factory after validation failure. |
| F3-C8 | Compatibility | Existing GraphNode identity, ExecutionPlan hash and graph catalog formats are unchanged. Legacy chunk manifest v0 remains readable. | Existing valid identity/hash/format changes. |
| F3-C9 | Test boundary | Pure manifest validator and in-memory GraphRuntime tests may run on daily host. Real CAS path tests are authored but must not run there. | Any tmp_path/real CAS filesystem test runs on daily host. |

## 3. Test evidence levels

This acceptance standard separates:

- **Pure contract acceptance:** manifest validator, bounded-reader protocol, GraphRuntime cap forwarding/fail-closed behavior, mocked bounded raw-blob reader tests.
- **Filesystem verification:** real raw/chunk manifest reads, symlink and tamper behavior, size bounds and no-follow path behavior. The designated six-test batch passed, but direct raw-blob and chunk-blob symlink/FIFO coverage remains OPEN under F3-C6. The exact four-case follow-up is prepared in records/W1_13_B1_F3_C6_DISPOSABLE_INTEGRATION_MATRIX_2026-12-06.md and requires a separate explicit disposable-target approval. B0 and F2 VM approvals do not extend to F3-C6.

A pure contract pass must never be reported as real CAS filesystem verification.

## 4. Decision

The pure contract/memory slice may be marked ACCEPTED when F3-C1, F3-C3, F3-C7 and F3-C8 pass. F3 overall remains PARTIAL until F3-C2/F3-C4/F3-C5/F3-C6 are exercised in the separately approved isolated filesystem target.

No package extraction or hardware work is authorized by this standard.
