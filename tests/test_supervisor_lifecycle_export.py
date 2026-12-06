from dataclasses import dataclass
import threading

import pytest

from runtime.graph.application_supervisor import (
    AppLifecycleCursor, GraphApplicationSupervisor, InstanceState,
    LifecycleReadStatus, SupervisorError,
)


@dataclass
class _Plan:
    plan_hash: str = "plan-hash"


class _App:
    def __init__(self, close=None):
        self.plan = _Plan()
        self.runtime = object()
        self._close = close
        self.closed = False

    def close(self):
        if self._close:
            self._close()
        self.closed = True


def _dispatch(app, operation, *args):
    if operation == "fail":
        raise RuntimeError("invoke failed")
    return operation


def test_lifecycle_snapshot_is_detached_and_does_not_inspect_runtime(monkeypatch):
    supervisor = GraphApplicationSupervisor(owner_id="apps", owner_generation=3)
    app = _App()
    instance_id = supervisor.start("demo", lambda: app, _dispatch)
    monkeypatch.setattr(app, "runtime", property(lambda _: (_ for _ in ()).throw(AssertionError())))
    snapshot = supervisor.lifecycle_snapshot()
    assert snapshot.owner_id == "apps"
    assert snapshot.owner_generation == 3
    assert len(snapshot.records) == 1
    record = snapshot.records[0]
    assert record.app_instance.instance_id == instance_id
    assert record.app_instance.generation == 1
    assert record.app_instance.application_version == "unversioned"
    assert record.state == InstanceState.RUNNING
    assert record.revision == snapshot.source_revision
    assert not hasattr(record, "runtime")
    supervisor.close_all()


def test_revisioned_events_cover_start_run_stop_and_cursor_fencing():
    supervisor = GraphApplicationSupervisor(owner_id="apps", owner_generation=2)
    instance_id = supervisor.start("demo", _App, _dispatch, application_version="1.2")
    running = supervisor.lifecycle_snapshot()
    assert running.source_revision == 2
    batch = supervisor.lifecycle_events_since(0)
    assert batch.status == LifecycleReadStatus.OK
    assert [event.state for event in batch.events] == [InstanceState.STARTING, InstanceState.RUNNING]
    assert [event.revision for event in batch.events] == [1, 2]
    cursor = AppLifecycleCursor("apps", 2, 2)
    supervisor.stop(instance_id)
    stopped = supervisor.lifecycle_events_since(cursor)
    assert stopped.status == LifecycleReadStatus.OK
    assert [event.state for event in stopped.events] == [InstanceState.STOPPING, InstanceState.STOPPED]
    foreign = supervisor.lifecycle_events_since(AppLifecycleCursor("apps", 1, 2))
    assert foreign.status == LifecycleReadStatus.STALE
    assert stopped.events[-1].app_instance.application_version == "1.2"


def test_failed_factory_is_visible_without_inventing_stopped():
    supervisor = GraphApplicationSupervisor(owner_id="apps")
    def broken():
        raise RuntimeError("factory failed")
    with pytest.raises(RuntimeError):
        supervisor.start("broken", broken, _dispatch)
    snapshot = supervisor.lifecycle_snapshot()
    assert [item.state for item in snapshot.records] == [InstanceState.FAILED]
    assert [event.state for event in supervisor.lifecycle_events_since(0).events] == [
        InstanceState.STARTING, InstanceState.FAILED
    ]


def test_failed_invoke_publishes_failed_and_close_does_not_publish_stopped():
    supervisor = GraphApplicationSupervisor()
    instance_id = supervisor.start("demo", _App, _dispatch)
    with pytest.raises(RuntimeError):
        supervisor.invoke(instance_id, "fail")
    states = [event.state for event in supervisor.lifecycle_events_since(0).events]
    assert states == [InstanceState.STARTING, InstanceState.RUNNING, InstanceState.FAILED]
    assert supervisor.lifecycle_snapshot().records[0].state == InstanceState.FAILED
    supervisor.close_all()


def test_stopped_is_not_published_until_application_close_returns():
    entered = threading.Event()
    release = threading.Event()
    app = _App(close=lambda: (entered.set(), release.wait(timeout=2)))
    supervisor = GraphApplicationSupervisor()
    instance_id = supervisor.start("demo", lambda: app, _dispatch)
    worker = threading.Thread(target=lambda: supervisor.stop(instance_id), daemon=True)
    worker.start()
    assert entered.wait(timeout=1)
    assert supervisor.lifecycle_snapshot().records[0].state == InstanceState.STOPPING
    release.set()
    worker.join(timeout=1)
    assert not worker.is_alive()
    assert supervisor.lifecycle_snapshot().records[0].state == InstanceState.STOPPED


def test_event_journal_gap_requires_snapshot_recovery(monkeypatch):
    monkeypatch.setattr(GraphApplicationSupervisor, "MAX_LIFECYCLE_EVENTS", 2)
    supervisor = GraphApplicationSupervisor()
    for n in range(2):
        supervisor.start(f"app-{n}", _App, _dispatch)
    batch = supervisor.lifecycle_events_since(0)
    assert batch.status == LifecycleReadStatus.GAP
    assert batch.events == ()
    assert batch.latest_revision == 4
    assert len(supervisor.lifecycle_snapshot().records) == 2


def test_retained_record_capacity_backpressures_new_starts(monkeypatch):
    monkeypatch.setattr(GraphApplicationSupervisor, "MAX_RETAINED_LIFECYCLE_RECORDS", 1)
    supervisor = GraphApplicationSupervisor()
    instance_id = supervisor.start("one", _App, _dispatch)
    supervisor.stop(instance_id)
    with pytest.raises(SupervisorError, match="backpressure"):
        supervisor.start("two", _App, _dispatch)
    assert len(supervisor.lifecycle_snapshot().records) == 1


def test_owner_configuration_validation():
    with pytest.raises(ValueError):
        GraphApplicationSupervisor(owner_id="")
    with pytest.raises(ValueError):
        GraphApplicationSupervisor(owner_generation=0)


def test_application_close_error_publishes_failed_not_stopped():
    app = _App(close=lambda: (_ for _ in ()).throw(RuntimeError("close failed")))
    supervisor = GraphApplicationSupervisor()
    instance_id = supervisor.start("demo", lambda: app, _dispatch)
    with pytest.raises(RuntimeError, match="close failed"):
        supervisor.stop(instance_id)
    assert supervisor.lifecycle_snapshot().records[0].state == InstanceState.FAILED
    assert [e.state for e in supervisor.lifecycle_events_since(0).events] == [
        InstanceState.STARTING, InstanceState.RUNNING, InstanceState.STOPPING, InstanceState.FAILED
    ]
