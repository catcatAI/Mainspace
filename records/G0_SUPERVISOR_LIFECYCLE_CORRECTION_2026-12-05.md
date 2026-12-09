# G0-C — Legacy Supervisor Lock Ownership Correction

**Date:** 2026-12-05  
**Scope:** Static lifecycle/persistence review and temporary-directory lock unit tests. No runtime service was started.

## Finding

CLI/UI may reconstruct a Supervisor from status.json without acquiring the original process lock. The old _release_lock() unconditionally unlinked runtime.lock even when this object had no lock FD. Thus an observer/stop helper could remove another process's lock.

## Correction

- Supervisor stores the (st_dev, st_ino) identity from fstat() when it successfully creates runtime.lock.
- _release_lock() returns without unlinking if no owned FD/identity exists.
- It unlinks only when the current path still refers to the same device/inode as the FD originally acquired.
- The FD is closed and ownership metadata cleared regardless of whether the path still matches.

## Tests

- An observer Supervisor cannot unlink the owner's lock.
- If the lock path is replaced after acquisition, the old owner does not unlink the replacement.
- Existing wire reconnect, wire protocol and journal tests remain green.

Command:
python3 -m pytest -q tests/test_supervisor_compat.py tests/wire/test_reconnect.py tests/wire/test_wire.py tests/test_journal.py

Result: **10 passed in 2.31s**.  
git diff --check: passed.

## Additional lifecycle/persistence audit findings

- Journal reducers support session/job events but no producers for those event kinds were found; only runtime_stop is appended, and replay ignores it.
- status.json restores only state and session IDs; in-memory Mainspace/Handle/Job/MemService/ResMgr/metrics/WireHost state is not reconstructed.
- _restore_state catches all errors and silently permits partial restore.
- status.json writes are not atomic/fsynced; checkpoint uses fixed .tmp + replace without fsync/schema version.
- O_EXCL PID lock has no stale-lock recovery after crash. Superseded 2026-12-09: the runtime lock is now a kernel `flock` that the kernel releases when the process ends, so recovery after a crash or power cut needs no manual delete. See `records/W7_10_D6_19_POWER_CUT_RECOVERY_2026-12-09.md`.
- start can leak the lock if an exception occurs after acquisition.
- stop persists STOPPED before WireHost.stop; connection handler threads are not individually joined; timeout_ms is not enforced.
- Illegal transition return values are not consistently checked.

## Safety boundary

Only static inspection and tmp_path filesystem operations were used. No WireHost, CLI start/stop, VM, kernel, namespace, mount, Landlock, device, GPU, display or audio operation was run.
