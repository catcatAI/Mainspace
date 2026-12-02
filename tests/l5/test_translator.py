import os
from pathlib import Path

from runtime.mainspace import Mainspace
from runtime.services.fs import FsService, GATE_FS
from runtime.l5.supervisor import L5Supervisor
from runtime.l5.translator import Translator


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
    trans = Translator(ms, job_id=job)
    sup = L5Supervisor(translator=trans)
    status = sup.run(["/tmp/testfile"])
    assert os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0
    p = sandbox / "tmp" / "l5test.txt"
    assert p.exists()
    assert p.read_text() == "hello from C guest"