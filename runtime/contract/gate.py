"""回導契約 Gate ABI（卷十 §3）。

本模組定義 guest↔主空間的跨界呼叫結構。提供：
- 資料結構（dataclass）
- 驗證（參數上限、描述子數量）
- 序列化/反序列化（JSON 可讀 + struct 二進位）
"""

from __future__ import annotations

import json
import struct
from dataclasses import asdict, dataclass, field
from typing import Any

from runtime.contract.errors import MsError
from runtime.contract.trap import GateFlags, MS_GATE_ABI_MAJOR, MS_GATE_ABI_MINOR

# 上限（卷十 §3.2）
MAX_DESC = 16
MAX_IOVEC = 1024

DESC_KIND_DATA = 1
DESC_KIND_IOVEC = 2
DESC_KIND_CONTROL = 3
DESC_KIND_STRING = 4
DESC_KIND_HANDLE_ARR = 5


@dataclass
class MsIovec:
    base: int = 0
    length: int = 0


@dataclass
class MsDesc:
    kind: int = DESC_KIND_DATA
    rights: int = 0
    length: int = 0
    handle: int = 0
    uptr: int = 0  # 客體位址；IOVEC 時指向 ms_iovec[]


@dataclass
class GateCall:
    abi_minor: int = MS_GATE_ABI_MINOR
    gate_id: int = 0
    method: int = 0
    flags: int = 0
    args: list[int] = field(default_factory=lambda: [0, 0, 0, 0])
    arg_block: int = 0  # 描述子陣列 handle，0 = 無
    cookie: int = 0
    persona_tag: int = 0  # RESERVED：主空間覆寫
    # 軟體骨架擴充：in-memory payload（對應未來 arg_block 描述子解析結果）
    payload: bytes = b""

    def __post_init__(self) -> None:
        if len(self.args) != 4:
            raise ValueError("args must have exactly 4 elements")
        if self.abi_minor > MS_GATE_ABI_MINOR:
            raise ValueError("abi_minor exceeds supported")

    def validate(self) -> None:
        if self.abi_minor > MS_GATE_ABI_MINOR:
            raise ValueError("abi_minor too high")
        if len(self.args) != 4:
            raise ValueError("args length")


@dataclass
class GateResult:
    status: int = 0  # 0=OK，否則 MsError 對應整數
    trap_class: int = 0
    out_len: int = 0
    handle_out: int = 0
    policy_id: int = 0
    aux: int = 0
    # 軟體骨架擴充：回傳資料（對應未來 out buffer）
    payload: bytes = b""

    @property
    def ok(self) -> bool:
        return self.status == 0

    @property
    def error(self) -> MsError | None:
        if self.status == 0:
            return None
        from runtime.contract.errors import from_code
        return from_code(self.status)


# ---- 序列化 ----

# GateCall 二進位佈局（little-endian）：
# u32 abi_minor, u32 gate_id, u32 method, u32 flags,
# u64 args[4], u64 arg_block, u64 cookie, u64 persona_tag
GATE_CALL_STRUCT = struct.Struct("<IIII" + "Q" * 4 + "QQQ")
# GateResult: i32 status, i32 trap_class, u64 out_len, u64 handle_out, u64 policy_id, u64 aux
GATE_RESULT_STRUCT = struct.Struct("<ii" + "Q" * 4)


def pack_gate_call(gc: GateCall) -> bytes:
    return GATE_CALL_STRUCT.pack(
        gc.abi_minor, gc.gate_id, gc.method, gc.flags,
        *gc.args, gc.arg_block, gc.cookie, gc.persona_tag,
    )


def unpack_gate_call(data: bytes) -> GateCall:
    if len(data) != GATE_CALL_STRUCT.size:
        raise ValueError(f"gate_call size mismatch: {len(data)} != {GATE_CALL_STRUCT.size}")
    abi_minor, gate_id, method, flags, a0, a1, a2, a3, arg_block, cookie, persona_tag = GATE_CALL_STRUCT.unpack(data)
    return GateCall(
        abi_minor=abi_minor, gate_id=gate_id, method=method, flags=flags,
        args=[a0, a1, a2, a3], arg_block=arg_block, cookie=cookie, persona_tag=persona_tag,
    )


def pack_gate_result(gr: GateResult) -> bytes:
    return GATE_RESULT_STRUCT.pack(gr.status, gr.trap_class, gr.out_len, gr.handle_out, gr.policy_id, gr.aux)


def unpack_gate_result(data: bytes) -> GateResult:
    if len(data) != GATE_RESULT_STRUCT.size:
        raise ValueError(f"gate_result size mismatch: {len(data)} != {GATE_RESULT_STRUCT.size}")
    status, trap_class, out_len, handle_out, policy_id, aux = GATE_RESULT_STRUCT.unpack(data)
    return GateResult(status=status, trap_class=trap_class, out_len=out_len,
                      handle_out=handle_out, policy_id=policy_id, aux=aux)


def gate_call_to_dict(gc: GateCall) -> dict[str, Any]:
    return asdict(gc)


def gate_call_from_dict(d: dict[str, Any]) -> GateCall:
    return GateCall(
        abi_minor=d.get("abi_minor", MS_GATE_ABI_MINOR),
        gate_id=d.get("gate_id", 0),
        method=d.get("method", 0),
        flags=d.get("flags", 0),
        args=list(d.get("args", [0, 0, 0, 0])),
        arg_block=d.get("arg_block", 0),
        cookie=d.get("cookie", 0),
        persona_tag=d.get("persona_tag", 0),
        payload=d.get("payload", b"") or b"",
    )


def desc_to_dict(d: MsDesc) -> dict[str, Any]:
    return asdict(d)


def iovec_to_dict(v: MsIovec) -> dict[str, Any]:
    return asdict(v)


def validate_desc_count(n: int) -> None:
    if n > MAX_DESC:
        raise ValueError(f"desc count {n} > {MAX_DESC}")


def validate_iovec_count(n: int) -> None:
    if n > MAX_IOVEC:
        raise ValueError(f"iovec count {n} > {MAX_IOVEC}")
