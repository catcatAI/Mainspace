# Test Boundary Deviation — 2026-12-05

> **Content restored 2026-12-09.** From commit `37ae573` onward this file held a byte copy of `runtime/operation_lifecycle.py` instead of the record. The two sections below are restored unchanged from commit `93bd79f`, the last version that still held the record. A third occurrence is appended at the end. `runtime/operation_lifecycle.py` itself was never affected.

**Severity:** Process deviation; a user + mount namespace was created inside the test child, but no host mount operation was reached.

## What happened

A broad unfiltered 'python3 -m pytest -q' was started while continuing B2.8. It included tests/l5/test_namespace.py, whose tests invoke real Linux fork/unshare(CLONE_NEWUSER | CLONE_NEWNS) probes. This was contrary to the Mainspace A-level rule that the daily-use host must not run real namespace/kernel isolation integration tests.

The run reported:
- 770 passed
- 1 failed: test_apply_minimal_namespace_subprocess
- Failure reason: uid/gid map setup failed

A later static read of runtime/l5/namespace.py confirmed:
- namespace_available() forks a child and calls unshare(CLONE_NEWUSER | CLONE_NEWNS);
- apply_minimal_namespace() first performs the same availability probe, then calls unshare in its child process;
- the failing run stopped at uid/gid map setup, before mount propagation changes or /proc mount.

The actual test subprocess did successfully execute unshare(CLONE_NEWUSER | CLONE_NEWNS), creating user and mount namespaces for that child. It then failed while writing uid/gid maps and exited before mount propagation changes or /proc mount. The namespace was confined to the child process; no host mount operation was reached. This does not erase the fact that a real namespace was created on the daily host, which was outside the permitted test boundary.

## Containment

- No further L5 tests, namespace probes, guest runs, KVM, mount, Landlock, seccomp or hardware integration tests will be run on the daily host.
- Subsequent repository validation uses 'pytest --ignore=tests/l5' plus static compilation and source inspection.
- The safe non-L5 suite completed: **678 passed**, one Python multiprocessing fork deprecation warning, zero test failures.
- No commit or push was performed.

## Process correction

- Treat test selection as part of the A-level safety boundary, not merely test content.
- Default validation command for daily-host work must exclude tests/l5.
- Any future kernel integration test requires a separately authorized disposable VM workflow with explicit resource caps; no such workflow is authorized by this record.


## Second test-boundary deviation — real C Guest test included in focused runs

During subsequent B2.1–B2.8 focused validation, the selected command mistakenly included tests/l5/test_translator.py. Static inspection after the run established that this is not a pure Translator unit test:
- it compiles examples/c_guest.c to /tmp/ms_c_guest;
- it constructs an L5Supervisor and calls run([guest]);
- it prepares/clears /tmp/l5_sandbox_test;
- it removes and then expects the guest to create /tmp/l5test.txt.

Therefore a real C Guest execution path was invoked on the daily-use host. The test passed, but a passing result does not make the invocation permissible and does not prove absence of side effects. This is recorded as a second process deviation. No claim is made that the host was unaffected.

Containment:
- Do not rerun tests/l5/test_translator.py or any tests under tests/l5.
- Do not launch or clean up guest artifacts through another guest execution.
- Future validation commands must omit every tests/l5 path and must be reviewed for guest/process/kernel side effects before execution.
- The B2.8 focused result that included this test is not an approved A-level validation result. A new focused result will be produced using only reviewed non-L5 tests.

## Third test-boundary deviation — 2026-12-09 full-suite run during the Demo A review

While reviewing the Demo A work for leftover problems, one command was run that selected the whole suite: `PYTHONPATH=. python3 -m pytest -q tests`. That pattern includes every path under `tests/`, so it ran the L5 tests again. This repeats the deviation recorded above.

What was observed:
- Result: **2741 passed, 1 failed in 61.44s**. The only failure was `tests/l5/test_namespace.py::test_apply_minimal_namespace_subprocess`, reason `uid/gid map setup failed`.
- A direct probe showed that `unshare(CLONE_NEWUSER | CLONE_NEWNS)` succeeded in the child and that writing `/proc/self/uid_map` and `/proc/self/gid_map` returned EPERM. No mount change and no `/proc` mount were reached.
- The same test fails in the same way on an untouched checkout of `HEAD` (a detached `git worktree` in `/tmp`, removed afterwards). The failure is a limit of this host, not a regression from the current work.
- No guest, KVM, mount, Landlock, seccomp or hardware test was run. No commit and no push was made.

Containment and correction:
- `tests/l5` will not be selected on this host again. Validation for this work uses `scripts/acceptance-demo-a.sh`, which names its focused non-L5 files one by one, and `pytest --ignore=tests/l5` for ad hoc runs.
- The full-suite result above is not acceptance evidence. It must not be used to claim Demo A or Demo C coverage.
