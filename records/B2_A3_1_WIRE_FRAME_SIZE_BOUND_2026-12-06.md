# W1.13-B2-A3.1 — Wire Frame and Payload Size Bound

**Date:** 2026-12-06  
**Status:** ACCEPTED — pure framing contract  
**Parent:** B2-A3 Wire ingress bounds and identity  
**Next:** B2-A3.2 active connection/worker admission and trusted per-connection identity

## 1. Implementation

- Added `MAX_FRAME_PAYLOAD_BYTES = 1 MiB`, aligned with the default FsService per-request read/write byte limit.
- Added `MAX_FRAME_BODY_BYTES = max(GateCall fixed bytes, GateResult fixed bytes) + 4-byte payload length + 1 MiB` (1,048,652 bytes with the frozen ABI).
- `frame_gate_call()` and `frame_gate_result()` reject payloads larger than 1 MiB before constructing the outgoing frame.
- `unframe_gate_call()` and `unframe_gate_result()` reject an oversized body prefix before parsing the frame.
- `recv_frame()` checks the untrusted 32-bit prefix immediately after reading the four-byte prefix and rejects oversized frames before reading/allocating the body.
- `send_frame()` validates minimum frame size, maximum prefix and exact prefix/body length before sending.
- Existing GateCall/GateResult fixed layouts, field values, Gate IDs, Method IDs, rights and MsError ABI remain unchanged.

## 2. Acceptance

Pure/fake regression selection:

- exact maximum 1 MiB payload accepted for GateCall and GateResult;
- payload maximum + 1 rejected by both frame builders;
- oversized prefix rejected by `recv_frame()` after exactly one `recv()` call (the four-byte prefix); no body read occurs;
- oversized prefix rejected by both unframe functions before body parsing;
- `send_frame()` rejects oversized and prefix/body-mismatched frames before any send;
- existing frame round-trip/truncation/trailing-byte/payload-length and Gate ABI golden contracts;
- A1 fake WireHost worker stop and Supervisor lifecycle regression.

**Result: 36 passed in 0.35s.** `py_compile` and `git diff --check` passed.

## 3. Scope and limitations

- This is a Python framing/parser memory bound, not a network DoS proof or kernel socket-buffer bound.
- No real socket, subprocess, filesystem, VM/Guest, namespace/mount/Landlock/seccomp, `tests/l5/`, device or hardware test was run.
- Active connection/worker caps, aggregate buffered-byte budget, per-connection deadlines/backpressure, peer credential binding, socket mode/owner and shared `boot` job identity remain open under B2-A3.2+.

No commit/push.
