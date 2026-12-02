"""L5 syscall→gate 轉譯器（軟體層）。

把 tracee 的 openat/read/write/close 轉成 mainspace GateCall，並維護 fd↔handle 對映。
"""

from __future__ import annotations

import ctypes
import ctypes.util
import os
from typing import Any

from runtime.contract.gate import GateCall
from runtime.mainspace import Mainspace
from runtime.services.fs import (
    GATE_FS, OPEN, READ, WRITE, CLOSE, STAT,
    F_READ, F_WRITE, F_CREATE, F_TRUNC,
)
from runtime.contract.errors import MsError, code_of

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


# Synthetic fd base (avoid clashing with real fds 0/1/2 and low numbers)
FD_BASE = 10000


class Translator:
    def __init__(self, mainspace: Mainspace, job_id: str = "guest") -> None:
        self.ms = mainspace
        self.job_id = job_id
        self.fd_map: dict[int, dict[int, int]] = {}  # pid -> {synthetic_fd: handle}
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
    )

    def _should_passthrough(self, path: str) -> bool:
        if not path.startswith("/"):
            return True  # relative paths: let real syscall handle (simplified)
        return any(path == p or path.startswith(p + "/") for p in self.PASSTHROUGH_PREFIXES)

    def handle_openat(self, pid: int, args: list[int]) -> tuple[bool, int, int]:
        """Returns (allow_real, synthetic_or_real_fd, errno). If allow_real False, kernel uses our return value."""
        dirfd = args[0]
        path_ptr = args[1]
        flags = args[2]
        path = read_tracee_str(pid, path_ptr)
        if path is None:
            return (True, 0, 0)
        if self._should_passthrough(path):
            return (True, 0, 0)
        # map flags
        rights = 0
        if flags & 0x3 == 0:  # O_RDONLY
            rights = F_READ
        elif flags & 0x3 == 1:  # O_WRONLY
            rights = F_WRITE
        else:  # O_RDWR
            rights = F_READ | F_WRITE
        if flags & 0x40:  # O_CREAT
            rights |= F_CREATE
        if flags & 0x200:  # O_TRUNC
            rights |= F_TRUNC
        rights = rights or (F_READ | F_WRITE)
        gc = GateCall(gate_id=GATE_FS, method=OPEN, args=[rights, 0, 0, 0],
                      payload=path.encode())
        gr = self.ms.gate(gc, job_id=self.job_id)
        if not gr.ok:
            # deny: return -ENOENT-ish (use EACCES=13)
            return (False, 0, 13)
        handle = gr.handle_out
        fd = self._alloc_fd(pid)
        self.fd_map[pid][fd] = handle
        return (False, fd, 0)

    def handle_read(self, pid: int, args: list[int]) -> tuple[bool, int, int]:
        fd = args[0]
        buf_ptr = args[1]
        count = args[2]
        if pid not in self.fd_map or fd not in self.fd_map[pid]:
            return (True, 0, 0)  # not our fd, let real syscall happen
        handle = self.fd_map[pid][fd]
        gc = GateCall(gate_id=GATE_FS, method=READ, args=[handle, 0, count, 0])
        gr = self.ms.gate(gc, job_id=self.job_id)
        if not gr.ok:
            return (False, 0, 5)  # EIO
        data = gr.payload or b""
        written = write_tracee_bytes(pid, buf_ptr, data)
        return (False, written, 0)

    def handle_write(self, pid: int, args: list[int]) -> tuple[bool, int, int]:
        fd = args[0]
        buf_ptr = args[1]
        count = args[2]
        if pid not in self.fd_map or fd not in self.fd_map[pid]:
            return (True, 0, 0)
        handle = self.fd_map[pid][fd]
        data = read_tracee_bytes(pid, buf_ptr, count)
        if data is None:
            data = b""
        gc = GateCall(gate_id=GATE_FS, method=WRITE, args=[handle, 0, 0, 0], payload=data)
        gr = self.ms.gate(gc, job_id=self.job_id)
        if not gr.ok:
            return (False, 0, 5)
        return (False, gr.aux, 0)

    def handle_close(self, pid: int, args: list[int]) -> tuple[bool, int, int]:
        fd = args[0]
        if pid not in self.fd_map or fd not in self.fd_map[pid]:
            return (True, 0, 0)
        handle = self.fd_map[pid][fd]
        gc = GateCall(gate_id=GATE_FS, method=CLOSE, args=[handle, 0, 0, 0])
        self.ms.gate(gc, job_id=self.job_id)
        del self.fd_map[pid][fd]
        return (False, 0, 0)

    def is_synthetic(self, pid: int, fd: int) -> bool:
        return pid in self.fd_map and fd in self.fd_map[pid]
