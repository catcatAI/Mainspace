# W1.13-B2-A3.2 — Wire Connection Admission and Absolute Frame Deadline

**Date:** 2026-12-06  
**Status:** ACCEPTED — pure/fake connection admission and frame deadline contract  
**Parent:** B2-A3 Wire ingress bounds and identity  
**Next:** B2-A3.3 trusted per-connection identity and socket access policy

## 1. Implementation

- `WireHost` now validates `max_connections` as an integer in `[1, 128]`; default is 32.
- Listener backlog follows the configured cap; `_serve()` rejects and closes an accepted connection before worker creation when active workers already equal the cap.
- Rejected connection attempts are counted in `rejected_connections`.
- `WireHost` validates a finite `frame_timeout_s` in `(0, 300]`; default is 15 seconds.
- `recv_frame(sock, timeout_s=...)` uses one monotonic absolute deadline for both the four-byte prefix and the entire frame body. Each partial read sets the socket timeout to the remaining deadline, preventing a peer from extending a frame indefinitely by sending one byte before each per-read timeout.
- `WireHost` uses the absolute frame deadline for each request, closes timed-out/malformed connections and keeps A1 tracked-worker shutdown behavior.
- Existing 1 MiB payload / 1,048,652-byte body cap remains enforced before body accumulation.

## 2. Acceptance

Five exact new pure/fake tests passed in **0.03s**:

1. partial reads share one decreasing absolute deadline;
2. timeout during body read fails with a deadline error;
3. invalid/non-finite/bool timeout values are rejected;
4. fake listener accepts only the configured active worker count and closes excess connections;
5. invalid max-connection and frame-timeout budgets are rejected.

Combined framing/host/A1 lifecycle/ABI golden regression: **42 passed in 0.36s**. `py_compile` and `git diff --check` passed.

## 3. Scope and limitations

- All tests use pure byte buffers, fake listeners and in-memory connection doubles. No real AF_UNIX listener, filesystem socket path, subprocess, VM/Guest, namespace/mount/Landlock/seccomp, `tests/l5/`, device or hardware test was run.
- The cap bounds active worker count and logical frame payloads; it is not a measured peak-RSS or kernel socket-buffer guarantee.
- Per-connection identity/job/tenant binding, SO_PEERCRED policy, socket file mode/owner and parent-directory permissions remain open under A3.3.
- A single fixed Supervisor `boot` job is still passed to every WireHost connection; A3.3 must remove this shared-identity assumption before the WireHost is treated as a tenant boundary.

No commit/push.
