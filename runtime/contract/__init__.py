"""回導契約（卷十）：錯誤碼、trap、gate ABI、handle 生命週期。"""

from runtime.contract.errors import MsError, RETRYABLE, is_retryable
from runtime.contract.trap import TrapClass, GateFlags, MS_GATE_ABI_MAJOR, MS_GATE_ABI_MINOR
from runtime.contract.gate import (
    GateCall, GateResult, MsDesc, MsIovec,
    pack_gate_call, unpack_gate_call, pack_gate_result, unpack_gate_result,
    MAX_DESC, MAX_IOVEC,
)
from runtime.contract.handle import HandleState, HandleEntry, HandleTable, RIGHT_READ, RIGHT_WRITE
from runtime.contract.sticky import StickyCache

__all__ = [
    "MsError", "RETRYABLE", "is_retryable",
    "TrapClass", "GateFlags", "MS_GATE_ABI_MAJOR", "MS_GATE_ABI_MINOR",
    "GateCall", "GateResult", "MsDesc", "MsIovec",
    "pack_gate_call", "unpack_gate_call", "pack_gate_result", "unpack_gate_result",
    "MAX_DESC", "MAX_IOVEC",
    "HandleState", "HandleEntry", "HandleTable",
    "RIGHT_READ", "RIGHT_WRITE",
    "StickyCache",
]
