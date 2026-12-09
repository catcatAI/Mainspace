# W7.10-D6.18 Stale runtime lock: clean SIGTERM shutdown and an actionable login failure

- Date: 2026-12-09
- Status: **ACCEPTED (bounded)**. Fixes the failure the user hit: `登入失敗：demo_host_startup_failed`.
- Related: `records/W7_10_D6_17_DEMO_A_REACCEPTANCE_AND_LOCALIZATION_2026-12-09.md`, runbook §6.

## 1. Reported failure and root cause

Symptom: after restarting the demo, login failed with only `demo_host_startup_failed`.

Cause, confirmed on a copy of the data root (no change to the original at diagnosis time):

- The previous server process (PID 179970) ended without a clean drain.
- `runtime/runtime.lock` is created with `O_CREAT | O_EXCL` and is released only after a **clean** stop. An unclean stop keeps it on purpose ("another generation must not boot while old workers/leases may still exist").
- `runtime/runtime.lock` still contained `179970`, and no process with that PID existed.
- `Supervisor.start()` therefore returned `{"ok": False, "reason": "another runtime instance holds the lock"}`, and `MainspaceDemoHost.start()` raised `DemoHostStartupError: Runtime Supervisor did not start successfully`.

Reproduction on a copy (`cp -a ~/.mainspace-demo /tmp/lockcheck`):

```
lock pid: 179970
with stale lock   -> DemoHostStartupError: Runtime Supervisor did not start successfully
without stale lock -> START OK
closed cleanly
```

So the data was intact; only the lock file blocked startup.

## 2. Two defects behind the failure

1. **SIGTERM was not a clean stop.** Only SIGINT/KeyboardInterrupt took the Coordinator drain path. A plain `kill`, a terminal close signal or a session-manager SIGTERM killed the process and left the runtime lock behind. The runbook listed this as a known limitation instead of a defect.
2. **The failure was not actionable.** The login route returned only the error code; the UI showed `demo_host_startup_failed` with no reason and no recovery step, and the server printed nothing at startup.

## 3. Changes

- `ui/server.py`
  - SIGTERM and SIGHUP now raise `KeyboardInterrupt` in the main loop, so they take the same drain/Coordinator path as Ctrl+C. Unsupported platforms (no signal or not the main thread) are skipped.
  - At startup, if `<data root>/runtime/runtime.lock` exists, the server prints one warning that names the file and the condition.
  - `DemoHostStartupError` responses now include `reason: "runtime_lock_held"` and `data_root` when that lock file is present, in addition to the existing error code.
- `ui/index.html`
  - `request()` now keeps the failure payload on the thrown error.
  - The login handler maps `runtime_lock_held` to a clear message (Chinese and English) that names the lock file to remove, and still requires the user to confirm no other Mainspace process runs. The server does not delete the lock automatically: the fail-closed contract stays unchanged.
- `ui-package/` rebuilt (byte-identical to `ui/index.html`).

## 4. Evidence

```
# SIGTERM is now a clean stop and the demo survives a restart
after login, runtime.lock exists: True
SIGTERM exit code: 0
runtime.lock after SIGTERM: False
restart + login after SIGTERM: OK
SIGINT exit code: 0

# Killed process: the new message appears instead of a bare code
lock present: True pid in lock: 193142
killed server; lock still present: True
login error text: 上次執行沒有正常結束，本機執行鎖仍存在。 請先確認沒有其他 Mainspace 程序在執行，然後移除下列檔案再試一次： /tmp/ms-stale/runtime/runtime.lock
server startup warning: Warning: /tmp/ms-stale/runtime/runtime.lock exists from a previous unclean run. ...

scripts/acceptance-demo-a.sh
PASS  python >= 3.11 and demo entry points present
PASS  package manifest verified and byte-identical to ui/index.html
PASS  focused regression          235 passed
PASS  browser E2E                 E2E_ALL_OK, 34 steps
Demo A acceptance: PASS           exit=0
```

Regression found and fixed during this slice: the new startup warning read `httpd.state_root` directly and broke the fake-server test (`test_main_finally_uses_shutdown_coordinator`); it now uses `getattr` and is skipped when the attribute is absent.

## 5. Recovery procedure for the user (unchanged fail-closed rule)

1. Make sure no Mainspace process runs: `pgrep -af "ui/server.py"`.
2. Remove the lock: `rm <data root>/runtime/runtime.lock`.
3. Start the server again and log in.

The login message now prints step 1–2 and the exact path. For this incident the stale lock of `~/.mainspace-demo` was moved aside to `runtime/runtime.lock.stale-179970` (not deleted) after confirming PID 179970 was gone.

## 6. Remaining limitation

> **Superseded by `records/W7_10_D6_19_POWER_CUT_RECOVERY_2026-12-09.md`.** D6.19 replaces the existence-based lock with a kernel file lock, so a crash or power cut no longer leaves a blocker and no manual removal is needed. The login message in this record is kept only as the fallback text for a genuinely live second process.

