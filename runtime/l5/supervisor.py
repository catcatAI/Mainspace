"""L5 監督進程（真實 seccomp user notification + fd 注入）。

模式：parent fork child；child 設定 seccomp filter（listener fd 透過 socketpair 傳回 parent）；
parent 接收 notification 並決定 allow/deny/注入 fd。fail-closed：parent 死亡 → listener 關閉 → child syscall 得 ENOSYS。

攔截集合：open(2)、openat(257)、newfstatat(262)（路徑控制）。
其餘 syscall 交由核心處理（真實 fd）。
"""

from __future__ import annotations

import ctypes
import ctypes.util
import errno
import os
import platform
import signal
import socket
import stat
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
SECCOMP_RET_ERRNO = 0x00050000
SECCOMP_USER_NOTIF_FLAG_CONTINUE = 1
PR_SET_NO_NEW_PRIVS = 38
PR_SET_PDEATHSIG = 1

BPF_LD = 0x00
BPF_W = 0x00
BPF_ABS = 0x20
BPF_JEQ = 0x15
BPF_JSET = 0x45
AUDIT_ARCH_X86_64 = 0xC000003E
X32_SYSCALL_BIT = 0x40000000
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
CLOSE_RANGE_NR = 436  # Linux close_range(2), supported on current Linux ABIs
CLOSE_RANGE_MAX = 0xFFFFFFFF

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


HARDWARE_SAFE_DENY_SYSCALLS = {
    16,    # ioctl: no device control from guest, including inherited stdio FDs
    101,   # ptrace
    165,   # mount
    166,   # umount2
    175,   # init_module
    176,   # delete_module
    298,   # perf_event_open
    313,   # finit_module
    321,   # bpf
    323,   # userfaultfd
    133,   # mknod
    259,   # mknodat
    80,    # chdir: keep cwd pinned to the initial sandbox root
    81,    # fchdir: prevent cwd escape through inherited/open directory FDs
    155,   # pivot_root
    161,   # chroot
    272,   # unshare
    303,   # name_to_handle_at
    304,   # open_by_handle_at
    308,   # setns
    425,   # io_uring_setup
    62,    # kill: no signalling host processes from a shared PID namespace
    129,   # rt_sigqueueinfo
    200,   # tkill
    234,   # tgkill
    297,   # rt_tgsigqueueinfo
    424,   # pidfd_send_signal
    434,   # pidfd_open
    438,   # pidfd_getfd
    310,   # process_vm_readv
    311,   # process_vm_writev
    312,   # kcmp
    132,   # utime
    235,   # utimes
    261,   # futimesat
    280,   # utimensat
    188,   # setxattr
    189,   # lsetxattr
    190,   # fsetxattr
    197,   # removexattr
    198,   # lremovexattr
    199,   # fremovexattr
    163,   # acct
    169,   # reboot
    172,   # iopl
    173,   # ioperm
    179,   # quotactl
    246,   # kexec_load
    320,   # kexec_file_load
    167,   # swapon
    168,   # swapoff
    428,   # open_tree
    429,   # move_mount
    430,   # fsopen
    431,   # fsconfig
    432,   # fsmount
    433,   # fspick
    442,   # mount_setattr
    437,   # openat2: guest must use the supervised open/openat path
    85,    # creat: force file creation through supervised open/openat
    41,    # socket
    42,    # connect
    43,    # accept
    44,    # sendto
    45,    # recvfrom
    # sendmsg remains available only because the child must transfer the
    # seccomp listener over its pre-created control socket before exec; socket
    # creation is denied and inherited socket stdio is rejected.
    47,    # recvmsg
    48,    # shutdown
    49,    # bind
    50,    # listen
    51,    # getsockname
    52,    # getpeername
    53,    # socketpair
    54,    # setsockopt
    55,    # getsockopt
    288,   # accept4
}


def build_filter(profile: str = "legacy") -> SockFprog:
    """Build seccomp filter; hardware_safe additionally denies device/control syscalls."""
    target_nrs = [OPEN_NR, OPENAT_NR, NEWFSTATAT_NR, EXECVE_NR, EXECVEAT_NR,
                  UNLINK_NR, UNLINKAT_NR, RENAME_NR, RENAMEAT_NR, RENAMEAT2_NR,
                  MKDIR_NR, MKDIRAT_NR, RMDIR_NR,
                  CHMOD_NR, FCHMOD_NR, CHOWN_NR, FCHOWN_NR, LCHOWN_NR,
                  FCHOWNAT_NR, FCHMODAT_NR, FCHMODAT2_NR]
    deny_nrs = sorted(HARDWARE_SAFE_DENY_SYSCALLS) if profile == "hardware_safe" else []
    if profile not in ("legacy", "hardware_safe"):
        raise ValueError(f"unknown seccomp profile: {profile}")

    # Each JEQ jumps directly to its action. Unmatched syscalls fall through to ALLOW.
    action_slots = []
    if profile == "hardware_safe":
        # Reject non-x86_64 audit architectures and the x32 syscall ABI before
        # interpreting the x86_64 syscall-number table.
        instructions = [
            (BPF_LD | BPF_W | BPF_ABS, 0, 0, 4),  # seccomp_data.arch
            (BPF_JEQ | BPF_K, 1, 0, AUDIT_ARCH_X86_64),
            (BPF_RET | BPF_K, 0, 0, SECCOMP_RET_ERRNO | errno.EPERM),
            (BPF_LD | BPF_W | BPF_ABS, 0, 0, 0),  # seccomp_data.nr
            (BPF_JSET | BPF_K, 0, 1, X32_SYSCALL_BIT),
            (BPF_RET | BPF_K, 0, 0, SECCOMP_RET_ERRNO | errno.EPERM),
            (BPF_LD | BPF_W | BPF_ABS, 0, 0, 0),  # reload syscall number
        ]
    else:
        instructions = [(BPF_LD | BPF_W | BPF_ABS, 0, 0, 0)]
    for nr in target_nrs:
        action_slots.append((len(instructions), nr, "notify"))
        instructions.append((BPF_JEQ | BPF_K, 0, 0, nr))
    for nr in deny_nrs:
        action_slots.append((len(instructions), nr, "deny"))
        instructions.append((BPF_JEQ | BPF_K, 0, 0, nr))
    instructions.append((BPF_RET | BPF_K, 0, 0, SECCOMP_RET_ALLOW))
    notify_index = len(instructions)
    instructions.append((BPF_RET | BPF_K, 0, 0, SECCOMP_RET_USER_NOTIF))
    deny_index = len(instructions)
    instructions.append((BPF_RET | BPF_K, 0, 0, SECCOMP_RET_ERRNO | errno.EPERM))

    for index, _nr, action in action_slots:
        destination = notify_index if action == "notify" else deny_index
        jump = destination - (index + 1)
        if not 0 <= jump <= 255:
            raise ValueError("seccomp BPF jump exceeds classic BPF range")
        code, _jt, jf, k = instructions[index]
        instructions[index] = (code, jump, jf, k)

    arr = (SockFilter * len(instructions))()
    for i, instruction in enumerate(instructions):
        arr[i].code, arr[i].jt, arr[i].jf, arr[i].k = instruction
    return SockFprog(len(instructions), arr)


def _close_inherited_fds() -> None:
    """Close every non-stdio descriptor before guest exec; fail closed on errors.

    The seccomp listener and control socket are closed by the caller first. This
    prevents the guest from inheriting host device, file, or directory handles
    that bypass pathname-based Landlock and translator policy.
    """
    ctypes.set_errno(0)
    result = libc.syscall(CLOSE_RANGE_NR, 3, CLOSE_RANGE_MAX, 0)
    if result == 0:
        return
    err = ctypes.get_errno()
    if err not in (errno.ENOSYS, errno.EINVAL):
        raise OSError(err, os.strerror(err))

    # Compatibility fallback: enumerate the actual open descriptor table.
    # If procfs enumeration or any non-EBADF close fails, abort guest startup.
    try:
        inherited = [int(name) for name in os.listdir("/proc/self/fd")
                     if name.isdigit() and int(name) >= 3]
    except OSError as exc:
        raise OSError(exc.errno, "cannot enumerate inherited descriptors") from exc
    for fd in inherited:
        try:
            os.close(fd)
        except OSError as exc:
            if exc.errno != errno.EBADF:
                raise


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


def _stdio_fds_safe() -> bool:
    """Allow pipes and PTYs plus /dev/null; reject files, sockets and other devices."""
    import stat
    for fd in (0, 1, 2):
        try:
            mode = os.fstat(fd).st_mode
        except OSError:
            continue  # a closed standard descriptor conveys no open capability
        if stat.S_ISFIFO(mode):
            continue
        if stat.S_ISCHR(mode):
            try:
                target = os.readlink(f"/proc/self/fd/{fd}")
            except OSError:
                return False
            if target == "/dev/null" or target.startswith("/dev/pts/"):
                continue
        return False
    return True


def _hardware_safe_platform_supported(machine: str | None = None) -> bool:
    """The current syscall-number table and seccomp ABI target Linux x86_64."""
    return sys.platform == "linux" and (machine or platform.machine()).lower() in ("x86_64", "amd64")


def _namespace_setup_ok(result) -> bool:
    """Only an explicit successful namespace result permits guest execution."""
    return isinstance(result, dict) and result.get("ok") is True


class _OpenHow(ctypes.Structure):
    _fields_ = [("flags", ctypes.c_uint64), ("mode", ctypes.c_uint64),
                ("resolve", ctypes.c_uint64)]


def _open_pinned_sandbox(path: str) -> int:
    """Open the canonical workspace without following any path symlink."""
    if not _hardware_safe_platform_supported():
        raise OSError(errno.ENOTSUP, "pinned openat2 requires Linux x86_64")
    how = _OpenHow(
        flags=os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC,
        mode=0,
        resolve=0x02 | 0x04 | 0x08,  # NO_MAGICLINKS | NO_SYMLINKS | BENEATH
    )
    # RESOLVE_BENEATH requires a directory anchor for a relative pathname.
    # Use an O_PATH FD for /, not AT_FDCWD (which would resolve from the
    # supervisor's current working directory).
    anchor_fd = os.open("/", os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        ctypes.set_errno(0)
        fd = libc.syscall(437, anchor_fd, path.lstrip("/").encode("utf-8"),
                          ctypes.byref(how), ctypes.sizeof(how))
        if fd < 0:
            err = ctypes.get_errno() or errno.EIO
            raise OSError(err, os.strerror(err), path)
    finally:
        os.close(anchor_fd)
    try:
        st = os.fstat(fd)
        if not stat.S_ISDIR(st.st_mode):
            raise NotADirectoryError(errno.ENOTDIR, "sandbox root is not a directory")
        if st.st_uid != os.getuid() or (st.st_mode & 0o022):
            raise PermissionError(errno.EPERM, "workspace must be owned by the current user and not group/world writable")
        if not os.access(".", os.R_OK | os.W_OK | os.X_OK, dir_fd=fd, effective_ids=True):
            raise PermissionError(errno.EACCES, "sandbox root must be readable, writable and searchable")
        return int(fd)
    except Exception:
        os.close(fd)
        raise


def _validate_sandbox_root(path: str | None, profile: str = "legacy") -> str | None:
    """Return a canonical existing directory; never create or follow a missing root.

    This is a read-only validation. The caller remains responsible for ensuring
    the selected directory is a dedicated disposable workspace.
    """
    if path is None:
        return None
    if not isinstance(path, str) or not path or not os.path.isabs(path):
        raise ValueError("sandbox_root must be a non-empty absolute path")
    canonical = os.path.realpath(path)
    if profile == "hardware_safe":
        if canonical == "/":
            raise ValueError("filesystem root cannot be used as a hardware-safe workspace")
        protected_roots = ("/dev", "/proc", "/sys", "/etc", "/usr", "/var",
                           "/run", "/boot", "/bin", "/lib", "/lib64", "/sbin",
                           "/opt", "/home", "/root", "/tmp")
        if canonical in protected_roots:
            raise ValueError("a shared/system directory cannot be used as the workspace")
    st = os.stat(canonical, follow_symlinks=False)
    if not stat.S_ISDIR(st.st_mode):
        raise ValueError("sandbox_root must resolve to an existing directory")
    # Hardware-safe access checks are performed against the pinned directory FD,
    # not this pathname, to avoid checking one object and later opening another.
    if profile != "hardware_safe" and not os.access(canonical, os.R_OK | os.W_OK | os.X_OK):
        raise PermissionError("sandbox_root must be readable, writable, and searchable")
    return canonical


class L5Supervisor:
    def __init__(self, handler=None, translator=None, landlock=None,
                 namespace=None, profile: str = "legacy") -> None:
        if profile not in ("legacy", "hardware_safe"):
            raise ValueError(f"unknown L5 profile: {profile}")
        if profile == "hardware_safe":
            if landlock is False or isinstance(landlock, dict) or namespace is False:
                raise ValueError("hardware_safe profile cannot disable or override mandatory isolation")
            if translator is None or not getattr(translator, "sandbox_root", None):
                raise ValueError("hardware_safe profile requires a dedicated sandbox_root")
            translator.profile = "hardware_safe"
            landlock = True
            namespace = True
        self.profile = profile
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
        self.sandbox_fd = -1

    def _landlock_policy(self):
        """Resolve Landlock policy; True selects the hardware-safe default profile."""
        if not self.landlock:
            return None
        if isinstance(self.landlock, dict):
            return (list(self.landlock.get("allowed_read", [])),
                    list(self.landlock.get("allowed_write", [])))
        # Default Landlock profile avoids blanket device/proc access. Only the
        # exact /dev/null node and this process's /proc subtree are exposed.
        from runtime.l5.landlock import (
            LANDLOCK_ACCESS_FS_READ_DIR, LANDLOCK_ACCESS_FS_READ_FILE,
            LANDLOCK_ACCESS_FS_WRITE_FILE, LANDLOCK_FS_ALL_ABI5,
            HARDWARE_SAFE_WORKSPACE,
        )
        # /proc is visible only after a successful private namespace setup.
        reads = ["/usr", "/lib", "/lib64", "/bin", "/sbin", "/etc"]
        path_rules = [
            ("/dev/null", LANDLOCK_ACCESS_FS_READ_FILE | LANDLOCK_ACCESS_FS_WRITE_FILE),
            # The proc mount shares the host PID namespace; expose only this
            # process subtree, not other host processes or their environments.
            ("/proc/self", LANDLOCK_ACCESS_FS_READ_DIR | LANDLOCK_ACCESS_FS_READ_FILE),
        ]
        if self.profile == "hardware_safe":
            if self.sandbox_fd < 0:
                raise RuntimeError("hardware_safe requires a pinned sandbox directory FD")
            path_rules.append((self.sandbox_fd, HARDWARE_SAFE_WORKSPACE))
        elif self.translator is not None and getattr(self.translator, "sandbox_root", None):
            path_rules.append((self.translator.sandbox_root, HARDWARE_SAFE_WORKSPACE))
        return {
            "allowed_read": reads,
            "allowed_write": [],
            # Handle all ABI-v5 filesystem rights. Device-node creation and ioctl
            # are handled but never granted to the workspace or /dev.
            "handled_access": LANDLOCK_FS_ALL_ABI5,
            "path_rules": path_rules,
            "required_abi": 5,
        }

    def run(self, argv: list[str]) -> int:
        if self.translator is not None and getattr(self.translator, "sandbox_root", None):
            try:
                self.translator.sandbox_root = _validate_sandbox_root(
                    self.translator.sandbox_root, profile=self.profile)
            except (OSError, ValueError):
                return 125
        if self.profile == "hardware_safe":
            if not _hardware_safe_platform_supported() or not _stdio_fds_safe():
                return 125
            try:
                self.sandbox_fd = _open_pinned_sandbox(self.translator.sandbox_root)
            except OSError:
                return 125
            self.translator.sandbox_fd = self.sandbox_fd
        parent_sock = child_sock = None
        try:
            parent_sock, child_sock = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
            pid = os.fork()
        except OSError:
            if parent_sock is not None:
                parent_sock.close()
            if child_sock is not None:
                child_sock.close()
            if self.sandbox_fd >= 0:
                os.close(self.sandbox_fd)
                self.sandbox_fd = -1
                self.translator.sandbox_fd = -1
            return 125
        if pid == 0:
            # child
            parent_sock.close()
            try:
                libc.prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0)
                libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0)
                if self.profile == "hardware_safe":
                    # Do not leak the invoking user's tokens, credentials or
                    # runtime settings through argv helpers or /proc/self/environ.
                    os.environ.clear()
                    os.environ.update({
                        "PATH": "/usr/bin:/bin",
                        "HOME": self.translator.sandbox_root,
                        "LANG": "C.UTF-8",
                        "LC_ALL": "C.UTF-8",
                    })
                else:
                    os.environ.pop("LD_LIBRARY_PATH", None)
                # chdir to sandbox root if translator provides it
                if self.profile == "hardware_safe":
                    try:
                        os.fchdir(self.sandbox_fd)
                    except OSError:
                        os._exit(125)
                elif self.translator is not None and getattr(self.translator, "sandbox_root", None):
                    try:
                        os.chdir(self.translator.sandbox_root)
                    except OSError:
                        os._exit(125)
                # Explicitly requested namespace is mandatory; never silently degrade.
                if self.namespace:
                    try:
                        from runtime.l5.namespace import apply_minimal_namespace as _apply_ns
                        namespace_result = _apply_ns(
                            sandbox_root=getattr(self.translator, "sandbox_root", None))
                    except Exception:
                        os._exit(125)
                    if not _namespace_setup_ok(namespace_result):
                        os._exit(125)
                # An explicitly requested Landlock policy is mandatory: never
                # execute the guest after a partial or failed sandbox setup.
                pol = self._landlock_policy()
                if pol is not None:
                    try:
                        from runtime.l5.landlock import apply_sandbox as _apply_ll
                        if isinstance(pol, dict):
                            landlock_result = _apply_ll(**pol)
                        else:  # compatibility for older internal policy tuple
                            r, w = pol
                            landlock_result = _apply_ll(allowed_read=r, allowed_write=w)
                    except Exception:
                        os._exit(125)
                    if not landlock_result.get("ok", False):
                        os._exit(125)
                prog = build_filter(self.profile)
                fd = libc.syscall(SYS_seccomp, SECCOMP_SET_MODE_FILTER,
                                  SECCOMP_FILTER_FLAG_NEW_LISTENER, ctypes.byref(prog))
                if fd < 0:
                    os._exit(126)
                _send_fd(child_sock, fd)
                os.close(fd)
                child_sock.close()
                # Do not let arbitrary supervisor FDs cross the guest boundary.
                _close_inherited_fds()
                os.execvp(argv[0], argv)
                os._exit(127)
            except Exception:
                os._exit(127)
        # parent
        child_sock.close()
        self.child_pid = pid
        try:
            self.listener_fd = _recv_fd(parent_sock)
        except Exception:
            parent_sock.close()
            try:
                _, status = os.waitpid(pid, 0)
            except ChildProcessError:
                status = -1
            if self.sandbox_fd >= 0:
                os.close(self.sandbox_fd)
                self.sandbox_fd = -1
                self.translator.sandbox_fd = -1
            return 125 if status == -1 else status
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
        if self.sandbox_fd >= 0:
            os.close(self.sandbox_fd)
            self.sandbox_fd = -1
            if self.translator is not None:
                self.translator.sandbox_fd = -1
        return status

    def stop(self) -> None:
        self._stop = True
        if self.listener_fd >= 0:
            try:
                os.close(self.listener_fd)
            except OSError:
                pass