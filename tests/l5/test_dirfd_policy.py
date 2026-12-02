"""dirfd 與 AT_EMPTY_PATH 路徑邊界測試（第一階段）。

- dirfd 指向允許區域（sandbox 內或系統前綴）→ 交回核心，語意不變。
- dirfd 指向非允許區域 → 拒絕（EACCES），避免以 `openat(dirfd, "x")` 繞過策略。
- 無法解析 dirfd（非路徑 fd）→ 交回核心（已知寬鬆點）。
- execveat 的 AT_EMPTY_PATH → 以 /proc/<pid>/fd 解析 fd 真實路徑再套 exec 規則。
"""

import ctypes
import os

from runtime.mainspace import Mainspace
from runtime.l5.translator import Translator


def _addr(text: bytes):
    buf = ctypes.create_string_buffer(text)
    return buf, ctypes.cast(buf, ctypes.c_void_p).value


def _translator(sandbox) -> Translator:
    return Translator(Mainspace(), job_id="dirfd", sandbox_root=str(sandbox))


def test_dirfd_inside_sandbox_allowed(tmp_path):
    (tmp_path / "sub").mkdir()
    fd = os.open(str(tmp_path / "sub"), os.O_RDONLY)
    try:
        trans = _translator(tmp_path)
        assert trans._dirfd_allowed(str(tmp_path / "sub")) is True
        buf, addr = _addr(b"x.txt\x00")
        allow_real, _, _, completed = trans.handle_openat(
            os.getpid(), [fd, addr, os.O_RDONLY, 0])
        assert allow_real is True and completed is False
    finally:
        os.close(fd)


def test_dirfd_outside_sandbox_denied(tmp_path):
    trans = _translator(tmp_path)
    # /srv 不在系統前綴、也不在 sandbox 內 → 拒絕
    assert trans._dirfd_allowed("/srv") is False
    assert trans._dirfd_allowed("/mnt/data") is False
    # 系統前綴一律放行
    assert trans._dirfd_allowed("/etc") is True
    assert trans._dirfd_allowed("/tmp") is True


def test_dirfd_unresolvable_passthrough(tmp_path):
    trans = _translator(tmp_path)
    buf, addr = _addr(b"x.txt\x00")
    # 不存在的 fd：不可解析 → 交回核心
    allow_real, _, _, completed = trans.handle_openat(
        os.getpid(), [9999, addr, os.O_RDONLY, 0])
    assert allow_real is True and completed is False


def test_newfstatat_dirfd_outside_denied(tmp_path):
    trans = _translator(tmp_path)
    fd = os.open("/srv", os.O_RDONLY) if os.path.isdir("/srv") else -1
    if fd < 0:
        # /srv 不存在時，直接用不可解析 fd 走 passthrough 分支
        buf, addr = _addr(b"x\x00")
        allow_real, _, _, _ = trans.handle_newfstatat(os.getpid(), [9999, addr, 0, 0])
        assert allow_real is True
        return
    try:
        buf, addr = _addr(b"x\x00")
        allow_real, _, err, _ = trans.handle_newfstatat(os.getpid(), [fd, addr, 0, 0])
        assert allow_real is False and err == 13
    finally:
        os.close(fd)


def test_execveat_empty_path_uses_fd_path(tmp_path):
    target = tmp_path / "prog"
    target.write_text("fake")
    fd = os.open(str(target), os.O_RDONLY)
    try:
        trans = _translator(tmp_path)
        buf, addr = _addr(b"\x00")
        # fd 在 sandbox 內 → 允許（核心以 fd 執行，不會逃逸）
        allow_real, _, _, _ = trans.handle_execveat(
            os.getpid(), [fd, addr, 0, 0, 0x1000])
        assert allow_real is True
    finally:
        os.close(fd)


def test_execveat_empty_path_denies_outside_fd(tmp_path):
    # /srv 若存在則測真 fd；否則用 /proc 路徑不可解析 → passthrough
    if not os.path.isdir("/srv"):
        trans = _translator(tmp_path)
        buf, addr = _addr(b"\x00")
        allow_real, _, _, _ = trans.handle_execveat(
            os.getpid(), [9999, addr, 0, 0, 0x1000])
        assert allow_real is True
        return
    fd = os.open("/srv", os.O_RDONLY)
    try:
        trans = _translator(tmp_path)
        buf, addr = _addr(b"\x00")
        allow_real, _, err, _ = trans.handle_execveat(
            os.getpid(), [fd, addr, 0, 0, 0x1000])
        assert allow_real is False and err == 13
    finally:
        os.close(fd)
