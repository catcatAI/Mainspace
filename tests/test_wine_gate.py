import tempfile
from pathlib import Path

from runtime.mainspace.manager import Mainspace
from runtime.services.fs import FsService, GATE_FS, F_READ, F_WRITE, F_CREATE, OPEN, READ, WRITE, CLOSE, SEEK
from runtime.services.mem import MemService, GATE_MEM
from runtime.contract.gate import GateCall
from runtime.wine import WineGateBridge, NtdllBridge


def _setup():
    ms = Mainspace()
    d = Path(tempfile.mkdtemp())
    fs = FsService(d)
    ms.register_service(GATE_FS, fs.make_handler(ms))
    mem = MemService()
    ms.register_service(GATE_MEM, mem.make_handler(ms))
    job = ms.create_job("winejob")
    return ms, job, d


def test_dispatch_create_write_read_close():
    ms, job, d = _setup()
    bridge = WineGateBridge()
    assert bridge.has("NtCreateFile")
    r = bridge.dispatch("NtCreateFile", ms, job,
                        args=[F_READ | F_WRITE | F_CREATE, 0, 0, 0],
                        payload=b"demo.txt")
    assert r["ok"] is True
    h = r["handle_out"]
    w = bridge.dispatch("NtWriteFile", ms, job, args=[h, 0, 0, 0],
                        payload=b"hello wine")
    assert w["ok"] is True
    assert w["aux"] == 10
    # seek to 0
    ms.gate(GateCall(gate_id=GATE_FS, method=SEEK, args=[h, 0, 0, 0]), job_id=job)
    rd = bridge.dispatch("NtReadFile", ms, job, args=[h, 100, 0, 0])
    assert rd["ok"] is True
    assert rd["payload"] == b"hello wine"
    cl = bridge.dispatch("NtClose", ms, job, args=[h, 0, 0, 0])
    assert cl["ok"] is True


def test_dispatch_mem_alloc():
    ms, job, d = _setup()
    bridge = WineGateBridge()
    r = bridge.dispatch("NtAllocateVirtualMemory", ms, job, args=[4096, 0, 0, 0])
    assert r["ok"] is True
    assert r["handle_out"] != 0
    assert r["gate"] == "mem"
    assert r["method"] == "ALLOC"


def test_dispatch_unknown():
    ms, job, d = _setup()
    bridge = WineGateBridge()
    r = bridge.dispatch("NtTotallyFake", ms, job, args=[0, 0, 0, 0])
    assert r["ok"] is False
    assert "unknown" in r["error"]


def test_dispatch_log():
    ms, job, d = _setup()
    bridge = WineGateBridge()
    bridge.dispatch("NtClose", ms, job, args=[999, 0, 0, 0])
    assert len(bridge.dispatch_log()) >= 1


def test_ntdllbridge_default():
    b = NtdllBridge()
    assert b.has("NtCreateFile")
    assert b.resolve("NtCreateFile") == ("fs", "OPEN")