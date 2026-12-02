"""主空間物件管理器（最小版）。

回答卷四的三個問題：
1. 這個東西是什麼？（物件、型別、命名空間）
2. 誰可以對它做什麼？（能力、rights、策略）
3. 它什麼時候消失？（job、生命週期、回收）

本版是最小可跑版本：物件表 + per-job handle table + gate 分發 + 策略 stub。
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Callable

from runtime.contract.handle import HandleTable, HandleEntry, HandleState
from runtime.contract.sticky import StickyCache
from runtime.contract.gate import GateCall, GateResult
from runtime.contract.errors import MsError, code_of
from runtime.mainspace.objects import MsObject, ObjectType, Namespace, ObjectTraits


class Mainspace:
    def __init__(self, policy: Any = None, metrics: Any = None) -> None:
        from runtime.policy import PolicyModule
        # 物件表：obj_id -> MsObject
        self.objects: dict[str, MsObject] = {}
        # handle tables：job_id -> HandleTable
        self.handle_tables: dict[str, HandleTable] = {}
        # 服務註冊：gate_id -> handler(call, ctx) -> GateResult
        self.services: dict[int, Callable[[GateCall, dict[str, Any]], GateResult]] = {}
        # 物件名稱索引：(namespace, name) -> obj_id（最小版，per-job 也用全域索引简化）
        self.name_index: dict[tuple[str, str], str] = {}
        # job 存在集合
        self.jobs: set[str] = set()
        # 策略模組（可替換）；未提供時建立無決策記錄的預設實例
        self.policy: Any = policy if policy is not None else PolicyModule()
        # sticky v1：路由決策快取（不快取資料結果）
        self.sticky = StickyCache()
        # L3 metrics（可選）
        self.metrics = metrics
        if self.metrics is not None and hasattr(self.metrics, "sticky_cache"):
            self.metrics.sticky_cache = self.sticky

    # ---- job ----
    def create_job(self, job_id: str | None = None) -> str:
        jid = job_id or str(uuid.uuid4())
        self.jobs.add(jid)
        self.handle_tables.setdefault(jid, HandleTable())
        return jid

    def destroy_job(self, job_id: str) -> None:
        # revoke all handles in that job's table and reclaim objects
        ht = self.handle_tables.get(job_id)
        if ht is not None:
            for entry in list(ht.all_entries()):
                obj_ref = entry.object_ref
                ht.revoke(entry.encode())
                if obj_ref:
                    self.objects.pop(obj_ref, None)
        self.handle_tables.pop(job_id, None)
        self.jobs.discard(job_id)

    def _table_for(self, job_id: str) -> HandleTable:
        if job_id not in self.handle_tables:
            self.handle_tables[job_id] = HandleTable()
            self.jobs.add(job_id)
        return self.handle_tables[job_id]

    # ---- objects ----
    def create_object(self, obj_type: ObjectType, namespace: Namespace, name: str,
                      traits: ObjectTraits | None = None, data: dict | None = None,
                      job_id: str = "") -> MsObject:
        obj = MsObject.create(obj_type, namespace, name, traits, data)
        self.objects[obj.obj_id] = obj
        self.name_index[(namespace.value, name)] = obj.obj_id
        return obj

    def get_object(self, obj_id: str) -> MsObject | None:
        return self.objects.get(obj_id)

    def find_object(self, namespace: Namespace, name: str) -> MsObject | None:
        oid = self.name_index.get((namespace.value, name))
        return self.objects.get(oid) if oid else None

    # ---- handle grant ----
    def grant_handle(self, obj_id: str, job_id: str, rights: int) -> int:
        obj = self.objects.get(obj_id)
        if obj is None:
            return 0
        ht = self._table_for(job_id)
        return ht.grant(obj_id, rights)

    # ---- services ----
    def register_service(self, gate_id: int, handler) -> None:
        self.services[gate_id] = handler

    # ---- gate dispatch ----
    def _handle_generation(self, call: GateCall, job_id: str) -> int:
        ht = self.handle_tables.get(job_id)
        if ht is None:
            return 0
        try:
            h = int(call.args[0])
        except (TypeError, ValueError):
            return 0
        gen, idx = HandleEntry.decode(h)
        if idx in getattr(ht, "_entries", {}):
            return gen
        return 0

    def gate(self, call: GateCall, job_id: str = "", persona: str = "") -> GateResult:
        # PO_OPEN 等策略點在此最小版先放行
        handler = self.services.get(call.gate_id)
        if handler is None:
            return GateResult(status=_err(MsError.MS_E_NOTSUP))
        hg = self._handle_generation(call, job_id)
        # sticky lookup（路由決策快取，不快取資料結果）。
        # 無 handle 的呼叫（如 OPEN）以 generation 0 綁定，作為該 cookie
        # 的連線路由項目；它不隨 close 失效，但每個 cookie 僅一筆、
        # 受 max_entries 上限與 evict 約束。
        self.sticky.lookup(call.cookie, hg)
        ctx = {"job_id": job_id, "persona": persona, "mainspace": self}
        t0 = time.perf_counter_ns() if self.metrics is not None else 0
        try:
            result = handler(call, ctx)
        except Exception as e:  # noqa: BLE001
            if self.metrics is not None:
                self.metrics.record_gate_call(call.gate_id, call.method,
                                            _err(MsError.MS_E_IO),
                                            time.perf_counter_ns() - t0,
                                            "MS_E_IO")
            return GateResult(status=_err(MsError.MS_E_IO), aux=0)
        if self.metrics is not None:
            err_name = None
            if result.status != 0:
                try:
                    err_name = MsError(result.status).name if False else None
                except Exception:  # noqa: BLE001
                    err_name = None
            # resolve error name from code
            if result.status != 0:
                from runtime.contract.errors import from_code
                e = from_code(result.status)
                err_name = e.value if e is not None else None
            self.metrics.record_gate_call(call.gate_id, call.method, result.status,
                                        time.perf_counter_ns() - t0, err_name)
        # bind 路由決策。
        # 若呼叫本身已回收該 handle（如 CLOSE），handler 執行後 generation 已死：
        # 此時再綁定會新增一筆永遠不會再被失效的項目（每輪 close 洩漏一筆）。
        if hg and self._live_handle_generation(call, job_id) == hg:
            self.sticky.bind(call.cookie, hg, call.gate_id, call.method)
        return result

    def _live_handle_generation(self, call: GateCall, job_id: str) -> int:
        """僅當 args[0] 指向仍 VALID 的 handle 時回傳其 generation，否則 0。"""
        ht = self.handle_tables.get(job_id)
        if ht is None:
            return 0
        try:
            h = int(call.args[0])
        except (TypeError, ValueError):
            return 0
        gen, idx = HandleEntry.decode(h)
        entry = getattr(ht, "_entries", {}).get(idx)
        if entry is None or entry.state != HandleState.VALID:
            return 0
        return gen

    def close_handle(self, handle: int, job_id: str) -> GateResult:
        ht = self.handle_tables.get(job_id)
        if ht is None:
            return GateResult(status=_err(MsError.MS_E_JOB_GONE))
        # 取得 object_ref 以便關閉後回收物件（避免物件表洩漏）
        obj_ref = None
        try:
            entry = ht.lookup(handle)
            if entry is not None:
                obj_ref = entry.object_ref
        except Exception:  # noqa: BLE001
            obj_ref = None
        gen = None
        try:
            g, idx = HandleEntry.decode(handle)
            if idx in getattr(ht, "_entries", {}):
                gen = g
        except Exception:  # noqa: BLE001
            gen = None
        ok, err = ht.close(handle)
        if ok and obj_ref:
            # 僅在 handle 真正關閉時移除物件（避免重複釋放）
            self.objects.pop(obj_ref, None)
            # 清除名稱索引中指向該物件的項目
            for k, v in list(self.name_index.items()):
                if v == obj_ref:
                    del self.name_index[k]
        if gen is not None:
            self.sticky.invalidate(handle_generation=gen)
        if not ok and err is not None:
            return GateResult(status=_err(err))
        return GateResult(status=0)


def _err(e: MsError) -> int:
    return code_of(e)