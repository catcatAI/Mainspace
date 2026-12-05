"""WireHost dispatch contract using an in-memory socket double only."""

import pytest

from runtime.contract.gate import GateCall, GateResult
from runtime.wire.framing import frame_gate_call, unframe_gate_result
from runtime.wire.host import WireHost


class MemorySocket:
    def __init__(self, incoming: bytes):
        self.incoming = bytearray(incoming)
        self.sent = bytearray()
        self.closed = False

    def recv(self, size: int) -> bytes:
        if not self.incoming:
            return b""
        chunk = bytes(self.incoming[:size])
        del self.incoming[:size]
        return chunk

    def send(self, data: bytes) -> int:
        self.sent.extend(data)
        return len(data)

    def close(self) -> None:
        self.closed = True


class FakeMainspace:
    def __init__(self):
        self.calls = []

    def gate(self, call, *, job_id):
        self.calls.append((call, job_id))
        return GateResult(status=0, aux=call.args[0], payload=b"memory-reply")


def test_wire_host_dispatches_one_frame_with_bound_job_and_closes_memory_connection():
    call = GateCall(gate_id=2, method=3, args=[41, 0, 0, 0], payload=b"request")
    conn = MemorySocket(frame_gate_call(call))
    mainspace = FakeMainspace()
    host = WireHost(mainspace, "unused-memory-path", job_id="job-bound")

    host._handle_conn(conn)

    assert len(mainspace.calls) == 1
    received_call, received_job = mainspace.calls[0]
    assert received_call == call
    assert received_job == "job-bound"
    response = unframe_gate_result(bytes(conn.sent))
    assert response == GateResult(status=0, aux=41, payload=b"memory-reply")
    assert conn.closed
    assert conn not in host._conns


def test_wire_host_closes_memory_connection_when_frame_is_malformed():
    conn = MemorySocket(b"\x01\x00\x00\x00\x00")
    host = WireHost(FakeMainspace(), "unused-memory-path", job_id="job")
    with pytest.raises(ValueError):
        host._handle_conn(conn)
    assert conn.closed
    assert not conn.sent
    assert conn not in host._conns
