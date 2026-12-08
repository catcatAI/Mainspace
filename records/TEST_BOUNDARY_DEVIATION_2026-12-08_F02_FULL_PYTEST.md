# Test Boundary Deviation — 2026-12-08 F-02 Full Pytest Invocation

**Date:** 2026-12-08  
**Related work:** W4.13-A3.3.3.3 F-02 implementation verification  
**Classification:** accidental test-boundary deviation; no product/runtime defect established by this deviation

## Event

The command `pytest -q` was run from the repository root during F-02 verification. This was broader than the authorized focused input test matrix and contrary to the master plan's explicit prohibition on executing `tests/l5` on the daily-use development host.

The run collected the repository suite, including `tests/l5`, and completed with **2377 passed, 1 failed**. The failure was `tests/l5/test_namespace.py::test_apply_minimal_namespace_subprocess`; the subprocess reported `{'ok': False, 'available': True, 'maps_ok': False, 'reason': 'uid/gid map setup failed'}`. The run also emitted fork/thread and wire test warnings. This result is not evidence for F-02 acceptance and does not establish a regression in the changed input files.

## Containment and corrective action

- No additional L5 command, namespace setup, kernel integration, device-node access or hardware operation was performed after the result was observed.
- F-02 acceptance relies only on the explicit focused test commands listed in its acceptance record.
- Future verification commands must enumerate the approved test files explicitly; never use repository-wide `pytest -q` or an unfiltered test selector on this host.
- Any L5/kernel/namespace validation remains separately gated and must use its specifically authorized environment and scope.

No commit or push was performed.
