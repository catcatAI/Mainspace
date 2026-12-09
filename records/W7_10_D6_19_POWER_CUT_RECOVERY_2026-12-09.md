# W7.10-D6.19 Power-cut recovery: kernel-held runtime lock, torn-file tolerance, restart proof

- Date: 2026-12-09
- Status: **ACCEPTED (bounded)** for the local Demo A data root on this machine. No physical power-cut test and no filesystem-level power-fail test were run.
- Supersedes the limitation in `records/W7_10_D6_18_STALE_RUNTIME_LOCK_RECOVERY_2026-12-09.md`.
- Related: runbook §6, `scripts/crash-recovery-check.py`, `scripts/acceptance-demo-a.sh` step 5.

## 1. The question this answers

D6.18 made the failure readable, but a person still had to delete a file by hand. On a real computer a power cut would end the same way: the next login fails until someone removes `runtime/runtime.lock`. That is not recovery. This slice makes recovery automatic.

## 2. Why the old lock could not recover

- `Supervisor._acquire_lock()` created the lock with `O_CREAT | O_EXCL` and treated a failed create as "another instance".
- File existence survives every process death, so a power cut left a permanent blocker. The file content (the PID) was written but never used to decide anything.
- The safety goal was real: "do not boot a new generation while old workers or leases may still exist". The mistake was using file existence to express it.

Two more crash paths could also block the boot:

- `runtime/journal.py:read_all()` parsed every line; one torn final line (append interrupted by the power cut) raised `JSONDecodeError` and stopped the boot.
- `read_checkpoint()` parsed the checkpoint file without a guard; a damaged file raised and stopped the boot.

## 3. Changes

### 3.1 Runtime lock is now held by the kernel

`runtime/supervisor.py`

- `_acquire_lock()` opens `runtime.lock` (`O_CREAT | O_RDWR`, mode 0600) and takes `flock(LOCK_EX | LOCK_NB)` (Windows fallback: `msvcrt.locking`). If another live process holds it, acquisition fails exactly as before.
- The kernel drops the lock when the process ends — normal exit, SIGKILL, or power loss. A crash therefore cannot block the next start.
- The owner record is JSON: `schema`, `pid`, `boot_id`, `started_at_unix_ns`, `root`. `boot_id` separates "same boot, killed process" from "machine rebooted".
- If a previous record is present when the lock is taken, the previous owner is gone by construction. `_lock_recovery` records `previous_pid`, `previous_boot_id`, `previous_started_at_unix_ns`, `reclaimed: true`, and `start()` writes a `runtime.lock_reclaimed` event (severity `warning`).
- Unreadable or torn record content is replaced, not obeyed. Interpretation of the record never gates the boot; the kernel lock does.
- `_release_lock()` keeps the inode-identity check, unlinks only its own lock, then unlocks and closes.
- Unchanged: a generation that stops uncleanly does not release the lock and `Supervisor.start()` still refuses to restart from `STOPPED_UNCLEAN` in the same process.

### 3.2 Torn-write tolerance

`runtime/journal.py`

- `read_all()` skips unparsable lines and keeps every valid entry.
- `read_checkpoint()` treats a damaged checkpoint as absent, and first moves the file to `checkpoint.json.corrupt-<unix>-<n>` so the damage stays as evidence. The journal replay then rebuilds state.

### 3.3 Login message now means what it says

`ui/server.py`, `ui/index.html`

- The `demo_host_startup_failed` detail `runtime_lock_held` is now attached only when the error actually says another instance holds the lock, that is, a live second process.
- The message changed from "the previous run did not stop cleanly, remove this file" to "another Mainspace process is using this data folder; close it and try again".
- The startup warning that told users to delete `runtime.lock` was removed, because that advice is no longer correct.

## 4. Evidence

### 4.1 Unit and process tests (real child processes)

```
tests/test_supervisor_lock_process.py   4 passed
   exclusive across processes, owner record names pid/root/schema
   second generation in the same process refused while locked
   SIGKILL of the owner -> successor starts, reports previous_pid, lock_reclaimed event, clean stop removes the lock
   unreadable record replaced instead of blocking
tests/test_journal.py                   5 passed (2 new: torn line skipped, corrupt checkpoint quarantined)
```

### 4.2 End-to-end crash recovery on the real server

`scripts/crash-recovery-check.py`, fresh private data root, Chromium:

```
PASS  first run: registered and logged in
PASS  saved a document and started the calculator
PASS  power-cut stand-in: SIGKILL left the lock record (pid 197545)
PASS  restart: login succeeded with no manual lock removal
PASS  the saved document came back with identical content
PASS  apps still launch and run after recovery
PASS  recovery is recorded in runtime/events.jsonl
PASS  SIGTERM exit 0 and the lock was released
crash recovery: PASS
```

### 4.3 Acceptance

```
scripts/acceptance-demo-a.sh
PASS  python >= 3.11 and demo entry points present
PASS  package manifest verified and byte-identical to ui/index.html
PASS  focused regression          244 passed
PASS  browser E2E                 E2E_ALL_OK, 34 steps
PASS  crash recovery
Demo A acceptance: PASS (regression + browser E2E + crash recovery)   exit=0
```

## 5. Recovery behaviour on a real machine now

| Event | What the user does now |
| --- | --- |
| Normal quit (Ctrl+C, SIGTERM, tray shutdown) | Nothing. Lock released, no file left. |
| Process killed (SIGKILL, OOM, crash) | Nothing. Next start takes the lock, records `runtime.lock_reclaimed`, documents are intact. |
| Power cut, then boot | Nothing. The kernel has already dropped the lock; the first login recovers as above. A second server on the same data folder at the same time is refused with a plain message. |
| Torn journal line or damaged checkpoint | Nothing. The bad line is skipped; a damaged checkpoint is moved to `*.corrupt-*` and the journal is replayed. |

## 6. Limits — do not overstate

- Verified by SIGKILL on this machine, not by a physical power loss. No filesystem power-fail (torn sector / lost write cache) test was run; that needs a disposable VM with power-off fault injection, which is not approved.
- Atomicity of the workspace file writes, the checkpoint store and the CAS store was not re-tested here; only the runtime lock, the journal read path and the checkpoint read path changed.
- `boot_id` is recorded but the boot path does not branch on it; it exists for diagnosis and for a future stricter check. Nothing depends on it today.
- No UPS, no autostart and no systemd unit is part of this slice: after a real power cut the user starts the demo again by hand. The recovery itself is automatic.
- Windows locking is implemented but untested; the demo ships on Linux.
