from runtime.contract.gate import GateCall
from runtime.contract.errors import MsError, code_of
from runtime.mainspace import Mainspace
from runtime.mainspace.objects import ObjectType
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


def test_mem_write_rejects_invalid_offsets_without_mutating_buffer_or_accounting():
    ms, job = setup()
    allocated = ms.gate(GateCall(gate_id=GATE_MEM, method=ALLOC,
                                 args=[8, 0, 0, 0]), job_id=job)
    handle = allocated.handle_out
    baseline = ms.gate(GateCall(gate_id=GATE_MEM, method=WRITE,
                                args=[handle, 0, 0, 0], payload=b"seed"), job_id=job)
    assert baseline.ok
    obj_id = ms.handle_tables[job].inspect(handle).object_ref
    obj = ms.get_object(obj_id)
    slot = obj.data["slot"]
    service = ms.object_finalizers[ObjectType.SHM].__self__
    original = bytes(service.slots[slot])
    original_length = len(service.slots[slot])
    original_used = service.used

    for offset in (-1, True, 1.5):
        result = ms.gate(GateCall(gate_id=GATE_MEM, method=WRITE,
                                  args=[handle, offset, 0, 0], payload=b"X"), job_id=job)
        assert result.status == code_of(MsError.MS_E_NOSPACE)
        assert bytes(service.slots[slot]) == original
        assert len(service.slots[slot]) == original_length
        assert service.used == original_used

    too_far = ms.gate(GateCall(gate_id=GATE_MEM, method=WRITE,
                               args=[handle, 8, 0, 0], payload=b"X"), job_id=job)
    assert too_far.status == code_of(MsError.MS_E_NOSPACE)
    assert bytes(service.slots[slot]) == original
    assert len(service.slots[slot]) == original_length
    assert service.used == original_used

    empty_at_end = ms.gate(GateCall(gate_id=GATE_MEM, method=WRITE,
                                    args=[handle, 8, 0, 0], payload=b""), job_id=job)
    assert empty_at_end.ok
    assert bytes(service.slots[slot]) == original
    assert service.used == original_used


def test_mem_read_rejects_invalid_ranges_and_preserves_zero_length_default():
    ms, job = setup()
    allocated = ms.gate(GateCall(gate_id=GATE_MEM, method=ALLOC,
                                 args=[8, 0, 0, 0]), job_id=job)
    handle = allocated.handle_out
    service = ms.object_finalizers[ObjectType.SHM].__self__
    slot = allocated.aux
    service.slots[slot][:] = b"12345678"

    for offset in (-1, True, 1.5):
        result = ms.gate(GateCall(gate_id=GATE_MEM, method=READ,
                                  args=[handle, offset, 4, 0]), job_id=job)
        assert result.status == code_of(MsError.MS_E_NOSPACE)

    for max_len in (-1, True, 1.5):
        result = ms.gate(GateCall(gate_id=GATE_MEM, method=READ,
                                  args=[handle, 0, max_len, 0]), job_id=job)
        assert result.status == code_of(MsError.MS_E_NOSPACE)

    default_len = ms.gate(GateCall(gate_id=GATE_MEM, method=READ,
                                   args=[handle, 0, 0, 0]), job_id=job)
    assert default_len.ok and default_len.payload == b"12345678"

    past_end = ms.gate(GateCall(gate_id=GATE_MEM, method=READ,
                                args=[handle, 9, 4, 0]), job_id=job)
    assert past_end.ok and past_end.payload == b""
