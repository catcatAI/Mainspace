import os
import shutil
import subprocess
from pathlib import Path

import pytest

from runtime.mainspace import Mainspace
from runtime.services.fs import FsService, GATE_FS
from runtime.l5.supervisor import L5Supervisor
from runtime.l5.translator import Translator


EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def _build_c_guest() -> str:
    """編譯真實 C 客體到 /tmp（每次測試自足，不依賴先前手動編譯產物）。"""
    cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if cc is None:
        pytest.skip("no C compiler available")
    out = "/tmp/ms_c_guest"
    src = str(EXAMPLES / "c_guest.c")
    proc = subprocess.run([cc, "-O0", "-o", out, src], capture_output=True, text=True)
    if proc.returncode != 0:
        pytest.skip(f"failed to build C guest: {proc.stderr.strip()}")
    return out


def test_c_guest_runs_through_mainspace():
    os.environ.pop("LD_LIBRARY_PATH", None)
    sandbox = Path("/tmp/l5_sandbox_test")
    sandbox.mkdir(parents=True, exist_ok=True)
    for p in sandbox.rglob("*"):
        if p.is_file():
            p.unlink()
    ms = Mainspace()
    fs = FsService(sandbox)
    ms.register_service(GATE_FS, fs.make_handler(ms))
    job = ms.create_job("guest")
    trans = Translator(ms, job_id=job, sandbox_root=str(sandbox))
    guest = _build_c_guest()
    try:
        os.unlink("/tmp/l5test.txt")
    except FileNotFoundError:
        pass
    sup = L5Supervisor(translator=trans)
    status = sup.run([guest])
    assert os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0
    # With ADDFD+passthrough model, /tmp is a passthrough path so the guest
    # writes to the real /tmp/l5test.txt via real fds from the kernel.
    p = Path("/tmp/l5test.txt")
    assert p.exists()
    assert p.read_text() == "hello from C guest"