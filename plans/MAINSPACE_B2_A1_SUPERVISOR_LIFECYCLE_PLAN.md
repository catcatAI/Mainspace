# W1.13-B2-A1 — Supervisor / Mainspace Drain and Restart Lifecycle

**Status:** ACCEPTED — pure/fake in-process lifecycle contract; see `records/B2_A1_SUPERVISOR_MAINSPACE_DRAIN_RESTART_2026-12-06.md`  
**Audit source:** `records/B2_A0_MAINSPACE_GATE_OWNERSHIP_AUDIT_2026-12-06.md`  
**Scope:** real in-process lifecycle coordination only; no kernel, Guest or hardware work.


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-GOV-001；R-APP-001**。
- **階段對應：** A1 lifecycle/drain/restart：對照 Graph Application identity 與 supervisor lifecycle；不可把 in-process supervisor 當 OS process manager。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

## 1. Objective

Replace the current simulated Supervisor D2 drain with an actual bounded Mainspace job drain, prevent new Gate work before clean shutdown, and make restart create a fresh coherent Mainspace/service lifecycle. A Supervisor must never report STOPPED/clean while the boot job, HandleLeases, WireHost workers or service finalizers remain active.

## 2. Baseline findings closed by A1

- `Supervisor.stop()` validates `timeout_ms`, closes Mainspace Gate admission, stops WireHost, drains the `boot` job using the remaining shared deadline, and only reports clean STOPPED when all required results and persistence succeed.
- `soft`, `drain` and `force` have explicit outcomes; force is always unclean.
- `Supervisor.restart()` refuses an unclean generation and resets Mainspace, PolicyModule, MetricsCollector and SessionManager after a clean drain.
- WireHost tracks connection workers, closes active connections and joins accept/connection threads within the shared deadline.

## 3. Additional drain-completion hardening

The post-acceptance review found that HandleLease-only draining did not account for direct in-process Gate methods without a handle contract, and job reaping could publish DESTROYED before a finalizer callback had completed successfully. The supplementary implementation now:

- counts every Gate dispatch per job, including no-handle methods, before policy/handler work begins;
- rejects new dispatches after `begin_job_drain()` and waits for the in-flight count to reach zero;
- prevents reaping while a Gate dispatch is active;
- detaches handle references and runs object finalizers before removing the job or setting DESTROYED;
- records `FINALIZATION_FAILED`, retains the pending finalizer set and allows a later explicit destroy retry;
- sweeps unreferenced `PER_JOB` objects during job teardown;
- prevents new job/object ownership from being created while the owner job is draining;
- registers each accepted WireHost connection in the connection set before starting its worker, so stop cannot snapshot the worker without its socket.

## 3. Required lifecycle contract

1. **Admission barrier:** transition Supervisor to DRAINING and mark the `boot` job DRAINING before final checkpoint or STOPPED state. Any new Gate call after the barrier returns `MS_E_BUSY`/job-gone and cannot enter a handler.
2. **Bounded drain:** use `timeout_ms` as a validated finite deadline. Revoke all boot-job handles and wait for active HandleLeases/finalizers through Mainspace's existing `destroy_job()` contract. No fake `drained_ok=True` default.
3. **Wire shutdown:** stop accepting new connections, close idle connections, and track/join connection workers within the same bounded deadline. No worker may call Gate after the admission barrier.
4. **Truthful result:** only transition to STOPPED when Gate admission is closed, Mainspace job drain succeeds, WireHost accept/worker threads are stopped, and sessions are closed. On timeout/failure, preserve DRAINING/STOPPED_UNCLEAN evidence and never report clean.
5. **Ordering:** checkpoint/journal/event records must be written only after the actual drain outcome is known. STOPPED must be the final externally visible transition.
6. **Idempotency:** repeated stop calls must not re-open admission, double-finalize objects, duplicate-release accounting or corrupt lock ownership.
7. **Restart:** restart is permitted only after a successful clean drain. It must create a fresh Mainspace/Policy/Metrics/service registry (or an equally explicit new generation), ensure old MemService finalizers and objects are fully finalized, and register one new finalizer owner. If drain fails, restart must refuse to boot a second generation.
8. **Mode semantics:** define `soft`, `drain`, and `force` explicitly. `force` must be marked unclean; it cannot claim successful lease/finalizer completion. `soft` and `drain` may not silently share simulated behavior.

## 4. Test design — pure/fake only on the daily host

Add a focused module such as `tests/test_supervisor_lifecycle_contract.py` using fake persistence and fake WireHost ports. Do not instantiate a real WireHost listener or touch runtime-root files on the daily host.

Required cases:

- stop marks Mainspace admission closed before final checkpoint;
- a held Gate HandleLease prevents clean STOPPED until release;
- a timed-out drain returns unclean and leaves the job safely DRAINING;
- WireHost listener/connection workers stop within the same bounded deadline;
- STOPPED is not visible before job and WireHost drain completion;
- repeated stop is idempotent;
- invalid, negative, non-finite or excessive timeout values fail closed;
- restart builds a new Mainspace and a new MemService finalizer owner;
- restart refuses when previous drain is unclean;
- `soft`/`drain`/`force` have distinct, tested results.

Use fake store/journal/checkpoint/event functions or an injected Supervisor persistence port. Do not use `tmp_path`, real socket files, subprocesses, KVM, `tests/l5/`, namespace/mount/Landlock/seccomp or hardware tests in this slice.

## 5. Non-goals

- Trusted tenant/persona owner binding and MemService negative/range validation are B2-A2; see `plans/MAINSPACE_B2_A2_TRUSTED_SCOPE_AND_MEMORY_BOUNDS.md`.
- Wire frame-size limits, active connection caps, peer authentication, socket chmod and UI auth are B2-A3.
- Mainspace mutable object API, HandleTable legacy mutable lookup and sticky cache scoping are B2-A4.
- FsService path TOCTOU/backend injection belongs to W2.3; durable cross-process authority belongs to W1.11-G2/W2.16.
- No changes to Gate IDs, Method IDs, rights bits, MsError codes or 72/40-byte ABI golden layouts.

## 6. Acceptance

- No clean STOPPED state while any boot-job HandleLease or service finalizer remains active.
- No Gate handler can begin after admission closes.
- Shutdown/restart tests cover timeout, races, idempotency and service-finalizer ownership.
- All selected pure/fake tests pass; `py_compile` and `git diff --check` pass.
- No filesystem integration is run on the daily host. Any later real socket/process verification requires a separate explicit disposable-target approval.

No commit/push.
