"""物件服務：以最小權限建立物件並授予 handle。"""

from __future__ import annotations

import uuid

from runtime.contract.gate import GateCall, GateResult
from runtime.contract.errors import MsError, code_of
from runtime.mainspace.objects import ObjectType, Namespace
from runtime.mainspace.manager import Mainspace
from runtime.contract.handle import (
    HandleState, RIGHT_READ, RIGHT_WRITE, RIGHT_EXEC, RIGHT_MAP,
    RIGHT_SEND, RIGHT_WAIT, RIGHT_SIGNAL, RIGHT_GRANT, RIGHT_ADMIN, RIGHT_PIN,
)

GATE_OBJECT = 2
METHOD_OPEN = 0                 # 相容方法：固定唯讀
METHOD_CLOSE = 1
METHOD_LOOKUP = 2
METHOD_OPEN_WITH_RIGHTS = 3     # args: [type_enum, ns_enum, requested_rights, 0]

# 物件服務不提供轉授權、管理或固定資源權限。
_FORBIDDEN_RIGHTS = RIGHT_GRANT | RIGHT_ADMIN | RIGHT_PIN
_TYPE_RIGHTS = {
    ObjectType.FILE: RIGHT_READ | RIGHT_WRITE,
    ObjectType.DIR: RIGHT_READ | RIGHT_WRITE,
    ObjectType.DEVICE: RIGHT_READ | RIGHT_WRITE,
    ObjectType.SOCKET: RIGHT_SEND | RIGHT_WAIT,
    ObjectType.EVENT: RIGHT_WAIT | RIGHT_SIGNAL,
    ObjectType.SURFACE: RIGHT_READ | RIGHT_WRITE | RIGHT_MAP,
    # GPU_CONTEXT 在此階段只是軟體物件，不授予硬體執行權。
    ObjectType.GPU_CONTEXT: RIGHT_MAP,
    ObjectType.SHM: RIGHT_READ | RIGHT_WRITE | RIGHT_MAP,
    ObjectType.TOKEN: RIGHT_READ,
    ObjectType.SERVICE: RIGHT_SEND | RIGHT_WAIT,
}


def _enum_value(values, n):
    if isinstance(n, bool) or not isinstance(n, int) or not 0 <= n < len(values):
        return None
    return values[n]


def _requested_rights(value: int, obj_type: ObjectType) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None
    ceiling = _TYPE_RIGHTS[obj_type]
    if value & _FORBIDDEN_RIGHTS or value & ~ceiling:
        return None
    return value


def make_handler(ms: Mainspace):
    def open_object(call: GateCall, job_id: str, requested: int) -> GateResult:
        ot = _enum_value(list(ObjectType), call.args[0])
        ns = _enum_value(list(Namespace), call.args[1])
        if ot is None or ns is None:
            return GateResult(status=code_of(MsError.MS_E_NOTSUP))
        rights = _requested_rights(requested, ot)
        if rights is None:
            return GateResult(status=code_of(MsError.MS_E_RIGHTS))

        # UUID names avoid len(ms.objects) races and do not expose table size.
        name = f"obj-{uuid.uuid4().hex}"
        try:
            obj = ms.create_object(ot, ns, name, job_id=job_id)
        except PermissionError:
            return GateResult(status=code_of(MsError.MS_E_POLICY))
        except ValueError:
            return GateResult(status=code_of(MsError.MS_E_NOTSUP))

        handle = ms.grant_handle(obj.obj_id, job_id, rights)
        if handle == 0:
            ms.discard_unreferenced_object(obj.obj_id)
            return GateResult(status=code_of(MsError.MS_E_POLICY))
        return GateResult(status=0, handle_out=handle)

    def handler(call: GateCall, ctx: dict) -> GateResult:
        job_id = ctx.get("job_id", "")
        if call.method == METHOD_OPEN:
            return open_object(call, job_id, RIGHT_READ)
        if call.method == METHOD_OPEN_WITH_RIGHTS:
            return open_object(call, job_id, call.args[2])
        if call.method == METHOD_CLOSE:
            return ms.close_handle(call.args[0], job_id, policy_checked=True)
        if call.method == METHOD_LOOKUP:
            ht = ms.handle_tables.get(job_id)
            if ht is None:
                return GateResult(status=code_of(MsError.MS_E_JOB_GONE))
            entry = ht.inspect(call.args[0])
            if entry is None:
                return GateResult(status=code_of(MsError.MS_E_BAD_HANDLE))
            if entry.state == HandleState.FREED:
                return GateResult(status=code_of(MsError.MS_E_STALE_HANDLE))
            if entry.state == HandleState.REVOKING:
                return GateResult(status=code_of(MsError.MS_E_REVOKING))
            return GateResult(status=0, aux=1)
        return GateResult(status=code_of(MsError.MS_E_NOTSUP))

    handler.__mainspace_contracts__ = {
        METHOD_CLOSE: (0, 0), METHOD_LOOKUP: (0, 0),
    }
    handler.__mainspace_policy_points__ = {
        METHOD_OPEN: ("PO_OBJECT_CREATE", "object", RIGHT_READ),
        METHOD_OPEN_WITH_RIGHTS: ("PO_OBJECT_CREATE", "object", RIGHT_READ),
        METHOD_LOOKUP: ("PO_HANDLE_USE", "", 0),
        METHOD_CLOSE: ("PO_HANDLE_CLOSE", "", 0),
    }
    return handler
