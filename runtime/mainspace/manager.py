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
import threading
import math
from collections import OrderedDict
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Callable, Mapping

from runtime.contract.handle import (
    HandleTable, HandleEntry, HandleState, HandleLease,
    RIGHT_READ, RIGHT_WRITE, RIGHT_EXEC, RIGHT_MAP, RIGHT_GRANT,
    RIGHT_SEND, RIGHT_WAIT, RIGHT_SIGNAL, RIGHT_ADMIN, RIGHT_PIN,
)
MAX_JOB_ID_BYTES = 256
KNOWN_RIGHTS_MASK = (RIGHT_READ | RIGHT_WRITE | RIGHT_EXEC | RIGHT_MAP | RIGHT_GRANT |
                     RIGHT_SEND | RIGHT_WAIT | RIGHT_SIGNAL | RIGHT_ADMIN | RIGHT_PIN)
from runtime.contract.sticky import StickyCache
from runtime.contract.gate import GateCall, GateResult
from runtime.contract.errors import MsError, code_of
from runtime.mainspace.objects import (
    MsObject, ObjectType, Namespace, ObjectTraits, ObjectView, snapshot_object,
    _copy_object_value, _freeze_object_value,
)


def _mainspace_locked(method):
    def wrapped(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    wrapped.__name__ = method.__name__
    wrapped.__doc__ = method.__doc__
    return wrapped


@dataclass(frozen=True)
class JobTombstone:
    job_id: str
    state: str
    destroyed_at: float



@dataclass(frozen=True)
class MainspaceObservation:
    """Detached immutable diagnostic snapshot; never contains owner objects."""
    jobs: tuple[str, ...]
    job_states: Mapping[str, str]
    draining_jobs: tuple[str, ...]
    active_gate_calls: Mapping[str, int]
    objects: tuple[ObjectView, ...]
    handles_by_job: Mapping[str, tuple[Any, ...]]
    finalization_errors: Mapping[str, str]
    job_tombstones: tuple[JobTombstone, ...]



class _CheckedOperation:
    """Unforgeable-by-API proof minted only after Gate policy approval."""
    __slots__ = ("_owner", "job_id", "operation", "handle")

    def __init__(self, owner, job_id: str, operation: str, handle: int):
        self._owner = owner
        self.job_id = job_id
        self.operation = operation
        self.handle = handle


class MainspaceServicePort:
    """Narrow trusted in-process service API; deliberately not a sandbox."""
    __slots__ = ("__owner", "__job_id")

    def __init__(self, owner: "Mainspace", job_id: str | None = None):
        self.__owner = owner
        self.__job_id = job_id

    @property
    def job_id(self) -> str:
        if self.__job_id is None:
            raise RuntimeError("service port is not bound to a job")
        return self.__job_id

    def for_job(self, job_id: str) -> "MainspaceServicePort":
        if self.__job_id is not None and self.__job_id != job_id:
            raise PermissionError("service port is bound to another job")
        return MainspaceServicePort(self.__owner, job_id)

    def register_finalizer(self, obj_type, callback) -> None:
        if self.__job_id is not None:
            raise PermissionError("finalizers may only be registered on an unbound service port")
        self.__owner.register_finalizer(obj_type, callback)

    def create_object(self, obj_type, namespace, name, traits=None, data=None):
        return self.__owner.create_object(
            obj_type, namespace, name, traits, data, job_id=self.job_id
        )

    def grant_handle(self, obj_id: str, rights: int) -> int:
        return self.__owner.grant_handle(obj_id, self.job_id, rights)

    def inspect_handle(self, handle: int):
        return self.__owner.inspect_handle(handle, self.job_id)

    def read_object_data(self, obj_id: str):
        return self.__owner.read_object_data_for_job(obj_id, self.job_id)

    def update_object_data(self, obj_id: str, updates: dict[str, Any]) -> bool:
        return self.__owner.update_object_data_for_job(obj_id, self.job_id, updates)

    def discard_unreferenced_object(self, object_id: str) -> bool:
        return self.__owner.discard_unreferenced_object_for_job(object_id, self.job_id)

    def close_handle(self, handle: int, *, authorization=None):
        return self.__owner.close_handle(
            handle, self.job_id, _authorization=authorization
        )



class Mainspace:
    def __init__(self, policy: Any = None, metrics: Any = None, *,
                 max_job_ids: int = 65536,
                 max_job_tombstones: int = 1024) -> None:
        from runtime.policy import PolicyModule
        if isinstance(max_job_ids, bool) or not isinstance(max_job_ids, int) or max_job_ids < 1:
            raise ValueError("max_job_ids must be a positive integer")
        if (isinstance(max_job_tombstones, bool)
                or not isinstance(max_job_tombstones, int) or max_job_tombstones < 0):
            raise ValueError("max_job_tombstones must be a non-negative integer")
        self.max_job_ids = max_job_ids
        self.max_job_tombstones = max_job_tombstones
        self._used_job_ids: set[str] = set()
        self._job_tombstones: OrderedDict[str, JobTombstone] = OrderedDict()
        self._job_drain_waiters: dict[str, int] = {}
        self._lock = threading.RLock()
        # 物件表：obj_id -> MsObject
        self.objects: dict[str, MsObject] = {}
        self.object_locks: dict[str, threading.RLock] = {}
        # authoritative object -> {(job_id, encoded_handle)} reference ledger
        self.object_refs: dict[str, set[tuple[str, int]]] = {}
        self.object_finalizers: dict[ObjectType, Callable[[MsObject], Any]] = {}
        self.finalizing_objects: set[str] = set()
        self.finalization_errors: dict[str, str] = {}
        self.draining_jobs: set[str] = set()
        self.job_states: dict[str, str] = {}
        self._job_drain_events: dict[str, threading.Event] = {}
        # Counts every Gate dispatch, including methods without a HandleLease.
        self.active_gate_calls: dict[str, int] = {}
        self.job_pending_finalizers: dict[str, set[str]] = {}
        self.reaping_jobs: set[str] = set()
        # handle tables：job_id -> HandleTable
        self.handle_tables: dict[str, HandleTable] = {}
        # 服務註冊：gate_id -> handler(call, ctx) -> GateResult
        self.services: dict[int, Callable[[GateCall, dict[str, Any]], GateResult]] = {}
        self.service_contracts: dict[int, dict[int, tuple[int, int]]] = {}
        self.service_policy_points: dict[int, dict[int, tuple[str, str, int]]] = {}
        self.service_methods: dict[int, set[int]] = {}
        # 物件名稱索引：(namespace, name) -> obj_id（最小版，per-job 也用全域索引简化）
        self.name_index: dict[tuple[str, str, str], str] = {}
        # trusted job identity metadata; never populated from GateCall persona_tag
        self.job_context: dict[str, dict[str, str]] = {}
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

    @_mainspace_locked
    def observe(self) -> MainspaceObservation:
        """Return a read-only diagnostic projection of current Mainspace state."""
        observed_states = dict(self.job_states)
        observed_states.update({jid: tombstone.state for jid, tombstone in self._job_tombstones.items()})
        return MainspaceObservation(
            jobs=tuple(sorted(self.jobs)),
            job_states=MappingProxyType(observed_states),
            draining_jobs=tuple(sorted(self.draining_jobs)),
            active_gate_calls=MappingProxyType(dict(self.active_gate_calls)),
            objects=tuple(snapshot_object(obj) for obj in self.objects.values()),
            handles_by_job=MappingProxyType({
                job_id: tuple(table.snapshot())
                for job_id, table in self.handle_tables.items()
            }),
            finalization_errors=MappingProxyType(dict(self.finalization_errors)),
            job_tombstones=tuple(self._job_tombstones.values()),
        )

    def service_port(self) -> MainspaceServicePort:
        """Return an unbound narrow port for trusted service registration."""
        return MainspaceServicePort(self)

    # ---- job ----
    @_mainspace_locked
    def create_job(self, job_id: str | None = None, *,
                   tenant_id: str | None = None,
                   persona_id: str | None = None) -> str:
        if job_id is None:
            jid = str(uuid.uuid4())
            while jid in self._used_job_ids:
                jid = str(uuid.uuid4())
        else:
            if not isinstance(job_id, str) or not job_id:
                raise ValueError("job_id must be a non-empty string")
            try:
                job_id_bytes = job_id.encode("utf-8")
            except UnicodeEncodeError as exc:
                raise ValueError("job_id must be valid UTF-8") from exc
            if len(job_id_bytes) > MAX_JOB_ID_BYTES:
                raise ValueError(f"job_id exceeds {MAX_JOB_ID_BYTES} UTF-8 bytes")
            jid = job_id

        if jid in self.jobs:
            if jid in self.draining_jobs:
                raise ValueError("job is draining and cannot be reactivated")
            existing = self.job_context.get(jid, {})
            if tenant_id is not None and existing.get("tenant_id", "") != tenant_id:
                raise ValueError("job tenant identity is immutable")
            if persona_id is not None and existing.get("persona_id", "") != persona_id:
                raise ValueError("job persona identity is immutable")
            return jid

        if jid in self._used_job_ids:
            raise ValueError("job_id has already been used and is permanently non-reusable")
        if len(self._used_job_ids) >= self.max_job_ids:
            raise RuntimeError("Mainspace job ID registry capacity exhausted")

        self._used_job_ids.add(jid)
        self.job_context[jid] = {
            "tenant_id": tenant_id or "",
            "persona_id": persona_id or "",
        }
        self.jobs.add(jid)
        self.job_states[jid] = "ACTIVE"
        self._job_drain_events[jid] = threading.Event()
        self._job_drain_waiters[jid] = 0
        self.active_gate_calls[jid] = 0
        self.handle_tables[jid] = HandleTable()
        return jid

    @_mainspace_locked
    def job_state(self, job_id: str) -> str | None:
        state = self.job_states.get(job_id)
        if state is not None:
            return state
        tombstone = self._job_tombstones.get(job_id)
        return tombstone.state if tombstone is not None else None

    def _release_job_event_if_unused_locked(self, job_id: str) -> None:
        if (job_id not in self.jobs and job_id not in self.draining_jobs
                and self._job_drain_waiters.get(job_id, 0) == 0
                and job_id not in self.reaping_jobs):
            self._job_drain_events.pop(job_id, None)
            self._job_drain_waiters.pop(job_id, None)

    @_mainspace_locked
    def begin_job_drain(self, job_id: str) -> bool:
        """Close Gate admission for a job before external ingress is stopped.

        This is a supervisor lifecycle barrier, not a substitute for
        ``destroy_job``: handles and references are revoked/finalized only by
        the latter after its policy and drain protocol runs.
        """
        if job_id not in self.jobs and job_id not in self.draining_jobs:
            return True
        self.draining_jobs.add(job_id)
        self.job_states[job_id] = "DRAINING"
        return True

    def destroy_job(self, job_id: str, timeout_s: float = 0.0) -> bool:
        """Drain/reap a job while retaining its completion event for all waiters."""
        with self._lock:
            if job_id not in self.jobs and job_id not in self.draining_jobs:
                return True
        try:
            timeout_s = float(timeout_s)
        except (TypeError, ValueError):
            return False
        if not math.isfinite(timeout_s) or timeout_s < 0:
            return False
        timeout_s = min(timeout_s, 30.0)
        if not self._policy_allows(
            "PO_JOB_DESTROY", job_id=job_id, subject=job_id,
            inputs={"job_id": job_id},
        ):
            return False

        with self._lock:
            if job_id not in self.jobs and job_id not in self.draining_jobs:
                return True
            ht = self.handle_tables.get(job_id)
            self.draining_jobs.add(job_id)
            self.job_states[job_id] = "DRAINING"
            event = self._job_drain_events.setdefault(job_id, threading.Event())
            self._job_drain_waiters[job_id] = self._job_drain_waiters.get(job_id, 0) + 1
            event.clear()
            entries = ht.all_entries() if ht is not None else []
            for entry in entries:
                if ht is not None:
                    self.sticky.invalidate(
                        handle_generation=entry.generation,
                        job_id=job_id, table_id=ht.identity,
                    )
                    ht.revoke(entry.encode())

        try:
            if self.reap_job(job_id):
                return True
            if timeout_s <= 0:
                return False
            deadline = time.monotonic() + timeout_s
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return self.reap_job(job_id)
                event.wait(remaining)
                with self._lock:
                    if job_id in self._job_tombstones:
                        return True
                    state = self.job_states.get(job_id)
                    if state == "FINALIZATION_FAILED":
                        return False
                    event.clear()
                if self.reap_job(job_id):
                    return True
        finally:
            with self._lock:
                waiters = self._job_drain_waiters.get(job_id, 0)
                if waiters <= 1:
                    self._job_drain_waiters[job_id] = 0
                else:
                    self._job_drain_waiters[job_id] = waiters - 1
                self._release_job_event_if_unused_locked(job_id)

    def reap_job(self, job_id: str) -> bool:
        """Reap only after Gate calls, handles and object finalizers all finish."""
        with self._lock:
            if job_id in self._job_tombstones:
                return True
            if (job_id in self._used_job_ids and job_id not in self.jobs
                    and job_id not in self.draining_jobs):
                return True
            if job_id not in self.draining_jobs:
                return False
            if self.active_gate_calls.get(job_id, 0) > 0 or job_id in self.reaping_jobs:
                return False
            ht = self.handle_tables.get(job_id)
            entries = ht.all_entries() if ht is not None else []
            if any(entry.state != HandleState.FREED for entry in entries):
                return False

            pending = self.job_pending_finalizers.get(job_id)
            if pending is None:
                finalizable: set[str] = set()
                for entry in entries:
                    if self._detach_handle_reference_locked(job_id, entry.encode(), entry.object_ref):
                        finalizable.add(entry.object_ref)
                # A PER_JOB object can be created before a handle is granted.
                # It is still owned by this job and must not escape job teardown.
                for obj in self.objects.values():
                    if (obj.namespace == Namespace.PER_JOB and obj.owner_id == job_id
                            and not self.object_refs.get(obj.obj_id)):
                        finalizable.add(obj.obj_id)
                self.job_pending_finalizers[job_id] = set(finalizable)
            else:
                finalizable = set(pending)
            self.reaping_jobs.add(job_id)

        failed: set[str] = set()
        for object_id in finalizable:
            with self._lock:
                still_present = object_id in self.objects
            if still_present and not self._finalize_object(object_id):
                with self._lock:
                    if object_id in self.objects:
                        failed.add(object_id)

        with self._lock:
            self.reaping_jobs.discard(job_id)
            event = self._job_drain_events.setdefault(job_id, threading.Event())
            if failed:
                self.job_pending_finalizers[job_id] = failed
                self.job_states[job_id] = "FINALIZATION_FAILED"
                event.set()
                return False

            self.job_pending_finalizers.pop(job_id, None)
            self.handle_tables.pop(job_id, None)
            self.job_context.pop(job_id, None)
            self.jobs.discard(job_id)
            self.draining_jobs.discard(job_id)
            self.active_gate_calls.pop(job_id, None)
            if self.max_job_tombstones > 0:
                self._job_tombstones[job_id] = JobTombstone(
                    job_id=job_id, state="DESTROYED", destroyed_at=time.time()
                )
                self._job_tombstones.move_to_end(job_id)
                self.job_states[job_id] = "DESTROYED"
                while len(self._job_tombstones) > self.max_job_tombstones:
                    expired_id, _ = self._job_tombstones.popitem(last=False)
                    self.job_states.pop(expired_id, None)
            else:
                self.job_states.pop(job_id, None)
            event = self._job_drain_events.get(job_id)
            if event is not None:
                event.set()
            self._release_job_event_if_unused_locked(job_id)
        return True

    def _detach_handle_reference_locked(self, job_id: str, handle: int, object_ref: str) -> bool:
        refs = self.object_refs.get(object_ref)
        if refs is None:
            return False
        refs.discard((job_id, handle))
        if refs:
            return False
        self.object_refs.pop(object_ref, None)
        return True

    def _detach_handle_reference(self, job_id: str, handle: int, object_ref: str) -> None:
        with self._lock:
            should_finalize = self._detach_handle_reference_locked(job_id, handle, object_ref)
        if should_finalize:
            self._finalize_object(object_ref)

    @_mainspace_locked
    def register_finalizer(self, obj_type: ObjectType,
                           callback: Callable[[MsObject], Any]) -> None:
        existing = self.object_finalizers.get(obj_type)
        if existing is not None and existing != callback:
            same_bound_method = (
                getattr(existing, "__self__", None) is getattr(callback, "__self__", None)
                and getattr(existing, "__func__", None) is getattr(callback, "__func__", None)
            )
            if not same_bound_method:
                raise ValueError(f"finalizer already registered for {obj_type.value}")
        self.object_finalizers[obj_type] = callback

    def discard_unreferenced_object(self, object_id: str) -> bool:
        with self._lock:
            if self.object_refs.get(object_id):
                return False
        return self._finalize_object(object_id)

    def retry_finalize_object(self, object_id: str) -> bool:
        return self._finalize_object(object_id)

    def _finalize_object(self, object_id: str) -> bool:
        with self._lock:
            obj = self.objects.get(object_id)
            if obj is None or self.object_refs.get(object_id) or object_id in self.finalizing_objects:
                return False
            self.finalizing_objects.add(object_id)
            callback = self.object_finalizers.get(obj.obj_type)
        try:
            # Never execute service/user finalizers while holding Mainspace metadata lock.
            if callback is not None:
                result = callback(obj)
                if result is False:
                    raise RuntimeError("object finalizer reported failure")
        except Exception as exc:  # noqa: BLE001
            with self._lock:
                self.finalization_errors[object_id] = str(exc)
                self.finalizing_objects.discard(object_id)
            return False
        with self._lock:
            self.finalizing_objects.discard(object_id)
            self.finalization_errors.pop(object_id, None)
            if self.object_refs.get(object_id):
                # Defensive: no new grant should be admitted while FINALIZING.
                self.finalization_errors[object_id] = "reference appeared during finalization"
                return False
            if self.objects.get(object_id) is obj:
                self.objects.pop(object_id, None)
            key = (obj.namespace.value, obj.owner_id, obj.name)
            if self.name_index.get(key) == object_id:
                self.name_index.pop(key, None)
            self.object_locks.pop(object_id, None)
        return True

    @_mainspace_locked
    def _table_for(self, job_id: str) -> HandleTable:
        if job_id not in self.handle_tables:
            self.handle_tables[job_id] = HandleTable()
            self.job_context.setdefault(job_id, {"tenant_id": "", "persona_id": ""})
            self.jobs.add(job_id)
            self.job_states.setdefault(job_id, "ACTIVE")
            self._job_drain_events.setdefault(job_id, threading.Event())
            self.active_gate_calls.setdefault(job_id, 0)
        return self.handle_tables[job_id]

    @_mainspace_locked
    def _ownership_key(self, namespace: Namespace, *, job_id: str = "",
                       tenant_id: str = "", persona_id: str = "") -> str:
        context = self.job_context.get(job_id, {})
        if job_id and job_id in self.draining_jobs:
            raise ValueError("owner job is draining")
        if namespace == Namespace.PER_JOB:
            if not job_id or job_id not in self.jobs:
                raise ValueError("PER_JOB object requires an existing owner job")
            return job_id
        if namespace == Namespace.PER_TENANT:
            trusted_owner = context.get("tenant_id", "")
            if not trusted_owner:
                raise ValueError("PER_TENANT object requires tenant_id bound to trusted job identity")
            if not job_id or job_id not in self.jobs:
                raise ValueError("PER_TENANT object requires an existing owner job")
            if tenant_id and tenant_id != trusted_owner:
                raise ValueError("tenant_id does not match trusted job identity")
            return trusted_owner
        if namespace == Namespace.PERSONA_PRIVATE:
            trusted_owner = context.get("persona_id", "")
            if not trusted_owner:
                raise ValueError("PERSONA_PRIVATE object requires persona_id bound to trusted job identity")
            if not job_id or job_id not in self.jobs:
                raise ValueError("PERSONA_PRIVATE object requires an existing owner job")
            if persona_id and persona_id != trusted_owner:
                raise ValueError("persona_id does not match trusted job identity")
            return trusted_owner
        if namespace == Namespace.GLOBAL_RO:
            return "global"
        raise ValueError(f"unsupported namespace: {namespace}")

    @_mainspace_locked
    def _job_can_access(self, obj: MsObject, job_id: str, rights: int) -> bool:
        if job_id not in self.jobs or job_id in self.draining_jobs:
            return False
        if rights <= 0 or rights & ~KNOWN_RIGHTS_MASK:
            return False
        if obj.namespace == Namespace.PER_JOB:
            return obj.owner_id == job_id
        if obj.namespace == Namespace.PER_TENANT:
            return bool(obj.owner_id) and self.job_context.get(job_id, {}).get("tenant_id") == obj.owner_id
        if obj.namespace == Namespace.PERSONA_PRIVATE:
            return bool(obj.owner_id) and self.job_context.get(job_id, {}).get("persona_id") == obj.owner_id
        if obj.namespace == Namespace.GLOBAL_RO:
            return rights == RIGHT_READ
        return False

    # ---- objects ----
    def create_object(self, obj_type: ObjectType, namespace: Namespace, name: str,
                      traits: ObjectTraits | None = None, data: dict | None = None,
                      job_id: str = "", tenant_id: str = "",
                      persona_id: str = "") -> ObjectView:
        if not self._policy_allows(
            "PO_OBJECT_CREATE", job_id=job_id, obj_type=obj_type.value,
            rights=RIGHT_READ, subject=name,
            inputs={"namespace": namespace.value, "name": name},
        ):
            raise PermissionError("MS_E_POLICY: object creation denied or deferred")
        with self._lock:
            owner_id = self._ownership_key(
                namespace, job_id=job_id, tenant_id=tenant_id, persona_id=persona_id
            )
            key = (namespace.value, owner_id, name)
            if key in self.name_index:
                raise ValueError("object name already exists in this namespace scope")
            obj = MsObject.create(obj_type, namespace, name, traits, data, owner_id)
            self.objects[obj.obj_id] = obj
            self.object_locks[obj.obj_id] = threading.RLock()
            self.name_index[key] = obj.obj_id
            return snapshot_object(obj)

    @_mainspace_locked
    def get_object(self, obj_id: str) -> ObjectView | None:
        """Return a detached immutable view; never expose the live owner object."""
        obj = self.objects.get(obj_id)
        return snapshot_object(obj) if obj is not None else None

    @_mainspace_locked
    def inspect_handle(self, handle: int, job_id: str):
        table = self.handle_tables.get(job_id)
        return table.inspect(handle) if table is not None else None

    @_mainspace_locked
    def read_object_data(self, obj_id: str):
        """Return a recursively immutable snapshot of service-owned object data."""
        obj = self.objects.get(obj_id)
        if obj is None:
            return None
        return _freeze_object_value(_copy_object_value(obj.data))

    @_mainspace_locked
    def _job_owns_object(self, obj: MsObject, job_id: str) -> bool:
        if job_id not in self.jobs or job_id in self.draining_jobs:
            return False
        if obj.namespace == Namespace.PER_JOB:
            return obj.owner_id == job_id
        if obj.namespace == Namespace.PER_TENANT:
            return bool(obj.owner_id) and self.job_context.get(job_id, {}).get("tenant_id") == obj.owner_id
        if obj.namespace == Namespace.PERSONA_PRIVATE:
            return bool(obj.owner_id) and self.job_context.get(job_id, {}).get("persona_id") == obj.owner_id
        return False

    @_mainspace_locked
    def read_object_data_for_job(self, obj_id: str, job_id: str):
        obj = self.objects.get(obj_id)
        if obj is None or not self._job_owns_object(obj, job_id):
            return None
        return _freeze_object_value(_copy_object_value(obj.data))

    @_mainspace_locked
    def update_object_data_for_job(self, obj_id: str, job_id: str,
                                   updates: dict[str, Any]) -> bool:
        if not isinstance(updates, dict):
            raise TypeError("updates must be a dict")
        owned_updates = _copy_object_value(updates)
        obj = self.objects.get(obj_id)
        if obj is None or not self._job_owns_object(obj, job_id):
            return False
        obj.data.update(owned_updates)
        return True

    def discard_unreferenced_object_for_job(self, obj_id: str, job_id: str) -> bool:
        with self._lock:
            obj = self.objects.get(obj_id)
            if obj is None or not self._job_owns_object(obj, job_id):
                return False
            if self.object_refs.get(obj_id):
                return False
        # _finalize_object owns its own lock/callback split; do not hold an
        # outer recursive lock while user/service finalizers execute.
        return self._finalize_object(obj_id)

    @_mainspace_locked
    def update_object_data(self, obj_id: str, updates: dict[str, Any]) -> bool:
        """Apply validated service-owned metadata updates without exposing live data."""
        if not isinstance(updates, dict):
            raise TypeError("updates must be a dict")
        owned_updates = _copy_object_value(updates)
        obj = self.objects.get(obj_id)
        if obj is None:
            return False
        obj.data.update(owned_updates)
        return True

    @_mainspace_locked
    def find_object(self, namespace: Namespace, name: str, *,
                    job_id: str = "", tenant_id: str = "",
                    persona_id: str = "") -> ObjectView | None:
        try:
            owner_id = self._ownership_key(
                namespace, job_id=job_id, tenant_id=tenant_id, persona_id=persona_id
            )
        except ValueError:
            return None
        oid = self.name_index.get((namespace.value, owner_id, name))
        obj = self.objects.get(oid) if oid else None
        return snapshot_object(obj) if obj is not None else None

    # ---- handle grant ----
    def grant_handle(self, obj_id: str, job_id: str, rights: int) -> int:
        with self._lock:
            obj = self.objects.get(obj_id)
            if (obj is None or obj_id in self.finalization_errors
                    or obj_id in self.finalizing_objects or job_id in self.draining_jobs
                    or not self._job_can_access(obj, job_id, rights)):
                return 0
            obj_type = obj.obj_type.value
        if not self._policy_allows(
            "PO_HANDLE_GRANT", job_id=job_id, obj_type=obj_type,
            rights=rights, subject=obj_id, inputs={"object_id": obj_id},
        ):
            return 0
        with self._lock:
            obj = self.objects.get(obj_id)
            if (obj is None or obj_id in self.finalization_errors
                    or obj_id in self.finalizing_objects or job_id in self.draining_jobs
                    or not self._job_can_access(obj, job_id, rights)):
                return 0
            ht = self._table_for(job_id)
            handle = ht.grant(obj_id, rights)
            self.object_refs.setdefault(obj_id, set()).add((job_id, handle))
            return handle

    def _policy_allows(self, point: str, *, job_id: str = "", obj_type: str = "",
                       rights: int = 0, subject: str = "",
                       inputs: dict[str, Any] | None = None) -> bool:
        with self._lock:
            identity = dict(self.job_context.get(job_id, {}))
        policy_inputs = dict(inputs or {})
        policy_inputs.update({"job_id": job_id, "subject": subject})
        try:
            reply = self.policy.query(
                point, obj_type=obj_type, rights=rights,
                persona=identity.get("persona_id", ""),
                job_profile=identity.get("profile", ""),
                subject=subject, inputs=policy_inputs,
            )
            return getattr(reply, "decision", "") in ("ALLOW", "ALLOW_ONCE")
        except Exception:  # noqa: BLE001
            return False

    # ---- services ----
    @_mainspace_locked
    def register_service(self, gate_id: int, handler,
                         method_contracts: dict[int, tuple[int, int]] | None = None,
                         policy_points: dict[int, tuple[str, str, int]] | None = None) -> None:
        self.services[gate_id] = handler
        contracts = method_contracts
        if contracts is None:
            contracts = getattr(handler, "__mainspace_contracts__", {})
        self.service_contracts[gate_id] = dict(contracts)
        points = policy_points
        if points is None:
            points = getattr(handler, "__mainspace_policy_points__", {})
        self.service_policy_points[gate_id] = dict(points)
        self.service_methods[gate_id] = set(contracts) | set(points)

    # ---- gate dispatch ----
    @_mainspace_locked
    def _handle_generation(self, call: GateCall, job_id: str,
                           arg_index: int | None) -> int:
        if arg_index is None:
            return 0
        ht = self.handle_tables.get(job_id)
        if ht is None:
            return 0
        try:
            h = int(call.args[arg_index])
        except (IndexError, TypeError, ValueError):
            return 0
        entry = ht.inspect(h)
        return entry.generation if entry is not None else 0

    def gate(self, call: GateCall, job_id: str = "", persona: str = "") -> GateResult:
        """Dispatch one Gate call under a per-job in-flight lifecycle lease."""
        with self._lock:
            if job_id not in self.jobs:
                return GateResult(status=_err(MsError.MS_E_JOB_GONE))
            if job_id in self.draining_jobs:
                return GateResult(status=_err(MsError.MS_E_BUSY))
            self.active_gate_calls[job_id] = self.active_gate_calls.get(job_id, 0) + 1
        try:
            return self._dispatch_gate(call, job_id, persona)
        finally:
            self._release_gate_call(job_id)

    def _dispatch_gate(self, call: GateCall, job_id: str, persona: str) -> GateResult:
        with self._lock:
            handler = self.services.get(call.gate_id)
            if handler is None:
                return GateResult(status=_err(MsError.MS_E_NOTSUP))
            if call.method not in self.service_methods.get(call.gate_id, set()):
                return GateResult(status=_err(MsError.MS_E_NOTSUP))
            contract = self.service_contracts.get(call.gate_id, {}).get(call.method)
            arg_index = contract[0] if contract is not None else None
            handle_table = self.handle_tables.get(job_id)
            table_id = handle_table.identity if handle_table is not None else ""
            hg = self._handle_generation(call, job_id, arg_index)
            self.sticky.lookup(
                call.cookie, hg, job_id=job_id, table_id=table_id
            )
            identity = dict(self.job_context.get(job_id, {}))
            ctx = {
                "job_id": job_id,
                "tenant_id": identity.get("tenant_id", ""),
                "persona": identity.get("persona_id", ""),
                "service": self.service_port().for_job(job_id),
            }
            lease = None
            object_lock = None
            if contract is not None:
                arg_index, required_rights = contract
                try:
                    handle = int(call.args[arg_index])
                except (IndexError, TypeError, ValueError):
                    return GateResult(status=_err(MsError.MS_E_BAD_HANDLE))
                ht = self.handle_tables.get(job_id)
                if ht is None:
                    return GateResult(status=_err(MsError.MS_E_JOB_GONE))
                lease, err = ht.acquire(handle, required_rights)
                if err is not None or lease is None:
                    return GateResult(status=_err(err or MsError.MS_E_BAD_HANDLE))
                ctx["handle_lease"] = lease
                object_lock = self.object_locks.get(lease.object_ref)
            policy_spec = self.service_policy_points.get(call.gate_id, {}).get(call.method)
        if policy_spec is None:
            if lease is not None:
                self._release_gate_lease(job_id, lease)
            return GateResult(status=_err(MsError.MS_E_POLICY))
        point, static_obj_type, static_rights = policy_spec
        obj_type = static_obj_type
        rights = static_rights
        subject = ""
        if lease is not None:
            with self._lock:
                obj = self.objects.get(lease.object_ref)
                obj_type = obj.obj_type.value if obj is not None else ""
            rights = lease.rights
            subject = lease.object_ref
            if object_lock is None or not obj_type:
                self._release_gate_lease(job_id, lease)
                return GateResult(status=_err(MsError.MS_E_IO))
        if not self._policy_allows(
            point, job_id=job_id, obj_type=obj_type, rights=rights,
            subject=subject, inputs={"gate_id": call.gate_id, "method": call.method},
        ):
            if lease is not None:
                self._release_gate_lease(job_id, lease)
            return GateResult(status=_err(MsError.MS_E_POLICY))
        if point == "PO_HANDLE_CLOSE":
            try:
                authorized_handle = int(call.args[0])
            except (IndexError, TypeError, ValueError):
                authorized_handle = -1
            ctx["checked_operation"] = _CheckedOperation(
                self, job_id, "PO_HANDLE_CLOSE", authorized_handle
            )
        t0 = time.perf_counter_ns() if self.metrics is not None else 0
        acquired_object_lock = False
        try:
            if object_lock is not None:
                object_lock.acquire()
                acquired_object_lock = True
            result = handler(call, ctx)
        except Exception:  # noqa: BLE001
            result = GateResult(status=_err(MsError.MS_E_IO), aux=0)
        finally:
            if acquired_object_lock:
                object_lock.release()
            if lease is not None:
                self._release_gate_lease(job_id, lease)
        if self.metrics is not None:
            err_name = None
            if result.status != 0:
                from runtime.contract.errors import from_code
                e = from_code(result.status)
                err_name = e.value if e is not None else None
            self.metrics.record_gate_call(call.gate_id, call.method, result.status,
                                        time.perf_counter_ns() - t0, err_name)
        if hg:
            with self._lock:
                if self._live_handle_generation(call, job_id, arg_index) == hg:
                    self.sticky.bind(
                        call.cookie, hg, call.gate_id, call.method,
                        job_id=job_id, table_id=table_id,
                    )
        return result

    def _release_gate_call(self, job_id: str) -> None:
        should_reap = False
        with self._lock:
            active = self.active_gate_calls.get(job_id, 0)
            if active <= 0:
                return
            active -= 1
            self.active_gate_calls[job_id] = active
            if active == 0 and job_id in self.draining_jobs:
                event = self._job_drain_events.get(job_id)
                if event is not None:
                    event.set()
                should_reap = True
        if should_reap:
            self.reap_job(job_id)

    def _release_gate_lease(self, job_id: str, lease: HandleLease) -> None:
        with self._lock:
            ht = self.handle_tables.get(job_id)
            if ht is None or not ht.release(lease):
                return
            current = ht.inspect(lease.handle)
            should_finalize = False
            draining = job_id in self.draining_jobs
            if current is not None and current.state == HandleState.FREED and not draining:
                should_finalize = self._detach_handle_reference_locked(
                    job_id, lease.handle, lease.object_ref
                )
        if should_finalize:
            self._finalize_object(lease.object_ref)
        if draining:
            self.reap_job(job_id)

    @_mainspace_locked
    def _live_handle_generation(self, call: GateCall, job_id: str,
                                arg_index: int | None) -> int:
        """Return generation only for a live handle at the declared arg index."""
        if arg_index is None:
            return 0
        ht = self.handle_tables.get(job_id)
        if ht is None:
            return 0
        try:
            h = int(call.args[arg_index])
        except (IndexError, TypeError, ValueError):
            return 0
        entry = ht.inspect(h)
        if entry is None or entry.state != HandleState.VALID:
            return 0
        return entry.generation

    def close_handle(self, handle: int, job_id: str, *,
                     _authorization: _CheckedOperation | None = None) -> GateResult:
        with self._lock:
            ht = self.handle_tables.get(job_id)
            if ht is None:
                return GateResult(status=_err(MsError.MS_E_JOB_GONE))
            candidate = ht.inspect(handle)
            if candidate is None:
                return GateResult(status=_err(MsError.MS_E_BAD_HANDLE))
            obj = self.objects.get(candidate.object_ref)
            obj_type = obj.obj_type.value if obj is not None else ""
            object_ref = candidate.object_ref
        authorized = (
            isinstance(_authorization, _CheckedOperation)
            and _authorization._owner is self
            and _authorization.job_id == job_id
            and _authorization.operation == "PO_HANDLE_CLOSE"
            and _authorization.handle == handle
        )
        if not authorized and not self._policy_allows(
            "PO_HANDLE_CLOSE", job_id=job_id, obj_type=obj_type,
            rights=candidate.rights, subject=object_ref, inputs={"handle": handle},
        ):
            return GateResult(status=_err(MsError.MS_E_POLICY))
        with self._lock:
            ht = self.handle_tables.get(job_id)
            if ht is None:
                return GateResult(status=_err(MsError.MS_E_JOB_GONE))
            current = ht.inspect(handle)
            if current is None:
                return GateResult(status=_err(MsError.MS_E_STALE_HANDLE))
            ok, err = ht.close(handle)
            should_finalize = False
            draining = job_id in self.draining_jobs
            if ok and current.state == HandleState.VALID and not draining:
                after = ht.inspect(handle)
                if after is not None and after.state == HandleState.FREED:
                    should_finalize = self._detach_handle_reference_locked(
                        job_id, handle, object_ref
                    )
            self.sticky.invalidate(handle_generation=current.generation, job_id=job_id, table_id=ht.identity)
        if should_finalize:
            self._finalize_object(object_ref)
        if draining:
            self.reap_job(job_id)
        if not ok and err is not None:
            return GateResult(status=_err(err))
        return GateResult(status=0)


def _err(e: MsError) -> int:
    return code_of(e)