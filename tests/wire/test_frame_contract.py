"""Pure-memory framing tests; deliberately do not create sockets."""

import struct

import pytest

from runtime.contract.gate import GateCall, GateResult
from runtime.wire.framing import (
    MAX_FRAME_BODY_BYTES, MAX_FRAME_PAYLOAD_BYTES,
    frame_gate_call, unframe_gate_call, frame_gate_result, unframe_gate_result,
    recv_frame, send_frame,
)


def test_gate_call_frame_roundtrip_and_length_prefix_are_stable():
    call = GateCall(gate_id=2, method=3, args=[1, 2, 3, 4], payload=b"payload")
    frame = frame_gate_call(call)
    (total,) = struct.unpack("<I", frame[:4])
    assert total == len(frame) - 4
    assert unframe_gate_call(frame) == call


def test_gate_result_frame_roundtrip_and_length_prefix_are_stable():
    result = GateResult(status=5, out_len=7, handle_out=11, aux=13, payload=b"reply")
    frame = frame_gate_result(result)
    (total,) = struct.unpack("<I", frame[:4])
    assert total == len(frame) - 4
    assert unframe_gate_result(frame) == result


@pytest.mark.parametrize("unframe, frame", [
    (unframe_gate_call, frame_gate_call(GateCall(payload=b"abc"))),
    (unframe_gate_result, frame_gate_result(GateResult(payload=b"abc"))),
])
def test_frame_rejects_trailing_bytes_and_inconsistent_payload_length(unframe, frame):
    with pytest.raises(ValueError, match="frame length mismatch"):
        unframe(frame + b"trailing")

    broken_payload_length = bytearray(frame)
    # Fixed body is followed by a u32 payload length; the final payload is 3 bytes.
    fixed_size = 72 if unframe is unframe_gate_call else 40
    broken_payload_length[4 + fixed_size:8 + fixed_size] = struct.pack("<I", 2)
    with pytest.raises(ValueError, match="payload length mismatch"):
        unframe(bytes(broken_payload_length))


@pytest.mark.parametrize("unframe, frame", [
    (unframe_gate_call, frame_gate_call(GateCall(payload=b"x"))),
    (unframe_gate_result, frame_gate_result(GateResult(payload=b"x"))),
])
def test_frame_rejects_truncated_and_understated_bodies(unframe, frame):
    with pytest.raises(ValueError, match="incomplete frame"):
        unframe(frame[:-1])
    shorter = bytearray(frame)
    shorter[:4] = struct.pack("<I", len(frame) - 5)
    with pytest.raises(ValueError, match="frame length mismatch"):
        unframe(bytes(shorter))


class PrefixOnlySocket:
    def __init__(self, prefix: bytes):
        self.prefix = bytearray(prefix)
        self.recv_calls = 0
        self.sent = bytearray()

    def recv(self, size: int) -> bytes:
        self.recv_calls += 1
        if not self.prefix:
            return b""
        chunk = bytes(self.prefix[:size])
        del self.prefix[:size]
        return chunk

    def send(self, data: bytes) -> int:
        self.sent.extend(data)
        return len(data)


def test_frame_payload_exact_maximum_is_accepted_for_call_and_result():
    payload = b"x" * MAX_FRAME_PAYLOAD_BYTES
    call = GateCall(payload=payload)
    call_frame = frame_gate_call(call)
    assert len(call_frame) - 4 == MAX_FRAME_BODY_BYTES
    assert unframe_gate_call(call_frame) == call

    result = GateResult(payload=payload)
    result_frame = frame_gate_result(result)
    assert len(result_frame) - 4 <= MAX_FRAME_BODY_BYTES
    assert unframe_gate_result(result_frame) == result


def test_frame_builders_reject_payload_over_maximum():
    payload = b"x" * (MAX_FRAME_PAYLOAD_BYTES + 1)
    with pytest.raises(ValueError, match="payload exceeds maximum"):
        frame_gate_call(GateCall(payload=payload))
    with pytest.raises(ValueError, match="payload exceeds maximum"):
        frame_gate_result(GateResult(payload=payload))


def test_oversized_frame_prefix_is_rejected_before_body_read():
    sock = PrefixOnlySocket(struct.pack("<I", MAX_FRAME_BODY_BYTES + 1))
    with pytest.raises(ValueError, match="frame exceeds maximum"):
        recv_frame(sock)
    assert sock.recv_calls == 1


def test_unframe_rejects_oversized_prefix_before_body_parse():
    prefix_only = struct.pack("<I", MAX_FRAME_BODY_BYTES + 1)
    with pytest.raises(ValueError, match="frame exceeds maximum"):
        unframe_gate_call(prefix_only)
    with pytest.raises(ValueError, match="frame exceeds maximum"):
        unframe_gate_result(prefix_only)


def test_send_frame_rejects_oversized_or_mismatched_frame_before_send():
    sock = PrefixOnlySocket(b"")
    oversized = struct.pack("<I", MAX_FRAME_BODY_BYTES + 1)
    with pytest.raises(ValueError, match="frame exceeds maximum"):
        send_frame(sock, oversized)
    assert not sock.sent

    mismatch = struct.pack("<I", 10) + b"short"
    with pytest.raises(ValueError, match="frame length mismatch"):
        send_frame(sock, mismatch)
    assert not sock.sent


def test_recv_frame_uses_one_absolute_deadline_across_partial_reads():
    class OneByteSocket:
        def __init__(self):
            self.data = bytearray(struct.pack("<I", 0))
            self.timeouts = []

        def settimeout(self, value):
            self.timeouts.append(value)

        def recv(self, size):
            if not self.data:
                return b""
            chunk = bytes(self.data[:1])
            del self.data[:1]
            return chunk

    sock = OneByteSocket()
    assert recv_frame(sock, timeout_s=1.0) == struct.pack("<I", 0)
    assert len(sock.timeouts) == 4
    assert all(value > 0 for value in sock.timeouts)
    assert sock.timeouts == sorted(sock.timeouts, reverse=True)


def test_recv_frame_timeout_expires_before_body_is_read():
    import socket

    class TimeoutAfterPrefixSocket:
        def __init__(self):
            self.calls = 0
            self.timeouts = []

        def settimeout(self, value):
            self.timeouts.append(value)

        def recv(self, size):
            self.calls += 1
            if self.calls == 1:
                return struct.pack("<I", 1)
            raise socket.timeout()

    sock = TimeoutAfterPrefixSocket()
    with pytest.raises(TimeoutError, match="deadline exceeded"):
        recv_frame(sock, timeout_s=1.0)
    assert sock.calls == 2
    assert len(sock.timeouts) == 2


def test_recv_frame_rejects_invalid_deadline_values():
    for timeout in (0, -1, True, float("inf"), float("nan")):
        with pytest.raises(ValueError, match="finite and positive"):
            recv_frame(PrefixOnlySocket(b""), timeout_s=timeout)
