# W1.13-B2-A3.3 — Peer Identity and Socket Access

**Date:** 2026-12-06  
**Status:** ACCEPTED — pure/fake contract plus exact disposable-VM real-socket matrix  
**Parent:** W1.13-B2 Mainspace/Gate ownership and lifecycle  
**VM authorization:** one exact eight-node RAM-only QEMU/KVM batch, explicitly approved by the user

## 1. Implementation

- Added `runtime/wire/identity.py` with immutable `PeerCredentials` and `ConnectionIdentity`, `PeerIdentityError`, and `SameUidPeerIdentityPolicy`.
- Reads Linux kernel-supplied `SO_PEERCRED` PID/UID/GID; unavailable, malformed or invalid credentials fail closed. Only the configured effective UID (default current runtime UID) is admitted.
- Every admitted connection gets a fresh UUID-backed Mainspace job. Tenant/persona derive from trusted UID as `local-uid:<uid>`; client-supplied GateCall `persona_tag` is not identity.
- Connection close destroys its job. Host shutdown begins drain on tracked connection jobs before socket shutdown; cleanup failure makes `WireHost.stop()` report false.
- `WireHost.start()` requires explicit identity policy; validates immediate parent via `lstat` (real directory, current effective UID owner, no group/world write), binds without replacing existing path, chmods socket to `0600`, then verifies socket type, owner, mode and device/inode identity.
- Supervisor installs `SameUidPeerIdentityPolicy`; WireHost no longer shares the boot job among clients.

## 2. Pure/fake acceptance

Exact command:

```bash
pytest -q tests/wire/test_identity_policy.py tests/wire/test_host_path_ownership.py tests/wire/test_host_memory.py tests/wire/test_frame_contract.py tests/test_supervisor_lifecycle_contract.py
```

**Result: 51 passed in 0.37s.** Selected implementation and test modules passed `py_compile`; `git diff --check` passed.

## 3. Exact disposable-VM matrix

Only these eight node IDs were executed in the successful Guest:

1. `tests/integration/test_wire_peer_identity_socket.py::test_real_unix_peer_is_bound_to_kernel_uid_scoped_connection_job`
2. `tests/wire/test_wire.py::test_wire_roundtrip`
3. `tests/wire/test_reconnect.py::test_guest_reconnect_loop`
4. `tests/wire/test_reconnect.py::test_guest_reconnect_after_host_restart`
5. `tests/wire/test_host_socket_lifecycle.py::test_wire_host_refuses_existing_socket_without_mutating_it`
6. `tests/wire/test_host_socket_lifecycle.py::test_wire_host_refuses_existing_regular_file_without_mutating_it`
7. `tests/wire/test_host_socket_lifecycle.py::test_wire_host_stop_removes_its_owned_socket_path`
8. `tests/wire/test_host_socket_lifecycle.py::test_wire_host_stop_preserves_replacement_path`

**Final result: 8 passed, 1 warning in 3.38s.** Guest marker `MAINSPACE_B2_A3_3_GUEST_EXIT=0`; QEMU exit 0; Guest powered off; no QEMU process remained.

### Test-fixture compatibility correction

The first fully initialized Guest run reported 7 passed and 1 failed. The failure was `test_guest_reconnect_after_host_restart`: its old fixture used `sup.stop(mode="force")`, while the already accepted B2-A1 lifecycle contract intentionally classifies force-stop as `STOPPED_UNCLEAN` and refuses a new generation after an unclean stop. The test ignored that refusal and attempted to reconnect to a socket that correctly was not recreated.

The fixture was corrected to use `sup.stop(mode="drain", timeout_ms=5000)` and assert `stop_result["clean"] is True` before testing that the old client sees disconnect and a new clean Supervisor generation recreates the socket. The same eight node IDs were then rerun; all eight passed. This changes no runtime implementation or test selection and aligns the test precondition with the accepted A1 shutdown contract.

### Preparation and failed-attempt disclosure

- Preparation boot 1: Guest reached `/init`, but Python's dynamic loader target was missing; `python3: not found`; zero tests collected. The initramfs was corrected by including resolved shared-library symlink targets.
- Attempt 2: Guest Python initialized and all eight selected tests ran; 7 passed and the reconnect-after-host-restart fixture failed for the `force`-stop/A1 contract mismatch described above. This was a real failed test attempt, not a preparation failure, and is excluded from the final successful result.
- Final attempt 3: corrected fixture used clean drain; exact same eight node IDs returned 8 passed. All attempts are retained separately in evidence.

## 4. Containment

The successful run used a one-shot RAM-only QEMU/KVM Guest, 2 vCPUs, 2048 MiB RAM, no network, no disk/block media, no host shares/mounts, no writable host path exposed to Guest and no physical-device passthrough. Display/monitor were disabled; serial console only. QEMU sandbox denied obsolete interfaces and privilege elevation. Guest `/dev` used devtmpfs; `/proc` and `/sys` were read-only; `/tmp` and `/dev/shm` were bounded tmpfs. CPU, memory, process, file and wall-time limits are recorded in the VM profile.

The daily host ran no real socket/filesystem tests. No namespace/unshare, mount mediation, Landlock, seccomp integration, `tests/l5/`, device node/ioctl, firmware, driver, DMA, VFIO/PCIe, GPU, physical storage or hardware test was run.

## 5. Acceptance boundary

A3.3 is accepted for the tested Linux same-effective-UID AF_UNIX peer credential, per-connection Mainspace job binding, disconnect cleanup, socket mode/owner and inode-safe lifecycle cases. It is not multi-user authorization, remote transport authentication, OS process isolation, kernel sandboxing or general race-free path traversal. Parent validation covers only the immediate parent, not an `openat2`-style full path walk.

A3.1/A3.2/A3.3 acceptance does not establish measured peak RSS or kernel socket-buffer bounds. No claim of hardware or L5 isolation is made.

## 6. Evidence

- VM profile: `records/evidence/B2_A3_3_VM_PROFILE_2026-12-06.txt`
- Source hashes: `records/evidence/B2_A3_3_SOURCE_HASHES_2026-12-06.txt`
- Successful console: `records/evidence/B2_A3_3_VM_CONSOLE_2026-12-06.txt`
- Preparation console: `records/evidence/B2_A3_3_VM_CONSOLE_PREP1_2026-12-06.txt`
- Failed attempt 2 console: `records/evidence/B2_A3_3_VM_CONSOLE_ATTEMPT2_2026-12-06.txt`
- Evidence hash ledger: `records/evidence/B2_A3_3_EVIDENCE_HASHES_2026-12-06.txt`

No commit/push.
