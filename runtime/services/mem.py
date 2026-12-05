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

from typing import Any, Protocol
import threading
from functools import wraps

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


class MemoryAccountingPort(Protocol):
    def allocate(self, object_id: str, size: int) -> bool: ...
    def release(self, object_id: str) -> bool: ...


class ResMgrMemoryAccountingPort:
    """Adapter that accounts ephemeral shared-memory slots in ResMgr's X ledger."""

    def __init__(self, resmgr: Any) -> None:
        self.resmgr = resmgr

    def allocate(self, object_id: str, size: int) -> bool:
        result = self.resmgr.place(object_id, "LATENCY", size, regenerable=True)
        return bool(result.get("ok"))

    def release(self, object_id: str) -> bool:
        result = self.resmgr.reclaim([object_id], urgency="normal")
        if object_id in result.get("reclaimed", []):
            return True
        # Idempotent retry is safe only if the ledger confirms it is already absent.
        return not self.resmgr.has_object(object_id)


def _mem_locked(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapped


class MemService:
    def __init__(self, max_total_bytes: int = 64 * 1024 * 1024,
                 accounting: MemoryAccountingPort | None = None) -> None:
        self._lock = threading.RLock()
        self.max_total = max_total_bytes
        self.accounting = accounting
        self.used = 0
        # slot index -> bytearray
        self.slots: dict[int, bytearray] = {}
        self._next_slot = 1
        self._accounted_objects: set[str] = set()

    @_mem_locked
    def _finalize_shm(self, obj) -> bool:
        slot = int(obj.data.get("slot", 0))
        size = int(obj.data.get("size", 0))
        if obj.obj_id in self._accounted_objects and self.accounting is not None:
            if not self.accounting.release(obj.obj_id):
                raise RuntimeError("system memory accounting release failed")
            self._accounted_objects.discard(obj.obj_id)
        if slot in self.slots:
            if size > self.used:
                raise RuntimeError("MemService local accounting underflow")
            del self.slots[slot]
            self.used -= size
        return True

    def make_handler(self, ms):
        ms.register_finalizer(ObjectType.SHM, self._finalize_shm)
        def dispatch(call: GateCall, ctx: dict) -> GateResult:
            job_id = ctx.get("job_id", "")
            ht = ms.handle_tables.get(job_id)

            if call.method == ALLOC:
                size = call.args[0]
                if size <= 0 or size > self.max_total - self.used:
                    return GateResult(status=code_of(MsError.MS_E_NOMEM))
                slot = self._next_slot
                obj = ms.create_object(ObjectType.SHM, Namespace.PER_JOB, f"shm-{slot}",
                                       ObjectTraits(regenerable=True, intent=Intent.LATENCY),
                                       data={"slot": slot, "size": size}, job_id=job_id)
                if self.accounting is not None:
                    try:
                        accounted = self.accounting.allocate(obj.obj_id, size)
                    except Exception:  # noqa: BLE001
                        accounted = False
                    if not accounted:
                        ms.discard_unreferenced_object(obj.obj_id)
                        return GateResult(status=code_of(MsError.MS_E_NOMEM))
                    self._accounted_objects.add(obj.obj_id)
                try:
                    buffer = bytearray(size)
                except Exception:  # noqa: BLE001
                    ms.discard_unreferenced_object(obj.obj_id)
                    return GateResult(status=code_of(MsError.MS_E_NOMEM))
                self.slots[slot] = buffer
                self.used += size
                self._next_slot += 1
                h = ms.grant_handle(obj.obj_id, job_id, RIGHT_READ | RIGHT_WRITE | RIGHT_MAP)
                if h == 0:
                    ms.discard_unreferenced_object(obj.obj_id)
                    return GateResult(status=code_of(MsError.MS_E_POLICY))
                return GateResult(status=0, handle_out=h, aux=slot)

            if call.method == MAP:
                handle = call.args[0]
                if ht is None:
                    return GateResult(status=code_of(MsError.MS_E_JOB_GONE))
                entry = ht.inspect(handle)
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
                entry = ht.inspect(handle)
                if entry is None:
                    return GateResult(status=code_of(MsError.MS_E_STALE_HANDLE))
                gr = ms.close_handle(handle, job_id)
                return gr

            if call.method == WRITE:
                handle = call.args[0]
                offset = call.args[1]
                if (not isinstance(offset, int) or isinstance(offset, bool)
                        or offset < 0):
                    return GateResult(status=code_of(MsError.MS_E_NOSPACE))
                if ht is None:
                    return GateResult(status=code_of(MsError.MS_E_JOB_GONE))
                entry = ht.inspect(handle)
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
                if offset > len(buf) or len(data) > len(buf) - offset:
                    return GateResult(status=code_of(MsError.MS_E_NOSPACE))
                buf[offset:offset + len(data)] = data
                return GateResult(status=0, aux=len(data))

            if call.method == READ:
                handle = call.args[0]
                offset = call.args[1]
                requested_max_len = call.args[2]
                if (not isinstance(offset, int) or isinstance(offset, bool)
                        or offset < 0):
                    return GateResult(status=code_of(MsError.MS_E_NOSPACE))
                if (not isinstance(requested_max_len, int)
                        or isinstance(requested_max_len, bool)
                        or requested_max_len < 0):
                    return GateResult(status=code_of(MsError.MS_E_NOSPACE))
                max_len = requested_max_len or 65536
                if ht is None:
                    return GateResult(status=code_of(MsError.MS_E_JOB_GONE))
                entry = ht.inspect(handle)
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
        def _handler(call: GateCall, ctx: dict) -> GateResult:
            with self._lock:
                return dispatch(call, ctx)

        def handler(call: GateCall, ctx: dict) -> GateResult:
            return _handler(call, ctx)

        handler.__mainspace_contracts__ = {
            MAP: (0, RIGHT_MAP), UNMAP: (0, RIGHT_MAP), FREE: (0, RIGHT_WRITE),
            WRITE: (0, RIGHT_WRITE), READ: (0, RIGHT_READ),
        }
        handler.__mainspace_policy_points__ = {
            ALLOC: ("PO_MEM_ALLOC", "shm", RIGHT_WRITE),
            MAP: ("PO_HANDLE_USE", "", 0), UNMAP: ("PO_HANDLE_USE", "", 0),
            FREE: ("PO_MEM_FREE", "", 0), WRITE: ("PO_HANDLE_USE", "", 0),
            READ: ("PO_HANDLE_USE", "", 0),
        }
        return handler
