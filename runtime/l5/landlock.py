"""Phase 4 Landlock 沙箱強化（軟體層）：使用成熟核心 Landlock LSM。

透過 syscall landlock_create_ruleset / landlock_add_rule / landlock_restrict_self
對自身（或子進程）套用路徑存取規則，收斂 L5 passthrough 的粗粒度。

Graceful degradation：Landlock 不可用時回報 unavailable，不影響核心功能。
"""

from __future__ import annotations

import ctypes
import ctypes.util
import errno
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


def landlock_available() -> bool:
    # create_ruleset with NULL attr/size 0 → EINVAL if supported, ENOSYS if not.
    r, err = _syscall(__NR_landlock_create_ruleset, None, 0, 0)
    if err == errno.ENOSYS:
        return False
    # EINVAL is expected for invalid args; any non-ENOSYS means supported.
    return True


def create_ruleset(handled_access: int) -> int:
    attr = landlock_ruleset_attr(handled_access_fs=handled_access)
    r, err = _syscall(__NR_landlock_create_ruleset, ctypes.byref(attr),
                      ctypes.sizeof(attr), 0)
    if r < 0:
        raise OSError(err, os.strerror(err))
    return r


def add_path_rule(ruleset_fd: int, path: str, allowed_access: int) -> None:
    fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
    try:
        rule_attr = landlock_path_beneath_attr(allowed_access=allowed_access,
                                               parent_fd=fd)
        r, err = _syscall(__NR_landlock_add_rule, ruleset_fd,
                          LANDLOCK_RULE_PATH_BENEATH, ctypes.byref(rule_attr), 0)
        if r < 0:
            raise OSError(err, os.strerror(err))
    finally:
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
                  handled_access: int = READ_WRITE) -> dict[str, Any]:
    """套用 Landlock 規則到當前進程。失敗回報，不拋例外。"""
    if not landlock_available():
        return {"ok": False, "available": False, "reason": "landlock not available"}
    try:
        rfd = create_ruleset(handled_access)
    except OSError as e:
        return {"ok": False, "available": True, "reason": f"create_ruleset failed: {e}"}
    failed_rules: list[dict[str, str]] = []
    for access, paths, rights in (
        ("read", allowed_read or [], READ_ONLY),
        ("write", allowed_write or [], READ_WRITE),
    ):
        for path in paths:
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
        "syscalls": {
            "create_ruleset": __NR_landlock_create_ruleset,
            "add_rule": __NR_landlock_add_rule,
            "restrict_self": __NR_landlock_restrict_self,
        },
    }


__all__ = ["landlock_available", "create_ruleset", "add_path_rule",
           "set_no_new_privs", "restrict_self", "apply_sandbox",
           "landlock_status", "READ_ONLY", "READ_WRITE"]
