from runtime.contract.gate import GateCall
from runtime.contract.errors import MsError, code_of
from runtime.mainspace import Mainspace
from runtime.services.mem import MemService, GATE_MEM, ALLOC, MAP, WRITE, READ, FREE


def setup():
    ms = Mainspace()
    mem = MemService()
    ms.register_service(GATE_MEM, mem.make_handler(ms))
    job = ms.create_job("job1")
    return ms, job


def test_alloc_write_read_free():
    ms, job = setup()
    r = ms.gate(GateCall(gate_id=GATE_MEM, method=ALLOC, args=[32, 0, 0, 0]), job_id=job)
    assert r.ok
    h = r.handle_out
    w = ms.gate(GateCall(gate_id=GATE_MEM, method=WRITE, args=[h, 0, 0, 0], payload=b"abc"), job_id=job)
    assert w.ok
    rd = ms.gate(GateCall(gate_id=GATE_MEM, method=READ, args=[h, 0, 3, 0]), job_id=job)
    assert rd.ok and rd.payload == b"abc"
    f = ms.gate(GateCall(gate_id=GATE_MEM, method=FREE, args=[h, 0, 0, 0]), job_id=job)
    assert f.ok
    rd2 = ms.gate(GateCall(gate_id=GATE_MEM, method=READ, args=[h, 0, 3, 0]), job_id=job)
    assert rd2.status == code_of(MsError.MS_E_STALE_HANDLE)


def test_map_and_oom():
    ms, job = setup()
    r = ms.gate(GateCall(gate_id=GATE_MEM, method=ALLOC, args=[16, 0, 0, 0]), job_id=job)
    h = r.handle_out
    m = ms.gate(GateCall(gate_id=GATE_MEM, method=MAP, args=[h, 0, 0, 0]), job_id=job)
    assert m.ok and m.aux > 0
    # request too big
    big = ms.gate(GateCall(gate_id=GATE_MEM, method=ALLOC, args=[1024 * 1024 * 1024, 0, 0, 0]), job_id=job)
    assert big.status == code_of(MsError.MS_E_NOMEM)
