# W1.13-B0 — Disposable VM Execution and Acceptance

**Status: ACCEPTED**  
**Date:** 2026-12-05  
**Acceptance standard:** W1_13_B0_DISPOSABLE_VM_ACCEPTANCE_STANDARD_2026-12-05.md  
**Scope:** B0 compatibility exit gate only; no B1–B7 extraction performed.

## 1. Decision

The required B0 real Unix-socket, WireGuest reconnect, and runtime lock ownership tests passed in one fresh disposable QEMU/KVM VM run:

- **15 passed in 3.59s**
- Guest test exit: **0**
- QEMU process exit: **0**
- Guest reached explicit poweroff; no QEMU process remained afterward.

B0 is ACCEPTED against the invariant set in the acceptance standard. This acceptance does not establish atomic pathname deletion, stale-lock recovery, durable cross-process fencing, crash consistency, L5 isolation, or hardware safety.

## 2. Per-file result

| Test file | Collected tests | Passed | Failed |
|---|---:|---:|---:|
| tests/test_entrypoint_import_contract.py | 2 | 2 | 0 |
| tests/test_supervisor_compat.py | 4 | 4 | 0 |
| tests/test_supervisor_lock_process.py | 2 | 2 | 0 |
| tests/wire/test_host_socket_lifecycle.py | 4 | 4 | 0 |
| tests/wire/test_reconnect.py | 2 | 2 | 0 |
| tests/wire/test_wire.py | 1 | 1 | 0 |
| **Total** | **15** | **15** | **0** |

The per-file collection counts were cross-checked against the test-function declarations; the guest pytest run collected and passed 15 tests in aggregate.

## 3. Acceptance criteria and evidence

| Criterion | Evidence | Result |
|---|---|---|
| B0-N1: refuse pre-existing socket and regular-file paths | test_host_socket_lifecycle.py | PASS |
| B0-N2: remove owned socket; preserve replaced pathname | test_host_socket_lifecycle.py | PASS |
| B0-N3/N4: repeated reconnect and host restart | test_reconnect.py | PASS |
| Wire Gate payload round-trip | test_wire.py | PASS |
| B0-N5: exclusive lock acquisition across processes | test_supervisor_lock_process.py | PASS |
| B0-N6: non-owner and replacement identity cannot release another path | test_supervisor_compat.py | PASS |
| Stale-looking lock path fails closed and remains intact | test_supervisor_lock_process.py | PASS |
| Legacy OS Supervisor / Graph Supervisor entrypoint compatibility | test_entrypoint_import_contract.py and test_supervisor_compat.py | PASS |

The tests exercise actual Linux AF_UNIX sockets, real temporary filesystem paths inside the guest RAM filesystem, and a separate OS process for lock competition. These are not mocked socket or in-memory-only tests.

## 4. VM containment profile

**VM ID:** mainspace-b0-vm-20261205-r6  
**Hypervisor:** QEMU 8.2.2, KVM acceleration  
**Guest kernel:** Linux 6.14.0-37-generic (booted as a guest kernel; the host kernel was not modified)  
**CPU:** generic qemu64 model with SVM disabled; 2 vCPUs  
**RAM:** 2048 MiB  
**Machine:** QEMU PC machine, with no user-added default devices  
**Display:** none; serial console only  
**Network:** none (-net none; no NIC, bridge, tap or user networking)  
**Storage:** no guest disk or block device attached; initramfs and test filesystem were RAM-resident  
**Host sharing:** no shared folders, 9p, virtiofs, host filesystem mounts or writable host path exposed to the guest  
**Passthrough:** no USB, PCI, VFIO, GPU, NVMe, SATA or physical-device passthrough  
**QEMU sandbox:** enabled with obsolete interfaces denied and privilege elevation denied.

The QEMU PC machine still emulates chipset/ACPI and legacy controller functions (the guest boot log shows ACPI power button, PIIX3/ATA controller functions, PS/2 and RTC). These are virtual chipset components, not passed-through physical devices. No disk media, network adapter or physical device was attached.

Guest initramfs was embedded as the VM's initial RAM filesystem. Guest source files were copied into that image; the guest had no writable host share. Guest /proc and /sys were mounted read-only; /tmp was a 256 MiB tmpfs and /dev/shm a 64 MiB tmpfs.

Resource limits:

- Host QEMU process: core dumps disabled; file size 64 MiB; 256 open files; 180 CPU seconds; 3 GiB virtual address-space limit; 180-second wall timeout.
- Guest test environment: core dumps disabled; file size 32 MiB; 64 processes; 128 open files; 150 CPU seconds; 1 GiB virtual address-space limit.
- Guest test temporary storage: /tmp 256 MiB; /dev/shm 64 MiB.

The exact QEMU command and kernel/initramfs hashes are preserved in the VM profile at records/evidence/W1_13_B0_VM_PROFILE_2026-12-05.txt.

## 5. Exact test command

~~~bash
python3 -m pytest -q -p no:cacheprovider --disable-warnings \
  tests/test_entrypoint_import_contract.py \
  tests/test_supervisor_compat.py \
  tests/test_supervisor_lock_process.py \
  tests/wire/test_host_socket_lifecycle.py \
  tests/wire/test_reconnect.py \
  tests/wire/test_wire.py
~~~

## 6. Execution attempts and cleanup

Four earlier VM boot attempts were used to correct the RAM-only initramfs test runner. They powered off before test execution due to, respectively: a missing ELF loader path, a missing libz SONAME path, a missing Pygments package, and a missing pytest py compatibility module. They are environment-preparation failures, not test results, and are not counted in the 15-test acceptance run.

The successful fifth VM boot ran the complete test command and powered off. The QEMU process exited successfully. The orchestration layer reported a 5.14-second QEMU process lifetime; the guest console records boot and poweroff markers. Exact host wall-clock start/end timestamps were not separately captured. A post-run process check found no remaining qemu-system-x86_64 process. No guest process can survive the terminated guest. The raw guest console and profile evidence were copied into records/evidence; temporary VM build directories and initramfs images were removed after preserving those evidence files.

Evidence:

- Console log: records/evidence/W1_13_B0_VM_CONSOLE_2026-12-05.log
  - SHA-256: 42eec9b4f5416a48a80c478198338ed94f800295a6a3a7529e2c614c1f936451
- VM profile: records/evidence/W1_13_B0_VM_PROFILE_2026-12-05.txt
  - SHA-256: ba109a038d33b382e3b242b925693156fb9abee6522a9388989c26d2bfcf6ac5
- Guest initramfs SHA-256: 1efcf467d03d185cd6efa9f959de90f62d8908c612fec87308a60dd5b62b7534
- Guest kernel image SHA-256: 39cc3d97d415d99523754af0203f3951fa3bfdace5f3387926ccf2a7fd4fc8f0

## 7. Residual limitations

1. Both WireHost socket cleanup and Supervisor runtime-lock cleanup perform an identity check followed by a separate unlink. The check/unlink sequence is not atomic; a narrow TOCTOU race remains. The tests prove deterministic identity mismatch preservation, not race freedom.
2. Runtime lock creation uses O_CREAT plus O_EXCL, but stale lock recovery is not implemented. A pre-existing lock deliberately blocks acquisition.
   Superseded 2026-12-09: the lock is now a kernel `flock` that dies with the process, so a crash or power cut no longer blocks the next start and needs no manual file removal. See `records/W7_10_D6_19_POWER_CUT_RECOVERY_2026-12-09.md`.
3. This does not prove crash durability, durable leases, storage-side fencing, WAL/fsync, or W1.11-G2. Those remain W2.16.
4. The guest ran a Linux kernel under QEMU/KVM for isolation. No Mainspace L5, namespace/unshare, Landlock, seccomp integration, Mainspace KVM API, device ioctl, firmware, driver, DMA, PCIe, GPU, physical storage or hardware bring-up tests were selected or run.
5. The guest's read-only Supervisor self-check only observed the guest's virtual /proc and /sys. It says nothing about physical host hardware availability or isolation effectiveness.

## 8. Follow-up

W1.13-B0 is ACCEPTED. The next batch is W1.13-B1: Graph-native module boundary audit and compatibility extraction, starting with the B1 importer/public-symbol/serialized-format/lease-GC inventory. B1 must retain the legacy OS Supervisor entrypoint and the separate GraphApplicationSupervisor path. No B1 extraction is included in this record.

No commit or push was performed.
