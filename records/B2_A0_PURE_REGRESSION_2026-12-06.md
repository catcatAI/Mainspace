# B2-A0 Pure / In-Memory Regression — 2026-12-06

**Status:** COMPLETED — pure/in-memory only  
**Selection:** 18 test modules; only top-level test functions with no `tmp_path` fixture were selected. No filesystem-backed tests, socket tests, subprocess tests, namespace tests, mount tests, `tests/l5/`, VM or hardware tests were selected.

The exact selected node list was generated from the checked-in AST of these modules:

- `tests/contract/test_abi_golden.py`
- `tests/contract/test_errors.py`
- `tests/contract/test_gate.py`
- `tests/contract/test_handle.py`
- `tests/contract/test_sticky.py`
- `tests/mainspace/test_concurrency.py`
- `tests/mainspace/test_mainspace.py`
- `tests/mainspace/test_mem.py`
- `tests/mainspace/test_object_service_rights.py`
- `tests/mainspace/test_policy_gate.py`
- `tests/mainspace/test_sticky_integration.py`
- `tests/mainspace/test_fs_backend_memory.py`
- `tests/mainspace/test_fs_open_transaction.py`
- `tests/mainspace/test_mem_accounting.py`
- `tests/wire/test_frame_contract.py`
- `tests/wire/test_host_memory.py`
- `tests/test_policy.py`
- `tests/test_metrics.py`

**Execution result:** 97 explicitly selected top-level node IDs; pytest collected 100 cases after parameterization; **100 passed in 0.18s**. `git diff --check` passed. This is a pure/in-memory regression result, not filesystem/network/kernel/VM acceptance.

## Pure probes (read-only / in-memory)

- PER_TENANT object: a job with no trusted tenant binding accepted a caller-selected tenant label and could retrieve the object using that label. A job bound to `tenant-a` rejected a caller-supplied `tenant-b` value.
- Policy: unknown `PO_`-prefixed point returned DEFER; unknown non-`PO_` label returned ALLOW. Mainspace's unknown Gate policy-point path remains fail-closed (covered by the selected regression).
- Memory: negative offset `-1` write returned success, increased slot length from 8 to 9, and left accounting at 8.
- Service registration: calling `MemService().make_handler(ms)` twice raised `ValueError` on duplicate Gate registration; duplicate rejection is deterministic, but uniform service lifecycle semantics remain underspecified.

No persistent files, sockets, processes, kernel features, devices or hardware were touched by the probes.
