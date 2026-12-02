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
        # 活動連線：stop 時必須一併關閉，否則 stop 返回後仍可能回應一次
        # （daemon 連線執行緒不在 stop 的等待範圍內）。
        self._conns: set[socket.socket] = set()
        self._conns_lock = threading.Lock()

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
        # 關閉仍開著的連線，讓 stop 之後的呼叫立即失敗（不譭默服務）
        with self._conns_lock:
            conns = list(self._conns)
            self._conns.clear()
        for conn in conns:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                conn.close()
            except OSError:
                pass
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
        with self._conns_lock:
            self._conns.add(conn)
        try:
            while not self._stop.is_set():
                try:
                    frame = recv_frame(conn)
                except ConnectionError:
                    break
                if self._stop.is_set():
                    break
                gc = unframe_gate_call(frame)
                gr = self.mainspace.gate(gc, job_id=self.job_id)
                try:
                    send_frame(conn, frame_gate_result(gr))
                except OSError:
                    break
        finally:
            with self._conns_lock:
                self._conns.discard(conn)
            try:
                conn.close()
            except OSError:
                pass