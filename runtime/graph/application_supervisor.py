"""Bounded in-process supervisor for graph-native application instances.

This is an application lifecycle manager, not an OS process manager or sandbox.
Each instance owns its own runtime; immutable graph nodes may be shared.
"""
from __future__ import annotations

import os
import threading
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable


class InstanceState(str, Enum):
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    FAILED = "failed"
    STOPPED = "stopped"


class SupervisorError(RuntimeError):
    pass


class InstanceNotFoundError(SupervisorError):
    pass


class InstanceUnavailableError(SupervisorError):
    pass


@dataclass
class _Instance:
    instance_id: str
    application_id: str
    application_version: str | None = None
    state: InstanceState = InstanceState.STARTING
    application: Any = None
    dispatcher: Callable[..., Any] | None = None
    plan_hash: str | None = None
    started_at: float = field(default_factory=time.time)
    stopped_at: float | None = None
    inflight: int = 0
    error: str | None = None
    close_claimed: bool = False
    stop_requested: bool = False


def _process_rss_kb() -> int | None:
    """Process-global, read-only RSS observation; not per-instance attribution."""
    try:
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return None


class GraphApplicationSupervisor:
    """Manage bounded application instances without spawning OS processes."""

    def __init__(self, *, max_instances: int = 8) -> None:
        if not isinstance(max_instances, int) or not 1 <= max_instances <= 32:
            raise ValueError("max_instances must be between 1 and 32")
        self.max_instances = max_instances
        self._condition = threading.Condition(threading.RLock())
        self._instances: dict[str, _Instance] = {}
        self._closed = False

    def start(
        self,
        application_id: str,
        factory: Callable[[], Any],
        dispatcher: Callable[..., Any],
        *, application_version: str | None = None,
    ) -> str:
        if not application_id or not callable(factory) or not callable(dispatcher):
            raise ValueError("application_id, factory and dispatcher are required")
        instance_id = uuid.uuid4().hex
        with self._condition:
            if self._closed:
                raise SupervisorError("supervisor is closed")
            active = sum(i.state in {
                InstanceState.STARTING, InstanceState.RUNNING, InstanceState.STOPPING
            } for i in self._instances.values())
            if active >= self.max_instances:
                raise SupervisorError("maximum application instance count reached")
            instance = _Instance(instance_id, application_id, application_version)
            self._instances[instance_id] = instance

        try:
            application = factory()
            runtime = getattr(application, "runtime", None)
            plan = getattr(application, "plan", None)
            if runtime is None or plan is None:
                raise TypeError("application must expose runtime and plan")
            plan_hash = getattr(plan, "plan_hash", None)
            if not isinstance(plan_hash, str) or not plan_hash:
                raise TypeError("application plan must expose plan_hash")
        except Exception as exc:
            with self._condition:
                instance.state = InstanceState.FAILED
                instance.error = f"{type(exc).__name__}: {exc}"
                instance.stopped_at = time.time()
                self._condition.notify_all()
            raise

        with self._condition:
            if self._closed or instance.stop_requested:
                instance.state = InstanceState.STOPPING
            else:
                instance.application = application
                instance.dispatcher = dispatcher
                instance.plan_hash = plan_hash
                instance.state = InstanceState.RUNNING
                self._condition.notify_all()
                return instance_id

        # Supervisor was closed while factory ran: do not leak the new runtime.
        application.close()
        with self._condition:
            instance.state = InstanceState.STOPPED
            instance.stopped_at = time.time()
            self._condition.notify_all()
        raise SupervisorError("supervisor closed while application was starting")

    def start_registered(
        self, registry: Any, application_id: str,
        factory: Callable[[Any, Any], Any], dispatcher: Callable[..., Any],
        *, version: str | None = None,
    ) -> str:
        """Start from a durable catalog reference and its hash-pinned plan.

        The factory receives (catalog, plan) and must create a fresh runtime.
        Live process state and handles are never deserialized from the registry.
        """
        selected_version = registry.get(application_id, version)["selected_version"]
        # Resolve the exact version observed above; a concurrent activation
        # cannot make the recorded label disagree with the pinned Plan.
        catalog, plan = registry.resolve(application_id, selected_version)
        return self.start(
            application_id, lambda: factory(catalog, plan), dispatcher,
            application_version=selected_version,
        )

    def _get(self, instance_id: str) -> _Instance:
        try:
            return self._instances[instance_id]
        except KeyError as exc:
            raise InstanceNotFoundError(instance_id) from exc

    def invoke(self, instance_id: str, operation: str, *args: Any, **kwargs: Any) -> Any:
        with self._condition:
            instance = self._get(instance_id)
            if instance.state != InstanceState.RUNNING:
                raise InstanceUnavailableError(
                    f"application instance is {instance.state.value}"
                )
            instance.inflight += 1
            application, dispatcher = instance.application, instance.dispatcher

        try:
            result = dispatcher(application, operation, *args, **kwargs)
        except Exception as exc:
            close_application = None
            with self._condition:
                if instance.state == InstanceState.RUNNING:
                    instance.state = InstanceState.FAILED
                    instance.error = f"{type(exc).__name__}: {exc}"
                instance.inflight -= 1
                if instance.inflight == 0 and instance.state == InstanceState.FAILED:
                    close_application = self._claim_close_locked(instance)
                self._condition.notify_all()
            if close_application is not None:
                close_application.close()
            raise
        else:
            close_application = None
            with self._condition:
                instance.inflight -= 1
                if instance.inflight == 0 and instance.state == InstanceState.FAILED:
                    close_application = self._claim_close_locked(instance)
                self._condition.notify_all()
            if close_application is not None:
                close_application.close()
            return result

    def _claim_close_locked(self, instance: _Instance) -> Any:
        if instance.close_claimed or instance.application is None:
            return None
        if instance.state not in {InstanceState.FAILED, InstanceState.STOPPING}:
            return None
        instance.close_claimed = True
        return instance.application

    def stop(self, instance_id: str) -> None:
        application = None
        with self._condition:
            instance = self._get(instance_id)
            if instance.state == InstanceState.STOPPED:
                return
            if instance.state == InstanceState.STARTING:
                instance.stop_requested = True
                while instance.state == InstanceState.STARTING:
                    self._condition.wait()
                if instance.state == InstanceState.STOPPED:
                    return
            if instance.state == InstanceState.RUNNING:
                instance.state = InstanceState.STOPPING
            while instance.inflight:
                self._condition.wait()
            application = self._claim_close_locked(instance)
            if instance.state == InstanceState.STOPPING:
                instance.state = InstanceState.STOPPED
            instance.stopped_at = instance.stopped_at or time.time()
            self._condition.notify_all()
        if application is not None:
            application.close()

    def snapshot(self) -> dict[str, Any]:
        with self._condition:
            items = list(self._instances.values())
            result = []
            for item in items:
                runtime = getattr(item.application, "runtime", None)
                active_nodes = runtime.active_node_ids if runtime else ()
                loaded = runtime.loaded_node_ids if runtime else ()
                result.append({
                    "instance_id": item.instance_id,
                    "application_id": item.application_id,
                    "application_version": item.application_version,
                    "state": item.state.value,
                    "plan_hash": item.plan_hash,
                    "active_plan_hash": runtime.active_plan_hash if runtime else None,
                    "active_node_count": len(active_nodes),
                    "loaded_node_ids": list(loaded),
                    "loaded_node_count": len(loaded),
                    "inflight": item.inflight,
                    "error": item.error,
                    "started_at": item.started_at,
                    "stopped_at": item.stopped_at,
                })
            return {
                "closed": self._closed,
                "instance_count": len(result),
                "running": sum(x["state"] == "running" for x in result),
                "failed": sum(x["state"] == "failed" for x in result),
                "process_rss_kb": _process_rss_kb(),
                "resource_scope": "process-global; not attributable per application instance",
                "execution_mode": "in-process",
                "os_processes_managed": 0,
                "instances": sorted(result, key=lambda x: x["instance_id"]),
            }

    def close_all(self) -> None:
        with self._condition:
            self._closed = True
            instance_ids = list(self._instances)
        first_error = None
        for instance_id in instance_ids:
            try:
                self.stop(instance_id)
            except Exception as exc:
                first_error = first_error or exc
        if first_error:
            raise first_error

    def __enter__(self) -> "GraphApplicationSupervisor":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close_all()


__all__ = [
    "InstanceState", "SupervisorError", "InstanceNotFoundError",
    "InstanceUnavailableError", "GraphApplicationSupervisor",
]
