import tempfile, json
from pathlib import Path

from runtime.contract.gate import GateCall
from runtime.contract.errors import MsError, code_of
from runtime.mainspace import Mainspace
from runtime.services.fs import FsService, GATE_FS, OPEN, READ, WRITE, STAT, CLOSE, SEEK, F_READ, F_WRITE, F_CREATE


def setup():
    tmp = Path(tempfile.mkdtemp())
    ms = Mainspace()
    fs = FsService(tmp)
    ms.register_service(GATE_FS, fs.make_handler(ms))
    job = ms.create_job("job1")
    return ms, job, tmp


def test_open_write_read_close():
    ms, job, tmp = setup()
    # create
    r = ms.gate(GateCall(gate_id=GATE_FS, method=OPEN, args=[F_READ | F_WRITE | F_CREATE, 0, 0, 0],
                         payload=b"hello.txt"), job_id=job)
    assert r.ok, r.status
    h = r.handle_out
    # write
    w = ms.gate(GateCall(gate_id=GATE_FS, method=WRITE, args=[h, 0, 0, 0], payload=b"hello world"), job_id=job)
    assert w.ok and w.aux == 11
    # seek to start then read
    ms.gate(GateCall(gate_id=GATE_FS, method=SEEK, args=[h, 0, 0, 0]), job_id=job)
    rd = ms.gate(GateCall(gate_id=GATE_FS, method=READ, args=[h, 100, 0, 0]), job_id=job)
    assert rd.ok
    assert rd.payload == b"hello world"
    # close
    c = ms.gate(GateCall(gate_id=GATE_FS, method=CLOSE, args=[h, 0, 0, 0]), job_id=job)
    assert c.ok
    # stale after close
    rd2 = ms.gate(GateCall(gate_id=GATE_FS, method=READ, args=[h, 100, 0, 0]), job_id=job)
    assert rd2.status == code_of(MsError.MS_E_STALE_HANDLE)


def test_stat_and_path_confinement():
    ms, job, tmp = setup()
    # stat missing -> IO
    st = ms.gate(GateCall(gate_id=GATE_FS, method=STAT, args=[0,0,0,0], payload=b"nope.txt"), job_id=job)
    assert st.status == code_of(MsError.MS_E_IO)
    # create file
    ms.gate(GateCall(gate_id=GATE_FS, method=OPEN, args=[F_READ | F_WRITE | F_CREATE, 0, 0, 0],
                    payload=b"a.txt"), job_id=job)
    (tmp / "a.txt").write_bytes(b"abc")
    st2 = ms.gate(GateCall(gate_id=GATE_FS, method=STAT, args=[0,0,0,0], payload=b"a.txt"), job_id=job)
    assert st2.ok
    info = json.loads(st2.payload)
    assert info["size"] == 3
    # path traversal rejected
    st3 = ms.gate(GateCall(gate_id=GATE_FS, method=STAT, args=[0,0,0,0], payload=b"../etc/passwd"), job_id=job)
    assert st3.status == code_of(MsError.MS_E_POLICY)


def test_rights_denied():
    ms, job, tmp = setup()
    r = ms.gate(GateCall(gate_id=GATE_FS, method=OPEN, args=[F_READ | F_CREATE, 0, 0, 0],
                         payload=b"r.txt"), job_id=job)
    h = r.handle_out
    w = ms.gate(GateCall(gate_id=GATE_FS, method=WRITE, args=[h, 0, 0, 0], payload=b"x"), job_id=job)
    assert w.status == code_of(MsError.MS_E_RIGHTS)
    ms.gate(GateCall(gate_id=GATE_FS, method=CLOSE, args=[h, 0, 0, 0]), job_id=job)
