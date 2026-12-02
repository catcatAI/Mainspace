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
    GATE_FS, OPEN, READ, WRITE, CLOSE, STAT, FSTAT, SEEK, LISTDIR,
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
    def __init__(self, mainspace: Mainspace, job_id: str = "guest", sandbox_root: str | None = None) -> None:
        self.ms = mainspace
        self.job_id = job_id
        self.sandbox_root = sandbox_root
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
        # Map sandbox root prefix to relative path
        if self.sandbox_root and path.startswith(self.sandbox_root):
            path = path[len(self.sandbox_root):]
            if not path.startswith("/"):
                path = "/" + path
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

    def handle_getdents(self, pid: int, args: list[int]) -> tuple[bool, int, int]:
        fd = args[0]
        buf_ptr = args[1]
        count = args[2]
        if pid not in self.fd_map or fd not in self.fd_map[pid]:
            return (True, 0, 0)
        # Track getdents state per fd
        if not hasattr(self, "_gd_state"):
            self._gd_state = {}
        key = (pid, fd)
        if self._gd_state.get(key, False):
            return (False, 0, 0)  # end of directory
        self._gd_state[key] = True
        handle = self.fd_map[pid][fd]
        gc = GateCall(gate_id=GATE_FS, method=LISTDIR, args=[handle, 0, 0, 0])
        gr = self.ms.gate(gc, job_id=self.job_id)
        if not gr.ok:
            return (False, 0, 5)  # EIO
        import json, struct
        entries = json.loads(gr.payload.decode())
        # Build struct dirent64 entries
        buf = bytearray()
        for e in entries:
            name = e["name"].encode() + b"\x00"
            # pad name to 8-byte alignment after d_name
            # struct dirent64: d_ino(8) d_off(8) d_reclen(2) d_type(1) d_name(variable)
            reclen = 19 + len(name)  # 8+8+2+1 = 19
            # align to 8
            while reclen % 8 != 0:
                reclen += 1
            entry_buf = bytearray(reclen)
            struct.pack_into("Q", entry_buf, 0, 1)  # d_ino
            struct.pack_into("q", entry_buf, 8, 0)   # d_off
            struct.pack_into("H", entry_buf, 16, reclen)  # d_reclen
            entry_buf[18] = 4 if e.get("is_dir") else 8  # d_type: DT_DIR=4, DT_REG=8
            entry_buf[19:19 + len(name)] = name
            buf.extend(entry_buf)
            if len(buf) >= count:
                break
        if len(buf) > count:
            buf = buf[:count]
        written = write_tracee_bytes(pid, buf_ptr, bytes(buf))
        return (False, written, 0)

    def is_synthetic(self, pid: int, fd: int) -> bool:
        return pid in self.fd_map and fd in self.fd_map[pid]

    def handle_fstat(self, pid: int, args: list[int]) -> tuple[bool, int, int]:
        fd = args[0]
        buf_ptr = args[1]
        if pid not in self.fd_map or fd not in self.fd_map[pid]:
            return (True, 0, 0)
        handle = self.fd_map[pid][fd]
        gc = GateCall(gate_id=GATE_FS, method=FSTAT, args=[handle, 0, 0, 0])
        gr = self.ms.gate(gc, job_id=self.job_id)
        if not gr.ok:
            return (False, 0, 5)  # EIO
        import json, struct
        info = json.loads(gr.payload.decode())
        size = info.get("size", 0)
        mode = info.get("mode", 0o100644)
        # Build struct stat (x86_64, 144 bytes)
        # struct stat fields:
        st = bytearray(144)
        # st_dev (offset 0, 8 bytes)
        struct.pack_into("Q", st, 0, 0)  # st_dev
        # st_ino (offset 8, 8)
        struct.pack_into("Q", st, 8, 0)  # st_ino
        # st_nlink (offset 16, 8)
        struct.pack_into("Q", st, 16, 1)  # st_nlink
        # st_mode (offset 24, 4)
        struct.pack_into("I", st, 24, mode)
        # st_uid (offset 28, 4)
        struct.pack_into("I", st, 28, os.getuid())
        # st_gid (offset 32, 4)
        struct.pack_into("I", st, 32, os.getgid())
        # __pad0 (offset 36, 4)
        # st_rdev (offset 40, 8)
        struct.pack_into("Q", st, 40, 0)
        # st_size (offset 48, 8)
        struct.pack_into("q", st, 48, size)
        # st_blksize (offset 56, 8)
        struct.pack_into("q", st, 56, 4096)
        # st_blocks (offset 64, 8)
        struct.pack_into("q", st, 64, (size + 511) // 512)
        # st_atime (offset 72, 8)
        import time
        now = int(time.time())
        struct.pack_into("q", st, 72, now)
        # st_atime_nsec (offset 80, 8)
        struct.pack_into("q", st, 80, 0)
        # st_mtime (offset 88, 8)
        struct.pack_into("q", st, 88, now)
        # st_mtime_nsec (offset 96, 8)
        struct.pack_into("q", st, 96, 0)
        # st_ctime (offset 104, 8)
        struct.pack_into("q", st, 104, now)
        # st_ctime_nsec (offset 112, 8)
        struct.pack_into("q", st, 112, 0)
        # __unused (offset 120, 24)
        written = write_tracee_bytes(pid, buf_ptr, bytes(st))
        return (False, 0, 0)

    def handle_lseek(self, pid: int, args: list[int]) -> tuple[bool, int, int]:
        fd = args[0]
        offset = args[1]
        whence = args[2]
        if pid not in self.fd_map or fd not in self.fd_map[pid]:
            return (True, 0, 0)
        handle = self.fd_map[pid][fd]
        gc = GateCall(gate_id=GATE_FS, method=SEEK, args=[handle, offset, whence, 0])
        gr = self.ms.gate(gc, job_id=self.job_id)
        if not gr.ok:
            return (False, -1, 22)  # EINVAL
        return (False, gr.aux, 0)
