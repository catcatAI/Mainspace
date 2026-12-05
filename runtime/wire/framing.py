"""線路幀格式（軟體層）。

Frame: [u32 total_len (little-endian)] [fixed struct bytes] [u32 payload_len] [payload bytes]
total_len = len(fixed) + 4 + len(payload)
"""

from __future__ import annotations

import math
import socket
import struct
import time
from typing import Any

from runtime.contract.gate import (
    GATE_CALL_STRUCT, GATE_RESULT_STRUCT,
    GateCall, GateResult, pack_gate_call, unpack_gate_call,
    pack_gate_result, unpack_gate_result,
)


MAX_FRAME_PAYLOAD_BYTES = 1 << 20
MAX_FRAME_BODY_BYTES = max(GATE_CALL_STRUCT.size, GATE_RESULT_STRUCT.size) + 4 + MAX_FRAME_PAYLOAD_BYTES


def _validate_frame_body_size(total: int) -> None:
    if total < 0 or total > MAX_FRAME_BODY_BYTES:
        raise ValueError("frame exceeds maximum body size")


def _send_all(sock, data: bytes) -> None:
    view = memoryview(data)
    while view:
        n = sock.send(view)
        if n == 0:
            raise ConnectionError("socket closed")
        view = view[n:]


def _recv_exact(sock, n: int, *, deadline: float | None = None) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        if deadline is not None and hasattr(sock, "settimeout"):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("frame read deadline exceeded")
            sock.settimeout(remaining)
        try:
            chunk = sock.recv(n - len(buf))
        except socket.timeout:
            raise TimeoutError("frame read deadline exceeded") from None
        if not chunk:
            raise ConnectionError("socket closed")
        buf.extend(chunk)
    return bytes(buf)


def frame_gate_call(gc: GateCall) -> bytes:
    fixed = pack_gate_call(gc)
    payload = gc.payload or b""
    if len(payload) > MAX_FRAME_PAYLOAD_BYTES:
        raise ValueError("payload exceeds maximum frame payload")
    total = len(fixed) + 4 + len(payload)
    _validate_frame_body_size(total)
    return struct.pack("<I", total) + fixed + struct.pack("<I", len(payload)) + payload


def unframe_gate_call(data: bytes) -> GateCall:
    # data is the full frame including length prefix
    if len(data) < 4:
        raise ValueError("frame too short")
    (total,) = struct.unpack("<I", data[:4])
    _validate_frame_body_size(total)
    if len(data) < 4 + total:
        raise ValueError("incomplete frame")
    if len(data) != 4 + total:
        raise ValueError("frame length mismatch")
    fixed_size = len(pack_gate_call(GateCall()))
    if total < fixed_size + 4:
        raise ValueError("frame body too short")
    off = 4
    fixed = data[off:off + fixed_size]
    off += fixed_size
    (plen,) = struct.unpack("<I", data[off:off + 4])
    off += 4
    if plen != total - fixed_size - 4:
        raise ValueError("payload length mismatch")
    payload = data[off:off + plen]
    gc = unpack_gate_call(fixed)
    gc.payload = payload
    return gc


def frame_gate_result(gr: GateResult) -> bytes:
    fixed = pack_gate_result(gr)
    payload = gr.payload or b""
    if len(payload) > MAX_FRAME_PAYLOAD_BYTES:
        raise ValueError("payload exceeds maximum frame payload")
    total = len(fixed) + 4 + len(payload)
    _validate_frame_body_size(total)
    return struct.pack("<I", total) + fixed + struct.pack("<I", len(payload)) + payload


def unframe_gate_result(data: bytes) -> GateResult:
    if len(data) < 4:
        raise ValueError("frame too short")
    (total,) = struct.unpack("<I", data[:4])
    _validate_frame_body_size(total)
    if len(data) < 4 + total:
        raise ValueError("incomplete frame")
    if len(data) != 4 + total:
        raise ValueError("frame length mismatch")
    fixed_size = len(pack_gate_result(GateResult()))
    if total < fixed_size + 4:
        raise ValueError("frame body too short")
    off = 4
    fixed = data[off:off + fixed_size]
    off += fixed_size
    (plen,) = struct.unpack("<I", data[off:off + 4])
    off += 4
    if plen != total - fixed_size - 4:
        raise ValueError("payload length mismatch")
    payload = data[off:off + plen]
    gr = unpack_gate_result(fixed)
    gr.payload = payload
    return gr


def send_frame(sock, frame: bytes) -> None:
    # Validate before writing so callers cannot bypass the framing cap.
    if len(frame) < 4:
        raise ValueError("frame too short")
    (total,) = struct.unpack("<I", frame[:4])
    _validate_frame_body_size(total)
    if len(frame) != 4 + total:
        raise ValueError("frame length mismatch")
    _send_all(sock, frame)


def recv_frame(sock, *, timeout_s: float | None = None) -> bytes:
    deadline = None
    if timeout_s is not None:
        if isinstance(timeout_s, bool):
            raise ValueError("timeout_s must be finite and positive")
        try:
            timeout_s = float(timeout_s)
        except (TypeError, ValueError):
            raise ValueError("timeout_s must be finite and positive") from None
        if not math.isfinite(timeout_s) or timeout_s <= 0:
            raise ValueError("timeout_s must be finite and positive")
        deadline = time.monotonic() + timeout_s
    # Reject an attacker-controlled length prefix before allocating/reading its body.
    (total,) = struct.unpack("<I", _recv_exact(sock, 4, deadline=deadline))
    _validate_frame_body_size(total)
    rest = _recv_exact(sock, total, deadline=deadline)
    return struct.pack("<I", total) + rest
