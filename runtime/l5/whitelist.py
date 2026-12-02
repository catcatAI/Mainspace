"""Phase 4 L5 syscall 白名單：熱 syscall 直放、需語意 syscall 攔截、危險 syscall 拒絕。

純函式模組，不碰 seccomp/process_vm，可單元測試。供 L5Supervisor 與
translator 決策使用（第一階段：分類表；實際 filter 仍由 supervisor build_filter 產生）。
"""

from __future__ import annotations

from enum import Enum


class SyscallClass(str, Enum):
    DIRECT = "direct"       # 熱路徑：直接放行，不陷入監督者
    INTERCEPT = "intercept"  # 需語意處理：陷入監督者
    DENY = "deny"           # 危險：直接拒絕


# 熱 syscall：高頻、無需路徑/語意控制，直放。
DIRECT_SYSCALLS: set[int] = {
    0,    # read
    1,    # write
    3,    # close
    5,    # fstat
    8,    # lseek
    9,    # mmap
    10,   # mprotect
    11,   # munmap
    12,   # brk
    13,   # rt_sigaction
    14,   # rt_sigprocmask
    15,   # rt_sigreturn
    16,   # ioctl (部分；保守可改 intercept)
    217,  # getdents64
    218,  # set_tid_address
    231,  # exit_group
    257,  # openat (intercept actually, but listed for override)
    318,  # getrandom
    332,  # statx
}

# 需語意處理：路徑控制、exec、fd 注入。
INTERCEPT_SYSCALLS: set[int] = {
    2,    # open
    257,  # openat
    262,  # newfstatat
    59,   # execve
    322,  # execveat
    87,   # unlink
    82,   # rename
    90,   # chmod
    92,   # chown
    263,  # unlinkat
    264,  # renameat
    267,  # readlinkat
    78,   # getdents (old)
}

# 危險：直接拒絕。
DENY_SYSCALLS: set[int] = {
    101,  # ptrace
    165,  # mount
    166,  # umount2
    175,  # init_module
    176,  # delete_module
    313,  # finit_module
}


def classify_syscall(nr: int, *, sandbox: bool = True) -> SyscallClass:
    """分類一個 syscall 號碼。"""
    if nr in DENY_SYSCALLS:
        return SyscallClass.DENY
    if nr in INTERCEPT_SYSCALLS:
        return SyscallClass.INTERCEPT
    if nr in DIRECT_SYSCALLS:
        return SyscallClass.DIRECT
    # 未知：保守攔截
    return SyscallClass.INTERCEPT


def is_direct(nr: int) -> bool:
    return classify_syscall(nr) == SyscallClass.DIRECT


def is_denied(nr: int) -> bool:
    return classify_syscall(nr) == SyscallClass.DENY


def hot_set() -> set[int]:
    return set(DIRECT_SYSCALLS)


def direct_count() -> int:
    return len(DIRECT_SYSCALLS)


# 名稱對照（常用）
SYSCALL_NAMES: dict[int, str] = {
    0: "read", 1: "write", 2: "open", 3: "close", 5: "fstat",
    8: "lseek", 9: "mmap", 10: "mprotect", 11: "munmap", 12: "brk",
    59: "execve", 82: "rename", 87: "unlink", 90: "chmod", 92: "chown",
    101: "ptrace", 165: "mount", 166: "umount2", 217: "getdents64",
    231: "exit_group", 257: "openat", 262: "newfstatat", 263: "unlinkat",
    264: "renameat", 267: "readlinkat", 318: "getrandom", 322: "execveat",
    332: "statx",
}


def name_of(nr: int) -> str:
    return SYSCALL_NAMES.get(nr, f"syscall_{nr}")


__all__ = ["SyscallClass", "DIRECT_SYSCALLS", "INTERCEPT_SYSCALLS", "DENY_SYSCALLS",
           "classify_syscall", "is_direct", "is_denied", "hot_set", "direct_count",
           "SYSCALL_NAMES", "name_of"]
