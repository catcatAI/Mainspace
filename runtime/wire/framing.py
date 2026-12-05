"""線路幀格式（軟體層）。

Frame: [u32 total_len (little-endian)] [fixed struct bytes] [u32 payload_len] [payload bytes]
total_len = len(fixed) + 4 + len(payload)
"""

from __future__ import annotations

import socket
import struct
from typing import Any

from runtime.contract.gate import (
    GateCall, GateResult, pack_gate_call, unpack_gate_call,
    pack_gate_result, unpack_gate_result,
)


def _send_all(sock, data: bytes) -> None:
    view = memoryview(data)
    while view:
        n = sock.send(view)
        if n == 0:
            raise ConnectionError("socket closed")
        view = view[n:]


def _recv_exact(sock, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("socket closed")
        buf.extend(chunk)
    return bytes(buf)


def frame_gate_call(gc: GateCall) -> bytes:
    fixed = pack_gate_call(gc)
    payload = gc.payload or b""
    total = len(fixed) + 4 + len(payload)
    return struct.pack("<I", total) + fixed + struct.pack("<I", len(payload)) + payload


def unframe_gate_call(data: bytes) -> GateCall:
    # data is the full frame including length prefix
    if len(data) < 4:
        raise ValueError("frame too short")
    (total,) = struct.unpack("<I", data[:4])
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
    total = len(fixed) + 4 + len(payload)
    return struct.pack("<I", total) + fixed + struct.pack("<I", len(payload)) + payload


def unframe_gate_result(data: bytes) -> GateResult:
    if len(data) < 4:
        raise ValueError("frame too short")
    (total,) = struct.unpack("<I", data[:4])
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
    # frame already includes length prefix
    _send_all(sock, frame)


def recv_frame(sock) -> bytes:
    (total,) = struct.unpack("<I", _recv_exact(sock, 4))
    rest = _recv_exact(sock, total)
    return struct.pack("<I", total) + rest