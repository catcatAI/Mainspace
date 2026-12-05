# W1.13-B2-A1 — Supervisor / Mainspace Drain and Restart Lifecycle

**Date:** 2026-12-06  
**Status:** ACCEPTED — pure/fake in-process lifecycle contract  
**Next:** W1.13-B2-A3.3 trusted peer identity and socket access policy

## 1. Implementation

- Added `Mainspace.begin_job_drain(job_id)` as the supervisor admission barrier. It marks the job DRAINING under the Mainspace lock before external ingress shutdown; subsequent Gate calls are rejected with `MS_E_BUSY`.
- Reworked `Supervisor.stop()` to validate a finite bounded integer timeout (`0..30000 ms`), close Mainspace Gate admission first, stop WireHost, then drain the boot job using the remaining shared deadline.
- Defined mode semantics: `soft` makes a non-waiting Mainspace drain attempt; `drain` waits for leases within the shared deadline; `force` is always reported unclean and cannot claim graceful completion.
- Clean STOPPED now requires the admission barrier, WireHost shutdown, Mainspace boot-job drain, lifecycle/checkpoint/journal persistence and lock release to succeed. Failures produce STOPPED_UNCLEAN; the runtime lock is retained when shutdown is unclean.
- Checkpoint/journal are written only after the actual drain result is known. Persistence failures fail closed. DRAINING/STOPPED_UNCLEAN retry paths are supported; clean STOPPED is idempotent.
- `Supervisor.restart()` now refuses an unclean previous generation. After a clean drain it creates a fresh Mainspace, PolicyModule, MetricsCollector and SessionManager before booting the next generation. Direct start from STOPPED/FAILED also resets the in-process generation; start from STOPPED_UNCLEAN is refused.
- `RuntimeState.STOPPED_UNCLEAN` may transition back to DRAINING for an explicit retry.
- `WireHost` now tracks connection worker threads and joins the accept thread plus connection workers within one shared deadline. Stop closes the listener and active connections, returns a truthful boolean and remains retryable if a worker outlives the deadline.

## 2. Pure/fake acceptance

Exact selection: **65 explicitly selected pure/fake node IDs; 66 pytest cases passed in 0.45s.** The run included:

- Supervisor stop ordering and Gate admission barrier;
- held HandleLease blocks clean STOPPED until released;
- finalizer executes once after late lease release;
- drain timeout leaves STOPPED_UNCLEAN and a retry can complete;
- `soft` / `drain` / `force` mode outcomes;
- WireHost worker shutdown with an in-memory blocking socket double;
- restart refusal after unclean drain;
- clean restart constructs a fresh Mainspace/Policy/Metrics/Session generation;
- invalid timeout, checkpoint failure, DRAINING status failure and lock-release failure fail closed;
- Mainspace/HandleTable/Policy/MemService/ABI/concurrency compatibility contracts.

`py_compile` and `git diff --check` passed. No real Unix listener, filesystem integration, subprocess, VM/Guest, namespace/mount/Landlock/seccomp, `tests/l5/`, device or hardware test was run for the accepted A1 batch.

## 3. Scope and limitations

- This proves the Python in-process Supervisor/Mainspace lifecycle contract using fake persistence and fake WireHost ports plus an in-memory socket double.
- It does not prove real Unix socket shutdown under kernel scheduling, process crash behavior, cross-process durable authority, WAL/fsync, or kernel isolation.
- Wire frame maximum size, active connection caps, peer identity/authentication and socket permissions remain B2-A3.
- No Mainspace/Gate module extraction is authorized by A1.

## 4. Test-boundary disclosure

An earlier aggregate focused command unintentionally included five `tmp_path` ResMgr tests from `tests/mainspace/test_mem_accounting.py`. That aggregate (68 passed in 0.18s) is not used as pure-only acceptance. The deviation is disclosed in `records/TEST_BOUNDARY_DEVIATION_2026-12-06_B2_A1.md`. The final A1 acceptance run explicitly excluded all `tmp_path` tests and passed 66 cases.

No commit/push.


## 5. Post-acceptance drain-completion hardening — 2026-12-06

The A1 lifecycle review was extended to cover no-handle Gate methods and finalizer completion, which were not fully represented by HandleLease-only tests. The implementation now counts every per-job Gate dispatch, waits for that count to reach zero, and prevents `reap_job()` from publishing DESTROYED until all pending finalizers have succeeded. A failed finalizer leaves the job in `FINALIZATION_FAILED` with its pending object set retained; a later `destroy_job()` retries it. Job teardown also finalizes unreferenced `PER_JOB` objects, and object/job creation is rejected after the drain barrier.

WireHost accept now registers both the connection and worker under the registry lock before starting the thread. This closes the race where stop could snapshot a worker but miss its connection before `_handle_conn()` registered it. Active connection admission and frame-size bounds remain B2-A3.

**Supplemental regression:** 109 explicitly selected pure/fake node IDs, **112 pytest cases passed in 0.17s**. New exact cases cover a blocked no-handle Gate dispatch, rejection after admission closes, finalizer failure preventing clean destroy and succeeding on retry, unreferenced per-job object finalization, create/reactivate rejection during drain, and WireHost connection/worker registration under a fake listener. `py_compile` and `git diff --check` passed. Every selected test excluded `tmp_path`; no filesystem integration, real listener, subprocess, VM/Guest, namespace/mount/Landlock/seccomp, `tests/l5/`, device or hardware test ran.

This supplements, and does not replace, the original A1 acceptance of 65 selected pure/fake node IDs / 66 cases. No commit/push.


## 6. Final post-hardening regression — 2026-12-06

After the no-handle Gate-dispatch/finalizer/reaping hardening and A3.1/A3.2 framing changes, an explicit file-level pure/fake regression command selected only these nine files: `tests/mainspace/test_job_gate_drain_hardening.py`, `tests/test_supervisor_lifecycle_contract.py`, `tests/wire/test_frame_contract.py`, `tests/wire/test_host_memory.py`, `tests/mainspace/test_mainspace.py`, `tests/mainspace/test_mem.py`, `tests/contract/test_abi_golden.py`, `tests/mainspace/test_policy_gate.py`, and `tests/mainspace/test_concurrency.py`. **87 passed in 0.44s.** All nine files use in-memory/fake test paths; no tmp_path, real socket, filesystem, subprocess, VM/Guest, L5, namespace/mount or hardware tests were invoked. `git diff --check` passed.
