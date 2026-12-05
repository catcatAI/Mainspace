"""Phase 4 Landlock 沙箱強化（軟體層）：使用成熟核心 Landlock LSM。

透過 syscall landlock_create_ruleset / landlock_add_rule / landlock_restrict_self
對自身（或子進程）套用路徑存取規則，收斂 L5 passthrough 的粗粒度。

Graceful degradation：Landlock 不可用時回報 unavailable，不影響核心功能。
"""

from __future__ import annotations

import ctypes
import ctypes.util
import os
from typing import Any

libc = ctypes.CDLL(ctypes.util.find_library("c") or "libc.so.6", use_errno=True)

__NR_landlock_create_ruleset = 444
__NR_landlock_add_rule = 445
__NR_landlock_restrict_self = 446

PR_SET_NO_NEW_PRIVS = 38

LANDLOCK_RULE_PATH_BENEATH = 1

# access rights (subset commonly used)
LANDLOCK_ACCESS_FS_EXECUTE = 1 << 0
LANDLOCK_ACCESS_FS_WRITE_FILE = 1 << 1
LANDLOCK_ACCESS_FS_READ_FILE = 1 << 2
LANDLOCK_ACCESS_FS_READ_DIR = 1 << 3
LANDLOCK_ACCESS_FS_REMOVE_DIR = 1 << 4
LANDLOCK_ACCESS_FS_REMOVE_FILE = 1 << 5
LANDLOCK_ACCESS_FS_MAKE_CHAR = 1 << 6
LANDLOCK_ACCESS_FS_MAKE_DIR = 1 << 7
LANDLOCK_ACCESS_FS_MAKE_REG = 1 << 8
LANDLOCK_ACCESS_FS_MAKE_SOCK = 1 << 9
LANDLOCK_ACCESS_FS_MAKE_FIFO = 1 << 10
LANDLOCK_ACCESS_FS_MAKE_BLOCK = 1 << 11
LANDLOCK_ACCESS_FS_MAKE_SYM = 1 << 12
LANDLOCK_ACCESS_FS_REFER = 1 << 13
LANDLOCK_ACCESS_FS_TRUNCATE = 1 << 14
LANDLOCK_ACCESS_FS_IOCTL_DEV = 1 << 15

READ_ONLY = (LANDLOCK_ACCESS_FS_READ_FILE | LANDLOCK_ACCESS_FS_READ_DIR |
             LANDLOCK_ACCESS_FS_EXECUTE)
READ_WRITE = (READ_ONLY | LANDLOCK_ACCESS_FS_WRITE_FILE |
              LANDLOCK_ACCESS_FS_REMOVE_FILE | LANDLOCK_ACCESS_FS_REMOVE_DIR |
              LANDLOCK_ACCESS_FS_MAKE_REG | LANDLOCK_ACCESS_FS_MAKE_DIR |
              LANDLOCK_ACCESS_FS_TRUNCATE | LANDLOCK_ACCESS_FS_REFER)

# ABI v5 filesystem rights. Hardware-safe profiles handle every known right so
# omitted rights are denied by default rather than inherited from the host.
LANDLOCK_FS_ALL_ABI5 = (
    READ_WRITE | LANDLOCK_ACCESS_FS_MAKE_CHAR | LANDLOCK_ACCESS_FS_MAKE_BLOCK |
    LANDLOCK_ACCESS_FS_MAKE_SOCK | LANDLOCK_ACCESS_FS_MAKE_FIFO |
    LANDLOCK_ACCESS_FS_MAKE_SYM | LANDLOCK_ACCESS_FS_IOCTL_DEV
)

# Writable disposable workspace, but never permit creating device nodes or ioctl.
HARDWARE_SAFE_WORKSPACE = (
    READ_WRITE | LANDLOCK_ACCESS_FS_MAKE_SOCK | LANDLOCK_ACCESS_FS_MAKE_FIFO |
    LANDLOCK_ACCESS_FS_MAKE_SYM
)


class landlock_ruleset_attr(ctypes.Structure):
    _fields_ = [("handled_access_fs", ctypes.c_uint64)]


class landlock_path_beneath_attr(ctypes.Structure):
    _fields_ = [("allowed_access", ctypes.c_uint64),
                ("parent_fd", ctypes.c_int)]


def _syscall(nr, *args):
    ctypes.set_errno(0)
    r = libc.syscall(nr, *args)
    err = ctypes.get_errno()
    return r, err


LANDLOCK_CREATE_RULESET_VERSION = 1


def landlock_abi_version() -> int:
    """回報核心支援的 Landlock ABI 版本；不可用時回傳 0。"""
    r, err = _syscall(__NR_landlock_create_ruleset, None, 0,
                      LANDLOCK_CREATE_RULESET_VERSION)
    if r < 0:
        return 0
    return int(r)


def landlock_available() -> bool:
    return landlock_abi_version() > 0


def create_ruleset(handled_access: int) -> int:
    attr = landlock_ruleset_attr(handled_access_fs=handled_access)
    r, err = _syscall(__NR_landlock_create_ruleset, ctypes.byref(attr),
                      ctypes.sizeof(attr), 0)
    if r < 0:
        raise OSError(err, os.strerror(err))
    return r


def add_path_rule(ruleset_fd: int, path: str | int, allowed_access: int) -> None:
    """Add a path-beneath rule using a path or an already pinned O_PATH FD."""
    owned = not isinstance(path, int)
    fd = os.open(path, os.O_PATH | os.O_CLOEXEC) if owned else path
    try:
        rule_attr = landlock_path_beneath_attr(allowed_access=allowed_access,
                                               parent_fd=fd)
        r, err = _syscall(__NR_landlock_add_rule, ruleset_fd,
                          LANDLOCK_RULE_PATH_BENEATH, ctypes.byref(rule_attr), 0)
        if r < 0:
            raise OSError(err, os.strerror(err))
    finally:
        if owned:
            os.close(fd)


def set_no_new_privs() -> None:
    r = libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0)
    if r != 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))


def restrict_self(ruleset_fd: int) -> None:
    set_no_new_privs()
    r, err = _syscall(__NR_landlock_restrict_self, ruleset_fd, 0)
    if r < 0:
        raise OSError(err, os.strerror(err))


def apply_sandbox(allowed_read: list[str] | None = None,
                  allowed_write: list[str] | None = None,
                  handled_access: int = READ_WRITE,
                  path_rules: list[tuple[str | int, int]] | None = None,
                  required_abi: int = 0) -> dict[str, Any]:
    """套用 Landlock 規則到當前進程。失敗回報，不拋例外。

    path_rules 可提供精確權限，適合 /dev 這類不能套用整棵目錄寬權限的路徑。
    required_abi 用於要求特定核心能力；不足時在建立 ruleset 前 fail closed。
    """
    abi = landlock_abi_version()
    if abi <= 0:
        return {"ok": False, "available": False, "abi": abi,
                "reason": "landlock not available"}
    if abi < required_abi:
        return {"ok": False, "available": True, "abi": abi,
                "reason": f"Landlock ABI {required_abi} required; kernel provides {abi}"}
    try:
        rfd = create_ruleset(handled_access)
    except OSError as e:
        return {"ok": False, "available": True, "reason": f"create_ruleset failed: {e}"}
    failed_rules: list[dict[str, str]] = []
    rules = [("read", path, READ_ONLY) for path in (allowed_read or [])]
    rules += [("write", path, READ_WRITE) for path in (allowed_write or [])]
    rules += [("custom", path, rights) for path, rights in (path_rules or [])]
    for access, path, rights in rules:
        try:
            add_path_rule(rfd, path, rights)
        except OSError as e:
            failed_rules.append({
                "path": path,
                "access": access,
                "error": f"{type(e).__name__}: {e}",
            })

    if failed_rules:
        os.close(rfd)
        return {
            "ok": False,
            "available": True,
            "reason": "one or more Landlock path rules could not be installed",
            "failed_rules": failed_rules,
        }

    try:
        restrict_self(rfd)
    except OSError as e:
        os.close(rfd)
        return {"ok": False, "available": True, "reason": f"restrict failed: {e}"}
    os.close(rfd)
    return {"ok": True, "available": True, "reason": "applied"}


def landlock_status() -> dict[str, Any]:
    return {
        "available": landlock_available(),
        "abi": landlock_abi_version(),
        "syscalls": {
            "create_ruleset": __NR_landlock_create_ruleset,
            "add_rule": __NR_landlock_add_rule,
            "restrict_self": __NR_landlock_restrict_self,
        },
    }


__all__ = ["landlock_available", "create_ruleset", "add_path_rule",
           "set_no_new_privs", "restrict_self", "apply_sandbox",
           "landlock_status", "landlock_abi_version", "READ_ONLY", "READ_WRITE",
           "LANDLOCK_ACCESS_FS_READ_FILE", "LANDLOCK_ACCESS_FS_READ_DIR",
           "LANDLOCK_ACCESS_FS_WRITE_FILE", "LANDLOCK_ACCESS_FS_IOCTL_DEV",
           "LANDLOCK_ACCESS_FS_MAKE_CHAR", "LANDLOCK_ACCESS_FS_MAKE_BLOCK",
           "LANDLOCK_ACCESS_FS_MAKE_SOCK", "LANDLOCK_ACCESS_FS_MAKE_FIFO",
           "LANDLOCK_ACCESS_FS_MAKE_SYM", "LANDLOCK_FS_ALL_ABI5",
           "HARDWARE_SAFE_WORKSPACE"]
