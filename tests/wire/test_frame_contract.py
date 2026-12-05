"""Pure-memory framing tests; deliberately do not create sockets."""

import struct

import pytest

from runtime.contract.gate import GateCall, GateResult
from runtime.wire.framing import (
    frame_gate_call, unframe_gate_call, frame_gate_result, unframe_gate_result,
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
