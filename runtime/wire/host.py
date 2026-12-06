"""Wire host：監聽 Unix socket，把 GateCall 分發到 Mainspace。"""

from __future__ import annotations

import math
import os
import socket
import stat
import threading
import time

from runtime.contract.gate import GateCall, GateResult
from runtime.wire.framing import recv_frame, send_frame, unframe_gate_call, frame_gate_result


class WireHost:
    def __init__(self, mainspace, socket_path: str, job_id: str = "guest", *,
                 identity_policy=None, max_connections: int = 32,
                 frame_timeout_s: float = 15.0) -> None:
        if (not isinstance(max_connections, int) or isinstance(max_connections, bool)
                or not 1 <= max_connections <= 128):
            raise ValueError("max_connections must be an integer in [1, 128]")
        if isinstance(frame_timeout_s, bool):
            raise ValueError("frame_timeout_s must be finite and in (0, 300]")
        try:
            frame_timeout_s = float(frame_timeout_s)
        except (TypeError, ValueError):
            raise ValueError("frame_timeout_s must be finite and in (0, 300]") from None
        if not math.isfinite(frame_timeout_s) or not 0 < frame_timeout_s <= 300:
            raise ValueError("frame_timeout_s must be finite and in (0, 300]")
        self.mainspace = mainspace
        self.socket_path = socket_path
        self.job_id = job_id
        self.identity_policy = identity_policy
        self.identity_cleanup_failures = 0
        self.max_connections = max_connections
        self.frame_timeout_s = frame_timeout_s
        self.rejected_connections = 0
        self._sock = None
        self._thread = None
        self._stop = threading.Event()
        self._socket_identity: tuple[int, int] | None = None
        # 活動連線與 worker 均由 stop 關閉並在 deadline 內 join。
        self._conns: set[socket.socket] = set()
        self._workers: set[threading.Thread] = set()
        self._connection_identities: dict[object, object] = {}
        self._conns_lock = threading.Lock()

    @staticmethod
    def _validate_socket_parent(parent_path: str) -> os.stat_result:
        """Require a real, current-user-owned directory not writable by others."""
        parent_stat = os.lstat(parent_path)
        if not stat.S_ISDIR(parent_stat.st_mode):
            raise PermissionError("WireHost socket parent must be a real directory, not a symlink")
        if parent_stat.st_uid != os.geteuid():
            raise PermissionError("WireHost socket parent must be owned by the runtime UID")
        if stat.S_IMODE(parent_stat.st_mode) & 0o022:
            raise PermissionError("WireHost socket parent must not be group/world writable")
        return parent_stat

    def start(self) -> None:
        if self._sock is not None:
            raise RuntimeError("WireHost is already started")
        if self.identity_policy is None:
            raise RuntimeError("WireHost.start requires a trusted peer identity policy")
        parent_path = os.path.dirname(os.path.abspath(self.socket_path))
        self._validate_socket_parent(parent_path)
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
            os.chmod(self.socket_path, 0o600, follow_symlinks=False)
            path_stat = os.lstat(self.socket_path)
            if (not stat.S_ISSOCK(path_stat.st_mode)
                    or path_stat.st_uid != os.geteuid()
                    or stat.S_IMODE(path_stat.st_mode) != 0o600
                    or (path_stat.st_dev, path_stat.st_ino) != self._socket_identity):
                raise PermissionError("WireHost socket owner/mode verification failed")
            sock.listen(self.max_connections)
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

    def stop(self, *, timeout_s: float = 2.0) -> bool:
        """Stop ingress and wait for connection workers within one deadline."""
        try:
            timeout_s = float(timeout_s)
        except (TypeError, ValueError):
            return False
        if not math.isfinite(timeout_s) or timeout_s < 0:
            return False
        deadline = time.monotonic() + timeout_s
        self._stop.set()
        sock = self._sock
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
        accept_thread = self._thread
        if accept_thread is not None and accept_thread is not threading.current_thread():
            accept_thread.join(timeout=max(0.0, deadline - time.monotonic()))

        with self._conns_lock:
            conns = list(self._conns)
            workers = list(self._workers)
            identities = list(self._connection_identities.values())
        # Close per-connection Gate admission before sockets are torn down.
        # This prevents a decoded request racing shutdown from entering Gate.
        if self.identity_policy is not None:
            for identity in identities:
                try:
                    if not self.identity_policy.begin_drain(identity):
                        self.identity_cleanup_failures += 1
                except Exception:  # noqa: BLE001 - fail closed by closing the connection regardless
                    self.identity_cleanup_failures += 1
        for conn in conns:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                conn.close()
            except OSError:
                pass
        for worker in workers:
            if worker is threading.current_thread():
                continue
            worker.join(timeout=max(0.0, deadline - time.monotonic()))

        accept_stopped = accept_thread is None or not accept_thread.is_alive()
        with self._conns_lock:
            workers_stopped = all(not worker.is_alive() for worker in self._workers)
            if accept_stopped:
                self._sock = None
                self._thread = None
        self._unlink_owned_socket_path()
        return accept_stopped and workers_stopped and self.identity_cleanup_failures == 0

    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            if self._stop.is_set():
                try:
                    conn.close()
                except OSError:
                    pass
                break
            worker = threading.Thread(target=self._handle_conn, args=(conn,), daemon=True)
            with self._conns_lock:
                if self._stop.is_set():
                    try:
                        conn.close()
                    except OSError:
                        pass
                    break
                if len(self._workers) >= self.max_connections:
                    self.rejected_connections += 1
                    try:
                        conn.close()
                    except OSError:
                        pass
                    continue
                self._conns.add(conn)
                self._workers.add(worker)
                try:
                    worker.start()
                except Exception:
                    self._workers.discard(worker)
                    self._conns.discard(conn)
                    try:
                        conn.close()
                    except OSError:
                        pass
                    raise

    def _handle_conn(self, conn) -> None:
        with self._conns_lock:
            self._conns.add(conn)
        identity = None
        try:
            if self.identity_policy is not None:
                # Authentication precedes all Gate dispatch. No GateCall field
                # (including persona_tag) participates in this decision.
                try:
                    identity = self.identity_policy.bind(conn)
                except PermissionError:
                    return
                with self._conns_lock:
                    self._connection_identities[conn] = identity
                    stopping = self._stop.is_set()
                if stopping:
                    if not self.identity_policy.begin_drain(identity):
                        self.identity_cleanup_failures += 1
                    return
                connection_job_id = identity.job_id
            else:
                # In-memory contract tests / trusted embedded use only.
                connection_job_id = self.job_id
            while not self._stop.is_set():
                try:
                    frame = recv_frame(conn, timeout_s=self.frame_timeout_s)
                except (ConnectionError, TimeoutError, socket.timeout):
                    break
                if self._stop.is_set():
                    break
                try:
                    gc = unframe_gate_call(frame)
                except ValueError:
                    break
                gr = self.mainspace.gate(gc, job_id=connection_job_id)
                try:
                    send_frame(conn, frame_gate_result(gr))
                except OSError:
                    break
        finally:
            if identity is not None:
                with self._conns_lock:
                    self._connection_identities.pop(conn, None)
                try:
                    if not self.identity_policy.release(identity):
                        self.identity_cleanup_failures += 1
                except Exception:  # noqa: BLE001 - cleanup failure is observable, never reported as success
                    self.identity_cleanup_failures += 1
            with self._conns_lock:
                self._conns.discard(conn)
                self._workers.discard(threading.current_thread())
            try:
                conn.close()
            except OSError:
                pass