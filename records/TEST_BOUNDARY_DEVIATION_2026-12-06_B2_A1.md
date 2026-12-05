# Test Boundary Deviation — B2-A1 Lifecycle Focused Run

**Date:** 2026-12-06  
**Classification:** DAILY-HOST TEST-SCOPE DEVIATION — DISCLOSED  
**No hardware/kernel incident observed.**

## What happened

A focused pytest command was issued for:

```bash
python3 -m pytest -q -p no:cacheprovider --disable-warnings \
  tests/test_supervisor_lifecycle_contract.py \
  tests/wire/test_host_memory.py \
  tests/mainspace/test_mainspace.py \
  tests/mainspace/test_mem.py \
  tests/contract/test_abi_golden.py \
  tests/mainspace/test_policy_gate.py \
  tests/mainspace/test_concurrency.py \
  tests/mainspace/test_mem_accounting.py
```

The command completed **68 passed in 0.18s**. Subsequent AST review established that `tests/mainspace/test_mem_accounting.py` contains five top-level tests with a `tmp_path` fixture. Those five cases instantiate `ResMgr` on pytest-managed temporary directories and perform real temporary-filesystem operations. They were unintentionally included in the command.

The other 63 selected cases were pure/in-memory tests or fake-port tests. No `tests/l5/`, namespace, mount, Landlock, seccomp, Unix listener, subprocess, VM/Guest, device, firmware, driver, DMA, VFIO/PCIe, GPU or physical hardware test was included.

## Impact boundary

- Five pytest-managed temporary-directory ResMgr cases performed host temporary-filesystem operations.
- No repository source files were used as test data targets by those cases; their explicit `tmp_path` roots are isolated pytest temporary directories.
- This was not a kernel, block-device, hardware, namespace or mount experiment.
- The 68-pass aggregate is **not** accepted as a pure-only B2-A1 result because it includes those five filesystem-backed cases.
- The temporary-path cleanup/retention state was not independently verified; no claim is made that all pytest temporary artifacts were immediately deleted.

## Corrective action

1. Record this deviation without rewriting or hiding the original test result.
2. Re-run only AST-enumerated node IDs whose test functions do not accept `tmp_path`; do not include `tests/mainspace/test_mem_accounting.py` filesystem-backed cases.
3. For future focused suites, generate and review exact node IDs before execution; do not include an entire module merely because some tests in it are pure.
4. No broad pytest discovery, `tests/l5/`, filesystem/GC/process integration, namespace/mount, VM or hardware test may be run on the daily host.

No commit/push.
