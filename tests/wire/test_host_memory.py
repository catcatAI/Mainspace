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
    host._handle_conn(conn)
    assert conn.closed
    assert not conn.sent
    assert conn not in host._conns


def test_wire_host_stop_joins_tracked_memory_connection_worker():
    import threading

    class BlockingMemorySocket(MemorySocket):
        def __init__(self):
            super().__init__(b"")
            self.entered = threading.Event()
            self.closed_event = threading.Event()

        def recv(self, size: int) -> bytes:
            self.entered.set()
            self.closed_event.wait(1.0)
            return b""

        def shutdown(self, _how):
            self.closed_event.set()

        def close(self):
            self.closed = True
            self.closed_event.set()

    conn = BlockingMemorySocket()
    host = WireHost(FakeMainspace(), "unused-memory-path", job_id="job")
    worker = threading.Thread(target=host._handle_conn, args=(conn,), daemon=True)
    with host._conns_lock:
        host._workers.add(worker)
    worker.start()
    assert conn.entered.wait(0.5)

    assert host.stop(timeout_s=0.5) is True
    assert not worker.is_alive()
    assert worker not in host._workers
    assert conn.closed


def test_wire_host_stop_reports_worker_that_exceeds_deadline():
    import threading

    class SlowMemorySocket(MemorySocket):
        def __init__(self):
            super().__init__(b"")
            self.entered = threading.Event()
            self.release_recv = threading.Event()

        def recv(self, size: int) -> bytes:
            self.entered.set()
            self.release_recv.wait(1.0)
            return b""

        def shutdown(self, _how):
            return None

        def close(self):
            self.closed = True

    conn = SlowMemorySocket()
    host = WireHost(FakeMainspace(), "unused-memory-path", job_id="job")
    worker = threading.Thread(target=host._handle_conn, args=(conn,), daemon=True)
    with host._conns_lock:
        host._workers.add(worker)
    worker.start()
    assert conn.entered.wait(0.5)

    assert host.stop(timeout_s=0.01) is False
    assert worker.is_alive()
    conn.release_recv.set()
    worker.join(timeout=0.5)
    assert not worker.is_alive()
    assert host.stop(timeout_s=0.5) is True


def test_wire_host_registers_connection_before_worker_can_be_joined():
    import threading

    class BlockingMemorySocket(MemorySocket):
        def __init__(self):
            super().__init__(b"")
            self.entered = threading.Event()
            self.closed_event = threading.Event()

        def recv(self, size: int) -> bytes:
            self.entered.set()
            self.closed_event.wait(1.0)
            return b""

        def shutdown(self, _how):
            self.closed_event.set()

        def close(self):
            self.closed = True
            self.closed_event.set()

    class MemoryListener:
        def __init__(self, conn):
            self.conn = conn
            self.accepted = False
            self.closed = threading.Event()

        def accept(self):
            if not self.accepted:
                self.accepted = True
                return self.conn, None
            self.closed.wait(1.0)
            raise OSError("listener closed")

        def close(self):
            self.closed.set()

    conn = BlockingMemorySocket()
    host = WireHost(FakeMainspace(), "unused-memory-path", job_id="job")
    host._sock = MemoryListener(conn)
    host._thread = threading.Thread(target=host._serve, daemon=True)
    host._thread.start()
    assert conn.entered.wait(0.5)

    assert conn in host._conns
    assert len(host._workers) == 1
    assert host.stop(timeout_s=0.5) is True
    assert not host._workers
    assert not host._conns
    assert conn.closed


def test_wire_host_connection_admission_is_bounded_with_fake_listener():
    import threading

    class BlockingMemorySocket(MemorySocket):
        def __init__(self):
            super().__init__(b"")
            self.entered = threading.Event()
            self.release_recv = threading.Event()

        def recv(self, size: int) -> bytes:
            self.entered.set()
            self.release_recv.wait(1.0)
            return b""

        def shutdown(self, _how):
            self.release_recv.set()

    class FakeListener:
        def __init__(self, connections):
            self.connections = list(connections)
            self.closed = False

        def accept(self):
            if self.connections:
                return self.connections.pop(0), None
            raise OSError("fake listener exhausted")

        def close(self):
            self.closed = True

    first = BlockingMemorySocket()
    rejected = MemorySocket(b"")
    host = WireHost(FakeMainspace(), "unused-memory-path", max_connections=1)
    listener = FakeListener([first, rejected])
    host._sock = listener
    host._serve()

    assert first.entered.wait(0.5)
    assert host.rejected_connections == 1
    assert rejected.closed
    assert len(host._workers) == 1

    assert host.stop(timeout_s=0.5) is True
    assert listener.closed
    assert not host._workers


def test_wire_host_rejects_invalid_connection_budgets():
    for max_connections in (0, -1, True, 129):
        with pytest.raises(ValueError, match="max_connections"):
            WireHost(FakeMainspace(), "unused-memory-path",
                     max_connections=max_connections)
    for timeout in (0, -1, True, float("inf"), 301):
        with pytest.raises(ValueError, match="frame_timeout_s"):
            WireHost(FakeMainspace(), "unused-memory-path",
                     frame_timeout_s=timeout)
