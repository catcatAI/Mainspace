"""Wire host：監聽 Unix socket，把 GateCall 分發到 Mainspace。"""

from __future__ import annotations

import os
import socket
import stat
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
        self._socket_identity: tuple[int, int] | None = None
        # 活動連線：stop 時必須一併關閉，否則 stop 返回後仍可能回應一次
        # （daemon 連線執行緒不在 stop 的等待範圍內）。
        self._conns: set[socket.socket] = set()
        self._conns_lock = threading.Lock()

    def start(self) -> None:
        if self._sock is not None:
            raise RuntimeError("WireHost is already started")
        # Never unlink an existing path: it may belong to another live host or
        # be a stale endpoint requiring an explicit owner-controlled cleanup.
        try:
            os.lstat(self.socket_path)
        except FileNotFoundError:
            pass
        else:
            raise FileExistsError(f"refusing to replace existing socket path: {self.socket_path}")

        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.bind(self.socket_path)
            path_stat = os.lstat(self.socket_path)
            if not stat.S_ISSOCK(path_stat.st_mode):
                raise RuntimeError("bound WireHost path is not a socket")
            self._socket_identity = (path_stat.st_dev, path_stat.st_ino)
            sock.listen(8)
            sock.settimeout(0.5)
        except Exception:
            sock.close()
            self._unlink_owned_socket_path()
            raise
        self._sock = sock
        self._stop.clear()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _unlink_owned_socket_path(self) -> bool:
        identity = self._socket_identity
        if identity is None:
            return False
        try:
            path_stat = os.lstat(self.socket_path)
        except FileNotFoundError:
            self._socket_identity = None
            return False
        except OSError:
            return False
        if (not stat.S_ISSOCK(path_stat.st_mode)
                or (path_stat.st_dev, path_stat.st_ino) != identity):
            self._socket_identity = None
            return False
        try:
            os.unlink(self.socket_path)
        except OSError:
            return False
        self._socket_identity = None
        return True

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
        self._unlink_owned_socket_path()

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