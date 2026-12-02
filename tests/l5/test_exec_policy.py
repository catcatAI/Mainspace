"""execve/execveat 路徑邊界策略測試（第一階段）。

exec 不得成為繞過 open 路徑策略的側門：
- 系統前綴 → 允許（核心真實解析）
- 已在 sandbox 內 → 允許
- 逃逸 / 需要改寫路徑 → 以 EACCES 拒絕（fail-closed）
- 相對路徑 → 允許（核心 cwd 解析；L5 不知 tracee cwd）
"""

import ctypes
import os

from runtime.l5.policy import classify_exec
from runtime.mainspace import Mainspace
from runtime.l5.translator import Translator


def _addr(text: bytes):
    buf = ctypes.create_string_buffer(text)
    return buf, ctypes.cast(buf, ctypes.c_void_p).value


def test_exec_system_prefix_allowed():
    allow, _ = classify_exec("/bin/sh", sandbox_root="/tmp/sb")
    assert allow is True


def test_exec_relative_allowed():
    allow, _ = classify_exec("./script.sh", sandbox_root="/tmp/sb")
    assert allow is True


def test_exec_inside_sandbox_allowed():
    allow, _ = classify_exec("/tmp/sb/bin/tool", sandbox_root="/tmp/sb")
    assert allow is True


def test_exec_outside_sandbox_denied():
    allow, reason = classify_exec("/data/evil", sandbox_root="/tmp/sb")
    assert allow is False
    assert "fail-closed" in reason


def test_exec_traversal_escape_denied():
    allow, _ = classify_exec("/data/../../etc/shadow", sandbox_root="/tmp/sb")
    assert allow is False


def test_exec_empty_allowed():
    assert classify_exec("", sandbox_root="/tmp/sb")[0] is True
    assert classify_exec(None, sandbox_root="/tmp/sb")[0] is True


def test_exec_no_sandbox_non_system_allowed():
    # 無 sandbox：REMAP 回原路徑，resolved == path → 允許
    allow, _ = classify_exec("/data/tool", sandbox_root=None)
    assert allow is True


def test_translator_execve_denies_outside_sandbox(tmp_path):
    ms = Mainspace()
    trans = Translator(ms, job_id="exec", sandbox_root=str(tmp_path))
    buf, addr = _addr(b"/data/evil\x00")
    allow_real, retval, err, completed = trans.handle_execve(os.getpid(), [addr, 0, 0])
    # /data/evil 不存在 → os.open 失敗 → ENOENT (2)，fail-closed
    assert allow_real is False
    assert retval == 0 and err == 2 and completed is False


def test_translator_execve_allows_passthrough(tmp_path):
    ms = Mainspace()
    trans = Translator(ms, job_id="exec", sandbox_root=str(tmp_path))
    buf, addr = _addr(b"/bin/sh\x00")
    allow_real, retval, err, completed = trans.handle_execve(os.getpid(), [addr, 0, 0])
    assert allow_real is True
    assert completed is False


def test_translator_execveat_allows_exec_by_fd(tmp_path):
    ms = Mainspace()
    trans = Translator(ms, job_id="exec", sandbox_root=str(tmp_path))
    buf, addr = _addr(b"/data/evil\x00")
    # 絕對路徑時 dirfd 不參與解析：sandbox 外的絕對路徑仍拒絕（fail-closed）
    allow_real, _, err, completed = trans.handle_execveat(os.getpid(), [9999, addr, 0, 0, 0])
    assert allow_real is False and err == 2 and completed is False
    # 絕對路徑 + 系統前綴：交回核心
    buf_ok, addr_ok = _addr(b"/bin/sh\x00")
    allow_ok, _, _, _ = trans.handle_execveat(os.getpid(), [9999, addr_ok, 0, 0, 0])
    assert allow_ok is True
    # AT_EMPTY_PATH（空路徑）：交回核心
    buf2, addr2 = _addr(b"\x00")
    allow_real2, _, _, _ = trans.handle_execveat(os.getpid(), [-100, addr2, 0, 0, 0x1000])
    assert allow_real2 is True
    # AT_FDCWD + 逃逸路徑：拒絕
    allow_real3, _, err3, _ = trans.handle_execveat(os.getpid(), [-100, addr, 0, 0, 0])
    assert allow_real3 is False and err3 == 2

