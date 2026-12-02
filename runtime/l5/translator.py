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

    def _inject_fd(self, notif_id, srcfd, send: bool = True) -> int:
        if self.listener_fd is None or self.listener_fd < 0 or notif_id is None:
            return -1
        addfd = SeccompNotifAddfd()
        addfd.id = notif_id
        addfd.flags = SECCOMP_ADDFD_FLAG_SEND if send else 0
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

    def _realpath_contained(self, remapped: str) -> bool:
        """symlink 逃逸防護：解析 remapped 的 realpath，確認仍在 sandbox 內。

        無 sandbox 時放行（supervisor 依賴 Landlock/系統邊界）。
        """
        if not self.sandbox_root:
            return True
        try:
            root = os.path.realpath(self.sandbox_root)
            real = os.path.realpath(remapped)
        except OSError:
            return False
        return real == root or real.startswith(root + os.sep)

    _WRITABLE_PREFIXES: tuple[str, ...] = ("/tmp", "/dev", "/home", "/root", "/var/tmp", "/run")

    def _is_writable(self, path: str) -> bool:
        """判斷 passthrough 路徑是否在可寫區域。"""
        if self.sandbox_root and (path == self.sandbox_root or path.startswith(self.sandbox_root + "/")):
            return True
        for p in self._WRITABLE_PREFIXES:
            if path == p or path.startswith(p + "/"):
                return True
        return False

    def _resolve_path_for_op(self, path: str):
        """回傳 (decision, real_path)；DENY → None。"""
        if path == "" or not path.startswith("/"):
            return ("passthrough", path)
        v = classify_path(path, self.sandbox_root)
        if v.decision == PathDecision.DENY:
            return ("deny", None)
        if v.decision == PathDecision.PASSTHROUGH:
            return ("passthrough", path)
        # REMAP
        remapped = v.resolved
        if remapped is None:
            return ("deny", None)
        if not self._realpath_contained(remapped):
            return ("deny", None)
        return ("remap", remapped)

    def handle_unlink_family(self, pid, args, nr, notif_id=None):
        # unlink(path) / unlinkat(dirfd, path, flags) / rmdir(path)
        if nr == 263:  # unlinkat
            dirfd = args[0]
            path = read_tracee_str(pid, args[1])
            if dirfd not in (-100, 4294967196) and path and not path.startswith("/"):
                base = self._resolve_dirfd(pid, dirfd)
                if base is None:
                    return (True, 0, 0, False)
                if not self._dirfd_allowed(base):
                    return (False, 0, 13, False)
                return (True, 0, 0, False)
        else:
            path = read_tracee_str(pid, args[0]) if args else None
        if path is None:
            return (True, 0, 0, False)
        if path == "":
            return (True, 0, 0, False)
        if not path.startswith("/"):
            return (True, 0, 0, False)
        decision, real = self._resolve_path_for_op(path)
        if decision == "deny":
            return (False, 0, 13, False)
        if decision == "passthrough":
            if not self._is_writable(path):
                return (False, 0, 13, False)
            return (True, 0, 0, False)
        # remap: supervisor performs
        try:
            if nr == 84:  # rmdir
                os.rmdir(real)
            else:
                os.unlink(real)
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
        return (False, 0, 0, False)

    def handle_rename_family(self, pid, args, nr, notif_id=None):
        # rename(old,new) / renameat(olddirfd, oldpath, newdirfd, newpath) / renameat2
        if nr == 82:  # rename
            old_path = read_tracee_str(pid, args[0])
            new_path = read_tracee_str(pid, args[1])
        elif nr in (264, 316):  # renameat / renameat2
            old_path = read_tracee_str(pid, args[1])
            new_path = read_tracee_str(pid, args[3])
            # dirfd handling: if relative, pass through to kernel
            if args[0] not in (-100, 4294967196) and old_path and not old_path.startswith("/"):
                return (True, 0, 0, False)
            if args[2] not in (-100, 4294967196) and new_path and not new_path.startswith("/"):
                return (True, 0, 0, False)
        else:
            return (True, 0, 0, False)
        if old_path is None or new_path is None:
            return (True, 0, 0, False)
        if old_path == "" or new_path == "":
            return (True, 0, 0, False)
        if not old_path.startswith("/") or not new_path.startswith("/"):
            return (True, 0, 0, False)
        d1, real_old = self._resolve_path_for_op(old_path)
        d2, real_new = self._resolve_path_for_op(new_path)
        if d1 == "deny" or d2 == "deny":
            return (False, 0, 13, False)
        # passthrough: both must be writable, let kernel handle
        if d1 == "passthrough" or d2 == "passthrough":
            if not (self._is_writable(old_path) and self._is_writable(new_path)):
                return (False, 0, 13, False)
            return (True, 0, 0, False)
        # remap: supervisor performs
        try:
            os.rename(real_old, real_new)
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
        return (False, 0, 0, False)

    def handle_mkdir_family(self, pid, args, nr, notif_id=None):
        if nr == 258:  # mkdirat
            dirfd = args[0]
            path = read_tracee_str(pid, args[1])
            if dirfd not in (-100, 4294967196) and path and not path.startswith("/"):
                return (True, 0, 0, False)
        else:
            path = read_tracee_str(pid, args[0]) if args else None
        if path is None or path == "":
            return (True, 0, 0, False)
        if not path.startswith("/"):
            return (True, 0, 0, False)
        decision, real = self._resolve_path_for_op(path)
        if decision == "deny":
            return (False, 0, 13, False)
        if decision == "passthrough":
            if not self._is_writable(path):
                return (False, 0, 13, False)
            return (True, 0, 0, False)
        try:
            mode = args[1] if len(args) > 1 else 0o777
            os.makedirs(real, exist_ok=False) if False else os.mkdir(real, mode & 0o777)
        except FileExistsError:
            return (False, 0, 17, False)
        except FileNotFoundError:
            return (False, 0, 2, False)
        except PermissionError:
            return (False, 0, 13, False)
        except OSError as e:
            return (False, 0, getattr(e, "errno", None) or 5, False)
        return (False, 0, 0, False)

    def handle_chmod_chown_family(self, pid, args, nr, notif_id=None):
        # fd-based variants: kernel handles real fd
        if nr in (91, 93):  # fchmod, fchown
            return (True, 0, 0, False)
        # path-based
        if nr == 90:  # chmod(path, mode)
            path = read_tracee_str(pid, args[0])
            path_arg_idx = 0
        elif nr == 94:  # lchown(path, uid, gid)
            path = read_tracee_str(pid, args[0])
            path_arg_idx = 0
        elif nr == 92:  # chown(path, uid, gid)
            path = read_tracee_str(pid, args[0])
            path_arg_idx = 0
        elif nr in (260, 268, 452):  # fchownat/fchmodat/fchmodat2(dirfd, path, ...)
            dirfd = args[0]
            path = read_tracee_str(pid, args[1])
            if dirfd not in (-100, 4294967196) and path and not path.startswith("/"):
                return (True, 0, 0, False)
            path_arg_idx = 1
        else:
            return (True, 0, 0, False)
        if path is None or path == "":
            return (True, 0, 0, False)
        if not path.startswith("/"):
            return (True, 0, 0, False)
        decision, real = self._resolve_path_for_op(path)
        if decision == "deny":
            return (False, 0, 13, False)
        if decision == "passthrough":
            if not self._is_writable(path):
                return (False, 0, 13, False)
            return (True, 0, 0, False)
        # remap: supervisor performs
        try:
            if nr in (90, 268, 452):  # chmod variants
                mode = args[1] if nr == 90 else args[2]
                os.chmod(real, mode & 0o7777)
            else:  # chown variants
                if nr == 94:  # lchown
                    os.lchown(real, args[1], args[2])
                elif nr in (260,):
                    os.chown(real, args[2], args[3])
                else:
                    os.chown(real, args[1], args[2])
        except FileNotFoundError:
            return (False, 0, 2, False)
        except PermissionError:
            return (False, 0, 13, False)
        except OSError as e:
            return (False, 0, getattr(e, "errno", None) or 5, False)
        return (False, 0, 0, False)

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
        if not self._realpath_contained(remapped):
            return (False, 0, 13, False)
        try:
            srcfd = os.open(remapped, flags | os.O_NOFOLLOW)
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
        if not self._realpath_contained(remapped):
            return (False, 0, 13, False)
        try:
            srcfd = os.open(remapped, flags | os.O_NOFOLLOW)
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

    def _exec_rewrite_path(self, pid: int, path_ptr: int, path: str, notif_id) -> tuple[bool, int, int, bool]:
        """REMAP 路徑的 fd 注入 + 路徑改寫（共用 helper）。
    
        在監督者內開啟 remapped 檔案，以 ADDFD（不 SEND）注入 tracee，
        把 tracee 路徑字串改寫為 /proc/self/fd/<n>，回傳 CONTINUE。
        失敗時 fail-closed。
        """
        v = classify_path(path, self.sandbox_root)
        remapped = v.resolved
        if remapped is None:
            return (False, 0, 13, False)
        if os.path.normpath(remapped) == os.path.normpath(path):
            return (True, 0, 0, False)
        if not self._realpath_contained(remapped):
            return (False, 0, 13, False)
        try:
            srcfd = os.open(remapped, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
        except FileNotFoundError:
            return (False, 0, 2, False)
        except PermissionError:
            return (False, 0, 13, False)
        except IsADirectoryError:
            return (False, 0, 21, False)
        except OSError as e:
            return (False, 0, getattr(e, "errno", None) or 5, False)
        if notif_id is None:
            os.close(srcfd)
            # 無 seccomp notif id：無法注入 fd，退回保守策略（fail-closed）。
            return (False, 0, 13, False)
        newfd = self._inject_fd(notif_id, srcfd, send=False)
        os.close(srcfd)
        if newfd < 0:
            return (False, 0, 5, False)
        new_path = "/proc/self/fd/{}".format(newfd)
        orig_buf = len(path.encode("utf-8")) + 1
        payload = (new_path.encode("utf-8") + b"\x00")
        if len(payload) > orig_buf:
            return (False, 0, 13, False)
        payload = payload + b"\x00" * (orig_buf - len(payload))
        written = write_tracee_bytes(pid, path_ptr, payload)
        if written < len(new_path.encode("utf-8")) + 1:
            return (False, 0, 5, False)
        return (True, 0, 0, False)
    

    def handle_execve(self, pid: int, args: list[int], notif_id=None) -> tuple[bool, int, int, bool]:
        """execve 路徑控制 + fd 注入轉譯（消除 TOCTOU）。

        - 空/相對/系統前綴 → CONTINUE（核心真實解析）。
        - DENY → EACCES。
        - REMAP 且 resolved == path（已在 sandbox 內）→ CONTINUE。
        - REMAP 需改寫：在監督者內 os.open(resolved)，以 ADDFD（不 SEND）把
          可執行 fd 注入 tracee，再把 tracee 記憶體中的路徑字串改寫為
          /proc/self/fd/<n>，最後 CONTINUE。核心以已開啟的 fd 執行，
          消除 open→exec 之間的 TOCTOU 視窗。
        注入失敗一律 fail-closed → EACCES/EIO。
        """
        path = read_tracee_str(pid, args[0])
        if path is None:
            return (True, 0, 0, False)
        if path == "" or not path.startswith("/"):
            return (True, 0, 0, False)
        v = classify_path(path, self.sandbox_root)
        if v.decision == PathDecision.DENY:
            return (False, 0, 13, False)
        if v.decision == PathDecision.PASSTHROUGH:
            return (True, 0, 0, False)
        # REMAP：委派 helper 做 fd 注入 + 路徑改寫
        return self._exec_rewrite_path(pid, args[0], path, notif_id)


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
        v = classify_path(path, self.sandbox_root)
        if v.decision == PathDecision.DENY:
            return (False, 0, 13, False)
        if v.decision == PathDecision.PASSTHROUGH:
            return (True, 0, 0, False)
        if v.resolved is not None and os.path.normpath(v.resolved) == os.path.normpath(path):
            return (True, 0, 0, False)
        # REMAP 需改寫
        return self._exec_rewrite_path(pid, args[1], path, notif_id)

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