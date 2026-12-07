# Test Boundary Deviation — 2026-12-07 — W4.13-A3.2.2.1

**Classification:** Unintended execution of prohibited L5 test suite  
**Command:** pytest -q  
**Expected boundary:** The Mainspace master plan explicitly prohibits running tests/l5/ on the daily development host. Only the A3.2.2.1 focused and named cross-owner pure/in-process test commands were authorized for this work package.

## Observed result

The unfiltered command included tests/l5/ and completed with **2205 passed, 1 failed, 13 warnings in 31.30s**. The failing test was tests/l5/test_namespace.py::test_apply_minimal_namespace_subprocess.

It returned: {'ok': False, 'available': True, 'maps_ok': False, 'reason': 'uid/gid map setup failed'}.

## Source-level operation trace

Inspection of runtime/l5/namespace.py and tests/l5/test_namespace.py after the run established:

1. namespace_available() forked a child and attempted unshare(CLONE_NEWUSER | CLONE_NEWNS).
2. apply_minimal_namespace() then attempted unshare(CLONE_NEWUSER | CLONE_NEWNS) in its subprocess.
3. _write_id_maps() attempted writes to /proc/self/setgroups, /proc/self/uid_map and /proc/self/gid_map; at least one UID/GID map write failed and apply_minimal_namespace() returned immediately.
4. The failing path therefore did not reach the subsequent mount(... MS_REC | MS_PRIVATE ...) or /proc mount calls. No claim is made about other L5 tests beyond the captured overall result and warnings.

This was a real, unintended kernel namespace interaction, not a pure/mock test. It was not part of A3.2.2.1 implementation or acceptance evidence. No physical hardware, device node, firmware or driver operation is evidenced by this failure.

## Containment and follow-up

- Stop running unfiltered pytest -q on the daily host.
- Do not rerun any tests/l5/ test on this host.
- Continue using only explicit allowlisted focused test commands that exclude tests/l5/.
- Any future namespace/Landlock/kernel integration requires its own explicit disposable-VM approval and safety plan.
- No source change was made to runtime/l5/namespace.py or any tests/l5/ file as a result of this deviation.

The broad run occurred when the owner test file had 18 tests; eight additional focused tests were added later and are included in the final selected results (26 focused owner, 123 combined input/router/contracts, 121 cross-owner). The deviation is recorded transparently and does not alter the scoped A3.2.2.1 focused/cross-owner test results; it remains a project safety-process incident to be considered separately.
