# W1.13-B0 — Disposable VM Acceptance Standard

**Status:** ACCEPTED — 15 tests passed in one disposable QEMU/KVM VM run  
**Date:** 2026-12-05  
**Execution evidence:** `records/W1_13_B0_DISPOSABLE_VM_EXECUTION_2026-12-05.md`  
**Authority:** User explicitly approved a one-shot isolated VM for the B0 real Unix-socket and filesystem-lock ownership exit tests.

## 1. Acceptance purpose

B0 preserves the existing public entrypoints while proving the specific runtime behaviors that static analysis and mocked tests cannot establish:

1. A real WireHost can own, serve, stop, and restart a Unix-domain socket endpoint while preserving pre-existing and deterministically replaced pathnames under the tested identity checks (not a race-free unlink guarantee).
2. A WireGuest can disconnect/reconnect repeatedly and recover after the host is restarted at the same endpoint.
3. Runtime lock creation is exclusive across separate processes; only the recorded owner may release its lock pathname, and a pre-existing lock is not silently stolen.

This is a bounded compatibility/lifecycle acceptance. It is not a general kernel-isolation, security-boundary, crash-consistency, or hardware acceptance.

## 2. Normative acceptance basis

The following sources define the expected behavior; a test is not accepted merely because it exits zero:

| ID | Normative source | Required invariant |
|---|---|---|
| B0-N1 | runtime/wire/host.py — WireHost.start() | An existing socket or non-socket path is never replaced or unlinked by a new host. |
| B0-N2 | runtime/wire/host.py — _socket_identity / _unlink_owned_socket_path() | Stop removes the endpoint only when its current lstat type and (st_dev, st_ino) match the identity recorded after bind. A replacement path is preserved. |
| B0-N3 | runtime/wire/guest.py — connect(), close(), reconnect() | Disconnect is observable; bounded reconnect succeeds when the endpoint becomes available again. |
| B0-N4 | tests/wire/test_reconnect.py and Gate wire contract | Repeated reconnect and host restart preserve usable Gate-call behavior; a stopped host does not silently answer a stale connection. |
| B0-N5 | runtime/supervisor.py — _acquire_lock() | O_CREAT plus O_EXCL admits at most one creator for a given lock pathname; a pre-existing lock causes acquisition failure. |
| B0-N6 | runtime/supervisor.py — _release_lock() | A Supervisor without an owned FD/identity cannot remove the lock; release checks non-following path identity before unlink. |
| B0-N7 | runtime/storage.py | Runtime state and lock paths stay beneath the supplied disposable root; no system path is an intended target. |
| B0-N8 | plans/MAINSPACE_MODULE_BOUNDARY_SPLIT_PLAN.md, B0 row | Public entrypoints remain stable; no package extraction or import-path movement until B0 exit acceptance. |

> **Superseded 2026-12-09 for B0-N5 only:** `runtime/supervisor.py` no longer creates the runtime lock with `O_CREAT | O_EXCL`. It now holds the lock with a kernel file lock (`flock`, `msvcrt` fallback), because a file that exists after a power cut blocked every restart. Each mode still admits one live owner. The other invariants in this table are unchanged. See `records/W7_10_D6_19_POWER_CUT_RECOVERY_2026-12-09.md`.

The implementation currently performs identity-check and unlink as separate operations. This is **not atomic** and does not prove freedom from a narrow TOCTOU race. Passing B0 tests must not be described as an atomic unlink guarantee.

## 3. Required test set and pass criteria

### 3.1 Real WireHost pathname ownership

Run tests/wire/test_host_socket_lifecycle.py:

- Existing live Unix-socket pathname: start() must fail with FileExistsError; the original socket's type, device and inode remain unchanged.
- Existing regular-file pathname: start() must fail; file contents remain byte-for-byte unchanged.
- Owned endpoint: start() creates a socket; stop() removes that same owned pathname.
- Replaced endpoint: after the original pathname is replaced by a different regular file, stop() must preserve the replacement and its contents.

Pass means every assertion holds. A failure, timeout, unexpected unlink, or leaked test process keeps B0 OPEN.

### 3.2 Real WireGuest reconnect lifecycle

Run tests/wire/test_reconnect.py and tests/wire/test_wire.py:

- Twenty disconnect/reconnect cycles must each complete a real Gate FS create/open/close round trip.
- After host shutdown, a call over the old connection must fail observably.
- Restarting the host against the same disposable runtime root must allow the guest to reconnect and complete a new Gate FS round trip.
- The standalone WireHost round trip must transfer the expected payload and close cleanly.

Pass means the full test set exits successfully, no stale socket path blocks the documented restart, and all guest/host threads and sockets terminate within their bounded joins/timeouts.

### 3.3 Runtime lock ownership

Run tests/test_supervisor_compat.py and tests/test_supervisor_lock_process.py:

- A non-owner Supervisor cannot release another instance's lock.
- Replacing the owner's lock pathname with a different inode must not cause the replacement to be unlinked.
- The lock file must not grant group/other permissions; its recorded PID must match the creating process.
- A second OS process attempting acquisition while the first owner holds the path must report BUSY.
- After the owner releases, a successor process must acquire and release successfully.
- A pre-existing lock path, including a stale-looking owner token, must fail closed and remain untouched; B0 does not authorize stale-lock reclamation.

Pass means all assertions hold and no child process remains alive.

### 3.4 Entrypoint compatibility

Run the two import-contract tests in tests/test_supervisor_compat.py to ensure the legacy OS Supervisor and Graph Application Supervisor remain separate and importable. Existing static import inventory remains part of the evidence.

## 4. Disposable VM containment profile

The intended one-shot target profile is:

- QEMU/KVM, using a generic virtual CPU model (qemu64), maximum 2 vCPUs and 2048 MiB guest RAM.
- RAM-only initramfs; no persistent guest disk is attached.
- No network interface, bridge, tap, user-mode networking, or guest Internet.
- No shared folders, 9p/virtiofs, host block device, USB, PCI, VFIO, GPU, NVMe, SATA, or other physical-device passthrough.
- Serial console only; no guest desktop or display device.
- Guest test roots and temporary files exist only in guest RAM and disappear when the VM exits.
- Bounded test runtime (180 seconds), bounded guest process/file limits, and no L5/kernel/hardware test selection.
- QEMU receives the guest kernel/initramfs inputs and CPU/RAM/serial resources. The PC machine includes its normal emulated chipset functions; no physical device is passed through and no disk, network adapter or additional peripheral is attached. The guest does not receive the repository as a writable host share; the source snapshot is embedded in the initramfs.

If this exact profile cannot be established or verified, do not launch the guest tests; record the blocker and keep B0 OPEN.

## 5. Explicitly prohibited scope

Do not run tests/l5/, namespace/unshare, mount mediation, Landlock, seccomp integration, KVM guest APIs from Mainspace, VFIO, device-node/ioctl, firmware/driver, DMA, PCIe, physical-disk, GPU, or hardware bring-up tests. Do not mount or expose host filesystems inside the guest. Do not connect the VM to a network.

Supervisor.start() invokes the existing read-only mechanism self-check. Within this VM that check may observe only the guest's virtual /proc and /sys; it is not evidence about the physical host or actual device availability.

## 6. B0 exit decision

B0 may be marked ACCEPTED only if:

1. The exact containment profile is recorded and verified before launch.
2. All required tests in §3 pass in the same disposable VM run.
3. The test log records command, kernel/QEMU version, resource limits, exit status, duration, and cleanup.
4. No prohibited test or physical-device access/passthrough path was accessed; QEMU/KVM CPU virtualization was used only within the explicitly approved VM profile.
5. The final repository diff is reviewed; git diff --check passes.
6. The B0 record, module split plan, dependency map, master plan and project status all point to this standard and the exact evidence.

Any failure or missing evidence leaves B0 OPEN and blocks B1–B7 extraction. Even a full B0 PASS does not close W1.11-G2/W2.16 durable cross-process fencing, stale-lock recovery, crash durability, or the TOCTOU limitation above.

## 7. Evidence template

Record these fields in the execution record:

- VM identifier and one-shot lifecycle (created / booted / powered off / temporary artifacts removed)
- QEMU version and guest kernel version
- vCPU / RAM / devices / network / storage / passthrough profile
- Exact test command and selected files
- Per-file pass/fail counts and total exit status
- Start/end timestamps when captured; otherwise orchestration elapsed time plus guest boot/poweroff markers, with any timestamp gap disclosed
- Guest console log location and SHA-256
- Host-side QEMU exit status
- Confirmed absence of surviving QEMU/test child processes
- Limitations, skipped tests, and any deviations
