"""L5 syscall→gate 轉譯器（軟體層）。

把 tracee 的 open/openat 轉成路徑控制 + fd 注入（SECCOMP_ADDFD）；
其餘 syscall（read/write/close/fstat/lseek/getdents/mmap 等）交由核心處理真實 fd。

維護 sandbox_root 內的路徑收斂（passthrough 系統路徑直接放行）。
"""

from __future__ import annotations

import ctypes
import ctypes.util
import os
from pathlib import Path
from typing import Any

from runtime.contract.gate import GateCall
from runtime.mainspace import Mainspace
from runtime.services.fs import (
    GATE_FS, OPEN, READ, WRITE, CLOSE, STAT, FSTAT, SEEK, LISTDIR,
    F_READ, F_WRITE, F_CREATE, F_TRUNC,
)
from runtime.contract.errors import MsError, code_of
from runtime.l5.policy import classify_path, classify_exec, PathDecision

libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)


class iovec(ctypes.Structure):
    _fields_ = [("iov_base", ctypes.c_void_p), ("iov_len", ctypes.c_size_t)]


def read_tracee_bytes(pid: int, addr: int, n: int) -> bytes | None:
    if addr == 0 or n <= 0:
        return None
    buf = (ctypes.c_char * n)()
    local = iovec(ctypes.cast(buf, ctypes.c_void_p).value, n)
    remote = iovec(addr, n)
    arr_l = (iovec * 1)(local)
    arr_r = (iovec * 1)(remote)
    r = libc.process_vm_readv(pid, arr_l, 1, arr_r, 1, 0)
    if r < 0:
        return None
    return bytes(buf[:r])


def read_tracee_str(pid: int, addr: int, max_len: int = 4096) -> str | None:
    data = read_tracee_bytes(pid, addr, max_len)
    if data is None:
        return None
    idx = data.find(b"\x00")
    if idx >= 0:
        data = data[:idx]
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def write_tracee_bytes(pid: int, addr: int, data: bytes) -> int:
    if addr == 0 or not data:
        return 0
    buf = (ctypes.c_char * len(data))(*data)
    local = iovec(ctypes.cast(buf, ctypes.c_void_p).value, len(data))
    remote = iovec(addr, len(data))
    arr_l = (iovec * 1)(local)
    arr_r = (iovec * 1)(remote)
    r = libc.process_vm_writev(pid, arr_l, 1, arr_r, 1, 0)
    if r < 0:
        return 0
    return r


FD_BASE = 10000


class SeccompNotifAddfd(ctypes.Structure):
    _fields_ = [("id", ctypes.c_uint64), ("flags", ctypes.c_uint32),
                ("srcfd", ctypes.c_uint32), ("newfd", ctypes.c_uint32),
                ("newfd_flags", ctypes.c_uint32)]


SECCOMP_ADDFD_FLAG_SEND = 1 << 1
SECCOMP_IOCTL_NOTIF_ADDFD = (1 << 30) | (24 << 16) | (ord("!") << 8) | 3


class Translator:
    def __init__(self, mainspace: Mainspace, job_id: str = "guest", sandbox_root: str | None = None,
                 landlock=None) -> None:
        self.ms = mainspace
        self.job_id = job_id
        self.sandbox_root = sandbox_root
        self.landlock = landlock  # None/False disabled; True default; dict custom
        self.listener_fd = -1
        self.fd_map: dict[int, dict[int, int]] = {}
        self.next_fd: dict[int, int] = {}
        self.mainspace_job_created = False
        if job_id not in self.ms.handle_tables:
            self.ms.create_job(job_id)
            self.mainspace_job_created = True

    def _alloc_fd(self, pid: int) -> int:
        if pid not in self.next_fd:
            self.next_fd[pid] = FD_BASE
        fd = self.next_fd[pid]
        self.next_fd[pid] += 1
        if pid not in self.fd_map:
            self.fd_map[pid] = {}
        return fd

    PASSTHROUGH_PREFIXES = (
        "/lib", "/lib64", "/usr/lib", "/usr/bin", "/bin", "/sbin", "/usr/sbin",
        "/etc/ld.so", "/proc", "/dev", "/sys", "/usr/share", "/etc/alternatives",
        "/tmp", "/home", "/root", "/opt", "/var", "/run", "/etc",
    )

    def _should_passthrough(self, path: str) -> bool:
        # 相對路徑：L5 不知 tracee 的 cwd，交由核心以真實 cwd 解析（passthrough）。
        # confinement 依賴 child 初始 chdir(sandbox_root)；chdir 逃逸不在此版處理。
        if not path.startswith("/"):
            return True
        return classify_path(path, self.sandbox_root).decision == PathDecision.PASSTHROUGH

    def _remap_safe(self, path: str) -> str | None:
        # 相對路徑不 remap（passthrough，由 _should_passthrough 先攔截）。
        if not path.startswith("/"):
            return None
        v = classify_path(path, self.sandbox_root)
        if v.decision == PathDecision.DENY:
            return None
        if v.decision == PathDecision.PASSTHROUGH:
            # passthrough: not remapped; caller handles real syscall
            return None if path.startswith("/") else None
        return v.resolved

    def _resolve_dirfd(self, pid: int, dirfd: int) -> str | None:
        """以 /proc/<pid>/fd 解析 dirfd 的真實路徑（同使用者可讀）。

        無法解析（非路徑 fd、權限、race）時回 None，呼叫端交回核心。
        """
        try:
            target = os.readlink(f"/proc/{pid}/fd/{dirfd}")
        except OSError:
            return None
        if target.endswith(" (deleted)"):
            target = target[: -len(" (deleted)")]
        if not target.startswith("/"):
            return None
        return target

    def _dirfd_allowed(self, base: str) -> bool:
        """dirfd 指向的目錄是否在允許區域（sandbox 內或系統前綴）。

        dirfd 在允許區域→核心以真實 dirfd 解析相對路徑，語意不變且不會逃逸；
        否則拒絕（fail-closed），避免以 `openat(dirfd, "x")` 繞過路徑策略。
        """
        if not self.sandbox_root:
            return True
        root = os.path.normpath(self.sandbox_root)
        b = os.path.normpath(base)
        if b == root or b.startswith(root + os.sep):
            return True
        return classify_path(b, self.sandbox_root).decision == PathDecision.PASSTHROUGH

    def _resolve_at(self, pid: int, dirfd: int, path: str) -> str | None:
        """把 dirfd-相對路徑解析為絕對路徑；無法解析回 None。"""
        if path.startswith("/") or dirfd in (-100, 4294967196):
            return path
        base = self._resolve_dirfd(pid, dirfd)
        if base is None:
            return None
        return os.path.normpath(os.path.join(base, path))

    def _inject_fd(self, notif_id, srcfd) -> int:
        if self.listener_fd is None or self.listener_fd < 0 or notif_id is None:
            return -1
        addfd = SeccompNotifAddfd()
        addfd.id = notif_id
        addfd.flags = SECCOMP_ADDFD_FLAG_SEND
        addfd.srcfd = srcfd
        addfd.newfd = 0
        addfd.newfd_flags = 0
        try:
            r = libc.ioctl(self.listener_fd, SECCOMP_IOCTL_NOTIF_ADDFD, ctypes.byref(addfd))
        except Exception:
            r = -1
        if r < 0:
            return -1
        return r

    def handle_open(self, pid: int, args: list[int], notif_id=None) -> tuple[bool, int, int, bool]:
        path_ptr = args[0]
        flags = args[1]
        path = read_tracee_str(pid, path_ptr)
        if path is None:
            return (True, 0, 0, False)
        if self._should_passthrough(path):
            return (True, 0, 0, False)
        remapped = self._remap_safe(path)
        if remapped is None:
            return (False, 0, 13, False)
        if flags & 0x40:  # O_CREAT
            parent = os.path.dirname(remapped)
            try:
                os.makedirs(parent, exist_ok=True)
            except OSError:
                return (False, 0, 13, False)
        try:
            srcfd = os.open(remapped, flags)
        except FileNotFoundError:
            return (False, 0, 2, False)
        except PermissionError:
            return (False, 0, 13, False)
        except IsADirectoryError:
            return (False, 0, 21, False)
        except NotADirectoryError:
            return (False, 0, 20, False)
        except OSError as e:
            return (False, 0, getattr(e, "errno", None) or 5, False)
        newfd = self._inject_fd(notif_id, srcfd)
        os.close(srcfd)
        if newfd < 0:
            return (False, 0, 5, False)
        return (False, newfd, 0, True)

    def handle_openat(self, pid: int, args: list[int], notif_id=None) -> tuple[bool, int, int, bool]:
        dirfd = args[0]
        path_ptr = args[1]
        flags = args[2]
        path = read_tracee_str(pid, path_ptr)
        if path is None:
            return (True, 0, 0, False)
        if dirfd not in (-100, 4294967196) and not path.startswith("/"):
            # dirfd-相對：只能透過 /proc/<pid>/fd 得知基準目錄。
            # 基準在允許區域 → 交回核心（真實 dirfd，不會逃逸）；
            # 基準在外 → 拒絕，避免以 dirfd 繞過路徑策略；
            # 無法解析 → 交回核心（已知寬鬆點）。
            base = self._resolve_dirfd(pid, dirfd)
            if base is None:
                return (True, 0, 0, False)
            if not self._dirfd_allowed(base):
                return (False, 0, 13, False)
            return (True, 0, 0, False)
        if self._should_passthrough(path):
            return (True, 0, 0, False)
        remapped = self._remap_safe(path)
        if remapped is None:
            return (False, 0, 13, False)
        if flags & 0x40:
            parent = os.path.dirname(remapped)
            try:
                os.makedirs(parent, exist_ok=True)
            except OSError:
                return (False, 0, 13, False)
        try:
            srcfd = os.open(remapped, flags)
        except FileNotFoundError:
            return (False, 0, 2, False)
        except PermissionError:
            return (False, 0, 13, False)
        except IsADirectoryError:
            return (False, 0, 21, False)
        except NotADirectoryError:
            return (False, 0, 20, False)
        except OSError as e:
            return (False, 0, getattr(e, "errno", None) or 5, False)
        newfd = self._inject_fd(notif_id, srcfd)
        os.close(srcfd)
        if newfd < 0:
            return (False, 0, 5, False)
        return (False, newfd, 0, True)

    def handle_newfstatat(self, pid: int, args: list[int]) -> tuple[bool, int, int, bool]:
        dirfd = args[0]
        path_ptr = args[1]
        buf_ptr = args[2]
        path = read_tracee_str(pid, path_ptr)
        if path is None:
            return (True, 0, 0, False)
        if dirfd not in (-100, 4294967196) and not path.startswith("/"):
            base = self._resolve_dirfd(pid, dirfd)
            if base is None:
                return (True, 0, 0, False)
            if not self._dirfd_allowed(base):
                return (False, 0, 13, False)
            return (True, 0, 0, False)
        if self._should_passthrough(path):
            return (True, 0, 0, False)
        remapped = self._remap_safe(path)
        if remapped is None:
            return (False, 0, 13, False)
        try:
            st = os.stat(remapped)
        except FileNotFoundError:
            return (False, 0, 2, False)
        except PermissionError:
            return (False, 0, 13, False)
        except OSError as e:
            return (False, 0, getattr(e, "errno", None) or 5, False)
        self._write_stat_struct(pid, buf_ptr, st)
        return (False, 0, 0, False)

    def _write_stat_struct(self, pid: int, buf_ptr: int, st: os.stat_result) -> None:
        import struct as _struct
        buf = bytearray(144)
        _struct.pack_into("Q", buf, 0, st.st_dev)
        _struct.pack_into("Q", buf, 8, st.st_ino)
        _struct.pack_into("Q", buf, 16, st.st_nlink)
        _struct.pack_into("I", buf, 24, st.st_mode)
        _struct.pack_into("I", buf, 28, st.st_uid)
        _struct.pack_into("I", buf, 32, st.st_gid)
        _struct.pack_into("Q", buf, 40, st.st_rdev)
        _struct.pack_into("q", buf, 48, st.st_size)
        _struct.pack_into("q", buf, 56, getattr(st, "st_blksize", 4096))
        _struct.pack_into("q", buf, 64, getattr(st, "st_blocks", (st.st_size + 511) // 512))
        _struct.pack_into("q", buf, 72, int(st.st_atime))
        _struct.pack_into("q", buf, 80, getattr(st, "st_atime_ns", 0) % (10 ** 9))
        _struct.pack_into("q", buf, 88, int(st.st_mtime))
        _struct.pack_into("q", buf, 96, getattr(st, "st_mtime_ns", 0) % (10 ** 9))
        _struct.pack_into("q", buf, 104, int(st.st_ctime))
        _struct.pack_into("q", buf, 112, getattr(st, "st_ctime_ns", 0) % (10 ** 9))
        write_tracee_bytes(pid, buf_ptr, bytes(buf))

    def handle_execve(self, pid: int, args: list[int], notif_id=None) -> tuple[bool, int, int, bool]:
        """execve 路徑控制：不讓 exec 繞過 open 的 sandbox 邊界。

        允許時以 CONTINUE 交回核心執行（不注入可執行 fd）。
        注意：核心文件指出 execve 上的 CONTINUE 存在 TOCTOU 視窗；
        sandbox 內路徑仍可能被換成別的路徑。此為第一階段已知寬鬆點，
        改以「exec 只放行 passthrough 或已在 sandbox 內的路徑」縮小面。
        """
        path = read_tracee_str(pid, args[0])
        if path is None:
            return (True, 0, 0, False)
        allow, _reason = classify_exec(path, self.sandbox_root)
        if allow:
            return (True, 0, 0, False)
        return (False, 0, 13, False)

    def handle_execveat(self, pid: int, args: list[int], notif_id=None) -> tuple[bool, int, int, bool]:
        """execveat：僅在 AT_FDCWD 且非 AT_EMPTY_PATH 時做路徑控制。

        dirfd 指向目錄或 AT_EMPTY_PATH（執行已開啟的 fd）時，L5 無法低成本
        解析目標路徑，交回核心（已知寬鬆點，記錄於設計文件）。
        """
        dirfd = args[0]
        path = read_tracee_str(pid, args[1])
        if not path:
            # AT_EMPTY_PATH 或以 fd 執行：用 /proc/<pid>/fd 取得 fd 的真實路徑。
            fd_path = (self._resolve_dirfd(pid, dirfd)
                       if dirfd not in (-100, 4294967196) else None)
            if fd_path is None:
                return (True, 0, 0, False)
            allow, _reason = classify_exec(fd_path, self.sandbox_root)
            return (True, 0, 0, False) if allow else (False, 0, 13, False)
        if dirfd not in (-100, 4294967196) and not path.startswith("/"):
            base = self._resolve_dirfd(pid, dirfd)
            if base is None:
                return (True, 0, 0, False)
            if not self._dirfd_allowed(base):
                return (False, 0, 13, False)
            return (True, 0, 0, False)
        allow, _reason = classify_exec(path, self.sandbox_root)
        if allow:
            return (True, 0, 0, False)
        return (False, 0, 13, False)

    def is_synthetic(self, pid: int, fd: int) -> bool:
        return pid in self.fd_map and fd in self.fd_map[pid]

    def handle_read(self, pid, args):
        return (True, 0, 0, False)

    def handle_write(self, pid, args):
        return (True, 0, 0, False)

    def handle_close(self, pid, args):
        return (True, 0, 0, False)

    def handle_fstat(self, pid, args):
        return (True, 0, 0, False)

    def handle_lseek(self, pid, args):
        return (True, 0, 0, False)

    def handle_getdents(self, pid, args):
        return (True, 0, 0, False)