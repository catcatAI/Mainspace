# W1.13-B2-A3 — Wire Ingress Bounds and Identity

**Status:** ACCEPTED — A3.1 frame bound, A3.2 connection/worker/deadline bound, and A3.3 peer identity/socket access all passed their scoped acceptance gates
**Parent:** W1.13-B2 Mainspace/Gate ownership and lifecycle  
**Scope:** Wire framing, connection admission, worker/byte budgets, Unix socket access and connection identity.  
**Safety:** daily host only pure/fake tests; real socket/process tests were executed only in the separately approved disposable VM documented in the A3.3 acceptance record.


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-GOV-001；R-AI-001（條件式：AI ingress identity）**。
- **階段對應：** A3 wire ingress：只在 AI/chat ingress adapter 使用 identity propagation 觀察；ContextVar 不是權限 authority。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

## 1. Existing baseline

- B2-A1 added tracked connection workers and bounded `WireHost.stop()` joining; shutdown is now truthful about workers that outlive the deadline.
- A3.1/A3.2 now bound frame payload/body, active workers and absolute frame-read duration.
- A3.3 replaces the Supervisor's shared `boot` Gate identity with a kernel-credential-derived per-connection job.
- Socket startup now requires an explicit peer identity policy, a real current-UID-owned parent directory that is not group/world writable, and post-bind socket owner/mode verification at `0600`.


## 2.1 A3.1 frame-size bound — ACCEPTED

`runtime/wire/framing.py` now enforces a 1 MiB payload cap and 1,048,652-byte maximum frame body. Builders, parsers, `recv_frame()` and `send_frame()` validate the cap; the untrusted prefix is rejected before body read. Exact pure/fake regression: 36 passed in 0.35s. Evidence: `records/B2_A3_1_WIRE_FRAME_SIZE_BOUND_2026-12-06.md`. This does not bound connection count, socket buffers, aggregate host memory or slow-client lifetime.

## 2.2 A3.2 connection admission and absolute frame deadline — ACCEPTED

`WireHost` defaults to 32 active connection workers (configurable 1–128), rejects excess connections before spawning workers, and uses a 15-second absolute per-frame read deadline (configurable 0–300 seconds exclusive lower bound). The deadline covers both prefix and body across partial reads. Five exact pure/fake tests passed; combined framing/host/A1/ABI regression 42 passed in 0.36s. Evidence: `records/B2_A3_2_WIRE_CONNECTION_ADMISSION_2026-12-06.md`. This is a logical admission/frame bound, not a measured peak-RSS or kernel socket-buffer cap.

## 2. Required design

### A. Frame and byte bounds

- Define a frozen maximum frame/body size and reject an oversized prefix before reading/allocating the body.
- Define maximum payload size, per-connection in-flight bytes and total host buffered bytes.
- Preserve the frozen GateCall/GateResult binary layout; bounds are policy, not ABI changes.
- Handle short reads, slowloris-style partial frames and EOF deterministically.

### B. Connection admission and worker budget

- Add explicit maximum active connections/workers.
- Reject or backpressure new connections before unbounded thread creation.
- Define per-connection request serialization/in-flight limits and idle/read/write deadlines.
- Preserve A1 shared shutdown deadline and worker tracking; no worker may enter Gate after Mainspace admission closes.

### C. Identity and socket boundary

- Replace implicit shared `boot` identity with an explicit connection principal/job binding policy.
- On Unix sockets, evaluate peer credentials (e.g. UID/GID/PID) as input to a trusted supervisor policy; do not treat a client-supplied Gate field as identity.
- Define socket file mode/owner and restrictive parent-directory requirements; refuse unsafe existing path states.
- Keep unauthenticated remote/non-loopback transport disabled until a separate authenticated transport contract exists.


## 2.3 A3.3 peer identity and socket access — ACCEPTED

- Added `runtime/wire/identity.py`: `SameUidPeerIdentityPolicy` obtains Linux `SO_PEERCRED` (PID/UID/GID), fails closed if unavailable/malformed, and admits only the configured effective UID (default current runtime UID).
- Each accepted connection receives a fresh UUID-backed Mainspace job. `tenant_id` and `persona_id` are derived from the kernel UID (`local-uid:<uid>`); GateCall `persona_tag` is not identity. Disconnect revokes the connection job.
- Shutdown begins drain on every tracked connection job before closing its socket, preventing an in-flight decoded request from entering Gate after the connection's admission barrier. Cleanup failures make `WireHost.stop()` report false.
- `WireHost.start()` requires an explicit identity policy; validates the immediate parent with `lstat` (real directory, current effective UID owner, no group/world write); sets socket mode `0600`; then verifies socket type, owner, mode and device/inode identity. Existing path is never replaced.
- `Supervisor` now installs `SameUidPeerIdentityPolicy`; no client-supplied identity or shared `boot` job is used for WireHost Gate calls.
- Pure/fake test command: `pytest -q tests/wire/test_identity_policy.py tests/wire/test_host_path_ownership.py tests/wire/test_host_memory.py tests/wire/test_frame_contract.py tests/test_supervisor_lifecycle_contract.py` — **51 passed in 0.37s**. `py_compile` and `git diff --check` passed.
- The exact eight-node real AF_UNIX/SO_PEERCRED/socket lifecycle matrix ran only in the separately authorized RAM-only disposable QEMU/KVM Guest: **8 passed, 1 warning in 3.38s**; Guest exit 0; QEMU exit 0. Exact node IDs and execution details: records/B2_A3_3_PEER_IDENTITY_AND_SOCKET_ACCESS_2026-12-06.md.
- Scope limitation: same-effective-UID local peer policy only; it is not multi-user authorization, remote transport authentication, OS process isolation, or kernel sandboxing. Parent check covers the immediate parent directory, not a full openat2-style race-free path walk.

## 3. Daily-host test scope

- Pure framing parser tests with in-memory byte buffers: oversized prefix rejected before body read, exact max accepted, max+1 rejected, truncated/slow partial frame timeout contract.
- Fake listener/connection tests for active worker cap, admission rejection, bounded queue and deterministic cleanup.
- Fake peer-credential adapter tests proving identity derives from trusted host metadata, not GateCall payload/persona tag.
- Mocked socket-path tests for immediate parent ownership/mode, socket `0600`, and inode-safe cleanup.
- A1 worker join tests remain regression gates.
- No real Unix socket bind/connect, path chmod/chown, filesystem permission race, subprocess, `tmp_path`, `tests/l5/`, namespace/mount/Landlock/seccomp or hardware tests on the daily host.

## 4. Separate disposable-VM gate

The exact real-socket matrix was executed in the approved disposable VM:

- `tests/integration/test_wire_peer_identity_socket.py::test_real_unix_peer_is_bound_to_kernel_uid_scoped_connection_job`
- `tests/wire/test_wire.py::test_wire_roundtrip`
- `tests/wire/test_reconnect.py::test_guest_reconnect_loop`
- `tests/wire/test_reconnect.py::test_guest_reconnect_after_host_restart`
- `tests/wire/test_host_socket_lifecycle.py::test_wire_host_refuses_existing_socket_without_mutating_it`
- `tests/wire/test_host_socket_lifecycle.py::test_wire_host_refuses_existing_regular_file_without_mutating_it`
- `tests/wire/test_host_socket_lifecycle.py::test_wire_host_stop_removes_its_owned_socket_path`
- `tests/wire/test_host_socket_lifecycle.py::test_wire_host_stop_preserves_replacement_path`

Execution containment, source hashes, successful console, preparation-only boot and the first failed test attempt are recorded in records/evidence/B2_A3_3_*. This acceptance is scoped to the eight listed nodes and does not authorize other VM, kernel or hardware tests.

## 5. Acceptance

- Frame size is bounded before body accumulation.
- Active connection/worker/queue/byte budgets are explicit and enforced.
- Overload and timeout behavior is deterministic and fail-closed.
- Per-connection identity is supervisor-derived and bound to a job/tenant context; no shared-boot privilege leak.
- Socket mode/owner/parent path constraints are explicit and tested at the appropriate layer.
- A1/A2 compatibility and ABI golden tests remain green.
- Pure/fake and VM results are reported separately; no kernel or hardware isolation claim is made.

No commit/push.

## 6. A3.3 disposable-VM acceptance — 2026-12-06

- Exact eight-node matrix: **8 passed, 1 warning in 3.38s** in a one-shot RAM-only QEMU/KVM Guest; Guest/QEMU exit 0; no residual QEMU process.
- One preparation boot failed before Python/pytest because a dynamic loader target was absent; zero tests collected.
- A second initialized run had 7 passed / 1 failed because the reconnect fixture used force shutdown, which B2-A1 intentionally classifies as unclean and refuses to restart. The fixture was aligned with the clean-drain contract and the same eight nodes were rerun successfully.
- Evidence: records/B2_A3_3_PEER_IDENTITY_AND_SOCKET_ACCESS_2026-12-06.md and records/evidence/B2_A3_3_*.
- Scope remains same-effective-UID AF_UNIX only; not remote auth, multi-user authorization, kernel isolation, race-free full path traversal or hardware safety.
