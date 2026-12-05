# W1.13-B2-A3 — Wire Ingress Bounds and Identity

**Status:** IN PROGRESS — A3.1 frame-size bound and A3.2 connection admission/deadline ACCEPTED; A3.3 peer identity/socket access NEXT  
**Parent:** W1.13-B2 Mainspace/Gate ownership and lifecycle  
**Scope:** Wire framing, connection admission, worker/byte budgets, Unix socket access and connection identity.  
**Safety:** daily host only pure/fake tests; real socket/process tests require a separate explicit disposable-VM approval.

## 1. Existing baseline

- B2-A1 added tracked connection workers and bounded `WireHost.stop()` joining; shutdown is now truthful about workers that outlive the deadline.
- The listener still starts an unbounded daemon worker per accepted connection.
- `recv_frame()` trusts the 32-bit frame length prefix and has no configured maximum.
- No per-connection read/idle deadline or aggregate buffered-byte budget is established.
- Supervisor currently binds every WireHost connection to the same `boot` job; no authenticated per-connection principal/job binding exists.
- Socket mode/owner and parent runtime-root permissions are not explicitly fixed by the WireHost contract; no peer-credential policy is enforced.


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

## 3. Daily-host test scope

- Pure framing parser tests with in-memory byte buffers: oversized prefix rejected before body read, exact max accepted, max+1 rejected, truncated/slow partial frame timeout contract.
- Fake listener/connection tests for active worker cap, admission rejection, bounded queue and deterministic cleanup.
- Fake peer-credential adapter tests proving identity derives from trusted host metadata, not GateCall payload/persona tag.
- A1 worker join tests remain regression gates.
- No real Unix socket bind/connect, path chmod/chown, filesystem permission race, subprocess, `tmp_path`, `tests/l5/`, namespace/mount/Landlock/seccomp or hardware tests on the daily host.

## 4. Separate disposable-VM gate

If the implementation needs real AF_UNIX permission, peer credential or cross-process behavior evidence, prepare an exact small node matrix and request a new explicit user approval. Use one-shot RAM-only QEMU/KVM, no network, no host shares, no writable host mounts and no hardware passthrough. Prior B0/B1/A1 approvals do not authorize A3 tests.

## 5. Acceptance

- Frame size is bounded before body accumulation.
- Active connection/worker/queue/byte budgets are explicit and enforced.
- Overload and timeout behavior is deterministic and fail-closed.
- Per-connection identity is supervisor-derived and bound to a job/tenant context; no shared-boot privilege leak.
- Socket mode/owner/parent path constraints are explicit and tested at the appropriate layer.
- A1/A2 compatibility and ABI golden tests remain green.
- Report pure/fake and any separately authorized VM results separately; do not claim kernel or hardware isolation.

No commit/push.
