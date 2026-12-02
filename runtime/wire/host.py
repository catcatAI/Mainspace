"""Wire host：監聽 Unix socket，把 GateCall 分發到 Mainspace。"""

from __future__ import annotations

import os
import socket
import threading

from runtime.contract.gate import GateCall, GateResult
from runtime.wire.framing import recv_frame, send_frame, unframe_gate_call, frame_gate_result


class WireHost:
    def __init__(self, mainspace, socket_path: str, job_id: str = "guest") -> None:
        self.mainspace = mainspace
        self.socket_path = socket_path
        self.job_id = job_id
        self._sock = None
        self._thread = None
        self._stop = threading.Event()

    def start(self) -> None:
        try:
            os.unlink(self.socket_path)
        except FileNotFoundError:
            pass
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.bind(self.socket_path)
        self._sock.listen(8)
        self._sock.settimeout(0.5)
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        if self._thread is not None:
            self._thread.join(timeout=2)
        try:
            os.unlink(self.socket_path)
        except FileNotFoundError:
            pass

    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._handle_conn, args=(conn,), daemon=True).start()

    def _handle_conn(self, conn) -> None:
        try:
            while not self._stop.is_set():
                try:
                    frame = recv_frame(conn)
                except ConnectionError:
                    break
                gc = unframe_gate_call(frame)
                gr = self.mainspace.gate(gc, job_id=self.job_id)
                send_frame(conn, frame_gate_result(gr))
        finally:
            conn.close()