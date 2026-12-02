"""物件服務：透過 gate 建立物件並授予 handle。"""

from __future__ import annotations

from runtime.contract.gate import GateCall, GateResult
from runtime.contract.errors import MsError, code_of
from runtime.mainspace.objects import ObjectType, Namespace, ObjectTraits, Intent
from runtime.mainspace.manager import Mainspace
from runtime.contract.handle import HandleState

# gate_id for object service
GATE_OBJECT = 2
METHOD_OPEN = 0   # args: [type_enum, ns_enum, 0, 0]; arg_block not used in minimal
METHOD_CLOSE = 1  # args: [handle, 0,0,0]
METHOD_LOOKUP = 2  # args: [handle, 0,0,0] -> aux = obj type enum? minimal: 0


def _ns_from_int(n: int) -> Namespace:
    vals = list(Namespace)
    if 0 <= n < len(vals):
        return vals[n]
    return Namespace.PER_JOB


def _type_from_int(n: int) -> ObjectType:
    vals = list(ObjectType)
    if 0 <= n < len(vals):
        return vals[n]
    return ObjectType.FILE


def make_handler(ms: Mainspace):
    def handler(call: GateCall, ctx: dict) -> GateResult:
        job_id = ctx.get("job_id", "")
        if call.method == METHOD_OPEN:
            ot = _type_from_int(call.args[0])
            ns = _ns_from_int(call.args[1])
            obj = ms.create_object(ot, ns, f"obj-{len(ms.objects)}")
            h = ms.grant_handle(obj.obj_id, job_id, 0xFFFFFFFF)
            if h == 0:
                return GateResult(status=code_of(MsError.MS_E_NOMEM))
            return GateResult(status=0, handle_out=h)
        if call.method == METHOD_CLOSE:
            handle = call.args[0]
            gr = ms.close_handle(handle, job_id)
            return gr
        if call.method == METHOD_LOOKUP:
            handle = call.args[0]
            ht = ms.handle_tables.get(job_id)
            if ht is None:
                return GateResult(status=code_of(MsError.MS_E_JOB_GONE))
            entry = ht.lookup(handle)
            if entry is None:
                return GateResult(status=code_of(MsError.MS_E_BAD_HANDLE))
            if entry.state == HandleState.FREED:
                return GateResult(status=code_of(MsError.MS_E_STALE_HANDLE))
            if entry.state == HandleState.REVOKING:
                return GateResult(status=code_of(MsError.MS_E_REVOKING))
            return GateResult(status=0, aux=1)
        return GateResult(status=code_of(MsError.MS_E_NOTSUP))
    return handler