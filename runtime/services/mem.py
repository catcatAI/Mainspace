"""最小 mem 服务（卷十四 Phase 1）：配置、映射、共享記憶體（軟體層）。

gate_id = GATE_MEM
Methods:
  ALLOC  (0): args[0]=size_bytes -> handle_out (shm 物件)
  MAP    (1): args[0]=handle -> aux=slot index (軟體層位址代理)
  UNMAP  (2): args[0]=handle
  FREE   (3): args[0]=handle
  WRITE  (4): args[0]=handle, payload=data, args[1]=offset -> aux=bytes_written
  READ   (5): args[0]=handle, args[1]=offset, args[2]=max_len -> payload

軟體層以 bytearray 儲存；MAP 回傳 slot 索引作為位址代理（非真實指標）。
"""

from __future__ import annotations

from runtime.contract.gate import GateCall, GateResult
from runtime.contract.errors import MsError, code_of
from runtime.contract.handle import HandleState, RIGHT_READ, RIGHT_WRITE, RIGHT_MAP
from runtime.mainspace.objects import ObjectType, Namespace, ObjectTraits, Intent

GATE_MEM = 3
ALLOC = 0
MAP = 1
UNMAP = 2
FREE = 3
WRITE = 4
READ = 5


class MemService:
    def __init__(self, max_total_bytes: int = 64 * 1024 * 1024) -> None:
        self.max_total = max_total_bytes
        self.used = 0
        # slot index -> bytearray
        self.slots: dict[int, bytearray] = {}
        self._next_slot = 1

    def make_handler(self, ms):
        def handler(call: GateCall, ctx: dict) -> GateResult:
            job_id = ctx.get("job_id", "")
            ht = ms.handle_tables.get(job_id)

            if call.method == ALLOC:
                size = call.args[0]
                if size <= 0 or size > self.max_total - self.used:
                    return GateResult(status=code_of(MsError.MS_E_NOMEM))
                slot = self._next_slot
                self._next_slot += 1
                self.slots[slot] = bytearray(size)
                self.used += size
                obj = ms.create_object(ObjectType.SHM, Namespace.PER_JOB, f"shm-{slot}",
                                       ObjectTraits(regenerable=True, intent=Intent.LATENCY),
                                       data={"slot": slot, "size": size})
                h = ms.grant_handle(obj.obj_id, job_id, RIGHT_READ | RIGHT_WRITE | RIGHT_MAP)
                return GateResult(status=0, handle_out=h, aux=slot)

            if call.method == MAP:
                handle = call.args[0]
                if ht is None:
                    return GateResult(status=code_of(MsError.MS_E_JOB_GONE))
                entry = ht.lookup(handle)
                if entry is None or entry.state != HandleState.VALID:
                    return GateResult(status=code_of(MsError.MS_E_STALE_HANDLE))
                if not (entry.rights & RIGHT_MAP):
                    return GateResult(status=code_of(MsError.MS_E_RIGHTS))
                obj = ms.get_object(entry.object_ref)
                if obj is None:
                    return GateResult(status=code_of(MsError.MS_E_IO))
                return GateResult(status=0, aux=obj.data["slot"])

            if call.method == UNMAP:
                # 軟體層無-op（保留介面）
                return GateResult(status=0)

            if call.method == FREE:
                handle = call.args[0]
                if ht is None:
                    return GateResult(status=code_of(MsError.MS_E_JOB_GONE))
                entry = ht.lookup(handle)
                if entry is None:
                    return GateResult(status=code_of(MsError.MS_E_STALE_HANDLE))
                obj = ms.get_object(entry.object_ref)
                if obj is not None:
                    slot = obj.data.get("slot")
                    size = obj.data.get("size", 0)
                    if slot in self.slots:
                        del self.slots[slot]
                    self.used = max(0, self.used - size)
                gr = ms.close_handle(handle, job_id)
                return gr

            if call.method == WRITE:
                handle = call.args[0]
                offset = call.args[1]
                if ht is None:
                    return GateResult(status=code_of(MsError.MS_E_JOB_GONE))
                entry = ht.lookup(handle)
                if entry is None or entry.state != HandleState.VALID:
                    return GateResult(status=code_of(MsError.MS_E_STALE_HANDLE))
                if not (entry.rights & RIGHT_WRITE):
                    return GateResult(status=code_of(MsError.MS_E_RIGHTS))
                obj = ms.get_object(entry.object_ref)
                if obj is None:
                    return GateResult(status=code_of(MsError.MS_E_IO))
                slot = obj.data["slot"]
                buf = self.slots.get(slot)
                if buf is None:
                    return GateResult(status=code_of(MsError.MS_E_IO))
                data = call.payload
                if offset + len(data) > len(buf):
                    return GateResult(status=code_of(MsError.MS_E_NOSPACE))
                buf[offset:offset + len(data)] = data
                return GateResult(status=0, aux=len(data))

            if call.method == READ:
                handle = call.args[0]
                offset = call.args[1]
                max_len = call.args[2] or 65536
                if ht is None:
                    return GateResult(status=code_of(MsError.MS_E_JOB_GONE))
                entry = ht.lookup(handle)
                if entry is None or entry.state != HandleState.VALID:
                    return GateResult(status=code_of(MsError.MS_E_STALE_HANDLE))
                if not (entry.rights & RIGHT_READ):
                    return GateResult(status=code_of(MsError.MS_E_RIGHTS))
                obj = ms.get_object(entry.object_ref)
                if obj is None:
                    return GateResult(status=code_of(MsError.MS_E_IO))
                slot = obj.data["slot"]
                buf = self.slots.get(slot)
                if buf is None:
                    return GateResult(status=code_of(MsError.MS_E_IO))
                end = min(offset + max_len, len(buf))
                data = bytes(buf[offset:end])
                return GateResult(status=0, out_len=len(data), payload=data)

            return GateResult(status=code_of(MsError.MS_E_NOTSUP))
        return handler
