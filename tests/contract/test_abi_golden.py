"""Frozen B2 K01-K05 ABI compatibility fixtures.

Golden byte strings and numeric assignments are literals on purpose: deriving
expected values from the implementation would make these tests self-confirming.
Pure in-memory only; no host filesystem or kernel integration is exercised.
"""

from runtime.contract import (
    GateCall, GateResult, HandleState, HandleTable, MsError,
    RIGHT_READ, RIGHT_WRITE, pack_gate_call, unpack_gate_call,
    pack_gate_result, unpack_gate_result,
)
from runtime.contract.errors import code_of, from_code
from runtime.contract.gate import GATE_CALL_STRUCT, GATE_RESULT_STRUCT
from runtime.contract.handle import (
    RIGHT_EXEC, RIGHT_MAP, RIGHT_GRANT, RIGHT_SEND, RIGHT_WAIT,
    RIGHT_SIGNAL, RIGHT_ADMIN, RIGHT_PIN,
)
from runtime.contract.trap import MS_GATE_ABI_MAJOR, MS_GATE_ABI_MINOR
from runtime.mainspace import Mainspace, ObjectType, Namespace
from runtime.services.fs import (
    GATE_FS, OPEN as FS_OPEN, READ as FS_READ, WRITE as FS_WRITE,
    STAT as FS_STAT, CLOSE as FS_CLOSE, SEEK as FS_SEEK,
    FSTAT as FS_FSTAT, LISTDIR as FS_LISTDIR,
)
from runtime.services.objects import (
    GATE_OBJECT, METHOD_OPEN, METHOD_CLOSE, METHOD_LOOKUP,
    METHOD_OPEN_WITH_RIGHTS,
)
from runtime.services.mem import (
    GATE_MEM, ALLOC, MAP, UNMAP, FREE, WRITE, READ,
)


def test_k01_gate_call_and_result_match_frozen_little_endian_bytes():
    call = GateCall(
        abi_minor=1,
        gate_id=0x01020304,
        method=0x11121314,
        flags=0x21222324,
        args=[
            0x3132333435363738,
            0x4142434445464748,
            0x5152535455565758,
            0x6162636465666768,
        ],
        arg_block=0x7172737475767778,
        cookie=0x8182838485868788,
        persona_tag=0x9192939495969798,
    )
    expected_call = bytes.fromhex(
        "01000000040302011413121124232221"
        "38373635343332314847464544434241"
        "58575655545352516867666564636261"
        "78777675747372718887868584838281"
        "9897969594939291"
    )
    assert GATE_CALL_STRUCT.size == 72
    assert pack_gate_call(call) == expected_call
    decoded_call = unpack_gate_call(expected_call)
    assert decoded_call == call

    result = GateResult(
        status=-5,
        trap_class=6,
        out_len=0x0102030405060708,
        handle_out=0x1112131415161718,
        policy_id=0x2122232425262728,
        aux=0x3132333435363738,
    )
    expected_result = bytes.fromhex(
        "fbffffff060000000807060504030201"
        "18171615141312112827262524232221"
        "3837363534333231"
    )
    assert GATE_RESULT_STRUCT.size == 40
    assert pack_gate_result(result) == expected_result
    assert unpack_gate_result(expected_result) == result


def test_k01_abi_version_and_rejects_non_golden_lengths():
    assert (MS_GATE_ABI_MAJOR, MS_GATE_ABI_MINOR) == (2, 1)
    try:
        unpack_gate_call(b"\x00" * 71)
    except ValueError as exc:
        assert "size mismatch" in str(exc)
    else:
        raise AssertionError("short GateCall payload must be rejected")
    try:
        unpack_gate_result(b"\x00" * 39)
    except ValueError as exc:
        assert "size mismatch" in str(exc)
    else:
        raise AssertionError("short GateResult payload must be rejected")


def test_k02_gate_and_method_ids_are_frozen():
    assert GATE_FS == 1
    assert GATE_OBJECT == 2
    assert GATE_MEM == 3
    assert [FS_OPEN, FS_READ, FS_WRITE, FS_STAT, FS_CLOSE, FS_SEEK,
            FS_FSTAT, FS_LISTDIR] == list(range(8))
    assert [METHOD_OPEN, METHOD_CLOSE, METHOD_LOOKUP,
            METHOD_OPEN_WITH_RIGHTS] == [0, 1, 2, 3]
    assert [ALLOC, MAP, UNMAP, FREE, WRITE, READ] == list(range(6))


def test_k03_rights_bits_are_frozen():
    assert [
        RIGHT_READ, RIGHT_WRITE, RIGHT_EXEC, RIGHT_MAP, RIGHT_GRANT,
        RIGHT_SEND, RIGHT_WAIT, RIGHT_SIGNAL, RIGHT_ADMIN, RIGHT_PIN,
    ] == [1, 2, 4, 8, 16, 32, 64, 128, 256, 512]


def test_k04_every_existing_ms_error_numeric_value_is_frozen():
    expected = {
        "MS_E_BAD_HANDLE": 1,
        "MS_E_STALE_HANDLE": 2,
        "MS_E_REVOKING": 3,
        "MS_E_RIGHTS": 4,
        "MS_E_POLICY": 5,
        "MS_E_JOB_GONE": 6,
        "MS_E_NOSPACE": 7,
        "MS_E_QUOTA": 8,
        "MS_E_NOMEM": 9,
        "MS_E_TOO_MANY": 10,
        "MS_E_NOTSUP": 11,
        "MS_E_IO": 12,
        "MS_E_REENTRANT": 13,
        "MS_E_RESTART": 14,
        "MS_E_DEGRADED": 15,
        "MS_E_BUSY": 16,
        "MS_E_DEVICE_UNAVAILABLE": 17,
    }
    assert {error.name: error.code for error in MsError} == expected
    for name, code in expected.items():
        error = MsError[name]
        assert code_of(error) == code
        assert from_code(code) is error
    assert from_code(0) is None
    assert from_code(18) is None


def test_k05_legacy_imports_and_mainspace_call_shapes_remain_usable():
    # These are the historical public import paths used by existing callers.
    from runtime.contract import __all__ as contract_exports
    from runtime.mainspace import __all__ as mainspace_exports
    assert {
        "GateCall", "GateResult", "pack_gate_call", "unpack_gate_call",
        "pack_gate_result", "unpack_gate_result", "MsError",
        "HandleState", "HandleEntry", "HandleTable", "RIGHT_READ",
        "RIGHT_WRITE", "StickyCache",
    }.issubset(set(contract_exports))
    assert {"Mainspace", "MsObject", "ObjectType", "Namespace"}.issubset(
        set(mainspace_exports)
    )

    ms = Mainspace()
    job_id = ms.create_job("legacy-job")
    obj = ms.create_object(ObjectType.FILE, Namespace.PER_JOB,
                           "legacy-object", job_id=job_id)
    handle = ms.grant_handle(obj.obj_id, job_id, RIGHT_READ)
    assert handle != 0

    # Historical GateCall construction and Mainspace.gate dispatch remain valid.
    ms.register_service(
        77,
        lambda call, ctx: GateResult(status=0, aux=call.args[0]),
        {},
        {0: ("PO_HANDLE_USE", "", RIGHT_READ)},
    )
    call = GateCall(gate_id=77, method=0, args=[handle, 0, 0, 0])
    result = ms.gate(call, job_id=job_id)
    assert result.ok and result.aux == handle

    # The historical positional GateCall constructor is also preserved.
    positional_call = GateCall(1, 77, 0, 0, [handle, 0, 0, 0])
    positional_result = ms.gate(positional_call, job_id)
    assert positional_result.ok and positional_result.aux == handle

    # The old HandleTable API remains callable; inspection returns a frozen view.
    table = HandleTable()
    legacy_handle = table.grant("legacy-ref", RIGHT_READ)
    view = table.inspect(legacy_handle)
    assert view is not None and view.state is HandleState.VALID
    assert table.check_rights(legacy_handle, RIGHT_READ)
