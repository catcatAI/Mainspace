import pytest
from runtime.contract.gate import (
    GateCall, GateResult, pack_gate_call, unpack_gate_call,
    pack_gate_result, unpack_gate_result, MAX_DESC, MAX_IOVEC,
    validate_desc_count, validate_iovec_count,
)


def test_gate_call_roundtrip():
    gc = GateCall(gate_id=1, method=2, flags=3, args=[10, 20, 30, 40],
                  arg_block=5, cookie=99, persona_tag=7)
    b = pack_gate_call(gc)
    gc2 = unpack_gate_call(b)
    assert gc2.gate_id == 1
    assert gc2.method == 2
    assert gc2.args == [10, 20, 30, 40]
    assert gc2.cookie == 99


def test_gate_result_roundtrip():
    gr = GateResult(status=0, trap_class=0, out_len=123, handle_out=456,
                    policy_id=7, aux=8)
    b = pack_gate_result(gr)
    gr2 = unpack_gate_result(b)
    assert gr2.ok
    assert gr2.out_len == 123
    assert gr2.handle_out == 456


def test_gate_call_args_len():
    with pytest.raises(ValueError):
        GateCall(args=[1, 2, 3])


def test_limits():
    with pytest.raises(ValueError):
        validate_desc_count(MAX_DESC + 1)
    with pytest.raises(ValueError):
        validate_iovec_count(MAX_IOVEC + 1)
