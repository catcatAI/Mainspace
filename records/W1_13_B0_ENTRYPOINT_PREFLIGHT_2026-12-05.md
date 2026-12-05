# W1.13-B0 — Entrypoint / CLI / UI Preflight

**Status:** STATIC PREFLIGHT ACCEPTED; B0 ACCEPTED (15 disposable-VM tests passed)  
**Date:** 2026-12-05

## Completed

- Audited installed console script, python module entrypoint, CLI, UI server,
  legacy OS Supervisor, Graph Application Supervisor and WireHost ownership.
- Re-scanned local imports with AST across runtime/, applications/ and ui/:
  100 modules, 160 local direct-import edges, 0 SCCs, 0 parse errors.
- Mapped all 32 CLI commands to handlers and classified their filesystem,
  process, subprocess, host-observation, hardware and software-model boundaries.
- Mapped all 7 GET and 4 POST UI routes.
- Identified query-route side effects: Supervisor construction creates the
  runtime root; restoring READY/DEGRADED state may create fs-sandbox and
  rebuild in-memory Gate services. No HTTP auth/authorization middleware was
  found; bind defaults to loopback but is configurable.
- Hardened WireHost socket pathname handling: start refuses any existing path
  rather than unlinking it; after bind it records device/inode identity, and
  stop only unlinks a matching socket path. Mocked ownership tests cover
  existing-path refusal and replacement/non-socket preservation. The lstat to
  unlink interval is not atomic and remains a narrow TOCTOU boundary.
- Added import contract tests for pyproject console script, python -m runtime,
  and distinct OS/Graph Supervisor module paths.
- Added guest-only real socket lifecycle tests and cross-process runtime-lock
  tests. The normative pass/fail criteria are in the B0 disposable VM standard.
- Added pure-memory wire framing tests. Hardened unframe_gate_call and
  unframe_gate_result to reject trailing bytes, body-length mismatch and
  inconsistent payload lengths. Valid frame format remains unchanged.

## Validation

- Entrypoint import-only and legacy/Graph Supervisor import tests: 4 passed.
- Pure-memory wire framing tests: 6 passed; in-memory WireHost dispatch tests: 2 passed; mocked socket-path ownership tests: 4 passed.
- Combined selected pure-memory ABI/Mainspace/Policy/Handle/Mem/MockFsBackend/
  framing/entrypoint/socket-path ownership regression: **90 passed in 0.18s**.
- Disposable QEMU/KVM guest B0 exit suite: **15 passed in 3.59s**, guest exit 0, QEMU exit 0. Per-file results and hashes are in `records/W1_13_B0_DISPOSABLE_VM_EXECUTION_2026-12-05.md` and `records/evidence/`.
- Selected AST parse and git diff --check passed.

## Scope deliberately not run

- No tests/l5/, namespace/unshare, mount mediation, Landlock, seccomp
  integration, Mainspace L4/KVM guest API, VFIO, device ioctl, firmware,
  driver, DMA, PCIe, GPU, physical-storage or hardware bring-up tests.
- No HTTP server or UI network exposure test.
- QEMU/KVM was used only as the approved isolation envelope for real AF_UNIX,
  temporary-filesystem and process-lock compatibility tests. No physical
  device passthrough or host filesystem share was used.

## B0 gate

**B0 ACCEPTED.** All 15 required tests passed in one disposable VM run.
The exact normative basis, per-invariant pass/fail criteria, containment
profile, raw console log, hashes, resource limits and residual limitations
are recorded in:

- `records/W1_13_B0_DISPOSABLE_VM_ACCEPTANCE_STANDARD_2026-12-05.md`
- `records/W1_13_B0_DISPOSABLE_VM_EXECUTION_2026-12-05.md`
- `records/evidence/W1_13_B0_VM_CONSOLE_2026-12-05.log`
- `records/evidence/W1_13_B0_VM_PROFILE_2026-12-05.txt`

The lstat/stat-to-unlink sequence remains non-atomic and is explicitly not
accepted as race-free. Stale runtime-lock reclamation and W1.11-G2 durable
cross-process authority remain deferred. B0 acceptance authorizes proceeding
to B1 only; it does not authorize L5 or hardware work.
