"""Phase 4 最小 namespace（軟體層）：使用成熟 Linux namespace 機制。

L5 監督進程以最小 namespace 啟動殘餘映像：
- unshare(CLONE_NEWUSER | CLONE_NEWNS) 建立獨立的 user/mount namespace
- 寫入 uid/gid map（best effort，失敗不致命）
- 掛載獨立的 /proc（best effort）
- 與 Landlock 併用：namespace 收斂「視野」，Landlock 收斂「路徑」

Graceful degradation：namespace 不可用時回報 unavailable，不影響核心功能。
不碰硬體、不寫內核模組。
"""

from __future__ import annotations

import ctypes
import ctypes.util
import errno
import os
from typing import Any

libc = ctypes.CDLL(ctypes.util.find_library("c") or "libc.so.6", use_errno=True)

CLONE_NEWNS = 0x00020000
CLONE_NEWUTS = 0x04000000
CLONE_NEWIPC = 0x08000000
CLONE_NEWUSER = 0x10000000
CLONE_NEWPID = 0x20000000
CLONE_NEWNET = 0x40000000
CLONE_NEWCGROUP = 0x02000000

MS_REC = 16384
MS_PRIVATE = 1 << 18
MS_SLAVE = 1 << 19
MS_RDONLY = 1

PR_SET_NO_NEW_PRIVS = 38


def _syscall_ok(fn, *a) -> tuple[int, int]:
    ctypes.set_errno(0)
    try:
        r = fn(*a)
    except Exception:  # noqa: BLE001
        return -1, errno.EFAULT
    err = ctypes.get_errno()
    return r, err


def namespace_available() -> bool:
    """偵測 unshare(CLONE_NEWUSER|CLONE_NEWNS) 是否可用。"""
    pid = os.fork()
    if pid == 0:
        try:
            r = libc.unshare(CLONE_NEWUSER | CLONE_NEWNS)
            os._exit(0 if r == 0 else 1)
        except Exception:  # noqa: BLE001
            os._exit(1)
    try:
        _, status = os.waitpid(pid, 0)
    except ChildProcessError:
        return False
    return (status == 0)


def _write_id_maps() -> bool:
    uid = os.getuid()
    gid = os.getgid()
    ok = True
    try:
        with open("/proc/self/setgroups", "w") as f:
            f.write("deny")
    except OSError:
        pass
    try:
        with open("/proc/self/uid_map", "w") as f:
            f.write(f"0 {uid} 1")
    except OSError:
        ok = False
    try:
        with open("/proc/self/gid_map", "w") as f:
            f.write(f"0 {gid} 1")
    except OSError:
        ok = False
    return ok


def apply_minimal_namespace(sandbox_root: str | None = None,
                            make_proc: bool = True) -> dict[str, Any]:
    """在當前進程套用最小 namespace（user + mount）。失敗回報，不拋例外。

    必須在 fork 後、exec 前呼叫。呼叫後進程進入獨立 mount namespace，
    後續 mount 不影響 host。
    """
    if not namespace_available():
        return {"ok": False, "available": False, "reason": "namespace not available"}
    try:
        r = libc.unshare(CLONE_NEWUSER | CLONE_NEWNS)
        if r != 0:
            err = ctypes.get_errno()
            return {"ok": False, "available": True,
                    "reason": f"unshare failed: {os.strerror(err)}"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "available": True, "reason": f"unshare exception: {e}"}

    maps_ok = _write_id_maps()

    # make root mount private (best effort) so propagation doesn't leak
    try:
        libc.mount(b"none", b"/", None, MS_REC | MS_PRIVATE, None)
    except Exception:  # noqa: BLE001
        pass

    proc_mounted = False
    if make_proc:
        try:
            # ensure /proc exists
            os.makedirs("/proc", exist_ok=True)
            r = libc.mount(b"proc", b"/proc", b"proc", 0, None)
            proc_mounted = (r == 0)
        except Exception:  # noqa: BLE001
            proc_mounted = False

    return {
        "ok": True,
        "available": True,
        "maps_ok": maps_ok,
        "proc_mounted": proc_mounted,
        "reason": "applied",
        "sandbox_root": sandbox_root,
    }


def namespace_status() -> dict[str, Any]:
    return {
        "available": namespace_available(),
        "constants": {
            "CLONE_NEWUSER": CLONE_NEWUSER,
            "CLONE_NEWNS": CLONE_NEWNS,
            "CLONE_NEWPID": CLONE_NEWPID,
            "CLONE_NEWNET": CLONE_NEWNET,
        },
    }


__all__ = ["namespace_available", "apply_minimal_namespace",
           "namespace_status", "CLONE_NEWUSER", "CLONE_NEWNS",
           "CLONE_NEWPID", "CLONE_NEWNET", "CLONE_NEWIPC", "CLONE_NEWUTS"]