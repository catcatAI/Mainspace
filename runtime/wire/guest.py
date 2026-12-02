"""Wire guest：透過 Unix socket 把 GateCall 送到主空間。"""

from __future__ import annotations

import socket

from runtime.contract.gate import GateCall, GateResult
from runtime.wire.framing import frame_gate_call, frame_gate_result, recv_frame, send_frame, unframe_gate_result


class WireGuest:
    def __init__(self, socket_path: str) -> None:
        self.socket_path = socket_path
        self.sock = None

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(self.socket_path)

    def close(self) -> None:
        if self.sock is not None:
            try:
                self.sock.close()
            finally:
                self.sock = None

    def call(self, gc: GateCall) -> GateResult:
        if self.sock is None:
            raise RuntimeError("not connected")
        send_frame(self.sock, frame_gate_call(gc))
        frame = recv_frame(self.sock)
        return unframe_gate_result(frame)