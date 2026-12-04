"""L5 監督進程（真實 seccomp user notification + fd 注入）。

模式：parent fork child；child 設定 seccomp filter（listener fd 透過 socketpair 傳回 parent）；
parent 接收 notification 並決定 allow/deny/注入 fd。fail-closed：parent 死亡 → listener 關閉 → child syscall 得 ENOSYS。

攔截集合：open(2)、openat(257)、newfstatat(262)（路徑控制）。
其餘 syscall 交由核心處理（真實 fd）。
"""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import signal
import socket
import struct
import sys
import time
from typing import Callable

libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)

SYS_seccomp = 317
SECCOMP_SET_MODE_FILTER = 1
SECCOMP_FILTER_FLAG_NEW_LISTENER = 1 << 3
SECCOMP_RET_ALLOW = 0x7fff0000
SECCOMP_RET_USER_NOTIF = 0x7fc00000
SECCOMP_USER_NOTIF_FLAG_CONTINUE = 1
PR_SET_NO_NEW_PRIVS = 38
PR_SET_PDEATHSIG = 1

BPF_LD = 0x00
BPF_W = 0x00
BPF_ABS = 0x20
BPF_JEQ = 0x15
BPF_RET = 0x06
BPF_K = 0x00

OPEN_NR = 2
OPENAT_NR = 257
READ_NR = 0
WRITE_NR = 1
CLOSE_NR = 3
FSTAT_NR = 5
LSEEK_NR = 8
GETDENTS64_NR = 217
NEWFSTATAT_NR = 262
EXECVE_NR = 59
EXECVEAT_NR = 322
UNLINK_NR = 87
UNLINKAT_NR = 263
RENAME_NR = 82
RENAMEAT_NR = 264
RENAMEAT2_NR = 316
MKDIR_NR = 83
MKDIRAT_NR = 258
RMDIR_NR = 84
CHMOD_NR = 90
FCHMOD_NR = 91
CHOWN_NR = 92
FCHOWN_NR = 93
LCHOWN_NR = 94
FCHOWNAT_NR = 260
FCHMODAT_NR = 268
FCHMODAT2_NR = 452
CONNECT_NR = 42
IOCTL_NR = 16

SECCOMP_NOTIF_SIZE = 80
SECCOMP_NOTIF_RESP_SIZE = 24
SECCOMP_NOTIF_ADDFD_SIZE = 24

SECCOMP_ADDFD_FLAG_SEND = 1 << 1

def _IOC(d, t, nr, size):
    return (d << 30) | (size << 16) | (t << 8) | nr

_IOC_WRITE = 1
_IOC_READ = 2
SECCOMP_IOCTL_NOTIF_RECV = _IOC(_IOC_WRITE | _IOC_READ, ord("!"), 0, SECCOMP_NOTIF_SIZE)
SECCOMP_IOCTL_NOTIF_SEND = _IOC(_IOC_WRITE | _IOC_READ, ord("!"), 1, SECCOMP_NOTIF_RESP_SIZE)
SECCOMP_IOCTL_NOTIF_ID_VALID = _IOC(_IOC_READ, ord("!"), 2, 8)
SECCOMP_IOCTL_NOTIF_ADDFD = _IOC(_IOC_WRITE, ord("!"), 3, SECCOMP_NOTIF_ADDFD_SIZE)


class SockFilter(ctypes.Structure):
    _fields_ = [("code", ctypes.c_ushort), ("jt", ctypes.c_ubyte),
                ("jf", ctypes.c_ubyte), ("k", ctypes.c_uint)]


class SockFprog(ctypes.Structure):
    _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.POINTER(SockFilter))]


class SeccompData(ctypes.Structure):
    _fields_ = [("nr", ctypes.c_int), ("arch", ctypes.c_uint),
                ("instruction_pointer", ctypes.c_ulonglong),
                ("args", ctypes.c_ulonglong * 6)]


class SeccompNotif(ctypes.Structure):
    _fields_ = [("id", ctypes.c_ulonglong), ("pid", ctypes.c_uint),
                ("flags", ctypes.c_uint), ("data", SeccompData)]


class SeccompNotifResp(ctypes.Structure):
    _fields_ = [("id", ctypes.c_ulonglong), ("val", ctypes.c_longlong),
                ("error", ctypes.c_int32), ("flags", ctypes.c_uint)]


class SeccompNotifAddfd(ctypes.Structure):
    _fields_ = [("id", ctypes.c_ulonglong), ("flags", ctypes.c_uint),
                ("srcfd", ctypes.c_uint), ("newfd", ctypes.c_uint),
                ("newfd_flags", ctypes.c_uint)]


def build_filter() -> SockFprog:
    target_nrs = [OPEN_NR, OPENAT_NR, NEWFSTATAT_NR, EXECVE_NR, EXECVEAT_NR,
                  UNLINK_NR, UNLINKAT_NR, RENAME_NR, RENAMEAT_NR, RENAMEAT2_NR,
                  MKDIR_NR, MKDIRAT_NR, RMDIR_NR,
                  CHMOD_NR, FCHMOD_NR, CHOWN_NR, FCHOWN_NR, LCHOWN_NR,
                  FCHOWNAT_NR, FCHMODAT_NR, FCHMODAT2_NR]
    filters = []
    filters.append((BPF_LD | BPF_W | BPF_ABS, 0, 0, 0))
    for nr in target_nrs:
        filters.append((BPF_JEQ | BPF_K, 0, 0, nr))  # placeholder jt
    filters.append((BPF_RET | BPF_K, 0, 0, SECCOMP_RET_ALLOW))
    filters.append((BPF_RET | BPF_K, 0, 0, SECCOMP_RET_USER_NOTIF))

    n = len(target_nrs)
    notif_index = len(filters) - 1
    for i in range(n):
        jeq_idx = 1 + i
        jt = notif_index - (jeq_idx + 1)
        filters[1 + i] = (BPF_JEQ | BPF_K, jt, 0, target_nrs[i])

    arr = (SockFilter * len(filters))()
    for i, f in enumerate(filters):
        arr[i].code, arr[i].jt, arr[i].jf, arr[i].k = f
    prog = SockFprog(len(filters), arr)
    return prog


def _send_fd(sock, fd):
    msg = b"\x00"
    fds = struct.pack("i", fd)
    sock.sendmsg([msg], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, fds)])


def _recv_fd(sock):
    msg, ancdata, flags, addr = sock.recvmsg(1, socket.CMSG_LEN(struct.calcsize("i")))
    for cmsg_level, cmsg_type, cmsg_data in ancdata:
        if cmsg_level == socket.SOL_SOCKET and cmsg_type == socket.SCM_RIGHTS:
            fd = struct.unpack("i", cmsg_data[:struct.calcsize("i")])[0]
            return fd
    if not msg:
        raise EOFError("child exited before sending seccomp listener")
    raise RuntimeError("no fd received")


class L5Supervisor:
    def __init__(self, handler=None, translator=None, landlock=None,
                 namespace=None) -> None:
        self.handler = handler or (lambda nr, pid, args: True)
        self.translator = translator
        self.landlock = landlock  # None/False disabled; True default policy; dict with allowed_read/allowed_write
        self.namespace = namespace  # None/False disabled; True minimal namespace
        # fallback to translator's landlock if supervisor-level not set
        if self.landlock is None and self.translator is not None:
            self.landlock = getattr(self.translator, "landlock", None)
        self.child_pid = -1
        self.listener_fd = -1
        self.log: list[dict] = []
        self._stop = False

    def _landlock_policy(self):
        """Resolve landlock allowed paths. Returns (read_list, write_list) or None if disabled."""
        if not self.landlock:
            return None
        if isinstance(self.landlock, dict):
            return (list(self.landlock.get("allowed_read", [])),
                    list(self.landlock.get("allowed_write", [])))
        # default policy
        reads = ["/usr", "/lib", "/lib64", "/bin", "/sbin", "/etc", "/proc",
                 "/dev", "/tmp", "/home", "/root", "/opt", "/var", "/run", "/sys"]
        writes = ["/tmp", "/dev"]
        if self.translator is not None and getattr(self.translator, "sandbox_root", None):
            reads.append(self.translator.sandbox_root)
            writes.append(self.translator.sandbox_root)
        return (reads, writes)

    def run(self, argv: list[str]) -> int:
        sockpair = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        parent_sock, child_sock = sockpair

        pid = os.fork()
        if pid == 0:
            # child
            parent_sock.close()
            try:
                libc.prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0)
                libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0)
                # pop LD_LIBRARY_PATH to avoid Freebuff mount libs
                os.environ.pop("LD_LIBRARY_PATH", None)
                # chdir to sandbox root if translator provides it
                if self.translator is not None and getattr(self.translator, "sandbox_root", None):
                    try:
                        os.makedirs(self.translator.sandbox_root, exist_ok=True)
                        os.chdir(self.translator.sandbox_root)
                    except OSError:
                        pass
                # Minimal namespace (graceful degradation) — before Landlock
                try:
                    if self.namespace:
                        from runtime.l5.namespace import apply_minimal_namespace as _apply_ns
                        _apply_ns(sandbox_root=getattr(self.translator, "sandbox_root", None))
                except Exception:
                    pass
                # An explicitly requested Landlock policy is mandatory: never
                # execute the guest after a partial or failed sandbox setup.
                pol = self._landlock_policy()
                if pol is not None:
                    try:
                        from runtime.l5.landlock import apply_sandbox as _apply_ll
                        r, w = pol
                        landlock_result = _apply_ll(allowed_read=r, allowed_write=w)
                    except Exception:
                        os._exit(125)
                    if not landlock_result.get("ok", False):
                        os._exit(125)
                prog = build_filter()
                fd = libc.syscall(SYS_seccomp, SECCOMP_SET_MODE_FILTER,
                                  SECCOMP_FILTER_FLAG_NEW_LISTENER, ctypes.byref(prog))
                if fd < 0:
                    os._exit(126)
                _send_fd(child_sock, fd)
                os.close(fd)
                child_sock.close()
                os.execvp(argv[0], argv)
                os._exit(127)
            except Exception:
                os._exit(127)
        # parent
        child_sock.close()
        self.child_pid = pid
        try:
            self.listener_fd = _recv_fd(parent_sock)
        except EOFError:
            parent_sock.close()
            try:
                _, status = os.waitpid(pid, 0)
            except ChildProcessError:
                status = -1
            return status
        parent_sock.close()
        if self.translator is not None:
            self.translator.listener_fd = self.listener_fd

        try:
            while not self._stop:
                notif = SeccompNotif()
                r = libc.ioctl(self.listener_fd, SECCOMP_IOCTL_NOTIF_RECV, ctypes.byref(notif))
                if r < 0:
                    err = ctypes.get_errno()
                    if err == 4:  # EINTR
                        continue
                    break
                nr = notif.data.nr
                args = list(notif.data.args)
                pid = notif.pid
                resp = SeccompNotifResp()
                resp.id = notif.id
                handled = False
                completed = False
                if self.translator is not None:
                    if nr == OPEN_NR:
                        allow_real, retval, err, completed = self.translator.handle_open(pid, args, notif.id)
                        if completed:
                            self.log.append({"nr": nr, "pid": pid, "injected": True, "fd": retval})
                            continue
                        if not allow_real:
                            resp.val = retval
                            resp.error = -err if err > 0 else err
                            resp.flags = 0
                            handled = True
                    elif nr == OPENAT_NR:
                        allow_real, retval, err, completed = self.translator.handle_openat(pid, args, notif.id)
                        if completed:
                            self.log.append({"nr": nr, "pid": pid, "injected": True, "fd": retval})
                            continue
                        if not allow_real:
                            resp.val = retval
                            resp.error = -err if err > 0 else err
                            resp.flags = 0
                            handled = True
                    elif nr == NEWFSTATAT_NR:
                        allow_real, retval, err, completed = self.translator.handle_newfstatat(pid, args)
                        if completed:
                            self.log.append({"nr": nr, "pid": pid, "injected": True})
                            continue
                        if not allow_real:
                            resp.val = retval
                            resp.error = -err if err > 0 else err
                            resp.flags = 0
                            handled = True
                    elif nr == EXECVE_NR:
                        allow_real, retval, err, completed = self.translator.handle_execve(pid, args, notif.id)
                        if completed:
                            self.log.append({"nr": nr, "pid": pid, "injected": True})
                            continue
                        if not allow_real:
                            resp.val = retval
                            resp.error = -err if err > 0 else err
                            resp.flags = 0
                            handled = True
                    elif nr == EXECVEAT_NR:
                        allow_real, retval, err, completed = self.translator.handle_execveat(pid, args, notif.id)
                        if completed:
                            self.log.append({"nr": nr, "pid": pid, "injected": True})
                            continue
                        if not allow_real:
                            resp.val = retval
                            resp.error = -err if err > 0 else err
                            resp.flags = 0
                            handled = True
                    elif nr in (UNLINK_NR, UNLINKAT_NR, RMDIR_NR):
                        allow_real, retval, err, completed = self.translator.handle_unlink_family(pid, args, nr, notif.id)
                        if not allow_real:
                            resp.val = retval
                            resp.error = -err if err > 0 else err
                            resp.flags = 0
                            handled = True
                        else:
                            resp.flags = SECCOMP_USER_NOTIF_FLAG_CONTINUE
                            handled = True
                    elif nr in (RENAME_NR, RENAMEAT_NR, RENAMEAT2_NR):
                        allow_real, retval, err, completed = self.translator.handle_rename_family(pid, args, nr, notif.id)
                        if not allow_real:
                            resp.val = retval
                            resp.error = -err if err > 0 else err
                            resp.flags = 0
                            handled = True
                        else:
                            resp.flags = SECCOMP_USER_NOTIF_FLAG_CONTINUE
                            handled = True
                    elif nr in (MKDIR_NR, MKDIRAT_NR):
                        allow_real, retval, err, completed = self.translator.handle_mkdir_family(pid, args, nr, notif.id)
                        if not allow_real:
                            resp.val = retval
                            resp.error = -err if err > 0 else err
                            resp.flags = 0
                            handled = True
                        else:
                            resp.flags = SECCOMP_USER_NOTIF_FLAG_CONTINUE
                            handled = True
                    elif nr in (CHMOD_NR, FCHMOD_NR, CHOWN_NR, FCHOWN_NR, LCHOWN_NR,
                                FCHOWNAT_NR, FCHMODAT_NR, FCHMODAT2_NR):
                        allow_real, retval, err, completed = self.translator.handle_chmod_chown_family(pid, args, nr, notif.id)
                        if not allow_real:
                            resp.val = retval
                            resp.error = -err if err > 0 else err
                            resp.flags = 0
                            handled = True
                        else:
                            resp.flags = SECCOMP_USER_NOTIF_FLAG_CONTINUE
                            handled = True
                if not handled:
                    allow = self.handler(nr, pid, args)
                    self.log.append({"nr": nr, "pid": pid, "allow": allow})
                    if allow:
                        resp.flags = SECCOMP_USER_NOTIF_FLAG_CONTINUE
                    else:
                        resp.val = 0
                        resp.error = -1
                        resp.flags = 0
                else:
                    self.log.append({"nr": nr, "pid": pid, "synthetic": True, "retval": resp.val})
                libc.ioctl(self.listener_fd, SECCOMP_IOCTL_NOTIF_SEND, ctypes.byref(resp))
        finally:
            if self.listener_fd >= 0:
                os.close(self.listener_fd)
                self.listener_fd = -1

        try:
            _, status = os.waitpid(self.child_pid, 0)
        except ChildProcessError:
            status = -1
        return status

    def stop(self) -> None:
        self._stop = True
        if self.listener_fd >= 0:
            try:
                os.close(self.listener_fd)
            except OSError:
                pass