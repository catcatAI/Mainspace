from runtime.contract.gate import GateCall, GateResult
from runtime.contract.errors import MsError, code_of
from runtime.contract.handle import HandleState
from runtime.mainspace import Mainspace, ObjectType, Namespace
from runtime.services.objects import GATE_OBJECT, METHOD_OPEN, METHOD_CLOSE, METHOD_LOOKUP, make_handler


def setup_ms():
    ms = Mainspace()
    ms.register_service(GATE_OBJECT, make_handler(ms))
    return ms


def test_open_returns_handle():
    ms = setup_ms()
    job = ms.create_job("job1")
    r = ms.gate(GateCall(gate_id=GATE_OBJECT, method=METHOD_OPEN, args=[0, 0, 0, 0]), job_id=job)
    assert r.ok
    assert r.handle_out != 0


def test_close_and_stale():
    ms = setup_ms()
    job = ms.create_job("job1")
    r = ms.gate(GateCall(gate_id=GATE_OBJECT, method=METHOD_OPEN, args=[0, 0, 0, 0]), job_id=job)
    h = r.handle_out
    r2 = ms.gate(GateCall(gate_id=GATE_OBJECT, method=METHOD_CLOSE, args=[h, 0, 0, 0]), job_id=job)
    assert r2.ok
    r3 = ms.gate(GateCall(gate_id=GATE_OBJECT, method=METHOD_LOOKUP, args=[h, 0, 0, 0]), job_id=job)
    assert r3.status == code_of(MsError.MS_E_STALE_HANDLE)


def test_notsup_gate():
    ms = setup_ms()
    ms.create_job("job1")
    r = ms.gate(GateCall(gate_id=999, method=0), job_id="job1")
    assert r.status == code_of(MsError.MS_E_NOTSUP)
